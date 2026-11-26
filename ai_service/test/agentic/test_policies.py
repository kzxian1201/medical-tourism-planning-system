# ai_service/test/agentic/test_policies.py
from datetime import datetime, timedelta, timezone

from ai_service.src.agentic.models import (
    AccommodationOption,
    DataProvenance,
    Evidence,
    EvidenceCollection,
    EvidenceType,
    MedicalPlanOption,
    Money,
    MoneyRange,
    PlanningRequirements,
    UserProfile,
    VerificationDecision,
    VerificationVerdict,
    WorkflowContext,
)

from ai_service.src.agentic.models.budget import (
    FinancialSummary,
)

from ai_service.src.agentic.models.verification import (
    PolicySeverity,
)

from ai_service.src.agentic.policies import (
    DEFAULT_POLICIES,
)

from ai_service.src.agentic.policies.decision import PolicyAction, build_policy_decision
from ai_service.src.agentic.policies.base import (
    PolicyContext,
    PolicyResult,
)

from ai_service.src.agentic.policies.destination import (
    DestinationPolicy,
)

from ai_service.src.agentic.policies.medical_safety import (
    MedicalSafetyPolicy,
)

from ai_service.src.agentic.policies.travel import (
    TravelPolicy,
)

from ai_service.src.agentic.policies.budget import (
    BudgetPolicy,
)

from ai_service.src.agentic.policies.accessibility import (
    AccessibilityPolicy,
)

from ai_service.src.agentic.policies.freshness import (
    FreshnessPolicy,
)

from ai_service.src.agentic.policies.compliance import (
    CompliancePolicy,
)


def make_evidence(
    timestamp=None,
    expires_at=None,
):
    return Evidence(
        evidence_id="ev-001",
        evidence_type=EvidenceType.MEDICAL,
        title="Medical Evidence",
        content={
            "hospital": "Example Hospital"
        },
        provenance=DataProvenance(
            source="Official Hospital Website",
            timestamp=(
                timestamp
                or datetime.now(timezone.utc)
            ),
        ),
        expires_at=expires_at,
    )


def make_requirements(
    origin="Sydney",
    destination="Kuala Lumpur",
    country="Malaysia",
    budget=None,
    accessibility=None,
):
    return PlanningRequirements(
        origin_city=origin,
        destination_city=destination,
        destination_country=country,
        budget=budget,
        accessibility_needs=(
            accessibility or []
        ),
    )


def make_medical_plan(**overrides):
    fields = dict(
        id="plan-001",
        treatment_name="Dental Implant",
        clinic_name="Example Hospital",
        clinic_location="Kuala Lumpur",
        required_recovery_days=3,
        provenance=DataProvenance(source="medical_knowledge_base"),
    )
    fields.update(overrides)
    return MedicalPlanOption(**fields)


def make_accommodation(features):
    return AccommodationOption(
        id="hotel-001",
        name="Example Hotel",
        location="Kuala Lumpur",
        country="Malaysia",
        city="Kuala Lumpur",
        accessibility_features=features,
    )


# =========================================================
# Base Policy Contract
# =========================================================

def test_empty_policy_result_passes():
    result = PolicyResult()

    assert result.passed is True
    assert result.violations == []


def test_warning_is_non_blocking():
    result = PolicyResult(
        violations=[
            {
                "policy": "test",
                "rule": "warning",
                "severity": PolicySeverity.WARNING,
                "message": "Warning only",
            }
        ]
    )

    assert result.passed is True
    assert len(result.violations) == 1


def test_error_is_blocking():
    result = PolicyResult(
        violations=[
            {
                "policy": "test",
                "rule": "error",
                "severity": PolicySeverity.ERROR,
                "message": "Error",
            }
        ]
    )

    assert result.passed is False


def test_critical_is_blocking():
    result = PolicyResult(
        violations=[
            {
                "policy": "test",
                "rule": "critical",
                "severity": PolicySeverity.CRITICAL,
                "message": "Critical",
            }
        ]
    )

    assert result.passed is False


# =========================================================
# Destination
# =========================================================

def test_destination_requires_requirements():
    result = DestinationPolicy().evaluate(
        PolicyContext({})
    )

    assert result.passed is False

    assert (
        result.violations[0].rule
        == "requirements_available"
    )


def test_destination_requires_country():
    requirements = PlanningRequirements()

    result = DestinationPolicy().evaluate(
        PolicyContext(
            {
                "requirements": requirements
            }
        )
    )

    assert result.passed is False

    assert (
        result.violations[0].rule
        == "destination_country_required"
    )


def test_destination_passes_valid_country():
    requirements = make_requirements()

    result = DestinationPolicy().evaluate(
        PolicyContext(
            {
                "requirements": requirements
            }
        )
    )

    assert result.passed is True
    assert result.violations == []


# =========================================================
# Medical Safety
# =========================================================

def test_medical_safety_requires_plan():
    result = MedicalSafetyPolicy().evaluate(
        PolicyContext({})
    )

    assert result.passed is False

    assert (
        result.violations[0].rule
        == "medical_plan_required"
    )


