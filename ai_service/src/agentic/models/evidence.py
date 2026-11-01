# ai_service/src/agentic/models/evidence.py
from __future__ import annotations
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import Field
from .common import (AgenticBaseModel, DataProvenance, utc_now)

class EvidenceType(str, Enum):
    MEDICAL = "medical"
    TRAVEL = "travel"
    VISA = "visa"
    FLIGHT = "flight"
    ACCOMMODATION = "accommodation"
    WEATHER = "weather"
    LOGISTICS = "logistics"
    BUDGET = "budget"
    WEB = "web"
    USER_PROVIDED = "user_provided"

class Evidence(AgenticBaseModel):
    """
    A normalized piece of evidence supporting a decision.
    """
    evidence_id: str
    evidence_type: EvidenceType
    title: str
    content: Dict[str, Any] = Field(default_factory=dict)
    provenance: DataProvenance
    collected_at: datetime = Field(default_factory=utc_now)
    expires_at: Optional[datetime] = None
    is_conflicting: bool = False
    conflict_notes: List[str] = Field(default_factory=list)

class EvidenceCollection(AgenticBaseModel):
    """
    Single evidence container shared by the workflow.

    This is the single source of truth for evidence.
    """
    items: List[Evidence] = Field(default_factory=list)

    def add(self, evidence: Evidence) -> None:
        self.items.append(evidence)

    def extend(self, evidence_items: List[Evidence]) -> None:
        self.items.extend(evidence_items)

    def by_type(self, evidence_type: EvidenceType) -> List[Evidence]:
        return [
            item
            for item in self.items
            if item.evidence_type == evidence_type
        ]

    def get_by_id(self, evidence_id: str) -> Optional[Evidence]:
        for item in self.items:
            if item.evidence_id == evidence_id:
                return item
        return None

class EvidenceGap(AgenticBaseModel):
    """
    Missing evidence that prevents safe planning.
    """
    requirement: str
    reason: str
    blocking: bool = False