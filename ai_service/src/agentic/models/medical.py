# ai_service/src/agentic/models/medical.py
from __future__ import annotations
from typing import Any, Dict, List, Optional
from pydantic import Field, field_validator
from pydantic.json_schema import SkipJsonSchema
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

class CatalogueRef(AgenticBaseModel):
    """A GoCare knowledge-base entry an option was matched to (E-4).

    Seed data in a local catalogue: it says the name is in GoCare's catalogue,
    not that the details are current, verified or available.
    """
    entity_id: str
    name: str
    # Date of the knowledge-base record (YYYY-MM-DD), when it has one.
    last_updated: Optional[str] = None
    # The record's own source description, e.g. "GoCare Curated Seed Data".
    source: Optional[str] = None
    # DATA-06: the record's stored verification status (verified /
    # recorded_unverified / unknown / synthetic), read by code from the KB, never
    # from the model. A record that states none, or a plan stored before this
    # field existed, is "unknown".
    verification_status: str = "unknown"


class CatalogueMatch(AgenticBaseModel):
    """Which knowledge-base entries an option's hospital and treatment match (E-4).

    None for a part means there is no single matching entry: that part is
    shown as reported by the planning assistant, not verified.
    """
    hospital: Optional[CatalogueRef] = None
    treatment: Optional[CatalogueRef] = None


class MedicalPlanOption(AgenticBaseModel):
    """
    A candidate medical treatment plan.
    """
    id: Optional[str] = None
    treatment_name: str = "Unknown"
    estimated_cost: Optional[MoneyRange] = None
    clinic_name: str = "Unknown"
    clinic_location: str = "Unknown"
    # Planned recovery days from the medical planner (an LLM estimate, not
    # clinical advice). None means not available; see _recovery_days below.
    required_recovery_days: Optional[int] = None
    # System-owned (S6-B1): True only when the planner's parsed output supplied
    # a genuine non-negative integer. Set by stamp_recovery_provenance() in
    # node_medical_planner, which overwrites whatever the model sent. Hidden from
    # the LLM and frontend schemas, but kept in model_dump() so it survives
    # checkpoints. Plans stored before S6-B1 load as False (unverified).
    recovery_days_attested: SkipJsonSchema[bool] = False
    # System-owned (E-4): the knowledge-base entries this plan's clinic and
    # treatment match, set by stamp_catalogue_match() (tools/medical_catalogue.py)
    # in node_medical_planner, overwriting anything the model sent. Like
    # recovery_days_attested: hidden from the LLM and frontend schemas, kept in
    # model_dump(). None means not classified (plans stored before E-4).
    # The model's own `provenance` field is never used for this: it is model output.
    catalogue_match: SkipJsonSchema[Optional[CatalogueMatch]] = None
    # System-owned (IC-2, 2026-12-02): the clinic-city check against the user's medical city, set by
    # node_medical_planner (policies/intent_sovereignty.location_check). A plain JSON record; hidden from the
    # LLM and frontend schemas like catalogue_match. None means no check ran (no city requested, or older plan).
    location_check: SkipJsonSchema[Optional[Dict[str, Any]]] = None
    visa_notes: Optional[str] = None
    brief_description: Optional[str] = None
    full_hospital_details: HospitalDetails = Field(default_factory=HospitalDetails)
    full_treatment_details: Dict[str, Any] = Field(default_factory=dict)
    image_url: Optional[str] = None
    provenance: Optional[DataProvenance] = None
    supporting_evidence_ids: List[str] = Field(default_factory=list,)
    # System-owned (2026-12-06, trust boundary): what the planner itself wrote as provenance and evidence ids, kept
    # for audit only and never read as evidence. Set by quarantine_source_claims() in node_medical_planner, which
    # overwrites anything the model sent here. Hidden from the LLM and frontend schemas, kept in model_dump().
    model_claimed_provenance: SkipJsonSchema[Optional[Dict[str, Any]]] = None
    model_claimed_evidence_ids: SkipJsonSchema[List[str]] = Field(default_factory=list)

    @field_validator("required_recovery_days", mode="before")
    @classmethod
    def _recovery_days(cls, value: Any) -> Optional[int]:
        """Keep only a genuine non-negative int (0 included); anything else is None.

        bool, str, float and negative values are not coerced and do not fail
        the whole plan: they become None, which the recovery check reports as
        unavailable (S6-B1 Q1).
        """
        return value if is_recovery_days(value) else None


def is_recovery_days(value: Any) -> bool:
    """A usable recovery-day count: a real int (not bool) that is >= 0."""
    return type(value) is int and value >= 0


def stamp_recovery_provenance(option: MedicalPlanOption) -> MedicalPlanOption:
    """Record whether this freshly parsed plan supplied its recovery days.

    Call right after the planner output is parsed, before the plan is stored:
    only then does model_fields_set still say what the output contained. Any
    recovery_days_attested value from the output itself is overwritten.
    """
    option.recovery_days_attested = (
        "required_recovery_days" in option.model_fields_set
        and is_recovery_days(option.required_recovery_days)
    )
    return option

# A planner may mark its own data as synthetic (this only lowers trust). Kept, with scores at zero, so the
# synthetic label still shows; any other provenance the planner writes is a claim, not a source.
SYNTHETIC_CLAIM_SOURCE = "synthetic data (declared by the planner output; not a verified source)"


def quarantine_source_claims(option: MedicalPlanOption) -> MedicalPlanOption:
    """Keep the planner's source claims for audit, out of the fields read as evidence (2026-12-06).

    Call right after stamp_catalogue_match(). A model-written provenance never becomes a source: it is moved to
    model_claimed_provenance and `provenance` is cleared. The only exception is a claim that the data is synthetic,
    which is kept with zero confidence and authority. Evidence ids stay only when they name a knowledge-base record
    this option's clinic or treatment matched (catalogue_match, system-owned); the rest move to
    model_claimed_evidence_ids. Nothing is ever raised to a verified status here.
    """
    claimed = option.provenance
    option.model_claimed_provenance = claimed.model_dump(mode="json") if claimed is not None else None
    option.model_claimed_evidence_ids = list(option.supporting_evidence_ids)
    match = option.catalogue_match
    matched = {ref.entity_id for ref in ((match.hospital, match.treatment) if match else ()) if ref is not None}
    option.supporting_evidence_ids = [i for i in option.supporting_evidence_ids if i in matched]
    option.provenance = (DataProvenance(source=SYNTHETIC_CLAIM_SOURCE, timestamp=claimed.timestamp,
                                        confidence_score=0.0, authority_score=0.0, is_mock_data=True)
                         if claimed is not None and claimed.is_mock_data else None)
    return option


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
