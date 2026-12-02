# ai_service/src/agentic/models/verification.py
from __future__ import annotations
from enum import Enum
from typing import Annotated, Any, Dict, List, Optional
from pydantic import Field, StringConstraints
from .common import AgenticBaseModel
from .medical_recovery import MedicalRecoveryCheck, RecoveryOutcome

# An evidence gap exactly as the model wrote it. The shared config strips
# whitespace from strings; gaps are exempt (E7): blank and whitespace-only
# entries, and surrounding whitespace, are kept so nothing is silently changed.
RawText = Annotated[str, StringConstraints(strip_whitespace=False)]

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

class ReasonCategory(str, Enum):
    """Why the system accepted the decision it did (P0-1, approved names). System-owned."""
    ACCEPTED = "accepted"
    MODEL_REVISE = "model_revise"
    MODEL_BLOCK = "model_block"
    MODEL_HUMAN_REVIEW = "model_human_review"
    MODEL_INCOMPLETE = "model_incomplete"
    CRITICAL_VIOLATION = "critical_violation"
    ERROR_VIOLATION = "error_violation"
    HUMAN_REVIEW_REQUIRED = "human_review_required"
    EVIDENCE_GAP = "evidence_gap"
    VERIFIER_EXCEPTION = "verifier_exception"
    VERIFIER_TIMEOUT = "verifier_timeout"
    INVALID_OUTPUT = "invalid_output"
    MISSING_SELECTION = "missing_selection"
    # A system-made INCOMPLETE where verification was never established (E6).
    NOT_VERIFIED = "not_verified"


class TriggeredRule(str, Enum):
    """A rule that fired while accepting a verdict (P0-1, approved names). System-owned."""
    MODEL_REVISE = "model_revise"
    MODEL_BLOCK = "model_block"
    MODEL_HUMAN_REVIEW = "model_human_review"
    MODEL_INCOMPLETE = "model_incomplete"
    CRITICAL_VIOLATION = "critical_violation"
    ERROR_VIOLATION = "error_violation"
    WARNING = "warning"
    HUMAN_REVIEW_REQUIRED = "human_review_required"
    EVIDENCE_GAP = "evidence_gap"
    VERIFIER_EXCEPTION = "verifier_exception"
    VERIFIER_TIMEOUT = "verifier_timeout"
    INVALID_OUTPUT = "invalid_output"
    MISSING_SELECTION = "missing_selection"
    # Recorded with reason_category=not_verified (approved 2026-11-11).
    NOT_VERIFIED = "not_verified"


class ModelVerdict(AgenticBaseModel):
    """What the verifier model proposes, and nothing else.

    This is the verifier's structured-output schema (VerificationOutput.verdict).
    It has no system-owned fields: anything else the model sends (an accepted
    decision, a reason, rules, a flight or hotel id) is dropped on parsing
    (extra="ignore"). Whether the proposal is accepted is the system's call.
    """
    decision: VerificationDecision
    violations: List[PolicyViolation] = Field(default_factory=list)
    evidence_gaps: List[RawText] = Field(default_factory=list)
    # Recorded only: missing is None (never a default 1.0), and it is never a reason to pass.
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    feedback: str = ""


# The fields the model owns; everything VerificationVerdict adds is system-owned.
MODEL_VERDICT_FIELDS = tuple(ModelVerdict.model_fields)


