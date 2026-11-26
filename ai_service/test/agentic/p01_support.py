# ai_service/test/agentic/p01_support.py
"""Shared helpers for the P0-1 verifier acceptance tests (test_p01_*.py).

P0-1 separates two things that are one object today:

- what the model proposes: decision, violations, evidence gaps, confidence,
  feedback (planned class `ModelVerdict`, used as `VerificationOutput.verdict`);
- what the system accepts: `VerificationVerdict` with `proposed_decision`,
  `accepted_decision`, `reason_category`, `triggered_rules` and the flight /
  hotel ids, all set by code.

The tests are written against that interface before it exists. Reading a field
that does not exist yet returns the MISSING marker, so a test fails on an
assertion (with the full expected/actual picture) instead of erroring.

Approved decisions these helpers encode (project owner, 2026-11-11):
- Q3: reason_category and triggered_rules are system-owned; the names below are
  approved. The model's output schema never offers them.
- Q5: conflicting evidence is an evidence gap whose text starts with
  CONFLICT_PREFIX; it is never a PASS.
- Q7: a test of approved but not-yet-implemented behaviour is marked with
  `pending(...)` (strict xfail). Tests that pass today stay ordinary tests.
"""
import asyncio
from typing import Any, Iterable

import pytest

from ai_service.src.agentic.graph.workflow_state import update_workflow
from ai_service.src.agentic.models import verification as verification_models
from ai_service.src.agentic.models.common import Money, WorkflowStatus
from ai_service.src.agentic.models.travel import AccommodationOption
from ai_service.src.agentic.models.verification import (
    PolicySeverity,
    PolicyViolation,
    VerificationDecision,
    VerificationOutput,
    VerificationVerdict,
)

from ai_service.src.agentic.models.medical import MedicalPlanOption, stamp_recovery_provenance
from ai_service.src.agentic.models.medical_recovery import RecoveryOutcome, check_medical_recovery

from test_graph_flow import dated_profile, medical_option, profile, travel_output
from recovery_evidence_support import evidenced_match, evidence_registry_for_tests

PASS = VerificationDecision.PASS
REVISE = VerificationDecision.REVISE
BLOCK = VerificationDecision.BLOCK
HUMAN_REVIEW = VerificationDecision.HUMAN_REVIEW
INCOMPLETE = VerificationDecision.INCOMPLETE

CRITICAL = PolicySeverity.CRITICAL
ERROR = PolicySeverity.ERROR
WARNING = PolicySeverity.WARNING


class _Missing:
    def __repr__(self):
        return "<field does not exist>"


MISSING = _Missing()

# reason_category values (lower-case strings, compared by .value). All approved (Q3).
R_ACCEPTED = "accepted"
R_MODEL_REVISE = "model_revise"
R_MODEL_BLOCK = "model_block"
R_MODEL_HUMAN_REVIEW = "model_human_review"
R_MODEL_INCOMPLETE = "model_incomplete"
R_CRITICAL = "critical_violation"
R_ERROR = "error_violation"
R_HUMAN_REVIEW_REQUIRED = "human_review_required"
R_EVIDENCE_GAP = "evidence_gap"
R_EXCEPTION = "verifier_exception"
R_TIMEOUT = "verifier_timeout"
R_INVALID_OUTPUT = "invalid_output"
R_MISSING_SELECTION = "missing_selection"

# triggered_rules values (a set; order is not part of the contract). All approved (Q3).
T_MODEL_REVISE = "model_revise"
T_MODEL_BLOCK = "model_block"
T_MODEL_HUMAN_REVIEW = "model_human_review"
T_MODEL_INCOMPLETE = "model_incomplete"
T_CRITICAL = "critical_violation"
T_ERROR = "error_violation"
T_WARNING = "warning"
T_HUMAN_REVIEW_REQUIRED = "human_review_required"
T_EVIDENCE_GAP = "evidence_gap"
T_EXCEPTION = "verifier_exception"
T_TIMEOUT = "verifier_timeout"
T_INVALID_OUTPUT = "invalid_output"
T_MISSING_SELECTION = "missing_selection"

SYSTEM_FIELDS = ("proposed_decision", "accepted_decision", "reason_category", "triggered_rules")

# Q5: conflicting evidence is recorded as an evidence gap with this prefix.
CONFLICT_PREFIX = "conflict:"

# Q2: the overall verifier-call timeout (seconds), default 60, SDK transport retries included.
VERIFIER_TIMEOUT_ENV = "VERIFIER_TIMEOUT_SECONDS"


def pending(dependency: str):
    """Q7: approved behaviour that production code does not implement yet.

    strict=True: once the implementation lands, the test passes, the XPASS fails
    the run, and the marker has to be removed together with the change.
    """
    return pytest.mark.xfail(strict=True, reason=f"P0-1 pending: {dependency}")


# Production changes the pending tests depend on (named once, used in reasons).
NEEDS_ACCEPTANCE = "system acceptance of the model verdict (ModelVerdict, accept_verdict, new verdict fields)"
NEEDS_STRICT_PASS = "is_pass_for() requires accepted_decision == PASS"
NEEDS_FINALIZE_GUARD = "finalize guard (M5-A): no PLAN_FINALIZED without an accepted PASS for the pair"
NEEDS_REAPPROVAL = "re-verification when approving an old session at the logistics step (M5-B / K11)"
NEEDS_VERIFIER_TIMEOUT = "overall verifier-call timeout from VERIFIER_TIMEOUT_SECONDS (Q2)"


