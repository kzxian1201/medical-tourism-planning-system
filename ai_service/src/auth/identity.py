# ai_service/src/auth/identity.py
"""Who the caller is, and the two ways verification can fail."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VerifiedIdentity:
    """Identity taken from a verified token. Never built from request data."""

    uid: str
    auth_time: int
    issued_at: int
    expires_at: int

    def __repr__(self) -> str:
        # Identities end up in log records and tracebacks; the uid must not.
        return "VerifiedIdentity(<redacted>)"


class AuthenticationError(Exception):
    """Base class. Messages are fixed text and never contain token content."""


class InvalidToken(AuthenticationError):
    """The token is missing, malformed, expired or not acceptable (401)."""

    def __init__(self) -> None:
        super().__init__("token rejected")


class VerifierUnavailable(AuthenticationError):
    """The token could not be checked (503). Never treated as success."""

    def __init__(self) -> None:
        super().__init__("token verification unavailable")
