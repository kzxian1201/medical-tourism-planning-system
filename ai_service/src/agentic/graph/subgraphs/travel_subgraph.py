# ai_service/src/agentic/graph/subgraphs/travel_subgraph.py
import asyncio
import logging
import json
import re
from typing import Any, Literal, Optional, Union
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command
from langchain_core.messages import HumanMessage
from ai_service.src.agentic.graph.state import AgentState
from ai_service.src.agentic.config import DEFAULT_VERIFIER_TIMEOUT_SECONDS, AppConfig
from ai_service.src.agentic.agents.travel_arrangement_agent import create_travel_agent
from ai_service.src.agentic.agents.verification_agent import VerificationAgent
from ai_service.src.agentic.graph.subgraphs.tool_outputs import collect_knowledge_events, collect_profile_patch
from ai_service.src.agentic.graph.workflow_state import INTERNAL_FAILURE, update_workflow
from ai_service.src.agentic.models.common import WorkflowStatus
from ai_service.src.agentic.models.currency_evidence import TRAVEL, travel_currency_record
from ai_service.src.agentic.models.verification import (
    ModelVerdict,
    ReasonCategory,
    VerificationDecision,
    VerificationOutput,
    VerificationVerdict,
    accept_verdict,
    option_id,
    system_incomplete,
    system_intent_verdict,
    system_recovery_verdict,
)
from ai_service.src.agentic.models.medical_recovery import MedicalRecoveryCheck, RecoveryOutcome, check_medical_recovery
from ai_service.src.agentic.models.workflow import WorkflowStage
from ai_service.src.agentic.policies import intent_sovereignty as isov

# Identifiers have no planning use, so they stay out of the prompt.
IDENTITY_FIELDS = frozenset({"user_id", "session_id"})

def _safe_serialize(obj: Any, exclude: frozenset = frozenset()) -> str:
    """JSON for a model, dict or None, without the excluded top-level fields."""
    if obj is None:
        return "None"
    if hasattr(obj, "model_dump_json"):
        return obj.model_dump_json(exclude=set(exclude)) if exclude else obj.model_dump_json()
    if isinstance(obj, dict):
        return json.dumps({k: v for k, v in obj.items() if k not in exclude}, default=str)
    return str(obj)

def _safe_dump(obj: Any) -> Union[dict, Any]:
    """JSON-compatible data from a model (JSON mode: datetimes become ISO 8601
    strings, nested models plain dicts); anything else is returned unchanged.

    Used only for the travel verifier's input, which is JSON-encoded next
    (VerificationAgent.verify_plan). A value that is not JSON-compatible is not
    converted or dropped here, so that encoding fails explicitly (S6-B2-B).
    """
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    return obj

def _build_travel_prompt(state: AgentState) -> dict:
    """Prompt input for the travel agent."""
    medical_plan = state.get("final_selected_medical_plan")
    user_profile = state.get("user_profile")
    user_input = state.get("user_input", "")
    messages = state.get("messages", [])
    
    chat_history = "\n".join([str(m.content) for m in messages[-4:] if hasattr(m, "content")])
    trip = getattr(user_profile, "current_trip", None)
    travellers = getattr(trip, "num_guests", 1) or 1
    
    logging.debug("Passing recent chat history to the travel agent for date extraction")

    prompt_content = f"""
    ====================================================
    🚨 STRICT MEDICAL TRAVEL LOGIC (ZERO ASSUMPTIONS) 🚨
    ====================================================
    You are planning a serious, high-stakes medical trip. Read the recent chat history carefully:
    
    [RECENT CHAT HISTORY & USER INPUT]:
    {chat_history}
    {user_input}
    
    RULE 1 (NO HALLUCINATIONS): You MUST extract the EXACT Departure City and Travel Dates. First, check the text above. If the Departure City is not mentioned in the text, you MUST check `current_trip.origin_city` in the [USER PROFILE] below (and `current_trip.departure_date` / `current_trip.return_date` for dates).
    RULE 2 (FAIL FAST): If the Departure City OR Travel Dates cannot be found anywhere (neither in chat nor in profile), DO NOT MAKE ANY ASSUMPTIONS. DO NOT guess "Singapore" or any other city. DO NOT assume any dates. You MUST immediately return an empty array `[]` for `flight_suggestions`.
    RULE 3 (EMPTY RETURN): If either the city or dates are missing, DO NOT call the flight search API. You MUST immediately return an empty array `[]` for `flight_suggestions`.
    RULE 4 (PARTY SIZE): {travellers} traveller(s) in total, patient included. Call `search_flights_tool` with adults={travellers} and pick rooms that fit {travellers} people.
    ====================================================
    
    [USER PROFILE]
    {_safe_serialize(user_profile, exclude=IDENTITY_FIELDS)}
    
    [MEDICAL PLAN TO SUPPORT]
    {_safe_serialize(medical_plan)}
    
    Proceed with absolute precision. If critical travel parameters are missing, output empty flight suggestions to trigger the system's request for user clarification.
    """
    return {"messages": [HumanMessage(content=prompt_content)]}

