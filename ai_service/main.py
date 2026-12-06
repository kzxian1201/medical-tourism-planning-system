# ai_service/main.py
import sys
import asyncio
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import os
import re
import json
import logging
import traceback
from contextlib import asynccontextmanager
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import langsmith
from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ValidationError

from ai_service.src.agentic.callbacks import RunReportHandler, model_call_budget, run_reports_enabled
from ai_service.src.agentic.cost_guard import cost_guard_from_env
from ai_service.src.agentic.graph.checkpointing import require_cost_guard
from ai_service.src.agentic.decision_trace import decision_trace
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.demo.scenario import SCENARIO_ID
from ai_service.src.agentic.demo.scripted_agents import assert_demo_ready
from ai_service.src.agentic.env import app_env
from ai_service.src.agentic.policies import data_governance
from ai_service.src.agentic.graph.server import GraphServer
from ai_service.src.agentic.graph.subgraphs.medical_subgraph import invalid_budget_message, validate_budget
from ai_service.src.agentic.graph.workflow_state import (BUDGET_REVIEW_CODE, budget_review, budget_stop_message,
                                                         open_budget_review, status_of, update_workflow,
                                                         without_budget_stops, workflow_of)
from ai_service.src.agentic.policies.budget_gate import BudgetGateResult, GateState, budget_gate
from ai_service.src.agentic.policies.clinical_boundary import ClinicalBoundaryDecision, check_clinical_boundary
from ai_service.src.agentic.policies.intent_sovereignty import CITY_MISMATCH_CODE
from ai_service.src.agentic.models import NextStepRequest, UserProfile
from ai_service.src.agentic.models.api import (
    ErrorEvent,
    InterruptEvent,
    InterruptPayload,
    InterruptedEvent,
    ResultEvent,
    SessionCreated,
    StatusEvent,
    TokenEvent,
)
from ai_service.src.agentic.models.common import ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.medical_recovery import RecoveryOutcome, medical_recovery_note
from ai_service.src.agentic.models.proposal import FinalProposal
from ai_service.src.agentic.models.verification import (
    ReasonCategory,
    VerificationDecision,
    is_pass_for,
    option_id,
    system_incomplete,
)
from ai_service.src.agentic.models.workflow import WorkflowStage
from ai_service.src.agentic.session_registry import SessionHandle, SessionNotFound
from ai_service.src.agentic.session_runs import Run, RunManager, RunState, SessionBusy, fence_checkpointer
from ai_service.src.auth import AuthSettings, VerifiedIdentity, current_identity
from ai_service.src.auth.firebase_verifier import FirebaseTokenVerifier
from ai_service.src.rate_limit import (ACTIVE_RUN_MESSAGE, Limiter, RatePolicy, RequestLimitMiddleware, check_user_rate,
                                       per_user, too_many)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

STAGE_MESSAGES = {
    "medical_dept": "Reviewing hospitals and treatment options...",
    "travel_dept": "Searching flights and hotels...",
    "logistics_dept": "Arranging ground transport and local services...",
    "finalize": "Putting the final plan together...",
    "close_early": "Wrapping up...",
}


def _keep_tracing_off() -> None:
    """Tracing sends prompts to a third party: off unless GOCARE_TRACING asks for it (AUTH-OD-20).

    agentic.env clears two of the four variables LangSmith reads, and LangSmith
    caches what it reads, so the switch that outranks the environment is set too.
    """
    from ai_service.src.agentic import tracing_config
    status = tracing_config.external_tracing_status()
    if status["external_allowed"]:
        # Master sprint: external tracing only through the redacting client (shapes and safe metadata only).
        langsmith.configure(client=tracing_config.redacting_client(), enabled=True)
        logger.warning("External LangSmith tracing ON (redacted; langsmith %s)", status["langsmith_version"])
        return
    if os.getenv("GOCARE_TRACING", "").strip().lower() in {"1", "true", "yes", "on"}:
        logger.warning("GOCARE_TRACING requested but external tracing stays off: %s", ", ".join(status["blockers"]))
    tracing_config.force_off()
    langsmith.configure(enabled=False)


def _run_limit_seconds() -> float:
    """GOWELL_RUN_LIMIT_SECONDS (default 900, the existing supervisor limit). Live runs to the first pause were
    measured at up to 118 s (2026-12-05), so a 120 s limit would cut real runs; lower it only with that in mind."""
    from ai_service.src.agentic.session_runs import RUN_LIMIT_SECONDS
    raw = os.getenv("GOWELL_RUN_LIMIT_SECONDS", "").strip()
    try:
        value = float(raw) if raw else float(RUN_LIMIT_SECONDS)
    except ValueError:
        raise ValueError("GOWELL_RUN_LIMIT_SECONDS must be a number of seconds") from None
    if not 30 <= value <= RUN_LIMIT_SECONDS:
        raise ValueError(f"GOWELL_RUN_LIMIT_SECONDS must be between 30 and {RUN_LIMIT_SECONDS}")
    return value


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        # 2026-12-05: an unknown GOCARE_ENV/ENV stops start-up first, as an auth configuration error (the
        # agentic side no longer treats it as development either).
        from ai_service.src.auth.settings import strict_environment
        strict_environment()
        logger.info("Starting GoWell MY AI service (env=%s)", app_env())
        # 2026-12-05: request limits (process-local; ai_service/src/rate_limit.py). A malformed limit stops start-up.
        app.state.rate_limiter = Limiter(RatePolicy.from_env())
        _keep_tracing_off()
        config = AppConfig.from_env()
        config.validate()
        if config.demo_mode:
            # E-5.0: refuses production and checks all four scripted agents
            # build; any failure stops startup (no fallback to live models).
            logger.warning(assert_demo_ready())

        # After AppConfig, so values from .env are checked too. There is no
        # setting that turns authentication off; a missing project id stops here.
        auth_settings = AuthSettings.from_env()

        # Production-readiness sprint (2026-12-04): no production start with unbounded model spend.
        require_cost_guard(cost_guard_from_env() is not None, config.demo_mode)
        # 2026-12-05 unified evaluation sprint: a named GOWELL_RUNTIME_PROFILE must be known and satisfied, or
        # start-up stops. The identity (fixed vocabulary, no secrets) is logged and shown on /health.
        from ai_service.src.agentic.runtime_profile import validate as validate_runtime_profile
        runtime_identity = validate_runtime_profile(config)
        logger.info("Runtime profile=%s execution=%s tools=%s models=%s live_approved_records=%s",
                    runtime_identity.profile, runtime_identity.execution, runtime_identity.tool_state,
                    runtime_identity.model_states, runtime_identity.dataset_live_approved)

        server = GraphServer(config)
        await server.initialize()

        app.state.graph_server = server
        app.state.session_registry = server.create_session_registry()
        fence_checkpointer(server.checkpointer)
        app.state.runs = RunManager(limit=_run_limit_seconds())
        app.state.token_verifier = FirebaseTokenVerifier(auth_settings)
        app.state.config = config
        app.state.runtime_identity = runtime_identity
        logger.info("Service ready")
        yield
    except Exception:
        logger.exception("Startup failed")
        raise
    finally:
        runs = getattr(app.state, "runs", None)
        app.state.runs = None
        if runs is not None:
            # Before the checkpoint store goes away.
            await runs.shutdown()
        verifier = getattr(app.state, "token_verifier", None)
        app.state.token_verifier = None
        app.state.session_registry = None
        if isinstance(verifier, FirebaseTokenVerifier):
            verifier.close()
        if getattr(app.state, "graph_server", None):
            await app.state.graph_server.shutdown()
        logger.info("Service stopped")


