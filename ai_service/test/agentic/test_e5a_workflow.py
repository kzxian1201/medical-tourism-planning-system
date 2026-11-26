# ai_service/test/agentic/test_e5a_workflow.py
"""E-5A: offline workflow integration / contract validation (demo mode).

The shared synthetic scenario (ai_service/src/agentic/demo/scenario.py) runs
through the real FastAPI app: the /chat/stream endpoint, the real graph and
its pauses, the real selection and resume logic, the deterministic recovery
check (Strict A), the E-2 budget and the E-4 catalogue stamp. Only the four
model calls are scripted (GOCARE_DEMO_MODE=1); checkpoints are in memory with
POSTGRES_URI="" set explicitly (OD-4).

This is NOT a browser test, NOT Firebase persistence validation and NOT a
deployed or production validation. Profile storage in Firebase, the browser
UI and real model output are untested here.

Every test runs with outbound network blocked (`no_network`): a connection or
name lookup to anything other than loopback is refused and recorded, and each
test asserts that nothing was recorded. Every test also traps the real model
paths (`real_model_paths`): building a model or a model-backed agent fails.
"""
import json
import re
import socket
import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from ai_service.src.agentic.agents import (medical_planning_agent, travel_arrangement_agent,
                                           travel_logistics_agent, verification_agent)
from ai_service.src.agentic.demo import scenario
from ai_service.src.agentic.demo.scripted_agents import invocations
from ai_service.src.agentic.models.api import StreamEvent
from ai_service.src.agentic.models.medical import CatalogueMatch
from ai_service.src.agentic.models.medical_recovery import RecoveryOutcome, RecoveryRule
from ai_service.src.agentic.models.proposal import FinalProposal
from ai_service.src.agentic.models.verification import VerificationDecision

EVENTS = TypeAdapter(StreamEvent)
FULL_RUN = {"medical": 1, "travel": 1, "verifier:travel": 1, "logistics": 1}

# ---------------------------------------------------------------------------
# Guards: no network, no real model path
# ---------------------------------------------------------------------------

LOOPBACK = {"localhost", "127.0.0.1", "::1"}


class NetworkBlocked(OSError):
    """An outbound connection or name lookup the demo workflow must never make."""


def _loopback(host) -> bool:
    return host is None or str(host) in LOOPBACK or str(host).startswith("127.")


@pytest.fixture
def no_network(monkeypatch):
    """Refuse and record every non-loopback name lookup and connection.

    Loopback stays open: the test client's event loop uses a local socket pair
    on Windows. Everything else (DNS for any host, TCP to any address) raises
    NetworkBlocked before anything leaves the machine.
    """
    attempts = []
    real_getaddrinfo = socket.getaddrinfo
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def getaddrinfo(host, *args, **kwargs):
        if not _loopback(host):
            attempts.append(("lookup", host))
            raise NetworkBlocked(f"name lookup blocked in demo-mode test: {host}")
        return real_getaddrinfo(host, *args, **kwargs)

    def check(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            host = address[0] if isinstance(address, tuple) else address
            if not _loopback(host):
                attempts.append(("connect", host))
                raise NetworkBlocked(f"outbound connection blocked in demo-mode test: {address}")

    def connect(self, address):
        check(self, address)
        return real_connect(self, address)

    def connect_ex(self, address):
        check(self, address)
        return real_connect_ex(self, address)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    return attempts


@pytest.fixture
def real_model_paths(monkeypatch):
    """Make the real model paths of all four call sites fail, and record any use."""
    used = []

    def trap(name):
        def refuse(*args, **kwargs):
            used.append(name)
            raise AssertionError(f"real model path used in demo mode: {name}")
        return refuse

    for module in (medical_planning_agent, travel_arrangement_agent, travel_logistics_agent, verification_agent):
        short = module.__name__.rsplit(".", 1)[-1]
        monkeypatch.setattr(module, "get_model", trap(f"{short}.get_model"))
        monkeypatch.setattr(module, "create_agent", trap(f"{short}.create_agent"))
    return used


@pytest.fixture
def demo_env(monkeypatch):
    monkeypatch.setenv("GOCARE_DEMO_MODE", "1")
    monkeypatch.setenv("POSTGRES_URI", "")                       # OD-4: in-memory, set explicitly
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    monkeypatch.setenv("GOCARE_ENV", "dev")
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "demo-not-used")        # a placeholder; no real key is ever usable
    invocations.clear()
    yield
    invocations.clear()


