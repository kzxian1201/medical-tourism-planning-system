# ai_service/src/agentic/graph/subgraphs/medical_subgraph.py
import json
import logging
import math
import re
from typing import Any, List, Optional, Tuple

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from ai_service.src.agentic.agents.medical_planning_agent import create_medical_agent
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.state import AgentState
from ai_service.src.agentic.graph.subgraphs.tool_outputs import collect_profile_patch
from ai_service.src.agentic.graph.runtime_fallback import mark_fallback, planner_agents
from ai_service.src.agentic.graph.retry_budget import (MAX_ATTEMPTS, attempt_allowed, failure_suffix,
                                                      reserve_attempt, route_retry, run_attempt, settle_attempt)
from ai_service.src.agentic.graph.retry_classification import FailureReason, classify
from ai_service.src.agentic.graph.workflow_state import (BUDGET_REVIEW_CODE, INTERNAL_FAILURE, TOOL_LIMIT_CODE,
                                                         TOOL_LIMIT_FAILURE, update_workflow, without_budget_stops)
from ai_service.src.agentic.models.common import WorkflowStatus
from ai_service.src.agentic.models.currency_evidence import MEDICAL, medical_currency_record
from ai_service.src.agentic.models.medical import MedicalPlanOption, quarantine_source_claims, stamp_recovery_provenance
from ai_service.src.agentic.models.profile import UserProfile
from ai_service.src.agentic.models.retry import FailureKind
from ai_service.src.agentic.models.workflow import WorkflowStage
from ai_service.src.agentic.policies.budget import BUDGET_TOLERANCE
from ai_service.src.agentic.policies.budget_gate import (BudgetGateResult, GateState, budget_gate,
                                                         currency_mismatch_message, currency_unknown_message,
                                                         over_note)
from ai_service.src.agentic.tools.medical_catalogue import load_catalogue, stamp_catalogue_match
from ai_service.src.agentic.policies import data_governance, intent_sovereignty, treatment_identity

STAGE = WorkflowStage.MEDICAL_PLANNING

# Within BUDGET_TOLERANCE over budget we warn and carry on; beyond it the user
# has to decide (raise the budget or pick something else) before we search travel.


def _numbers(text: str) -> List[float]:
    return [float(n) for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))]


def budget_ceiling(value: Any) -> Tuple[Optional[float], str]:
    """Upper bound of the user's budget and its currency.

    The profile has accepted several shapes over time: a plain number, a
    string such as "3000" or "3000-5000", or a Money / MoneyRange dict.
    """
    if value is None or value == "":
        return None, "USD"
    if isinstance(value, (int, float)):
        return float(value), "USD"
    if hasattr(value, "model_dump"):
        value = value.model_dump()
    if isinstance(value, dict):
        currency = str(value.get("currency") or "USD").upper()
        for key in ("max", "amount"):
            if value.get(key) is not None:
                return float(value[key]), currency
        return None, currency
    nums = _numbers(str(value))
    return (max(nums) if nums else None), "USD"


# ---------------------------------------------------------------------------
# W2-3: validation of the profile budget before it is used.
#
# budget_ceiling() above only *reads* a budget, and the accepted E-2 budget tool
# relies on exactly that reading, so it is left unchanged. This layer decides
# whether a supplied budget may be used at all. A budget that is absent is still
# optional (the plan carries on and says the budget was not checked); a budget
# that was supplied but cannot be used stops the medical step and asks for a fix.
# ---------------------------------------------------------------------------

BUDGET_ABSENT = "absent"
BUDGET_VALID = "valid"
BUDGET_INVALID = "invalid"

# Budgets are compared with costs only in the same currency (no exchange rates
# are used), so a currency outside this list could never be compared. The
# profile page sends USD; the dict form is the older Money / MoneyRange shape.
SUPPORTED_BUDGET_CURRENCIES = frozenset({
    "USD", "MYR", "SGD", "IDR", "THB", "PHP", "VND", "BND", "CNY", "HKD", "JPY", "KRW", "INR",
    "AUD", "NZD", "EUR", "GBP", "CAD", "CHF", "AED", "SAR",
})

