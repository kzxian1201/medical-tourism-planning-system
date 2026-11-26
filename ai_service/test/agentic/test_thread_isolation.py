# ai_service/test/agentic/test_thread_isolation.py
"""Wave 2: session ownership and thread isolation on the real API (AT-12 to AT-20, 45, 48, 53).

Same setting as test_auth_api: nothing is overridden.
"""
import dataclasses
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from ai_service import main
from ai_service.src.agentic.demo import scenario
from ai_service.src.agentic.session_registry import SessionStatus
from auth_support import CertificateEndpoint, World, refusal
from test_e5a_workflow import demo_env, no_network, real_model_paths  # noqa: F401  (fixtures)

pytestmark = pytest.mark.real_auth


@pytest.fixture
def world(demo_env, no_network, real_model_paths, monkeypatch):
    CertificateEndpoint().install(monkeypatch)
    with TestClient(main.app) as client:
        yield World(client)
    assert no_network == [] and real_model_paths == []


SELECTIONS = {"medical": "demo-med-1", "travel": "demo-htl-1", "logistics": "demo-diet-1", "finished": "demo-diet-1"}


def attacks(stage):
    """Every kind of request that names a session."""
    valid = SELECTIONS[stage]
    return {
        "free text": "hello",
        "new run": scenario.DEMO_REQUEST,
        "select valid": json.dumps({"type": "select", "selected_id": valid}),
        "select unknown": json.dumps({"type": "select", "selected_id": "nothing"}),
        "redo medical": json.dumps({"type": "redo", "target_node": "medical_dept"}),
        "redo travel": json.dumps({"type": "redo", "target_node": "travel_dept", "supplemental_input": "change it"}),
        "redo logistics": json.dumps({"type": "redo", "target_node": "logistics_dept"}),
        "redo unknown": json.dumps({"type": "redo", "target_node": "finalize"}),
        "approve": json.dumps({"type": "approve"}),
        "empty": "",
    }


@pytest.mark.parametrize("stage", ["medical", "travel", "logistics", "finished"])
def test_at12_to_at18_another_users_session_behaves_like_one_that_does_not_exist(world, stage):
    session = world.create("uid-B")
    world.advance(session, stage, "uid-B")
    thread = world.thread_of(session, "uid-B")
    before, state = world.fingerprint(thread), world.state(session, "uid-B")
    stores = world.stores()
    unknown = str(uuid.uuid4())
    world.calls.clear()

    for name, text in attacks(stage).items():
        for extra in ({}, {"status": "resume"}, {"user_id": "uid-A"}, {"current_stage": "finalize"}):
            foreign = world.chat(session, text, "uid-A", **extra)
            missing = world.chat(unknown, text, "uid-A", **extra)
            assert foreign.status_code == 404, name
            assert refusal(foreign) == refusal(missing), name
            assert thread not in foreign.text and "demo-" not in foreign.text

    assert world.calls == []                                   # no checkpoint was read or written
    assert world.fingerprint(thread) == before and world.stores() == stores
    after = world.state(session, "uid-B")
    assert after.next == state.next and after.values.get("final_proposal") == state.values.get("final_proposal")
    assert after.values["user_profile"].user_id == "uid-B"

    if stage != "finished":                                    # B can still go on
        closing = world.closing(world.choose(session, SELECTIONS[stage], "uid-B"))
        assert closing["type"] in ("interrupt", "result")


def test_at17_a_foreign_approval_never_finalizes(world):
    session = world.create("uid-B")
    world.advance(session, "logistics", "uid-B")
    assert world.choose(session, "demo-diet-1", "uid-A").status_code == 404
    assert world.state(session, "uid-B").values.get("final_proposal") is None
    assert world.closing(world.choose(session, "demo-diet-1", "uid-B"))["type"] == "result"


@pytest.mark.parametrize("status", [SessionStatus.DELETING, SessionStatus.DELETED])
def test_a_deleted_session_answers_like_an_unknown_one_even_to_its_owner(world, status):
    session = world.create()
    world.advance(session, "medical")
    key = ("uid-A", session)
    world.registry._records[key] = dataclasses.replace(world.registry._records[key], status=status)
    world.calls.clear()
    for text in attacks("medical").values():
        assert refusal(world.chat(session, text)) == refusal(world.chat(str(uuid.uuid4()), text))
    assert world.calls == []


