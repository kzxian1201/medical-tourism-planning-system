# ai_service/src/agentic/graph/policy_routing.py
from __future__ import annotations
from typing import Any, Dict
from ..policies.decision import PolicyAction

def route_policy_result(state: Dict[str, Any]) -> str:
    """
    Route the Graph according to the aggregate policy decision.

    The policy layer (PolicyRunner -> PolicyEvaluationAdapter) has
    already evaluated all policies for the current phase and written
    the canonical `policy_decision` into AgentState.

    This function only translates that state value into a Graph
    route. It does NOT evaluate policies, does NOT recompute a
    decision, and does NOT fall back to re-running the PolicyRunner.
    Evaluation is the Runner's boundary; routing is this module's
    boundary, and the two must not be conflated.
    """
    decision = state.get("policy_decision")

    if not decision:
        # No decision has been recorded yet. Fail closed rather than
        # guessing a safe default.
        return PolicyAction.HALT.value

    action = decision.get("action")

    if action in {
        PolicyAction.CONTINUE.value,
        PolicyAction.RETRY.value,
        PolicyAction.HUMAN_REVIEW.value,
        PolicyAction.HALT.value,
    }:
        return action

    # Fail closed when the decision is malformed or references an
    # action outside the canonical PolicyAction set.
    return PolicyAction.HALT.value

def route_after_policy(state: Dict[str, Any]) -> str:
    """
    LangGraph conditional-edge adapter.
    """
    return route_policy_result(state)