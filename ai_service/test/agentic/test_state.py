# ai_service/test/agentic/test_state.py
from pydantic import ValidationError
import pytest

from ai_service.src.agentic.graph.state import (
    AgentState,
    GraphConfig,
    merge_user_profile,
    merge_evidence,
)

from ai_service.src.agentic.models import (
    UserProfile,
    UserProfilePatch,
    PreferencePatch,
    TripPatch,
    Evidence,
    EvidenceCollection,
    EvidenceType,
    DataProvenance,
)

def make_profile():
    return UserProfile(
        user_id="user-001",
        session_id="session-001",
        name="Test User",
        nationality="Malaysia",

        preferences={
            "dietary_needs": [
                "Vegetarian"
            ],
            "accessibility_needs": [
                "Wheelchair access"
            ],
            "preferred_airlines": [
                "MH"
            ],
        },

        current_trip={
            "origin_city": "Sydney",
            "destination_country": "Malaysia",
            "medical_destination_city": (
                "Kuala Lumpur"
            ),
            "num_guests": 2,
        },
    )

def test_agent_state_contains_new_contract():
    annotations = AgentState.__annotations__

    expected = {
        "messages",
        "user_input",
        "conversation_summary",

        "user_id",
        "session_id",

        "user_profile",

        "requirements",
        "requirement_gaps",

        "evidence",

        "medical_plan_options",
        "final_selected_medical_plan",

        "travel_options",
        "final_selected_flight",
        "final_selected_accommodation",

        "weather_info",

        "logistics_plan",

        "financial_summary",

        "medical_verification",
        "travel_verification",
        "final_verification",

        "data_update_queue",

        "final_proposal",

        "workflow",
    }

    assert expected.issubset(
        annotations.keys()
    )

def test_agent_state_is_total_false():
    assert AgentState.__total__ is False

def test_graph_config_contract():
    annotations = GraphConfig.__annotations__

    expected = {
        "user_id",
        "thread_id",
        "llm_model_name",
        "max_retries",
        "require_human_approval",
    }

    assert expected.issubset(annotations.keys())
    assert GraphConfig.__total__ is False

def test_merge_none_keeps_old_profile():
    old = make_profile()

    result = merge_user_profile(
        old,
        None,
    )

    assert result is old

def test_merge_full_profile_replaces_old():
    old = make_profile()

    replacement = UserProfile(
        user_id="user-002",
        session_id="session-002",
        nationality="Australia",
    )

    result = merge_user_profile(
        old,
        replacement,
    )

    assert result is replacement
    assert result.user_id == "user-002"

def test_merge_preferences_replaces_explicit_fields():
    old = make_profile()

    patch = UserProfilePatch(
        preferences=PreferencePatch(
            dietary_needs=[
                "Halal"
            ]
        )
    )

    result = merge_user_profile(
        old,
        patch,
    )

    assert (
        result.preferences.dietary_needs
        == ["Halal"]
    )

    assert (
        result.preferences.accessibility_needs
        == ["Wheelchair access"]
    )

    assert (
        result.preferences.preferred_airlines
        == ["MH"]
    )

def test_merge_explicit_empty_clears_list():
    old = make_profile()

    patch = UserProfilePatch(
        preferences=PreferencePatch(
            dietary_needs=[]
        )
    )

    result = merge_user_profile(
        old,
        patch,
    )

    assert (
        result.preferences.dietary_needs
        == []
    )

    assert (
        result.preferences.accessibility_needs
        == ["Wheelchair access"]
    )

def test_none_and_empty_list_have_different_semantics():
    old = make_profile()

    unchanged = merge_user_profile(
        old,
        UserProfilePatch(
            preferences=PreferencePatch(
                dietary_needs=None
            )
        ),
    )

    cleared = merge_user_profile(
        old,
        UserProfilePatch(
            preferences=PreferencePatch(
                dietary_needs=[]
            )
        ),
    )

    assert unchanged.preferences.dietary_needs == [
        "Vegetarian"
    ]

    assert cleared.preferences.dietary_needs == []

def test_merge_partial_patch_preserves_everything_else():
    old = make_profile()

    patch = UserProfilePatch(
        preferences=PreferencePatch(
            preferred_language="English"
        )
    )

    result = merge_user_profile(old, patch)

    assert result.preferences.preferred_language == "English"

    assert result.preferences.dietary_needs == [
        "Vegetarian"
    ]

    assert result.preferences.accessibility_needs == [
        "Wheelchair access"
    ]

    assert result.preferences.preferred_airlines == [
        "MH"
    ]

    assert result.current_trip.origin_city == "Sydney"
    assert result.current_trip.destination_country == "Malaysia"
    assert result.current_trip.num_guests == 2