FIX_BUDGET = "Correct the budget on your Profile page (or clear it), then start a new plan."


class BudgetReading:
    """Outcome of validate_budget(): state, the usable ceiling and currency, and why not."""
    __slots__ = ("state", "ceiling", "currency", "problem")

    def __init__(self, state: str, ceiling: Optional[float] = None, currency: Optional[str] = None,
                 problem: Optional[str] = None):
        self.state, self.ceiling, self.currency, self.problem = state, ceiling, currency, problem

    def __repr__(self) -> str:  # test output only
        return f"BudgetReading({self.state!r}, {self.ceiling!r}, {self.currency!r}, {self.problem!r})"


def _invalid(problem: str, currency: Optional[str] = None) -> BudgetReading:
    return BudgetReading(BUDGET_INVALID, currency=currency, problem=problem)


def validate_budget(value: Any) -> BudgetReading:
    """Classify the profile budget as absent, valid or invalid.

    Valid: a finite amount above zero in a supported currency, read the same way
    as budget_ceiling() (a number, a numeric string such as "5000" or
    "3000-5000", or a Money / MoneyRange dict). Zero, negative, non-finite,
    unreadable and Boolean values are invalid, never treated as "no budget".
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return BudgetReading(BUDGET_ABSENT)
    if isinstance(value, bool):
        return _invalid("it is not an amount")
    if hasattr(value, "model_dump"):
        value = value.model_dump()

    currency = "USD"
    if isinstance(value, dict):
        raw_currency = value.get("currency")
        if raw_currency is None or raw_currency == "":
            raw_currency = "USD"
        if not isinstance(raw_currency, str) or raw_currency.strip().upper() not in SUPPORTED_BUDGET_CURRENCIES:
            return _invalid("its currency is not supported")
        currency = raw_currency.strip().upper()
        amount = next((value[k] for k in ("max", "amount") if value.get(k) is not None), None)
        if amount is None:
            return _invalid("it has no amount", currency)
        if isinstance(amount, bool) or not isinstance(amount, (int, float, str)):
            return _invalid("its amount is not a number", currency)
        try:
            ceiling = float(amount)
        except (TypeError, ValueError):
            return _invalid("its amount is not a number", currency)
    elif isinstance(value, (int, float)):
        ceiling = float(value)
    elif isinstance(value, str):
        text = value.strip()
        # budget_ceiling() reads digits only, so "-500" would read as 500.
        if text[:1] in ("-", "−"):
            return _invalid("it is below zero")
        ceiling, _ = budget_ceiling(text)
        if ceiling is None:
            return _invalid("it could not be read as an amount")
    else:
        return _invalid("it is not an amount")

    if not math.isfinite(ceiling):
        return _invalid("it is not a finite amount", currency)
    if ceiling < 0:
        return _invalid("it is below zero", currency)
    if ceiling == 0:
        return _invalid("it is zero", currency)
    return BudgetReading(BUDGET_VALID, ceiling=ceiling, currency=currency)


def invalid_budget_message(reading: BudgetReading) -> str:
    return f"The budget on your profile can't be used: {reading.problem}. {FIX_BUDGET}"


# currency_mismatch_message now lives with the shared gate (policies/budget_gate.py)
# and is re-exported above under the same name.

# P7-RM-24 (item 9): every option is gated, not only the first. The tail below
# is added to the note of the plan an over-budget stop is about (unchanged W2-3 text).
REVIEW_TAIL = "Travel planning is paused until you adjust the budget or choose another option."


class GatedOptions:
    """Outcome of gate_options(): one gate result per option, the default plan, and the workflow change."""
    __slots__ = ("results", "selected", "workflow")

    def __init__(self, results: List[BudgetGateResult], selected: MedicalPlanOption, workflow: dict):
        self.results, self.selected, self.workflow = results, selected, workflow


def blocked_positions(results: List[BudgetGateResult]) -> List[int]:
    """1-based positions of the options that may not go on to travel without more from the user."""
    return [position for position, result in enumerate(results, start=1) if not result.passes]


def gate_options(options: List[MedicalPlanOption], reading: BudgetReading, evidence: Any) -> GatedOptions:
    """Gate every option, write each one's own note, and decide whether the run stops.

    The run stops only when no option passes. Then an over-budget option makes
    it a review (the user may approve that plan); otherwise it is a currency
    stop. Otherwise the first passing option is the default plan and the
    blocked ones are marked by their notes (selecting one is gated again).
    Mutates the options' brief_description (the same place the W2-3 note went).
    """
    results = [budget_gate(option, reading, evidence) for option in options]
    notes = [result.note for result in results]
    blocked = blocked_positions(results)
    passing = [position for position, result in enumerate(results) if result.passes]

    def first(state: GateState) -> Optional[int]:
        return next((i for i, r in enumerate(results) if r.state is state), None)

    if passing:
        selected, workflow = passing[0], {"status": WorkflowStatus.ACTIVE}
    elif (over := first(GateState.OVER_TOLERANCE)) is not None:
        result = results[over]
        # The stopped plan's note is the stop message (unchanged W2-3 wording).
        notes[over] = message = (f"{over_note(result.cost, result.cost_currency, result.budget, result.budget_currency, result.over)}"
                                 f" {REVIEW_TAIL}")
        selected, workflow = over, dict(
            status=WorkflowStatus.NEEDS_REVIEW, error=message, recoverable=True,
            details={"code": BUDGET_REVIEW_CODE, "option_position": over + 1, "blocked_positions": blocked})
    elif (mismatch := first(GateState.CURRENCY_MISMATCH)) is not None:
        result = results[mismatch]
        selected, workflow = mismatch, dict(
            status=WorkflowStatus.NEEDS_INPUT, recoverable=True,
            error=currency_mismatch_message(result.budget_currency, result.cost_currency),
            details={"code": "budget_currency_mismatch", "blocked_positions": blocked})
    else:
        selected, workflow = 0, dict(
            status=WorkflowStatus.NEEDS_INPUT, recoverable=True,
            error=currency_unknown_message(results[0].budget_currency),
            details={"code": "budget_currency_unknown", "blocked_positions": blocked})

    for option, note in zip(options, notes):
        if note:
            option.brief_description = f"{note} {option.brief_description or ''}".strip()
    return GatedOptions(results, options[selected], workflow)


def _plan_cost(plan: MedicalPlanOption) -> Tuple[Optional[float], str]:
    cost = plan.estimated_cost
    if cost is None:
        return None, "USD"
    # Midpoint of the quoted range, same convention as the budget tool.
    return (cost.min + cost.max) / 2.0, cost.currency


def check_budget(plan: MedicalPlanOption, profile: Optional[UserProfile]) -> Optional[str]:
    """Return a user-facing budget note, or None if the plan fits.

    The caller decides what to do with it; this function only compares.
    """
    trip = profile.current_trip if profile else None
    budget, budget_currency = budget_ceiling(trip.estimated_budget if trip else None)
    cost, cost_currency = _plan_cost(plan)

    if not budget or cost is None:
        return None
    if budget_currency != cost_currency:
        # Conversion is not wired in yet, so don't guess.
        return None
    if cost <= budget:
        return None

    over = cost / budget - 1
    return (
        f"Estimated treatment cost is about {cost:,.0f} {cost_currency}, "
        f"{over:.0%} above your budget of {budget:,.0f} {budget_currency}."
    )


def _prepare_medical_inputs(state: AgentState) -> dict:
    user_profile = state.get("user_profile")
    if not user_profile:
        raise ValueError("Missing user profile.")

    user_input = state.get("user_input")
    if not user_input and state.get("messages"):
        user_input = getattr(state["messages"][-1], "content", None)
    if not user_input:
        user_input = "Plan a general medical checkup based on my profile."

    profile_json = (
        # Identifiers have no planning use, so they stay out of the prompt.
        user_profile.model_dump_json(indent=2, exclude={"user_id", "session_id"})
        if hasattr(user_profile, "model_dump_json")
        else str(user_profile)
    )

    prompt_content = f"""
    [USER REQUEST]
    {user_input}

    [USER PROFILE CONTEXT]
    {profile_json}
    """
    return {"messages": [HumanMessage(content=prompt_content)]}


OPERATION = "medical"
NO_OPTIONS = "The planner did not return any treatment options."


def requested_treatment(state: AgentState) -> str:
    """The treatment the user asked for (IC-1): the selected medical purpose when it names a procedure,
    else the user's request text. Never model output."""
    profile = state.get("user_profile")
    trip = getattr(profile, "current_trip", None)
    purpose = getattr(trip, "medical_purpose", None) or getattr(profile, "medical_purpose", None)
    if purpose and not treatment_identity.signature(purpose).empty:
        return str(purpose)
    text = state.get("user_input")
    if not text and state.get("messages"):
        text = getattr(state["messages"][-1], "content", None)
    return str(text or purpose or "")