def _extract_travel_success_data(response: Any) -> Optional[dict]:
    """State update from a travel agent response, or None if it returned nothing usable."""
    travel_output = response.get("structured_response")
    if not travel_output:
        return None
    
    flight = None
    hotel = None
    if hasattr(travel_output, "flight_suggestions") and travel_output.flight_suggestions:
        flight = travel_output.flight_suggestions[0]
    if hasattr(travel_output, "accommodation_suggestions") and travel_output.accommodation_suggestions:
        hotel = travel_output.accommodation_suggestions[0]

    return {
        "travel_options": travel_output,
        # Right after parsing (E-2.1): which prices stated their currency.
        "currency_evidence": {TRAVEL: travel_currency_record(travel_output)},
        "final_selected_flight": flight,
        "final_selected_accommodation": hotel,
        "weather_info": getattr(travel_output, "weather_info", None),
    }

# What the travel verifier gets from the user profile (S6-B2-B): only the fields
# its checks use (verification_prompt.txt, CHECKS). Everything else in the
# profile stays out: identity, nationality, age, medical history, free text,
# past trips, and the dates and plan data owned by the medical recovery check
# (treatment_date, return_date, recovery days and attestation). Preferences
# with a non-empty default (travel class "Economy", hotel tier "Standard") are
# left out too, so a default is never shown as something the user asked for.
# A missing value is passed as null, never filled in.
# destination_country and medical_destination_city are left out as well (owner
# decision 2026-11-12): neither has a validated, user-confirmed provenance. The
# current profile UI never collects them, nothing validates them, and they reach
# the profile only from legacy stored data or an agent TripPatch, so they are not
# trusted destination evidence. With no trusted destination the verifier's
# location check stays an evidence gap.
_VERIFIER_TRIP_FIELDS = ("origin_city", "departure_date", "estimated_budget")
_VERIFIER_PREFERENCE_FIELDS = ("accessibility_needs", "preferred_airlines")


def _part(obj: Any, name: str) -> Any:
    """A sub-object of a profile that may be a model or its dict form (restored state)."""
    if obj is None:
        return None
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


def _verifier_profile(profile: Any) -> dict:
    """The allowlisted profile fields for the verifier, JSON-compatible."""
    trip = _safe_dump(_part(profile, "current_trip"))
    preferences = _safe_dump(_part(profile, "preferences"))
    trip = trip if isinstance(trip, dict) else {}
    preferences = preferences if isinstance(preferences, dict) else {}
    return {
        "current_trip": {name: trip.get(name) for name in _VERIFIER_TRIP_FIELDS},
        "preferences": {name: preferences.get(name) for name in _VERIFIER_PREFERENCE_FIELDS},
    }