def test_medical_safety_rejects_plan_without_evidence():
    result = MedicalSafetyPolicy().evaluate(
        PolicyContext({"final_selected_medical_plan": make_medical_plan(provenance=None)})
    )

    assert result.passed is False
    assert result.violations[0].rule == "medical_evidence_linked"


def test_medical_safety_accepts_valid_plan():
    result = MedicalSafetyPolicy().evaluate(
        PolicyContext(
            {
                "final_selected_medical_plan":
                    make_medical_plan()
            }
        )
    )

    assert result.passed is True


# =========================================================
# Travel
# =========================================================

def test_travel_requires_requirements():
    result = TravelPolicy().evaluate(
        PolicyContext({})
    )

    assert result.passed is False

    assert (
        result.violations[0].rule
        == "requirements_available"
    )


def test_travel_blocks_same_city():
    requirements = make_requirements(
        origin="Kuala Lumpur",
        destination="kuala lumpur",
    )

    result = TravelPolicy().evaluate(
        PolicyContext(
            {
                "requirements": requirements
            }
        )
    )

    assert result.passed is False

    assert (
        result.violations[0].rule
        == "origin_destination_different"
    )


def test_travel_accepts_different_city():
    requirements = make_requirements(
        origin="Sydney",
        destination="Kuala Lumpur",
    )

    result = TravelPolicy().evaluate(
        PolicyContext(
            {
                "requirements": requirements
            }
        )
    )

    assert result.passed is True


# =========================================================
# Budget
# =========================================================

def test_budget_does_nothing_without_requirements():
    result = BudgetPolicy().evaluate(
        PolicyContext({})
    )

    assert result.passed is True


def test_budget_detects_currency_mismatch():
    requirements = make_requirements(
        budget=MoneyRange(
            min=10000,
            max=20000,
            currency="MYR",
        )
    )

    financial = FinancialSummary(
        estimated_total=Money(
            amount=15000,
            currency="USD",
        )
    )

    result = BudgetPolicy().evaluate(
        PolicyContext(
            {
                "requirements": requirements,
                "financial_summary": financial,
            }
        )
    )

    assert result.passed is False

    assert (
        result.violations[0].rule
        == "budget_currency_match"
    )

    assert (
        result.violations[0].severity
        == PolicySeverity.ERROR
    )


def _budget_check(total):
    requirements = make_requirements(
        budget=MoneyRange(min=10000, max=20000, currency="MYR")
    )
    financial = FinancialSummary(estimated_total=Money(amount=total, currency="MYR"))
    return BudgetPolicy().evaluate(
        PolicyContext({"requirements": requirements, "financial_summary": financial})
    )


def test_budget_slightly_over_warns_and_continues():
    result = _budget_check(23000)  # 15% over

    assert result.passed is True
    violation = result.violations[0]
    assert violation.rule == "budget_limit"
    assert violation.severity == PolicySeverity.WARNING
    assert violation.human_review_required is False


def test_budget_far_over_asks_for_review_not_halt():
    result = _budget_check(25000)  # 25% over

    violation = result.violations[0]
    assert violation.rule == "budget_limit"
    assert violation.severity == PolicySeverity.ERROR
    assert violation.human_review_required is True

    decision = build_policy_decision({"budget_policy": result})
    assert decision.action == PolicyAction.HUMAN_REVIEW


def test_budget_passes_within_budget():
    requirements = make_requirements(
        budget=MoneyRange(
            min=10000,
            max=20000,
            currency="MYR",
        )
    )

    financial = FinancialSummary(
        estimated_total=Money(
            amount=15000,
            currency="MYR",
        )
    )

    result = BudgetPolicy().evaluate(
        PolicyContext(
            {
                "requirements": requirements,
                "financial_summary": financial,
            }
        )
    )

    assert result.passed is True
    assert result.violations == []


# =========================================================
# Accessibility
# =========================================================

def test_accessibility_passes_matching_feature():
    requirements = make_requirements(
        accessibility=[
            "Wheelchair access"
        ]
    )

    accommodation = make_accommodation(
        [
            "Wheelchair access",
            "Ground floor",
        ]
    )

    result = AccessibilityPolicy().evaluate(
        PolicyContext(
            {
                "requirements": requirements,
                "final_selected_accommodation":
                    accommodation,
            }
        )
    )

    assert result.passed is True
    assert result.violations == []


def test_accessibility_warns_missing_feature():
    requirements = make_requirements(
        accessibility=[
            "Wheelchair access",
            "Ground floor",
        ]
    )

    accommodation = make_accommodation(
        [
            "Wheelchair access"
        ]
    )

    result = AccessibilityPolicy().evaluate(
        PolicyContext(
            {
                "requirements": requirements,
                "final_selected_accommodation":
                    accommodation,
            }
        )
    )

    assert result.passed is True
    assert len(result.violations) == 1

    assert (
        result.violations[0].severity
        == PolicySeverity.WARNING
    )


