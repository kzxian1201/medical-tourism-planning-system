# ai_service/src/agentic/session_registry.py
"""Which verified user owns which planning session, and its internal thread id.

The lookup key is (verified uid, public session id), so a record of another user
cannot match: there is no function that finds a session by its id alone.

In memory, for one process (AUTH-OD-06). Every session is lost on restart, and
several workers would each have their own registry. Since 2026-12-04 a durable
PostgreSQL registry (PostgresSessionRegistry, below) is used together with the
PostgreSQL checkpointer; the memory pair remains the default.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, List, Protocol, Tuple

from ..auth.identity import VerifiedIdentity


class SessionStatus(str, Enum):
    ACTIVE = "active"
    # Not used before the account lifecycle work; a session in either state is
    # already answered like one that does not exist.
    DELETING = "deleting"
    DELETED = "deleted"


class SessionNotFound(Exception):
    """Unknown, foreign or deleted: deliberately one error without details."""

    def __init__(self) -> None:
        super().__init__("session not found")


@dataclass(frozen=True, repr=False)
class SessionHandle:
    """An authorized session. The only source of a checkpointer thread id."""

    session_id: str
    thread_id: str
    # Safe for logs and report names; does not reveal either id.
    reference: str

    def __repr__(self) -> str:
        return f"SessionHandle(ref={self.reference})"


@dataclass(frozen=True, repr=False)
class _Record:
    owner_uid: str
    session_id: str
    thread_id: str
    created_at: datetime
    status: SessionStatus = SessionStatus.ACTIVE

    def __repr__(self) -> str:
        return f"_Record(status={self.status.value})"


class SessionRegistry(Protocol):
    def create(self, identity: VerifiedIdentity) -> SessionHandle: ...

    def resolve(self, identity: VerifiedIdentity, session_id: str) -> SessionHandle: ...

    def list_owned(self, identity: VerifiedIdentity) -> List[str]: ...


def _owner(identity: VerifiedIdentity) -> str:
    # Exact type: a dict, a request model or a plain uid is not an identity.
    if type(identity) is not VerifiedIdentity:
        raise TypeError("a verified identity is required")
    return identity.uid


class MemorySessionRegistry:
    def __init__(self) -> None:
        self._records: Dict[Tuple[str, str], _Record] = {}
        self._lock = threading.Lock()
        self._reference_key = secrets.token_bytes(32)

    def create(self, identity: VerifiedIdentity) -> SessionHandle:
        owner = _owner(identity)
        record = _Record(owner_uid=owner, session_id=str(uuid.uuid4()), thread_id=str(uuid.uuid4()),
                         created_at=datetime.now(timezone.utc))
        with self._lock:
            self._records[(owner, record.session_id)] = record
        return self._handle(record)

    def resolve(self, identity: VerifiedIdentity, session_id: str) -> SessionHandle:
        owner = _owner(identity)
        # A plain string only: anything else cannot be an id this registry issued.
        record = self._records.get((owner, session_id)) if type(session_id) is str else None
        if record is None or record.status is not SessionStatus.ACTIVE:
            raise SessionNotFound()
        return self._handle(record)

    def list_owned(self, identity: VerifiedIdentity) -> List[str]:
        owner = _owner(identity)
        with self._lock:
            return [r.session_id for r in self._records.values()
                    if r.owner_uid == owner and r.status is SessionStatus.ACTIVE]

    def _handle(self, record: _Record) -> SessionHandle:
        digest = hmac.new(self._reference_key, record.thread_id.encode(), hashlib.sha256).hexdigest()
        return SessionHandle(session_id=record.session_id, thread_id=record.thread_id, reference=digest[:16])


# -- Durable registry (production-readiness sprint, 2026-12-04) ------------------------------------------------
#
# The PostgreSQL counterpart of MemorySessionRegistry, used only together with the PostgreSQL checkpointer, so
# owners and plans are kept (or lost) together. Same contract: lookup only by (verified uid, session id); one
# error for unknown, foreign, deleted or expired; no lookup by session id alone. The schema is created by an
# operator (ai_service/migrations/session_registry/0001_create_session_registry.sql); the application only checks
# its version and refuses to start without it. Calls are short synchronous statements on a small pool.
# The log `reference` uses a per-process key, so it changes across restarts (it is for log correlation only).

SCHEMA_VERSION = 1


class SessionSchemaMissing(RuntimeError):
    """The durable registry's schema is absent or at another version."""