class VerificationVerdict(ModelVerdict):
    """
    The verdict the system stores: the model's proposal plus system-owned fields.

    The system-owned fields are set by code only. A verdict built from model
    output (from_model_verdict) starts with all of them empty; verdicts stored
    before they existed load with the same empty defaults.
    """
    # System-owned acceptance record (P0-1).
    proposed_decision: Optional[VerificationDecision] = None
    accepted_decision: Optional[VerificationDecision] = None
    reason_category: Optional[ReasonCategory] = None
    triggered_rules: List[TriggeredRule] = Field(default_factory=list)
    # The exact flight and hotel this verdict was produced for. A verdict says
    # nothing about any other pair, so callers check `covers()` before relying
    # on it. None means the pair was not recorded (e.g. verdicts stored before
    # these fields existed) and never matches.
    verified_flight_id: Optional[str] = None
    verified_accommodation_id: Optional[str] = None
    # The deterministic medical recovery check run for this verdict (S6-B1).
    # System-owned: the model never sets it (ModelVerdict has no such field).
    # None means no check ran (e.g. a verdict stored before S6-B1), which
    # is_pass_for never treats as a pass.
    medical_recovery: Optional[MedicalRecoveryCheck] = None
    # The deterministic intent checks run for this verdict (IC-2, 2026-12-02): the hotel's accessibility evidence
    # and city against the user's selections. System-owned plain record; None = no check ran.
    intent_checks: Optional[Dict[str, Any]] = None

    def covers(self, flight: Any, hotel: Any) -> bool:
        """True only if this verdict was produced for exactly this flight and hotel."""
        flight_id, hotel_id = option_id(flight), option_id(hotel)
        return (flight_id is not None and hotel_id is not None
                and flight_id == self.verified_flight_id
                and hotel_id == self.verified_accommodation_id)

    @classmethod
    def from_model_verdict(cls, proposal: ModelVerdict) -> "VerificationVerdict":
        """A system verdict holding only the model-owned fields of `proposal`.

        Every system-owned field starts at its default, even when `proposal` is
        itself a VerificationVerdict carrying values: the model never sets them.
        The model-owned fields are validated again on the way in.
        """
        return cls(**{name: getattr(proposal, name) for name in MODEL_VERDICT_FIELDS})


def system_incomplete(reason: ReasonCategory, feedback: str) -> VerificationVerdict:
    """An INCOMPLETE made by the system itself (the model proposed nothing usable).

    The one triggered rule has the same name as the reason, so not_verified is
    always recorded with the not_verified rule. decision equals accepted_decision.
    """
    return VerificationVerdict(
        decision=VerificationDecision.INCOMPLETE,
        accepted_decision=VerificationDecision.INCOMPLETE,
        reason_category=reason,
        triggered_rules=[TriggeredRule(reason.value)],
        feedback=feedback,
    )


def system_recovery_verdict(check: MedicalRecoveryCheck) -> VerificationVerdict:
    """The verdict for a medical recovery check that did not pass (S6-B1 D4/D5).

    The LLM verifier is not consulted. INCOMPLETE (missing or invalid evidence)
    is recorded as an evidence gap; BLOCK as a critical violation of the
    medical_recovery policy. decision equals accepted_decision; there is no
    model proposal.
    """
    if check.outcome is RecoveryOutcome.INCOMPLETE:
        return VerificationVerdict(
            decision=VerificationDecision.INCOMPLETE,
            accepted_decision=VerificationDecision.INCOMPLETE,
            reason_category=ReasonCategory.EVIDENCE_GAP,
            triggered_rules=[TriggeredRule.EVIDENCE_GAP],
            evidence_gaps=list(check.gaps) or [check.message],
            feedback=check.message,
            medical_recovery=check,
        )
    if check.outcome is RecoveryOutcome.BLOCK:
        return VerificationVerdict(
            decision=VerificationDecision.BLOCK,
            accepted_decision=VerificationDecision.BLOCK,
            reason_category=ReasonCategory.CRITICAL_VIOLATION,
            triggered_rules=[TriggeredRule.CRITICAL_VIOLATION],
            violations=[PolicyViolation(
                policy="medical_recovery",
                rule=check.rule.value,
                severity=PolicySeverity.CRITICAL,
                message=check.message,
                field=check.field,
                metadata={
                    "departure_date": check.departure_date,
                    "return_date": check.return_date,
                    "treatment_date": check.treatment_date,
                    "required_days": check.required_days,
                    "available_days": check.available_days,
                },
            )],
            feedback=check.message,
            medical_recovery=check,
        )
    raise ValueError("a passing recovery check goes on to the verifier")