def clinic_city_filter(state: AgentState, options, app_config):
    """IC-2: (kept options, stop message or None). Stamps each option's location_check; with no city requested
    nothing is checked or changed."""
    requested, source = intent_sovereignty.requested_city(state.get("user_profile"), state.get("user_input"))
    if not requested:
        return options, None
    places = intent_sovereignty.hospital_places(getattr(getattr(app_config, "storage", None), "db_dir", None))
    kept, removed = [], []
    for option in options:
        ref = getattr(getattr(option, "catalogue_match", None), "hospital", None)
        kb_place, kb_ok = places.get(ref.entity_id, (None, False)) if ref is not None else (None, False)
        location = option.clinic_location
        if intent_sovereignty.resolve_place(location) is None:
            location = f"{location} {option.clinic_name}"
        record = intent_sovereignty.location_check(requested, option_location=location, kb_place=kb_place,
                                                   kb_verified=kb_ok, kb_entity_id=ref.entity_id if ref else None)
        record["requested_source"] = source
        option.location_check = record
        if record["outcome"] in (intent_sovereignty.MISMATCH, intent_sovereignty.CONFLICT):
            removed.append(record)
            continue
        if record["outcome"] == intent_sovereignty.UNRESOLVED:
            note = intent_sovereignty.UNRESOLVED_CITY_NOTE.format(reason=record["reason"])
            option.brief_description = f"{note} {option.brief_description or ''}".strip()
        kept.append(option)
    if removed:
        logging.warning("IC-2 removed %d plan option(s) outside %s: %s", len(removed), requested,
                        sorted({r["reason"] for r in removed}))
    if not kept:
        return [], intent_sovereignty.city_mismatch_message(requested, removed)
    return kept, None