class PostgresSessionRegistry:
    def __init__(self, conninfo: str, *, ttl: "timedelta | None" = None, pool=None) -> None:
        from psycopg_pool import ConnectionPool

        self._pool = pool or ConnectionPool(conninfo=conninfo, min_size=1, max_size=5, open=True,
                                            kwargs={"autocommit": True})
        self._ttl = ttl
        self._reference_key = secrets.token_bytes(32)
        self._check_schema()

    def _check_schema(self) -> None:
        with self._pool.connection() as conn:
            try:
                row = conn.execute("SELECT max(version) FROM gowell_session_schema").fetchone()
            except Exception as exc:                                   # noqa: BLE001 - one clear startup error
                raise SessionSchemaMissing(
                    "The durable session registry schema is missing: an operator must apply "
                    "ai_service/migrations/session_registry/0001_create_session_registry.sql") from exc
        if not row or row[0] != SCHEMA_VERSION:
            raise SessionSchemaMissing(f"session registry schema version {row[0] if row else None} "
                                       f"is not the expected {SCHEMA_VERSION}")

    def create(self, identity: VerifiedIdentity) -> SessionHandle:
        owner = _owner(identity)
        record = _Record(owner_uid=owner, session_id=str(uuid.uuid4()), thread_id=str(uuid.uuid4()),
                         created_at=datetime.now(timezone.utc))
        with self._pool.connection() as conn:
            conn.execute("INSERT INTO gowell_session (owner_uid, session_id, thread_id, created_at) "
                         "VALUES (%s, %s, %s, %s)",
                         (record.owner_uid, record.session_id, record.thread_id, record.created_at))
        return self._handle(record)

    def resolve(self, identity: VerifiedIdentity, session_id: str) -> SessionHandle:
        owner = _owner(identity)
        if type(session_id) is not str:
            raise SessionNotFound()
        with self._pool.connection() as conn:
            row = conn.execute("SELECT owner_uid, session_id, thread_id, created_at, status FROM gowell_session "
                               "WHERE owner_uid = %s AND session_id = %s", (owner, session_id)).fetchone()
        if row is None:
            raise SessionNotFound()
        record = _Record(owner_uid=row[0], session_id=row[1], thread_id=row[2], created_at=row[3],
                         status=SessionStatus(row[4]))
        if record.status is not SessionStatus.ACTIVE or self._expired(record):
            raise SessionNotFound()
        return self._handle(record)

    def list_owned(self, identity: VerifiedIdentity) -> List[str]:
        owner = _owner(identity)
        with self._pool.connection() as conn:
            rows = conn.execute("SELECT session_id, created_at FROM gowell_session WHERE owner_uid = %s "
                                "AND status = 'active' ORDER BY created_at", (owner,)).fetchall()
        return [sid for sid, created in rows if not self._expired_at(created)]

    def mark_deleted(self, identity: VerifiedIdentity, session_id: str) -> bool:
        """Owner-scoped soft delete (retention/erasure jobs). False when nothing of this owner matched."""
        owner = _owner(identity)
        if type(session_id) is not str:
            return False
        with self._pool.connection() as conn:
            cur = conn.execute("UPDATE gowell_session SET status = 'deleted', status_changed_at = now() "
                               "WHERE owner_uid = %s AND session_id = %s AND status <> 'deleted'",
                               (owner, session_id))
            return cur.rowcount == 1

    def ping(self, timeout: float = 2.0) -> bool:
        """Liveness of the store for /health: one SELECT 1 within `timeout` seconds."""
        with self._pool.connection(timeout=timeout) as conn:
            return conn.execute("SELECT 1").fetchone() == (1,)

    def close(self) -> None:
        self._pool.close()

    def _expired(self, record: _Record) -> bool:
        return self._expired_at(record.created_at)

    def _expired_at(self, created_at: datetime) -> bool:
        return self._ttl is not None and datetime.now(timezone.utc) - created_at > self._ttl

    def _handle(self, record: _Record) -> SessionHandle:
        digest = hmac.new(self._reference_key, record.thread_id.encode(), hashlib.sha256).hexdigest()
        return SessionHandle(session_id=record.session_id, thread_id=record.thread_id, reference=digest[:16])


def session_ttl_from_env() -> "timedelta | None":
    """GOCARE_SESSION_TTL_HOURS: a positive number of hours after which a session is answered as not found.
    Unset (the default) keeps today's behaviour: no expiry. The value is an owner retention decision."""
    import os
    raw = os.getenv("GOCARE_SESSION_TTL_HOURS", "").strip()
    if not raw:
        return None
    try:
        hours = float(raw)
    except ValueError:
        raise ValueError("GOCARE_SESSION_TTL_HOURS must be a positive number of hours") from None
    if not hours > 0 or hours != hours or hours == float("inf"):
        raise ValueError("GOCARE_SESSION_TTL_HOURS must be a positive number of hours")
    return timedelta(hours=hours)
