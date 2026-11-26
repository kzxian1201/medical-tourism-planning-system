# ai_service/src/auth/dependency.py
"""FastAPI dependency: the verified caller, or 401 / 503."""
from __future__ import annotations

from fastapi import HTTPException, Request

from .identity import InvalidToken, VerifiedIdentity, VerifierUnavailable

SIGN_IN_MESSAGE = "Sign in again to continue."
UNAVAILABLE_MESSAGE = "The service is temporarily unavailable."


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail=SIGN_IN_MESSAGE, headers={"WWW-Authenticate": "Bearer"})


def _unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail=UNAVAILABLE_MESSAGE)


def bearer_token(request: Request) -> str:
    """The token from exactly one `Authorization: Bearer` header, else 401."""
    values = request.headers.getlist("authorization")
    parts = values[0].split(" ") if len(values) == 1 else []
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        raise _unauthorized()
    return parts[1]


async def current_identity(request: Request) -> VerifiedIdentity:
    token = bearer_token(request)
    verifier = getattr(request.app.state, "token_verifier", None)
    if verifier is None:
        raise _unavailable()

    identity, unavailable = None, False
    try:
        identity = await verifier.verify(token)
    except InvalidToken:
        pass
    except VerifierUnavailable:
        unavailable = True
    except Exception:
        # Not logged: an unexpected error may quote the token.
        unavailable = True

    if unavailable:
        raise _unavailable()
    if type(identity) is not VerifiedIdentity:
        raise _unauthorized()
    return identity
