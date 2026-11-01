# ai_service/src/agentic/models/medical.py
from __future__ import annotations
from typing import Any, Dict, List, Optional
from pydantic import Field
from .common import (AgenticBaseModel, DataProvenance, MoneyRange, OperationStatus)
from .evidence import Evidence

class HospitalDetails(AgenticBaseModel):
    hospital_type: str = "Unknown"
    certifications: List[str] = Field(default_factory=list,)
    key_specializations: List[str] = Field(default_factory=list,)
    international_services: List[str] = Field(default_factory=list,)

class MedicalPlanningInput(AgenticBaseModel):
    medical_purpose: str
    patient_nationality: str
    destination_country: str
    estimated_budget: Optional[MoneyRange] = None
    departure_date: Optional[str] = None
    travel_date_flexibility: Optional[str] = None
    treatment_urgency: Optional[str] = None
    num_guests: int = Field(default=1, ge=1)
    preferred_medical_language: Optional[str] = None

class MedicalPlanOption(AgenticBaseModel):
    """
    A candidate medical treatment plan.
    """
    id: Optional[str] = None
    treatment_name: str = "Unknown"
    estimated_cost: Optional[MoneyRange] = None
    clinic_name: str = "Unknown"
    clinic_location: str = "Unknown"
    required_recovery_days: int = Field(default=0, ge=0)
    visa_notes: Optional[str] = None
    brief_description: Optional[str] = None
    full_hospital_details: HospitalDetails = Field(default_factory=HospitalDetails)
    full_treatment_details: Dict[str, Any] = Field(default_factory=dict)
    image_url: Optional[str] = None
    provenance: Optional[DataProvenance] = None
    supporting_evidence_ids: List[str] = Field(default_factory=list,)

class MedicalPlanningOutput(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    medical_plan_options: List[MedicalPlanOption] = Field(default_factory=list,)
    message: str = ("Medical planning completed.")
    error: Optional[str] = None
    visa_information: Optional[Any] = None
    evidence: List[Evidence] = Field(default_factory=list,)

class MedicalPlanningLLMOutput(AgenticBaseModel):
    """
    Structured LLM output.

    This model represents candidate decisions produced
    by the LLM. Provenance and evidence linkage should
    be attached by the orchestration layer whenever
    possible.
    """
    medical_plan_options: List[MedicalPlanOption] = Field(default_factory=list,)
