# ai_service/test/agentic/test_s6b2b_verifier_input.py
"""S6-B2-B / S6-B2-C: the travel verifier's input is JSON-safe and minimal.

- Models are dumped in JSON mode (datetimes become ISO 8601 strings); the verifier
  encodes its input strictly, so anything else fails explicitly before a model call.
- The profile part is an allowlist: only the fields the B2-A checks use. Missing
  values stay null. No medical-plan data and no medical recovery authority is passed.
- Cost and budget values are passed as stored (currency included), never derived.
The model boundary is a deterministic fake: no Gemini/Groq call is possible.
"""
import json
import math
from datetime import datetime, timezone

import pytest

from ai_service.src.agentic.agents import verification_agent as va
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.subgraphs.travel_subgraph import (
    _VERIFIER_PREFERENCE_FIELDS, _VERIFIER_TRIP_FIELDS, _prepare_verification_data, _run_verify_travel, _safe_dump)
from ai_service.src.agentic.models.common import DataProvenance, Money
from ai_service.src.agentic.models.medical_recovery import RecoveryOutcome
from ai_service.src.agentic.models.profile import TripContext, UserPreferences, UserProfile
from ai_service.src.agentic.models.travel import AccommodationOption, FlightOptionSummary, FlightSegmentSummary
from ai_service.src.agentic.models.verification import (
    ModelVerdict, ReasonCategory, VerificationDecision, VerificationOutput, is_pass_for)

from p01_support import attested_plan, dated_travel_state

D = VerificationDecision
STAMP = datetime(2026, 11, 12, 9, 30, tzinfo=timezone.utc)


def flight_with_provenance(**over):
    return FlightOptionSummary(
        id="fl-1", total_cost=Money(amount=250, currency="MYR"), duration="3h", airline_names="AirAsia",
        segments=[FlightSegmentSummary(departure_iata="CGK", arrival_iata="KUL", departure_time="2026-12-01T08:00",
                                       arrival_time="2026-12-01T11:00", duration="3h", carrier_code="AK", number="381")],
        provenance=DataProvenance(source="search_flights_tool", timestamp=STAMP, is_mock_data=False), **over)


def hotel_with_provenance(**over):
    return AccommodationOption(
        id="h-1", name="Bukit Bintang Suites", location="Bukit Bintang", country="Malaysia", city="Kuala Lumpur",
        cost_per_night=Money(amount=60), accessibility_features=["step-free entrance"],
        provenance=DataProvenance(source="travel_planner", timestamp=STAMP), **over)


def full_profile(**trip_over):
    """A profile carrying everything a real one can hold, including what must not be sent."""
    trip = dict(origin_city="Jakarta", destination_country="Malaysia", medical_destination_city="Kuala Lumpur",
                departure_date="2026-12-01", return_date="2026-12-20", treatment_date="2026-12-03",
                estimated_budget=5000, num_guests=2, medical_purpose="Knee replacement", treatment_urgency="soon")
    trip.update(trip_over)
    return UserProfile(
        user_id="user-secret-id", session_id="session-secret-id", name="Alya Example", nationality="Indonesian",
        age=58, medical_history=["Asthma", "Hypertension"], past_trips=[{"city": "Penang", "when": "2025"}],
        planner_feedback="prefers quiet hotels",
        preferences=UserPreferences(accessibility_needs=["wheelchair"], preferred_airlines=["AirAsia"],
                                    dietary_needs=["Halal"], medical_allergies=["Penicillin"],
                                    immediate_context="my daughter's phone is 012-3456789"),
        current_trip=TripContext(**trip))


class FakeModelAgent:
    """Stands in for the compiled create_agent graph: records inputs, returns or raises."""

    def __init__(self):
        self.calls = []
        self.output = VerificationOutput(verdict=ModelVerdict(decision=D.PASS, feedback="ok"))
        self.error = None

    async def ainvoke(self, payload):
        self.calls.append(payload)
        if self.error is not None:
            raise self.error
        return {"structured_response": self.output}


