# ai_service/src/agentic/graph/subgraphs/medical_subgraph.py
import asyncio
import logging
import re
from typing import Any, List, Optional, Tuple

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from ai_service.src.agentic.agents.medical_planning_agent import create_medical_agent
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.state import AgentState
from ai_service.src.agentic.graph.subgraphs.tool_outputs import collect_profile_patch
from ai_service.src.agentic.graph.workflow_state import update_workflow
from ai_service.src.agentic.models.common import WorkflowStatus
from ai_service.src.agentic.models.medical import MedicalPlanOption
from ai_service.src.agentic.models.profile import UserProfile
from ai_service.src.agentic.models.workflow import WorkflowStage
from ai_service.src.agentic.policies.budget import BUDGET_TOLERANCE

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
        user_profile.model_dump_json(indent=2)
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


async def _run_agent_with_retry(agent, agent_input: dict, max_retries: int):
    """Run the medical agent until it returns at least one option.

    Returns (options, messages_from_last_attempt, error_or_None).
    """
    messages: list = []
    last_error = "The planner did not return any treatment options."

    for attempt in range(1, max_retries + 1):
        try:
            response = await agent.ainvoke(agent_input)
            messages = response.get("messages", [])
            output = response.get("structured_response")
            if output is not None and output.medical_plan_options:
                logging.info("Medical plan generated on attempt %d", attempt)
                return output.medical_plan_options, messages, None
            logging.warning("Attempt %d: no structured medical options", attempt)
        except Exception as e:
            logging.exception("Medical planning attempt %d failed", attempt)
            last_error = f"Medical planning failed: {e}"

        if attempt < max_retries:
            await asyncio.sleep(2 ** (attempt - 1))

    return [], messages, last_error


def create_medical_subgraph(config: AppConfig):
    medical_agent = create_medical_agent(config)

    async def node_medical_planner(state: AgentState, config: RunnableConfig) -> dict:
        max_retries = config.get("configurable", {}).get("max_retries", 3)

        try:
            agent_input = _prepare_medical_inputs(state)
        except ValueError as e:
            return update_workflow(state, stage=STAGE, error=str(e))

        options, messages, error = await _run_agent_with_retry(medical_agent, agent_input, max_retries)

        update: dict = {}
        patch = collect_profile_patch(messages)
        if patch is not None:
            update["user_profile"] = patch

        if error:
            update.update(update_workflow(state, stage=STAGE, error=error, recoverable=True))
            return update

        selected = options[0]
        update["medical_plan_options"] = options
        update["final_selected_medical_plan"] = selected

        profile = state.get("user_profile")
        if not isinstance(profile, UserProfile):
            profile = None
        note = check_budget(selected, profile)

        status = WorkflowStatus.ACTIVE
        if note:
            cost, _ = _plan_cost(selected)
            budget, _ = budget_ceiling(profile.current_trip.estimated_budget)
            if cost / budget - 1 > BUDGET_TOLERANCE:
                status = WorkflowStatus.NEEDS_REVIEW
                note += " Travel planning is paused until you adjust the budget or choose another option."
            selected.brief_description = f"{note} {selected.brief_description or ''}".strip()

        update.update(update_workflow(state, stage=STAGE, status=status))
        return update

    workflow = StateGraph(AgentState)
    workflow.add_node("planner", node_medical_planner)
    workflow.add_edge(START, "planner")
    workflow.add_edge("planner", END)
    return workflow.compile()