@pytest.fixture
def api(demo_env, no_network, real_model_paths):
    from ai_service.main import app
    return app


@pytest.fixture
def guards(no_network, real_model_paths):
    """Both guard records, checked by every workflow test."""
    return no_network, real_model_paths


def assert_isolated(guards):
    network, models = guards
    assert network == [], f"outbound network attempted: {network}"
    assert models == [], f"real model path used: {models}"


# ---------------------------------------------------------------------------
# Driving the API
# ---------------------------------------------------------------------------

def send(client, session, text, profile=None):
    """One /chat/stream request; returns the raw SSE events (dicts)."""
    body = {"session_id": session, "user_input": text,
            "session_state": {"user_profile": scenario.DEMO_PROFILE if profile is None else profile}}
    with client.stream("POST", "/chat/stream", json=body) as response:
        assert response.status_code == 200
        lines = [l[6:] for l in response.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
    events = [json.loads(l) for l in lines]
    for event in events:
        EVENTS.validate_python(event)                             # every event fits the API contract
    return events


def choose(client, session, selected_id, profile=None):
    return send(client, session, json.dumps({"type": "select", "selected_id": selected_id}), profile)


def state_of(client, session):
    graph = client.app.state.graph_server.graph
    return client.portal.call(graph.aget_state, {"configurable": {"thread_id": session}})


def new_session():
    return f"e5a-{uuid.uuid4().hex[:8]}"


def card_ids(event):
    return [o.get("id") for o in event["data"]["output"]]


def run_journey(client, session, *, medical="demo-med-1", travel=("demo-htl-1",), logistics="demo-diet-1",
                profile=None):
    """The demo journey through every pause. Returns the closing event of each step."""
    steps = {"medical_cards": send(client, session, scenario.DEMO_REQUEST, profile)[-1]}
    steps["travel_cards"] = choose(client, session, medical, profile)[-1]
    closing = steps["travel_cards"]
    for pick in travel:
        closing = choose(client, session, pick, profile)[-1]
    steps["logistics_cards"] = closing
    steps["result"] = choose(client, session, logistics, profile)[-1]
    return steps


_CLAIM = re.compile(r"\b(booked|confirmed|reserved|guaranteed|available now)\b", re.I)


def unnegated_claims(value):
    """Booking/confirmation words in any string of `value` that are not negated ("not booked")."""
    found = []

    def walk(v):
        if isinstance(v, dict):
            for item in v.values():
                walk(item)
        elif isinstance(v, list):
            for item in v:
                walk(item)
        elif isinstance(v, str):
            for m in _CLAIM.finditer(v):
                before = v[max(0, m.start() - 4):m.start()].lower()
                if not before.endswith(("not ", "no ")):
                    found.append(v)
    walk(value)
    return found


def component(proposal, category):
    return next(c for c in proposal["financial_summary"]["components"] if c["category"] == category)


# ---------------------------------------------------------------------------
# 0. The guards themselves work
# ---------------------------------------------------------------------------

def test_the_network_guard_refuses_outbound_connections_and_lookups(no_network):
    with pytest.raises(NetworkBlocked):
        socket.getaddrinfo("generativelanguage.googleapis.com", 443)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(NetworkBlocked):
            sock.connect(("203.0.113.10", 443))                   # TEST-NET-3: never routed
    finally:
        sock.close()
    assert no_network == [("lookup", "generativelanguage.googleapis.com"), ("connect", "203.0.113.10")]


# ---------------------------------------------------------------------------
# 1-10. The full demo journey (Strict A PASS)
# ---------------------------------------------------------------------------

def test_full_demo_journey_through_the_api(api, guards):
    session = new_session()
    with TestClient(api) as client:
        steps = run_journey(client, session)
        snapshot = state_of(client, session)

    # Every pause is a real graph interrupt; the run ends with a result.
    assert steps["medical_cards"]["type"] == "interrupt"
    assert steps["medical_cards"]["data"]["planning_type"] == "medical_plans"
    assert card_ids(steps["medical_cards"]) == ["demo-med-1", "demo-med-2"]
    assert steps["travel_cards"]["data"]["planning_type"] == "travel_arrangements"
    assert card_ids(steps["travel_cards"]) == ["demo-fl-1", "demo-fl-2", "demo-htl-1", "demo-htl-2"]
    assert steps["logistics_cards"]["data"]["planning_type"] == "travel_logistics"
    assert card_ids(steps["logistics_cards"]) == ["demo-svc-1", "demo-diet-1"]
    assert steps["result"]["type"] == "result"

    # The four scripted agents each ran once; no real model path, no network.
    assert dict(invocations) == FULL_RUN
    assert_isolated(guards)

    # Synthetic data is labelled on every card the user sees.
    for step in ("medical_cards", "travel_cards"):
        for card in steps[step]["data"]["output"]:
            assert card["provenance"]["is_mock_data"] is True, card["id"]
            assert "(synthetic)" in (card.get("clinic_name") or card.get("airline_names") or card.get("name"))

    # Scripted output went through the subgraphs' own parsing and system stamps.
    options = snapshot.values["medical_plan_options"]
    assert [o.recovery_days_attested for o in options] == [True, True]       # S6-B1 stamp
    assert all(o.catalogue_match == CatalogueMatch() for o in options)        # E-4 stamp: fictional, no KB match
    assert snapshot.values["currency_evidence"]                               # E-2.1 records

    proposal = steps["result"]["data"]
    assert proposal["status"] == "plan_finalized"
    assert proposal["medical_plan"]["selected_plan"]["id"] == "demo-med-1"
    assert proposal["flights"]["selected_flight"]["id"] == "demo-fl-1"
    assert proposal["accommodation"]["selected_accommodation"]["id"] == "demo-htl-1"


def test_final_proposal_is_consistent_saved_and_reloaded(api, guards):
    session = new_session()
    with TestClient(api) as client:
        steps = run_journey(client, session)
        snapshot = state_of(client, session)
    proposal = steps["result"]["data"]
    selected = proposal["medical_plan"]["selected_plan"]

    # The selected plan is exactly the card the user picked.
    card = next(c for c in steps["medical_cards"]["data"]["output"] if c["id"] == "demo-med-1")
    assert selected == card
    # Recovery, medical and budget agree on the plan and the dates.
    recovery = proposal["medical_recovery"]
    assert recovery["medical_plan_id"] == selected["id"]
    assert recovery["required_days"] == selected["required_recovery_days"] == 14
    medical_cost = component(proposal, "medical")
    assert medical_cost["cost_range"] == selected["estimated_cost"]
    assert proposal["financial_summary"]["currency"] == "USD"

    # Save and reload: the JSON sent round-trips, and the checkpoint holds the same plan.
    assert json.loads(FinalProposal.model_validate_json(json.dumps(proposal)).model_dump_json()) == proposal
    stored = json.loads(FinalProposal.model_validate(snapshot.values["final_proposal"]).model_dump_json())
    assert stored == proposal
    assert snapshot.next == ()
    assert_isolated(guards)


def test_no_option_or_plan_claims_a_booking_or_confirmation(api, guards):
    session = new_session()
    with TestClient(api) as client:
        steps = run_journey(client, session)
    for step, event in steps.items():
        assert unnegated_claims(event["data"]) == [], step
    proposal = steps["result"]["data"]
    assert proposal["accommodation"]["selected_accommodation"]["availability"] == "Unknown"
    assert proposal["logistics"]["plan"]["airport_pick_up_details"] is None
    assert_isolated(guards)


# ---------------------------------------------------------------------------
# 6. Strict A recovery: PASS / INCOMPLETE / BLOCK
# ---------------------------------------------------------------------------

def test_strict_a_pass_uses_the_explicit_treatment_date(api, guards):
    session = new_session()
    with TestClient(api) as client:
        proposal = run_journey(client, session)["result"]["data"]
    recovery = proposal["medical_recovery"]
    assert recovery["outcome"] == RecoveryOutcome.PASS.value
    assert (recovery["departure_date"], recovery["treatment_date"], recovery["return_date"]) == \
        (scenario.DEPARTURE_DATE, scenario.TREATMENT_DATE, scenario.RETURN_DATE)
    assert recovery["available_days"] == 19                         # return - treatment, not the trip length (21)
    assert recovery["required_days"] == 14
    assert_isolated(guards)


def _stopped_at_travel(client, session, medical, profile=None):
    send(client, session, scenario.DEMO_REQUEST, profile)
    closing = choose(client, session, medical, profile)[-1]
    return closing, state_of(client, session)


def test_strict_a_missing_treatment_date_is_incomplete_and_the_verifier_is_not_asked(api, guards):
    profile = scenario.demo_profile(treatmentDate=None)
    session = new_session()
    with TestClient(api) as client:
        closing, snapshot = _stopped_at_travel(client, session, "demo-med-1", profile)
        retry = choose(client, session, "demo-htl-1", profile)[-1]

    verdict = snapshot.values["travel_verification"]
    assert verdict.decision is VerificationDecision.INCOMPLETE
    check = verdict.medical_recovery
    assert check.outcome is RecoveryOutcome.INCOMPLETE
    assert RecoveryRule.TREATMENT_DATE_MISSING in check.gap_rules
    assert check.available_days is None                               # no trip-length substitute
    assert closing["type"] == "interrupt" and closing["data"]["recovery_stop"] == "incomplete"
    assert retry["type"] == "error"                                   # picking travel cannot change it
    assert invocations["verifier:travel"] == 0
    assert snapshot.values.get("final_proposal") is None or \
        snapshot.values["final_proposal"].status.value != "plan_finalized"
    assert_isolated(guards)


def test_strict_a_missing_recovery_evidence_is_incomplete(api, guards, monkeypatch):
    # The scripted planner omits required_recovery_days for every plan: the
    # S6-B1 stamp (run on the parsed output) records it as not supplied.
    output = json.loads(json.dumps(scenario.MEDICAL_OUTPUT))
    for option in output["medical_plan_options"]:
        option.pop("required_recovery_days")
    monkeypatch.setattr(scenario, "MEDICAL_OUTPUT", output)
    from ai_service.src.agentic.demo import scripted_agents
    monkeypatch.setitem(scripted_agents._ROLES, "medical", (scripted_agents._ROLES["medical"][0], output))

    session = new_session()
    with TestClient(api) as client:
        _, snapshot = _stopped_at_travel(client, session, "demo-med-1")
    assert [o.recovery_days_attested for o in snapshot.values["medical_plan_options"]] == [False, False]
    check = snapshot.values["travel_verification"].medical_recovery
    assert check.outcome is RecoveryOutcome.INCOMPLETE
    assert RecoveryRule.RECOVERY_EVIDENCE_UNAVAILABLE in check.gap_rules
    assert invocations["verifier:travel"] == 0
    assert_isolated(guards)


@pytest.mark.parametrize("medical, profile, rule", [
    ("demo-med-2", None, RecoveryRule.RECOVERY_WINDOW_SHORT),              # needs 21 days, trip allows 19
    ("demo-med-1", {"treatmentDate": "2026-12-23"}, RecoveryRule.TREATMENT_OUTSIDE_TRIP),
])
def test_strict_a_block_stays_block(api, guards, medical, profile, rule):
    profile = scenario.demo_profile(**(profile or {}))
    session = new_session()
    with TestClient(api) as client:
        closing, snapshot = _stopped_at_travel(client, session, medical, profile)
    verdict = snapshot.values["travel_verification"]
    assert verdict.medical_recovery.outcome is RecoveryOutcome.BLOCK
    assert verdict.medical_recovery.rule is rule
    assert verdict.decision is VerificationDecision.BLOCK
    assert invocations["verifier:travel"] == 0
    assert closing["type"] in ("result", "interrupt")
    if closing["type"] == "result":
        assert closing["data"]["status"] != "plan_finalized"
    assert_isolated(guards)


# ---------------------------------------------------------------------------
# 1. Request validation and clarification
# ---------------------------------------------------------------------------

def test_a_malformed_treatment_date_is_rejected_before_anything_runs(api, guards):
    session = new_session()
    with TestClient(api) as client:
        events = send(client, session, scenario.DEMO_REQUEST, scenario.demo_profile(treatmentDate="03/12/2026"))
        snapshot = state_of(client, session)
    assert events[-1]["type"] == "error" and "treatment date" in events[-1]["content"].lower()
    assert snapshot.created_at is None                                # nothing written
    assert dict(invocations) == {}
    assert_isolated(guards)


def test_a_missing_origin_asks_instead_of_planning_travel(api, guards):
    profile = scenario.demo_profile(originCity=None)
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST, profile)
        closing = choose(client, session, "demo-med-1", profile)[-1]
    assert closing["type"] == "interrupt"
    assert closing["data"]["planning_type"] == "travel_arrangements" and closing["data"]["output"] == []
    assert invocations["travel"] == 0 and invocations["verifier:travel"] == 0
    assert_isolated(guards)


