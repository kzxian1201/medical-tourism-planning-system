# ai_service/src/agentic/graph/subgraphs/logistics_subgraph.py
import logging
from typing import Any, List, Optional
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command
from langchain_core.messages import HumanMessage
from pydantic import ValidationError
from ai_service.src.agentic.graph.state import AgentState
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.agents.travel_logistics_agent import create_logistics_agent
from ai_service.src.agentic.graph.subgraphs.tool_outputs import collect_profile_patch
from ai_service.src.agentic.graph.runtime_fallback import mark_fallback, planner_agents
from ai_service.src.agentic.graph.retry_budget import (attempt_allowed, failure_suffix, reserve_attempt,
                                                      route_retry, run_attempt, settle_attempt)
from ai_service.src.agentic.graph.workflow_state import update_workflow
from ai_service.src.agentic.models.common import OperationStatus, WorkflowStatus
from ai_service.src.agentic.models.currency_evidence import LOGISTICS, logistics_currency_record
from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
from ai_service.src.agentic.models.retry import FailureKind
from ai_service.src.agentic.models.verification import ReasonCategory, is_pass_for, system_incomplete
from ai_service.src.agentic.models.workflow import WorkflowStage

def _safe_dump(obj: Any) -> Any:
    """Securely extract the representation of objects or dictionaries."""
    if not obj:
        return "None"
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return str(obj)

def _extract_hospital_name(medical_plan: Any) -> str:
    """Safe extraction of hospital name"""
    if not medical_plan:
        return "Unknown"
    if isinstance(medical_plan, dict):
        return medical_plan.get("clinic_name", "Unknown")
    return getattr(medical_plan, "clinic_name", "Unknown")

def _extract_accessibility(user_profile: Any) -> List[str]:
    """Safe extraction of accessibility needs"""
    if not user_profile:
        return []
    if isinstance(user_profile, dict):
        prefs = user_profile.get("preferences", {})
        if isinstance(prefs, dict):
            return prefs.get("accessibility_needs", [])
        return []
    if hasattr(user_profile, "preferences"):
        return getattr(user_profile.preferences, "accessibility_needs", [])
    return []

def _known(value: Any) -> str:
    """A context value as text. Missing values are shown as not provided, never filled in."""
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(item) for item in value if item)
    text = str(value).strip() if value is not None else ""
    return text if text and text.lower() not in {"unknown", "n/a", "none"} else "not provided"


def _plan_value(medical_plan: Any, name: str) -> Any:
    if isinstance(medical_plan, dict):
        return medical_plan.get(name)
    return getattr(medical_plan, name, None)


def _medical_purpose(state: AgentState) -> str:
    """The selected treatment, else the user's stated purpose (C7: the logistics
    system prompt asks for it, but it was never sent)."""
    treatment = _known(_plan_value(state.get("final_selected_medical_plan"), "treatment_name"))
    if treatment != "not provided":
        return treatment
    trip = getattr(state.get("user_profile"), "current_trip", None)
    return _known(getattr(trip, "medical_purpose", None))


def _get_profile_dict(user_profile: Any) -> dict:
    """UserProfile (model or dict) as a plain dict."""
    if hasattr(user_profile, "model_dump"):
        return user_profile.model_dump()
    elif user_profile:
        return dict(user_profile)
    return {}

