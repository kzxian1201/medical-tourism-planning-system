# ai_service/src/agentic/session_registry.py
"""Which verified user owns which planning session, and its internal thread id.

The lookup key is (verified uid, public session id), so a record of another user
cannot match: there is no function that finds a session by its id alone.

In memory, for one process (AUTH-OD-06). Every session is lost on restart, and
several workers would each have their own registry.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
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
