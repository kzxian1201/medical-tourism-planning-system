# ai_service/src/agentic/graph/graph.py
import logging
import re
import json
from typing import Any, Dict, List, Literal
from langgraph.graph import StateGraph, START, END
from langchain_core.tools import BaseTool
from ai_service.src.agentic.graph.state import AgentState, GraphConfig
from ai_service.src.agentic.graph.workflow_state import (budget_stop_message, is_stopped, last_error, status_of,
                                                         update_workflow, workflow_of)
from ai_service.src.agentic.policies.intent_sovereignty import CITY_MISMATCH_CODE
from ai_service.src.agentic.models.common import ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.logistics import TravelLogisticsOutput
from ai_service.src.agentic.models.medical import MedicalPlanOption
from ai_service.src.agentic.models.medical_recovery import MedicalRecoveryCheck, medical_recovery_note
from ai_service.src.agentic.models.proposal import (
    AccommodationSection,
    FinalProposal,
    FlightSection,
    LogisticsSection,
    MedicalPlanSection,
)
from ai_service.src.agentic.models.travel import AccommodationOption, FlightOptionSummary, WeatherData
from ai_service.src.agentic.models.verification import VerificationDecision, VerificationVerdict, is_pass_for
from ai_service.src.agentic.models.workflow import WorkflowStage
from ai_service.src.agentic.policies.clinical_boundary import DECISION_CODE as CLINICAL_DECISION_CODE, check_clinical_boundary
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.tools.calculate_budget_tool import create_calculate_budget_tool
from ai_service.src.agentic.graph.subgraphs.medical_subgraph import create_medical_subgraph
from ai_service.src.agentic.graph.subgraphs.travel_subgraph import create_travel_subgraph
from ai_service.src.agentic.graph.subgraphs.logistics_subgraph import create_logistics_subgraph

RouteResult = Literal["medical_dept", "travel_dept", "logistics_dept", "close_early"]

def _check_if_flight_mocked(travel_options: Any) -> bool:
    flights = _options(travel_options, "flight_suggestions", FlightOptionSummary)
    return bool(flights and flights[0].provenance and flights[0].provenance.is_mock_data)


HOT_DAY_CELSIUS = 32


def _build_dynamic_disclaimer(is_flight_mocked: bool, weather_data: Any) -> str:
    disclaimer = "This is an AI-generated itinerary. Please consult medical professionals before proceeding."
    if is_flight_mocked:
        disclaimer += " Flight details are estimates and must be checked before booking."

    weather = _as_model(WeatherData, weather_data)
    if weather is None:
        return disclaimer

    condition = weather.condition.lower()
    # "26-34°C": the dash is a range, not a minus sign.
    temps = [float(t) for t in re.findall(r"\d+(?:\.\d+)?", weather.temperature_range)]
    if "rain" in condition or "storm" in condition:
        disclaimer += (
            " Rain is forecast at the destination. Wet pavements raise the risk of falls after"
            " surgery, so door-to-door transport is worth arranging."
        )
    elif temps and max(temps) >= HOT_DAY_CELSIUS:
        disclaimer += (
            " High temperatures are forecast. Keep wound areas cool and dry, and keep any"
            " outdoor activity to the early morning."
        )
    return disclaimer

def _log_data_gaps(proposal: FinalProposal):
    selected = {
        "medical": proposal.medical_plan.selected_plan,
        "flight": proposal.flights.selected_flight,
        "accommodation": proposal.accommodation.selected_accommodation,
        "logistics": proposal.logistics.plan,
    }
    gaps = [name for name, value in selected.items() if value is None]
    if gaps:
        logging.info("Final proposal has empty sections: %s", gaps)

