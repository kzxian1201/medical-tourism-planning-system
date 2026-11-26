# ai_service/test/agentic/test_s6b2b_origin_city.py
"""S6-B2-B: origin_city is user-entered; agents may read it but never change it.

Owner decision (2026-11-13, option B): origin_city comes only from the user's
profile (the required "Departure City" field, sent with the new-plan request).
TripPatch has no origin_city, so structured patches and profile-tool output
cannot carry it, and a legacy dict merged onto an existing profile cannot change
or clear it. The verifier keeps receiving the user's value as departure evidence.
The model boundary is a deterministic fake: no Gemini/Groq call is possible.
"""
import json

import pytest
from langchain_core.messages import ToolMessage

from ai_service.src.agentic.graph.state import merge_user_profile
from ai_service.src.agentic.graph.subgraphs.tool_outputs import PROFILE_TOOL, collect_profile_patch
from ai_service.src.agentic.graph.subgraphs.travel_subgraph import _VERIFIER_TRIP_FIELDS, _run_verify_travel
from ai_service.src.agentic.models.profile import PreferencePatch, TripPatch, UserProfile, UserProfilePatch
from ai_service.src.agentic.tools.update_profile_tool import create_update_profile_tool

from p01_support import dated_travel_state
from test_s6b2b_verifier_input import _request_profile, _sent_profile, boundary, sent  # noqa: F401  (fixture)
from test_tools_common import make_config

USER_ORIGIN = "Jakarta"            # what _request_profile() builds from the user's profile


def origin_of(profile):
    return profile.current_trip.origin_city


# ---------------------------------------------------------------------------
# O1-O3: agent patches (TripPatch, structured dict, profile tool output)
# ---------------------------------------------------------------------------

def test_O1_trip_patch_has_no_origin_city():
    assert "origin_city" not in TripPatch.model_fields
    assert TripPatch(origin_city="Medan").model_dump(exclude_none=True) == {}
    # Dates stay absent too (S6-B0/B1 rule unchanged).
    assert not {"departure_date", "return_date", "treatment_date"} & set(TripPatch.model_fields)


@pytest.mark.parametrize("value", ["Medan", None, ""])
@pytest.mark.parametrize("patch", [
    lambda trip: UserProfilePatch.model_validate({"current_trip": trip}),
    lambda trip: UserProfilePatch(current_trip=TripPatch(**trip)),
    lambda trip: {"current_trip": trip},
], ids=["validated UserProfilePatch", "TripPatch(**kwargs)", "structured dict"])
def test_O2_structured_patches_cannot_change_or_clear_origin_city(patch, value):
    patched = merge_user_profile(_request_profile(), patch({"origin_city": value, "num_guests": 3}))
    assert origin_of(patched) == USER_ORIGIN
    assert patched.current_trip.num_guests == 3                           # control: other trip fields apply


def test_O3_profile_tool_output_cannot_carry_origin_city():
    message = ToolMessage(name=PROFILE_TOOL, tool_call_id="c1", content=json.dumps(
        {"current_trip": {"origin_city": "Medan"}, "preferences": {"dietary_needs": ["Halal"]}}))
    patch = collect_profile_patch([message])
    assert patch.current_trip is None                                     # nothing left of the trip part
    patched = merge_user_profile(_request_profile(), patch)
    assert origin_of(patched) == USER_ORIGIN
    assert patched.preferences.dietary_needs == ["Halal"]                 # preference update still applies


def test_O3b_the_real_profile_tool_cannot_produce_a_trip_patch(tmp_path):
    tool = create_update_profile_tool(make_config(tmp_path))
    result = tool.invoke({"preferred_language": "Malay", "origin_city": "Medan"})
    assert result.current_trip is None
    assert result.preferences.preferred_language == "Malay"
    assert origin_of(merge_user_profile(_request_profile(), result)) == USER_ORIGIN


