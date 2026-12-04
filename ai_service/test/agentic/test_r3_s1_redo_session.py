# ai_service/test/agentic/test_r3_s1_redo_session.py
"""S1: a redo for a session the server has no record of is rejected.

A browser can still show a paused plan after the server lost the session (an
in-memory checkpointer and a backend restart, or a deleted checkpoint). A redo
sent for that session used to write a new state into the empty thread and
answer with a paused step that has no options - a session that never existed.

The server has no record of a session when the checkpointer returns no
checkpoint for its thread: created_at, checkpoint_id and metadata are all None.
Every session that ran at least once has a checkpoint, so redo for real
sessions (paused or finished) is unchanged; the control tests below pin that.

Free text sent for an unknown session still starts a new plan: telling it apart
from a genuinely new session needs a client-side marker (S2, not approved yet).
"""
import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ai_service.main import REDO_FROM, InvalidDecision, _redo
from test_graph_flow import agents, app  # noqa: F401  (fixtures)
from test_r2b_persistence_and_api import api, state_of  # noqa: F401  (fixture)
from test_r3_hitl_input import GENERIC_ERROR, REQUEST, api_send, select_json

TARGETS = sorted(REDO_FROM)


def unknown_config():
    return {"configurable": {"thread_id": f"never-seen-{uuid.uuid4().hex}"}}


def has_no_checkpoint(snapshot):
    return (snapshot.created_at is None and snapshot.metadata is None
            and snapshot.config["configurable"].get("checkpoint_id") is None and not snapshot.values)


def says_session_not_found(message):
    text = message.lower()
    return "session" in text and "not found" in text


def agent_calls(agents):
    return agents.medical.calls, agents.travel.calls, agents.logistics.calls


# ---------------------------------------------------------------------------
# Unknown session: rejected, nothing written, no agent runs
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("extra", [None, "a cheaper hotel please"])
@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.asyncio
async def test_S1_1_redo_for_an_unknown_session_is_rejected_before_any_write(app, agents, target, extra):
    config = unknown_config()
    assert has_no_checkpoint(await app.aget_state(config))

    with pytest.raises(InvalidDecision) as rejected:
        await _redo(SimpleNamespace(graph=app), config, target, extra)

    assert says_session_not_found(str(rejected.value))
    assert has_no_checkpoint(await app.aget_state(config))      # no state, no paused step
    assert agent_calls(agents) == (0, 0, 0)


@pytest.mark.parametrize("target", TARGETS)
def test_S1_2_api_redo_for_an_unknown_session_returns_a_session_error(api, agents, target):
    session = f"s1-unknown-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        events = api_send(client, session, json.dumps({"type": "redo", "target_node": target}))
        snapshot = state_of(client, session)

    assert [e.type for e in events] == ["error"]                  # no interrupt, no status
    assert says_session_not_found(events[0].content)
    assert GENERIC_ERROR not in events[0].content               # the specific rejection, not a crash
    assert has_no_checkpoint(snapshot)
    assert agent_calls(agents) == (0, 0, 0)


def test_S1_3_an_invalid_target_is_still_reported_as_an_invalid_target(api, agents):
    # Order of checks: a target that can never be redone keeps its own message,
    # whether or not the session exists.
    session = f"s1-unknown-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        events = api_send(client, session, json.dumps({"type": "redo", "target_node": "nonsense"}))
        snapshot = state_of(client, session)

    assert [e.type for e in events] == ["error"]
    assert "can't be redone" in events[0].content
    assert has_no_checkpoint(snapshot)


# ---------------------------------------------------------------------------
# Controls: redo for sessions that exist is unchanged
# ---------------------------------------------------------------------------

def test_S1_4_api_redo_for_a_paused_session_still_reruns_the_step(api, agents):
    session = f"s1-paused-{uuid.uuid4().hex[:8]}"
    with TestClient(api) as client:
        api_send(client, session, REQUEST)
        api_send(client, session, select_json("kl-1"))              # now paused at the flight/hotel choice
        before = state_of(client, session)
        travel_runs = agents.travel.calls
        events = api_send(client, session, json.dumps({"type": "redo", "target_node": "travel_dept"}))
        after = state_of(client, session)

    assert before.next == ("logistics_dept",)
    assert events[-1].type == "interrupt"
    assert events[-1].data.planning_type == "travel_arrangements"
    assert agents.travel.calls == travel_runs + 1                # the step really ran again
    assert after.next == ("logistics_dept",)
    assert after.config["configurable"]["checkpoint_id"] != before.config["configurable"]["checkpoint_id"]


@pytest.mark.asyncio
async def test_S1_5_redo_for_a_session_with_state_is_not_treated_as_unknown(app, agents):
    from test_graph_flow import CONFIG, run, start
    await run(app, start(REQUEST))                               # paused at the medical choice
    assert (await app.aget_state(CONFIG)).created_at is not None

    await _redo(SimpleNamespace(graph=app), CONFIG, "medical_dept", None)

    snapshot = await app.aget_state(CONFIG)
    assert snapshot.next == ("medical_dept",)                    # set up to run the medical step again


# ---------------------------------------------------------------------------
# Same checks on the production checkpointer (Postgres), with server restarts.
# Run only when GOCARE_TEST_POSTGRES_URI points at a throwaway database.
# ---------------------------------------------------------------------------

from test_r2b_persistence_and_api import (  # noqa: E402,F401  (fixture)
    PG_URI, _drive, _server, _start, needs_postgres, postgres_env,
)


