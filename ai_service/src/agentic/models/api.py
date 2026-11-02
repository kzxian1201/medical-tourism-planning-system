"""Request and stream-event models for the HTTP API.

These are the contract with the frontend. `scripts/gen_frontend_types.py`
turns them into TypeScript, so change them here and regenerate rather than
editing the generated file.
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field

from .medical import MedicalPlanOption
from .proposal import FinalProposal
from .travel import AccommodationOption, FlightOptionSummary


class NextStepRequest(BaseModel):
    user_input: str
    session_id: str
    # Firebase uid. Optional so older clients keep working.
    user_id: Optional[str] = None
    status: Optional[str] = "active"
    current_stage: Optional[str] = "initial_query"
    chat_history: List[Any] = Field(default_factory=list)
    session_state: Dict[str, Any] = Field(default_factory=dict)


PlanningType = Literal["medical_plans", "travel_arrangements", "travel_logistics"]

# Logistics suggestions are still free-form dicts from the LLM.
InterruptOption = Union[MedicalPlanOption, FlightOptionSummary, AccommodationOption, Dict[str, Any]]


class InterruptPayload(BaseModel):
    """What the user is being asked to choose or fill in.

    An empty `output` means we need more details from the user before this
    step can run; `message` says what is missing or why we stopped.
    """
    planning_type: PlanningType
    output: List[InterruptOption] = Field(default_factory=list)
    message: Optional[str] = None


class StatusEvent(BaseModel):
    type: Literal["status"] = "status"
    content: str


class TokenEvent(BaseModel):
    type: Literal["token"] = "token"
    content: str


class InterruptEvent(BaseModel):
    type: Literal["interrupt"] = "interrupt"
    data: InterruptPayload


class ResultEvent(BaseModel):
    type: Literal["result"] = "result"
    data: FinalProposal


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    content: str


StreamEvent = Union[StatusEvent, TokenEvent, InterruptEvent, ResultEvent, ErrorEvent]