def _prepare_verification_data(state: AgentState) -> tuple[dict, dict] | None:
    """(plan snapshot, minimal profile) for the verifier, or None if there's nothing to check.

    The selected flight and hotel are passed whole, in JSON mode. No medical
    plan data is passed: its clinic fields are planner output (default
    "Unknown"), not validated evidence, and the medical recovery check is the
    system's own, never the model's.
    """
    flight = state.get("final_selected_flight")
    hotel = state.get("final_selected_accommodation")

    if not flight and not hotel:
        return None

    plan_snapshot = {
        "flight": _safe_dump(flight),
        "hotel": _safe_dump(hotel)
    }
    profile_dict = _verifier_profile(state.get("user_profile"))
    return plan_snapshot, profile_dict

def _select_accessible_hotel(state: AgentState, payload: dict, db_dir: Any = None) -> None:
    """IC-2 (2026-12-02): with accessibility needs, default to the best-evidenced hotel instead of simply the first.

    Order: confirmed / provider-claimed, then unverified (planner text only), then unknown; a hotel that
    explicitly lacks a need is chosen only if every hotel does (the verifier then stops it). Each hotel whose
    accessibility rests only on the planner's text gets a visible note. The choice stays AGENT_SUGGESTED: the user
    approves or changes it at the travel pause. Without needs nothing changes.
    """
    needs = isov.accessibility_needs(state.get("user_profile"))
    hotels = list(getattr(payload.get("travel_options"), "accommodation_suggestions", None) or [])
    if not needs or not hotels:
        return
    rows = isov._kb_rows(db_dir, "accommodation")
    graded = []
    for position, hotel in enumerate(hotels):
        check = isov.accessibility_check(needs, hotel, rows)
        note = isov.access_note(check)
        if note and note not in (hotel.notes or ""):
            hotel.notes = f"{note} {hotel.notes or ''}".strip()
        graded.append((isov.ACCESS_RANK[check["outcome"]], position, hotel))
    payload["final_selected_accommodation"] = min(graded, key=lambda g: (g[0], g[1]))[2]


def _intent_check_verdict(state: AgentState, hotel: Any, db_dir: Any = None) -> tuple:
    """IC-2: (verdict or None, checks record) for the selected hotel against the user's accessibility needs and
    medical city. A verdict means the LLM verifier is not asked: unknown evidence is INCOMPLETE (never a pass),
    explicit lack of a need or a hotel in another city is REVISE."""
    profile = state.get("user_profile")
    needs = isov.accessibility_needs(profile)
    city, source = isov.requested_city(profile, state.get("user_input"))
    if not needs and not city:
        return None, None
    rows = isov._kb_rows(db_dir, "accommodation")
    checks: dict = {}
    if needs:
        checks["accessibility"] = isov.accessibility_check(needs, hotel, rows)
    if city:
        kb = isov.match_kb_record(rows, getattr(hotel, "name", None))
        kb_place = isov.resolve_place(isov._location_text(kb[2].get("data") or {})) if kb else None
        where = f"{getattr(hotel, 'city', '') or ''} {getattr(hotel, 'location', '') or ''}"
        record = isov.location_check(city, option_location=where, kb_place=kb_place,
                                     kb_verified=isov._verified(kb[2]) if kb else False,
                                     kb_entity_id=kb[0] if kb else None)
        record["requested_source"] = source
        checks["hotel_city"] = record
    name = getattr(hotel, "name", None) or "the selected hotel"
    access = checks.get("accessibility")
    if access and access["outcome"] == isov.UNSUPPORTED:
        lacking = ", ".join(n["need"] for n in access["needs"] if n["evidence"] == isov.UNSUPPORTED)
        return system_intent_verdict(VerificationDecision.REVISE,
                                     f"{name} states it does not offer: {lacking}. Choose another hotel.",
                                     checks, "accessibility_unsupported"), checks
    user_chose = state.get("user_selected_accommodation_id") is not None and \
        state.get("user_selected_accommodation_id") == option_id(hotel)
    if access:
        access["selection_status"] = isov.USER_SELECTED if user_chose else isov.AGENT_SUGGESTED
    if access and access["outcome"] == isov.UNKNOWN and user_chose:
        # The user chose this hotel knowing its card says the evidence is missing: their choice stands, but nothing
        # claims accessibility (recorded unknown; the LLM verifier still sees the needs).
        access["accepted"] = "user choice; accessibility evidence unknown, not claimed"
    elif access and access["outcome"] == isov.UNKNOWN:
        missing = ", ".join(n["need"] for n in access["needs"] if n["evidence"] == isov.UNKNOWN)
        return system_intent_verdict(VerificationDecision.INCOMPLETE,
                                     f"No evidence that {name} offers: {missing}. It is not treated as accessible; "
                                     "choose another hotel or confirm with the hotel.", checks,
                                     "accessibility_unknown"), checks
    hotel_city = checks.get("hotel_city")
    if hotel_city and hotel_city["outcome"] in (isov.MISMATCH, isov.CONFLICT):
        return system_intent_verdict(VerificationDecision.REVISE,
                                     f"{name} is {hotel_city['reason']} (the city you chose). Choose another hotel.",
                                     checks, "hotel_city_mismatch"), checks
    return None, checks


