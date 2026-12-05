# ai_service/src/auth/settings.py
"""Authentication settings. Every doubtful value stops start-up.

There is no setting that turns authentication off.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Mapping, Optional

PROJECT_ID_VAR = "GOCARE_FIREBASE_PROJECT_ID"
EMULATOR_VAR = "FIREBASE_AUTH_EMULATOR_HOST"
ENVIRONMENT_VARS = ("GOCARE_ENV", "ENV")
KNOWN_ENVIRONMENTS = {"dev": "dev", "staging": "staging", "prod": "prod", "production": "prod"}   # same names as agentic.env (2026-12-05)

# The verifier needs no credential and takes no option from the environment.
# One of these being set means somebody expects different behaviour.
REFUSED_VARS = (EMULATOR_VAR, "FIREBASE_CONFIG", "GOOGLE_APPLICATION_CREDENTIALS")
# Read by the SDK only when no project id is given; a different value is a mix-up.
PROJECT_VARS = ("GOOGLE_CLOUD_PROJECT", "GCLOUD_PROJECT")

CLOCK_SKEW_SECONDS = 5
HTTP_TIMEOUT_SECONDS = 5

_PROJECT_ID = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")


class AuthConfigurationError(RuntimeError):
    """Start-up must not continue. Names variables, never their values."""


def emulator_configured(environ: Optional[Mapping[str, str]] = None) -> bool:
    """The SDK accepts unsigned tokens while this variable is set."""
    return bool((os.environ if environ is None else environ).get(EMULATOR_VAR))


def strict_environment(environ: Optional[Mapping[str, str]] = None) -> str:
    """Return dev or prod. An unknown name is an error, not development.

    Same precedence as agentic.env.app_env, but every variable that is set must
    be valid, including the one that is not used.
    """
    environ = os.environ if environ is None else environ
    chosen = None
    for name in ENVIRONMENT_VARS:
        raw = environ.get(name)
        if not raw:
            continue
        value = KNOWN_ENVIRONMENTS.get(raw.strip().lower())
        if value is None:
            raise AuthConfigurationError(f"{name} is not a known environment (dev, staging or prod)")
        chosen = chosen or value
    return chosen or "dev"


@dataclass(frozen=True)
class AuthSettings:
    project_id: str
    environment: str
    clock_skew_seconds: int = CLOCK_SKEW_SECONDS
    http_timeout_seconds: int = HTTP_TIMEOUT_SECONDS

    @classmethod
    def from_env(cls, environ: Optional[Mapping[str, str]] = None) -> "AuthSettings":
        environ = os.environ if environ is None else environ
        environment = strict_environment(environ)
        for name in REFUSED_VARS:
            if environ.get(name):
                raise AuthConfigurationError(f"{name} must not be set for this service")
        project_id = environ.get(PROJECT_ID_VAR, "")
        if not project_id:
            raise AuthConfigurationError(f"{PROJECT_ID_VAR} is required")
        if not _PROJECT_ID.fullmatch(project_id):
            raise AuthConfigurationError(f"{PROJECT_ID_VAR} is not a valid project id")
        for name in PROJECT_VARS:
            if environ.get(name) not in (None, "", project_id):
                raise AuthConfigurationError(f"{name} differs from {PROJECT_ID_VAR}")
        return cls(project_id=project_id, environment=environment)