def test_merge_trip_updates_only_explicit_fields():
    old = make_profile()

    patch = UserProfilePatch(
        current_trip=TripPatch(
            destination_country="Thailand",
            num_guests=3,
        )
    )

    result = merge_user_profile(
        old,
        patch,
    )

    # User Intent Sovereignty (owner principle 2026-11-14): TripPatch has no
    # destination field, so the agent's "Thailand" is dropped and the user's
    # destination stays.
    assert (
        result.current_trip.destination_country
        == "Malaysia"
    )

    assert (
        result.current_trip.num_guests
        == 3
    )

    assert (
        result.current_trip.origin_city
        == "Sydney"
    )

    assert (
        result.current_trip
        .medical_destination_city
        == "Kuala Lumpur"
    )

def test_merge_dict_uses_new_patch_contract():
    old = make_profile()

    result = merge_user_profile(
        old,
        {
            "preferences": {
                "preferred_language": "Malay"
            }
        },
    )

    assert (
        result.preferences.preferred_language
        == "Malay"
    )

    assert (
        result.preferences.dietary_needs
        == ["Vegetarian"]
    )

def test_merge_legacy_flat_dict():
    old = make_profile()

    result = merge_user_profile(
        old,
        {
            "dietary_needs": (
                "Halal, Vegetarian"
            ),
            "originCity": "Kuala Lumpur",
            "destinationCountry": "Malaysia",
            "medicalPurpose": (
                "Dental treatment"
            ),
        },
    )

    assert (
        result.preferences.dietary_needs
        == [
            "Halal",
            "Vegetarian",
        ]
    )

    # origin_city is user-entered: a legacy dict merged onto an existing
    # profile cannot change it (owner decision 2026-11-13).
    assert (
        result.current_trip.origin_city
        == "Sydney"
    )

    assert (
        result.current_trip.medical_purpose
        == "Dental treatment"
    )

def test_merge_legacy_dict_preserves_and_updates_all_supported_fields():
    old = make_profile()

    result = merge_user_profile(
        old,
        {
            "accessibility_needs": "None",
            "preferred_airlines": "SQ, MH",
            "preferred_language": "English",
            "medicalDestinationCity": "Penang",
            "departureDate": "2026-09-01",
            "returnDate": "2026-09-10",
            "numGuests": 3,
        },
    )

    assert result.preferences.accessibility_needs == []
    assert result.preferences.preferred_airlines == [
        "SQ",
        "MH",
    ]
    assert result.preferences.preferred_language == "English"

    # User Intent Sovereignty (owner principle 2026-11-14): a legacy dict merged
    # onto an existing profile keeps the stored destination.
    assert result.current_trip.medical_destination_city == "Kuala Lumpur"
    # S6-B1 (approved 2026-11-11): trip dates are the user's recovery evidence. A
    # legacy dict merged onto an existing profile keeps the stored dates (none here).
    assert result.current_trip.departure_date is None
    assert result.current_trip.return_date is None
    assert result.current_trip.num_guests == 3

def test_legacy_dict_without_existing_profile_creates_profile():
    result = merge_user_profile(
        None,
        {
            "user_id": "user-001",
            "session_id": "session-001",
            "nationality": "Malaysia",
            "dietary_needs": "Halal, Vegetarian",
        },
    )

    assert result is not None
    assert result.preferences.dietary_needs == [
        "Halal",
        "Vegetarian",
    ]

def test_structured_dict_is_not_treated_as_legacy():
    old = make_profile()

    result = merge_user_profile(
        old,
        {
            "preferences": {
                "dietary_needs": ["Halal"]
            }
        },
    )

    assert result.preferences.dietary_needs == [
        "Halal"
    ]

def test_mixed_legacy_and_structured_dict_is_rejected():
    old = make_profile()

    with pytest.raises(
        ValueError,
        match="Cannot mix legacy and structured",
    ):
        merge_user_profile(
            old,
            {
                "preferences": {
                    "dietary_needs": ["Halal"]
                },
                "originCity": "Kuala Lumpur",
            },
        )

def test_merge_does_not_mutate_old_profile():
    old = make_profile()

    patch = UserProfilePatch(
        preferences=PreferencePatch(
            dietary_needs=["Halal"]
        )
    )

    result = merge_user_profile(old, patch)

    assert old.preferences.dietary_needs == [
        "Vegetarian"
    ]

    assert result.preferences.dietary_needs == [
        "Halal"
    ]

