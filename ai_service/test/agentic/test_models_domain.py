# ai_service/test/agentic/test_models_domain.py
import pytest
from datetime import datetime, timedelta, timezone
from pydantic import ValidationError

from ai_service.src.agentic.models import (
    Evidence,
    EvidenceCollection,
    EvidenceGap,
    EvidenceType,

    UserPreferences,
    PreferencePatch,
    TripContext,
    TripPatch,
    UserProfile,
    UserProfilePatch,

    PlanningRequirements,
    RequirementGap,
    RequirementAnalysis,

    MedicalPlanningInput,
    MedicalPlanOption,
    MedicalPlanningOutput,

    FlightOptionSummary,
    SearchFlightsInput,
    AccommodationOption,
    AccessibleAccommodationInput,
    TravelArrangementInput,

    TransportOption,
    TravelLogisticsInput,
    TravelLogisticsOutput,

    BudgetComponent,
    FinancialSummary,

    VerificationDecision,
    VerificationVerdict,
    VerificationOutput,
    AuditorVerdict,

    WorkflowContext,
    WorkflowStage,
    WorkflowStatus,

    FinalProposal,
    ProposalStatus,

    Money,
    MoneyRange,
    DataProvenance,
    OperationStatus,
)


def provenance():
    return DataProvenance(
        source="Official Source",
        confidence_score=0.9,
        authority_score=0.9,
    )


# =========================================================
# Evidence
# =========================================================

def make_evidence(
    evidence_id="ev-001",
    evidence_type=EvidenceType.MEDICAL,
):
    return Evidence(
        evidence_id=evidence_id,
        evidence_type=evidence_type,
        title="Hospital Evidence",
        content={
            "hospital": "Example Hospital",
        },
        provenance=provenance(),
    )


def test_evidence_collection_add():
    evidence = make_evidence()

    collection = EvidenceCollection()

    collection.add(evidence)

    assert len(collection.items) == 1
    assert collection.items[0] == evidence


def test_evidence_collection_extend():
    items = [
        make_evidence(
            "ev-001",
            EvidenceType.MEDICAL,
        ),
        make_evidence(
            "ev-002",
            EvidenceType.FLIGHT,
        ),
    ]

    collection = EvidenceCollection()

    collection.extend(items)

    assert len(collection.items) == 2


def test_evidence_collection_by_type():
    medical = make_evidence(
        "ev-001",
        EvidenceType.MEDICAL,
    )

    flight = make_evidence(
        "ev-002",
        EvidenceType.FLIGHT,
    )

    collection = EvidenceCollection(
        items=[
            medical,
            flight,
        ]
    )

    assert collection.by_type(
        EvidenceType.MEDICAL
    ) == [medical]

    assert collection.by_type(
        EvidenceType.FLIGHT
    ) == [flight]


def test_evidence_collection_get_by_id():
    evidence = make_evidence()

    collection = EvidenceCollection(
        items=[evidence]
    )

    assert collection.get_by_id(
        "ev-001"
    ) == evidence

    assert collection.get_by_id(
        "unknown"
    ) is None


def test_evidence_gap():
    gap = EvidenceGap(
        requirement="Hospital certification",
        reason="No verified source found",
        blocking=True,
    )

    assert gap.blocking is True


# =========================================================
# Profile
# =========================================================

def test_user_preferences_string_normalization():
    preferences = UserPreferences(
        dietary_needs="Vegetarian, Halal",
        accessibility_needs="Wheelchair access",
        medical_allergies="Latex, Penicillin",
        preferred_airlines="MH, SQ",
        leisure_interests="Nature, Museums",
    )

    assert preferences.dietary_needs == [
        "Vegetarian",
        "Halal",
    ]

    assert preferences.accessibility_needs == [
        "Wheelchair access",
    ]

    assert preferences.medical_allergies == [
        "Latex",
        "Penicillin",
    ]

    assert preferences.preferred_airlines == [
        "MH",
        "SQ",
    ]


def test_user_preferences_none_and_empty():
    preferences = UserPreferences(
        dietary_needs=None,
        accessibility_needs="none",
        medical_allergies="",
    )

    assert preferences.dietary_needs == []
    assert preferences.accessibility_needs == []
    assert preferences.medical_allergies == []


def test_preference_patch_preserves_unset_semantics():
    patch = PreferencePatch(
        dietary_needs=[],
    )

    data = patch.model_dump(
        exclude_unset=True
    )

    assert data == {
        "dietary_needs": []
    }