def system_intent_verdict(decision: VerificationDecision, message: str, checks: Dict[str, Any],
                          rule: str) -> VerificationVerdict:
    """A verdict for a failed deterministic intent check (IC-2). The LLM verifier is not consulted.

    INCOMPLETE = evidence is missing (never a pass); REVISE = the selection contradicts a user requirement."""
    if decision is VerificationDecision.INCOMPLETE:
        return VerificationVerdict(decision=decision, accepted_decision=decision,
                                   reason_category=ReasonCategory.EVIDENCE_GAP,
                                   triggered_rules=[TriggeredRule.EVIDENCE_GAP], evidence_gaps=[message],
                                   feedback=message, intent_checks=checks)
    if decision is VerificationDecision.REVISE:
        return VerificationVerdict(decision=decision, accepted_decision=decision,
                                   reason_category=ReasonCategory.ERROR_VIOLATION,
                                   triggered_rules=[TriggeredRule.ERROR_VIOLATION],
                                   violations=[PolicyViolation(policy="intent_sovereignty", rule=rule,
                                                               severity=PolicySeverity.ERROR, message=message)],
                                   feedback=message, intent_checks=checks)
    raise ValueError("intent checks produce INCOMPLETE or REVISE only")


_RULE_FOR_MODEL_DECISION = {
    VerificationDecision.REVISE: TriggeredRule.MODEL_REVISE,
    VerificationDecision.BLOCK: TriggeredRule.MODEL_BLOCK,
    VerificationDecision.HUMAN_REVIEW: TriggeredRule.MODEL_HUMAN_REVIEW,
    VerificationDecision.INCOMPLETE: TriggeredRule.MODEL_INCOMPLETE,
}
_FLAGGABLE = (PolicySeverity.CRITICAL, PolicySeverity.ERROR, PolicySeverity.WARNING)


