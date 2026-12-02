# ai_service/test/agentic/test_final_eval_v1_security.py
"""final_eval_v1 (2026-12-01): whole-system security and persistence journeys SYS-12..SYS-14.

Real application with REAL authentication (real verifier, dependency and session registry; synthetic keys and
users from auth_support; certificate endpoint served locally), scripted agents, memory checkpoints, network
blocked. Local and offline only: no external penetration test, no attack simulation, no real Firebase project.
Observations are written only when FINAL_EVAL_RESULTS_DIR is set.
"""
import uuid

import pytest
from fastapi.testclient import TestClient

from ai_service import main
from ai_service.src.agentic.demo import scenario
from ai_service.src.agentic.graph.server import GraphServer
from auth_support import CertificateEndpoint, World, bearer, refusal, token
from final_eval_v1_support import Recorder
from test_e5a_workflow import demo_env, no_network, real_model_paths  # noqa: F401  (fixtures)

pytestmark = pytest.mark.real_auth
LEVEL = "API E2E (in-process TestClient; REAL authentication with synthetic keys; scripted agents; network blocked)"


@pytest.fixture(scope="module")
def rec():
    r = Recorder("security")
    yield r
    r.write()


@pytest.fixture
def endpoint(monkeypatch):
    return CertificateEndpoint().install(monkeypatch)


@pytest.fixture
def world(demo_env, no_network, real_model_paths, endpoint):
    with TestClient(main.app) as client:
        yield World(client)
    assert no_network == [] and real_model_paths == []


def _finish(row):
    assert row["all_checks_passed"], {k: v for k, v in row["checks"].items() if not v}


def test_SYS12_protected_endpoints_and_authentication_rejection(world, rec):
    session = world.create()
    world.calls.clear()
    no_header = world.post("/chat/stream", headers={}, json={"session_id": session, "user_input": "x"})
    bad = world.post("/chat/stream", headers=bearer("not-a-jwt"), json={"session_id": session, "user_input": "x"})
    sessions_no_auth = world.post("/sessions", headers={})
    health = world.client.get("/health")
    checks = {"chat_without_token_401": no_header.status_code == 401,
              "chat_with_malformed_token_401": bad.status_code == 401,
              "create_session_without_token_401": sessions_no_auth.status_code == 401,
              "refusals_touch_no_checkpoint": world.calls == [],
              "health_is_public": health.status_code == 200}
    _finish(rec.record("SYS-12", title="Protected endpoints reject unauthenticated callers", level=LEVEL,
                       dimensions=["security"], expected="401 for missing/invalid bearer tokens before any state access",
                       checks=checks, observed={"statuses": [no_header.status_code, bad.status_code,
                                                            sessions_no_auth.status_code, health.status_code]}))


def test_SYS13_cross_user_session_access_is_refused(world, rec):
    a_session = world.create("uid-A")
    world.advance(a_session, "medical", "uid-A")
    config = {"configurable": {"thread_id": world.thread_of(a_session, "uid-A")}}
    before = world.client.portal.call(world.graph.aget_state, config)
    world.calls.clear()
    as_b = world.chat(a_session, scenario.DEMO_REQUEST, uid="uid-B")
    choose_as_b = world.choose(a_session, "demo-med-1", uid="uid-B")
    body_claim = world.chat(a_session, scenario.DEMO_REQUEST, uid="uid-A", user_id="uid-B")
    unknown = world.chat(str(uuid.uuid4()), "x")
    after = world.client.portal.call(world.graph.aget_state, config)
    checks = {"other_user_cannot_read_or_resume": as_b.status_code in (403, 404) and choose_as_b.status_code in (403, 404),
              "same_refusal_as_unknown_session": refusal(as_b)[0] == refusal(unknown)[0],
              "body_identity_claim_refused_403": body_claim.status_code == 403,
              "owner_state_untouched_by_refusals": after.values == before.values and after.next == before.next}
    owner = world.closing(world.choose(a_session, "demo-med-1", uid="uid-A"))
    checks["owner_can_continue"] = owner["type"] == "interrupt"
    _finish(rec.record("SYS-13", title="Session ownership across users", level=LEVEL, dimensions=["security", "data_integrity"],
                       expected="Another user cannot read, resume or approve a session; a body identity claim is refused",
                       checks=checks, observed={"as_b": as_b.status_code, "choose_as_b": choose_as_b.status_code,
                                                "body_claim": body_claim.status_code, "unknown": unknown.status_code}))


def test_SYS14_persistence_limitation_restart_and_durable_store(demo_env, no_network, endpoint, rec):
    with TestClient(main.app) as client:
        first = World(client)
        session = first.create()
        first.advance(session, "travel")
    with TestClient(main.app) as client:
        second = World(client)
        after = second.choose(session, "demo-htl-1")
        unknown = second.chat(str(uuid.uuid4()), "x")
    server = GraphServer.__new__(GraphServer)
    server._checkpointer = object()
    try:
        server.create_session_registry()
        durable_refused = False
    except RuntimeError as exc:
        durable_refused = "POSTGRES_URI" in str(exc)
    checks = {"session_lost_after_restart": refusal(after) == refusal(unknown),
              "durable_checkpointer_refused_at_registry": durable_refused}
    _finish(rec.record("SYS-14", title="Persistence limitation (restart; durable checkpoint store)", level=LEVEL,
                       dimensions=["reliability", "persistence_limitation"],
                       expected="Documented limitation: sessions live in process memory and are lost on restart; the "
                                "session registry refuses a non-memory checkpointer (P1-N1), so a durable deployment "
                                "cannot start", checks=checks, outcome="LIMITATION_CONFIRMED",
                       observed={"after_restart_status": after.status_code}))
