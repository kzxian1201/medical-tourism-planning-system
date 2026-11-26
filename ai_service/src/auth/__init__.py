# ai_service/src/auth/__init__.py
"""Backend authentication: verified identity from a Firebase ID token.

Independent of the planning graph on purpose: nothing here imports `agentic`,
so it neither loads .env nor builds models.
"""
from .dependency import current_identity
from .identity import InvalidToken, VerifiedIdentity, VerifierUnavailable
from .settings import AuthConfigurationError, AuthSettings

__all__ = [
    "AuthConfigurationError",
    "AuthSettings",
    "InvalidToken",
    "VerifiedIdentity",
    "VerifierUnavailable",
    "current_identity",
]
