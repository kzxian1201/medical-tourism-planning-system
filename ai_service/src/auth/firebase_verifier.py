# ai_service/src/auth/firebase_verifier.py
"""Firebase ID token verification through the Admin SDK, without credentials.

The SDK checks signature, key id, algorithm, audience, issuer, subject, issue
and expiry time. This wrapper adds what it does not (observed on 7.4.0):
- it accepts unsigned tokens while the emulator variable is set;
- it does not check auth_time, and a non-finite exp never expires;
- malformed times and payloads escape as TypeError or AttributeError;
- an unreadable certificate response is reported as an invalid token.

Revocation is not checked (AUTH-OD-03, provisional, local demo only): a token of
a disabled or deleted account is accepted until it expires.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import Any, Protocol

import firebase_admin
from firebase_admin import auth as firebase_auth
from google.auth.credentials import AnonymousCredentials

from .identity import InvalidToken, VerifiedIdentity, VerifierUnavailable
from .settings import AuthSettings, emulator_configured

logger = logging.getLogger("auth")

MAX_TOKEN_CHARS = 8192
MAX_UID_CHARS = 128


class TokenVerifier(Protocol):
    async def verify(self, token: str) -> VerifiedIdentity:
        """Raise InvalidToken or VerifierUnavailable; never return on doubt."""


def _is_time(value: Any) -> bool:
    return type(value) is int and value > 0


class FirebaseTokenVerifier:
    def __init__(self, settings: AuthSettings):
        self._settings = settings
        # An explicit credential and explicit options: nothing is looked up in
        # the environment, in files or on a metadata server.
        self._app = firebase_admin.initialize_app(
            AnonymousCredentials(),
            {"projectId": settings.project_id, "httpTimeout": settings.http_timeout_seconds},
            name=f"gocare-auth-{uuid.uuid4().hex}",
        )

    async def verify(self, token: str) -> VerifiedIdentity:
        # The SDK fetches certificates with blocking I/O.
        return await asyncio.to_thread(self._verify, token)

    def close(self) -> None:
        firebase_admin.delete_app(self._app)

    def _verify(self, token: str) -> VerifiedIdentity:
        if emulator_configured():
            logger.error("Authentication refused: the emulator variable is set")
            raise VerifierUnavailable()
        if not isinstance(token, str) or not token or len(token) > MAX_TOKEN_CHARS:
            raise InvalidToken()

        # Failures are raised outside the except blocks: SDK messages can contain
        # the token, so they must not survive as the context of our exception.
        claims, unavailable = None, False
        try:
            claims = firebase_auth.verify_id_token(
                token, app=self._app, check_revoked=False,
                clock_skew_seconds=self._settings.clock_skew_seconds,
            )
        except firebase_auth.CertificateFetchError:
            unavailable = True
        except firebase_auth.InvalidIdTokenError as exc:
            # The token was parsed before the certificates, and its parse errors
            # have another type, so this is the certificate response.
            unavailable = isinstance(exc.cause, (json.JSONDecodeError, UnicodeDecodeError))
        except Exception:
            # Anything unexpected leaves claims empty and is denied below.
            pass

        if emulator_configured():
            # Set while the token was being checked: the result proves nothing.
            logger.error("Authentication refused: the emulator variable is set")
            raise VerifierUnavailable()
        if unavailable:
            logger.warning("Token verification unavailable: certificates could not be read")
            raise VerifierUnavailable()
        return self._identity(claims)

    def _identity(self, claims: Any) -> VerifiedIdentity:
        s = self._settings
        if not isinstance(claims, dict):
            raise InvalidToken()
        uid, auth_time, iat, exp = (claims.get(k) for k in ("sub", "auth_time", "iat", "exp"))
        now = time.time()
        acceptable = (
            isinstance(uid, str) and 0 < len(uid) <= MAX_UID_CHARS and uid == uid.strip()
            and claims.get("aud") == s.project_id
            and claims.get("iss") == f"https://securetoken.google.com/{s.project_id}"
            and _is_time(auth_time) and _is_time(iat) and _is_time(exp)
            and iat <= now + s.clock_skew_seconds
            and auth_time <= now + s.clock_skew_seconds
            and exp > now - s.clock_skew_seconds
        )
        if not acceptable:
            raise InvalidToken()
        return VerifiedIdentity(uid=uid, auth_time=auth_time, issued_at=iat, expires_at=exp)