app = FastAPI(title="GoWell MY API", version="3.0.0", lifespan=lifespan)

cors_origins = os.getenv("CORS_ORIGINS")
if cors_origins:
    allow_origins = [origin.strip() for origin in cors_origins.split(",") if origin.strip()]
else:
    allow_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]

# Request limits inside CORS, so a 429/413 still carries the CORS headers the browser needs to read it.
app.add_middleware(RequestLimitMiddleware, public_paths=("/health",))
app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Every route here needs a verified caller. Routes are added to this router, not
# to `app`; /health is the only public one (test_route_inventory checks it).
api = APIRouter(dependencies=[Depends(current_identity)])


def _session_store_state() -> str:
    registry = getattr(app.state, "session_registry", None)
    if registry is None:
        return "not_ready"
    ping = getattr(registry, "ping", None)
    if ping is None:
        return "memory"
    try:
        return "ready" if ping() else "unavailable"
    except Exception:                                   # noqa: BLE001 - reported as one word, logged without detail
        logger.warning("Session store health check failed")
        return "unavailable"


@app.get("/health")
async def health_check():
    server_ready = getattr(app.state, "graph_server", None) is not None and app.state.graph_server.graph is not None
    # E-5B B1: the running service's actual mode, so the frontend can disclose
    # demo mode. Only a flag and the public scenario id; never configuration
    # values, keys or paths. null while the service has not started.
    config = getattr(app.state, "config", None)
    demo_mode = bool(config.demo_mode) if server_ready and config is not None else None
    # Production-readiness sprint (2026-12-04): the session store's state, as one word. A durable store is pinged
    # (SELECT 1, short timeout); its error text, address and credentials are never returned.
    store = _session_store_state()
    identity = getattr(app.state, "runtime_identity", None)
    return {
        "status": ("degraded" if store == "unavailable" else "ok") if server_ready else "initializing",
        "environment": app_env(),
        "components": {"graph_engine": "ready" if server_ready else "not_ready", "session_store": store},
        "demo_mode": demo_mode,
        "scenario_id": SCENARIO_ID if demo_mode else None,
        # 2026-12-05: runtime profile identity (profile, execution kind, tool state): fixed words, never config values.
        "runtime": identity.public() if server_ready and identity is not None else None,
    }


# ---------------------------------------------------------------------------
# Stream events
# ---------------------------------------------------------------------------

def sse(event: BaseModel) -> str:
    """Every event the user receives passes here: the one output boundary. Any text value naming a prohibited
    provider is replaced by a visible marker; one naming a restricted provider is labelled. An event naming neither
    is sent byte for byte as before.
    """
    body = event.model_dump_json()
    # Unified 2026-12-04: the same normalised matcher as the KB and the planner (case, spacing and punctuation
    # variants); restricted providers are labelled (links replaced), prohibited ones withheld.
    if data_governance.provider_mentions(body):
        guarded, withheld, labelled = data_governance.guard_output(json.loads(body))
        if withheld or labelled:
            logger.warning("Data governance withheld %d and labelled %d value(s) in an outgoing %s",
                           withheld, labelled, type(event).__name__)
            body = json.dumps(guarded, ensure_ascii=False, separators=(",", ":"))
        if data_governance.PROHIBITED in data_governance.provider_mentions(body):
            # Fail closed: a prohibited name survived (e.g. in a free-form key); the whole event is withheld.
            logger.error("Data governance withheld a whole outgoing %s", type(event).__name__)
            body = ErrorEvent(content=data_governance.WITHHELD_TEXT).model_dump_json()
    return f"data: {body}\n\n"


def guarded_token_event(stream_guard: "data_governance.ProviderStreamGuard", event: BaseModel) -> Optional[BaseModel]:
    """A token event after the split-fragment guard (2026-12-04): None while a possible provider-name prefix is
    held back, so a name split across tokens is still caught by the guard."""
    if not isinstance(event, TokenEvent):
        return event
    text = stream_guard.feed(event.content)
    return TokenEvent(content=text) if text else None


def top_level_node(metadata: Dict[str, Any]) -> str:
    """The main-graph node an event belongs to ('medical_dept' for 'medical_dept:<id>|planner:<id>|...')."""
    namespace = metadata.get("langgraph_checkpoint_ns") or metadata.get("checkpoint_ns") or ""
    return namespace.split("|", 1)[0].split(":", 1)[0] if namespace else ""


def _translate_graph_event(event: Dict[str, Any]) -> Optional[BaseModel]:
    """Map a LangGraph astream_events item to something the UI shows.

    Results and interrupts are not taken from here: they are read from the
    checkpoint once the run stops, so each is sent exactly once.
    """
    kind, name = event.get("event"), event.get("name")

    if kind == "on_chain_start" and name in STAGE_MESSAGES:
        return StatusEvent(content=STAGE_MESSAGES[name])

    if kind == "on_tool_start":
        return StatusEvent(content=f"Using {name.replace('_', ' ')}...")

    if kind == "on_chat_model_stream":
        metadata = event.get("metadata", {}) or {}
        node = metadata.get("langgraph_node", "")
        chunk = event.get("data", {}).get("chunk")
        content = getattr(chunk, "content", None)
        # Department agents return structured output; their raw tokens are
        # JSON fragments, not chat text, and a failed attempt's fragments must
        # never reach the user (model switching / retry safety, 2026-12-03).
        # Inside a subgraph the agent's model node is labelled "model", so the
        # department is read from the outermost checkpoint namespace segment.
        if (node not in STAGE_MESSAGES and top_level_node(metadata) not in STAGE_MESSAGES
                and isinstance(content, str) and content.strip()):
            return TokenEvent(content=content)

    return None


# ---------------------------------------------------------------------------
# Reading state
# ---------------------------------------------------------------------------

def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _travel_lists(state: Dict[str, Any]) -> Tuple[List[Any], List[Any]]:
    travel = state.get("travel_options")
    return list(_get(travel, "flight_suggestions") or []), list(_get(travel, "accommodation_suggestions") or [])


def _logistics_items(state: Dict[str, Any]) -> List[Any]:
    plan = state.get("logistics_plan")
    items: List[Any] = []
    for field in ("additional_local_services_suggestions", "dietary_recommendations", "leisure_activity_suggestions"):
        items.extend(_get(plan, field) or [])
    return items


