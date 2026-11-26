# ai_service/test/agentic/test_s6b1_profile_dates.py
"""S6-B1: trip dates as user-owned recovery evidence (D1, D2, Q2).

- New requests: departure and return dates are checked strictly (YYYY-MM-DD) at
  the request boundary; a malformed one is rejected with a clear message.
- Stored or restored profiles may hold anything; they still load, ordinary
  patches still apply, and the recovery check reports bad dates as INCOMPLETE.
- Agent output can never set, change or clear departure_date, return_date or
  treatment_date: TripPatch has no such fields and a legacy dict merged onto an
  existing profile keeps the stored dates. Only the new-plan request (a full
  UserProfile) sets them.
- origin_city follows the same rule (owner decision 2026-11-13): it is
  user-entered, so agent output and legacy merges cannot change it either.
Synthetic data only.
"""
import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage, ToolMessage
from pydantic import TypeAdapter

from ai_service.main import HOLD, InvalidProfileInput, _prepare_stream_input, _profile_from_request, _redo
from ai_service.src.agentic.graph.state import merge_user_profile
from ai_service.src.agentic.graph.subgraphs.tool_outputs import PROFILE_TOOL, collect_profile_patch
from ai_service.src.agentic.models import NextStepRequest, UserProfile
from ai_service.src.agentic.models.api import StreamEvent
from ai_service.src.agentic.models.medical import MedicalPlanOption, stamp_recovery_provenance
from ai_service.src.agentic.models.medical_recovery import RecoveryOutcome, check_medical_recovery
from ai_service.src.agentic.models.profile import TripContext, TripPatch, UserProfilePatch, UserPreferences

from test_graph_flow import CONFIG, agents, app, run  # noqa: F401  (fixtures)
from test_p01_legacy_checkpoints import restored_app, thread_config
from test_r2b_persistence_and_api import api  # noqa: F401  (fixture)

EVENTS = TypeAdapter(StreamEvent)
DATES = {"departureDate": "2026-12-01", "returnDate": "2026-12-20", "treatmentDate": "2026-12-03"}
BASE = {"originCity": "Jakarta", **DATES}
AGENT_DATES = {"departure_date": "2027-01-01", "return_date": "2027-01-02", "treatment_date": "2027-01-01"}


def request_with(profile, session="s6b1", text="I need a knee replacement in Malaysia"):
    return NextStepRequest(session_id=session, user_input=text, session_state={"user_profile": profile})


def dated_profile(**extra):
    return UserProfile.from_legacy({"user_id": "u", "session_id": "s", **BASE, **extra})


def dates_of(profile):
    t = profile.current_trip
    return (t.departure_date, t.return_date, t.treatment_date)


STORED = ("2026-12-01", "2026-12-20", "2026-12-03")


# ---------------------------------------------------------------------------
# P01-P03: the new-plan request
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("keys", [("departureDate", "returnDate"), ("departure_date", "return_date")])
def test_P01_both_spellings_map_through_the_request(keys):
    raw = {"originCity": "Jakarta", keys[0]: "2026-12-01", keys[1]: "2026-12-20", "treatmentDate": "2026-12-03"}
    assert dates_of(_profile_from_request(request_with(raw))) == STORED


@pytest.mark.parametrize("key", ["departureDate", "departure_date", "returnDate", "return_date"])
@pytest.mark.parametrize("bad", ["12/01/2026", "2026-02-30", "early December", "20261201", 20261201])
def test_P02_a_malformed_trip_date_is_rejected_with_a_clear_message(key, bad):
    with pytest.raises(InvalidProfileInput) as info:
        _profile_from_request(request_with({**BASE, key: bad}))
    message = str(info.value)
    label = "departure date" if key.startswith("departure") else "return date"
    assert str(bad) in message and label in message.lower()
    assert "Profile page" in message and "new plan" in message


def test_P02_a_malformed_date_inside_current_trip_is_rejected_too():
    with pytest.raises(InvalidProfileInput):
        _profile_from_request(request_with({"current_trip": {"return_date": "next week"}}))


