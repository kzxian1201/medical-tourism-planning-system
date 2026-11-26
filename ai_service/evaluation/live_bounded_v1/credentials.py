"""Testing-credential isolation for evaluation runs (owner instruction 2026-11-25).

Evaluation (testing) runs use ONLY the dedicated variable GOWELL_TEST_GOOGLE_API_KEY.

- It is never taken from GOOGLE_API_KEY: there is no fallback path, and this module
  never reads, compares or copies GOOGLE_API_KEY.
- A missing, empty, whitespace-only or malformed value refuses initialisation.
- Error messages name the variable only; the value never appears in messages,
  exceptions (raised "from None"), logs or reports.
- Production configuration (.env, config.py, GOOGLE_API_KEY) is not changed. A live
  evaluation process places the resolved testing value into its own process
  environment only (apply_to_process), so the app inside that process uses it;
  nothing is written to disk.
"""
from __future__ import annotations

import os
from typing import Callable, Mapping, Optional

TEST_KEY_ENV = "GOWELL_TEST_GOOGLE_API_KEY"
PROVIDER_KEY_ENV = "GOOGLE_API_KEY"      # the variable the app reads; set in-process only
_MIN_LEN, _MAX_LEN = 16, 512


class TestCredentialError(RuntimeError):
    """The dedicated testing credential is missing or unusable. Never carries the value."""

    __test__ = False                     # not a pytest test class
    # models_factory.get_model re-raises errors carrying this flag instead of trying the
    # next candidate model: a credential/backend refusal must never lead to a fallback.
    refuse_fallback = True


def _malformed(value: str) -> bool:
    if not _MIN_LEN <= len(value) <= _MAX_LEN:
        return True
    return any(not (33 <= ord(ch) <= 126) for ch in value)   # printable ASCII, no spaces or controls


def resolve_test_credential(environ: Optional[Mapping[str, str]] = None) -> str:
    """The testing credential from GOWELL_TEST_GOOGLE_API_KEY, or TestCredentialError.

    Reads only that one variable from `environ` (default: the process environment,
    after the project's .env loader has run). GOOGLE_API_KEY is never consulted.
    """
    if environ is None:
        from ai_service.src.agentic import env as _env    # noqa: F401  (loads .env; process vars win)
        environ = os.environ
    try:
        raw = environ.get(TEST_KEY_ENV)
    except Exception:                                     # an unreadable environment never falls back
        raise TestCredentialError(f"{TEST_KEY_ENV} could not be read; testing initialisation refused") from None
    if raw is None:
        raise TestCredentialError(f"{TEST_KEY_ENV} is not set; testing initialisation refused "
                                  f"(no fallback to any other credential)")
    if not isinstance(raw, str):
        raise TestCredentialError(f"{TEST_KEY_ENV} is unusable; testing initialisation refused")
    value = raw.strip()
    if not value:
        raise TestCredentialError(f"{TEST_KEY_ENV} is empty; testing initialisation refused")
    if _malformed(value):
        raise TestCredentialError(f"{TEST_KEY_ENV} is malformed; testing initialisation refused")
    return value


# ---------------------------------------------------------------------------
# Phase 8 WS-A: the approved Developer API path must be the only possible path.
# ---------------------------------------------------------------------------

# Environment variables the installed google-genai / langchain-google-genai / google-auth
# consult that could select another credential or backend (Vertex AI, ADC, replay client,
# an alternative key). Presence alone refuses testing initialisation; values are never read.
ALTERNATIVE_PATH_ENV = (
    "GEMINI_API_KEY",                    # alternative key variable (library fallback)
    "GOOGLE_GENAI_USE_VERTEXAI",         # Vertex AI backend switch
    "GOOGLE_CLOUD_PROJECT",              # selects / enables Vertex configuration
    "GOOGLE_CLOUD_LOCATION",             # Vertex configuration
    "GOOGLE_APPLICATION_CREDENTIALS",    # Application Default Credentials (Vertex)
    "GOOGLE_GENAI_CLIENT_MODE",          # replay / alternative client mode
    "GOOGLE_GENAI_REPLAY_ID",
    "GOOGLE_GENAI_REPLAYS_DIRECTORY",
)
# Marker set in the testing process only; production never sets it.
TESTING_MODE_ENV = "GOWELL_TESTING_CREDENTIAL_MODE"
# The only constructor arguments the Developer API path may use (models_factory._load_gemini).
ALLOWED_MODEL_KWARGS = frozenset({"model", "google_api_key", "max_output_tokens", "max_retries", "timeout"})


def assert_developer_api_environment(environ: Mapping[str, str]) -> None:
    """Refuse if any variable that could select another credential or backend is present.
    Names only: values are never read."""
    present = [name for name in ALTERNATIVE_PATH_ENV if name in environ]
    if present:
        raise TestCredentialError("testing initialisation refused: alternative credential/backend configuration "
                                  f"present ({', '.join(present)}); only the Developer API path with "
                                  f"{TEST_KEY_ENV} is approved")


def assert_developer_api_kwargs(kwargs: Mapping[str, object]) -> None:
    """Refuse any model constructor argument outside the approved Developer API set
    (project, location, vertexai, credentials, base_url, client options, ...)."""
    extra = sorted(set(kwargs) - ALLOWED_MODEL_KWARGS)
    if extra:
        raise TestCredentialError("testing initialisation refused: model configuration outside the approved "
                                  f"Developer API path ({', '.join(extra)})")
    if kwargs.get("vertexai") or kwargs.get("project"):
        raise TestCredentialError("testing initialisation refused: Vertex AI configuration")   # pragma: no cover


def assert_developer_api_model(model: object) -> None:
    """After construction (no request is sent by construction): the model must be on the
    Developer API backend with no project, location or credentials."""
    if getattr(model, "_use_vertexai", False) or getattr(model, "project", None) or \
            getattr(model, "location", None) or getattr(model, "credentials", None):
        raise TestCredentialError("testing initialisation refused: the model selected a non-Developer-API backend")


def testing_mode_active(environ: Optional[Mapping[str, str]] = None) -> bool:
    return (os.environ if environ is None else environ).get(TESTING_MODE_ENV) == "1"


def apply_to_process(setenv: Callable[[str, str], None], environ: Optional[Mapping[str, str]] = None) -> None:
    """Resolve the testing credential and place it where the app reads its key, in THIS
    process only (setenv is e.g. monkeypatch.setenv). Raises before setting anything if the
    testing credential is unusable or another credential/backend path is configured, so the
    app can never start with another key or backend. Also marks the process as testing, so
    models_factory enforces the Developer API path at every model construction."""
    value = resolve_test_credential(environ)
    if environ is None:
        environ = os.environ
    assert_developer_api_environment(environ)
    setenv(PROVIDER_KEY_ENV, value)
    setenv(TESTING_MODE_ENV, "1")