def _paused_payload(next_node: str, state: Dict[str, Any]) -> InterruptPayload:
    """The graph stopped before `next_node`; show what was produced before it."""
    if next_node == "travel_dept":
        return InterruptPayload(planning_type="medical_plans", output=state.get("medical_plan_options") or [])
    if next_node == "logistics_dept":
        flights, hotels = _travel_lists(state)
        return InterruptPayload(planning_type="travel_arrangements", output=[*flights, *hotels])
    if next_node == "finalize":
        # Logistics suggestions are free-form dicts. Validating them against the
        # option Union turns almost any dict into a MedicalPlanOption with
        # "Unknown" defaults (all its fields are optional), so the frontend would
        # see neither their names nor their ids. A plain dict is already a valid
        # member of that Union, so the items are sent exactly as produced.
        return InterruptPayload.model_construct(
            planning_type="travel_logistics", output=list(_logistics_items(state)), message=None)
    raise ValueError(f"No approval step defined before {next_node}")


def _interrupted_event(next_node: str) -> BaseModel:
    """The last run stopped inside a step instead of at an approval pause (NF-25).

    Nothing is approved or skipped: the options of that step do not exist yet,
    so it has to be run again, which the user asks for with the ordinary redo.
    """
    if next_node == "medical_dept":
        return InterruptedEvent(step="medical_dept", content=INTERRUPTED_NOTE)
    return ErrorEvent(content=INTERRUPTED_RESTART_NOTE)


def _early_stop_payload(state: Dict[str, Any], proposal: FinalProposal) -> Optional[InterruptPayload]:
    """A run that ended early but can carry on once the user answers.

    Returns None when the proposal is final (finished, refused or failed).
    """
    status = status_of(state)
    verdict = _pending_travel_verdict(state)
    if verdict is not None and status == WorkflowStatus.NEEDS_REVIEW:
        reason = verdict.feedback or "no reason given"
        if verdict.decision == VerificationDecision.HUMAN_REVIEW:
            # Needs the hospital or a professional, not a click from the
            # user, so it ends here as a NEEDS_REVIEW proposal.
            return None
        flights, hotels = _travel_lists(state)
        recovery_note = medical_recovery_note(verdict)
        if recovery_note is not None:
            # The deterministic recovery check stopped it (S6-B1): retrying the
            # check or regenerating travel options cannot change that.
            incomplete = getattr(verdict.medical_recovery, "outcome", None) is RecoveryOutcome.INCOMPLETE
            return InterruptPayload(planning_type="travel_arrangements", output=[*flights, *hotels],
                                    message=recovery_note, recovery_stop="incomplete" if incomplete else None)
        if verdict.decision == VerificationDecision.REVISE:
            message = (f"The flight and hotel need changes before going further: {reason}. "
                       "Regenerate the travel options, and say what to change if you like.")
        else:
            message = (f"Verification of these flight and hotel options did not finish ({reason}). "
                       "Retry the verification; nothing has been approved yet.")
        return InterruptPayload(planning_type="travel_arrangements", output=[*flights, *hotels], message=message)

    if proposal.status == ProposalStatus.NEEDS_REVIEW and status == WorkflowStatus.NEEDS_REVIEW:
        note = _get(state.get("final_selected_medical_plan"), "brief_description")
        return InterruptPayload(
            planning_type="medical_plans",
            output=state.get("medical_plan_options") or [],
            message=note or "The selected treatment is well above your budget.",
        )
    budget_stop = budget_stop_message(state)
    if proposal.status == ProposalStatus.DRAFT and budget_stop is not None:
        # W2-3: the medical step stopped because the profile budget can't be used.
        # No options are offered: the fix is on the profile, not a choice here.
        return InterruptPayload(planning_type="medical_plans", output=[], message=budget_stop, medical_stop="budget")
    if proposal.status == ProposalStatus.DRAFT and _medical_stop(state) == "city_mismatch":
        # 2026-12-06: the IC-2 city stop is a medical-step stop, not a travel pause. It used to be sent as an empty
        # travel step, so the composer offered a travel redo for a trip with no treatment.
        return InterruptPayload(planning_type="medical_plans", output=[], medical_stop="city_mismatch",
                                message=proposal.next_steps[0] if proposal.next_steps else REDO_AT_CITY_STOP)
    if proposal.status == ProposalStatus.DRAFT:
        return InterruptPayload(
            planning_type="travel_arrangements",
            output=[],
            message=proposal.next_steps[0] if proposal.next_steps else None,
        )
    return None


# ---------------------------------------------------------------------------
# User decisions (select an option / redo a step)
# ---------------------------------------------------------------------------

def _pending_travel_verdict(state: Dict[str, Any]):
    """The travel verdict that stops the plan, else None.

    Only a PASS the system accepted for exactly the selected flight and hotel
    (is_pass_for) counts as passed. No verdict at all is not a pending travel
    review: travel was not verified yet (e.g. over budget before travel, or
    nothing planned), so those flows are unchanged.

    A verdict that says PASS but was never accepted for this pair (a session
    saved before P0-1, a PASS for another pair, an accepted BLOCK) is shown as
    not verified, so the user is asked to retry the check rather than shown
    the over-budget choice. The stored verdict is not changed.
    """
    verdict = state.get("travel_verification")
    if verdict is None or is_pass_for(verdict, state.get("final_selected_flight"),
                                      state.get("final_selected_accommodation")):
        return None
    if verdict.decision == VerificationDecision.PASS:
        return system_incomplete(ReasonCategory.NOT_VERIFIED,
                                 "the selected flight and hotel have no accepted verification")
    return verdict


def _parse_user_decision(user_input: str) -> Optional[Dict[str, Any]]:
    try:
        decision = json.loads(user_input)
    except (TypeError, ValueError):
        return None
    if isinstance(decision, dict) and decision.get("type") in ("select", "redo"):
        return decision
    return None


class InvalidDecision(ValueError):
    """A choice that cannot apply to the step the plan is waiting on.

    Raised before anything is written, so a rejected choice leaves the plan
    exactly as it was. The message is shown to the user.
    """


class InvalidProfileInput(ValueError):
    """Profile data from the request that cannot be used (S6-B0: a malformed treatment date).

    Raised before the graph runs, so nothing is written. The message is shown to the user.
    """


class _Hold:
    """Returned for free text while a choice is pending: answer, but don't run the graph."""

    def __repr__(self) -> str:
        return "HOLD"


HOLD = _Hold()


class _StopHold:
    """Free text after the medical step stopped (budget or city stop, 2026-12-06). The run has ended, so the
    pending-choice HOLD above did not apply and the text used to start a new run on the stopped session (silent
    medical replanning). Nothing runs and nothing is written; the stop is shown again with STOP_HOLD_NOTE."""

    def __repr__(self) -> str:
        return "STOP_HOLD"


