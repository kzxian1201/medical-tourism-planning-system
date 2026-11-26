# ai_service/test/agentic/test_s6b0_treatment_date_contract.py
"""S6-B0: treatment date data contract (no recovery check yet; that is S6-B1).

Approved decisions (project owner, 2026-11-11):
- treatment_date is optional and entered by the user on the profile form.
- It comes only from that confirmed input, never from an LLM: TripPatch has no
  such field, so agent output cannot set, change or clear it.
- None, "" and whitespace mean "not given". Anything else must be YYYY-MM-DD and
  a real calendar date; a malformed value is rejected with a clear message,
  never dropped to None and never replaced by a default.
- Old sessions keep loading; they simply have no treatment date. A profile
  change reaches a plan only when a new plan is started.
- departure_date / return_date semantics are unchanged.
"""
import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import ToolMessage
from pydantic import TypeAdapter, ValidationError

from ai_service.main import HOLD, InvalidProfileInput, _prepare_stream_input, _profile_from_request
from ai_service.src.agentic.graph.state import merge_user_profile
from ai_service.src.agentic.graph.subgraphs.tool_outputs import PROFILE_TOOL, collect_profile_patch
from ai_service.src.agentic.models import NextStepRequest, UserProfile
from ai_service.src.agentic.models.api import StreamEvent
from ai_service.src.agentic.models.profile import TripContext, TripPatch, UserProfilePatch

from test_graph_flow import CONFIG, agents, app  # noqa: F401  (fixtures)
from test_p01_legacy_checkpoints import restored_app, thread_config
from test_r2b_persistence_and_api import api  # noqa: F401  (fixture)

EVENTS = TypeAdapter(StreamEvent)
ROOT = Path(__file__).resolve().parents[3]
BASE = {"originCity": "Jakarta", "departureDate": "2026-12-01", "returnDate": "2026-12-20"}


def request_with(profile, session="s6b0", text="I need a knee replacement in Malaysia"):
    return NextStepRequest(session_id=session, user_input=text, session_state={"user_profile": profile})


def trip_of(profile):
    return profile.current_trip


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value,expected", [
    ("2026-12-05", "2026-12-05"),
    ("  2026-12-05 ", "2026-12-05"),
    ("2028-02-29", "2028-02-29"),          # leap day in a leap year
])
def test_B0_V1_valid_dates_are_kept_as_yyyy_mm_dd(value, expected):
    assert TripContext(treatment_date=value).treatment_date == expected


@pytest.mark.parametrize("value", [None, "", "   "])
def test_B0_V2_none_empty_and_whitespace_mean_missing(value):
    assert TripContext(treatment_date=value).treatment_date is None


@pytest.mark.parametrize("value", [
    "12/01/2026",          # other format
    "2026-02-30",          # not a calendar date
    "2027-02-29",          # not a leap year
    "2026-13-01",
    "2026-1-5",
    "20261201",            # accepted by date.fromisoformat on 3.11, not by the contract
    "2026-W49-1",          # ISO week date, same
    "2026-12-01T00:00:00",
    "next Tuesday",
    20261201,
])
def test_B0_V3_malformed_dates_are_rejected_not_dropped(value):
    with pytest.raises(ValidationError) as info:
        TripContext(treatment_date=value)
    assert info.value.errors()[0]["loc"] == ("treatment_date",)


def test_B0_V4_no_default_and_no_inference_from_trip_dates():
    assert TripContext().treatment_date is None
    profile = UserProfile.from_legacy({"user_id": "u", "session_id": "s", **BASE})
    assert trip_of(profile).departure_date == "2026-12-01"
    assert trip_of(profile).return_date == "2026-12-20"
    assert trip_of(profile).treatment_date is None


def test_B0_V5_departure_and_return_semantics_unchanged():
    # Still free strings with no format check and no ordering check in the model.
    trip = TripContext(departure_date="early December", return_date="2026-11-01")
    assert (trip.departure_date, trip.return_date) == ("early December", "2026-11-01")
    trip = TripContext(departure_date="2026-12-20", return_date="2026-12-01", treatment_date="2026-12-10")
    assert (trip.departure_date, trip.return_date) == ("2026-12-20", "2026-12-01")
    # Adding the field changed no other field of the trip.
    assert set(TripContext.model_fields) - {"treatment_date"} == {
        "origin_city", "destination_country", "medical_destination_city", "departure_date", "return_date",
        "travel_date_flexibility", "estimated_budget", "num_guests", "medical_purpose", "treatment_urgency",
        "airport_pick_up_required", "sim_card_needed", "visa_assistance_required"}


