"""Environment separation and model admission (2026-12-05).

dev / staging / prod are explicit; production builds only QUALIFIED_FOR_PRODUCTION models; staging builds local
(Ollama) models, and a cloud model only in the explicit evaluation lane; a non-default provider never falls back
to another provider; the Ollama adapter is loopback-only and optional. No network: Ollama is never called.
"""
from types import SimpleNamespace

import httpx
import pytest

from ai_service.src.agentic import local_models
from ai_service.src.agentic import model_registry as mr
from ai_service.src.agentic.config import ModelConfig, _provider_from_env
from ai_service.src.agentic.utils import models_factory as mf

Q = mr.QualificationStatus


@pytest.fixture
def clean_env(monkeypatch):
    for name in ("GOCARE_ENV", "ENV", mr.CLOUD_EVAL_ENV, mf.PIN_MODELS_ENV,
                 "PLANNER_PROVIDER", "CURATOR_PROVIDER", "VERIFIER_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def _built(monkeypatch):
    built = []

    def fake_build(provider, model_name, config, role=None):
        built.append((provider, model_name))
        return SimpleNamespace(metadata={})
    monkeypatch.setattr(mf, "_build_model", fake_build)
    monkeypatch.setattr(mf, "_attach_attribution", lambda *a, **k: None)
    return built


# ---------------------------------------------------------------- registry admission matrix

@pytest.mark.parametrize("env, provider, model, role, cloud_eval, admitted", [
    ("prod", "google", "gemini-3.8-flash", "planner", False, False),     # EVALUATION_BLOCKED
    ("prod", "google", "gemini-3.8-flash", "planner", True, False),      # the lane never opens production
    ("prod", "ollama", "any-local", "planner", False, False),            # local never in production
    ("prod", "google", "gemini-3.5-flash-lite", "verifier", False, False),  # NOT_EVALUATED
    ("staging", "ollama", "any-local", "planner", False, True),
    ("staging", "google", "gemini-3.8-flash", "planner", False, False),
    ("staging", "google", "gemini-3.8-flash", "planner", True, True),
    ("staging", "google", "gemini-3.5-flash-lite", "planner", False, False),  # REJECTED
    ("staging", "google", "gemini-3.5-flash-lite", "planner", True, True),    # re-evaluation lane only
    ("dev", "google", "gemini-3.8-flash", "planner", False, True),       # development unchanged
    ("dev", "google", "gemini-3.5-flash-lite", "planner", False, False),  # REJECTED for the planner
    ("dev", "google", "gemini-3.5-flash-lite", "verifier", False, True),
    ("dev", "google", "gemini-3.7-flash", "planner", True, False),       # DEPRECATED: never
])
def test_admission_matrix(env, provider, model, role, cloud_eval, admitted):
    assert mr.admission(env, provider, model, role, cloud_eval=cloud_eval)[0] is admitted


def test_no_model_is_qualified_for_production_and_statuses_are_recorded():
    rows = mr.export_qualifications()
    assert rows and not any(r["status"] == Q.QUALIFIED_FOR_PRODUCTION.value for r in rows)
    assert not any(r["admitted"]["prod"] for r in rows)
    by_key = {(r["model_id"], r["role"]): r for r in rows}
    assert by_key[("gemini-3.8-flash", "planner")]["status"] == "EVALUATION_BLOCKED"
    assert by_key[("gemini-3.5-flash-lite", "planner")]["status"] == "REJECTED"
    assert mr.qualification("google", "gemini-3.7-flash", "planner").status is Q.DEPRECATED
    assert mr.qualification("ollama", "unregistered-local", "planner").status is Q.NOT_EVALUATED


# ---------------------------------------------------------------- factory gate

def test_production_refuses_the_default_planner_without_building_it(clean_env):
    built = _built(clean_env)
    clean_env.setenv("GOCARE_ENV", "prod")
    with pytest.raises(mf.ModelNotAdmittedError, match="QUALIFIED_FOR_PRODUCTION"):
        mf.get_model("planner", SimpleNamespace(models=ModelConfig()))
    assert built == []


def test_staging_refuses_a_cloud_planner_outside_the_evaluation_lane(clean_env):
    built = _built(clean_env)
    clean_env.setenv("GOCARE_ENV", "staging")
    with pytest.raises(mf.ModelNotAdmittedError, match="GOWELL_CLOUD_EVAL"):
        mf.get_model("planner", SimpleNamespace(models=ModelConfig()))
    clean_env.setenv(mr.CLOUD_EVAL_ENV, "1")
    mf.get_model("planner", SimpleNamespace(models=ModelConfig()))
    assert built == [("google", "gemini-3.8-flash")]


def test_staging_builds_a_local_planner_with_no_cloud_fallback(clean_env):
    built = _built(clean_env)
    clean_env.setenv("GOCARE_ENV", "staging")
    models = ModelConfig(planner_primary="qwen-local", planner_provider="ollama")
    assert mf._get_model_candidates("planner", SimpleNamespace(models=models)) == [("ollama", "qwen-local")]
    mf.get_model("planner", SimpleNamespace(models=models))
    assert built == [("ollama", "qwen-local")]


def test_a_local_planner_that_cannot_build_does_not_fall_back_to_the_cloud(clean_env):
    tried = []

    def failing(provider, model_name, config, role=None):
        tried.append(provider)
        raise RuntimeError("ollama not running")
    clean_env.setattr(mf, "_build_model", failing)
    clean_env.setenv("GOCARE_ENV", "staging")
    with pytest.raises(mf.ModelFactoryError):
        mf.get_model("planner", SimpleNamespace(models=ModelConfig(planner_primary="m", planner_provider="ollama")))
    assert tried == ["ollama"]


def test_unknown_environment_stops_model_selection(clean_env):
    from ai_service.src.agentic.env import UnknownEnvironmentError
    _built(clean_env)
    clean_env.setenv("GOCARE_ENV", "stage")
    with pytest.raises(UnknownEnvironmentError):
        mf.get_model("planner", SimpleNamespace(models=ModelConfig()))


@pytest.mark.parametrize("raw, expected", [(None, "google"), ("", "google"), ("Ollama", "ollama"), ("groq", "groq")])
def test_provider_from_env(clean_env, raw, expected):
    if raw is not None:
        clean_env.setenv("PLANNER_PROVIDER", raw)
    assert _provider_from_env("PLANNER_PROVIDER", "google") == expected


def test_unknown_provider_is_an_error(clean_env):
    clean_env.setenv("PLANNER_PROVIDER", "olama")
    with pytest.raises(ValueError):
        _provider_from_env("PLANNER_PROVIDER", "google")


# ---------------------------------------------------------------- Ollama adapter and health check

def test_ollama_loader_is_loopback_only():
    with pytest.raises(mf.ModelFactoryError, match="this machine"):
        mf._load_ollama("m", "https://example.com/v1", max_output_tokens=64)


def test_ollama_loader_builds_an_openai_compatible_client_without_sdk_retries():
    model = mf._load_ollama("qwen-local", "http://127.0.0.1:11434/v1", max_output_tokens=64, timeout_seconds=5)
    assert model.model_name == "qwen-local" and model.max_retries == 0
    assert str(model.openai_api_base).startswith("http://127.0.0.1:11434")


def test_ollama_status_reports_not_configured_refused_unreachable_and_ok():
    assert local_models.ollama_status("")["status"] == local_models.NOT_CONFIGURED
    assert local_models.ollama_status("http://10.0.0.5:11434/v1")["status"] == local_models.REFUSED

    def down(request):
        raise httpx.ConnectError("refused")
    with httpx.Client(transport=httpx.MockTransport(down)) as client:
        assert local_models.ollama_status("http://127.0.0.1:11434/v1", client=client)["status"] == local_models.UNREACHABLE

    def up(request):
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": "qwen-local"}]})
    with httpx.Client(transport=httpx.MockTransport(up)) as client:
        out = local_models.ollama_status("http://127.0.0.1:11434/v1", client=client)
    assert out == {"status": local_models.OK, "models": ["qwen-local"], "model_count": 1}


def test_a_local_only_staging_configuration_needs_no_cloud_key(monkeypatch):
    """2026-12-05 defect found by the first real local graph run: validate() demanded GOOGLE_API_KEY even with every
    graph role on Ollama. Required only while a role uses Google."""
    from ai_service.src.agentic.config import AppConfig
    for name, value in {"GOCARE_ENV": "staging", "GOCARE_DEMO_MODE": "0", "GOOGLE_API_KEY": "",
                        "PLANNER_PROVIDER": "ollama", "CURATOR_PROVIDER": "ollama",
                        "VERIFIER_PROVIDER": "ollama"}.items():
        monkeypatch.setenv(name, value)
    AppConfig.from_env().validate()
    monkeypatch.setenv("VERIFIER_PROVIDER", "google")
    with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
        AppConfig.from_env().validate()