# ---------------------------------------------------------------------------
# O4-O5: legacy-dict merge
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("legacy", [
    {"originCity": "Medan"},
    {"origin_city": "Medan"},
    {"originCity": None},
    {"originCity": ""},
], ids=["camelCase", "snake_case", "None", "empty"])
def test_O4_a_legacy_dict_cannot_change_or_clear_origin_city(legacy):
    patched = merge_user_profile(_request_profile(), {**legacy, "medicalPurpose": "Dental care"})
    assert origin_of(patched) == USER_ORIGIN
    assert patched.current_trip.medical_purpose == "Dental care"          # control: other fields apply
    assert (patched.current_trip.departure_date, patched.current_trip.return_date,
            patched.current_trip.treatment_date) == ("2026-12-01", "2026-12-20", "2026-12-03")


def test_O4b_a_legacy_dict_cannot_fill_in_a_missing_origin_either():
    no_origin = UserProfile.from_legacy({"user_id": "u", "session_id": "s", "departureDate": "2026-12-01"})
    assert origin_of(merge_user_profile(no_origin, {"originCity": "Medan"})) is None


def test_O5_a_legacy_dict_still_builds_a_new_profile():
    # Compatibility: with no existing profile, a legacy dict is the user's profile itself.
    created = merge_user_profile(None, {"user_id": "u", "originCity": "Jakarta"})
    assert origin_of(created) == "Jakarta"


# ---------------------------------------------------------------------------
# O6-O7: the user's own path and restored state
# ---------------------------------------------------------------------------

def test_O6_a_new_plan_request_still_sets_the_users_new_origin():
    old = _request_profile()
    replaced = merge_user_profile(old, _request_profile(originCity="Surabaya"))   # full UserProfile
    assert origin_of(replaced) == "Surabaya"


def test_O7_a_restored_patch_with_origin_city_loses_it_and_a_restored_profile_keeps_it():
    restored_patch = UserProfilePatch.model_validate_json(
        json.dumps({"current_trip": {"origin_city": "Medan"}, "preferences": {"preferred_language": "Malay"}}))
    assert restored_patch.current_trip.model_dump(exclude_none=True) == {}
    profile = _request_profile()
    restored_profile = UserProfile.model_validate_json(profile.model_dump_json())
    assert origin_of(restored_profile) == USER_ORIGIN
    assert origin_of(merge_user_profile(restored_profile, restored_patch)) == USER_ORIGIN


def test_O7b_preference_patches_still_apply():
    patched = merge_user_profile(_request_profile(), UserProfilePatch(
        preferences=PreferencePatch(accessibility_needs=["wheelchair"], preferred_airlines=["AirAsia"])))
    assert patched.preferences.accessibility_needs == ["wheelchair"]
    assert patched.preferences.preferred_airlines == ["AirAsia"]
    assert origin_of(patched) == USER_ORIGIN


# ---------------------------------------------------------------------------
# O8-O9: verifier input keeps the user-entered origin
# ---------------------------------------------------------------------------

def test_O8_the_allowlist_still_holds_origin_city():
    assert _VERIFIER_TRIP_FIELDS == ("origin_city", "departure_date", "estimated_budget")


@pytest.mark.parametrize("attempt", [
    {"current_trip": {"origin_city": "Medan"}},
    {"originCity": "Medan"},
], ids=["structured", "legacy"])
def test_O9_after_an_agent_attempt_the_verifier_input_holds_the_users_origin(attempt):
    patched = merge_user_profile(_request_profile(), attempt)
    assert _sent_profile(patched)["current_trip"] == {"origin_city": USER_ORIGIN, "departure_date": "2026-12-01",
                                                      "estimated_budget": 5000}


@pytest.mark.asyncio
async def test_O9b_the_real_verifier_payload_carries_the_users_origin(boundary):
    verifier, agent, _, _ = boundary
    message = ToolMessage(name=PROFILE_TOOL, tool_call_id="c1",
                          content=json.dumps({"current_trip": {"origin_city": "Medan"}}))
    state = dated_travel_state()
    state["user_profile"] = merge_user_profile(_request_profile(), collect_profile_patch([message]))
    await _run_verify_travel(state, verifier)
    profile, _, text = sent(agent)
    assert profile["current_trip"]["origin_city"] == USER_ORIGIN
    assert "Medan" not in text