# ---------------------------------------------------------------------------
# Real request path: NextStepRequest -> _profile_from_request -> graph input
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["treatmentDate", "treatment_date"])
def test_B0_R1_both_spellings_map_through_the_request(key):
    profile = _profile_from_request(request_with({**BASE, key: "2026-12-05"}))
    assert trip_of(profile).treatment_date == "2026-12-05"
    assert trip_of(profile).departure_date == "2026-12-01"


@pytest.mark.parametrize("key", ["treatmentDate", "treatment_date"])
@pytest.mark.asyncio
async def test_B0_R2_new_run_graph_input_carries_the_date(app, key):
    graph_input = await _prepare_stream_input(SimpleNamespace(graph=app), CONFIG,
                                              request_with({**BASE, key: "2026-12-05"}))
    assert trip_of(graph_input["user_profile"]).treatment_date == "2026-12-05"


@pytest.mark.parametrize("profile", [BASE, {**BASE, "treatmentDate": ""}, {**BASE, "treatmentDate": None}])
def test_B0_R3_missing_date_stays_missing_through_the_request(profile):
    assert trip_of(_profile_from_request(request_with(profile))).treatment_date is None


@pytest.mark.parametrize("bad", ["12/01/2026", "2026-02-30"])
def test_B0_R4_malformed_date_in_the_request_gets_a_clear_message(bad):
    with pytest.raises(InvalidProfileInput) as info:
        _profile_from_request(request_with({**BASE, "treatmentDate": bad}))
    message = str(info.value)
    assert bad in message and "Profile page" in message and "new plan" in message


def test_B0_R5_other_profile_errors_are_unchanged():
    with pytest.raises(ValidationError):
        _profile_from_request(request_with({**BASE, "numGuests": 0}))


