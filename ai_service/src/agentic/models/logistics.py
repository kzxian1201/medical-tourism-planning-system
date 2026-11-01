# ai_service/src/agentic/models/logistics.py
from __future__ import annotations
from typing import Any, Dict, List, Optional
from pydantic import Field
from .common import (AgenticBaseModel, DataProvenance, Money, OperationStatus)

class TransportOption(AgenticBaseModel):
    id: str
    service_name: str
    type: str
    provider: str
    estimated_cost_per_transfer: Optional[Money] = None
    contact_info: Optional[str] = None
    notes: str = ""
    country: str
    city: str
    accessibility_features: List[str] = Field(default_factory=list)
    provenance: Optional[DataProvenance] = None

class TravelLogisticsInput(AgenticBaseModel):
    medical_purpose: Optional[str] = None
    medical_destination_city: str
    medical_destination_country: str
    medical_stay_start_date: str
    medical_stay_end_date: str
    num_guests: int = Field(default=1, ge=1)
    airport_pick_up_required: bool = False
    local_transportation_needs: List[str] = Field(default_factory=list)
    additional_local_services_needed: List[str] = Field(default_factory=list)
    dietary_needs: List[str] = Field(default_factory=list)
    sim_card_assistance_needed: bool = False
    leisure_activities_interest: List[str] = Field(default_factory=list)
    patient_accessibility_needs: Optional[str] = None

class TravelLogisticsOutput(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    airport_pick_up_details: Optional[TransportOption] = None
    local_transport_suggestions: List[TransportOption] = Field(default_factory=list)
    additional_local_services_suggestions: List[Dict[str, Any]] = Field(default_factory=list)
    dietary_recommendations: List[Dict[str, Any]] = Field(default_factory=list)
    sim_card_assistance_info: Optional[Dict[str, Any]] = None
    leisure_activity_suggestions: List[Dict[str, Any]] = Field(default_factory=list)
    message: str = ("Travel logistics planned.")
    error: Optional[str] = None

class TravelLogisticsLLMOutput(AgenticBaseModel):
    additional_local_services_suggestions: List[Dict[str, Any]] = Field(default_factory=list)
    dietary_recommendations: List[Dict[str, Any]] = Field(default_factory=list)
    sim_card_assistance_info: Optional[Dict[str, Any]] = None
    leisure_activity_suggestions: List[Dict[str, Any]] = Field(default_factory=list)