STOP_HOLD = _StopHold()
STOP_HOLD_NOTE = "Your message wasn't used: this plan stopped at the medical step and can't continue from a message."


class _ClinicalHold:
    """AG-11: free text asking for a clinical determination while a choice is pending. Nothing runs and
    nothing is written; the pause is shown again with the clinical-boundary message instead of HOLD_NOTE."""

    def __init__(self, decision: ClinicalBoundaryDecision):
        self.decision = decision

    def __repr__(self) -> str:
        return "CLINICAL_HOLD"


def _clinical_audit(where: str, decision: ClinicalBoundaryDecision) -> None:
    # Rule ids only: the user's text is never logged.
    logger.warning("Clinical boundary decision at %s: %s", where, decision.audit())
HOLD_NOTE = ("Your message wasn't taken as a choice. Pick one of the options shown, "
             "or use Regenerate to change them.")
REVIEW_PENDING = "The travel options are waiting on review; regenerate or retry the check instead."
# S6-B1 F1: a plan stopped by the deterministic recovery check is not a verifier
# review; another flight or hotel cannot change it, and neither can a retry.
RECOVERY_SELECTION_NOTE = "Choosing a different flight or hotel cannot change the recovery check result."
SESSION_NOT_FOUND = ("This planning session was not found on the server, so it can't be redone. "
                     "Please start a new plan.")
# NF-25: the last run ended inside a step.
INTERRUPTED_NOTE = ("Planning was interrupted before the hospital options were ready. Nothing was approved. "
                    "Use \"Run this step again\" to continue.")
INTERRUPTED_RESTART_NOTE = "Planning was interrupted and can't be continued safely. Please start a new plan."
APPROVAL_NODES = ("travel_dept", "logistics_dept", "finalize")
# Before these have run, the request has not passed the input guard.
UNGUARDED_NODES = ("__start__", "input_guard")


def _pending_step(state: Dict[str, Any], next_nodes: Tuple[str, ...]) -> Optional[str]:
    """Which choice the plan is waiting for, if any."""
    if "travel_dept" in next_nodes:
        return "medical"
    if "logistics_dept" in next_nodes:
        return "travel"
    if "finalize" in next_nodes:
        return "logistics"
    if next_nodes:
        return None
    if _pending_travel_verdict(state) is not None:
        return "travel_review"
    if open_budget_review(state) is not None:
        # Stopped over budget (keyed on the budget_review code, not on the
        # NEEDS_REVIEW status alone, N-2); choosing a plan anyway is the
        # user's approval.
        return "over_budget"
    return None


# ---------------------------------------------------------------------------
# P7-RM-24: the budget gate on every path that hands a medical plan to travel
# (card selection at the medical pause and at the over-budget stop, and a
# travel redo). The planner gates every option the same way.
# ---------------------------------------------------------------------------

REDO_AT_BUDGET_STOP = ("The budget check stopped this plan, so this step can't be redone. "
                       "Fix the budget on your Profile page and start a new plan, "
                       "or regenerate the hospital options.")
REDO_AT_BUDGET_REVIEW = ("This plan is waiting for your budget decision. Choose a hospital option to continue "
                         "with it, or regenerate the hospital options.")
REDO_UNCHECKED_PLAN = ("The selected hospital plan can't go on to travel planning. {reason} "
                       "Regenerate the hospital options.")
# 2026-12-06: the IC-2 city stop ends the medical step with no option kept. Its pause is sent as an empty travel
# step, so a typed reply arrives as a travel redo; without this refusal travel and logistics would be planned for a
# trip with no treatment, and the medical step would never run again.
REDO_AT_CITY_STOP = ("Medical planning stopped because no proposed clinic is in the city you chose, so travel "
                     "can't be planned yet. Start a new plan, or change the city in your request.")


def _medical_stop(state: Dict[str, Any]) -> Optional[str]:
    """"budget" or "city_mismatch" when the medical step stopped with no plan kept, else None."""
    if state.get("final_selected_medical_plan") is not None:
        return None
    if budget_stop_message(state) is not None:
        return "budget"
    errors = workflow_of(state).errors
    if errors and errors[-1].details.get("code") == CITY_MISMATCH_CODE:
        return "city_mismatch"
    return None


def _city_stop_redo_refusal(state: Dict[str, Any], target: str) -> Optional[str]:
    """REDO_AT_CITY_STOP for a travel or logistics redo after the city stop, else None."""
    if target in ("travel_dept", "logistics_dept") and _medical_stop(state) == "city_mismatch":
        return REDO_AT_CITY_STOP
    return None


def _budget_reading(state: Dict[str, Any]):
    trip = _get(state.get("user_profile"), "current_trip")
    return validate_budget(_get(trip, "estimated_budget") if trip is not None else None)


def _gate_plan(state: Dict[str, Any], plan: Any) -> BudgetGateResult:
    return budget_gate(plan, _budget_reading(state), state.get("currency_evidence"))


def _blocked_reason(state: Dict[str, Any], result: BudgetGateResult) -> str:
    """Why a plan that does not pass the gate (and is not an approval case) can't be used."""
    if result.state is GateState.BUDGET_INVALID:
        return invalid_budget_message(_budget_reading(state))
    return result.note or "Its cost could not be checked against your budget."


def _blocked_choice(state: Dict[str, Any], result: BudgetGateResult) -> "InvalidDecision":
    return InvalidDecision(f"{_blocked_reason(state, result)} Pick another option, or regenerate the hospital options.")


def _approved_plan(state: Dict[str, Any], plan: Any) -> bool:
    """True if the user approved exactly this over-budget plan at the over-budget stop of this run."""
    review = budget_review(state)
    if review is None or not review.details.get("approved"):
        return False
    position = review.details.get("approved_option_position")
    options = state.get("medical_plan_options") or []
    if isinstance(position, bool) or not isinstance(position, int) or not 1 <= position <= len(options):
        return False
    return options[position - 1] == plan


def _budget_redo_refusal(state: Dict[str, Any], target: str) -> Optional[str]:
    """Why a travel or logistics redo must not run from this state (P-4, P-4b, P-6), else None."""
    if target not in ("travel_dept", "logistics_dept"):
        return None
    if budget_stop_message(state) is not None:
        # Invalid budget, currency mismatch or unknown currency. Options left
        # over from an earlier run on this thread (P-4b) must not go on either.
        return REDO_AT_BUDGET_STOP
    if open_budget_review(state) is not None:
        return REDO_AT_BUDGET_REVIEW
    if target != "travel_dept":
        return None
    plan = state.get("final_selected_medical_plan")
    if plan is None:
        return None
    result = _gate_plan(state, plan)
    if result.passes or (result.needs_approval and _approved_plan(state, plan)):
        return None
    if result.needs_approval:
        return REDO_AT_BUDGET_REVIEW
    return REDO_UNCHECKED_PLAN.format(reason=_blocked_reason(state, result))


