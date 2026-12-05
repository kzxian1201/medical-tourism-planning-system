# ai_service/test/agentic/test_auth_settings.py
"""Wave 1: authentication settings (AT-22, authentication part of AT-23)."""
import subprocess
import sys
from pathlib import Path

import pytest

from ai_service.src.auth.settings import (
    AuthConfigurationError,
    AuthSettings,
    emulator_configured,
    strict_environment,
)

ROOT = Path(__file__).resolve().parents[3]
GOOD = {"GOCARE_FIREBASE_PROJECT_ID": "demo-gowell"}


def test_minimal_settings():
    settings = AuthSettings.from_env(GOOD)
    assert (settings.project_id, settings.environment) == ("demo-gowell", "dev")
    assert 0 <= settings.clock_skew_seconds <= 10
    assert 0 < settings.http_timeout_seconds <= 10


def test_settings_are_immutable():
    with pytest.raises(Exception):
        AuthSettings.from_env(GOOD).project_id = "other"


@pytest.mark.parametrize("value", [None, "", " ", "Demo-Gowell", "demo gowell", "a", "demo-gowell\n", "-demo", "demo-",
                                   "x" * 31, "demo/gowell", "*"])
def test_project_id_is_required_and_exact(value):
    environ = {} if value is None else {"GOCARE_FIREBASE_PROJECT_ID": value}
    with pytest.raises(AuthConfigurationError):
        AuthSettings.from_env(environ)


@pytest.mark.parametrize("name", ["FIREBASE_AUTH_EMULATOR_HOST", "FIREBASE_CONFIG", "GOOGLE_APPLICATION_CREDENTIALS"])
@pytest.mark.parametrize("env", ["dev", "prod"])
def test_variables_that_change_the_sdk_stop_start_up(name, env):
    with pytest.raises(AuthConfigurationError) as caught:
        AuthSettings.from_env({**GOOD, "GOCARE_ENV": env, name: "secret-value"})
    assert name in str(caught.value) and "secret-value" not in str(caught.value)


@pytest.mark.parametrize("name", ["GOOGLE_CLOUD_PROJECT", "GCLOUD_PROJECT"])
def test_a_conflicting_project_stops_start_up(name):
    assert AuthSettings.from_env({**GOOD, name: "demo-gowell"}).project_id == "demo-gowell"
    with pytest.raises(AuthConfigurationError):
        AuthSettings.from_env({**GOOD, name: "another-project"})


@pytest.mark.parametrize("environ, expected", [
    ({}, "dev"), ({"GOCARE_ENV": ""}, "dev"), ({"GOCARE_ENV": "dev"}, "dev"), ({"GOCARE_ENV": " PROD "}, "prod"),
    ({"GOCARE_ENV": "production"}, "prod"), ({"ENV": "production"}, "prod"),
    ({"GOCARE_ENV": "dev", "ENV": "prod"}, "dev"),
    ({"GOCARE_ENV": "staging"}, "staging"),          # explicit staging environment (2026-12-05)
])
def test_known_environments(environ, expected):
    assert strict_environment(environ) == expected


@pytest.mark.parametrize("environ", [
    {"GOCARE_ENV": "Prodution"}, {"GOCARE_ENV": "stage"}, {"GOCARE_ENV": "development"}, {"GOCARE_ENV": " "},
    {"ENV": "prd"}, {"GOCARE_ENV": "dev", "ENV": "prd"}, {"GOCARE_ENV": "prod,dev"},
])
def test_unknown_environments_stop_start_up(environ):
    with pytest.raises(AuthConfigurationError):
        strict_environment(environ)
    with pytest.raises(AuthConfigurationError):
        AuthSettings.from_env({**GOOD, **environ})


@pytest.mark.parametrize("name", ["GOCARE_AUTH_MODE", "AUTH_MODE", "GOCARE_AUTH", "DISABLE_AUTH", "GOCARE_DEMO_MODE"])
@pytest.mark.parametrize("value", ["off", "0", "false", "true", "none"])
def test_no_variable_turns_authentication_off(name, value):
    assert AuthSettings.from_env({**GOOD, name: value}) == AuthSettings.from_env(GOOD)


def test_emulator_flag():
    assert emulator_configured({"FIREBASE_AUTH_EMULATOR_HOST": "127.0.0.1:9099"})
    assert not emulator_configured({})
    assert not emulator_configured({"FIREBASE_AUTH_EMULATOR_HOST": ""})


def test_authentication_does_not_import_the_graph_or_load_dotenv():
    code = ("import sys; import ai_service.src.auth, ai_service.src.auth.firebase_verifier; "
            "bad=[m for m in sys.modules if m.startswith(('ai_service.src.agentic','langgraph','langchain','dotenv'))]; "
            "print(bad); sys.exit(bool(bad))")
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr[-500:]
