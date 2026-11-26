# ai_service/src/agentic/models/common.py
from __future__ import annotations
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import (BaseModel, ConfigDict, Field, field_validator, model_validator)

PROVENANCE_DESCRIPTION = ("Data provenance information for auditability.")

def utc_now() -> datetime:
    """
    Return a timezone-aware UTC datetime.
    """
    return datetime.now(timezone.utc)

class AgenticBaseModel(BaseModel):
    """
    Base model shared by domain models.

    Extra fields are ignored intentionally to preserve
    compatibility with existing LLM/API payloads during
    the migration.
    """
    model_config = ConfigDict(
        extra="ignore",
        validate_assignment=True,
        str_strip_whitespace=True,
    )

    def __str__(self) -> str:
        # LangChain falls back to str() when a tool returns a model it cannot
        # json.dumps. Emitting JSON keeps tool results readable for the LLM and
        # lets the graph parse them back into typed objects.
        return self.model_dump_json()

class OperationStatus(str, Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    BLOCKED = "blocked"

class WorkflowStatus(str, Enum):
    ACTIVE = "active"
    # Waiting on the user: missing details or a decision (e.g. over budget).
    NEEDS_INPUT = "needs_input"
    NEEDS_REVIEW = "needs_review"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    ERROR = "error"

class ProposalStatus(str, Enum):
    DRAFT = "draft"
    PLAN_FINALIZED = "plan_finalized"
    # Plan exists but the user has to decide something first (budget, dates).
    NEEDS_REVIEW = "needs_review"
    BLOCKED = "blocked"
    FAILED = "failed"

class Money(AgenticBaseModel):
    """
    A single monetary amount.

    Monetary values are represented numerically internally.
    """
    amount: float = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()

    def __float__(self) -> float:
        return self.amount

class MoneyRange(AgenticBaseModel):
    """
    Represents a monetary range.

    Invariants:
        min >= 0
        max >= 0
        min <= max
    """
    min: float = Field(..., ge=0,)
    max: float = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()

    @model_validator(mode="after")
    def validate_range(self) -> "MoneyRange":
        if self.min > self.max:
            raise ValueError("Minimum value cannot exceed maximum value.")
        return self

    @property
    def midpoint(self) -> float:
        return (self.min + self.max) / 2

    @property
    def is_exact(self) -> bool:
        return self.min == self.max

class OperationResult(AgenticBaseModel):
    """
    Generic-compatible result envelope for tool/policy
    operations.

    Generic typing is intentionally deferred during the
    migration so existing tools can continue using Any.
    """
    status: OperationStatus
    message: str
    data: Optional[Any] = None
    error: Optional[str] = None

class DataProvenance(AgenticBaseModel):
    """
    Provenance attached to important facts/recommendations.
    """
    source: str = Field(..., description="Origin of the data.",)
    source_url: Optional[str] = Field(default=None, description="Direct source URL if available.",)
    timestamp: datetime = Field(default_factory=utc_now, description="UTC time when the data was obtained.",)
    confidence_score: float = Field(default=1.0, ge=0.0, le=1.0, description="Confidence level from 0 to 1.",)
    is_mock_data: bool = Field(default=False, description="Whether this data came from mock/fallback data.",)
    authority_score: float = Field(default=1.0, ge=0.0, le=1.0, description="Authority/reliability of the source.",)

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        """
        Normalize naive datetimes to UTC and preserve
        timezone-aware datetimes.
        """
        if value is None:  # only RecordProvenance allows an unknown timestamp
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)

        return value.astimezone(timezone.utc)

class ValidationVerdict(AgenticBaseModel):
    """
    Generic data validation result.
    """
    is_valid: bool
    requires_human_review: bool = False
    error_log: List[str] = Field(default_factory=list)

class RecordProvenance(DataProvenance):
    """
    Provenance of a stored knowledge-base record (GAP-KB-1).

    The timestamp is the one stored with the record, or None when none is
    known; it never defaults to the time of the lookup. Not part of the
    frontend contract (DataProvenance there is unchanged).
    """
    timestamp: Optional[datetime] = Field(default=None, description="Timestamp stored with the record; None when unknown.",)
    # DATA-06: a record without stored scores has unknown scores, not 1.0.
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0, description="Stored confidence; None when unknown.",)
    authority_score: Optional[float] = Field(default=None, ge=0.0, le=1.0, description="Stored authority; None when unknown.",)
    # verified / recorded_unverified / unknown / synthetic, as stored; never upgraded.
    verification_status: str = Field(default="unknown", description="Stored verification status of the record.",)

class KnowledgeEntity(AgenticBaseModel):
    """
    Entity-centric representation used by the RAG/data layer.
    """
    entity_id: str
    category: str
    name: str
    data: Dict[str, Any] = Field(default_factory=dict,)
    # The date stored with the record, or None when unknown. Never defaults to
    # the current time: that would present old data as just verified (GAP-KB-1).
    last_updated: Optional[datetime] = None
    conflict_warning: Optional[str] = None
    provenance: RecordProvenance

    @field_validator("provenance", mode="before")
    @classmethod
    def accept_plain_provenance(cls, value: Any) -> Any:
        # A plain DataProvenance is still accepted, with its own values.
        if isinstance(value, DataProvenance) and not isinstance(value, RecordProvenance):
            return value.model_dump()
        return value

class KnowledgeUpdateEvent(AgenticBaseModel):
    """
    Structured event emitted by agents when knowledge should
    change.

    Agents do not directly mutate persistent knowledge.
    """
    entity_type: str
    entity_id: str
    operation: str = Field(..., description="create, update or invalidate",)
    payload: Dict[str, Any] = Field(default_factory=dict)
    source_id: str
    timestamp: datetime = Field(default_factory=utc_now)

class SummaryCard(AgenticBaseModel):
    """
    Frontend-friendly summary representation.
    """
    id: str
    name: str
    location: str
    cost_usd: Optional[float] = None
    brief_description: Optional[str] = None
    image_url: Optional[str] = None
    details_data: Dict[str, Any] = Field(default_factory=dict)
