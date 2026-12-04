# ai_service/test/agentic/test_r2b_persistence_and_api.py
"""R2-b: old paused sessions through the real API, and through real Postgres.

"Old" means the travel PASS was saved before verdicts recorded which flight
and hotel they were for. That is reproduced byte-for-byte by saving the
verdict without the two id keys (the serializer stores `model_dump()`), not
by building a verdict object with the ids set to None.

The Postgres tests run only when GOCARE_TEST_POSTGRES_URI points at a
throwaway database. They use the production construction
(GraphServer -> AsyncPostgresSaver with our serializer) and restart the
server between steps. MemorySaver results say nothing about Postgres, so
when these are skipped, Postgres persistence is simply not tested.
"""
import json
import os
import uuid
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from ai_service.src.agentic.models.api import StreamEvent
from ai_service.src.agentic.models.common import WorkflowStatus
from ai_service.src.agentic.models.verification import VerificationDecision, VerificationVerdict, is_pass_for
from test_graph_flow import agents  # noqa: F401  (fixture)
from test_r2b_verified_selection import verified_pairs  # noqa: F401  (fixture)

PAIR_KEYS = ("verified_flight_id", "verified_accommodation_id")
PG_URI = os.getenv("GOCARE_TEST_POSTGRES_URI", "")
needs_postgres = pytest.mark.skipif(not PG_URI, reason="set GOCARE_TEST_POSTGRES_URI to a throwaway database")

EVENTS = TypeAdapter(StreamEvent)
PROFILE = {"originCity": "Jakarta", "departureDate": "2026-12-01", "estimatedBudget": 5000,
           # So the logistics department really runs when it is reached.
           "dietaryNeeds": ["Halal"]}
# S6-B1: PROFILE plus synthetic trip dates that pass the medical recovery check;
# the send()/_start() flows below all go past travel verification.
DATED_PROFILE = {**PROFILE, "returnDate": "2026-12-20", "treatmentDate": "2026-12-03"}


@contextmanager
def saved_as_before_r2b(monkeypatch):
    """Verdicts saved inside this block have no flight/hotel ids, like pre-R2-b checkpoints."""
    real_dump = VerificationVerdict.model_dump

    def legacy_dump(self, *args, **kwargs):
        data = real_dump(self, *args, **kwargs)
        for key in PAIR_KEYS:
            data.pop(key, None)
        return data

    with monkeypatch.context() as patch:
        patch.setattr(VerificationVerdict, "model_dump", legacy_dump)
        yield


