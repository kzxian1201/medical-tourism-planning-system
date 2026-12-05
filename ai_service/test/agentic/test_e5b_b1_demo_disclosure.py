# ai_service/test/agentic/test_e5b_b1_demo_disclosure.py
"""E-5B B1 (backend part): /health reports the running mode; demo mode needs no Google key.

- /health carries `demo_mode` (true / false, null while the service is not
  started) and `scenario_id` (only in demo mode). Nothing else is added: no
  configuration value, key or path.
- Demo mode starts and runs the whole scenario with GOOGLE_API_KEY empty,
  network blocked and the real model paths trapped. Live mode still refuses to
  start without the key. Invalid demo configuration and production still fail
  closed, with or without a key.

GOOGLE_API_KEY is set to "" (not removed) in the missing-key tests: the
settings class also reads the .env file, and a set environment variable is
what overrides it.
"""
import json

import pytest
from fastapi.testclient import TestClient

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.demo import scenario
from ai_service.src.agentic.demo.scripted_agents import DemoModeError, invocations
from test_e5_demo_mode import model_doubles  # noqa: F401  (fixture)
from test_e5a_workflow import (FULL_RUN, assert_isolated, demo_env, guards, no_network,  # noqa: F401
                               real_model_paths, run_journey, new_session)

HEALTH_KEYS = {"status", "environment", "components", "demo_mode", "scenario_id",
               "runtime"}   # 2026-12-05: runtime profile identity (fixed vocabulary; see test_runtime_profile_20261205)


@pytest.fixture
def no_key(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "")


# ---------------------------------------------------------------------------
# /health
# ---------------------------------------------------------------------------

def test_health_reports_demo_mode_and_the_scenario(demo_env, guards):
    from ai_service.main import app
    with TestClient(app) as client:
        body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["demo_mode"] is True
    assert body["scenario_id"] == scenario.SCENARIO_ID
    assert set(body) == HEALTH_KEYS
    assert_isolated(guards)


def test_health_reports_live_mode_without_a_scenario(monkeypatch, model_doubles, no_network):
    monkeypatch.delenv("GOCARE_DEMO_MODE", raising=False)
    monkeypatch.setenv("POSTGRES_URI", "")
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-not-used")
    from ai_service.main import app
    with TestClient(app) as client:
        body = client.get("/health").json()
    assert (body["demo_mode"], body["scenario_id"]) == (False, None)
    assert set(body) == HEALTH_KEYS
    assert no_network == []


@pytest.mark.asyncio
async def test_health_reports_an_unknown_mode_while_the_service_is_not_ready(monkeypatch):
    # The handler itself, with the app state of a service that has not started
    # (no lifespan: nothing is built and nothing connects anywhere).
    from ai_service.main import app, health_check
    monkeypatch.setattr(app.state, "graph_server", None, raising=False)
    monkeypatch.setattr(app.state, "config", AppConfig(demo_mode=True), raising=False)
    body = await health_check()
    assert body["status"] == "initializing"
    assert body["demo_mode"] is None and body["scenario_id"] is None   # unknown, not "live"


def test_health_exposes_no_secret_path_or_configuration_value(demo_env, guards, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "sk-should-never-appear-123")
    monkeypatch.setenv("POSTGRES_URI", "")
    from ai_service.main import app
    with TestClient(app) as client:
        raw = client.get("/health").text
    body = json.loads(raw)
    assert "sk-should-never-appear-123" not in raw
    assert "\\" not in raw and ":/" not in raw                 # no file paths or URIs
    assert set(body) == HEALTH_KEYS
    # 2026-12-04: + session_store, one word from a fixed vocabulary (no address, error text or credential)
    assert set(body["components"]) == {"graph_engine", "session_store"}
    assert body["components"]["session_store"] in {"memory", "ready", "unavailable", "not_ready"}
    assert_isolated(guards)


# ---------------------------------------------------------------------------
# Google key: not needed in demo mode, still required in live mode
# ---------------------------------------------------------------------------

def test_demo_mode_validates_without_a_google_key(demo_env, no_key):
    config = AppConfig.from_env()
    assert config.demo_mode is True and config.api.google_api_key == ""
    config.validate()                                          # no "Missing required configuration"


def test_live_mode_still_requires_the_google_key(monkeypatch, no_key):
    monkeypatch.delenv("GOCARE_DEMO_MODE", raising=False)
    config = AppConfig.from_env()
    assert config.demo_mode is False
    with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
        config.validate()


def test_live_mode_with_a_key_validates_as_before(monkeypatch):
    monkeypatch.delenv("GOCARE_DEMO_MODE", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-not-used")
    AppConfig.from_env().validate()


def test_live_mode_without_a_key_does_not_start(monkeypatch, no_key, model_doubles, no_network):
    monkeypatch.delenv("GOCARE_DEMO_MODE", raising=False)
    monkeypatch.setenv("POSTGRES_URI", "")
    from ai_service.main import app
    with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
        with TestClient(app):
            pass
    assert model_doubles == [] and no_network == []           # stopped before any agent was built


def test_the_whole_demo_journey_runs_without_a_google_key(demo_env, no_key, guards):
    from ai_service.main import app
    with TestClient(app) as client:
        assert client.get("/health").json()["demo_mode"] is True
        steps = run_journey(client, new_session())
    assert steps["result"]["type"] == "result"
    assert steps["result"]["data"]["medical_recovery"]["outcome"] == "pass"
    assert dict(invocations) == FULL_RUN                        # all four scripted, each once
    assert_isolated(guards)                                     # no network, no real model path


@pytest.mark.parametrize("raw", ["maybe", "2"])
def test_invalid_demo_configuration_still_fails_closed_without_a_key(monkeypatch, demo_env, no_key, guards, raw):
    monkeypatch.setenv("GOCARE_DEMO_MODE", raw)
    from ai_service.main import app
    with pytest.raises(ValueError, match="GOCARE_DEMO_MODE"):
        with TestClient(app):
            pass
    assert_isolated(guards)


def test_production_still_refuses_demo_mode_without_a_key(monkeypatch, demo_env, no_key, guards):
    monkeypatch.setenv("GOCARE_ENV", "prod")
    from ai_service.main import app
    with pytest.raises(DemoModeError, match="production"):
        with TestClient(app):
            pass
    assert_isolated(guards)
