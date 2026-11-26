# ai_service/test/agentic/test_w2_destination_intent_lock.py
"""User Intent Sovereignty: an agent cannot set, change or clear the destination.

Owner principle (2026-11-14): an agent may suggest another destination, but it
must not silently replace the user's. TripPatch has no destination_country or
medical_destination_city, so structured patches and profile-tool output cannot
carry them, and a legacy dict merged onto an existing profile cannot change or
clear them (same mechanism as origin_city, owner decision 2026-11-13).

What this does NOT do: make the destination trusted. It still has no confirmed
provenance (no UI input, no validator), stays out of the verifier input, and a
missing destination is still only an evidence gap in the verifier prompt. The
deterministic "no confirmed destination -> INCOMPLETE" gate is a separate,
not yet implemented change (Destination Trust Contract, pending owner decisions).
The model boundary is not touched: no Gemini/Groq call is possible.
"""
import json

import pytest
from langchain_core.messages import ToolMessage

from ai_service.src.agentic.graph.state import _PROTECTED_USER_TRIP_FIELDS, merge_user_profile
from ai_service.src.agentic.graph.subgraphs.tool_outputs import PROFILE_TOOL, collect_profile_patch
from ai_service.src.agentic.graph.subgraphs.travel_subgraph import _VERIFIER_TRIP_FIELDS
from ai_service.src.agentic.models.profile import TripPatch, UserProfile, UserProfilePatch

USER_DESTINATION = ("Malaysia", "Kuala Lumpur")
AGENT_SUGGESTION = {"destination_country": "Thailand", "medical_destination_city": "Bangkok"}
LEGACY_KEYS = {"destination_country": "destinationCountry", "medical_destination_city": "medicalDestinationCity"}


def user_profile(**trip):
    return UserProfile.from_legacy({
        "user_id": "u", "session_id": "s", "originCity": "Jakarta", "departureDate": "2026-12-01",
        "destinationCountry": "Malaysia", "medicalDestinationCity": "Kuala Lumpur", **trip,
    })


def destination_of(profile):
    return profile.current_trip.destination_country, profile.current_trip.medical_destination_city


def test_DI1_trip_patch_has_no_destination_fields():
    assert "destination_country" not in TripPatch.model_fields
    assert "medical_destination_city" not in TripPatch.model_fields
    assert TripPatch(**AGENT_SUGGESTION).model_dump(exclude_none=True) == {}
    assert {"destination_country", "medical_destination_city"} <= set(_PROTECTED_USER_TRIP_FIELDS)


@pytest.mark.parametrize("patch", [
    lambda trip: UserProfilePatch.model_validate({"current_trip": trip}),
    lambda trip: {"current_trip": trip},
    lambda trip: collect_profile_patch([ToolMessage(name=PROFILE_TOOL, tool_call_id="c1",
                                                    content=json.dumps({"current_trip": trip}))]),
], ids=["TripPatch", "structured dict", "profile tool output"])
def test_DI2_an_agent_patch_cannot_replace_the_users_destination(patch):
    patched = merge_user_profile(user_profile(), patch({**AGENT_SUGGESTION, "medical_purpose": "Dental care"}))
    assert destination_of(patched) == USER_DESTINATION
    assert patched.current_trip.medical_purpose == "Dental care"            # control: other fields apply


@pytest.mark.parametrize("legacy", [
    {LEGACY_KEYS[k]: v for k, v in AGENT_SUGGESTION.items()},             # change
    {"destinationCountry": None, "medicalDestinationCity": None},          # clear
    {"destination_country": "Thailand", "medical_destination_city": ""},   # snake_case keys
])
def test_DI3_a_legacy_dict_cannot_change_or_clear_the_destination(legacy):
    patched = merge_user_profile(user_profile(), {**legacy, "numGuests": 3})
    assert destination_of(patched) == USER_DESTINATION
    assert patched.current_trip.num_guests == 3                             # control: other fields apply


def test_DI3b_a_legacy_dict_cannot_fill_in_a_missing_destination_either():
    no_destination = user_profile(destinationCountry=None, medicalDestinationCity=None)
    patched = merge_user_profile(no_destination, {"destinationCountry": "Thailand"})
    assert destination_of(patched) == (None, None)


def test_DI4_the_users_own_new_plan_request_still_sets_the_destination():
    # A full UserProfile (built from the user's profile with the new-plan request) replaces the old one.
    replaced = merge_user_profile(user_profile(), user_profile(destinationCountry="Singapore",
                                                               medicalDestinationCity="Singapore"))
    assert destination_of(replaced) == ("Singapore", "Singapore")


def test_DI5_a_restored_patch_loses_the_destination_and_a_restored_profile_keeps_it():
    restored_patch = UserProfilePatch.model_validate_json(json.dumps({"current_trip": AGENT_SUGGESTION}))
    assert restored_patch.current_trip.model_dump(exclude_none=True) == {}
    restored_profile = UserProfile.model_validate_json(user_profile().model_dump_json())
    assert destination_of(merge_user_profile(restored_profile, restored_patch)) == USER_DESTINATION


def test_DI6_the_lock_does_not_make_the_destination_verifier_evidence():
    assert _VERIFIER_TRIP_FIELDS == ("origin_city", "departure_date", "estimated_budget")