def test_user_profile_from_legacy():
    profile = UserProfile.from_legacy(
        {
            "user_id": "legacy-user",
            "thread_id": "legacy-session",
            "name": "Legacy User",
            "nationality": "Australia",

            "dietary_needs": (
                "Vegetarian, Halal"
            ),

            "originCity": "Sydney",
            "destinationCountry": "Malaysia",
            "medicalDestinationCity": (
                "Kuala Lumpur"
            ),

            "medicalPurpose": (
                "Dental treatment"
            ),

            "departureDate": (
                "2026-09-01"
            ),

            "returnDate": (
                "2026-09-10"
            ),

            "accompanyingGuests": 2,
        }
    )

    assert profile.user_id == "legacy-user"
    assert profile.session_id == "legacy-session"

    assert profile.preferences.dietary_needs == [
        "Vegetarian",
        "Halal",
    ]

    assert profile.current_trip is not None

    assert (
        profile.current_trip.origin_city
        == "Sydney"
    )

    assert (
        profile.current_trip.destination_country
        == "Malaysia"
    )

    assert (
        profile.current_trip.medical_destination_city
        == "Kuala Lumpur"
    )

    # Two companions plus the patient.
    assert profile.current_trip.num_guests == 3


def test_user_profile_rejects_negative_age():
    with pytest.raises(ValidationError):
        UserProfile(
            user_id="u",
            session_id="s",
            age=-1,
        )


def test_trip_patch_rejects_zero_guests():
    with pytest.raises(ValidationError):
        TripPatch(
            num_guests=0
        )


# =========================================================
# Requirements
# =========================================================

def test_planning_requirements_defaults():
    requirements = PlanningRequirements()

    assert requirements.num_guests == 1
    assert requirements.flight_preferences == []
    assert requirements.accessibility_needs == []
    assert requirements.visa_assistance_needed is False


def test_planning_requirements_budget():
    requirements = PlanningRequirements(
        destination_country="Malaysia",
        budget=MoneyRange(
            min=10000,
            max=20000,
            currency="MYR",
        ),
        num_guests=2,
    )

    assert (
        requirements.budget.currency
        == "MYR"
    )

    assert requirements.budget.max == 20000
    assert requirements.num_guests == 2


def test_requirement_analysis():
    requirements = PlanningRequirements(
        destination_country="Malaysia",
    )

    analysis = RequirementAnalysis(
        requirements=requirements,
        missing_requirements=[
            RequirementGap(
                field="medical_purpose",
                reason="Medical purpose missing",
                blocking=True,
            )
        ],
        is_ready_for_medical_planning=False,
        is_ready_for_travel_planning=False,
    )

    assert (
        analysis.missing_requirements[0].blocking
        is True
    )


# =========================================================
# Medical
# =========================================================

def test_medical_planning_input():
    value = MedicalPlanningInput(
        medical_purpose="Dental implant",
        patient_nationality="Australia",
        destination_country="Malaysia",
        estimated_budget=MoneyRange(
            min=5000,
            max=15000,
            currency="MYR",
        ),
        num_guests=2,
    )

    assert value.num_guests == 2
    assert (
        value.estimated_budget.currency
        == "MYR"
    )


def test_medical_plan_option():
    option = MedicalPlanOption(
        id="plan-001",
        treatment_name="Dental Implant",
        estimated_cost=MoneyRange(
            min=6000,
            max=9000,
            currency="MYR",
        ),
        clinic_name="Example Hospital",
        clinic_location="Kuala Lumpur",
        required_recovery_days=3,
        provenance=provenance(),
        supporting_evidence_ids=[
            "ev-001"
        ],
    )

    assert option.id == "plan-001"
    assert option.required_recovery_days == 3
    assert option.estimated_cost.currency == "MYR"
    assert option.supporting_evidence_ids == [
        "ev-001"
    ]


def test_medical_plan_rejects_negative_recovery():
    # S6-B1 Q1 (approved 2026-11-11): a negative value is not a usable recovery
    # period. It no longer fails the whole plan; it is normalized to None, which
    # the recovery check reports as unavailable.
    assert MedicalPlanOption(required_recovery_days=-1).required_recovery_days is None


def test_medical_planning_output():
    output = MedicalPlanningOutput(
        status=OperationStatus.SUCCESS,
        medical_plan_options=[
            MedicalPlanOption(
                treatment_name="Dental Implant"
            )
        ],
        evidence=[
            make_evidence()
        ],
    )

    assert (
        output.status
        == OperationStatus.SUCCESS
    )

    assert len(
        output.medical_plan_options
    ) == 1

    assert len(
        output.evidence
    ) == 1


