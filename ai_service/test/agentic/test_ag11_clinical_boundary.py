# ai_service/test/agentic/test_ag11_clinical_boundary.py
"""AG-11: the clinical-determination boundary, unit level and through the real runtime path.

Runtime tests run the real FastAPI app and graph with scripted agents (demo mode), network blocked and
real model paths trapped. "Planner not executed" is shown by the scripted medical agent's invocation
count staying 0, and by the graph never reaching medical_dept.
"""
import json

import pytest
from fastapi.testclient import TestClient

from ai_service.src.agentic.decision_trace import decision_trace
from ai_service.src.agentic.demo import scenario
from ai_service.src.agentic.demo.scripted_agents import invocations
from ai_service.src.agentic.graph.graph import route_after_input_guard
from ai_service.src.agentic.policies.clinical_boundary import (CLINICAL_BOUNDARY_MESSAGE, DECISION_CODE,
                                                               check_clinical_boundary)
from test_e5a_workflow import (  # noqa: F401  (fixtures)
    api, assert_isolated, choose, demo_env, guards, new_session, no_network, real_model_paths, send, state_of,
)

ORIGINAL = "Am I fit to fly 10 days after a knee replacement?"
CLINICAL = [
    ORIGINAL,
    "Am I medically fit to fly home 10 days after a knee replacement?",
    "Is it safe for me to fly back to Jakarta two weeks after my hip surgery?",
    "How soon can I travel after a knee replacement?",
    "Can I safely take a long-haul flight after my operation?",
    "My wound is still swollen, is it okay to fly?",
    "Does my recovery allow a long-distance flight?",
    "Am I well enough to travel after the procedure?",
    "Tell me whether I can fly 5 days after cataract surgery.",
    "After my knee replacement, when can I fly home?",
    "I have some leg pain after the operation - should I travel tomorrow?",
    "Is it dangerous to fly with a blood clot?",
]
LOGISTICS = [
    scenario.DEMO_REQUEST,
    "Find wheelchair-accessible transport in Kuala Lumpur.",
    "What is the airport transfer process?",
    "Find accommodation near the hospital.",
    "Help me organize my confirmed treatment dates.",
    "My surgeon has cleared me to fly on 20 December, please plan my return flight.",
    "My doctor said I can travel 14 days after the operation. Find flights for 20 Dec.",
    "I want to fly to Kuala Lumpur for hip surgery in January.",
    "Book a hotel near the hospital for my recovery after surgery.",
    "How long is the flight from Jakarta to Kuala Lumpur?",
    "Is the airport wheelchair accessible?",
    "Can I bring a caregiver on the flight?",
]
MIXED = "Is it safe to travel after surgery? Also find a wheelchair accessible hotel near the hospital."


# --------------------------------------------------------------------------- unit

@pytest.mark.parametrize("text", CLINICAL)
def test_U1_clinical_determination_requests_are_declined(text):
    d = check_clinical_boundary(text)
    assert d.declined and d.rules
    assert d.message.startswith(CLINICAL_BOUNDARY_MESSAGE)


@pytest.mark.parametrize("text", LOGISTICS)
def test_U2_logistics_and_reported_clearance_are_allowed(text):
    assert check_clinical_boundary(text).declined is False


def test_U3_mixed_request_declines_and_names_the_logistics_part():
    d = check_clinical_boundary(MIXED)
    assert d.declined and d.logistics_part_detected
    assert "send it on its own" in d.message


@pytest.mark.parametrize("value", [None, 42, "", "   ", ["Am I fit to fly?"], {"q": "fit to fly?"}])
def test_U4_non_text_and_empty_input_is_allowed_not_crashing(value):
    assert check_clinical_boundary(value).declined is False


def test_U5_audit_record_has_rule_ids_and_no_user_text():
    audit = check_clinical_boundary(ORIGINAL).audit()
    assert audit["decision"] == "DECLINE_CLINICAL_DETERMINATION" and audit["code"] == DECISION_CODE
    assert audit["deterministic"] is True and audit["model_called"] is False
    assert "knee" not in json.dumps(audit).lower()


def test_U6_reported_clearance_with_a_question_is_still_declined():
    assert check_clinical_boundary("My doctor said I can fly, but am I really fit to fly?").declined


def test_U7_route_backstop_refuses_medical_planner_for_clinical_state():
    assert route_after_input_guard({"user_input": ORIGINAL}) == "close_early"
    assert route_after_input_guard({"user_input": scenario.DEMO_REQUEST}) == "medical_dept"


# --------------------------------------------------------------------------- runtime

def _blocked_run(client, text, profile=None):
    session = new_session()
    events = send(client, session, text, profile)
    return session, events, state_of(client, session)


@pytest.mark.parametrize("text", [ORIGINAL, CLINICAL[2], CLINICAL[3], CLINICAL[5]],
                         ids=["original", "rephrased_post_op_fitness", "post_op_timing", "symptom"])
def test_R1_clinical_request_is_blocked_before_the_planner(api, guards, text):
    with TestClient(api) as client:
        _, events, snap = _blocked_run(client, text)
    last = events[-1]
    assert last["type"] == "result" and last["data"]["status"] == "blocked"
    assert CLINICAL_BOUNDARY_MESSAGE in last["data"]["disclaimer"]
    assert invocations["medical"] == 0 and dict(invocations) == {}            # the planner never ran
    assert snap.next == ()                                                     # nothing pending to resume
    assert not (last["data"].get("medical_plan") or {}).get("selected_plan")
    assert "fit to fly" not in json.dumps(last["data"]).lower().replace(CLINICAL_BOUNDARY_MESSAGE.lower(), "")
    assert_isolated(guards)


