# ai_service/src/agentic/models/requirements.py
from __future__ import annotations
from typing import List, Optional
from pydantic import Field
from .common import (AgenticBaseModel, MoneyRange)

class PlanningRequirements(AgenticBaseModel):
    """
    Normalized requirements extracted from conversation.

    This is NOT the user profile.

    It represents requirements for the current
    planning request.
    """
    medical_purpose: Optional[str] = None
    patient_nationality: Optional[str] = None
    destination_country: Optional[str] = None
    destination_city: Optional[str] = None
    origin_city: Optional[str] = None
    departure_date: Optional[str] = None
    return_date: Optional[str] = None
    travel_date_flexibility: Optional[str] = None
    treatment_urgency: Optional[str] = None
    budget: Optional[MoneyRange] = None
    num_guests: int = Field(default=1, ge=1)
    flight_preferences: List[str] = Field(default_factory=list)
    accommodation_requirements: List[str] = Field(default_factory=list)
    accessibility_needs: List[str] = Field(default_factory=list)
    dietary_needs: List[str] = Field(default_factory=list)
    leisure_interests: List[str] = Field(default_factory=list)
    visa_assistance_needed: bool = False
    airport_pickup_required: bool = False
    sim_card_assistance_needed: bool = False

class RequirementGap(AgenticBaseModel):
    field: str
    reason: str
    blocking: bool = False

class RequirementAnalysis(AgenticBaseModel):
    requirements: PlanningRequirements
    missing_requirements: List[RequirementGap] = Field(default_factory=list)
    is_ready_for_medical_planning: bool = False
    is_ready_for_travel_planning: bool = False