# =========================================================
# Travel
# =========================================================

def test_search_flights_valid():
    value = SearchFlightsInput(
        origin="KUL",
        destination="SIN",
        departure_date="2026-09-01",
        return_date="2026-09-10",
    )

    assert value.travel_class == "ECONOMY"


@pytest.mark.parametrize(
    "bad_date",
    [
        "2026/09/01",
        "01-09-2026",
        "2026-9-1",
        "2026-02-30",
    ],
)
def test_search_flights_invalid_date(
    bad_date
):
    with pytest.raises(
        ValidationError
    ):
        SearchFlightsInput(
            origin="KUL",
            destination="SIN",
            departure_date=bad_date,
        )


def test_search_flights_return_before_departure():
    with pytest.raises(
        ValidationError,
        match="Return date cannot be earlier",
    ):
        SearchFlightsInput(
            origin="KUL",
            destination="SIN",
            departure_date="2026-09-10",
            return_date="2026-09-01",
        )


def test_search_flights_travel_class_normalization():
    value = SearchFlightsInput(
        origin="KUL",
        destination="SIN",
        departure_date="2026-09-01",
        travel_class="business",
    )

    assert value.travel_class == "BUSINESS"


def test_search_flights_invalid_class():
    with pytest.raises(
        ValidationError,
        match="Invalid travel class",
    ):
        SearchFlightsInput(
            origin="KUL",
            destination="SIN",
            departure_date="2026-09-01",
            travel_class="VIP",
        )


def test_search_flights_invalid_passenger_count():
    with pytest.raises(ValidationError):
        SearchFlightsInput(
            origin="KUL",
            destination="SIN",
            departure_date="2026-09-01",
            adults=0,
        )


def test_accessible_accommodation_valid_range():
    value = AccessibleAccommodationInput(
        destination_city="Kuala Lumpur",
        destination_country="Malaysia",
        check_in_date="2026-09-01",
        check_out_date="2026-09-05",
        star_rating_min=3,
        star_rating_max=5,
    )

    assert value.star_rating_min == 3
    assert value.star_rating_max == 5


def test_accessible_accommodation_invalid_range():
    with pytest.raises(
        ValidationError,
        match="Minimum star rating cannot exceed maximum",
    ):
        AccessibleAccommodationInput(
            destination_city="Kuala Lumpur",
            destination_country="Malaysia",
            check_in_date="2026-09-01",
            check_out_date="2026-09-05",
            star_rating_min=5,
            star_rating_max=3,
        )


def test_accommodation_invalid_star_rating():
    with pytest.raises(ValidationError):
        AccommodationOption(
            id="hotel",
            name="Hotel",
            location="KL",
            country="Malaysia",
            city="Kuala Lumpur",
            star_rating=6,
        )


# =========================================================
# Logistics
# =========================================================

def test_logistics_input():
    value = TravelLogisticsInput(
        medical_destination_city="Kuala Lumpur",
        medical_destination_country="Malaysia",
        medical_stay_start_date="2026-09-01",
        medical_stay_end_date="2026-09-05",
        num_guests=2,
        airport_pick_up_required=True,
        dietary_needs=[
            "Vegetarian"
        ],
    )

    assert value.num_guests == 2
    assert value.airport_pick_up_required is True


def test_transport_option():
    option = TransportOption(
        id="transport-001",
        service_name="Airport Transfer",
        type="airport_transfer",
        provider="Example Provider",
        estimated_cost_per_transfer=Money(
            amount=80,
            currency="MYR",
        ),
        country="Malaysia",
        city="Kuala Lumpur",
    )

    assert (
        option.estimated_cost_per_transfer.currency
        == "MYR"
    )


# =========================================================
# Budget
# =========================================================

def test_financial_summary():
    summary = FinancialSummary(
        currency="MYR",
        components=[
            BudgetComponent(
                category="medical",
                estimated_cost=Money(
                    amount=10000,
                    currency="MYR",
                ),
                source="Hospital DB",
            )
        ],
        estimated_total=Money(
            amount=12000,
            currency="MYR",
        ),
        budget_range=MoneyRange(
            min=10000,
            max=15000,
            currency="MYR",
        ),
        within_budget=True,
    )

    assert summary.estimated_total.amount == 12000
    assert (
        summary.components[0]
        .estimated_cost.currency
        == "MYR"
    )


