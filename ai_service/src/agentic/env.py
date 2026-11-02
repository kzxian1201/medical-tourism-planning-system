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


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in _TRUTHY


def load_environment() -> None:
    global _loaded
    if _loaded:
        return

    # Existing process variables win over .env, same as python-dotenv's default.
    load_dotenv(PROJECT_ROOT / ".env", override=False)

    # LangSmith tracing ships every prompt (including user profiles) to a
    # third party. Keep it off unless someone opts in for an eval run.
    if not _flag("GOCARE_TRACING"):
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        os.environ["LANGSMITH_TRACING"] = "false"

    _loaded = True


def app_env() -> str:
    """Return "prod" or "dev".

    GOCARE_ENV is the source of truth. The older ENV variable is still read so
    existing .env files keep working. Anything that is not clearly production
    is treated as development.
    """
    raw = (os.getenv("GOCARE_ENV") or os.getenv("ENV") or "dev").strip().lower()
    return "prod" if raw in {"prod", "production"} else "dev"


def is_production() -> bool:
    return app_env() == "prod"
