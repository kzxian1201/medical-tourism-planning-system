# ai_service/src/agentic/graph/subgraphs/travel_subgraph.py
import logging
import json
import re
from typing import Any, Literal, Optional, Union
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command
from langchain_core.messages import HumanMessage
from ai_service.src.agentic.graph.state import AgentState
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.agents.travel_arrangement_agent import create_travel_agent
from ai_service.src.agentic.agents.verification_agent import VerificationAgent
from ai_service.src.agentic.graph.subgraphs.tool_outputs import collect_knowledge_events, collect_profile_patch
from ai_service.src.agentic.graph.workflow_state import update_workflow
from ai_service.src.agentic.models.common import WorkflowStatus
from ai_service.src.agentic.models.verification import (
    VerificationDecision,
    VerificationOutput,
    VerificationVerdict,
    option_id,
)
from ai_service.src.agentic.models.workflow import WorkflowStage

def _safe_serialize(obj: Any) -> str:
    """JSON for a model, dict or None."""
    if obj is None:
        return "None"
    if hasattr(obj, "model_dump_json"):
        return obj.model_dump_json()
    if isinstance(obj, dict):
        return json.dumps(obj, default=str)
    return str(obj)

def _safe_dump(obj: Any) -> Union[dict, Any]:
    """Plain dict from a model or dict."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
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
    {_safe_serialize(user_profile)}
    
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
        "final_selected_flight": flight,
        "final_selected_accommodation": hotel,
        "weather_info": getattr(travel_output, "weather_info", None),
    }

def _prepare_verification_data(state: AgentState) -> tuple[dict, dict] | None:
    """(plan snapshot, profile) for the verifier, or None if there's nothing to check."""
    flight = state.get("final_selected_flight")
    hotel = state.get("final_selected_accommodation")
    
    if not flight and not hotel:
        return None
        
    plan_snapshot = {
        "flight": _safe_dump(flight),
        "hotel": _safe_dump(hotel)
    }
    profile_dict = _safe_dump(state.get("user_profile"))
    return plan_snapshot, profile_dict

async def _run_travel_plan(state: AgentState, travel_agent: Any) -> dict:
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
        return update_workflow(state, stage=WorkflowStage.TRAVEL_PLANNING, error=f"Travel planning failed: {e}", recoverable=True)

    result_payload = _extract_travel_success_data(response)
    if result_payload is None:
        return update_workflow(state, stage=WorkflowStage.TRAVEL_PLANNING, error="The travel planner returned no options.", recoverable=True)
    result_payload.update(update_workflow(state, stage=WorkflowStage.TRAVEL_PLANNING, status=WorkflowStatus.ACTIVE))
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

    Only a real VerificationOutput carrying a real VerificationVerdict with a
    known decision counts. Anything else (None, dicts, objects built without
    validation) raises, and the caller turns that into INCOMPLETE.
    """
    if not isinstance(result, VerificationOutput):
        raise TypeError(f"verifier returned {type(result).__name__}, not VerificationOutput")
    verdict = result.verdict
    if not isinstance(verdict, VerificationVerdict):
        raise TypeError(f"verifier verdict is {type(verdict).__name__}, not VerificationVerdict")
    if not isinstance(verdict.decision, VerificationDecision):
        raise ValueError(f"unknown verification decision {verdict.decision!r}")
    return verdict


def _incomplete(reason: str) -> VerificationVerdict:
    return VerificationVerdict(decision=VerificationDecision.INCOMPLETE, feedback=reason)


async def _run_verify_travel(state: AgentState, verifier: VerificationAgent) -> Command[Literal["__end__"]]:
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
        verdict = _incomplete("no complete flight and hotel selection to verify")
    else:
        plan_snapshot, profile_dict = _prepare_verification_data(state)
        try:
            result = await verifier.verify_plan(
                user_profile=profile_dict,
                plan_data=plan_snapshot,
                scope="travel"
            )
            verdict = _usable_verdict(result)
        except Exception as e:
            logging.exception("Travel verification could not be completed")
            verdict = _incomplete(f"the check did not finish ({type(e).__name__})")
        # Record exactly which pair was checked, so a later change of flight
        # or hotel can't inherit this verdict.
        verdict = verdict.model_copy(update={
            "verified_flight_id": option_id(flight),
            "verified_accommodation_id": option_id(hotel),
        })

    update: dict = {"travel_verification": verdict}
    reason = verdict.feedback or "no reason given"

    if verdict.decision == VerificationDecision.PASS:
        logging.info("Travel plan passed verification")
        return Command(update=update, goto=END)

    if verdict.decision == VerificationDecision.BLOCK:
        logging.warning("Travel plan blocked by verification: %s", reason)
        update.update(update_workflow(
            state, stage=WorkflowStage.TRAVEL_VERIFICATION,
            error=f"Travel plan failed verification: {reason}",
        ))
        return Command(update=update, goto=END)

    logging.warning("Travel plan needs review (%s): %s", verdict.decision.value, reason)
    update.update(update_workflow(
        state, stage=WorkflowStage.TRAVEL_VERIFICATION,
        status=WorkflowStatus.NEEDS_REVIEW,
        error=f"Travel verification: {verdict.decision.value}: {reason}",
        recoverable=True,
    ))
    return Command(update=update, goto=END)

def create_travel_subgraph(config: AppConfig):
    """Travel department: plan flights and hotel, then verify them."""
    travel_agent = create_travel_agent(config)
    verifier = VerificationAgent(config)

    async def node_travel_plan(state: AgentState):
        return await _run_travel_plan(state, travel_agent)

    async def node_verify_travel(state: AgentState) -> Command[Literal["__end__"]]:
        return await _run_verify_travel(state, verifier)

    workflow = StateGraph(AgentState)
    workflow.add_node("planner", node_travel_plan)
    workflow.add_node("verifier", node_verify_travel)
    workflow.add_edge(START, "planner")
    workflow.add_edge("planner", "verifier")
    
    return workflow.compile()