@pytest.fixture
def boundary(monkeypatch):
    """The real VerificationAgent with its model factory and create_agent faked."""
    built = {}
    model = object()
    monkeypatch.setattr(va, "get_model", lambda role, config: model)

    def fake_create_agent(**kwargs):
        agent = FakeModelAgent()
        built[kwargs["system_prompt"].rsplit("\n\n", 1)[-1].split(":", 1)[0]] = (agent, kwargs)
        return agent

    monkeypatch.setattr(va, "create_agent", fake_create_agent)
    verifier = va.VerificationAgent(AppConfig.from_env())
    agent, kwargs = built["Travel verification"]
    return verifier, agent, kwargs, model


def sent(agent):
    """(User Profile, Plan Data) exactly as the model would have received them."""
    [call] = agent.calls
    [message] = call["messages"]
    text = message["content"]
    assert text.startswith("Verify the following plan.\n\nUser Profile:\n")
    profile_text, plan_text = text.split("User Profile:\n", 1)[1].split("\n\nPlan Data:\n", 1)
    return json.loads(profile_text), json.loads(plan_text), text


# ---------------------------------------------------------------------------
# Serialization (S)
# ---------------------------------------------------------------------------

def test_S1_a_flight_with_a_datetime_provenance_dumps_to_iso_text():
    dumped = _safe_dump(flight_with_provenance())
    assert dumped["provenance"]["timestamp"] == "2026-11-12T09:30:00Z"
    assert dumped == flight_with_provenance().model_dump(mode="json")
    json.dumps(dumped, allow_nan=False)                                    # encodes


def test_S2_nested_models_lists_dicts_and_nulls_keep_their_values():
    flight, hotel = _safe_dump(flight_with_provenance()), _safe_dump(hotel_with_provenance())
    assert flight["total_cost"] == {"amount": 250.0, "currency": "MYR"}
    assert flight["segments"][0]["departure_iata"] == "CGK" and flight["segments"][0]["arrival_iata"] == "KUL"
    assert flight["notes"] is None and flight["layovers_description"] is None
    assert hotel["cost_per_night"] == {"amount": 60.0, "currency": "USD"}
    assert hotel["total_cost_estimate"] is None                          # not derived from cost_per_night
    assert hotel["accessibility_features"] == ["step-free entrance"]
    assert hotel["provenance"]["timestamp"] == "2026-11-12T09:30:00Z"


def test_S3_json_round_trip_loses_nothing():
    for model in (flight_with_provenance(), hotel_with_provenance()):
        dumped = _safe_dump(model)
        assert json.loads(json.dumps(dumped, allow_nan=False)) == dumped
        assert type(model).model_validate(json.loads(json.dumps(dumped))) == model       # same model back


def test_S4_non_model_values_are_returned_unchanged():
    data = {"a": 1}
    assert _safe_dump(data) is data
    assert _safe_dump(None) is None and _safe_dump("x") == "x"


@pytest.mark.parametrize("bad,why", [
    ({"when": datetime(2026, 1, 1)}, "datetime"),
    ({"value": float("nan")}, "nan"),
    ({"value": math.inf}, "inf"),
    ({"thing": object()}, "object"),
])
@pytest.mark.asyncio
async def test_S5_unsupported_values_fail_explicitly_before_any_model_call(boundary, bad, why):
    verifier, agent, _, _ = boundary
    with pytest.raises(TypeError) as info:
        await verifier.verify_plan(user_profile={}, plan_data={"flight": bad, "hotel": {}}, scope="travel")
    assert "Verifier input 'Plan Data' for scope=travel is not JSON-serializable" in str(info.value)
    assert agent.calls == []
    with pytest.raises(TypeError, match="'User Profile'"):
        await verifier.verify_plan(user_profile=bad, plan_data={}, scope="travel")


# ---------------------------------------------------------------------------
# Verifier input construction (P)
# ---------------------------------------------------------------------------

def _state(profile=None, flight=None, hotel=None, plan=None):
    state = {"user_profile": profile if profile is not None else full_profile(),
             "final_selected_flight": flight or flight_with_provenance(),
             "final_selected_accommodation": hotel or hotel_with_provenance()}
    state["final_selected_medical_plan"] = plan or attested_plan()
    return state