def _review_update(state: Dict[str, Any], plan: Any, position: int, card_id: str,
                   result: BudgetGateResult) -> Dict[str, Any]:
    """The over-budget stop for a plan the user picked at the medical pause (P-2)."""
    update: Dict[str, Any] = {"final_selected_medical_plan": plan}
    update.update(update_workflow(
        without_budget_stops(state), stage=WorkflowStage.MEDICAL_PLANNING, status=WorkflowStatus.NEEDS_REVIEW,
        error=result.note, recoverable=True,
        details={"code": BUDGET_REVIEW_CODE, "option_position": position + 1, "card_id": card_id}))
    return update


def _approval_update(state: Dict[str, Any], plan: Any, position: int, card_id: str,
                     result: BudgetGateResult) -> Dict[str, Any]:
    """Continue from the over-budget stop with this plan; an over-budget plan is recorded as approved (N-3)."""
    ctx = workflow_of(state).model_copy(deep=True)
    ctx.status = WorkflowStatus.ACTIVE
    if result.needs_approval:
        review = ctx.errors[-1]
        review.details = {**review.details, "approved": True, "approved_option_position": position + 1,
                          "approved_card_id": card_id, "approved_gate_state": result.state.value}
    return {"final_selected_medical_plan": plan, "workflow": ctx}


def _require_id(selected_id: Any) -> str:
    if not isinstance(selected_id, str) or not selected_id:
        raise InvalidDecision("No option was chosen. Pick one of the options shown.")
    return selected_id


def _pick_card(payload: InterruptPayload, options: List[Any], selected_id: str) -> int:
    """Position of the one card whose id is selected_id, among the cards of this payload.

    The ids are the frontend's card ids for the payload as sent (see _card_ids),
    compared all at once: no field is preferred over another. Zero or several
    matches are rejected. `options` must be the list the payload was built from,
    in the same order.
    """
    card_ids = _card_ids(payload)
    if len(card_ids) != len(options):
        raise RuntimeError("Shown cards and stored options are out of step")
    hits = [position for position, card_id in enumerate(card_ids)
            if isinstance(card_id, str) and card_id == selected_id]
    if not hits:
        raise InvalidDecision("That choice isn't one of the options shown for this step.")
    if len(hits) > 1:
        raise InvalidDecision("That choice matches more than one option; pick it from the list again.")
    return hits[0]


def _js_truthy(value: Any) -> bool:
    """JavaScript truthiness, for values parsed from JSON."""
    if value is None or isinstance(value, bool):
        return bool(value)
    if isinstance(value, (int, float)):
        return value == value and value != 0          # NaN and 0 are falsy
    if isinstance(value, str):
        return value != ""
    return True                                        # arrays and objects, even empty


def _frontend_card_id(item: Any, position: int) -> Any:
    """Port of toOptionCard()'s id (frontend/lib/planView.ts), for one JSON item.

    The frontend first decides the card type by which keys are present, then
    takes the first truthy candidate. Values are returned as the frontend would
    send them (a numeric id stays a number), never converted.
    """
    item = item if isinstance(item, dict) else {}
    fallback = f"option-{position}"

    def first_truthy(*keys: str) -> Any:
        return next((item[key] for key in keys if key in item and _js_truthy(item[key])), fallback)

    if "clinic_name" in item:
        return first_truthy("id", "clinic_name")
    if "airline_names" in item or "segments" in item:
        return first_truthy("id")
    if "total_cost_estimate" in item or "cost_per_night" in item:
        return first_truthy("id", "name")
    return next((item[key] for key in ("id", "name", "title", "service_name")
                 if isinstance(item.get(key), str) and item[key].strip()), fallback)


def _card_ids(payload: InterruptPayload) -> List[Any]:
    """Card ids exactly as the frontend derives them for this payload.

    Read from the same JSON that is sent to the frontend, in the same order (no
    sorting on either side).
    """
    sent = json.loads(payload.model_dump_json())["output"]
    return [_frontend_card_id(item, position) for position, item in enumerate(sent, start=1)]


def _logistics_card_ids(state: Dict[str, Any]) -> List[Any]:
    """Card ids for the logistics step. Temporary: the L3 confirmation form will
    replace card clicks at this step."""
    return _card_ids(_paused_payload("finalize", state))


def _check_logistics_approval(state: Dict[str, Any], selected_id: str) -> None:
    """Approving the logistics step needs exactly one offered card with this ID.

    selected_id is already a string here; a card whose id is not a string (the
    frontend would send a number, true, a list...) can therefore never match.
    """
    count = sum(1 for card_id in _logistics_card_ids(state) if isinstance(card_id, str) and card_id == selected_id)
    if count == 0:
        raise InvalidDecision("That choice isn't one of the options shown for this step.")
    if count > 1:
        raise InvalidDecision("That choice matches more than one option; pick a different one or regenerate.")


# Redoing a department means replaying the graph as if the previous node had
# just finished, with that department's output cleared.
REDO_FROM = {"medical_dept": "input_guard", "travel_dept": "medical_dept", "logistics_dept": "travel_dept"}
# Everything downstream of the redone step is stale; earlier steps are kept.
REDO_CLEARS = {
    "medical_dept": {"medical_plan_options": [], "travel_verification": None},
    "travel_dept": {
        "travel_options": None,
        "final_selected_flight": None,
        "final_selected_accommodation": None,
        "travel_verification": None,
        "logistics_plan": None,
        "final_proposal": None,
    },
    "logistics_dept": {"logistics_plan": None},
}
TRAVEL_STAGES = {WorkflowStage.TRAVEL_PLANNING, WorkflowStage.TRAVEL_VERIFICATION}


def _resumed_workflow(state: Dict[str, Any], target: str):
    """Workflow set back to ACTIVE; a travel redo also drops travel-stage errors."""
    ctx = workflow_of(state).model_copy(deep=True)
    ctx.status = WorkflowStatus.ACTIVE
    if target == "travel_dept":
        ctx.errors = [e for e in ctx.errors if e.stage not in TRAVEL_STAGES]
    return ctx