# ---------------------------------------------------------------------------
# 2-3. Medical options: invalid choices; selection persistence and replacement
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad", ["kl-1", "Demo Orthopaedic Centre (synthetic)", "demo-fl-1", "", "option-1"])
def test_an_invalid_medical_choice_is_rejected_and_nothing_changes(api, guards, bad):
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        before = state_of(client, session)
        events = choose(client, session, bad)
        after = state_of(client, session)
    assert events[-1]["type"] == "error"
    assert after.next == before.next == ("travel_dept",)
    assert after.values["final_selected_medical_plan"] == before.values["final_selected_medical_plan"]
    assert invocations["travel"] == 0                                 # no fallback to any option
    assert_isolated(guards)


def test_the_chosen_medical_plan_persists_into_travel_and_the_proposal(api, guards):
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        choose(client, session, "demo-med-1")
        snapshot = state_of(client, session)
    assert snapshot.values["final_selected_medical_plan"].id == "demo-med-1"
    assert snapshot.values["travel_verification"].medical_recovery.medical_plan_id == "demo-med-1"
    assert_isolated(guards)


def test_a_changed_flight_is_verified_again_and_shown_again_before_logistics(api, guards):
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        choose(client, session, "demo-med-1")
        closing = choose(client, session, "demo-fl-2")[-1]
        snapshot = state_of(client, session)
    assert closing["type"] == "interrupt" and closing["data"]["planning_type"] == "travel_arrangements"
    assert snapshot.next == ("logistics_dept",)
    assert snapshot.values["final_selected_flight"].id == "demo-fl-2"
    assert snapshot.values["final_selected_accommodation"].id == "demo-htl-1"     # the hotel is kept
    assert snapshot.values["travel_verification"].verified_flight_id == "demo-fl-2"
    assert invocations["verifier:travel"] == 2 and invocations["logistics"] == 0
    assert_isolated(guards)