def test_P1_the_profile_part_is_exactly_the_allowlist():
    _, profile = _prepare_verification_data(_state())
    assert profile == {
        # destination_country and medical_destination_city are not sent (untrusted legacy/agent
        # fields, owner decision 2026-11-12).
        "current_trip": {"origin_city": "Jakarta", "departure_date": "2026-12-01", "estimated_budget": 5000},
        "preferences": {"accessibility_needs": ["wheelchair"], "preferred_airlines": ["AirAsia"]},
    }
    assert tuple(profile["current_trip"]) == _VERIFIER_TRIP_FIELDS
    assert tuple(profile["preferences"]) == _VERIFIER_PREFERENCE_FIELDS


def test_P2_identity_medical_and_recovery_data_never_reach_the_verifier():
    plan, profile = _prepare_verification_data(_state())
    text = json.dumps([plan, profile])
    for secret in ("user-secret-id", "session-secret-id", "Alya Example", "Indonesian", "58", "Asthma",
                   "Hypertension", "Penang", "prefers quiet hotels", "012-3456789", "Halal", "Penicillin",
                   "2026-12-20", "2026-12-03", "Knee replacement", "soon"):
        assert secret not in text, secret
    profile_text = json.dumps(profile)          # the hotel legitimately has its own "name"
    for key in ("user_id", "session_id", "name", "nationality", "age", "medical_history", "past_trips",
                "planner_feedback", "immediate_context", "treatment_date", "return_date", "num_guests",
                "travel_class_preference", "preferred_hotel_tier", "dietary_needs", "medical_allergies"):
        assert f'"{key}"' not in profile_text, key
    for key in ("treatment_date", "return_date", "medical_history", "user_id", "nationality"):
        assert f'"{key}"' not in text, key


def test_P3_no_medical_plan_or_recovery_authority_is_passed():
    plan, profile = _prepare_verification_data(_state())
    text = json.dumps([plan, profile])
    assert set(plan) == {"flight", "hotel"}
    for key in ("required_recovery_days", "recovery_days_attested", "medical_recovery", "treatment_name",
                "clinic_name", "clinic_location", "final_selected_medical_plan"):
        assert key not in text, key
    assert "KL Ortho Centre" not in text                                  # the plan's clinic name


def test_P4_missing_values_stay_null_and_are_never_inferred():
    profile = full_profile(destination_country=None, medical_destination_city=None, origin_city=None,
                           estimated_budget=None)
    _, sent_profile = _prepare_verification_data(_state(profile=profile))
    trip = sent_profile["current_trip"]
    assert trip == {"origin_city": None, "departure_date": "2026-12-01", "estimated_budget": None}
    # Not filled from the selected hotel (Kuala Lumpur, Malaysia) or the plan's clinic location.
    assert "Kuala Lumpur" not in json.dumps(sent_profile) and "Malaysia" not in json.dumps(sent_profile)


def test_P5_defaulted_preferences_are_not_shown_as_stated_needs():
    profile = UserProfile(user_id="u", session_id="s", current_trip=TripContext(departure_date="2026-12-01"))
    _, sent_profile = _prepare_verification_data(_state(profile=profile))
    assert sent_profile["preferences"] == {"accessibility_needs": [], "preferred_airlines": []}
    assert "Economy" not in json.dumps(sent_profile) and "Standard" not in json.dumps(sent_profile)


def test_P6_no_profile_or_a_restored_dict_profile_gives_the_same_shape():
    _, none_profile = _prepare_verification_data(_state(profile=UserProfile(user_id="u", session_id="s")))
    assert none_profile == {"current_trip": dict.fromkeys(_VERIFIER_TRIP_FIELDS),
                            "preferences": {"accessibility_needs": [], "preferred_airlines": []}}
    restored = UserProfile.model_construct(**{**full_profile().model_dump(),
                                              "current_trip": full_profile().current_trip.model_dump(),
                                              "preferences": full_profile().preferences.model_dump()})
    _, from_restored = _prepare_verification_data(_state(profile=restored))
    _, from_model = _prepare_verification_data(_state())
    assert from_restored == from_model