def test_P02_api_rejects_a_malformed_trip_date_before_anything_runs(api, agents):
    session = f"s6b1-{uuid.uuid4().hex[:8]}"
    body = {"session_id": session, "user_input": "knee replacement",
            "session_state": {"user_profile": {**BASE, "returnDate": "2026-02-30"}}}
    with TestClient(api) as client:
        with client.stream("POST", "/chat/stream", json=body) as response:
            lines = [l[6:] for l in response.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
        graph = client.app.state.graph_server.graph
        snapshot = client.portal.call(graph.aget_state, {"configurable": {"thread_id": session}})
    events = [EVENTS.validate_python(json.loads(l)) for l in lines]
    assert [e.type for e in events] == ["error"]
    assert "2026-02-30" in events[0].content and "Profile page" in events[0].content
    assert agents.medical.calls == 0 and snapshot.values == {}


@pytest.mark.parametrize("empty", [None, "", "   "])
def test_P03_an_empty_trip_date_is_missing_not_an_error(empty):
    profile = _profile_from_request(request_with({**BASE, "departureDate": empty, "returnDate": empty}))
    assert profile.current_trip.departure_date in (None, "", "   ")   # stored as sent; never defaulted
    result = check_medical_recovery(profile.current_trip, stamp_recovery_provenance(
        MedicalPlanOption(id="p", required_recovery_days=7)))
    assert result.outcome is RecoveryOutcome.INCOMPLETE


def test_P03_dates_are_never_inferred_from_one_another():
    profile = _profile_from_request(request_with({"originCity": "Jakarta", "treatmentDate": "2026-12-03"}))
    assert dates_of(profile) == (None, None, "2026-12-03")


# ---------------------------------------------------------------------------
# P04: stored and restored profiles keep working
# ---------------------------------------------------------------------------

def _free_text_profile():
    trip = TripContext(departure_date="early December", return_date="sometime in January", treatment_date="2026-12-03")
    return UserProfile(user_id="u", session_id="s", current_trip=trip)


def test_P04_a_stored_free_text_date_still_loads_as_a_trip_model():
    from ai_service.src.agentic.graph.checkpointing import make_serializer
    serde = make_serializer()
    back = serde.loads_typed(serde.dumps_typed(_free_text_profile()))
    assert isinstance(back, UserProfile) and isinstance(back.current_trip, TripContext)
    assert back.current_trip.departure_date == "early December"


def test_P04_ordinary_patches_still_apply_to_such_a_profile():
    patched = merge_user_profile(_free_text_profile(),
                                 UserProfilePatch.model_validate({"preferences": {"dietary_needs": ["Halal"]}}))
    assert patched.preferences.dietary_needs == ["Halal"]
    assert patched.current_trip.departure_date == "early December"


def test_P04_the_recovery_check_reports_stored_free_text_as_incomplete():
    plan = stamp_recovery_provenance(MedicalPlanOption(id="p", required_recovery_days=7))
    result = check_medical_recovery(_free_text_profile().current_trip, plan)
    assert result.outcome is RecoveryOutcome.INCOMPLETE
    assert [r.value for r in result.gap_rules] == ["departure_date_invalid", "return_date_invalid"]


# ---------------------------------------------------------------------------
# P05: a paused session never picks up new profile dates
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_P05_new_profile_dates_do_not_reach_a_paused_session(agents):
    app = restored_app()
    config = thread_config("at_logistics")
    before = await app.aget_state(config)
    request = request_with(BASE, session=config["configurable"]["thread_id"], text="I added my dates")
    graph_input = await _prepare_stream_input(SimpleNamespace(graph=app), config, request)
    after = await app.aget_state(config)
    assert graph_input is HOLD
    assert dates_of(after.values["user_profile"]) == ("2026-12-01", None, None)
    assert after.config["configurable"]["checkpoint_id"] == before.config["configurable"]["checkpoint_id"]


# ---------------------------------------------------------------------------
# Patch protection (Q2): agents cannot change any of the three dates
# ---------------------------------------------------------------------------

def test_PP1_trip_patch_has_no_trip_date_fields():
    assert not {"departure_date", "return_date", "treatment_date"} & set(TripPatch.model_fields)
    assert TripPatch(**AGENT_DATES).model_dump(exclude_none=True) == {}


@pytest.mark.parametrize("patch", [
    UserProfilePatch.model_validate({"current_trip": {**AGENT_DATES, "origin_city": "Medan",
                                                      "medical_purpose": "Dental care"}}),
    {"current_trip": {**AGENT_DATES, "origin_city": "Medan", "medical_purpose": "Dental care"}},
], ids=["UserProfilePatch", "structured dict"])
def test_PP2_structured_patches_cannot_change_dates_and_the_rest_still_applies(patch):
    patched = merge_user_profile(dated_profile(), patch)
    assert dates_of(patched) == STORED
    assert patched.current_trip.origin_city == "Jakarta"           # user-entered: never changed by an agent
    assert patched.current_trip.medical_purpose == "Dental care"   # an allowed field still applies


def test_PP3_profile_tool_output_cannot_carry_dates():
    message = ToolMessage(name=PROFILE_TOOL, tool_call_id="c1", content=json.dumps(
        {"current_trip": {**AGENT_DATES, "origin_city": "Medan", "medical_purpose": "Dental care"}}))
    patch = collect_profile_patch([message])
    assert patch.current_trip.model_dump(exclude_none=True) == {"medical_purpose": "Dental care"}
    patched = merge_user_profile(dated_profile(), patch)
    assert dates_of(patched) == STORED
    assert patched.current_trip.origin_city == "Jakarta"


@pytest.mark.parametrize("legacy", [
    dict(AGENT_DATES),
    {"departureDate": "2027-01-01", "returnDate": "2027-01-02", "treatmentDate": "2027-01-01"},
], ids=["snake_case", "camelCase"])
def test_PP4_a_legacy_dict_cannot_change_dates_on_an_existing_profile(legacy):
    patched = merge_user_profile(dated_profile(), {**legacy, "originCity": "Medan",
                                                   "medicalPurpose": "Dental care"})
    assert dates_of(patched) == STORED
    assert patched.current_trip.origin_city == "Jakarta"           # user-entered: never changed by a merge
    assert patched.current_trip.medical_purpose == "Dental care"   # an allowed field still applies


def test_PP5_a_legacy_dict_cannot_fill_in_a_missing_date_either():
    no_dates = UserProfile.from_legacy({"user_id": "u", "session_id": "s", "originCity": "Jakarta"})
    assert dates_of(merge_user_profile(no_dates, dict(AGENT_DATES))) == (None, None, None)


@pytest.mark.parametrize("value", [None, ""])
def test_PP6_a_legacy_dict_cannot_clear_a_date(value):
    patched = merge_user_profile(dated_profile(), {"departure_date": value, "returnDate": value})
    assert dates_of(patched) == STORED


def test_PP7_a_new_profile_built_from_a_legacy_dict_still_takes_its_dates():
    created = merge_user_profile(None, {"user_id": "u", "session_id": "s", **BASE})
    assert dates_of(created) == STORED


def test_PP8_full_profile_replacement_is_the_request_path_and_still_replaces():
    replacement = dated_profile(returnDate="2026-12-27")
    assert merge_user_profile(dated_profile(), replacement).current_trip.return_date == "2026-12-27"


@pytest.mark.asyncio
async def test_PP9_redo_with_extra_text_keeps_the_dates(app, agents):
    text = "I need a knee replacement in Malaysia"
    await run(app, {"messages": [HumanMessage(content=text)], "user_input": text, "user_profile": dated_profile()})
    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)
    await _redo(SimpleNamespace(graph=app), CONFIG, "travel_dept", "a cheaper hotel please")
    profile = (await app.aget_state(CONFIG)).values["user_profile"]
    assert dates_of(profile) == STORED
    assert profile.preferences.immediate_context == "a cheaper hotel please"


@pytest.mark.asyncio
async def test_PP10_no_department_writes_a_full_profile(app, agents):
    """Departments only send UserProfilePatch; a full UserProfile comes only from the request or _redo."""
    from ai_service.src.agentic.graph.subgraphs import logistics_subgraph, medical_subgraph, travel_subgraph
    import inspect
    for module in (medical_subgraph, travel_subgraph, logistics_subgraph):
        source = inspect.getsource(module)
        assert '["user_profile"] = patch' in source and "UserProfile(" not in source


def test_preferences_are_still_patchable():
    patched = merge_user_profile(dated_profile(), UserProfilePatch(preferences={"dietary_needs": ["Halal"]}))
    assert patched.preferences.dietary_needs == ["Halal"] and dates_of(patched) == STORED
    assert isinstance(patched.preferences, UserPreferences)
