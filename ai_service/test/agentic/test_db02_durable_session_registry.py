# ai_service/test/agentic/test_db02_durable_session_registry.py
"""DB-02 (production-readiness sprint, 2026-12-04): durable session registry and restart recovery.

Before this sprint the session registry existed only in memory, so the server refused a PostgreSQL checkpointer
(AUTH-OD-06 / P1-N1) and no durable deployment could start. PostgresSessionRegistry now pairs with the
PostgreSQL checkpointer; the memory pair stays the default; any other pairing is still refused.

Offline part (always runs): pairing rules and TTL parsing.
PostgreSQL part: runs only when GOCARE_TEST_POSTGRES_URI points at a THROWAWAY database. Each test gets its own
schema (search_path), applies the operator migration file there, and drops it afterwards. Not SQLite, not a mock.
The restart journey runs three separate Python processes against the same database through the real FastAPI app
(demo mode: scripted agents, synthetic scenario, no provider call); only the token verification dependency is
replaced by the suite's test identity, never the registry.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import threading
import uuid
from datetime import timedelta
from pathlib import Path

import pytest

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.server import GraphServer
from ai_service.src.agentic.session_registry import (MemorySessionRegistry, SessionNotFound,
                                                     SessionSchemaMissing, session_ttl_from_env)
from ai_service.src.auth.identity import VerifiedIdentity

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / "ai_service" / "migrations" / "session_registry" / "0001_create_session_registry.sql"
ROLLBACK = ROOT / "ai_service" / "migrations" / "session_registry" / "0001_rollback.sql"
PG_URI = os.getenv("GOCARE_TEST_POSTGRES_URI", "")
needs_postgres = pytest.mark.skipif(not PG_URI, reason="set GOCARE_TEST_POSTGRES_URI to a throwaway database")

ALICE = VerifiedIdentity(uid="db02-alice", auth_time=1, issued_at=1, expires_at=2)
BOB = VerifiedIdentity(uid="db02-bob", auth_time=1, issued_at=1, expires_at=2)


# -- offline --------------------------------------------------------------------------------------------------

def _server(checkpointer, uri=""):
    server = GraphServer.__new__(GraphServer)
    server._checkpointer, server._registry = checkpointer, None
    server.config = AppConfig()
    server.config.storage.postgres_uri = uri
    return server


def test_memory_checkpointer_still_gets_the_memory_registry():
    from langgraph.checkpoint.memory import MemorySaver
    # conftest swaps in the suite's CompatibilityRegistry, a MemorySessionRegistry subclass
    assert isinstance(_server(MemorySaver()).create_session_registry(), MemorySessionRegistry)


@pytest.mark.parametrize("checkpointer", [object(), None, "postgres"])
def test_any_other_pairing_is_still_refused(checkpointer):
    with pytest.raises(RuntimeError, match="POSTGRES_URI"):
        _server(checkpointer, uri="postgresql://unused").create_session_registry()


@pytest.mark.parametrize("raw, expected", [("", None), ("  ", None), ("24", timedelta(hours=24)),
                                           ("0.5", timedelta(minutes=30))])
def test_ttl_parsing(monkeypatch, raw, expected):
    monkeypatch.setenv("GOCARE_SESSION_TTL_HOURS", raw)
    assert session_ttl_from_env() == expected


@pytest.mark.parametrize("raw", ["0", "-1", "abc", "nan", "inf"])
def test_ttl_rejects_non_positive_or_non_numeric(monkeypatch, raw):
    monkeypatch.setenv("GOCARE_SESSION_TTL_HOURS", raw)
    with pytest.raises(ValueError):
        session_ttl_from_env()


def test_migration_stores_only_identifiers_timestamps_and_status():
    import re
    sql = MIGRATION.read_text(encoding="utf-8")
    body = re.search(r"CREATE TABLE gowell_session \((.*?)\);", sql, re.S).group(1)
    columns = [line.split()[0] for line in body.splitlines()
               if line.strip() and not line.strip().startswith(("PRIMARY", "CHECK"))]
    assert columns == ["owner_uid", "session_id", "thread_id", "created_at", "status", "status_changed_at"]


# -- PostgreSQL (throwaway database) ------------------------------------------------------------------------

def _conninfo(schema: str) -> str:
    sep = "&" if "?" in PG_URI else "?"
    return f"{PG_URI}{sep}options=-csearch_path%3D{schema}"


@pytest.fixture
def schema():
    import psycopg
    name = f"db02_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(PG_URI, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {name}")
    yield name
    with psycopg.connect(PG_URI, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA {name} CASCADE")


def _migrate(schema: str, path: Path = MIGRATION) -> None:
    import psycopg
    with psycopg.connect(_conninfo(schema), autocommit=True) as conn:
        conn.execute(path.read_text(encoding="utf-8"))


def _registry(schema: str, ttl=None):
    from ai_service.src.agentic.session_registry import PostgresSessionRegistry
    return PostgresSessionRegistry(_conninfo(schema), ttl=ttl)


@needs_postgres
def test_startup_refuses_without_the_operator_migration(schema):
    with pytest.raises(SessionSchemaMissing, match="0001_create_session_registry.sql"):
        _registry(schema)


@needs_postgres
def test_create_resolve_list_and_survive_a_new_registry_instance(schema):
    _migrate(schema)
    first = _registry(schema)
    handle = first.create(ALICE)
    assert first.resolve(ALICE, handle.session_id).thread_id == handle.thread_id
    assert first.list_owned(ALICE) == [handle.session_id]
    first.close()
    second = _registry(schema)                                     # "restart": new pool, new process key
    again = second.resolve(ALICE, handle.session_id)
    assert (again.session_id, again.thread_id) == (handle.session_id, handle.thread_id)
    assert again.reference != handle.reference                     # log reference is per process only
    second.close()


@needs_postgres
def test_user_isolation_unknown_and_malformed_ids_get_one_answer(schema):
    _migrate(schema)
    reg = _registry(schema)
    handle = reg.create(ALICE)
    for who, sid in ((BOB, handle.session_id), (ALICE, str(uuid.uuid4())), (ALICE, ""),
                     (ALICE, handle.thread_id), (ALICE, "' OR 1=1 --")):
        with pytest.raises(SessionNotFound):
            reg.resolve(who, sid)
    with pytest.raises(SessionNotFound):
        reg.resolve(ALICE, 123)                                     # type: ignore[arg-type]
    assert reg.list_owned(BOB) == []
    with pytest.raises(TypeError):
        reg.create({"uid": "db02-alice"})                          # type: ignore[arg-type]
    reg.close()


@needs_postgres
def test_deleted_and_expired_sessions_are_not_found(schema):
    import psycopg
    _migrate(schema)
    reg = _registry(schema, ttl=timedelta(hours=1))
    kept, deleted, old = reg.create(ALICE), reg.create(ALICE), reg.create(ALICE)
    assert reg.mark_deleted(BOB, deleted.session_id) is False      # another owner cannot delete it
    assert reg.mark_deleted(ALICE, deleted.session_id) is True
    assert reg.mark_deleted(ALICE, deleted.session_id) is False    # idempotent
    with psycopg.connect(_conninfo(schema), autocommit=True) as conn:
        conn.execute("UPDATE gowell_session SET created_at = now() - interval '2 hours' WHERE session_id = %s",
                     (old.session_id,))
    for gone in (deleted, old):
        with pytest.raises(SessionNotFound):
            reg.resolve(ALICE, gone.session_id)
    assert reg.list_owned(ALICE) == [kept.session_id]
    reg.close()


@needs_postgres
def test_constraint_violation_rolls_back_and_leaves_no_partial_row(schema):
    import psycopg
    _migrate(schema)
    reg = _registry(schema)
    handle = reg.create(ALICE)
    with psycopg.connect(_conninfo(schema)) as conn:
        with pytest.raises(psycopg.errors.UniqueViolation):
            with conn.transaction():
                conn.execute("INSERT INTO gowell_session (owner_uid, session_id, thread_id) VALUES (%s,%s,%s)",
                             ("db02-bob", str(uuid.uuid4()), str(uuid.uuid4())))
                conn.execute("INSERT INTO gowell_session (owner_uid, session_id, thread_id) VALUES (%s,%s,%s)",
                             ("db02-bob", handle.session_id, str(uuid.uuid4())))
    assert reg.list_owned(BOB) == []                                # the whole transaction rolled back
    reg.close()


@needs_postgres
def test_concurrent_creates_are_all_distinct_and_resolvable(schema):
    _migrate(schema)
    reg = _registry(schema)
    handles, errors = [], []

    def work():
        try:
            handles.append(reg.create(ALICE))
        except Exception as exc:                                    # noqa: BLE001 - collected
            errors.append(exc)
    threads = [threading.Thread(target=work) for _ in range(24)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors and len({h.session_id for h in handles}) == 24
    assert sorted(reg.list_owned(ALICE)) == sorted(h.session_id for h in handles)
    reg.close()


@needs_postgres
def test_rollback_file_removes_the_registry(schema):
    _migrate(schema)
    _migrate(schema, ROLLBACK)
    with pytest.raises(SessionSchemaMissing):
        _registry(schema)


STEP = textwrap.dedent('''
    import json, sys
    from fastapi.testclient import TestClient
    from ai_service.main import app, _card_ids
    from ai_service.src.agentic.demo.scenario import DEMO_REQUEST, demo_profile
    from ai_service.src.agentic.session_registry import PostgresSessionRegistry
    from ai_service.src.auth import current_identity
    from auth_support import compatibility_identity       # the token check only; the registry is the real one
    app.dependency_overrides[current_identity] = compatibility_identity

    action, session, uid = sys.argv[1], sys.argv[2], sys.argv[3]
    out = {}
    with TestClient(app) as client:
        out["durable_registry"] = isinstance(client.app.state.session_registry, PostgresSessionRegistry)
        if action == "create":
            r = client.post("/sessions", json={"user_id": uid})
            out["status"], session = r.status_code, r.json().get("session_id")
            out["session_id"] = session
            action = "start"
        text = {"start": DEMO_REQUEST, "status": "where are we?"}.get(action) or \\
            json.dumps({"type": "select", "selected_id": action})
        body = {"session_id": session, "user_id": uid, "user_input": text,
                "session_state": {"user_profile": demo_profile()}}
        with client.stream("POST", "/chat/stream", json=body) as response:
            out["stream_status"] = response.status_code
            lines = [l[6:] for l in response.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
        if lines:
            last = json.loads(lines[-1])
            out["closing_type"] = last["type"]
            if last["type"] == "interrupt":
                from ai_service.src.agentic.models.api import InterruptPayload
                payload = InterruptPayload.model_validate(last["data"])
                out["planning_type"] = payload.planning_type
                out["card_ids"] = _card_ids(payload)
    print("RESULT " + json.dumps(out))
''')


def _step(schema, action, session, uid):
    env = {**os.environ, "POSTGRES_URI": _conninfo(schema), "GOCARE_DEMO_MODE": "on", "GOCARE_RUN_REPORTS": "0",
           "GOCARE_FIREBASE_PROJECT_ID": "demo-gowell",
           "PYTHONPATH": os.pathsep.join([str(ROOT), str(Path(__file__).parent), os.environ.get("PYTHONPATH", "")])}
    proc = subprocess.run([sys.executable, "-c", STEP, action, session, uid], cwd=ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    lines = [l for l in proc.stdout.splitlines() if l.startswith("RESULT ")]
    assert proc.returncode == 0 and lines, (proc.stdout[-2000:], proc.stderr[-3000:])
    return json.loads(lines[-1][len("RESULT "):])


@needs_postgres
def test_a_paused_authenticated_session_resumes_after_real_process_restarts(schema):
    _migrate(schema)
    first = _step(schema, "create", "-", "db02-alice")              # process 1: create + run to first pause
    assert first["durable_registry"] is True and first["status"] == 201
    assert first["closing_type"] == "interrupt" and first["planning_type"] == "medical_plans"
    session, chosen = first["session_id"], first["card_ids"][0]

    intruder = _step(schema, chosen, session, "db02-bob")           # process 2: another user, same session id
    assert intruder["stream_status"] == 404 and "closing_type" not in intruder

    second = _step(schema, chosen, session, "db02-alice")           # process 3: owner resumes after restart
    assert second["stream_status"] == 200
    assert second["closing_type"] == "interrupt" and second["planning_type"] == "travel_arrangements"

    unknown = _step(schema, "start", str(uuid.uuid4()), "db02-alice")   # never issued: not found
    assert unknown["stream_status"] == 404


# -- health: session store component (no detail leaks) ---------------------------------------------------------
def test_health_reports_memory_store_and_unavailable_store_without_detail(monkeypatch):
    from ai_service import main as m

    class Down:
        def ping(self):
            raise RuntimeError("connection to postgresql://user:secret@10.0.0.5 failed")
    monkeypatch.setattr(m.app.state, "session_registry", MemorySessionRegistry(), raising=False)
    assert m._session_store_state() == "memory"
    monkeypatch.setattr(m.app.state, "session_registry", Down(), raising=False)
    assert m._session_store_state() == "unavailable"
    monkeypatch.setattr(m.app.state, "session_registry", None, raising=False)
    assert m._session_store_state() == "not_ready"


@needs_postgres
def test_durable_store_ping(schema):
    _migrate(schema)
    reg = _registry(schema)
    assert reg.ping() is True
    reg.close()
