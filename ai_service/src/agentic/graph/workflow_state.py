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


def update_workflow(
    state: Mapping[str, Any],
    *,
    status: Optional[WorkflowStatus] = None,
    stage: Optional[WorkflowStage] = None,
    error: Optional[str] = None,
    recoverable: bool = False,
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
            WorkflowError(stage=ctx.current_stage, message=error, recoverable=recoverable),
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