def test_patch_without_existing_profile_fails():
    patch = UserProfilePatch(
        preferences=PreferencePatch(
            dietary_needs=["Halal"]
        )
    )

    with pytest.raises(
        ValueError,
        match="without an existing UserProfile",
    ):
        merge_user_profile(
            None,
            patch,
        )

def test_invalid_patch_type_fails():
    with pytest.raises(TypeError):
        merge_user_profile(
            make_profile(),
            object(),
        )

def test_none_inside_patch_does_not_clear_existing_value():
    old = make_profile()

    patch = UserProfilePatch(
        preferences=PreferencePatch(
            dietary_needs=None
        )
    )

    result = merge_user_profile(old, patch)

    assert result.preferences.dietary_needs == [
        "Vegetarian"
    ]

def test_full_profile_replacement_does_not_merge_old_values():
    old = make_profile()

    replacement = UserProfile(
        user_id="user-002",
        session_id="session-002",
        nationality="Australia",
    )

    result = merge_user_profile(old, replacement)

    assert result.user_id == "user-002"
    assert result.session_id == "session-002"
    assert result.nationality == "Australia"

    assert result.preferences.dietary_needs == []

def test_none_means_no_change():
    old = make_profile()

    patch = UserProfilePatch(
        preferences=PreferencePatch(
            dietary_needs=None
        )
    )

    result = merge_user_profile(old, patch)

    assert result.preferences.dietary_needs == [
        "Vegetarian"
    ]

def test_empty_list_means_clear():
    old = make_profile()

    patch = UserProfilePatch(
        preferences=PreferencePatch(
            dietary_needs=[]
        )
    )

    result = merge_user_profile(old, patch)

    assert result.preferences.dietary_needs == []

def test_partial_trip_patch_preserves_unset_fields():
    old = make_profile()

    patch = UserProfilePatch(
        current_trip=TripPatch(
            num_guests=4
        )
    )

    result = merge_user_profile(old, patch)

    assert result.current_trip.num_guests == 4
    assert result.current_trip.origin_city == "Sydney"
    assert result.current_trip.destination_country == "Malaysia"
    assert result.current_trip.medical_destination_city == "Kuala Lumpur"

def test_legacy_single_preference_update():
    old = make_profile()

    result = merge_user_profile(
        old,
        {
            "dietary_needs": "Halal, Vegetarian"
        },
    )

    assert result.preferences.dietary_needs == [
        "Halal",
        "Vegetarian",
    ]

    assert result.preferences.accessibility_needs == [
        "Wheelchair access"
    ]

    assert result.preferences.preferred_airlines == [
        "MH"
    ]

# =========================================================
# Evidence Reducer Tests
# =========================================================

def make_evidence_for_test(evidence_id: str, confidence: float = 1.0) -> Evidence:
    """Helper function: Quickly generate Evidence objects for testing."""
    return Evidence(
        evidence_id=evidence_id,
        evidence_type=EvidenceType.MEDICAL,
        title=f"Test Evidence {evidence_id}",
        content={"data": "test"},
        provenance=DataProvenance(
            source="Test Tool",
            confidence_score=confidence
        )
    )

def test_merge_evidence_initial():
    """Test 1: Initial merge of EvidenceCollection."""
    incoming = EvidenceCollection(
        items=[make_evidence_for_test("A")]
    )

    result = merge_evidence(
        None,
        incoming,
    )

    assert len(result.items) == 1
    assert result.items[0].evidence_id == "A"


def test_merge_evidence_accumulates():
    """Test 2: Different IDs should be accumulated safely, not overwritten."""
    old = EvidenceCollection(
        items=[make_evidence_for_test("A")]
    )

    new = EvidenceCollection(
        items=[make_evidence_for_test("B")]
    )

    result = merge_evidence(
        old,
        new,
    )

    assert {
        item.evidence_id
        for item in result.items
    } == {
        "A",
        "B",
    }


def test_merge_evidence_replaces_same_id():
    """Test 3: When encountering the same evidence_id, the new one should replace the old one."""
    old = EvidenceCollection(
        items=[
            make_evidence_for_test("A", 0.8)
        ]
    )

    new = EvidenceCollection(
        items=[
            make_evidence_for_test("A", 0.95)
        ]
    )

    result = merge_evidence(
        old,
        new,
    )

    assert len(result.items) == 1

    assert (
        result.items[0].evidence_id
        == "A"
    )

    assert (
        result.items[0].provenance.confidence_score
        == 0.95
    )

# pytest -q ai_service/test/agentic/test_state.py