# Why a planner run ended without options (production-readiness sprint, 2026-12-04). The user-facing text is
# unchanged (NO_OPTIONS); the code goes to the workflow details, the log and the run report, so an empty plan is no
# longer one undifferentiated failure. Codes only; no model text is recorded.
NO_OPTIONS_STRUCTURED_OUTPUT_MISSING = "no_options_structured_output_missing"
NO_OPTIONS_WITHOUT_KB_LOOKUP = "no_options_without_kb_lookup"
NO_OPTIONS_ABSTAINED_NO_APPROVED_EVIDENCE = "no_options_abstained_no_approved_evidence"
NO_OPTIONS_DESPITE_EVIDENCE = "no_options_despite_evidence"
KB_TOOL_NAME = "medical_knowledge_base"


def no_options_cause(output, messages) -> str:
    """Classify an empty planner result from the run's own messages:

    * no structured response at all: a structured-output (format) failure;
    * the planner never consulted the knowledge base: a planner-behaviour problem;
    * every knowledge-base lookup returned no usable record (none matched, or all were withheld by data
      governance): an abstention for lack of approved evidence, which is the expected outcome with an empty live KB;
    * at least one lookup returned records and still no option: a planning-quality problem.
    """
    if output is None:
        return NO_OPTIONS_STRUCTURED_OUTPUT_MISSING
    matches = []
    for message in messages or []:
        if getattr(message, "type", None) != "tool" or getattr(message, "name", None) != KB_TOOL_NAME:
            continue
        try:
            payload = json.loads(message.content) if isinstance(message.content, str) else {}
        except ValueError:
            payload = {}
        total = payload.get("total_matches") if isinstance(payload, dict) else None
        matches.append(total if isinstance(total, int) else len(payload.get("results") or [])
                       if isinstance(payload, dict) else 0)
    if not matches:
        return NO_OPTIONS_WITHOUT_KB_LOOKUP
    return NO_OPTIONS_ABSTAINED_NO_APPROVED_EVIDENCE if not any(matches) else NO_OPTIONS_DESPITE_EVIDENCE