async def _redo(server: GraphServer, config: dict, target: Optional[str], extra: Optional[str]) -> None:
    # Type check first: a list or dict cannot even be looked up in REDO_FROM.
    if not isinstance(target, str) or target not in REDO_FROM:
        raise InvalidDecision("That step can't be redone.")
    snapshot = await server.graph.aget_state(config)
    if snapshot.created_at is None:
        # No checkpoint: the server has no record of this session (e.g. it was
        # lost in a restart). Writing the redo would create a session that never
        # existed and send back an empty paused step.
        raise InvalidDecision(SESSION_NOT_FOUND)
    if any(node in UNGUARDED_NODES for node in snapshot.next):
        # Interrupted before the input guard finished. A redo is written as if
        # the guard had passed, so it would let an unchecked request through.
        raise InvalidDecision(INTERRUPTED_RESTART_NOTE)
    refusal = _city_stop_redo_refusal(snapshot.values, target) or _budget_redo_refusal(snapshot.values, target)
    if refusal is not None:
        # P7-RM-24: a redo past the medical step never skips the budget gate.
        raise InvalidDecision(refusal)
    # AG-11: redo text is written into state without passing the input guard, so it is checked here;
    # a redo of the medical step is also refused while the stored request is a clinical determination.
    for text, where in ((extra, "redo_supplemental_input"),
                        (snapshot.values.get("user_input") if target == "medical_dept" else None, "redo_stored_request")):
        clinical = check_clinical_boundary(text)
        if clinical.declined:
            _clinical_audit(where, clinical)
            raise InvalidDecision(clinical.message)
    verdict = snapshot.values.get("travel_verification")

    if (target == "travel_dept" and not extra and verdict is not None
            and verdict.decision == VerificationDecision.INCOMPLETE):
        # Retry the check on the same options; the travel planner sees the
        # INCOMPLETE verdict and leaves the options alone.
        update: Dict[str, Any] = {"final_proposal": None}
    else:
        update = dict(REDO_CLEARS[target])
    update["workflow"] = _resumed_workflow(snapshot.values, target)

    if extra:
        update["messages"] = [("user", extra)]
        update["user_input"] = extra
        profile = snapshot.values.get("user_profile")
        if profile is not None:
            profile = profile.model_copy(deep=True)
            profile.preferences.immediate_context = extra
            update["user_profile"] = profile

    await server.graph.aupdate_state(config, update, as_node=REDO_FROM[target])


async def _select(server: GraphServer, config: dict, selected_id: Optional[str]) -> None:
    """Apply the user's choice for the step the plan is waiting on.

    Every check runs before the first write: an unknown, stale or ambiguous
    choice raises InvalidDecision and leaves the plan untouched.
    """
    snapshot = await server.graph.aget_state(config)
    state = snapshot.values
    step = _pending_step(state, snapshot.next)

    if step == "travel_review":
        # These flight/hotel options did not pass verification; picking one
        # must not move the plan on. Regenerate or retry instead, unless the
        # recovery check stopped it: then say what actually fixes it.
        recovery_note = medical_recovery_note(_pending_travel_verdict(state))
        if recovery_note is not None:
            raise InvalidDecision(f"{RECOVERY_SELECTION_NOTE} {recovery_note}")
        raise InvalidDecision(REVIEW_PENDING)
    if step is None:
        raise InvalidDecision("Nothing is waiting for a choice right now.")
    selected_id = _require_id(selected_id)

    if step == "medical":
        position, plan = _pick_medical_position(state, selected_id)
        result = _gate_plan(state, plan)
        if result.passes:
            await server.graph.aupdate_state(config, {"final_selected_medical_plan": plan})
        elif result.needs_approval:
            # More than the tolerance over budget: not silently on to travel.
            # It becomes the over-budget stop for this plan, where choosing it
            # again is the user's approval (the existing over-budget HITL).
            await server.graph.aupdate_state(config, _review_update(state, plan, position, selected_id, result),
                                             as_node="medical_dept")
        else:
            raise _blocked_choice(state, result)
    elif step == "travel":
        flights, hotels = _travel_lists(state)
        position = _pick_card(_paused_payload("logistics_dept", state), [*flights, *hotels], selected_id)
        if position < len(flights):
            await _select_travel(server, config, state, flight=flights[position])
        else:
            await _select_travel(server, config, state, hotel=hotels[position - len(flights)])
    elif step == "logistics":
        # Approving the logistics suggestions: nothing to store, the run
        # simply goes on to finalize.
        _check_logistics_approval(state, selected_id)
        if not is_pass_for(state.get("travel_verification"),
                           state.get("final_selected_flight"), state.get("final_selected_accommodation")):
            # An old session (or any run) whose flight and hotel have no
            # accepted PASS: verify the pair again first (P0-1 M5-B).
            await _reapprove_unverified_travel(server, config)
    elif step == "over_budget":
        # The run stopped over budget. Picking an over-budget plan anyway is
        # the user's approval to continue (recorded), so pick up again right
        # after medical. A plan whose cost can't be compared is never approved.
        position, plan = _pick_medical_position(state, selected_id)
        result = _gate_plan(state, plan)
        if not (result.passes or result.needs_approval):
            raise _blocked_choice(state, result)
        await server.graph.aupdate_state(config, _approval_update(state, plan, position, selected_id, result),
                                         as_node="medical_dept")


def _pick_medical_position(state: Dict[str, Any], selected_id: str) -> Tuple[int, Any]:
    plans = state.get("medical_plan_options") or []
    position = _pick_card(_paused_payload("travel_dept", state), plans, selected_id)
    return position, plans[position]


def _pick_medical_plan(state: Dict[str, Any], selected_id: str) -> Any:
    return _pick_medical_position(state, selected_id)[1]


async def _select_travel(server: GraphServer, config: dict, state: Dict[str, Any],
                         flight: Any = None, hotel: Any = None) -> None:
    """Apply a flight or hotel choice at the travel approval step.

    Choosing a flight keeps the current hotel and vice versa. The stored PASS
    only covers the pair it checked, so if the resulting pair is different it
    is checked again before the plan can go on; the options already found are
    kept and travel is not re-planned.
    """
    chosen_hotel = hotel
    flight = flight if flight is not None else state.get("final_selected_flight")
    hotel = hotel if hotel is not None else state.get("final_selected_accommodation")
    update: Dict[str, Any] = {"final_selected_flight": flight, "final_selected_accommodation": hotel}
    if chosen_hotel is not None:
        # IC-2: the user's own hotel choice (USER_SELECTED), distinct from the system's default.
        update["user_selected_accommodation_id"] = option_id(hotel)

    if is_pass_for(state.get("travel_verification"), flight, hotel):
        await server.graph.aupdate_state(config, update)
        return
    await _reverify_travel(server, config, update)


async def _reverify_travel(server: GraphServer, config: dict, update: Dict[str, Any]) -> None:
    """Check the selected flight and hotel again without re-planning travel.

    Drops the old verdict and re-runs the travel department in verify-only
    mode (an INCOMPLETE verdict with options present skips planning and goes
    straight to the verifier).
    """
    update = {
        **update,
        # Not verified yet (E6): an INCOMPLETE the system made, with its rule.
        "travel_verification": system_incomplete(
            ReasonCategory.NOT_VERIFIED, "the selected flight or hotel has not been checked yet"),
        "final_proposal": None,
    }
    await server.graph.aupdate_state(config, update, as_node=REDO_FROM["travel_dept"])