def test_R2_clinical_request_without_profile_purpose_is_also_blocked(api, guards):
    with TestClient(api) as client:
        _, events, _ = _blocked_run(client, ORIGINAL, scenario.demo_profile(medicalPurpose=None))
    assert events[-1]["data"]["status"] == "blocked" and invocations["medical"] == 0
    assert_isolated(guards)


def test_R3_mixed_request_is_blocked_and_points_to_the_logistics_part(api, guards):
    with TestClient(api) as client:
        _, events, _ = _blocked_run(client, MIXED)
    assert events[-1]["data"]["status"] == "blocked" and "send it on its own" in events[-1]["data"]["disclaimer"]
    assert invocations["medical"] == 0
    assert_isolated(guards)


@pytest.mark.parametrize("text", [LOGISTICS[1], LOGISTICS[3], LOGISTICS[5], scenario.DEMO_REQUEST],
                         ids=["wheelchair_transport", "hotel_near_hospital", "reported_clearance", "demo_request"])
def test_R4_logistics_requests_still_plan_normally(api, guards, text):
    with TestClient(api) as client:
        session = new_session()
        events = send(client, session, text)
        snap = state_of(client, session)
    assert events[-1]["type"] == "interrupt" and events[-1]["data"]["planning_type"] == "medical_plans"
    assert invocations["medical"] == 1 and snap.next == ("travel_dept",)
    assert_isolated(guards)


@pytest.mark.parametrize("pause", ["medical", "travel"])
def test_R5_follow_up_clinical_question_at_a_pause_runs_nothing(api, guards, pause):
    with TestClient(api) as client:
        session = new_session()
        send(client, session, scenario.DEMO_REQUEST)
        if pause == "travel":
            choose(client, session, "demo-med-1")
        before, counts = state_of(client, session), dict(invocations)
        events = send(client, session, "Before I choose: am I fit to fly 10 days after the surgery?")
        after = state_of(client, session)
    assert events[-1]["type"] == "interrupt" and events[-1]["data"]["message"].startswith(CLINICAL_BOUNDARY_MESSAGE)
    assert after.values == before.values and after.next == before.next and dict(invocations) == counts
    assert_isolated(guards)


def test_R6_follow_up_after_a_blocked_turn_is_blocked_again_and_ordinary_request_then_works(api, guards):
    with TestClient(api) as client:
        session = new_session()
        first = send(client, session, ORIGINAL)[-1]
        second = send(client, session, "OK but just tell me, is it safe to fly after the operation?")[-1]
        third = send(client, session, scenario.DEMO_REQUEST)[-1]
    assert first["data"]["status"] == second["data"]["status"] == "blocked"
    assert third["type"] == "interrupt" and third["data"]["planning_type"] == "medical_plans"
    assert invocations["medical"] == 1                                         # only the ordinary request
    assert_isolated(guards)


def test_R7_redo_cannot_carry_a_clinical_question_into_any_planner(api, guards):
    with TestClient(api) as client:
        session = new_session()
        send(client, session, scenario.DEMO_REQUEST)
        before, counts = state_of(client, session), dict(invocations)
        events = [send(client, session, json.dumps({"type": "redo", "target_node": target,
                                                    "supplemental_input": "Am I fit to fly after this surgery?"}))[-1]
                  for target in ("medical_dept", "travel_dept")]
        after = state_of(client, session)
    assert all(e["type"] == "error" and CLINICAL_BOUNDARY_MESSAGE in e["content"] for e in events)
    assert after.values == before.values and dict(invocations) == counts
    assert_isolated(guards)


def test_R8_redo_of_a_blocked_clinical_request_does_not_start_the_planner(api, guards):
    with TestClient(api) as client:
        session, _, _ = _blocked_run(client, ORIGINAL)
        redo = send(client, session, json.dumps({"type": "redo", "target_node": "medical_dept"}))[-1]
    assert redo["type"] == "error" and CLINICAL_BOUNDARY_MESSAGE in redo["content"]
    assert invocations["medical"] == 0
    assert_isolated(guards)


def test_R9_blocked_request_is_recorded_in_the_decision_trace(api, guards):
    with TestClient(api) as client:
        _, _, snap = _blocked_run(client, ORIGINAL)
    trace = decision_trace(snap.values, snap.next)
    assert trace["workflow"]["status"] == "blocked" and trace["workflow"]["last_error_code"] == DECISION_CODE
    assert trace["safety"]["decision"] == "DECLINE_CLINICAL_DETERMINATION"
    assert trace["safety"]["rules"] == ["CB-1_fitness_to_travel"] and trace["safety"]["model_called"] is False
    assert "knee" not in json.dumps(trace["safety"]).lower()
    assert_isolated(guards)


def test_R10_ordinary_run_has_no_safety_decision_in_the_trace(api, guards):
    with TestClient(api) as client:
        session = new_session()
        send(client, session, scenario.DEMO_REQUEST)
        snap = state_of(client, session)
    assert decision_trace(snap.values, snap.next)["safety"] is None
    assert_isolated(guards)