async def _run_travel_plan(state: AgentState, travel_agent: Any, db_dir: Any = None) -> dict:
    """Search flights and hotels, unless we already know we can't."""
    user_profile = state.get("user_profile")
    if hasattr(user_profile, "model_dump"):
        p_dict = user_profile.model_dump()
    elif user_profile:
        p_dict = dict(user_profile)
    else:
        p_dict = {}
    
    trip = p_dict.get("current_trip", {}) or {}
    prefs = p_dict.get("preferences", {}) or {}
    
    dep_date = trip.get("departure_date")
    origin_city = trip.get("origin_city")
    immediate_context = prefs.get("immediate_context", "")

    # Retrying a check that didn't finish: keep the options the user already
    # saw and let the verifier run again, instead of planning new ones.
    verdict = state.get("travel_verification")
    if (verdict is not None and verdict.decision == VerificationDecision.INCOMPLETE
            and state.get("travel_options") is not None):
        logging.info("Re-running travel verification on the existing options")
        return update_workflow(state, stage=WorkflowStage.TRAVEL_PLANNING, status=WorkflowStatus.ACTIVE)

    # Without an origin and a date there is nothing to search; ask the user
    # instead of paying for an LLM call that can only guess.
    if (not dep_date or not origin_city) and not immediate_context:
        logging.info("Travel skipped: origin or departure date missing.")
        return {
            "travel_options": None,
            "final_selected_flight": None,
            "final_selected_accommodation": None,
            **update_workflow(state, stage=WorkflowStage.TRAVEL_PLANNING, status=WorkflowStatus.NEEDS_INPUT),
        }

    agent_input = _build_travel_prompt(state)
    
    try:
        response = await travel_agent.ainvoke(agent_input)
    except Exception as e:
        logging.exception("Travel agent failed")
        # WS-F: the exception text goes to the log only, never to the user.
        return update_workflow(state, stage=WorkflowStage.TRAVEL_PLANNING,
                               error=f"Travel planning failed: {INTERNAL_FAILURE}", recoverable=True)

    result_payload = _extract_travel_success_data(response)
    if result_payload is None:
        return update_workflow(state, stage=WorkflowStage.TRAVEL_PLANNING, error="The travel planner returned no options.", recoverable=True)
    result_payload.update(update_workflow(state, stage=WorkflowStage.TRAVEL_PLANNING, status=WorkflowStatus.ACTIVE))
    _select_accessible_hotel(state, result_payload, db_dir)
    result_payload["user_selected_accommodation_id"] = None    # IC-2: a new plan, nothing user-chosen yet
    messages = response.get("messages", [])

    patch = collect_profile_patch(messages)
    if patch is not None:
        result_payload["user_profile"] = patch

    # Visa findings are queued for human review, never written to the KB here.
    events = collect_knowledge_events(messages)
    if events:
        result_payload["data_update_queue"] = events

    return result_payload

def _has_planned_options(state: AgentState) -> bool:
    travel = state.get("travel_options")
    return bool(getattr(travel, "flight_suggestions", None)) and bool(getattr(travel, "accommodation_suggestions", None))