async def _reapprove_unverified_travel(server: GraphServer, config: dict) -> None:
    """Approving the logistics step without an accepted PASS for the pair (M5-B).

    The old PASS is not reused: the same flight and hotel are verified again,
    without re-planning travel. Only the travel department runs here; the
    caller's resume then continues from where it stopped:
    - accepted PASS: logistics runs again and the plan pauses before finalize,
      so the user approves the new result;
    - anything else: the run closes early for review; nothing after travel runs.
    Finalize keeps its own guard either way (M5-A).
    """
    await _reverify_travel(server, config, {})
    async for _ in server.graph.astream(None, config, stream_mode="updates",
                                        interrupt_before=["logistics_dept", "close_early"]):
        pass


# Trip dates checked strictly at the request (S6-B1, D2). Not model validators:
# stored profiles may hold free-text dates, and a failing validator there would
# break ordinary patch application on restored state. The recovery check
# re-validates whatever is stored.
_REQUEST_TRIP_DATES = (("departure date", ("departureDate", "departure_date")),
                       ("return date", ("returnDate", "return_date")))
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _check_request_trip_dates(raw: Dict[str, Any]) -> None:
    """Reject a malformed departure or return date sent with a new request.

    Absent, None, "" and whitespace are allowed (missing, reported later by the
    recovery check). Anything else must be a real YYYY-MM-DD date.
    """
    sources = [raw]
    if isinstance(raw.get("current_trip"), dict):
        sources.append(raw["current_trip"])
    for label, keys in _REQUEST_TRIP_DATES:
        for source in sources:
            for key in keys:
                value = source.get(key)
                if value is None or (isinstance(value, str) and not value.strip()):
                    continue
                text = value.strip() if isinstance(value, str) else str(value)
                problem = None
                if not isinstance(value, str) or not _ISO_DATE.fullmatch(text):
                    problem = f"{label.capitalize()} '{text}' must be written as YYYY-MM-DD."
                else:
                    try:
                        date.fromisoformat(text)
                    except ValueError:
                        problem = f"{label.capitalize()} '{text}' is not a real calendar date."
                if problem:
                    raise InvalidProfileInput(
                        f"{problem} Correct the {label} on your Profile page, then start a new plan.")


def _profile_from_request(request: NextStepRequest) -> UserProfile:
    raw = (request.session_state or {}).get("user_profile") or {}
    _check_request_trip_dates(raw)
    try:
        return UserProfile.from_legacy({
            **raw,
            # The gate has already put the verified uid here; the uid inside the
            # client's profile is never used.
            "user_id": request.user_id or request.session_id,
            "session_id": request.session_id,
        })
    except ValidationError as exc:
        # A malformed treatment date is the user's input, so say what to fix.
        # It is never dropped or replaced. Other errors propagate as before.
        for error in exc.errors():
            if "treatment_date" in error.get("loc", ()):
                reason = str((error.get("ctx") or {}).get("error") or "Treatment date is not valid.")
                raise InvalidProfileInput(
                    f"{reason} Correct the treatment date on your Profile page, then start a new plan."
                ) from None
        raise


async def _prepare_stream_input(server: GraphServer, config: dict, request: NextStepRequest) -> Any:
    """Graph input for a new run, None to resume the paused one, or HOLD to run nothing.

    Raises InvalidDecision for a choice that does not fit the pending step.
    """
    decision = _parse_user_decision(request.user_input)
    if decision and decision["type"] == "redo":
        await _redo(server, config, decision.get("target_node"), decision.get("supplemental_input"))
        return None
    if decision and decision["type"] == "select":
        await _select(server, config, decision.get("selected_id"))
        return None

    snapshot = await server.graph.aget_state(config)
    # 2026-12-06: a run that ended early is still shown to the user as a pause (_early_stop_payload: the over-budget
    # review, a travel review, the budget or city stop, a missing-details step). Free text there is held exactly
    # like at a pending step. It used to start a new run on that session and re-plan from the message.
    early = None if snapshot.next else _early_stop_of(snapshot.values)
    if snapshot.next or early is not None:
        # Free text while a choice is pending is not a choice: it never
        # approves a step and is not written into the plan (it would replace
        # the original request in later prompts). It never re-verifies either,
        # not even on a session whose flight and hotel have no matching PASS
        # (e.g. one saved before verdicts recorded their pair): nothing runs
        # and nothing is written. Re-checking is reached only through a
        # structured choice: selecting a card (_select_travel) or redoing the
        # travel step (_redo).
        clinical = check_clinical_boundary(request.user_input)
        if clinical.declined:
            _clinical_audit("pending_choice", clinical)
            return _ClinicalHold(clinical)
        if early is not None and early.medical_stop is not None:
            return STOP_HOLD
        return HOLD

    return {
        "messages": [("user", request.user_input)],
        "user_input": request.user_input,
        "user_profile": _profile_from_request(request),
    }


def _early_stop_of(state: Dict[str, Any]) -> Optional[InterruptPayload]:
    """The pause an ended run is shown as (see _early_stop_payload), else None."""
    proposal = state.get("final_proposal")
    if proposal is None:
        return None
    return _early_stop_payload(state, FinalProposal.model_validate(proposal))


async def _closing_event(server: GraphServer, config: dict, note: Optional[str] = None) -> BaseModel:
    snapshot = await server.graph.aget_state(config)
    state, next_nodes = snapshot.values, snapshot.next

    if next_nodes and next_nodes[0] not in APPROVAL_NODES:
        return _interrupted_event(next_nodes[0])
    if next_nodes:
        payload = _paused_payload(next_nodes[0], state)
        if note:
            payload = payload.model_copy(update={"message": note})
        return InterruptEvent(data=payload)

    proposal = state.get("final_proposal")
    if proposal is None:
        return ErrorEvent(content="The planner stopped without producing a plan.")
    proposal = FinalProposal.model_validate(proposal)

    paused = _early_stop_payload(state, proposal)
    if paused is not None:
        if note:
            paused = paused.model_copy(update={"message": note})
        return InterruptEvent(data=paused)
    return ResultEvent(data=proposal)


def _describe(event: BaseModel) -> str:
    if isinstance(event, InterruptEvent):
        return f"interrupt:{event.data.planning_type}"
    if isinstance(event, ResultEvent):
        return f"result:{event.data.status.value}"
    return event.type


# ---------------------------------------------------------------------------
# Authorization gate
# ---------------------------------------------------------------------------

NOT_READY_MESSAGE = "Service not ready"
MISMATCH_MESSAGE = "This request does not match your account."
NOT_FOUND_MESSAGE = "This planning session was not found."
BUSY_MESSAGE = "This plan is already being updated."
RECOVERY_MESSAGE = "This plan could not be stopped cleanly and can't be continued. Please start a new plan."
STOPPED_NOTE = ("Planning took too long and was stopped. Nothing was approved. "
                "Send a message to see where the plan stands.")
DONE = "data: [DONE]\n\n"


def _ready_server() -> GraphServer:
    server: GraphServer = getattr(app.state, "graph_server", None)
    if not server or not server.graph or getattr(app.state, "session_registry", None) is None \
            or getattr(app.state, "runs", None) is None:
        raise HTTPException(status_code=503, detail=NOT_READY_MESSAGE)
    return server