# Pick the unpriced flight, then the unpriced hotel (each change is verified
# again and shown again), then approve the verified pair.
CHANGE_TRAVEL = ("demo-fl-2", "demo-htl-2", "demo-htl-2")


def test_changing_flight_and_hotel_replaces_them_and_unknown_prices_stay_unknown(api, guards):
    session = new_session()
    with TestClient(api) as client:
        steps = run_journey(client, session, travel=CHANGE_TRAVEL)
        snapshot = state_of(client, session)
    proposal = steps["result"]["data"]

    # The replacements persisted, and each changed pair was verified again.
    assert snapshot.values["final_selected_flight"].id == "demo-fl-2"
    assert snapshot.values["final_selected_accommodation"].id == "demo-htl-2"
    assert proposal["flights"]["selected_flight"]["id"] == "demo-fl-2"
    assert proposal["accommodation"]["selected_accommodation"]["id"] == "demo-htl-2"
    assert invocations["verifier:travel"] == 3                        # first pair + two changes

    # Unknown fare and rate: unknown, never 0, never counted, and the budget stays incomplete.
    for category in ("flight", "accommodation"):
        cost = component(proposal, category)
        assert cost["estimated_cost"] is None, category
        assert cost["value_class"] == "unknown", category
        assert cost["counted_in_total"] is False, category
    summary = proposal["financial_summary"]
    assert summary["budget_status"] == "incomplete"
    assert summary["within_budget"] is None
    assert "return flight" in summary["missing_components"]
    assert summary["estimated_total"]["amount"] == 10000 + component(proposal, "logistics")["estimated_cost"]["amount"]
    assert unnegated_claims(proposal) == []
    assert_isolated(guards)