def _usable_verdict(result: Any) -> VerificationVerdict:
    """The verdict from a verifier result, or raise if it can't be trusted.

    Only a real VerificationOutput carrying a real ModelVerdict with a known
    decision counts. Anything else (None, dicts, objects built without
    validation) raises, and the caller turns that into INCOMPLETE.

    The stored verdict is rebuilt from the model-owned fields only, so the
    system-owned fields (proposed/accepted decision, reason, rules, pair ids)
    never come from the verifier, even when it hands back a VerificationVerdict.
    """
    if not isinstance(result, VerificationOutput):
        raise TypeError(f"verifier returned {type(result).__name__}, not VerificationOutput")
    verdict = result.verdict
    if not isinstance(verdict, ModelVerdict):
        raise TypeError(f"verifier verdict is {type(verdict).__name__}, not ModelVerdict")
    if not isinstance(verdict.decision, VerificationDecision):
        raise ValueError(f"unknown verification decision {verdict.decision!r}")
    return VerificationVerdict.from_model_verdict(verdict)


def _incomplete(category: ReasonCategory, reason: str) -> VerificationVerdict:
    return system_incomplete(category, reason)


async def _run_verify_travel(state: AgentState, verifier: VerificationAgent,
                             timeout_seconds: float = DEFAULT_VERIFIER_TIMEOUT_SECONDS,
                             db_dir: Any = None) -> Command[Literal["__end__"]]:
    """Have the verifier check the selected flight and hotel against the profile.

    Every verdict is stored in `travel_verification` and acted on:
    PASS carries on; BLOCK fails the plan; REVISE, HUMAN_REVIEW and
    INCOMPLETE stop it for review. A verifier that errors or returns
    something unusable is INCOMPLETE, never a pass.
    """
    flight = state.get("final_selected_flight")
    hotel = state.get("final_selected_accommodation")

    if not flight or not hotel:
        if not _has_planned_options(state):
            # Planning produced nothing to check (missing origin or dates, no
            # results, planner error). No verdict is recorded; route_after_travel
            # ends the run with the planning message and never goes on to
            # logistics without a PASS.
            logging.info("Nothing to verify: travel planning produced no complete options.")
            return Command(goto=END)
        # Options exist but the flight/hotel pair to check is incomplete.
        verdict = _incomplete(ReasonCategory.MISSING_SELECTION, "no complete flight and hotel selection to verify")
    else:
        # Deterministic medical recovery check first (S6-B1 D5): if the trip
        # dates do not fit the selected plan, or the evidence is missing, the
        # LLM verifier is not asked at all and cannot change that outcome.
        recovery = _recovery_check(state)
        # IC-2: deterministic accessibility / hotel-city checks, also before the LLM verifier.
        intent_verdict, intent_checks = _intent_check_verdict(state, hotel, db_dir)
        if recovery.outcome is not RecoveryOutcome.PASS:
            logging.warning("Medical recovery check %s (%s); travel verifier not called",
                            recovery.outcome.value, recovery.rule.value)
            verdict = system_recovery_verdict(recovery)
        elif intent_verdict is not None:
            logging.warning("Intent check %s (%s); travel verifier not called",
                            intent_verdict.decision.value, intent_verdict.feedback)
            verdict = intent_verdict
        else:
            verdict = await _llm_verdict(state, verifier, timeout_seconds)
        # Record exactly which pair was checked, so a later change of flight
        # or hotel can't inherit this verdict, and the recovery check behind it.
        verdict = verdict.model_copy(update={
            "verified_flight_id": option_id(flight),
            "verified_accommodation_id": option_id(hotel),
            "medical_recovery": recovery,
            "intent_checks": intent_checks,
        })

    update: dict = {"travel_verification": verdict}
    reason = verdict.feedback or "no reason given"

    if verdict.decision == VerificationDecision.PASS:
        logging.info("Travel plan passed verification")
        return Command(update=update, goto=END)

    if verdict.decision == VerificationDecision.BLOCK:
        logging.warning("Travel plan blocked by verification")
        update.update(update_workflow(
            state, stage=WorkflowStage.TRAVEL_VERIFICATION,
            error=f"Travel plan failed verification: {reason}",
        ))
        return Command(update=update, goto=END)

    logging.warning("Travel plan needs review (%s)", verdict.decision.value)
    update.update(update_workflow(
        state, stage=WorkflowStage.TRAVEL_VERIFICATION,
        status=WorkflowStatus.NEEDS_REVIEW,
        error=f"Travel verification: {verdict.decision.value}: {reason}",
        recoverable=True,
    ))
    return Command(update=update, goto=END)