# =========================================================
# Verification
# =========================================================

def test_verification_pass():
    output = VerificationOutput(
        verdict=VerificationVerdict(
            decision=VerificationDecision.PASS
        )
    )

    assert output.is_valid is True


def test_verification_block():
    output = VerificationOutput(
        verdict=VerificationVerdict(
            decision=VerificationDecision.BLOCK
        )
    )

    assert output.is_valid is False


@pytest.mark.parametrize(
    "confidence",
    [-0.1, 1.1],
)
def test_verification_confidence_bounds(
    confidence
):
    with pytest.raises(ValidationError):
        VerificationVerdict(
            decision=VerificationDecision.PASS,
            confidence=confidence,
        )


def test_auditor_pass_property():
    verdict = AuditorVerdict(
        score=4.5,
        reason="Good",
        decision=VerificationDecision.PASS,
    )

    assert verdict.is_pass is True


def test_auditor_not_pass():
    verdict = AuditorVerdict(
        score=2.5,
        reason="Needs revision",
        decision=VerificationDecision.REVISE,
    )

    assert verdict.is_pass is False


# =========================================================
# Workflow
# =========================================================

def test_workflow_defaults():
    workflow = WorkflowContext()

    assert (
        workflow.status
        == WorkflowStatus.ACTIVE
    )

    assert (
        workflow.current_stage
        == WorkflowStage.INTAKE
    )

    assert workflow.errors == []
    assert workflow.decisions == []


def test_workflow_human_review():
    workflow = WorkflowContext(
        current_stage=WorkflowStage.HUMAN_REVIEW,
        human_approval_required=True,
        human_approval_granted=False,
    )

    assert (
        workflow.current_stage
        == WorkflowStage.HUMAN_REVIEW
    )

    assert workflow.human_approval_required is True


# =========================================================
# Final Proposal
# =========================================================

def test_final_proposal_requires_disclaimer():
    with pytest.raises(ValidationError):
        FinalProposal(
            document_title="Medical Tourism Plan",
            status=ProposalStatus.DRAFT,
        )


def test_final_proposal_is_typed_boundary():
    proposal = FinalProposal(
        document_title="Malaysia Medical Tourism Plan",
        status=ProposalStatus.DRAFT,
        disclaimer=(
            "This is an AI-generated planning aid. "
            "Consult qualified medical professionals."
        ),
        total_estimated_budget=Money(
            amount=15000,
            currency="MYR",
        ),
        evidence_ids=[
            "ev-001"
        ],
    )

    assert (
        proposal.status
        == ProposalStatus.DRAFT
    )

    assert (
        proposal.total_estimated_budget.currency
        == "MYR"
    )

    assert proposal.evidence_ids == [
        "ev-001"
    ]

# pytest -q ai_service/test/agentic/test_models_domain.py

def test_from_legacy_reads_profile_page_fields():
    # Shape the profile page actually stores in Firestore.
    profile = UserProfile.from_legacy({
        "user_id": "u1",
        "nationality": "Indonesian",
        "originCity": "Jakarta",
        "estimatedBudget": 5000,
        "dietaryNeeds": ["Halal"],
        "accessibilityNeeds": ["Wheelchair"],
        "medicalHistory": "Asthma, Hypertension",
        "isPersonalizationEnabled": True,
    })

    assert profile.preferences.dietary_needs == ["Halal"]
    assert profile.preferences.accessibility_needs == ["Wheelchair"]
    assert profile.medical_history == ["Asthma", "Hypertension"]
    assert profile.current_trip.origin_city == "Jakarta"
    assert profile.current_trip.num_guests == 1


def test_explicit_party_size_wins_over_companion_count():
    profile = UserProfile.from_legacy({"user_id": "u", "num_guests": 4, "accompanyingGuests": 1})
    assert profile.current_trip.num_guests == 4


def test_current_form_value_beats_stale_snake_case_copy():
    # Older profile docs hold both spellings; the camelCase one is what the
    # user edited last.
    profile = UserProfile.from_legacy({
        "user_id": "u",
        "originCity": "Medan",
        "origin_city": "Jakarta",
        "dietaryNeeds": ["Vegetarian"],
        "dietary_needs": ["Halal"],
    })
    assert profile.current_trip.origin_city == "Medan"
    assert profile.preferences.dietary_needs == ["Vegetarian"]
