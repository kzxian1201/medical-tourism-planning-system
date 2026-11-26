# ai_service/test/agentic/recovery_evidence_support.py
"""Test-only recovery evidence (strict Q6, P7-RM-23).

The production registry has no approved entry, so no production plan passes the
recovery check. Tests that need a recovery PASS bind their plan to the synthetic
treatment id below; conftest installs this registry for the test session. The
entry is synthetic and names no real source: it exists only so the downstream
workflow (travel verifier, logistics, finalize) can be exercised.
"""
from ai_service.src.agentic.models.medical import CatalogueMatch, CatalogueRef
from ai_service.src.agentic.models.recovery_evidence import (
    EvidenceStatus, RecoveryEvidence, RecoveryEvidenceRegistry,
)

TEST_TREATMENT_ID = "test-treatment-with-reviewed-recovery"
TEST_EVIDENCE_ID = "TEST-ONLY-RECOVERY-EVIDENCE"
TEST_RECOVERY_DAYS = 7

TEST_EVIDENCE = RecoveryEvidence(
    evidence_id=TEST_EVIDENCE_ID,
    treatment_entity_id=TEST_TREATMENT_ID,
    min_recovery_days=TEST_RECOVERY_DAYS,
    source_title="Synthetic test fixture (not a real source)",
    source_citation="test fixture only",
    reviewed_by="test-suite",
    reviewed_on="2026-11-25",
    status=EvidenceStatus.APPROVED,
)


class SessionTestRegistry(RecoveryEvidenceRegistry):
    """The registry the test session runs with (conftest).

    Downstream workflow tests were written when the planner's attested value
    decided the recovery period. To keep exercising travel verification,
    logistics and finalize, this registry models "a reviewer approved the
    attested value for this plan": evidence is synthetic, flagged as such, and
    only for an attested, genuine non-negative int. A plan without one gets no
    evidence (INCOMPLETE), as before. Strict-Q6 behaviour itself (the planner
    value alone never passes) is pinned with explicit registries in
    test_s6b1_recovery_check.py.
    """

    def lookup_plan(self, plan):
        found = super().lookup_plan(plan)
        if found is not None or plan is None:
            return found
        get = (lambda k: plan.get(k)) if isinstance(plan, dict) else (lambda k: getattr(plan, k, None))
        days = get("required_recovery_days")
        if get("recovery_days_attested") is not True or type(days) is not int or days < 0:
            return None
        return TEST_EVIDENCE.model_copy(update={
            "evidence_id": f"TEST-ONLY-{get('id')}", "treatment_entity_id": None,
            "synthetic_plan_id": get("id"), "min_recovery_days": days})


def evidence_registry_for_tests(*extra: RecoveryEvidence) -> RecoveryEvidenceRegistry:
    return SessionTestRegistry([TEST_EVIDENCE, *extra], origin="test", synthetic=True)


EMPTY_REGISTRY = RecoveryEvidenceRegistry(origin="test-empty")


def evidenced_match() -> CatalogueMatch:
    """A system catalogue match binding a plan to the synthetic evidenced treatment."""
    return CatalogueMatch(treatment=CatalogueRef(entity_id=TEST_TREATMENT_ID, name="Knee replacement",
                                                 verification_status="synthetic"))