def prohibited_provider_filter(options):
    """Data governance (2026-12-02): (kept options, number removed). An option whose clinic is a prohibited provider is
    removed, whatever the model or the KB said; other text naming one is replaced by a marker. Nothing is substituted.
    Options for other providers are untouched."""
    kept, removed = [], 0
    for option in options:
        if any(data_governance.names_prohibited_provider(getattr(option, f, None))
               for f in ("clinic_name", "clinic_location")):
            removed += 1
            continue
        for field in ("treatment_name", "brief_description", "visa_notes"):
            value = getattr(option, field, None)
            if data_governance.names_prohibited_provider(value):
                setattr(option, field, data_governance.WITHHELD_TEXT)
        kept.append(option)
    return kept, removed


def restricted_provider_label(options) -> int:
    """Data governance (2026-12-04): label, never remove, an option whose clinic is a RESTRICTED provider (records
    excluded pending rights clearance). Prohibited providers are removed earlier by prohibited_provider_filter. The
    label is system-owned text prepended once to brief_description. Returns the number labelled."""
    labelled = 0
    for option in options:
        if any(data_governance.names_restricted_provider(getattr(option, f, None))
               for f in ("clinic_name", "clinic_location")):
            text = getattr(option, "brief_description", None) or ""
            if not text.startswith(data_governance.RESTRICTED_PROVIDER_NOTE):
                option.brief_description = f"{data_governance.RESTRICTED_PROVIDER_NOTE} {text}".strip()
            labelled += 1
    return labelled


def treatment_intent_filter(options, requested: str):
    """IC-1: keep only options whose treatment (and stamped catalogue treatment) is not a different procedure
    from the requested one. Returns (kept options, verdicts of the removed ones). Undetermined options stay."""
    kept, removed = [], []
    for option in options:
        ref = getattr(getattr(option, "catalogue_match", None), "treatment", None)
        names = [getattr(option, "treatment_name", None)] + ([ref.name] if ref is not None else [])
        bad = [v for v in (treatment_identity.compare(requested, n) for n in names if n)
               if v.outcome == treatment_identity.INCOMPATIBLE]
        (removed.extend(bad) if bad else kept.append(option))
    return kept, removed


def _attempt_limit(config: RunnableConfig) -> int:
    """`max_retries` (configurable) may lower the attempt limit, never raise it above MAX_ATTEMPTS (OD-4)."""
    value = (config or {}).get("configurable", {}).get("max_retries", MAX_ATTEMPTS)
    try:
        return min(max(int(value), 1), MAX_ATTEMPTS)
    except (TypeError, ValueError):
        return MAX_ATTEMPTS


