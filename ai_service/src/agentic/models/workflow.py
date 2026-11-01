# ai_service/src/agentic/models/workflow.py
from __future__ import annotations
from enum import Enum
from typing import Any, Dict, List
from pydantic import Field
from .common import (AgenticBaseModel, WorkflowStatus)

class WorkflowStage(str, Enum):
    INTAKE = "intake"
    REQUIREMENT_ANALYSIS = "requirement_analysis"
    MEDICAL_PLANNING = "medical_planning"
    MEDICAL_VERIFICATION = "medical_verification"
    TRAVEL_PLANNING = "travel_planning"
    TRAVEL_VERIFICATION = "travel_verification"
    BUDGET_VALIDATION = "budget_validation"
    LOGISTICS_PLANNING = "logistics_planning"
    FINAL_VERIFICATION = "final_verification"
    HUMAN_REVIEW = "human_review"
    FINALIZE = "finalize"
    COMPLETED = "completed"
    ERROR = "error"

class WorkflowError(AgenticBaseModel):
    stage: WorkflowStage
    message: str
    recoverable: bool = False
    details: Dict[str, Any] = Field(default_factory=dict)

class WorkflowDecision(AgenticBaseModel):
    next_stage: WorkflowStage
    reason: str
    requires_human_review: bool = False

class WorkflowContext(AgenticBaseModel):
    """
    Single workflow lifecycle contract.

    Evidence is intentionally NOT stored here.
    Evidence belongs to AgentState.evidence.
    """
    status: WorkflowStatus = WorkflowStatus.ACTIVE
    current_stage: WorkflowStage = WorkflowStage.INTAKE
    errors: List[WorkflowError] = Field(default_factory=list)
    decisions: List[WorkflowDecision] = Field(default_factory=list)
    human_approval_required: bool = False
    human_approval_granted: bool = False