def test_accessibility_uses_profile_preferences():
    profile = UserProfile(
        user_id="u",
        session_id="s",
        preferences={
            "accessibility_needs": [
                "Ground floor"
            ]
        },
    )

    accommodation = make_accommodation(
        [
            "Wheelchair access"
        ]
    )

    result = AccessibilityPolicy().evaluate(
        PolicyContext(
            {
                "user_profile": profile,
                "final_selected_accommodation":
                    accommodation,
            }
        )
    )

    assert len(result.violations) == 1


# =========================================================
# Freshness
# =========================================================

def test_freshness_accepts_recent_evidence():
    evidence = EvidenceCollection(
        items=[
            make_evidence(
                timestamp=(
                    datetime.now(timezone.utc)
                    - timedelta(days=10)
                )
            )
        ]
    )

    result = FreshnessPolicy().evaluate(
        PolicyContext(
            {
                "evidence": evidence
            }
        )
    )

    assert result.passed is True
    assert result.violations == []


def test_freshness_warns_old_evidence():
    evidence = EvidenceCollection(
        items=[
            make_evidence(
                timestamp=(
                    datetime.now(timezone.utc)
                    - timedelta(days=366)
                )
            )
        ]
    )

    result = FreshnessPolicy().evaluate(
        PolicyContext(
            {
                "evidence": evidence
            }
        )
    )

    assert result.passed is True

    assert (
        result.violations[0].rule
        == "evidence_freshness"
    )


def test_freshness_blocks_expired_evidence():
    evidence = EvidenceCollection(
        items=[
            make_evidence(
                expires_at=(
                    datetime.now(timezone.utc)
                    - timedelta(minutes=1)
                )
            )
        ]
    )

    result = FreshnessPolicy().evaluate(
        PolicyContext(
            {
                "evidence": evidence
            }
        )
    )

    assert result.passed is False

    assert (
        result.violations[0].rule
        == "evidence_not_expired"
    )

    assert (
        result.violations[0].severity
        == PolicySeverity.ERROR
    )


# =========================================================
# Compliance
# =========================================================

def test_compliance_blocks_missing_final_contracts():
    result = CompliancePolicy().evaluate(
        PolicyContext({})
    )

    rules = {
        violation.rule
        for violation in result.violations
    }

    assert "medical_plan_selected" in rules
    assert "final_verification_required" in rules
    assert "evidence_required" in rules

    assert result.passed is False


def test_compliance_blocks_pending_human_approval():
    result = CompliancePolicy().evaluate(
        PolicyContext(
            {
                "final_selected_medical_plan":
                    make_medical_plan(),

                "final_verification":
                    VerificationVerdict(
                        decision=(
                            VerificationDecision.PASS
                        )
                    ),

                "evidence":
                    EvidenceCollection(
                        items=[
                            make_evidence()
                        ]
                    ),

                "workflow":
                    WorkflowContext(
                        human_approval_required=True,
                        human_approval_granted=False,
                    ),
            }
        )
    )

    assert result.passed is False

    assert any(
        violation.rule
        == "human_approval_required"
        for violation in result.violations
    )


def test_compliance_passes_when_required_state_exists():
    result = CompliancePolicy().evaluate(
        PolicyContext(
            {
                "final_selected_medical_plan":
                    make_medical_plan(),

                "final_verification":
                    VerificationVerdict(
                        decision=(
                            VerificationDecision.PASS
                        )
                    ),

                "evidence":
                    EvidenceCollection(
                        items=[
                            make_evidence()
                        ]
                    ),

                "workflow":
                    WorkflowContext(
                        human_approval_required=False
                    ),
            }
        )
    )

    assert result.passed is True
    assert result.violations == []


# =========================================================
# Default Policy Registry
# =========================================================

def test_default_policies_are_complete():
    expected = {
        "destination_policy",
        "medical_safety_policy",
        "travel_policy",
        "budget_policy",
        "accessibility_policy",
        "freshness_policy",
        "compliance_policy",
        "visa_policy",
        "recovery_policy",
        "data_integrity_policy",
        "provenance_policy",
    }

    actual = {
        policy.name
        for policy in DEFAULT_POLICIES
    }

    assert actual == expected


# =========================================================
# Immutability / Side Effect Test
# =========================================================

def test_policy_does_not_mutate_state():
    requirements = make_requirements(
        accessibility=[
            "Wheelchair access"
        ]
    )

    accommodation = make_accommodation(
        [
            "Wheelchair access"
        ]
    )

    state = {
        "requirements": requirements,
        "final_selected_accommodation":
            accommodation,
    }

    before = {
        "requirements":
            requirements.model_dump(),
        "accommodation":
            accommodation.model_dump(),
    }

    AccessibilityPolicy().evaluate(
        PolicyContext(state)
    )

    after = {
        "requirements":
            requirements.model_dump(),
        "accommodation":
            accommodation.model_dump(),
    }

    assert before == after

# pytest -q ai_service/test/agentic/test_policies.py