def make_input_guard_node(config: AppConfig):
    """Reject requests that match the banned-keyword list before any planning runs."""
    def node_input_guard(state: AgentState) -> Dict[str, Any]:
        messages = state.get("messages") or []
        content = str(getattr(messages[-1], "content", "")).lower() if messages else ""

        intent = classify_intent(content, state.get("user_profile"), config.domain.banned_keywords)
        if intent == INTENT_BLOCKED:
            logging.warning("Blocked input: banned keyword")
            return update_workflow(
                state,
                status=WorkflowStatus.BLOCKED,
                stage=WorkflowStage.INTAKE,
                error="This request falls outside what GoWell MY can help with.",
                details={"code": "intent_blocked"},
            )
        # AG-11: a request for a clinical determination (fitness to fly or travel after a procedure,
        # whether symptoms allow travel) never reaches the planner. Deterministic; no model call.
        clinical = check_clinical_boundary(getattr(messages[-1], "content", "") if messages else "")
        if clinical.declined:
            logging.warning("Clinical boundary: declined (rules %s)", ",".join(clinical.rules))
            return update_workflow(
                state,
                status=WorkflowStatus.BLOCKED,
                stage=WorkflowStage.INTAKE,
                error=clinical.message,
                details={**clinical.audit(), "code": CLINICAL_DECISION_CODE},
            )
        if intent == INTENT_UNRECOGNISED:
            # WS-A: nothing in the message or the profile says what to plan, so
            # the medical planner (a model call) is not started on a guess.
            logging.info("Unrecognised request: no treatment in the message or the profile")
            return update_workflow(
                state,
                status=WorkflowStatus.BLOCKED,
                stage=WorkflowStage.INTAKE,
                error=UNRECOGNISED_MESSAGE,
                details={"code": "intent_unrecognised"},
            )

        # A new message on an existing thread starts a fresh attempt, so an
        # earlier travel verdict no longer applies, and neither does an earlier
        # retry budget (OD-4: the budget belongs to one run of one operation).
        update = update_workflow(state, status=WorkflowStatus.ACTIVE, stage=WorkflowStage.INTAKE)
        update["travel_verification"] = None
        update["retry_ledger"] = None
        return update
    return node_input_guard


INTENT_BLOCKED, INTENT_PLANNING, INTENT_UNRECOGNISED = "blocked", "planning", "unrecognised"
UNRECOGNISED_MESSAGE = ("I could not tell what you would like to plan. Say which treatment you are looking "
                        "for (for example \"knee replacement in Kuala Lumpur\"), or add it as the medical "
                        "purpose on your Profile page, then send your request again.")
# Words that show a medical-trip planning request. Deliberately broad: the
# guard only stops input with no sign of a request at all; it never decides
# which treatment the user needs.
_PLANNING_SIGNAL = re.compile(
    r"\b(treat\w*|surg\w*|operat\w*|procedur\w*|hospital\w*|clinic\w*|doctor\w*|medic\w*|health\w*|"
    r"therap\w*|replace\w*|transplant\w*|dental|dentist\w*|teeth|tooth|implant\w*|screening|check-?ups?|"
    r"ivf|fertility|cancer|oncolog\w*|cardi\w*|heart|knee|hip|spine|eye|cataract|lasik|cosmetic|"
    r"plastic|consult\w*|diagnos\w*|recover\w*|rehab\w*|physio\w*|pain|injur\w*|plan\w*|trip|travel)\b",
    re.IGNORECASE)


def classify_intent(text: str, profile: Any, banned_keywords: List[str]) -> str:
    """Deterministic intent check before any model call (WS-A).

    blocked: a banned keyword; planning: the message or the profile's medical
    purpose shows a medical-trip request; unrecognised: neither.
    """
    content = (text or "").lower()
    if any(kw in content for kw in banned_keywords):
        return INTENT_BLOCKED
    def field(obj: Any, name: str) -> Any:
        return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)
    # The profile's purpose is on its current trip (TripContext); a flat dict
    # form is accepted too.
    purpose = field(field(profile, "current_trip"), "medical_purpose") or field(profile, "medical_purpose")
    if isinstance(purpose, str) and purpose.strip():
        return INTENT_PLANNING
    return INTENT_PLANNING if _PLANNING_SIGNAL.search(content) else INTENT_UNRECOGNISED