def _build_logistics_prompt(state: AgentState, accessibility_str: str, dietary_str: str = "not provided") -> dict:
    """Prompt input for the logistics agent.

    It carries everything the logistics system prompt refers to (C7): the
    hospital's location and the medical purpose, and the dietary needs next to
    the accessibility needs. Missing values are shown as not provided.
    """
    safe_flight = _safe_dump(state.get("final_selected_flight"))
    safe_hotel = _safe_dump(state.get("final_selected_accommodation"))
    hospital_name = _extract_hospital_name(state.get("final_selected_medical_plan"))
    weather_context = state.get("weather_info", "Weather unknown.")

    hospital_location = _known(_plan_value(state.get("final_selected_medical_plan"), "clinic_location"))

    travel_context = (f"Flight: {safe_flight}\nHotel: {safe_hotel}\nHospital: {hospital_name}\n"
                      f"Hospital location: {hospital_location}\nMedical purpose: {_medical_purpose(state)}")

    prompt_content = f"""
    Plan local logistics based on this itinerary:
    
    [TRAVEL CONTEXT]
    {travel_context}
    
    [CRITICAL WEATHER FORECAST]
    {weather_context}
    
    =========================================================
    [SINGLE SOURCE OF TRUTH: SPECIAL NEEDS]
    Accessibility: {accessibility_str}
    Dietary: {dietary_str}
    
    ⚠️ CRITICAL INSTRUCTION: The needs listed above are the absolute Single Source of Truth derived from the latest user profile. 
    You MUST adhere to these accessibility and dietary needs strictly. Do NOT make assumptions outside of these parameters.
    =========================================================
    
    *** ACTION REQUIRED ***: If the forecast shows RAIN, explicitly recommend indoor malls (like Gurney Paragon) and door-to-door transport (GrabAssist) to prevent slipping hazards for wheelchair/post-op users.
    """
    
    return {"messages": [HumanMessage(content=prompt_content)]}

OPERATION = "logistics"

_CONTENT_FIELDS = ("airport_pick_up_details", "local_transport_suggestions", "additional_local_services_suggestions",
                   "dietary_recommendations", "sim_card_assistance_info", "leisure_activity_suggestions")


def _logistics_needed(state: AgentState) -> bool:
    """Logistics runs only when the user recorded dietary or accessibility needs or immediate context."""
    prefs = _get_profile_dict(state.get("user_profile")).get("preferences", {}) or {}
    return bool(prefs.get("dietary_needs") or prefs.get("accessibility_needs") or prefs.get("immediate_context"))


def _as_logistics_output(result: Any) -> Optional[TravelLogisticsOutput]:
    if isinstance(result, TravelLogisticsOutput):
        return result
    if isinstance(result, dict):
        try:
            return TravelLogisticsOutput.model_validate(result)
        except ValidationError:
            return None
    return None


def unusable_logistics_result(result: Any) -> Optional[str]:
    """Why a required logistics result cannot be used, or None if it can (owner decision OD-3).

    Missing, malformed, not successful, carrying an error, or with no content at
    all: none of these is a successful logistics step.
    """
    if result is None:
        return "the logistics planner returned no result"
    output = _as_logistics_output(result)
    if output is None:
        return "the logistics planner returned a result that is not a valid logistics plan"
    if output.status is not OperationStatus.SUCCESS:
        return f"the logistics planner reported status {output.status.value}"
    if output.error:
        return f"the logistics planner reported an error: {output.error}"
    if not any(getattr(output, name) for name in _CONTENT_FIELDS):
        return "the logistics planner returned an empty plan"
    return None


def _failed(state: AgentState, reason: str) -> dict:
    return update_workflow(state, stage=WorkflowStage.LOGISTICS_PLANNING,
                           error=f"Logistics planning failed: {reason}{failure_suffix(state, OPERATION)}",
                           recoverable=True)


def check_travel_verified(state: AgentState) -> Command:
    """Entry check: only plan logistics for a flight and hotel that passed verification.

    Routing after travel already requires this, but a run can be resumed
    straight into logistics without that routing running again (a checkpoint
    saved before verdicts recorded their flight and hotel, or a bare resume
    through the LangGraph server). Anything not covered by a PASS stops here
    as INCOMPLETE, which the user can clear by retrying the verification.
    """
    if is_pass_for(state.get("travel_verification"),
                   state.get("final_selected_flight"), state.get("final_selected_accommodation")):
        return Command(goto="planner")
    reason = "the selected flight and hotel have not been verified"
    logging.error("Logistics not started: %s.", reason)
    return Command(goto=END, update={
        "travel_verification": system_incomplete(ReasonCategory.NOT_VERIFIED, reason),
        **update_workflow(state, stage=WorkflowStage.TRAVEL_VERIFICATION, status=WorkflowStatus.NEEDS_REVIEW,
                          error=f"Travel verification: incomplete: {reason}", recoverable=True),
    })