def field(obj: Any, name: str) -> Any:
    return getattr(obj, name, MISSING) if obj is not None else MISSING


def plain(value: Any) -> Any:
    """Enum -> its value, so expectations can be written as plain strings/enums."""
    return getattr(value, "value", value)


def violation(severity: PolicySeverity, *, human_review_required: bool = False, rule: str = "rule") -> PolicyViolation:
    return PolicyViolation(policy="travel", rule=rule, severity=severity,
                           message=f"{severity.value} finding ({rule})",
                           human_review_required=human_review_required)


def model_verdict(decision: Any, *, violations: Iterable[PolicyViolation] = (), gaps: Iterable[str] = (),
                  confidence: Any = MISSING, feedback: str = "model feedback", **extra: Any):
    """The model's proposal. Uses ModelVerdict once it exists, else today's VerificationVerdict."""
    cls = getattr(verification_models, "ModelVerdict", VerificationVerdict)
    kwargs = dict(decision=decision, violations=list(violations), evidence_gaps=list(gaps), feedback=feedback, **extra)
    if confidence is not MISSING:
        kwargs["confidence"] = confidence
    return cls(**kwargs)


def model_output(decision: Any, **kwargs: Any) -> VerificationOutput:
    return VerificationOutput(verdict=model_verdict(decision, **kwargs))


def system_verdict(*, decision: Any, accepted: Any = MISSING, proposed: Any = MISSING,
                   flight: Any = "fl-1", hotel: Any = "h-1", **extra: Any) -> VerificationVerdict:
    """A stored verdict as the system would hold it. Fields that do not exist yet are dropped
    by the model today (extra="ignore"), which is exactly the case the tests probe."""
    kwargs = dict(decision=decision, verified_flight_id=flight, verified_accommodation_id=hotel, **extra)
    if accepted is not MISSING:
        kwargs["accepted_decision"] = accepted
    if proposed is not MISSING:
        kwargs["proposed_decision"] = proposed
    return VerificationVerdict(**kwargs)


class ScriptedVerifier:
    """Stands in for VerificationAgent: returns `result`, raises `error`, or hangs."""

    def __init__(self, result: Any = None, *, error: BaseException = None, hang_seconds: float = 0.0, config: Any = None):
        self.result = result
        self.error = error
        self.hang_seconds = hang_seconds
        self.config = config
        self.calls = 0

    async def verify_plan(self, **_kwargs):
        self.calls += 1
        if self.hang_seconds:
            await asyncio.sleep(self.hang_seconds)
        if self.error is not None:
            raise self.error
        return self.result


def second_hotel() -> AccommodationOption:
    return AccommodationOption(id="h-2", name="Far Away Inn", location="Shah Alam", country="Malaysia",
                               city="Shah Alam", cost_per_night=Money(amount=30))


def travel_state(*, flight: Any = "default", hotel: Any = "default", verdict: Any = None) -> dict:
    """State at the travel verifier: options planned, a flight and hotel selected."""
    out = travel_output()
    out.accommodation_suggestions.append(second_hotel())
    state = {
        "user_profile": profile(),
        "travel_options": out,
        "final_selected_flight": out.flight_suggestions[0] if flight == "default" else flight,
        "final_selected_accommodation": out.accommodation_suggestions[0] if hotel == "default" else hotel,
        **update_workflow({}, status=WorkflowStatus.ACTIVE),
    }
    if verdict is not None:
        state["travel_verification"] = verdict
    return state


def attested_plan(**kwargs) -> MedicalPlanOption:
    """medical_option() as the medical planner stores it: stamped by the production helper,
    and bound (by its system catalogue match) to the synthetic test-only recovery
    evidence, so the strict-Q6 recovery check can pass (P7-RM-23)."""
    plan = stamp_recovery_provenance(medical_option(**kwargs))
    plan.catalogue_match = evidenced_match()
    return plan


def dated_travel_state(**kwargs) -> dict:
    """travel_state() with dated trip evidence and an attested plan, so the medical
    recovery check passes and the travel verifier is consulted (S6-B1)."""
    state = travel_state(**kwargs)
    state["user_profile"] = dated_profile()
    plan = attested_plan()
    state["medical_plan_options"] = [plan]
    state["final_selected_medical_plan"] = plan
    return state


# The real recovery check on the dated evidence above: a genuine PASS, never hand-written.
RECOVERY_PASS = check_medical_recovery(dated_profile().current_trip, attested_plan(), evidence_registry_for_tests())
assert RECOVERY_PASS.outcome is RecoveryOutcome.PASS


def with_recovery_pass(verdict: VerificationVerdict) -> VerificationVerdict:
    """A hand-built accepted PASS as the verifier node now stores it: with its recovery check."""
    return verdict.model_copy(update={"medical_recovery": RECOVERY_PASS})


def contract_view(verdict: Any) -> dict:
    """The six things every acceptance test asserts, in comparable form."""
    rules = field(verdict, "triggered_rules")
    return {
        "proposed_decision": plain(field(verdict, "proposed_decision")),
        "accepted_decision": plain(field(verdict, "accepted_decision")),
        "violations": [v.model_dump() for v in field(verdict, "violations")] if field(verdict, "violations") is not MISSING else MISSING,
        "evidence_gaps": list(field(verdict, "evidence_gaps")) if field(verdict, "evidence_gaps") is not MISSING else MISSING,
        "triggered_rules": {plain(r) for r in rules} if isinstance(rules, (list, tuple, set)) else rules,
        "reason_category": plain(field(verdict, "reason_category")),
    }