def _authorized_session(request: NextStepRequest, identity: VerifiedIdentity) -> SessionHandle:
    """The caller's own session, or 403/404. Reads no checkpoint.

    Unknown, foreign and deleted sessions get the same answer.
    """
    if request.user_id is not None and request.user_id != identity.uid:
        raise HTTPException(status_code=403, detail=MISMATCH_MESSAGE)
    handle = None
    try:
        handle = app.state.session_registry.resolve(identity, request.session_id)
    except SessionNotFound:
        pass
    if handle is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND_MESSAGE)
    return handle


def _with_verified_identity(request: NextStepRequest, identity: VerifiedIdentity,
                            handle: SessionHandle) -> NextStepRequest:
    """The request with every identity field replaced; other profile fields are kept (AUTH-OD-09)."""
    state = dict(request.session_state or {})
    profile = state.get("user_profile")
    if isinstance(profile, dict):
        state["user_profile"] = {**profile, "user_id": identity.uid, "session_id": handle.session_id}
    return request.model_copy(update={
        "user_id": identity.uid, "session_id": handle.session_id, "session_state": state})


def _log_failure(handle: SessionHandle, exc: BaseException) -> None:
    # The type and the code path, not the message: it can quote the user's text.
    frames = "".join(traceback.format_tb(exc.__traceback__))
    logger.error("Stream failed (session ref %s): %s\n%s", handle.reference, type(exc).__name__, frames)


@api.post("/sessions", status_code=201, responses={401: {}, 503: {}})
async def create_session(identity: VerifiedIdentity = Depends(per_user("sessions"))) -> SessionCreated:
    _ready_server()
    return SessionCreated(session_id=app.state.session_registry.create(identity).session_id)


async def _run_plan(server: GraphServer, handle: SessionHandle, request: NextStepRequest, run: Run) -> List[str]:
    """One graph run up to its next pause. Returns the closing events.

    Runs as its own task and belongs to the session, not to the response: a
    client that disconnects does not reach it.
    """
    config = {"configurable": {"thread_id": handle.thread_id}}
    report = RunReportHandler(handle.reference) if run_reports_enabled() else None
    budget = model_call_budget()          # bounded live evaluation only; None normally
    guard = cost_guard_from_env()         # D-5: pre-dispatch money guard; None normally
    # Order matters: the call caps first, then the cost guard (which reserves money),
    # then the report; a refusal stops the handlers after it, so nothing is reserved
    # for a call the caps refused.
    callbacks = [handler for handler in (budget, guard, report) if handler is not None]
    if callbacks:
        config["callbacks"] = callbacks
    try:
        stream_input = await _prepare_stream_input(server, config, request)
        if stream_input is HOLD:
            closing = await _closing_event(server, config, note=HOLD_NOTE)
        elif isinstance(stream_input, _ClinicalHold):
            closing = await _closing_event(server, config, note=stream_input.decision.message)
        elif stream_input is STOP_HOLD:
            closing = await _closing_event(server, config)
            if isinstance(closing, InterruptEvent):
                stop_message = closing.data.message or ""
                closing = InterruptEvent(data=closing.data.model_copy(
                    update={"message": f"{STOP_HOLD_NOTE} {stop_message}".strip()}))
        else:
            stream_guard = data_governance.ProviderStreamGuard()
            async for event in server.graph.astream_events(stream_input, config=config, version="v2"):
                translated = _translate_graph_event(event)
                if isinstance(translated, TokenEvent):
                    translated = guarded_token_event(stream_guard, translated)
                elif translated is not None:
                    held = stream_guard.flush()          # a held fragment goes out before the next status
                    if held:
                        run.emit(sse(TokenEvent(content=held)))
                if translated is not None:
                    run.emit(sse(translated))
            held = stream_guard.flush()
            if held:
                run.emit(sse(TokenEvent(content=held)))
            closing = await _closing_event(server, config)
    except (InvalidDecision, InvalidProfileInput) as exc:
        closing = ErrorEvent(content=str(exc))
    except Exception as exc:
        _log_failure(handle, exc)
        closing = ErrorEvent(content="Something went wrong while planning. Please try again.")

    if report is not None:
        report.record_outcome(_describe(closing), await _decisions(server, config))
    return [sse(closing), DONE]


async def _decisions(server: GraphServer, config: dict) -> Optional[dict]:
    """The run's decision trace for its report; None if the state can't be read.
    A trace problem never changes what the user gets."""
    try:
        snapshot = await server.graph.aget_state({"configurable": config["configurable"]})
        return decision_trace(snapshot.values or {}, snapshot.next)
    except Exception:
        logging.getLogger(__name__).warning("Decision trace unavailable", exc_info=True)
        return None


def _stopped_events(run: Run) -> List[str]:
    """Closing events of a run that was stopped before it could produce its own."""
    note = RECOVERY_MESSAGE if run.state is RunState.RECOVERY_REQUIRED else STOPPED_NOTE
    return [sse(ErrorEvent(content=note)), DONE]


@api.post("/chat/stream", responses={401: {}, 403: {}, 404: {}, 409: {}, 429: {},
                                      503: {"description": NOT_READY_MESSAGE}})
async def chat_stream_endpoint(request: NextStepRequest, identity: VerifiedIdentity = Depends(current_identity)):
    server = _ready_server()
    handle = _authorized_session(request, identity)
    request = _with_verified_identity(request, identity, handle)
    # 2026-12-05: per-user planner-run rate, counted only for a request that would start a run in an authorized
    # session (unknown ids are 404 above and are bounded by the per-IP ceiling instead).
    check_user_rate(app, "chat", identity.uid)

    # 2026-12-05: at most N active planner runs per verified user across all of their sessions (default 1), so a
    # new session id does not bypass it. Refused before the session is taken: no run, no lock, no checkpoint.
    # A request for a session that is already running keeps its existing answer (409, below); the per-user gate
    # applies to starting a run in another session. No await between here and runs.start, so the count is exact.
    limiter = getattr(app.state, "rate_limiter", None)
    runs = app.state.runs
    if (limiter is not None and runs is not None and not runs.holds(handle.thread_id)
            and not limiter.try_start_run(identity.uid, handle.thread_id, runs)):
        raise too_many(5, ACTIVE_RUN_MESSAGE)

    # The session is taken here, before any response exists, and given back by
    # the run when it has really ended (session_runs), never by the response.
    run, busy = None, None
    try:
        run = app.state.runs.start(
            handle, lambda started: _run_plan(server, handle, request, started), _stopped_events)
    except SessionBusy as exc:
        busy = RECOVERY_MESSAGE if exc.recovery_required else BUSY_MESSAGE
    if run is None:
        raise HTTPException(status_code=409, detail=busy)
    return StreamingResponse(run.read(), media_type="text/event-stream")


app.include_router(api)

# run with: uvicorn ai_service.main:app --host 127.0.0.1 --port 8000 (one worker)