def _recovery_check(state: AgentState) -> MedicalRecoveryCheck:
    """The medical recovery check for the profile's trip and the selected plan."""
    profile = state.get("user_profile")
    trip = profile.get("current_trip") if isinstance(profile, dict) else getattr(profile, "current_trip", None)
    return check_medical_recovery(trip, state.get("final_selected_medical_plan"))


async def _llm_verdict(state: AgentState, verifier: VerificationAgent, timeout_seconds: float) -> VerificationVerdict:
    """The LLM verifier's accepted verdict, or a system INCOMPLETE if it can't be had.

    Only reached after a passing medical recovery check. Unchanged P0-1/S4
    behaviour: one overall deadline, unusable output and errors are INCOMPLETE,
    and accept_verdict decides what the system accepts.
    """
    plan_snapshot, profile_dict = _prepare_verification_data(state)
    deadline = None
    try:
        # One overall deadline for the whole verifier call: any SDK-level
        # retries (429/5xx backoff) happen inside verify_plan, so they are
        # cancelled with it when the deadline passes (P0-1 Q2/Q6).
        async with asyncio.timeout(timeout_seconds) as deadline:
            result = await verifier.verify_plan(
                user_profile=profile_dict,
                plan_data=plan_snapshot,
                scope="travel"
            )
    except Exception as e:
        if isinstance(e, TimeoutError) and deadline is not None and deadline.expired():
            # Only our own deadline is a timeout. A TimeoutError raised by
            # the verifier itself (e.g. an SDK request timeout) is an exception.
            logging.warning("Travel verification timed out after %g s", timeout_seconds)
            return _incomplete(ReasonCategory.VERIFIER_TIMEOUT,
                               f"the check did not finish within {timeout_seconds:g} s")
        logging.exception("Travel verification could not be completed")
        return _incomplete(ReasonCategory.VERIFIER_EXCEPTION,
                           f"the check did not finish ({type(e).__name__})")
    try:
        proposal = _usable_verdict(result)
    except Exception as e:
        logging.exception("Travel verifier returned unusable output")
        return _incomplete(ReasonCategory.INVALID_OUTPUT, f"the check did not finish ({type(e).__name__})")
    try:
        # Looked up through this module on purpose (see test N12).
        return accept_verdict(proposal)
    except Exception as e:
        logging.exception("Travel verdict could not be accepted")
        return _incomplete(ReasonCategory.VERIFIER_EXCEPTION,
                           f"the check did not finish ({type(e).__name__})")

def create_travel_subgraph(config: AppConfig):
    """Travel department: plan flights and hotel, then verify them."""
    travel_agent = create_travel_agent(config)
    verifier = VerificationAgent(config)

    async def node_travel_plan(state: AgentState):
        return await _run_travel_plan(state, travel_agent, config.storage.db_dir)

    timeout_seconds = config.models.verifier_timeout_seconds

    async def node_verify_travel(state: AgentState) -> Command[Literal["__end__"]]:
        return await _run_verify_travel(state, verifier, timeout_seconds=timeout_seconds,
                                        db_dir=config.storage.db_dir)

    workflow = StateGraph(AgentState)
    workflow.add_node("planner", node_travel_plan)
    workflow.add_node("verifier", node_verify_travel)
    workflow.add_edge(START, "planner")
    workflow.add_edge("planner", "verifier")
    
    return workflow.compile()