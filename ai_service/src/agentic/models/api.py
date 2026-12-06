# ai_service/src/agentic/models/api.py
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
    # Deprecated: the identity comes from the verified token. A value that is sent
    # must equal the verified uid, otherwise the request is refused.
    user_id: Optional[str] = None
    status: Optional[str] = "active"
    current_stage: Optional[str] = "initial_query"
    chat_history: List[Any] = Field(default_factory=list)
    session_state: Dict[str, Any] = Field(default_factory=dict)


class SessionCreated(BaseModel):
    session_id: str


PlanningType = Literal["medical_plans", "travel_arrangements", "travel_logistics"]
# Set when the deterministic medical recovery check stopped the plan (S6-B1 F2):
# another option, a retry or regenerated options cannot change it.
RecoveryStop = Literal["incomplete", "block"]

# Set when the medical step itself stopped with no option kept (2026-12-06): "budget" (the profile budget can't be
# used, W2-3) or "city_mismatch" (no proposed clinic is in the city the user chose, IC-2). Typed text cannot change
# either: the composer closes and the backend holds free text (HOLD). Start a new plan, or regenerate explicitly.
MedicalStop = Literal["budget", "city_mismatch"]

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
    # None for every ordinary step; see RecoveryStop.
    recovery_stop: Optional[RecoveryStop] = None
    # None for every ordinary step; see MedicalStop.
    medical_stop: Optional[MedicalStop] = None


class StatusEvent(BaseModel):
    type: Literal["status"] = "status"
    content: str


class TokenEvent(BaseModel):
    type: Literal["token"] = "token"
    content: str


class InterruptEvent(BaseModel):
    type: Literal["interrupt"] = "interrupt"
    data: InterruptPayload


class InterruptedEvent(BaseModel):
    """The last run stopped inside this step, so there is nothing to choose yet (NF-25).

    The step is run again with an ordinary redo; nothing was approved or skipped.
    """
    type: Literal["interrupted"] = "interrupted"
    step: Literal["medical_dept"]
    content: str


class ResultEvent(BaseModel):
    type: Literal["result"] = "result"
    data: FinalProposal


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    content: str


StreamEvent = Union[StatusEvent, TokenEvent, InterruptEvent, InterruptedEvent, ResultEvent, ErrorEvent]