def create_logistics_subgraph(config: AppConfig):
    """Logistics department: local transport, SIM, dietary and leisure suggestions."""
    # Call-time fallback (graph/runtime_fallback.py): agents for other models are built only when used.
    role_agents = planner_agents(config, create_logistics_agent(config), create_logistics_agent)

    async def node_logistics_plan(state: AgentState):
        """Entry of the planning step: skip it, or count the attempt (checkpointed) before it runs."""
        # TODO(W2-9): everyone needs airport transfer and local transport, not
        # just users with special requirements. Kept as-is until the logistics
        # rework so behaviour only changes in one place.
        if not _logistics_needed(state):
            logging.info("Logistics skipped: no dietary or accessibility needs recorded.")
            return {
                "logistics_plan": None,
                **update_workflow(state, stage=WorkflowStage.LOGISTICS_PLANNING),
            }
        return await reserve_attempt(state, OPERATION)

    async def _logistics_attempt(state: AgentState, logistics_agent):
        """One attempt: exactly one agent call under its own deadline (OD-4), then the OD-3 result check."""
        allowed, _ = attempt_allowed(state, OPERATION)
        if not allowed:
            update, _ = settle_attempt(state, OPERATION, kind=FailureKind.TERMINAL, message="retry budget exhausted")
            return {**update, **_failed(state, "the retry budget is exhausted")}

        dietary_needs = (_get_profile_dict(state.get("user_profile")).get("preferences", {}) or {}).get("dietary_needs", [])
        accessibility = _extract_accessibility(state.get("user_profile"))
        agent_input = _build_logistics_prompt(state, _known(accessibility), _known(dietary_needs))

        try:
            response = await run_attempt(lambda: logistics_agent.ainvoke(agent_input))
        except Exception as e:
            logging.exception("Logistics agent failed")
            update, will_retry = settle_attempt(state, OPERATION, error=e)
            if will_retry:
                return update
            return {**update, **_failed({**state, **update}, str(e))}

        # OD-3: required logistics with no usable result is a failure, never a
        # success. It is deterministic, so it is not retried.
        problem = unusable_logistics_result(response.get("structured_response"))
        if problem is not None:
            update, _ = settle_attempt(state, OPERATION, kind=FailureKind.TERMINAL, message=problem)
            return {**update, **_failed(state, problem)}

        update, _ = settle_attempt(state, OPERATION)
        structured = response.get("structured_response")
        result_payload = {
            **update,
            # Right after parsing (E-2.1): was the transfer cost currency stated?
            "currency_evidence": {LOGISTICS: logistics_currency_record(structured)},
            "logistics_plan": _as_logistics_output(structured),
            **update_workflow(state, stage=WorkflowStage.LOGISTICS_PLANNING, status=WorkflowStatus.ACTIVE),
        }
        patch = collect_profile_patch(response.get("messages", []))
        if patch is not None:
            result_payload["user_profile"] = patch
        return result_payload

    async def node_logistics_attempt(state: AgentState):
        """Choose the agent for this attempt (primary, or a VERIFIED call-time fallback), then run it once."""
        _, record = attempt_allowed(state, OPERATION)
        agent, decision = role_agents.for_attempt(record)
        if decision.use_fallback:
            logging.warning("logistics attempt %s uses call-time fallback %s/%s (%s)", record.attempts,
                            decision.provider, decision.model_id, decision.reason)
        update = await _logistics_attempt(state, agent)
        primary = role_agents.candidates[0] if role_agents.candidates else (None, None)
        return mark_fallback(update, OPERATION, record, decision, primary)

    def route_after_reservation(state: AgentState) -> str:
        return "attempt" if _logistics_needed(state) else END

    # Compile Graph
    workflow = StateGraph(AgentState)
    workflow.add_node("check_travel_verified", check_travel_verified)
    workflow.add_node("planner", node_logistics_plan)
    workflow.add_node("attempt", node_logistics_attempt)
    workflow.add_edge(START, "check_travel_verified")
    workflow.add_conditional_edges("planner", route_after_reservation, ["attempt", END])
    workflow.add_conditional_edges("attempt", route_retry(OPERATION, "planner"), ["planner", END])
    
    return workflow.compile()