def accept_verdict(proposal: ModelVerdict) -> VerificationVerdict:
    """Decide what the system accepts from the model's proposal (P0-1).

    Only the model-owned fields of `proposal` are read; any system-owned values
    it carries are ignored. The pair ids are not set here: the caller stamps
    the pair it actually sent to the verifier.

    accepted_decision, in order:
    0. Malformed output first: an empty or whitespace-only evidence gap is
       invalid output, INCOMPLETE with reason invalid_output, whatever the model
       proposed, BLOCK included (E7). Every rule that fired on the content is
       still recorded with invalid_output; evidence_gap only when at least one
       gap is meaningful. Violations and gaps are kept exactly as given.
    The normal acceptance matrix (well-formed output):
    1. The model's BLOCK is kept; nothing lower can replace it.
    2. CRITICAL: BLOCK when the evidence is sufficient. With insufficient
       evidence (evidence gaps, or a model INCOMPLETE) it is HUMAN_REVIEW,
       never PASS; rule 1 still comes first, so a model BLOCK stays BLOCK.
    3. No CRITICAL: an ERROR/WARNING/CRITICAL flagged human_review_required, or
       the model's HUMAN_REVIEW, is HUMAN_REVIEW.
    4. An ERROR, or the model's REVISE, is REVISE (gaps do not override it).
    5. The model's INCOMPLETE is INCOMPLETE; a PASS with any evidence gap
       (conflicts included, "conflict:" prefix) is INCOMPLETE.
    6. Otherwise PASS. A WARNING is recorded only; INFO never takes part.
    reason_category is the rule that produced the decision, the system rule
    when it agrees with the model. Confidence is recorded, never used.
    """
    base = VerificationVerdict.from_model_verdict(proposal)
    model = base.decision
    gaps = list(base.evidence_gaps)
    severities = {v.severity for v in base.violations}
    critical = PolicySeverity.CRITICAL in severities
    error = PolicySeverity.ERROR in severities
    warning = PolicySeverity.WARNING in severities
    flagged = any(v.human_review_required and v.severity in _FLAGGABLE for v in base.violations)

    def accepted(decision: VerificationDecision, reason: ReasonCategory, rules) -> VerificationVerdict:
        ordered = [rule for rule in TriggeredRule if rule in rules]          # stable order
        return base.model_copy(update={
            "decision": decision, "proposed_decision": model, "accepted_decision": decision,
            "reason_category": reason, "triggered_rules": ordered,
        })

    blank = any(not gap.strip() for gap in gaps)
    meaningful = any(gap.strip() for gap in gaps)

    rules = set()
    if model in _RULE_FOR_MODEL_DECISION:
        rules.add(_RULE_FOR_MODEL_DECISION[model])
    if critical:
        rules.add(TriggeredRule.CRITICAL_VIOLATION)
    if error:
        rules.add(TriggeredRule.ERROR_VIOLATION)
    if warning:
        rules.add(TriggeredRule.WARNING)
    if flagged:
        rules.add(TriggeredRule.HUMAN_REVIEW_REQUIRED)
    if meaningful:
        rules.add(TriggeredRule.EVIDENCE_GAP)

    D, R = VerificationDecision, ReasonCategory
    if blank:
        return accepted(D.INCOMPLETE, R.INVALID_OUTPUT, rules | {TriggeredRule.INVALID_OUTPUT})
    sufficient = not gaps and model is not D.INCOMPLETE
    if model is D.BLOCK:
        return accepted(D.BLOCK, R.CRITICAL_VIOLATION if critical and sufficient else R.MODEL_BLOCK, rules)
    if critical:
        if sufficient:
            return accepted(D.BLOCK, R.CRITICAL_VIOLATION, rules)
        return accepted(D.HUMAN_REVIEW, R.EVIDENCE_GAP if gaps else R.CRITICAL_VIOLATION, rules)
    if flagged or model is D.HUMAN_REVIEW:
        return accepted(D.HUMAN_REVIEW, R.HUMAN_REVIEW_REQUIRED if flagged else R.MODEL_HUMAN_REVIEW, rules)
    if error or model is D.REVISE:
        return accepted(D.REVISE, R.ERROR_VIOLATION if error else R.MODEL_REVISE, rules)
    if model is D.INCOMPLETE:
        return accepted(D.INCOMPLETE, R.MODEL_INCOMPLETE, rules)
    if gaps:
        return accepted(D.INCOMPLETE, R.EVIDENCE_GAP, rules)
    return accepted(D.PASS, R.ACCEPTED, rules)


def is_pass_for(verdict: Any, flight: Any, hotel: Any) -> bool:
    """True only for a PASS the system accepted, for exactly this flight and hotel,
    with a passing medical recovery check.

    The enum is a str subclass, so decisions are compared by identity: a
    plain "pass" string or an unvalidated dict never counts. A verdict
    without accepted_decision (stored before P0-1) is not an accepted PASS,
    and neither is one without a passing medical recovery check (stored
    before S6-B1, or recovery BLOCK/INCOMPLETE): S6-B1 D6.
    """
    recovery = getattr(verdict, "medical_recovery", None)
    return (isinstance(verdict, VerificationVerdict)
            and isinstance(verdict.decision, VerificationDecision)
            and verdict.decision is VerificationDecision.PASS
            and verdict.accepted_decision is VerificationDecision.PASS
            and verdict.covers(flight, hotel)
            and isinstance(recovery, MedicalRecoveryCheck)
            and recovery.outcome is RecoveryOutcome.PASS)


def option_id(option: Any) -> Optional[str]:
    """The id of a flight or hotel option, whether a model or a plain dict."""
    if option is None:
        return None
    value = option.get("id") if isinstance(option, dict) else getattr(option, "id", None)
    return value if isinstance(value, str) and value else None

class VerificationOutput(AgenticBaseModel):
    """
    Compatibility-friendly verification result.
    The nested `verdict` is the model's proposal (its schema is ModelVerdict).
    A VerificationVerdict is accepted too (it is a ModelVerdict); its
    system-owned fields are ignored by the verifier step.
    """
    verdict: ModelVerdict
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