def test_P7_costs_and_budget_keep_their_stored_values_and_currencies():
    profile = full_profile(estimated_budget={"amount": 9000, "currency": "MYR"})
    plan, sent_profile = _prepare_verification_data(_state(profile=profile))
    assert sent_profile["current_trip"]["estimated_budget"] == {"amount": 9000, "currency": "MYR"}
    assert plan["flight"]["total_cost"] == {"amount": 250.0, "currency": "MYR"}       # as stored
    assert plan["hotel"]["total_cost_estimate"] is None                               # never computed
    plain = full_profile(estimated_budget="5000")
    assert _prepare_verification_data(_state(profile=plain))[1]["current_trip"]["estimated_budget"] == "5000"


def test_P8_the_payload_covers_every_profile_field_the_prompt_checks_use():
    prompt = va.VerificationAgent.__new__(va.VerificationAgent)
    prompt.config = AppConfig.from_env()
    text = prompt._load_base_prompt()
    checks = text.split("\nCHECKS\n", 1)[1].split("\nOUTPUT\n", 1)[0]
    import re
    used = set(re.findall(r"current_trip\.([a-z_]+)", checks))
    # The prompt names both destination fields, but neither is supplied (owner decision
    # 2026-11-12): without them the location check is an evidence gap (B2-A semantics unchanged).
    assert used - set(_VERIFIER_TRIP_FIELDS) == {"destination_country", "medical_destination_city"}
    assert "accessibility_needs" in checks and "accessibility_needs" in _VERIFIER_PREFERENCE_FIELDS
    assert '"User Profile"' in text and '"Plan Data"' in text and '"flight"' in text and '"hotel"' in text


# ---------------------------------------------------------------------------
# Verifier integration through the real VerificationAgent (I)
# ---------------------------------------------------------------------------

def _dated_state_with_provenance():
    state = dated_travel_state()
    state["final_selected_flight"] = flight_with_provenance()
    state["final_selected_accommodation"] = hotel_with_provenance()
    return state


@pytest.mark.asyncio
async def test_I1_the_real_path_completes_and_the_model_gets_the_minimal_json_payload(boundary):
    verifier, agent, _, _ = boundary
    state = _dated_state_with_provenance()
    command = await _run_verify_travel(state, verifier)
    verdict = command.update["travel_verification"]
    profile, plan, text = sent(agent)
    assert set(profile) == {"current_trip", "preferences"} and set(plan) == {"flight", "hotel"}
    assert plan["flight"]["provenance"]["timestamp"] == "2026-11-12T09:30:00Z"
    assert plan["flight"]["id"] == "fl-1" and plan["hotel"]["id"] == "h-1"
    for key in ("treatment_date", "return_date", "required_recovery_days", "recovery_days_attested",
                "medical_recovery", "user_id", "nationality"):
        assert f'"{key}"' not in text
    # The model's PASS still goes through the unchanged acceptance and recovery gate.
    assert verdict.accepted_decision is D.PASS and verdict.medical_recovery.outcome is RecoveryOutcome.PASS
    assert is_pass_for(verdict, state["final_selected_flight"], state["final_selected_accommodation"])


def test_I2_the_travel_agent_uses_the_b2a_prompt_and_the_verification_output_schema(boundary):
    verifier, _, kwargs, model = boundary
    assert kwargs["response_format"].schema is VerificationOutput
    assert kwargs["model"] is model and kwargs["tools"] == []
    assert kwargs["system_prompt"] == f"{verifier.base_template}\n\n{verifier._scope_rules('travel')}"
    assert "MEDICAL RECOVERY IS NOT YOUR CHECK" in kwargs["system_prompt"]