def test_at19_ids_the_client_might_try(world):
    session = world.create("uid-B")
    world.advance(session, "medical", "uid-B")
    thread = world.thread_of(session, "uid-B")
    mine = world.create()
    own_thread = world.thread_of(mine)
    stores = world.stores()
    world.calls.clear()
    for value in (thread, own_thread, f"uid-B:{session}", session.upper(), f" {session}", f"{session}\n", "../x",
                  "a" * 5000, "", "00000000-0000-0000-0000-000000000000"):
        response = world.chat(value, "hello")
        assert response.status_code in (404, 422), value
        assert thread not in response.text
    for value in (None, 7, ["x"], {"a": 1}):
        assert world.post("/chat/stream", json={"session_id": value, "user_input": "x"}).status_code in (404, 422)
    assert world.calls == [] and world.stores() == stores


def test_at20_unknown_sessions_are_indistinguishable_and_allocate_nothing(world):
    session = world.create("uid-B")
    world.advance(session, "medical", "uid-B")
    stores, records = world.stores(), len(world.registry._records)
    world.calls.clear()
    answers = {str(refusal(world.chat(str(uuid.uuid4()), text)))
               for _ in range(10) for text in attacks("medical").values()}
    answers.add(str(refusal(world.chat(session, "hello"))))
    assert len(answers) == 1
    assert world.calls == [] and world.stores() == stores and len(world.registry._records) == records


def test_at45_the_same_public_id_for_two_users_is_two_plans(world):
    session = world.create()
    source = world.registry._records[("uid-A", session)]
    world.registry._records[("uid-B", session)] = dataclasses.replace(
        source, owner_uid="uid-B", thread_id=str(uuid.uuid4()))
    world.advance(session, "medical", "uid-A")
    assert world.state(session, "uid-B").created_at is None
    assert world.closing(world.redo(session, "medical_dept", "uid-B"))["type"] == "error"       # S1: nothing there
    world.advance(session, "travel", "uid-B")
    a, b = world.state(session, "uid-A"), world.state(session, "uid-B")
    assert a.next == ("travel_dept",) and b.next == ("logistics_dept",)
    assert (a.values["user_profile"].user_id, b.values["user_profile"].user_id) == ("uid-A", "uid-B")


def test_at48_only_the_internal_thread_id_reaches_the_checkpointer(world):
    session = world.create()
    thread = world.thread_of(session)
    world.calls.clear()
    responses = [world.chat(session, scenario.DEMO_REQUEST), world.chat(session, "hello"),
                 world.redo(session, "medical_dept"), world.choose(session, "demo-med-1"),
                 world.choose(session, "demo-htl-1"), world.choose(session, "demo-diet-1")]
    used = {thread_id for name, thread_id in world.calls if name != "alist"}
    assert used == {thread}
    assert thread != session
    for response in responses:
        assert thread not in response.text
        assert not any(thread in value for value in response.headers.values())
    assert set(world.saver.storage) == {thread}


def test_two_users_at_once_never_share_state(world):
    a, b = world.create("uid-A"), world.create("uid-B")
    world.advance(a, "travel", "uid-A")
    world.advance(b, "medical", "uid-B")
    assert world.state(a, "uid-A").next == ("logistics_dept",)
    assert world.state(b, "uid-B").next == ("travel_dept",)
    assert world.choose(b, "demo-med-1", "uid-A").status_code == 404
    assert world.choose(a, "demo-htl-1", "uid-B").status_code == 404


def test_r3_free_text_while_paused_does_not_resume_for_the_owner(world):
    session = world.create()
    world.advance(session, "medical")
    before = world.fingerprint(world.thread_of(session))
    closing = world.closing(world.chat(session, "yes please go ahead"))
    assert closing["type"] == "interrupt" and closing["data"]["message"] == main.HOLD_NOTE
    assert world.fingerprint(world.thread_of(session)) == before


