# ai_service/src/agentic/graph/workflow_state.py
"""Helpers for reading and updating `AgentState.workflow`.

`workflow` has no reducer, so every node that changes it must send back the
whole WorkflowContext. These helpers do the copy-and-modify so nodes don't
hand-roll it (and don't fall back to writing ad-hoc keys like `status`, which
LangGraph silently drops because they are not in the schema).
"""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from ..models.common import WorkflowStatus
from ..models.workflow import WorkflowContext, WorkflowError, WorkflowStage

STOPPED = {WorkflowStatus.BLOCKED, WorkflowStatus.ERROR}


def workflow_of(state: Mapping[str, Any]) -> WorkflowContext:
    current = state.get("workflow")
    if isinstance(current, WorkflowContext):
        return current
    if isinstance(current, dict):
        return WorkflowContext.model_validate(current)
    return WorkflowContext()


# User-visible reason for an unexpected planner exception (the details are logged).
INTERNAL_FAILURE = "the planning service hit an internal error (details are in the server log)"
# User-visible reason when the planner used its whole tool-call limit (engineering completion, 2026-12-01).
TOOL_LIMIT_CODE = "tool_limit"
TOOL_LIMIT_FAILURE = ("the planner reached its knowledge-base lookup limit without finding matching records; "
                      "no plan was made and nothing was invented")


def update_workflow(
    state: Mapping[str, Any],
    *,
    status: Optional[WorkflowStatus] = None,
    stage: Optional[WorkflowStage] = None,
    error: Optional[str] = None,
    recoverable: bool = False,
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, WorkflowContext]:
    """Return a state update with the workflow context changed.

    Passing `error` records it against the given (or current) stage and moves
    the workflow to ERROR unless a status is given explicitly.
    """
    ctx = workflow_of(state).model_copy(deep=True)

    if stage is not None:
        ctx.current_stage = stage
    if error:
        ctx.errors = [
            *ctx.errors,
            WorkflowError(stage=ctx.current_stage, message=error, recoverable=recoverable,
                          details=dict(details or {})),
        ]
        if status is None:
            status = WorkflowStatus.ERROR
    if status is not None:
        ctx.status = status

    return {"workflow": ctx}


def status_of(state: Mapping[str, Any]) -> WorkflowStatus:
    return workflow_of(state).status


def is_stopped(state: Mapping[str, Any]) -> bool:
    return status_of(state) in STOPPED


def last_error(state: Mapping[str, Any]) -> Optional[str]:
    errors = workflow_of(state).errors
    return errors[-1].message if errors else None


# W2-3: the medical step stops for the user's input when the profile budget
# cannot be used (invalid value, unsupported currency, or a currency that cannot
# be compared with the cost). The error carries one of these codes so the stop
# can be told apart from the travel step's "missing departure details" stop.
#
# P7-RM-24 (N-1): "budget_currency_unknown" is the same kind of stop, for a cost
# whose currency the model did not state (it is never assumed to be USD).
BUDGET_STOP_CODES = frozenset({"budget_invalid", "budget_currency_mismatch", "budget_currency_unknown"})

# P7-RM-24 (N-2): the over-budget stop (NEEDS_REVIEW, the user may approve a plan)
# carries this code, so the API keys the over-budget choice on it rather than on
# the status alone. It is deliberately NOT a BUDGET_STOP_CODE: that stop shows
# the plans and waits for a choice; the stops above show none.
BUDGET_REVIEW_CODE = "budget_review"
MEDICAL_BUDGET_CODES = BUDGET_STOP_CODES | {BUDGET_REVIEW_CODE}


def budget_stop_message(state: Mapping[str, Any]) -> Optional[str]:
    """The user-facing message of a medical budget stop in this run, else None."""
    ctx = workflow_of(state)
    if ctx.status != WorkflowStatus.NEEDS_INPUT or not ctx.errors:
        return None
    error = ctx.errors[-1]
    if error.stage != WorkflowStage.MEDICAL_PLANNING or error.details.get("code") not in BUDGET_STOP_CODES:
        return None
    return error.message


def budget_review(state: Mapping[str, Any]) -> Optional[WorkflowError]:
    """The over-budget review record of this run (open or approved), else None.

    Only the latest medical budget-review error counts; a new medical run
    removes it (without_budget_stops).
    """
    for error in reversed(workflow_of(state).errors):
        if error.stage == WorkflowStage.MEDICAL_PLANNING and error.details.get("code") == BUDGET_REVIEW_CODE:
            return error
    return None


def open_budget_review(state: Mapping[str, Any]) -> Optional[WorkflowError]:
    """The over-budget stop the run is waiting on right now (NEEDS_REVIEW, not yet approved), else None."""
    ctx = workflow_of(state)
    if ctx.status != WorkflowStatus.NEEDS_REVIEW or not ctx.errors:
        return None
    error = ctx.errors[-1]
    if (error.stage != WorkflowStage.MEDICAL_PLANNING or error.details.get("code") != BUDGET_REVIEW_CODE
            or error.details.get("approved")):
        return None
    return error


def without_budget_stops(state: Mapping[str, Any]) -> Dict[str, Any]:
    """`state` with earlier budget-stop and budget-review errors removed (a new medical run replaces them)."""
    ctx = workflow_of(state).model_copy(deep=True)
    ctx.errors = [e for e in ctx.errors if e.details.get("code") not in MEDICAL_BUDGET_CODES]
    return {**state, "workflow": ctx}
