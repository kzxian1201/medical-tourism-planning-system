# ai_service/src/agentic/models/proposal.py
from __future__ import annotations
from typing import List, Optional
from pydantic import Field
from .budget import FinancialSummary
from .common import (AgenticBaseModel, Money,ProposalStatus)
from .logistics import TravelLogisticsOutput
from .medical import MedicalPlanOption
from .medical_recovery import MedicalRecoveryCheck
from .travel import (AccommodationOption, FlightOptionSummary)

class MedicalPlanSection(AgenticBaseModel):
    selected_plan: Optional[MedicalPlanOption] = None
    alternatives: List[MedicalPlanOption] = Field(default_factory=list)

class FlightSection(AgenticBaseModel):
    selected_flight: Optional[FlightOptionSummary] = None
    alternatives: List[FlightOptionSummary] = Field(default_factory=list)

class AccommodationSection(AgenticBaseModel):
    selected_accommodation: Optional[AccommodationOption] = None
    alternatives: List[AccommodationOption] = Field(default_factory=list)

class LogisticsSection(AgenticBaseModel):
    plan: Optional[TravelLogisticsOutput] = None

class FinalProposal(AgenticBaseModel):
    """
    Final boundary of the planning workflow.

    Nothing should be presented to the frontend as a
    finalized medical tourism plan without passing through
    this model.
    """
    document_title: str
    status: ProposalStatus
    medical_plan: MedicalPlanSection = Field(default_factory=MedicalPlanSection)
    flights: FlightSection = Field(default_factory=FlightSection)
    accommodation: AccommodationSection = Field(default_factory=AccommodationSection)
    logistics: LogisticsSection = Field(default_factory=LogisticsSection)
    financial_summary: FinancialSummary = Field(default_factory=FinancialSummary)
    # Same value as financial_summary.estimated_total (E-2): the counted part of
    # the estimate, or None when nothing could be counted. Whether it is the whole
    # trip is financial_summary.budget_status; it is never a placeholder 0.
    total_estimated_budget: Optional[Money] = None
    disclaimer: str
    # E-3: the system's medical recovery check (S6-B1) behind the travel verdict,
    # shown as it was decided: never recomputed here and never made by a model.
    # None when no check ran (e.g. travel never reached, older sessions) or when
    # it was made for a different medical plan than the selected one.
    medical_recovery: Optional[MedicalRecoveryCheck] = None
    next_steps: List[str] = Field(default_factory=list)
    evidence_ids: List[str] = Field(default_factory=list)
    verification_passed: bool = False
    human_approval_required: bool = False
    human_approval_granted: bool = False