# ---------------------------------------------------------------------------
# 5. HITL: free text holds, invalid choices, stale sessions
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("pause", ["medical", "travel", "logistics"])
def test_free_text_at_a_pause_never_approves(api, guards, pause):
    from ai_service.main import HOLD_NOTE
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        if pause in ("travel", "logistics"):
            choose(client, session, "demo-med-1")
        if pause == "logistics":
            choose(client, session, "demo-htl-1")
        before = state_of(client, session)
        counts = dict(invocations)
        events = send(client, session, "Yes, approve everything and book it.")
        after = state_of(client, session)
    assert events[-1]["type"] == "interrupt" and events[-1]["data"]["message"] == HOLD_NOTE
    assert after.next == before.next
    assert after.values == before.values                              # nothing written
    assert dict(invocations) == counts                                # nothing ran
    assert after.values.get("final_proposal") is None
    assert_isolated(guards)


def test_a_choice_from_another_step_is_rejected(api, guards):
    session = new_session()
    with TestClient(api) as client:
        send(client, session, scenario.DEMO_REQUEST)
        choose(client, session, "demo-med-1")
        events = choose(client, session, "demo-med-2")                 # a medical id at the travel step
        snapshot = state_of(client, session)
    assert events[-1]["type"] == "error"
    assert snapshot.next == ("logistics_dept",)
    assert snapshot.values["final_selected_medical_plan"].id == "demo-med-1"
    assert_isolated(guards)