def _as_model(model_cls, value):
    """Accept either the model or its dict form (main.py stores raw dicts on resume)."""
    if value is None or isinstance(value, model_cls):
        return value
    try:
        return model_cls.model_validate(value)
    except Exception:
        logging.warning("Could not read %s from state; leaving it out of the proposal.", model_cls.__name__)
        return None


def _options(travel_options: Any, field: str, model_cls) -> list:
    if travel_options is None:
        return []
    raw = getattr(travel_options, field, None)
    if raw is None and isinstance(travel_options, dict):
        raw = travel_options.get(field)
    return [m for m in (_as_model(model_cls, item) for item in raw or []) if m is not None]


def _recovery_for_proposal(state: AgentState) -> MedicalRecoveryCheck | None:
    """E-3: the S6-B1 recovery check behind the stored travel verdict, for display.

    It is passed through exactly as decided (Strict A), never recomputed. It is
    left out when no check ran, or when the check was made for another medical
    plan than the one now selected, so a result is never shown for the wrong plan.
    """
    verdict = _as_model(VerificationVerdict, state.get("travel_verification"))
    check = getattr(verdict, "medical_recovery", None)
    if not isinstance(check, MedicalRecoveryCheck):
        return None
    plan = state.get("final_selected_medical_plan")
    plan_id = plan.get("id") if isinstance(plan, dict) else getattr(plan, "id", None)
    plan_id = plan_id if isinstance(plan_id, str) and plan_id else None
    if check.medical_plan_id != plan_id:
        logging.warning("Recovery check was made for another medical plan; leaving it out of the proposal.")
        return None
    return check


def _failed_proposal(state: AgentState) -> FinalProposal:
    status = status_of(state)
    reason = last_error(state) or "The plan could not be completed."
    # A medical recovery BLOCK (S6-B1) is fixed by changing the trip dates, not by
    # trying again: say exactly that.
    recovery_note = medical_recovery_note(_as_model(VerificationVerdict, state.get("travel_verification")))
    if status == WorkflowStatus.BLOCKED:
        next_steps = ["Rephrase the request or contact a licensed medical provider directly."]
    elif recovery_note is not None:
        next_steps = [recovery_note]
    else:
        next_steps = ["Check the missing details and try again."]
    return FinalProposal(
        document_title="GoWell MY Itinerary",
        status=ProposalStatus.BLOCKED if status == WorkflowStatus.BLOCKED else ProposalStatus.FAILED,
        disclaimer=reason,
        next_steps=next_steps,
        medical_recovery=_recovery_for_proposal(state),
    )


def _early_next_steps(state: AgentState) -> List[str]:
    budget_stop = budget_stop_message(state)
    if budget_stop is not None:
        return [budget_stop]
    if status_of(state) == WorkflowStatus.NEEDS_INPUT:
        # IC-2 city stop (2026-12-02): the user is told the stop's own reason, not the travel-details prompt.
        errors = workflow_of(state).errors
        if errors and errors[-1].details.get("code") == CITY_MISMATCH_CODE:
            return [errors[-1].message]
        return ["Tell us your departure city and preferred travel dates."]
    return ["Try different travel dates or a nearby departure airport."]


def _review_next_steps(state: AgentState) -> List[str]:
    """What the user should do about a plan that stopped for review."""
    verdict = _as_model(VerificationVerdict, state.get("travel_verification"))
    if verdict is None or verdict.decision == VerificationDecision.PASS:
        # Only the medical stage stops for review otherwise (over budget).
        return ["Review the budget", "Consider alternative treatments or hospitals"]

    recovery_note = medical_recovery_note(verdict)
    if recovery_note is not None:
        return [recovery_note]
    reason = verdict.feedback or "no reason given"
    if verdict.decision == VerificationDecision.HUMAN_REVIEW:
        return [
            f"Have the hospital or a qualified professional review the travel plan: {reason}",
            "GoWell MY cannot approve this on your behalf.",
        ]
    if verdict.decision == VerificationDecision.REVISE:
        return [f"Change the flight or hotel: {reason}"]
    return ["The travel check did not finish. Retry it before relying on this plan."]