async def _checkpoint_rows(thread_id):
    import psycopg
    async with await psycopg.AsyncConnection.connect(PG_URI) as conn:
        counts = []
        for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            row = await (await conn.execute(f"select count(*) from {table} where thread_id = %s", (thread_id,))).fetchone()
            counts.append(row[0])
    return tuple(counts)


@needs_postgres
@pytest.mark.asyncio
async def test_S1_PG1_postgres_state_of_unknown_paused_and_finished_sessions(postgres_env, agents):
    server = await _server()
    unknown = f"s1-pg-unknown-{uuid.uuid4().hex}"
    paused = f"s1-pg-paused-{uuid.uuid4().hex}"
    finished = f"s1-pg-finished-{uuid.uuid4().hex}"
    await _drive(server.graph, paused, _start())                      # paused at the medical choice
    await _drive(server.graph, finished, _start())
    for _ in range(4):                                                # through travel, logistics, finalize
        _, snap = await _drive(server.graph, finished, None)
    await server.shutdown()

    server = await _server()                                          # restart: new pool, new saver
    states = {name: await server.graph.aget_state({"configurable": {"thread_id": t}})
              for name, t in (("unknown", unknown), ("paused", paused), ("finished", finished))}
    await server.shutdown()

    assert has_no_checkpoint(states["unknown"])
    assert await _checkpoint_rows(unknown) == (0, 0, 0)
    for name in ("paused", "finished"):
        s = states[name]
        assert s.created_at is not None and s.metadata is not None, name
        assert s.config["configurable"].get("checkpoint_id"), name
        assert s.values, name
    assert states["paused"].next == ("travel_dept",)
    assert states["finished"].next == ()
    assert states["finished"].values.get("final_proposal") is not None


@needs_postgres
@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.asyncio
async def test_S1_PG2_postgres_redo_for_an_unknown_session_writes_nothing(postgres_env, agents, target):
    thread = f"s1-pg-unknown-{uuid.uuid4().hex}"
    config = {"configurable": {"thread_id": thread}}
    server = await _server()
    with pytest.raises(InvalidDecision) as rejected:
        await _redo(SimpleNamespace(graph=server.graph), config, target, "a cheaper hotel please")
    snapshot = await server.graph.aget_state(config)
    await server.shutdown()

    assert says_session_not_found(str(rejected.value))
    assert has_no_checkpoint(snapshot)
    assert await _checkpoint_rows(thread) == (0, 0, 0)            # nothing written to Postgres
    assert agent_calls(agents) == (0, 0, 0)


@needs_postgres
def test_S1_PG3_postgres_api_redo_for_an_unknown_session_after_restart(postgres_env, agents, monkeypatch):
    # Final closure (2026-12-04): ported to the authenticated API contract (durable registry, operator migration on
    # a fresh schema). "Unknown" now has two real forms, and both are checked:
    #   - a session the server issued before the restart but that has no checkpoint: the original assertions hold
    #     unchanged (one error event saying the session was not found, nothing written, no agent run);
    #   - a session id the server never issued: refused at the API with one 404 before any graph access
    #     (the current contract; see test_auth_api and DB-02), nothing written, no agent run.
    from ai_service.main import app as pg_app
    from postgres_support import issue_session, migrated_schema, point_app_at, thread_of
    with migrated_schema("s1pg3") as uri:
        point_app_at(monkeypatch, uri)
        with TestClient(pg_app) as client:                            # a server run, then a restart
            session = issue_session(client)
        with TestClient(pg_app) as client:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
            assert isinstance(client.app.state.graph_server._checkpointer, AsyncPostgresSaver)   # not the fallback
            events = api_send(client, session, json.dumps({"type": "redo", "target_node": "logistics_dept"}))
            snapshot = state_of(client, thread_of(client, session))

            never_issued = str(uuid.uuid4())
            body = {"session_id": never_issued, "user_input": json.dumps({"type": "redo",
                                                                          "target_node": "logistics_dept"})}
            with client.stream("POST", "/chat/stream", json=body) as response:
                refused_status = response.status_code
                refused_events = [l for l in response.iter_lines() if l.startswith("data: ")]

    assert [e.type for e in events] == ["error"]                      # no status, interrupt or result
    assert says_session_not_found(events[0].content)
    assert has_no_checkpoint(snapshot)
    assert refused_status == 404 and refused_events == []
    assert agent_calls(agents) == (0, 0, 0)


@needs_postgres
@pytest.mark.asyncio
async def test_S1_PG4_postgres_redo_for_a_paused_session_after_restart_still_works(postgres_env, agents):
    thread = f"s1-pg-paused-{uuid.uuid4().hex}"
    config = {"configurable": {"thread_id": thread}}
    server = await _server()
    await _drive(server.graph, thread, _start())
    _, snap = await _drive(server.graph, thread, None)                # paused at the flight/hotel choice
    assert snap.next == ("logistics_dept",)
    await server.shutdown()

    server = await _server()                                          # restart before the redo
    before = await server.graph.aget_state(config)
    travel_runs = agents.travel.calls
    await _redo(SimpleNamespace(graph=server.graph), config, "travel_dept", None)
    _, after = await _drive(server.graph, thread, None)
    await server.shutdown()

    assert before.created_at is not None
    assert agents.travel.calls == travel_runs + 1                     # the travel step really ran again
    assert after.next == ("logistics_dept",)
    assert after.config["configurable"]["checkpoint_id"] != before.config["configurable"]["checkpoint_id"]