def test_B0_R6_api_rejects_a_malformed_date_before_anything_runs(api, agents):
    session = f"s6b0-{uuid.uuid4().hex[:8]}"
    body = {"session_id": session, "user_input": "I need a knee replacement in Malaysia",
            "session_state": {"user_profile": {**BASE, "treatmentDate": "2026-02-30"}}}
    with TestClient(api) as client:
        with client.stream("POST", "/chat/stream", json=body) as response:
            assert response.status_code == 200
            lines = [l[6:] for l in response.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
        graph = client.app.state.graph_server.graph
        snapshot = client.portal.call(graph.aget_state, {"configurable": {"thread_id": session}})

    events = [EVENTS.validate_python(json.loads(l)) for l in lines]
    assert [e.type for e in events] == ["error"]
    assert "2026-02-30" in events[0].content and "Profile page" in events[0].content
    assert agents.medical.calls == 0
    assert snapshot.values == {}                       # nothing was written for the session


def test_B0_R7_reducer_maps_both_spellings_from_a_legacy_dict():
    for key in ("treatmentDate", "treatment_date"):
        merged = merge_user_profile(None, {**BASE, key: "2026-12-05"})
        assert trip_of(merged).treatment_date == "2026-12-05"
    old = UserProfile.from_legacy({"user_id": "u", "session_id": "s", **BASE, "treatmentDate": "2026-12-05"})
    kept = merge_user_profile(old, {"originCity": "Medan"})       # unrelated legacy update
    assert trip_of(kept).treatment_date == "2026-12-05"


# ---------------------------------------------------------------------------
# Agent output (TripPatch) can never set, change or clear the date
# ---------------------------------------------------------------------------

def _profile_with_date(value="2026-12-05"):
    return UserProfile.from_legacy({"user_id": "u", "session_id": "s", **BASE, "treatmentDate": value})


def test_B0_P1_trip_patch_has_no_treatment_date():
    assert "treatment_date" not in TripPatch.model_fields
    assert "treatment_date" not in TripPatch(treatment_date="2027-01-01").model_dump()


@pytest.mark.parametrize("value", ["2027-01-01", None, ""])
def test_B0_P2_structured_patch_cannot_overwrite_or_clear(value):
    patched = merge_user_profile(_profile_with_date(), {"current_trip": {"treatment_date": value,
                                                                         "departure_date": "2026-12-03",
                                                                         "origin_city": "Medan",
                                                                         "medical_purpose": "Dental care"}})
    assert trip_of(patched).treatment_date == "2026-12-05"
    # S6-B1 Q2 (approved 2026-11-11): departure_date is user-owned recovery evidence as well.
    assert trip_of(patched).departure_date == "2026-12-01"
    # origin_city is user-entered too (owner decision 2026-11-13).
    assert trip_of(patched).origin_city == "Jakarta"
    assert trip_of(patched).medical_purpose == "Dental care"      # an allowed field still applies


def test_B0_P3_structured_patch_cannot_introduce_a_date():
    no_date = UserProfile.from_legacy({"user_id": "u", "session_id": "s", **BASE})
    patched = merge_user_profile(no_date, UserProfilePatch.model_validate(
        {"current_trip": {"treatment_date": "2027-01-01"}}))
    assert trip_of(patched).treatment_date is None


def test_B0_P4_profile_tool_output_cannot_carry_a_date():
    message = ToolMessage(name=PROFILE_TOOL, tool_call_id="c1", content=json.dumps(
        {"current_trip": {"treatment_date": "2027-01-01", "origin_city": "Medan",
                          "medical_purpose": "Dental care"}}))
    patch = collect_profile_patch([message])
    assert patch.current_trip.medical_purpose == "Dental care"
    assert "treatment_date" not in patch.current_trip.model_dump()
    assert "origin_city" not in patch.current_trip.model_dump()
    assert trip_of(merge_user_profile(_profile_with_date(), patch)).treatment_date == "2026-12-05"


# ---------------------------------------------------------------------------
# Old sessions
# ---------------------------------------------------------------------------

def test_B0_L1_old_trip_json_without_the_field_loads_as_missing():
    old_json = ('{"origin_city":"Jakarta","destination_country":null,"medical_destination_city":null,'
                '"departure_date":"2026-12-01","return_date":null,"travel_date_flexibility":null,'
                '"estimated_budget":5000,"num_guests":1,"medical_purpose":null,"treatment_urgency":null,'
                '"airport_pick_up_required":false,"sim_card_needed":false,"visa_assistance_required":false}')
    trip = TripContext.model_validate_json(old_json)
    assert trip.treatment_date is None and trip.departure_date == "2026-12-01"


@pytest.mark.parametrize("key", ["at_logistics", "at_finalize", "r7_error"])
@pytest.mark.asyncio
async def test_B0_L2_old_checkpoint_bytes_load_without_a_date(agents, key):
    # Checkpoints serialized by commit 045948d (before treatment_date existed).
    snapshot = await restored_app().aget_state(thread_config(key))
    trip = trip_of(snapshot.values["user_profile"])
    assert trip.treatment_date is None
    assert trip.departure_date == "2026-12-01"


@pytest.mark.asyncio
async def test_B0_L3_profile_change_does_not_reach_a_paused_old_session(agents):
    # A profile edited after the plan started does not enter the running plan;
    # the user starts a new plan to use it (approved restart behaviour).
    app = restored_app()
    config = thread_config("at_logistics")
    before = await app.aget_state(config)
    request = request_with({**BASE, "treatmentDate": "2026-12-05"},
                           session=config["configurable"]["thread_id"], text="I added my treatment date")

    graph_input = await _prepare_stream_input(SimpleNamespace(graph=app), config, request)
    after = await app.aget_state(config)

    assert graph_input is HOLD
    assert trip_of(after.values["user_profile"]).treatment_date is None
    assert after.config["configurable"]["checkpoint_id"] == before.config["configurable"]["checkpoint_id"]


def test_B0_L4_frontend_sends_the_profile_snapshot_taken_when_the_plan_started():
    # Source-level check (the context needs Firebase to run): the request body uses
    # the session's profileData, which startNewPlan copies from the profile once.
    hook = (ROOT / "frontend" / "hooks" / "useMedicalAgent.ts").read_text(encoding="utf-8")
    context = (ROOT / "frontend" / "contexts" / "SessionContext.tsx").read_text(encoding="utf-8")
    assert "user_profile: currentSessionState?.profileData || {}" in hook
    assert "profileData: {...profileData}," in context
    assert "...getInitialSessionState(firebaseUserId, profileDataFromContext)" in context
