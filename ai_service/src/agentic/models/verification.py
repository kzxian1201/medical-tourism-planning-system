# ai_service/src/agentic/models/verification.py
from __future__ import annotations
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import Field
from .common import AgenticBaseModel

class VerificationDecision(str, Enum):
    PASS = "pass"
    REVISE = "revise"
    BLOCK = "block"
    HUMAN_REVIEW = "human_review"
    # The check could not be completed (error, timeout, unusable output).
    # Says nothing about whether the plan is good, so it is never a pass.
    INCOMPLETE = "incomplete"

class PolicySeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"

class PolicyViolation(AgenticBaseModel):
    """
    Canonical deterministic policy violation.

    `retryable` is the single authoritative retry signal.
    `human_review_required` is the single authoritative human-review signal.

    These workflow-control signals intentionally live as explicit fields
    instead of being hidden inside metadata.
    """
    policy: str
    rule: str
    severity: PolicySeverity
    message: str

    field: Optional[str] = None

    # Canonical workflow-control signals.
    retryable: bool = False
    human_review_required: bool = False

    # Additional policy-specific metadata only.
    metadata: Dict[str, Any] = Field(default_factory=dict)

class VerificationVerdict(AgenticBaseModel):
    """
    Deterministic verification verdict produced by an evaluator.
    """
    decision: VerificationDecision
    violations: List[PolicyViolation] = Field(default_factory=list)
    evidence_gaps: List[str] = Field(default_factory=list)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0,)
    feedback: str = ""
    # The exact flight and hotel this verdict was produced for. A verdict says
    # nothing about any other pair, so callers check `covers()` before relying
    # on it. None means the pair was not recorded (e.g. verdicts stored before
    # these fields existed) and never matches.
    verified_flight_id: Optional[str] = None
    verified_accommodation_id: Optional[str] = None

    def covers(self, flight: Any, hotel: Any) -> bool:
        """True only if this verdict was produced for exactly this flight and hotel."""
        flight_id, hotel_id = option_id(flight), option_id(hotel)
        return (flight_id is not None and hotel_id is not None
                and flight_id == self.verified_flight_id
                and hotel_id == self.verified_accommodation_id)


def is_pass_for(verdict: Any, flight: Any, hotel: Any) -> bool:
    """True only for a real PASS verdict produced for exactly this flight and hotel.

    The enum is a str subclass, so the decision is compared by identity: a
    plain "pass" string or an unvalidated dict never counts.
    """
    return (isinstance(verdict, VerificationVerdict)
            and isinstance(verdict.decision, VerificationDecision)
            and verdict.decision is VerificationDecision.PASS
            and verdict.covers(flight, hotel))


def option_id(option: Any) -> Optional[str]:
    """The id of a flight or hotel option, whether a model or a plain dict."""
    if option is None:
        return None
    value = option.get("id") if isinstance(option, dict) else getattr(option, "id", None)
    return value if isinstance(value, str) and value else None

class VerificationOutput(AgenticBaseModel):
    """
    Compatibility-friendly verification result.
    The nested `verdict` is authoritative.
    """
    verdict: VerificationVerdict
    message: str = ""
    error: Optional[str] = None

    @property
    def is_valid(self) -> bool:
        return self.verdict.decision == VerificationDecision.PASS

class AuditorVerdict(AgenticBaseModel):
    """
    Plan evaluator result.

    `decision` is authoritative.
    `is_pass` remains a compatibility property only.
    """
    score: float = Field(..., ge=0.0, le=5.0)
    reason: str
    decision: VerificationDecision

    @property
    def is_pass(self) -> bool:
        """
        Backward-compatible read-only property.
        """
        return self.decision == VerificationDecision.PASS