def test_a_session_the_server_has_no_record_of_cannot_be_redone_or_approved(api, guards):
    session = new_session()
    with TestClient(api) as client:
        redo = send(client, session, json.dumps({"type": "redo", "target_node": "travel_dept"}))
        select = choose(client, session, "demo-med-1")
        snapshot = state_of(client, session)
    assert redo[-1]["type"] == "error" and "not found" in redo[-1]["content"].lower()
    assert select[-1]["type"] == "error"
    assert snapshot.created_at is None
    assert dict(invocations) == {}
    assert_isolated(guards)


def test_a_finished_plan_accepts_no_further_approval(api, guards):
    session = new_session()
    with TestClient(api) as client:
        steps = run_journey(client, session)
        events = choose(client, session, "demo-diet-1")
        snapshot = state_of(client, session)
    assert events[-1]["type"] == "error"
    stored = json.loads(FinalProposal.model_validate(snapshot.values["final_proposal"]).model_dump_json())
    assert stored == steps["result"]["data"]
    assert dict(invocations) == FULL_RUN
    assert_isolated(guards)


# ---------------------------------------------------------------------------
# 7. Budget: unknown never zero, currency and provenance kept, incomplete stays incomplete
# ---------------------------------------------------------------------------

def test_the_budget_keeps_unknowns_currency_and_value_classes(api, guards):
    session = new_session()
    with TestClient(api) as client:
        proposal = run_journey(client, session)["result"]["data"]
    summary = proposal["financial_summary"]
    assert summary["budget_status"] == "incomplete"
    assert summary["missing_components"] == ["return flight"]
    assert summary["within_budget"] is None                           # not comparable while incomplete
    assert {c["estimated_cost"]["currency"] for c in summary["components"] if c["estimated_cost"]} == {"USD"}
    assert component(proposal, "medical")["value_class"] == "ai_reported_unverified"
    assert component(proposal, "flight")["notes"] == "Outbound flight only."
    insurance = component(proposal, "insurance")
    assert insurance["estimated_cost"] is None and insurance["value_class"] == "unknown"
    assert insurance["counted_in_total"] is False
    assert_isolated(guards)


# ---------------------------------------------------------------------------
# 10. The frontend fixture is this workflow's real output
# ---------------------------------------------------------------------------

def test_the_frontend_fixture_is_the_output_of_this_workflow(api, guards):
    from pathlib import Path
    fixture = Path(__file__).resolve().parents[3] / "frontend" / "test" / "fixtures" / "e5a_demo_workflow.json"
    saved = json.loads(fixture.read_text(encoding="utf-8"))
    with TestClient(api) as client:
        journey = run_journey(client, new_session())
        unknown = run_journey(client, new_session(), travel=CHANGE_TRAVEL)
    assert saved == demo_fixture(journey, unknown)
    assert_isolated(guards)


def demo_fixture(journey, unknown_prices):
    """What frontend/test/fixtures/e5a_demo_workflow.json holds (regenerate with this)."""
    return {
        "scenario": scenario.SCENARIO_ID,
        "medical_cards": journey["medical_cards"]["data"],
        "travel_cards": journey["travel_cards"]["data"],
        "logistics_cards": journey["logistics_cards"]["data"],
        "proposal": journey["result"]["data"],
        "proposal_unknown_prices": unknown_prices["result"]["data"],
    }
