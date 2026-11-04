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