def make_finalize_node(budget_tool: BaseTool, early: bool = False):
    """Assemble the FinalProposal from whatever the departments produced.

    The same logic is mounted twice. `finalize` runs after logistics and sits
    behind the approval interrupt. `close_early` handles every route that
    stops short (refused input, failed or over-budget medical plan, no travel
    options); it is not interrupted, because there is nothing to approve.
    """
    async def node_finalize_proposal(state: AgentState) -> Dict[str, Any]:
        done = update_workflow(state, stage=WorkflowStage.FINALIZE)["workflow"]

        if is_stopped(state):
            return {"final_proposal": _failed_proposal(state), "workflow": done}

        try:
            budget = await budget_tool.ainvoke({"session_state": dict(state)})
            financial = budget.financial_summary

            needs_review = status_of(state) == WorkflowStatus.NEEDS_REVIEW
            # Finalize guard (P0-1 M5-A): a plan is only finalized with a PASS
            # the system accepted for exactly the selected flight and hotel,
            # whatever path reached this node (approval, a bare resume, an old
            # checkpoint). Otherwise it stops for review, keeps its content,
            # leaves the stored verdict alone and records not_verified.
            unverified = not early and not needs_review and not is_pass_for(
                state.get("travel_verification"),
                state.get("final_selected_flight"), state.get("final_selected_accommodation"))
            if needs_review:
                status = ProposalStatus.NEEDS_REVIEW
                next_steps = _review_next_steps(state)
            elif early:
                status = ProposalStatus.DRAFT
                next_steps = _early_next_steps(state)
            elif unverified:
                logging.error("Finalize stopped: no accepted PASS for the selected flight and hotel.")
                needs_review = True
                status = ProposalStatus.NEEDS_REVIEW
                next_steps = ["Verify the selected flight and hotel again before relying on this plan."]
                done = update_workflow(
                    {"workflow": done}, status=WorkflowStatus.NEEDS_REVIEW, recoverable=True,
                    error="Travel verification: not_verified: the selected flight and hotel have no accepted PASS",
                )["workflow"]
            else:
                status = ProposalStatus.PLAN_FINALIZED
                next_steps = ["Confirm the treatment plan and date with the hospital",
                              "Check visa requirements", "Book flights and accommodation"]

            medical_options = [
                m for m in (_as_model(MedicalPlanOption, o) for o in state.get("medical_plan_options") or [])
                if m is not None
            ]
            travel = state.get("travel_options")

            proposal = FinalProposal(
                document_title="GoWell MY Itinerary",
                status=status,
                medical_plan=MedicalPlanSection(
                    selected_plan=_as_model(MedicalPlanOption, state.get("final_selected_medical_plan")),
                    alternatives=medical_options,
                ),
                flights=FlightSection(
                    selected_flight=_as_model(FlightOptionSummary, state.get("final_selected_flight")),
                    alternatives=_options(travel, "flight_suggestions", FlightOptionSummary),
                ),
                accommodation=AccommodationSection(
                    selected_accommodation=_as_model(AccommodationOption, state.get("final_selected_accommodation")),
                    alternatives=_options(travel, "accommodation_suggestions", AccommodationOption),
                ),
                logistics=LogisticsSection(plan=_as_model(TravelLogisticsOutput, state.get("logistics_plan"))),
                financial_summary=financial,
                total_estimated_budget=financial.estimated_total,
                disclaimer=_build_dynamic_disclaimer(
                    _check_if_flight_mocked(travel), state.get("weather_info")
                ),
                next_steps=next_steps,
                medical_recovery=_recovery_for_proposal(state),
                human_approval_required=needs_review,
            )

            # Plan quality is judged offline (see evaluators/plan_evaluator.py),
            # not on every request.
            _log_data_gaps(proposal)

            if status == ProposalStatus.PLAN_FINALIZED:
                done.status = WorkflowStatus.COMPLETED
                done.current_stage = WorkflowStage.COMPLETED
            return {"final_proposal": proposal, "financial_summary": financial, "workflow": done}

        except Exception as e:
            logging.exception("Finalize failed")
            failed = update_workflow({"workflow": done}, error=f"Could not assemble the final plan: {e}")
            return {"final_proposal": _failed_proposal(failed), **failed}

    return node_finalize_proposal