def send(client, session, text):
    body = {"session_id": session, "user_input": text, "session_state": {"user_profile": DATED_PROFILE}}
    with client.stream("POST", "/chat/stream", json=body) as response:
        assert response.status_code == 200
        lines = [l[6:] for l in response.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
    return [EVENTS.validate_python(json.loads(l)) for l in lines]


def state_of(client, session):
    # On the client's own event loop: the Postgres pool belongs to it.
    graph = client.app.state.graph_server.graph
    return client.portal.call(graph.aget_state, {"configurable": {"thread_id": session}})


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    monkeypatch.delenv("POSTGRES_URI", raising=False)
    from ai_service.main import app
    return app


def pause_old_session(client, session, monkeypatch):
    with saved_as_before_r2b(monkeypatch):
        send(client, session, "I need a knee replacement in Malaysia")
        closing = send(client, session, json.dumps({"type": "select", "selected_id": "kl-1"}))[-1]
    assert closing.type == "interrupt" and closing.data.planning_type == "travel_arrangements"


def assert_old_verdict(snapshot):
    verdict = snapshot.values["travel_verification"]
    assert isinstance(verdict, VerificationVerdict)
    assert verdict.decision is VerificationDecision.PASS
    assert (verdict.verified_flight_id, verdict.verified_accommodation_id) == (None, None)
    assert not is_pass_for(verdict, snapshot.values["final_selected_flight"],
                           snapshot.values["final_selected_accommodation"])


def bound_pair(snapshot):
    v = snapshot.values["travel_verification"]
    return v.decision, v.verified_flight_id, v.verified_accommodation_id


# ---------------------------------------------------------------------------
# HTTP / SSE, in-memory checkpoints (runs in CI)
# ---------------------------------------------------------------------------

def test_http_select_on_old_session_reverifies_then_proceeds(api, monkeypatch, agents, verified_pairs):
    session = f"r2b-http-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        pause_old_session(client, session, monkeypatch)
        assert_old_verdict(state_of(client, session))
        checks_before = len(verified_pairs)

        # The user picks the hotel shown (a structured choice). Free text at this
        # pause only holds and re-checks nothing (P0-1 Q1; see
        # test_r3_hitl_input.py::test_R1_free_text_on_a_legacy_pause_without_pair_ids_holds).
        events = send(client, session, json.dumps({"type": "select", "selected_id": "h-1"}))
        snapshot = state_of(client, session)

        assert agents.logistics.calls == 0                                   # did not enter logistics
        assert events[-1].type == "interrupt"                                # did not silently end
        assert events[-1].data.planning_type == "travel_arrangements"        # back at the same choice
        assert {o.id for o in events[-1].data.output} >= {"fl-1", "h-1"}
        assert verified_pairs[checks_before:] == [("fl-1", "h-1")]           # checked again
        assert agents.travel.calls == 1                                      # not re-planned
        assert bound_pair(snapshot) == (VerificationDecision.PASS, "fl-1", "h-1")
        assert snapshot.next == ("logistics_dept",)

        # Approving the now-verified pair goes on into logistics as normal.
        events = send(client, session, json.dumps({"type": "select", "selected_id": "h-1"}))
        assert agents.logistics.calls == 1
        assert events[-1].type == "interrupt" and events[-1].data.planning_type == "travel_logistics"


def test_http_old_session_whose_recheck_fails_gets_a_retry_prompt(api, monkeypatch, agents, verified_pairs):
    session = f"r2b-http-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        pause_old_session(client, session, monkeypatch)

        async def times_out(**_):
            raise TimeoutError("verifier model timed out")
        agents.verifier.verify_plan = times_out

        # The re-check is reached by picking the hotel shown (a structured choice);
        # free text would only hold (P0-1 Q1).
        events = send(client, session, json.dumps({"type": "select", "selected_id": "h-1"}))
        snapshot = state_of(client, session)

    assert agents.logistics.calls == 0
    closing = events[-1]
    assert closing.type == "interrupt" and closing.data.planning_type == "travel_arrangements"
    assert "retry the verification" in closing.data.message.lower()
    assert "nothing has been approved" in closing.data.message.lower()
    assert snapshot.next == ()
    assert snapshot.values["travel_verification"].decision is VerificationDecision.INCOMPLETE


# ---------------------------------------------------------------------------
# Real Postgres, production checkpointer, restart between steps
# ---------------------------------------------------------------------------

@pytest.fixture
def postgres_env(monkeypatch):
    monkeypatch.setenv("POSTGRES_URI", PG_URI)
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")


async def _server():
    from ai_service.src.agentic.config import AppConfig
    from ai_service.src.agentic.graph.server import GraphServer
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    server = GraphServer(AppConfig.from_env())
    await server.initialize()
    assert isinstance(server._checkpointer, AsyncPostgresSaver)   # really Postgres, not the fallback
    return server


async def _stored_verdict_blobs(thread_id):
    import psycopg
    async with await psycopg.AsyncConnection.connect(PG_URI) as conn:
        rows = await (await conn.execute(
            "select blob from checkpoint_blobs where thread_id = %s and channel = 'travel_verification'",
            (thread_id,))).fetchall()
    return [bytes(r[0]) for r in rows if r[0] is not None]


async def _drive(graph, thread_id, graph_input):
    config = {"configurable": {"thread_id": thread_id, "max_retries": 1}}
    nodes = []
    async for chunk in graph.astream(graph_input, config, stream_mode="updates"):
        nodes += [n for n, u in chunk.items() if n != "__interrupt__" and u]
    return nodes, await graph.aget_state(config)


def _start():
    from langchain_core.messages import HumanMessage
    from ai_service.src.agentic.models import UserProfile
    profile = UserProfile.from_legacy({"user_id": "u1", "session_id": "s1", "nationality": "Indonesian",
                                       **DATED_PROFILE})
    return {"messages": [HumanMessage(content="knee replacement")], "user_input": "knee replacement",
            "user_profile": profile}


@needs_postgres
@pytest.mark.asyncio
async def test_postgres_old_verdict_round_trip_is_rejected_and_recoverable(postgres_env, monkeypatch, agents):
    from types import SimpleNamespace
    from ai_service.main import _redo
    thread = f"r2b-pg-{uuid.uuid4().hex}"
    config = {"configurable": {"thread_id": thread, "max_retries": 1}}

    server = await _server()
    with saved_as_before_r2b(monkeypatch):
        await _drive(server.graph, thread, _start())
        _, snapshot = await _drive(server.graph, thread, None)
    assert snapshot.next == ("logistics_dept",)
    await server.shutdown()

    # The bytes in Postgres really are the old format.
    blobs = await _stored_verdict_blobs(thread)
    assert blobs and not any(key.encode() in b for b in blobs for key in PAIR_KEYS)

    # Restart: new pool, new saver, new graph.
    server = await _server()
    snapshot = await server.graph.aget_state(config)
    assert snapshot.next == ("logistics_dept",)
    assert_old_verdict(snapshot)

    # Bare resume straight into logistics: stopped at the entry check.
    nodes, snapshot = await _drive(server.graph, thread, None)
    assert agents.logistics.calls == 0
    assert "close_early" in nodes and "finalize" not in nodes
    assert snapshot.next == ()
    assert snapshot.values["workflow"].status == WorkflowStatus.NEEDS_REVIEW
    assert snapshot.values["travel_verification"].decision is VerificationDecision.INCOMPLETE

    # Retry the verification, then restart again before going on.
    await _redo(SimpleNamespace(graph=server.graph), config, "travel_dept", None)
    _, snapshot = await _drive(server.graph, thread, None)
    assert bound_pair(snapshot) == (VerificationDecision.PASS, "fl-1", "h-1")
    assert agents.travel.calls == 1
    await server.shutdown()

    server = await _server()
    snapshot = await server.graph.aget_state(config)
    assert is_pass_for(snapshot.values["travel_verification"], snapshot.values["final_selected_flight"],
                       snapshot.values["final_selected_accommodation"])
    nodes, snapshot = await _drive(server.graph, thread, None)
    assert agents.logistics.calls == 1
    assert snapshot.next == ("finalize",)
    await server.shutdown()


@needs_postgres
@pytest.mark.asyncio
async def test_postgres_current_verdict_round_trip_keeps_its_pair(postgres_env, agents):
    # Control for the test above: a verdict saved by current code keeps its
    # ids through Postgres, so the old-format result is not an artefact of
    # the store dropping fields.
    thread = f"r2b-pg-{uuid.uuid4().hex}"
    server = await _server()
    await _drive(server.graph, thread, _start())
    await _drive(server.graph, thread, None)
    await server.shutdown()

    blobs = await _stored_verdict_blobs(thread)
    assert any(all(key.encode() in b for key in PAIR_KEYS) for b in blobs)

    server = await _server()
    snapshot = await server.graph.aget_state({"configurable": {"thread_id": thread}})
    assert bound_pair(snapshot) == (VerificationDecision.PASS, "fl-1", "h-1")
    await server.shutdown()


@needs_postgres
def test_postgres_http_select_after_restart_reverifies(postgres_env, monkeypatch, agents, verified_pairs):
    # Full production path: SSE endpoint, Postgres checkpoints, and an app
    # restart (lifespan shutdown and start) between pausing and continuing.
    # Continuing is a structured choice; free text would only hold (P0-1 Q1).
    # Final closure (2026-12-04): ported to the authenticated API contract. The session is issued by the server
    # (POST /sessions) and lives in the durable PostgreSQL registry (operator migration applied to a fresh schema);
    # checkpoints are read by the server-side thread id. Every original assertion below is unchanged.
    from ai_service.main import app
    from postgres_support import issue_session, migrated_schema, point_app_at, thread_of
    with migrated_schema("r2b") as uri:
        point_app_at(monkeypatch, uri)
        with TestClient(app) as client:
            session = issue_session(client)
            thread = thread_of(client, session)
            pause_old_session(client, session, monkeypatch)

        with TestClient(app) as client:                  # restarted service
            assert thread_of(client, session) == thread  # the registry survived the restart
            assert_old_verdict(state_of(client, thread))
            checks_before = len(verified_pairs)
            events = send(client, session, json.dumps({"type": "select", "selected_id": "h-1"}))
            snapshot = state_of(client, thread)

    assert agents.logistics.calls == 0
    assert events[-1].type == "interrupt" and events[-1].data.planning_type == "travel_arrangements"
    assert verified_pairs[checks_before:] == [("fl-1", "h-1")]
    assert bound_pair(snapshot) == (VerificationDecision.PASS, "fl-1", "h-1")
    assert snapshot.next == ("logistics_dept",)
