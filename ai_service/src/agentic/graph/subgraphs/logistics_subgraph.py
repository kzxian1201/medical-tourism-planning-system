# ai_service/src/agentic/graph/subgraphs/logistics_subgraph.py
import logging
from typing import Any, List
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command
from langchain_core.messages import HumanMessage
from ai_service.src.agentic.graph.state import AgentState
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.agents.travel_logistics_agent import create_logistics_agent
from ai_service.src.agentic.graph.subgraphs.tool_outputs import collect_profile_patch
from ai_service.src.agentic.graph.workflow_state import update_workflow
from ai_service.src.agentic.models.common import WorkflowStatus
from ai_service.src.agentic.models.verification import VerificationDecision, VerificationVerdict, is_pass_for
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

def _get_profile_dict(user_profile: Any) -> dict:
    """UserProfile (model or dict) as a plain dict."""
    if hasattr(user_profile, "model_dump"):
        return user_profile.model_dump()
    elif user_profile:
        return dict(user_profile)
    return {}

def _build_logistics_prompt(state: AgentState, accessibility_str: str) -> dict:
    """Prompt input for the logistics agent."""
    safe_flight = _safe_dump(state.get("final_selected_flight"))
    safe_hotel = _safe_dump(state.get("final_selected_accommodation"))
    hospital_name = _extract_hospital_name(state.get("final_selected_medical_plan"))
    weather_context = state.get("weather_info", "Weather unknown.")

    travel_context = f"Flight: {safe_flight}\nHotel: {safe_hotel}\nHospital: {hospital_name}"

    prompt_content = f"""
    Plan local logistics based on this itinerary:
    
    [TRAVEL CONTEXT]
    {travel_context}
    
    [CRITICAL WEATHER FORECAST]
    {weather_context}
    
    =========================================================
    [SINGLE SOURCE OF TRUTH: SPECIAL NEEDS]
    Accessibility & Dietary: {accessibility_str}
    
    ⚠️ CRITICAL INSTRUCTION: The needs listed above are the absolute Single Source of Truth derived from the latest user profile. 
    You MUST adhere to these accessibility and dietary needs strictly. Do NOT make assumptions outside of these parameters.
    =========================================================
    
    *** ACTION REQUIRED ***: If the forecast shows RAIN, explicitly recommend indoor malls (like Gurney Paragon) and door-to-door transport (GrabAssist) to prevent slipping hazards for wheelchair/post-op users.
    """
    
    return {"messages": [HumanMessage(content=prompt_content)]}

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
        "travel_verification": VerificationVerdict(decision=VerificationDecision.INCOMPLETE, feedback=reason),
        **update_workflow(state, stage=WorkflowStage.TRAVEL_VERIFICATION, status=WorkflowStatus.NEEDS_REVIEW,
                          error=f"Travel verification: incomplete: {reason}", recoverable=True),
    })


def create_logistics_subgraph(config: AppConfig):
    """Logistics department: local transport, SIM, dietary and leisure suggestions."""
    logistics_agent = create_logistics_agent(config)

    async def node_logistics_plan(state: AgentState):
        p_dict = _get_profile_dict(state.get("user_profile"))
        prefs = p_dict.get("preferences", {}) or {}
        
        dietary_needs = prefs.get("dietary_needs", [])
        accessibility_needs = prefs.get("accessibility_needs", [])
        immediate_context = prefs.get("immediate_context", "")

        # TODO(W2-9): everyone needs airport transfer and local transport, not
        # just users with special requirements. Kept as-is until the logistics
        # rework so behaviour only changes in one place.
        if not dietary_needs and not accessibility_needs and not immediate_context:
            logging.info("Logistics skipped: no dietary or accessibility needs recorded.")
            return {
                "logistics_plan": None,
                **update_workflow(state, stage=WorkflowStage.LOGISTICS_PLANNING),
            }
        
        accessibility_str = _extract_accessibility(state.get("user_profile"))
        agent_input = _build_logistics_prompt(state, str(accessibility_str))

        try:
            response = await logistics_agent.ainvoke(agent_input)
        except Exception as e:
            logging.exception("Logistics agent failed")
            return update_workflow(state, stage=WorkflowStage.LOGISTICS_PLANNING, error=f"Logistics planning failed: {e}", recoverable=True)

        result_payload = {
            "logistics_plan": response.get("structured_response"),
            **update_workflow(state, stage=WorkflowStage.LOGISTICS_PLANNING, status=WorkflowStatus.ACTIVE),
        }
        patch = collect_profile_patch(response.get("messages", []))
        if patch is not None:
            result_payload["user_profile"] = patch
        return result_payload

    # Compile Graph
    workflow = StateGraph(AgentState)
    workflow.add_node("check_travel_verified", check_travel_verified)
    workflow.add_node("planner", node_logistics_plan)
    workflow.add_edge(START, "check_travel_verified")
    workflow.add_edge("planner", END)
    
    return workflow.compile()