@pytest.mark.asyncio
async def test_I3_a_model_error_stays_fail_closed_and_keeps_the_recovery_result(boundary):
    verifier, agent, _, _ = boundary
    agent.error = RuntimeError("provider down")
    verdict = (await _run_verify_travel(_dated_state_with_provenance(), verifier)).update["travel_verification"]
    assert len(agent.calls) == 1
    assert (verdict.decision, verdict.reason_category) == (D.INCOMPLETE, ReasonCategory.VERIFIER_EXCEPTION)
    assert verdict.medical_recovery.outcome is RecoveryOutcome.PASS


@pytest.mark.asyncio
async def test_I4_unserializable_input_is_fail_closed_and_never_reaches_the_model(boundary):
    verifier, agent, _, _ = boundary
    state = _dated_state_with_provenance()
    state["final_selected_accommodation"] = {"id": "h-1", "checked": datetime(2026, 1, 1)}   # raw dict, not a model
    verdict = (await _run_verify_travel(state, verifier)).update["travel_verification"]
    assert agent.calls == []
    assert (verdict.decision, verdict.reason_category) == (D.INCOMPLETE, ReasonCategory.VERIFIER_EXCEPTION)
    assert verdict.feedback == "the check did not finish (TypeError)"


@pytest.mark.parametrize("treatment,outcome", [(None, D.INCOMPLETE), ("2026-12-20", D.BLOCK)])
@pytest.mark.asyncio
async def test_I5_a_failing_recovery_check_still_never_calls_the_real_verifier(boundary, treatment, outcome):
    from test_graph_flow import dated_profile
    verifier, agent, _, _ = boundary
    state = _dated_state_with_provenance()
    state["user_profile"] = dated_profile(treatmentDate=treatment)
    verdict = (await _run_verify_travel(state, verifier)).update["travel_verification"]
    assert agent.calls == [] and verdict.decision is outcome


@pytest.mark.asyncio
async def test_I6_a_model_block_or_revise_is_still_decided_by_accept_verdict(boundary):
    verifier, agent, _, _ = boundary
    agent.output = VerificationOutput(verdict=ModelVerdict(decision=D.REVISE, feedback="hotel too far"))
    verdict = (await _run_verify_travel(_dated_state_with_provenance(), verifier)).update["travel_verification"]
    assert (verdict.decision, verdict.reason_category) == (D.REVISE, ReasonCategory.MODEL_REVISE)
    assert not is_pass_for(verdict, flight_with_provenance(), hotel_with_provenance())


# ---------------------------------------------------------------------------
# S6 (owner review 2026-11-12): end-to-end through the real _safe_dump and the real
# verifier encoding boundary. Nothing is mocked except the model boundary.
# ---------------------------------------------------------------------------

