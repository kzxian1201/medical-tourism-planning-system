# ai_service/src/agentic/env.py
"""Process environment bootstrap.

Loads the project .env exactly once and applies the defaults the rest of the
code relies on. Imported from the package __init__, so it runs before any
module reads os.environ.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# ai_service/src/agentic/env.py -> repo root is three levels above `agentic`.
PROJECT_ROOT = Path(__file__).resolve().parents[3]

_TRUTHY = {"1", "true", "yes", "on"}
_loaded = False
# True once the full project .env has been loaded into the process environment.
dotenv_loaded = False

# WS-10 (2026-11-25): isolated testing mode. Must be set in the process environment
# BEFORE Python starts (e.g. as a prefix of the live-evaluation command). Then the
# full .env is never loaded: only the dedicated testing credential line is taken, so
# the production credential is never parsed into this process. Production processes
# never set it, and their behaviour is unchanged.
ISOLATED_ENV_FLAG = "GOWELL_ISOLATED_TEST_ENV"
ISOLATED_ENV_FILE = "GOWELL_ISOLATED_ENV_FILE"      # optional path override (tests use a fake file)
TEST_CREDENTIAL_ENV = "GOWELL_TEST_GOOGLE_API_KEY"


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in _TRUTHY


def load_environment() -> None:
    global _loaded
    if _loaded:
        return

    global dotenv_loaded
    if isolated_mode_active():
        _load_test_credential_only(Path(os.environ.get(ISOLATED_ENV_FILE) or (PROJECT_ROOT / ".env")))
    else:
        # Existing process variables win over .env, same as python-dotenv's default.
        load_dotenv(PROJECT_ROOT / ".env", override=False)
        dotenv_loaded = True

    # LangSmith tracing ships every prompt (including user profiles) to a
    # third party. Keep it off unless someone opts in for an eval run.
    if not _flag("GOCARE_TRACING"):
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        os.environ["LANGSMITH_TRACING"] = "false"

    _loaded = True


def isolated_mode_active() -> bool:
    return _flag(ISOLATED_ENV_FLAG)


def _load_test_credential_only(path: Path) -> None:
    """Take only the dedicated testing credential from an env file, line by line.

    Every other line is discarded without being parsed or stored (each is read
    transiently by the file iterator, nothing more). A process value wins. Values
    are never logged. A missing file simply sets nothing (the credential resolver
    then refuses).
    """
    if TEST_CREDENTIAL_ENV in os.environ:
        return
    prefix = TEST_CREDENTIAL_ENV
    try:
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                text = line.strip()
                if text.startswith("export "):
                    text = text[len("export "):].lstrip()
                if not text.startswith(prefix):
                    continue
                name, sep, value = text.partition("=")
                if sep and name.strip() == prefix:
                    value = value.strip()
                    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                        value = value[1:-1]
                    os.environ[TEST_CREDENTIAL_ENV] = value
                    return
    except OSError:
        return


class UnknownEnvironmentError(ValueError):
    """GOCARE_ENV (or the legacy ENV) names no known environment. Start-up must not continue."""


# Application environment lifecycle (2026-12-05). Explicit and fail-closed:
#   dev      local development (the default only when nothing is set)
#   staging  staging / evaluation: local models; a cloud model only in the explicit evaluation lane
#   prod     future production target: only models QUALIFIED_FOR_PRODUCTION (model_registry.py)
# Production is never inferred from an API key, and an unknown name is an error, never development.
KNOWN_ENVIRONMENTS = {"dev": "dev", "staging": "staging", "prod": "prod", "production": "prod"}


def app_env() -> str:
    """Return "dev", "staging" or "prod".

    GOCARE_ENV is the source of truth. The older ENV variable is still read so
    existing .env files keep working. An unknown value raises UnknownEnvironmentError.
    """
    for name in ("GOCARE_ENV", "ENV"):
        raw = os.getenv(name)
        if not raw:
            continue
        value = KNOWN_ENVIRONMENTS.get(raw.strip().lower())
        if value is None:
            raise UnknownEnvironmentError(f"{name} is not a known environment "
                                          f"({', '.join(sorted(KNOWN_ENVIRONMENTS))})")
        return value
    return "dev"


def is_production() -> bool:
    return app_env() == "prod"


def is_staging() -> bool:
    return app_env() == "staging"