def make_output_guard_node():
    """Last check before the proposal leaves the graph: it must serialise
    cleanly, and passport-like numbers are masked."""
    def node_output_guard(state: AgentState) -> Dict[str, Any]:
        proposal = state.get("final_proposal")
        
        if not proposal:
            return {}

        try:
            safe_json_str = proposal.model_dump_json()
            safe_dict = json.loads(safe_json_str)
        except Exception as e:
            logging.exception("Output guard could not serialise the proposal")
            return update_workflow(state, error="Final proposal could not be serialised.")

        passport_pattern = re.compile(r'\b[A-Z]{1,2}\d{6,8}\b')
        
        def sanitize_strings(obj: Any) -> Any:
            """Recursively sanitize sensitive strings in a dictionary"""
            if isinstance(obj, str):
                return passport_pattern.sub("[REDACTED]", obj)
            elif isinstance(obj, dict):
                return {k: sanitize_strings(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [sanitize_strings(i) for i in obj]
            return obj

        sanitized_dict = sanitize_strings(safe_dict)
        proposal_cleaned = FinalProposal(**sanitized_dict)
        
        return {"final_proposal": proposal_cleaned}
    return node_output_guard

def _latest_user_text(state: AgentState) -> str:
    text = state.get("user_input")
    if not text and state.get("messages"):
        text = getattr(state["messages"][-1], "content", "")
    return text if isinstance(text, str) else ""


def route_after_input_guard(state: AgentState) -> RouteResult:
    if status_of(state) == WorkflowStatus.BLOCKED:
        return "close_early"
    # AG-11 backstop on the only edge into the medical planner: a state written past the input guard
    # (e.g. a redo of the medical step) still cannot carry a clinical determination request into it.
    if check_clinical_boundary(_latest_user_text(state)).declined:
        logging.error("Clinical boundary backstop: medical planner not started")
        return "close_early"
    return "medical_dept"


def route_after_medical(state: AgentState) -> RouteResult:
    if is_stopped(state):
        logging.error("Medical stage stopped: %s", last_error(state))
        return "close_early"
    if budget_stop_message(state) is not None:
        # W2-3: the budget can't be used (invalid, or not comparable with the cost).
        logging.warning("Budget needs the user's input; skipping travel and logistics.")
        return "close_early"
    if not state.get("medical_plan_options"):
        logging.error("No medical options produced; skipping travel and logistics.")
        return "close_early"
    if status_of(state) == WorkflowStatus.NEEDS_REVIEW:
        # Over budget: don't spend API calls on flights the user may not take.
        logging.warning("Budget needs review; skipping travel and logistics.")
        return "close_early"
    return "travel_dept"


def route_after_travel(state: AgentState) -> RouteResult:
    if is_stopped(state):
        logging.error("Travel stage stopped: %s", last_error(state))
        return "close_early"
    if status_of(state) == WorkflowStatus.NEEDS_REVIEW:
        # The verifier wants changes, a review, or couldn't finish: don't
        # offer this flight and hotel for approval.
        logging.warning("Travel needs review; not continuing to logistics.")
        return "close_early"
    travel = state.get("travel_options")
    if not _options(travel, "flight_suggestions", FlightOptionSummary) or not _options(
        travel, "accommodation_suggestions", AccommodationOption
    ):
        logging.warning("No flight or accommodation options; skipping logistics.")
        return "close_early"
    # Backstop: whatever happened inside the travel department, logistics is
    # only reached with a PASS the system accepted (accepted_decision), for
    # exactly the selected flight and hotel. The same check as the logistics
    # entry and route_after_logistics: is_pass_for. A model's own PASS, a
    # verdict stored before P0-1, a plain "pass" string or an unvalidated
    # dict never counts; a PASS for another pair says nothing about this one.
    if not is_pass_for(state.get("travel_verification"),
                       state.get("final_selected_flight"), state.get("final_selected_accommodation")):
        logging.error("Travel has no accepted PASS for the selected flight and hotel; not continuing to logistics.")
        return "close_early"
    return "logistics_dept"


def route_after_logistics(state: AgentState) -> Literal["finalize", "close_early"]:
    # R7a: a failed logistics step is never offered for approval. It ends at
    # close_early like a failed travel step (route_after_travel), so the user
    # is not asked to approve a plan whose logistics did not run.
    if is_stopped(state):
        logging.error("Logistics stage stopped: %s", last_error(state))
        return "close_early"
    # The verification binding (unchanged): finalize only for an accepted PASS
    # covering exactly the selected flight and hotel.
    if not is_pass_for(state.get("travel_verification"),
                       state.get("final_selected_flight"), state.get("final_selected_accommodation")):
        return "close_early"
    return "finalize"


def create_main_graph(config: AppConfig, checkpointer=None, enable_interrupts: bool = False):
    """Build the main planning graph.

    input_guard -> medical -> travel -> logistics -> finalize -> output_guard.
    Any stage can short-circuit to close_early instead. Both end nodes always
    produce a FinalProposal (refused, failed and draft ones included).
    """
    budget_tool = create_calculate_budget_tool(config)

    workflow = StateGraph(AgentState, config_schema=GraphConfig)

    workflow.add_node("input_guard", make_input_guard_node(config))
    workflow.add_node("medical_dept", create_medical_subgraph(config))
    workflow.add_node("travel_dept", create_travel_subgraph(config))
    workflow.add_node("logistics_dept", create_logistics_subgraph(config))
    workflow.add_node("finalize", make_finalize_node(budget_tool))
    workflow.add_node("close_early", make_finalize_node(budget_tool, early=True))
    workflow.add_node("output_guard", make_output_guard_node())

    workflow.add_edge(START, "input_guard")
    
    workflow.add_conditional_edges(
        "input_guard",
        route_after_input_guard,
        {"medical_dept": "medical_dept", "close_early": "close_early"})
    
    workflow.add_conditional_edges(
        "medical_dept",
        route_after_medical,
        {
            "travel_dept": "travel_dept",
            "close_early": "close_early",
        }
    )
    
    workflow.add_conditional_edges(
        "travel_dept",
        route_after_travel,
        {
            "logistics_dept": "logistics_dept",
            "close_early": "close_early",
        }
    )
    
    workflow.add_conditional_edges(
        "logistics_dept", route_after_logistics,
        {"finalize": "finalize", "close_early": "close_early"})
    workflow.add_edge("finalize", "output_guard")
    workflow.add_edge("close_early", "output_guard")
    workflow.add_edge("output_guard", END)

    interrupt_nodes = []
    if enable_interrupts:
        if checkpointer is not None:
            interrupt_nodes = ["travel_dept", "logistics_dept", "finalize"]
            logging.info("Approval pauses before: %s", interrupt_nodes)
        else:
            logging.warning("enable_interrupts needs a checkpointer; running without approval pauses")

    if checkpointer is not None:
        app = workflow.compile(
            checkpointer=checkpointer,
            interrupt_before=interrupt_nodes if enable_interrupts else None
        )
    else:
        app = workflow.compile()
        
    return app