def _only_json_types(value, path="$"):
    """Fail on anything json.dumps would not produce from text (datetime, model, set, NaN...)."""
    if isinstance(value, dict):
        for key, item in value.items():
            assert isinstance(key, str), f"{path}: key {key!r}"
            _only_json_types(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _only_json_types(item, f"{path}[{index}]")
    else:
        assert value is None or type(value) in (str, int, float, bool), f"{path}: {type(value).__name__}"
        if type(value) is float:
            assert math.isfinite(value), path


@pytest.mark.asyncio
async def test_S6_real_dump_of_nested_datetimes_passes_the_real_encoding_boundary(boundary):
    import inspect
    from ai_service.src.agentic.graph.subgraphs import travel_subgraph
    assert _safe_dump is travel_subgraph._safe_dump                      # the production function, not a stub
    assert 'model_dump(mode="json")' in inspect.getsource(travel_subgraph._safe_dump)

    flight, hotel = flight_with_provenance(), hotel_with_provenance()
    assert isinstance(flight.provenance.timestamp, datetime)            # a real datetime goes in
    flight_out, hotel_out = _safe_dump(flight), _safe_dump(hotel)

    # 1-4: ISO 8601 strings, nested models are plain dicts, nothing non-JSON remains.
    for out in (flight_out, hotel_out):
        stamp = out["provenance"]["timestamp"]
        assert isinstance(stamp, str) and datetime.fromisoformat(stamp) == STAMP
        assert isinstance(out["provenance"], dict)
        _only_json_types(out)
    assert isinstance(flight_out["segments"][0], dict) and isinstance(flight_out["total_cost"], dict)

    # 5: the real VerificationAgent encodes it; 6: only the faked model boundary is reached.
    verifier, agent, kwargs, model = boundary
    result = await verifier.verify_plan(user_profile={"current_trip": {"departure_date": "2026-12-01"}},
                                        plan_data={"flight": flight_out, "hotel": hotel_out}, scope="travel")
    assert isinstance(result, VerificationOutput)
    assert kwargs["model"] is model and len(agent.calls) == 1            # no live Gemini/Groq client exists
    _, plan, _ = sent(agent)
    assert plan["flight"]["provenance"]["timestamp"] == "2026-11-12T09:30:00Z"
    assert plan["hotel"]["provenance"]["timestamp"] == "2026-11-12T09:30:00Z"
    assert plan == {"flight": flight_out, "hotel": hotel_out}


@pytest.mark.asyncio
async def test_S6b_a_python_mode_dump_would_be_rejected_by_the_same_boundary(boundary):
    """Negative control: without JSON mode the datetime survives and the boundary refuses it."""
    verifier, agent, _, _ = boundary
    python_mode = flight_with_provenance().model_dump()
    assert isinstance(python_mode["provenance"]["timestamp"], datetime)
    with pytest.raises(TypeError, match="Verifier input 'Plan Data' for scope=travel is not JSON-serializable"):
        await verifier.verify_plan(user_profile={}, plan_data={"flight": python_mode, "hotel": {}}, scope="travel")
    assert agent.calls == []


# ---------------------------------------------------------------------------
# D: destination provenance (owner decision 2026-11-12). Neither destination_country nor
# medical_destination_city has a validated, user-confirmed path (no UI input, no validator;
# legacy keys and TripPatch only), so neither ever reaches the verifier, and nothing infers
# a destination from other data.
# ---------------------------------------------------------------------------

from ai_service.main import _profile_from_request                                   # noqa: E402
from ai_service.src.agentic.graph.state import merge_user_profile                    # noqa: E402
from ai_service.src.agentic.graph.subgraphs.tool_outputs import PROFILE_TOOL, collect_profile_patch  # noqa: E402
from ai_service.src.agentic.models import NextStepRequest                            # noqa: E402
from ai_service.src.agentic.models.profile import UserProfilePatch                   # noqa: E402
from langchain_core.messages import ToolMessage                                      # noqa: E402

LEGACY = {"originCity": "Jakarta", "departureDate": "2026-12-01", "returnDate": "2026-12-20",
          "treatmentDate": "2026-12-03", "estimatedBudget": 5000}
DESTINATION_FIELDS = ("destination_country", "medical_destination_city")
LEGACY_KEYS = {"medical_destination_city": "medicalDestinationCity", "destination_country": "destinationCountry"}


def _sent_profile(profile):
    return _prepare_verification_data(_state(profile=profile))[1]


def _request_profile(**legacy):
    return _profile_from_request(NextStepRequest(session_id="s", user_input="x",
                                                 session_state={"user_profile": {**LEGACY, **legacy}}))


def _assert_no_destination(sent_profile, *values):
    for field in DESTINATION_FIELDS:
        assert field not in sent_profile["current_trip"], field
    text = json.dumps(sent_profile)
    for value in values:
        assert value not in text, value


@pytest.mark.parametrize("key,field,value", [
    ("medicalDestinationCity", "medical_destination_city", "Penang"),
    ("destinationCountry", "destination_country", "Thailand"),
])
def test_D1_a_legacy_destination_never_reaches_the_verifier(key, field, value):
    profile = _request_profile(**{key: value})                              # stored legacy Firestore key
    assert getattr(profile.current_trip, field) == value                   # it is in the profile...
    _assert_no_destination(_sent_profile(profile), value)                  # ...but not verifier evidence


@pytest.mark.parametrize("patch", [
    lambda trip: UserProfilePatch.model_validate({"current_trip": trip}),
    lambda trip: {"current_trip": trip},
    lambda trip: collect_profile_patch([ToolMessage(name=PROFILE_TOOL, tool_call_id="c1",
                                                    content=json.dumps({"current_trip": trip}))]),
    lambda trip: {LEGACY_KEYS[key]: value for key, value in trip.items()},          # legacy-dict merge
], ids=["TripPatch", "structured dict", "profile tool output", "legacy dict"])
def test_D2_an_agent_or_legacy_patch_cannot_reintroduce_either_destination(patch):
    trip = {"medical_destination_city": "Penang", "destination_country": "Thailand"}
    patched = merge_user_profile(_request_profile(), patch(trip))
    # Since the User Intent Sovereignty lock (owner principle 2026-11-14) the patch
    # path no longer writes them at all; before it, it wrote them and only this
    # verifier filter kept them out.
    assert (patched.current_trip.medical_destination_city,
            patched.current_trip.destination_country) == (None, None)
    _assert_no_destination(_sent_profile(patched), "Penang", "Thailand")


@pytest.mark.parametrize("legacy", [
    {"medicalDestinationCity": "Kuala Lumpur", "destinationCountry": "Malaysia"},
    {"medicalPurpose": "Knee replacement in Malaysia"},                     # free text
    {},
])
def test_D3_no_destination_is_ever_inferred(legacy):
    # Not from the stored fields, free text, the selected hotel (Kuala Lumpur, Malaysia) or the
    # plan's clinic (KL Ortho Centre, Kuala Lumpur).
    _assert_no_destination(_sent_profile(_request_profile(**legacy)), "Malaysia", "Kuala Lumpur", "KL Ortho Centre")


def test_D4_the_verifier_profile_holds_only_the_three_trip_fields():
    sent_profile = _sent_profile(_request_profile(medicalDestinationCity="Penang", destinationCountry="Thailand"))
    assert sent_profile["current_trip"] == {"origin_city": "Jakarta", "departure_date": "2026-12-01",
                                            "estimated_budget": 5000}


def test_D5_missing_trusted_destination_stays_an_evidence_gap():
    _assert_no_destination(_sent_profile(_request_profile(medicalDestinationCity="Penang",
                                                          destinationCountry="Thailand")))
    # The accepted B2-A rule that turns this into an evidence gap is unchanged.
    stub = va.VerificationAgent.__new__(va.VerificationAgent)
    stub.config = AppConfig.from_env()
    prompt = stub._load_base_prompt()
    assert ("1. Location (required). The trip destination must be stated in the profile: "
            "current_trip.destination_country or current_trip.medical_destination_city.") in prompt
    assert ("If the destination is not stated, or the match cannot be established from the data, "
            "record an evidence gap.") in prompt
    assert "Do not guess or infer where the hospital is." in prompt
    assert "Never use `pass` while any evidence gap remains." in prompt


@pytest.mark.asyncio
async def test_D6_the_real_verifier_payload_carries_no_destination(boundary):
    verifier, agent, _, _ = boundary
    state = dated_travel_state()
    # IC-2 (2026-12-02): a Kuala Lumpur hotel for a Penang destination is now rejected deterministically,
    # before the verifier is asked (it used to reach the verifier, which this test then inspected).
    state["user_profile"] = _request_profile(medicalDestinationCity="Penang", destinationCountry="Thailand")
    command = await _run_verify_travel(state, verifier)
    assert agent.calls == []
    assert command.update["travel_verification"].violations[0].rule == "hotel_city_mismatch"
    # The payload property itself, with a destination outside the reviewed place table (unresolved, so the
    # verifier is asked): the destination still never reaches the verifier.
    state["user_profile"] = _request_profile(medicalDestinationCity="Langkawi", destinationCountry="Thailand")
    await _run_verify_travel(state, verifier)
    profile, plan, text = sent(agent)
    _assert_no_destination(profile, "Langkawi", "Thailand")
    assert "Langkawi" not in text and "Thailand" not in text
    # The selected hotel's own location stays in the plan data, as before.
    assert (plan["hotel"]["city"], plan["hotel"]["country"]) == ("Kuala Lumpur", "Malaysia")