def create_medical_subgraph(config: AppConfig):
    # Call-time fallback (graph/runtime_fallback.py): agents for other models are built only when used.
    role_agents = planner_agents(config, create_medical_agent(config), create_medical_agent)
    # The planner node's own `config` argument is LangGraph's RunnableConfig.
    app_config = config

    async def node_medical_reserve(state: AgentState) -> dict:
        """Count the attempt in state (checkpointed) before it runs (OD-4)."""
        return await reserve_attempt(state, OPERATION)

    async def _medical_attempt(state: AgentState, config: RunnableConfig, medical_agent) -> dict:
        """One attempt: exactly one agent call under its own deadline.

        Only a transient provider failure is retried (by routing back to the
        reservation). Invalid input and an empty result are deterministic and
        are not retried.
        """
        limit = _attempt_limit(config)

        try:
            agent_input = _prepare_medical_inputs(state)
        except ValueError as e:
            update, _ = settle_attempt(state, OPERATION, kind=FailureKind.TERMINAL, message=str(e))
            return {**update, **update_workflow(state, stage=STAGE, error=str(e))}

        # W2-3: a budget that was supplied but can't be used stops here, before
        # any model call; it is the user's input to fix, so it is not retried.
        profile = state.get("user_profile")
        if not isinstance(profile, UserProfile):
            profile = None
        trip = profile.current_trip if profile else None
        reading = validate_budget(trip.estimated_budget if trip else None)
        if reading.state == BUDGET_INVALID:
            message = invalid_budget_message(reading)
            update, _ = settle_attempt(state, OPERATION, kind=FailureKind.TERMINAL, message="invalid budget")
            return {**update, **update_workflow(
                without_budget_stops(state), stage=STAGE, status=WorkflowStatus.NEEDS_INPUT,
                error=message, recoverable=True, details={"code": "budget_invalid"})}

        allowed, _ = attempt_allowed(state, OPERATION)
        if not allowed:
            update, _ = settle_attempt(state, OPERATION, kind=FailureKind.TERMINAL, message="retry budget exhausted")
            return {**update, **update_workflow(state, stage=STAGE, recoverable=True,
                                                error="Medical planning failed: the retry budget is exhausted")}

        # WS-F: the exception text (provider errors, internals) goes to the log
        # only; the user-visible error names no internals.
        try:
            response = await run_attempt(lambda: medical_agent.ainvoke(agent_input))
        except Exception as e:
            logging.exception("Medical planning attempt failed")
            update, will_retry = settle_attempt(state, OPERATION, error=e, max_attempts=limit)
            if will_retry:
                return update
            suffix = failure_suffix({**state, **update}, OPERATION)
            if classify(e).reason is FailureReason.TOOL_LIMIT:
                # Engineering completion: say what happened (no matching evidence within the
                # tool-call limit) instead of "internal error"; nothing was planned or invented.
                return {**update, **update_workflow(state, stage=STAGE, recoverable=True,
                                                    error=f"Medical planning failed: {TOOL_LIMIT_FAILURE}{suffix}",
                                                    details={"code": TOOL_LIMIT_CODE})}
            return {**update, **update_workflow(state, stage=STAGE, recoverable=True,
                                                error=f"Medical planning failed: {INTERNAL_FAILURE}{suffix}")}

        update: dict = {}
        patch = collect_profile_patch(response.get("messages", []))
        if patch is not None:
            update["user_profile"] = patch

        output = response.get("structured_response")
        raw_options = getattr(output, "medical_plan_options", None)
        if not raw_options:
            cause = no_options_cause(output, response.get("messages", []))
            logging.warning("No structured medical options (cause: %s)", cause)
            settled, _ = settle_attempt(state, OPERATION, kind=FailureKind.TERMINAL, message=NO_OPTIONS)
            update.update(settled)
            update.update(update_workflow(state, stage=STAGE, error=NO_OPTIONS, recoverable=True,
                                          details={"code": cause}))
            return update

        # Right after parsing, while model_fields_set still says what the
        # output contained: record whether each plan supplied its recovery
        # days (S6-B1). Overwrites any value the model sent for the flag.
        options = [stamp_recovery_provenance(option) for option in raw_options]
        # E-4: which knowledge-base hospital and treatment each plan matches
        # (system-owned; the model's own provenance field is not used).
        stamp_catalogue_match(options, load_catalogue(app_config))
        # 2026-12-06: the planner's own provenance and evidence ids are claims; kept for audit, never read as sources.
        options = [quarantine_source_claims(option) for option in options]
        # Data governance (2026-12-02): an option at a prohibited provider is withheld before any other check; with
        # none left the step stops and says why. No other hospital is substituted.
        options, withheld = prohibited_provider_filter(options)
        if withheld:
            logging.warning("Data governance withheld %d plan option(s) at a prohibited provider", withheld)
        labelled = restricted_provider_label(options)
        if labelled:
            logging.warning("Data governance labelled %d plan option(s) at a restricted provider", labelled)
        if not options:
            settled, _ = settle_attempt(state, OPERATION, kind=FailureKind.TERMINAL, message="prohibited provider")
            update.update(settled)
            # Same stop as IC-1: the reason is the proposal's message to the user (not a "missing details" draft).
            update.update(update_workflow(state, stage=STAGE, error=data_governance.PROHIBITED_OPTIONS_MESSAGE,
                                          recoverable=True, details={"code": data_governance.PROHIBITED_PROVIDER_CODE}))
            return update
        # IC-1 (2026-12-02): an option for a different procedure than the one asked for is removed here,
        # deterministically, whatever the model or the KB returned; nothing is substituted.
        options, removed = treatment_intent_filter(options, requested_treatment(state))
        if removed:
            logging.warning("IC-1 removed %d plan option(s) for a different treatment: %s",
                            len(removed), sorted({v.reason for v in removed}))
        if not options:
            message = treatment_identity.mismatch_message(requested_treatment(state), removed)
            settled, _ = settle_attempt(state, OPERATION, kind=FailureKind.TERMINAL, message="treatment mismatch")
            update.update(settled)
            update.update(update_workflow(state, stage=STAGE, error=message, recoverable=True,
                                          details={"code": treatment_identity.MISMATCH_CODE}))
            return update
        # IC-2 (2026-12-02): a clinic outside the user's chosen medical city is removed (a KB record's city wins
        # over the planner's text; a disagreement is a conflict); one without usable location evidence is kept
        # but marked unresolved, never shown as matching. With none left the step stops; nothing is substituted.
        options, city_stop = clinic_city_filter(state, options, app_config)
        if city_stop is not None:
            settled, _ = settle_attempt(state, OPERATION, kind=FailureKind.TERMINAL, message="clinic city mismatch")
            update.update(settled)
            update.update(update_workflow(state, stage=STAGE, status=WorkflowStatus.NEEDS_INPUT, error=city_stop,
                                          recoverable=True, details={"code": intent_sovereignty.CITY_MISMATCH_CODE}))
            return update
        # Same moment, same reason: which plans stated their cost currency (E-2.1).
        update["currency_evidence"] = {MEDICAL: medical_currency_record(options)}
        settled, _ = settle_attempt(state, OPERATION)
        update.update(settled)

        update["medical_plan_options"] = options
        gated = gate_options(options, reading, update["currency_evidence"])
        update["final_selected_medical_plan"] = gated.selected
        # A budget stop or review from an earlier run no longer applies once the plans are checked.
        update.update(update_workflow(without_budget_stops(state), stage=STAGE, **gated.workflow))
        return update

    async def node_medical_planner(state: AgentState, config: RunnableConfig) -> dict:
        """Choose the agent for this attempt (primary, or a VERIFIED call-time fallback), then run it once."""
        _, record = attempt_allowed(state, OPERATION)
        agent, decision = role_agents.for_attempt(record)
        if decision.use_fallback:
            logging.warning("medical attempt %s uses call-time fallback %s/%s (%s)", record.attempts,
                            decision.provider, decision.model_id, decision.reason)
        update = await _medical_attempt(state, config, agent)
        primary = role_agents.candidates[0] if role_agents.candidates else (None, None)
        return mark_fallback(update, OPERATION, record, decision, primary)

    workflow = StateGraph(AgentState)
    workflow.add_node("reserve", node_medical_reserve)
    workflow.add_node("planner", node_medical_planner)
    workflow.add_edge(START, "reserve")
    workflow.add_edge("reserve", "planner")
    workflow.add_conditional_edges("planner", route_retry(OPERATION, "reserve"), ["reserve", END])
    return workflow.compile()