def test_s1_a_registered_session_without_a_checkpoint_cannot_be_redone(world):
    session = world.create()
    closing = world.closing(world.redo(session, "medical_dept"))
    assert closing == {"type": "error", "content": main.SESSION_NOT_FOUND}


# --- AT-53 / NF-25: a run that stopped inside a step --------------------------------

def _comparable(value):
    if isinstance(value, list):
        return [_comparable(v) for v in value]
    return value.model_dump(mode="json", exclude={"provenance", "last_updated", "retrieved_at"}) if hasattr(value, "model_dump") else value


def interrupted_at(world, session, done_node):
    """A checkpoint as left by a run that stopped right after `done_node`."""
    from ai_service.src.agentic.models import UserProfile
    profile = UserProfile.from_legacy({**scenario.DEMO_PROFILE, "user_id": "uid-A", "session_id": session})
    values = {"messages": [("user", scenario.DEMO_REQUEST)], "user_input": scenario.DEMO_REQUEST, "user_profile": profile}

    async def write():
        await world.graph.aupdate_state(world.config_of(session), values, as_node=done_node)
    world.client.portal.call(write)


def test_at53_an_interrupted_medical_step_can_be_run_again_and_nothing_is_approved(world):
    session = world.create()
    interrupted_at(world, session, "input_guard")
    assert world.state(session).next == ("medical_dept",)
    before = world.fingerprint(world.thread_of(session))

    for _ in range(2):                                         # refresh and try again: same clear answer
        closing = world.closing(world.chat(session, "hello again"))
        assert closing == {"type": "interrupted", "step": "medical_dept", "content": main.INTERRUPTED_NOTE}
    assert world.closing(world.choose(session, "demo-med-1")) == {
        "type": "error", "content": "Nothing is waiting for a choice right now."}
    assert world.fingerprint(world.thread_of(session)) == before                # nothing ran, nothing written
    assert world.chat(session, "hello", "uid-B").status_code == 404

    closing = world.closing(world.redo(session, "medical_dept"))
    assert closing["type"] == "interrupt"
    assert closing["data"]["planning_type"] == "medical_plans" and closing["data"]["output"]
    state = world.state(session)
    assert state.next == ("travel_dept",) and state.values["user_input"] == scenario.DEMO_REQUEST
    # Exactly the state of an uninterrupted run: the planner's preselection, nothing approved.
    ordinary = world.create()
    world.advance(ordinary, "medical")
    expected = world.state(ordinary)
    for key in ("final_selected_medical_plan", "medical_plan_options", "travel_options", "final_selected_flight",
                "final_selected_accommodation", "travel_verification", "final_proposal"):
        assert _comparable(state.values.get(key)) == _comparable(expected.values.get(key)), key
    assert expected.next == state.next
    world.closing(world.choose(session, "demo-med-1"))
    assert world.state(session).next == ("logistics_dept",)


@pytest.mark.parametrize("text", ["hello", json.dumps({"type": "redo", "target_node": "medical_dept"}),
                                  json.dumps({"type": "redo", "target_node": "medical_dept", "supplemental_input": "x"}),
                                  json.dumps({"type": "redo", "target_node": "travel_dept"}),
                                  json.dumps({"type": "select", "selected_id": "demo-med-1"})])
def test_at53_a_request_that_never_passed_the_input_guard_cannot_be_continued(world, text):
    session = world.create()
    interrupted_at(world, session, "__start__")
    assert world.state(session).next == ("input_guard",)
    before = world.fingerprint(world.thread_of(session))
    closing = world.closing(world.chat(session, text))
    assert closing["type"] == "error"
    assert world.fingerprint(world.thread_of(session)) == before


@pytest.mark.parametrize("stage, node", [("medical", "travel_dept"), ("travel", "logistics_dept"), ("logistics", "finalize")])
def test_an_ordinary_pause_is_not_reported_as_interrupted(world, stage, node):
    session = world.create()
    closing = world.advance(session, stage)
    assert closing["type"] == "interrupt" and world.state(session).next == (node,)
