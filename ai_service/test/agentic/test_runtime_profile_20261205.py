"""Runtime profiles over the existing dataset / model / tool lifecycles (2026-12-05, unified evaluation sprint).

Real modules: runtime_profile, model_registry qualifications, data_governance register, async_http switch, and the
FastAPI start-up (lifespan) and /health in demo mode. No network, no credential, no model call.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from ai_service.src.agentic import model_registry as mr
from ai_service.src.agentic import runtime_profile as rp
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.tools import async_http
from test_e5a_workflow import assert_isolated, demo_env, guards, no_network, real_model_paths  # noqa: F401

LANE = {"GOWELL_LIVE_EVAL": "1", "GOWELL_CLOUD_EVAL": "1", "GOWELL_MAX_COST": "1.00"}
LIVE_TOOLS = {"EXTERNAL_TOOLS": "live", "EXTERNAL_TOOLS_ALLOW": "google.serper.dev"}


@pytest.fixture(autouse=True)
def dev_env(monkeypatch):
    monkeypatch.setenv("GOCARE_ENV", "dev")


def _config(*, demo=False, provider="google", postgres=""):
    config = AppConfig()
    config.demo_mode = demo
    for role in rp.ROLES:
        setattr(config.models, f"{role}_provider", provider)
        if provider == "ollama":
            setattr(config.models, f"{role}_primary", "llama3.2:1b")
    config.storage.postgres_uri = postgres
    return config


def _env(profile=None, **extra):
    env = dict(extra)
    if profile is not None:
        env[rp.PROFILE_ENV] = profile
    return env


# ------------------------------------------------------------------ identity and states
def test_unspecified_profile_keeps_todays_behaviour_and_reports_identity():
    ident = rp.validate(_config(), _env())
    assert ident.profile == rp.UNSPECIFIED and ident.violations == []
    assert ident.model_states == {r: rp.HOSTED_EVALUATION for r in rp.ROLES}       # hosted, NOT production
    assert ident.tool_state == rp.MOCK and ident.dataset_live_approved == 0


@pytest.mark.parametrize("config, execution, state", [
    (lambda: _config(demo=True), "scripted_replay", rp.SCRIPTED),
    (lambda: _config(provider="ollama"), "local_model", rp.LOCAL_STAGED),
    (lambda: _config(), "hosted_model", rp.HOSTED_EVALUATION),
])
def test_execution_category_separates_scripted_local_and_hosted(config, execution, state):
    ident = rp.resolve(config(), _env())
    assert ident.execution == execution and set(ident.model_states.values()) == {state}


def test_mixed_providers_are_reported_as_mixed():
    config = _config()
    config.models.verifier_provider, config.models.verifier_primary = "ollama", "llama3.2:1b"
    assert rp.resolve(config, _env()).execution == "mixed"


def test_no_model_is_production_approved_so_hosted_evaluation_is_never_production():
    assert not [q for q in mr.QUALIFICATIONS.values() if q.status is mr.QualificationStatus.QUALIFIED_FOR_PRODUCTION]
    assert rp.PRODUCTION_APPROVED not in rp.resolve(_config(), _env(**LANE)).model_states.values()


@pytest.mark.parametrize("env, state", [
    ({}, rp.MOCK), ({"EXTERNAL_TOOLS": "stub"}, rp.MOCK), ({"EXTERNAL_TOOLS": "LIVEX"}, rp.MOCK),
    ({"EXTERNAL_TOOLS": "live"}, rp.MOCK),                       # live without an allow-list refuses every host
    (LIVE_TOOLS, rp.TOOLS_LIVE_APPROVED),
])
def test_tool_state_follows_the_fail_closed_switch(env, state, monkeypatch):
    assert rp.resolve(_config(), _env(**env)).tool_state == state
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    # the switch itself agrees: a non-live state refuses every host
    assert async_http.host_permitted("google.serper.dev") is (state == rp.TOOLS_LIVE_APPROVED)


# ------------------------------------------------------------------ allowed and prohibited combinations
ALLOWED = [
    ("OFFLINE_EVALUATION", lambda: _config(demo=True), {}),
    ("OFFLINE_EVALUATION", lambda: _config(provider="ollama"), {}),
    ("offline_evaluation", lambda: _config(demo=True), {}),               # case-insensitive name
    ("LIVE_MODEL_EVALUATION", lambda: _config(), LANE),
    ("WHOLE_SYSTEM_EVALUATION", lambda: _config(demo=True, postgres="postgresql://isolated-test"), {}),
]
PROHIBITED = [
    ("OFFLINE_EVAL", lambda: _config(demo=True), {}, "unknown runtime profile"),
    ("LIVE", lambda: _config(), LANE, "unknown runtime profile"),
    ("OFFLINE_EVALUATION", lambda: _config(), {}, "hosted model"),
    ("OFFLINE_EVALUATION", lambda: _config(demo=True), LIVE_TOOLS, "mock tools"),
    ("LIVE_MODEL_EVALUATION", lambda: _config(), {"GOWELL_MAX_COST": "1"}, "authorised evaluation lane"),
    ("LIVE_MODEL_EVALUATION", lambda: _config(), {"GOWELL_LIVE_EVAL": "1", "GOWELL_CLOUD_EVAL": "1"}, "cost cap"),
    ("LIVE_MODEL_EVALUATION", lambda: _config(demo=True), LANE, "hosted model for every role"),  # replay != live
    ("LIVE_MODEL_EVALUATION", lambda: _config(provider="ollama"), LANE, "hosted model for every role"),
    ("LIVE_MODEL_EVALUATION", lambda: _config(), {**LANE, **LIVE_TOOLS}, "mock tools"),
    ("LIVE_TOOL_EVALUATION", lambda: _config(), {**LANE, **LIVE_TOOLS}, "LIVE_APPROVED dataset record"),
    ("LIVE_TOOL_EVALUATION", lambda: _config(), {**LANE, **LIVE_TOOLS}, "approved model profile"),
    ("LIVE_TOOL_EVALUATION", lambda: _config(), LANE, "EXTERNAL_TOOLS=live"),
    ("WHOLE_SYSTEM_EVALUATION", lambda: _config(demo=True), {}, "isolated test database"),
    ("WHOLE_SYSTEM_EVALUATION", lambda: _config(postgres="postgresql://isolated-test"), {}, "cost cap"),
]


@pytest.mark.parametrize("profile, config, env", ALLOWED)
def test_allowed_combinations(profile, config, env):
    assert rp.validate(config(), _env(profile, **env)).profile == profile.upper()


@pytest.mark.parametrize("profile, config, env, reason", PROHIBITED)
def test_prohibited_combinations_fail_closed(profile, config, env, reason):
    with pytest.raises(rp.RuntimeProfileError, match=reason):
        rp.validate(config(), _env(profile, **env))


def test_live_tool_evaluation_is_blocked_today_by_data_and_model_approval():
    violations = rp.resolve(_config(), _env("LIVE_TOOL_EVALUATION", **LANE, **LIVE_TOOLS)).violations
    assert len(violations) == 2                     # 0 LIVE_APPROVED records; no QUALIFIED_FOR_PRODUCTION model


@pytest.mark.parametrize("profile", rp.PROFILES)
def test_no_evaluation_profile_runs_in_prod(profile, monkeypatch):
    monkeypatch.setenv("GOCARE_ENV", "prod")
    with pytest.raises(rp.RuntimeProfileError, match="prod environment"):
        rp.validate(_config(demo=True, postgres="postgresql://x"), _env(profile, **LANE))


def test_unreadable_register_counts_as_no_live_data(monkeypatch, tmp_path):
    from ai_service.src.agentic.policies import data_governance as dg
    monkeypatch.setattr(dg, "REGISTER_PATH", tmp_path / "missing.json")
    ident = rp.resolve(_config(), _env("LIVE_TOOL_EVALUATION", **LANE, **LIVE_TOOLS))
    assert ident.dataset_live_approved is None and any("LIVE_APPROVED dataset" in v for v in ident.violations)


def test_identity_exposes_no_secret_or_configuration_value():
    secret = "sk-should-never-appear-123"
    env = _env("LIVE_MODEL_EVALUATION", GOOGLE_API_KEY=secret, **LANE)
    config = _config(postgres=f"postgresql://user:{secret}@db/x")
    ident = rp.resolve(config, env)
    text = json.dumps(ident.manifest()) + json.dumps(ident.public())
    assert secret not in text and "postgresql" not in text and "serper" not in text
    assert set(ident.public()) == {"profile", "execution", "tools"}


# ------------------------------------------------------------------ start-up and /health (real lifespan, demo mode)
def test_startup_reports_the_profile_on_health(demo_env, guards, monkeypatch):
    monkeypatch.setenv(rp.PROFILE_ENV, "OFFLINE_EVALUATION")
    monkeypatch.setenv("POSTGRES_URI", "")
    from ai_service.main import app
    with TestClient(app) as client:
        body = client.get("/health").json()
    assert body["runtime"] == {"profile": "OFFLINE_EVALUATION", "execution": "scripted_replay", "tools": "mock"}
    assert body["demo_mode"] is True
    assert_isolated(guards)


def test_startup_with_an_unknown_or_violated_profile_stops(demo_env, guards, monkeypatch):
    monkeypatch.setenv("POSTGRES_URI", "")
    from ai_service.main import app
    for profile in ("BOGUS", "LIVE_MODEL_EVALUATION"):                 # unknown; replay is not a live model
        monkeypatch.setenv(rp.PROFILE_ENV, profile)
        with pytest.raises(rp.RuntimeProfileError):
            with TestClient(app):
                pass
    assert_isolated(guards)


def test_health_runtime_is_unspecified_by_default(demo_env, guards, monkeypatch):
    monkeypatch.delenv(rp.PROFILE_ENV, raising=False)
    monkeypatch.setenv("POSTGRES_URI", "")
    from ai_service.main import app
    with TestClient(app) as client:
        assert client.get("/health").json()["runtime"]["profile"] == rp.UNSPECIFIED
