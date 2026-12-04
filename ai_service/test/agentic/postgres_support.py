# ai_service/test/agentic/postgres_support.py
"""Shared PostgreSQL test support for the authenticated API contract (final closure sprint, 2026-12-04).

Since the authentication programme, the API resolves every request through the session registry: the server issues
the session id (POST /sessions), the thread id is a separate server-side value, and an unknown or foreign session
gets one 404. With POSTGRES_URI set, the application pairs the PostgreSQL checkpointer with the durable
PostgresSessionRegistry, which needs the operator migration. The tests below run against a throwaway database only
(GOCARE_TEST_POSTGRES_URI), each in its own schema with the real migration applied; nothing is mocked except the
Firebase token check (the suite's compatibility identity: the uid named in the body, else "existing-suite-user").
"""
from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[3]
PG_URI = os.getenv("GOCARE_TEST_POSTGRES_URI", "")
MIGRATION = ROOT / "ai_service" / "migrations" / "session_registry" / "0001_create_session_registry.sql"
SUITE_UID = "existing-suite-user"


def conninfo(schema: str) -> str:
    sep = "&" if "?" in PG_URI else "?"
    return f"{PG_URI}{sep}options=-csearch_path%3D{schema}"


@contextmanager
def migrated_schema(prefix: str) -> Iterator[str]:
    """A fresh schema with the operator migration applied; yields its conninfo; dropped afterwards."""
    import psycopg
    name = f"{prefix}_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(PG_URI, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {name}")
    try:
        with psycopg.connect(conninfo(name), autocommit=True) as conn:
            conn.execute(MIGRATION.read_text(encoding="utf-8"))
        yield conninfo(name)
    finally:
        with psycopg.connect(PG_URI, autocommit=True) as conn:
            conn.execute(f"DROP SCHEMA {name} CASCADE")


def suite_identity(uid: str = SUITE_UID):
    from ai_service.src.auth import VerifiedIdentity
    return VerifiedIdentity(uid=uid, auth_time=1, issued_at=1, expires_at=2)


def issue_session(client, uid: str = SUITE_UID) -> str:
    """POST /sessions through the real endpoint and the real durable registry."""
    response = client.post("/sessions", json={"user_id": uid})
    assert response.status_code == 201, response.text
    return response.json()["session_id"]


def thread_of(client, session_id: str, uid: str = SUITE_UID) -> str:
    """The server-side thread id of an issued session (owner-scoped lookup)."""
    return client.app.state.session_registry.resolve(suite_identity(uid), session_id).thread_id


def point_app_at(monkeypatch, uri: str) -> None:
    """Point the application at a per-test schema of the opted-in throwaway database.

    The suite's isolation guard (ai_service/test/conftest.py) only lets the app use a PostgreSQL URI equal to the
    opt-in; the schema conninfo is the opted-in URI plus a search_path option, so both are set to it. A URI that
    does not derive from the original opt-in is refused here, so the guard's purpose is kept.
    """
    assert PG_URI and uri.startswith(PG_URI) and "search_path" in uri, "not a schema of the opted-in database"
    monkeypatch.setenv("GOCARE_TEST_POSTGRES_URI", uri)
    monkeypatch.setenv("POSTGRES_URI", uri)
