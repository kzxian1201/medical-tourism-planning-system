# ai_service/test/agentic/test_credential_path_end_to_end.py
"""The complete testing-credential path, offline with FAKE credentials (2026-11-25 verification).

GOWELL_TEST_GOOGLE_API_KEY -> credentials.resolve_test_credential -> apply_to_process
(process GOOGLE_API_KEY, in-process only) -> app lifespan AppConfig.from_env ->
APIKeysConfig -> models_factory._build_model -> _load_gemini(api_key) ->
ChatGoogleGenerativeAI(google_api_key=...) -> google.genai Client(api_key=...).

Uses the same _prepare_live_process helper as the live pass. Every network path is
blocked and GOWELL_MODEL_CALL_CAP=0, so no request is ever sent. The spy records only
booleans (which fake reached each stage); no value is printed, logged or saved.
"""
import json

import pytest
from fastapi.testclient import TestClient

from ai_service.evaluation.live_bounded_v1.credentials import TEST_KEY_ENV, TestCredentialError
from ai_service.src.agentic import callbacks
from ai_service.src.agentic.callbacks import ModelCallBudget
from ai_service.src.agentic.cost_guard import CostGuard
from ai_service.src.agentic.demo import scenario as demo
from ai_service.src.agentic.graph import retry_budget
from ai_service.src.agentic.utils import models_factory

from test_e5a_workflow import new_session, no_network, send  # noqa: F401  (fixtures)
from test_live_bounded_v1_harness import _prepare_live_process, production_evidence, stubbed  # noqa: F401
from test_ws_f_e2e_acceptance import load_reports, reports  # noqa: F401

FAKE_TEST = "fake-testing-key-path-AAAAAAAAAAAAAAAA"
FAKE_PROD = "fake-production-key-path-BBBBBBBBBBBB"
# The live settings that matter for the path (cap 0: nothing is ever sent).
SETTINGS = {"GOCARE_DEMO_MODE": "0", "GOWELL_PIN_MODELS": "1", callbacks.MODEL_CALL_CAP_ENV: "0",
            "ENABLE_MODEL_SUMMARIZATION": "0", "GOCARE_RUN_REPORTS": "1", "POSTGRES_URI": ""}


@pytest.fixture(autouse=True)
def fresh():
    ModelCallBudget.reset()
    CostGuard.reset()
    yield
    ModelCallBudget.reset()
    CostGuard.reset()


@pytest.fixture
def path_env(monkeypatch, no_network, stubbed):
    """A process that looks like a real one: the production key is already loaded into the
    environment (as the .env loader does), and the alternative-key switches are absent."""
    monkeypatch.setenv("GOOGLE_API_KEY", FAKE_PROD)
    for name in ("GEMINI_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_CLOUD_PROJECT", "GOWELL_LIVE_EVAL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GOCARE_ENV", "dev")
    monkeypatch.delenv("ENV", raising=False)

    async def no_wait(seconds):
        return None
    monkeypatch.setattr(retry_budget, "_sleep", no_wait)
    seen = []                                                   # booleans only
    real_load = models_factory._load_gemini

    def spy(model_name, api_key, **kwargs):
        model = real_load(model_name, api_key, **kwargs)
        client_key = getattr(getattr(getattr(model, "client", None), "_api_client", None), "api_key", None)
        seen.append({"factory_got_test": api_key == FAKE_TEST, "factory_got_prod": api_key == FAKE_PROD,
                     "model_has_test": model.google_api_key.get_secret_value() == FAKE_TEST,
                     "client_has_test": client_key == FAKE_TEST, "client_has_prod": client_key == FAKE_PROD})
        return model
    monkeypatch.setattr(models_factory, "_load_gemini", spy)
    models_factory.clear_model_caches()
    return monkeypatch, seen, no_network, stubbed[1]


def _no_fake_anywhere(*texts):
    blob = "\n".join(texts)
    return FAKE_TEST not in blob and FAKE_PROD not in blob


def test_P1_with_both_keys_every_model_and_client_gets_only_the_testing_key(
        path_env, reports, production_evidence, caplog):
    monkeypatch, seen, sockets, http = path_env
    monkeypatch.setenv(TEST_KEY_ENV, FAKE_TEST)
    app = _prepare_live_process(monkeypatch, SETTINGS)
    with TestClient(app) as client:
        closing = send(client, new_session(), demo.DEMO_REQUEST)[-1]
    assert seen, "no model was initialised"
    assert all(s["factory_got_test"] and s["model_has_test"] and s["client_has_test"] for s in seen)
    assert not any(s["factory_got_prod"] or s["client_has_prod"] for s in seen)
    assert ModelCallBudget.used == 0 and ModelCallBudget.refusals             # refused before any request
    assert sockets == [] and http == []                                       # no network at all
    assert (closing.get("data") or {}).get("status") != "plan_finalized"
    reports_text = json.dumps(load_reports(reports))
    assert _no_fake_anywhere(caplog.text, reports_text, json.dumps(closing))  # no leak anywhere


@pytest.mark.parametrize("testing_value", [None, "", "   ", "short", "has space AAAAAAAAAAAAAAAA"])
def test_P2_a_missing_or_invalid_testing_key_stops_before_any_model_is_initialised(
        path_env, testing_value, caplog):
    monkeypatch, seen, sockets, http = path_env
    if testing_value is None:
        monkeypatch.delenv(TEST_KEY_ENV, raising=False)
    else:
        monkeypatch.setenv(TEST_KEY_ENV, testing_value)
    import os
    with pytest.raises(TestCredentialError) as info:
        _prepare_live_process(monkeypatch, SETTINGS)
    assert seen == []                                                         # no model initialised
    assert os.environ["GOOGLE_API_KEY"] == FAKE_PROD                          # nothing was set: no switch
    assert os.environ.get(callbacks.MODEL_CALL_CAP_ENV) is None               # settings never applied
    assert sockets == [] and http == []
    assert _no_fake_anywhere(str(info.value), caplog.text)


def test_P3_the_production_key_alone_can_never_start_a_testing_process(path_env):
    monkeypatch, seen, sockets, http = path_env
    monkeypatch.delenv(TEST_KEY_ENV, raising=False)
    with pytest.raises(TestCredentialError, match="no fallback"):
        _prepare_live_process(monkeypatch, SETTINGS)
    assert seen == [] and sockets == [] and http == []


def test_P4_the_config_layer_prefers_the_process_value_over_the_env_file(monkeypatch, tmp_path):
    """pydantic-settings resolves the process environment before the .env file, so the
    in-process value set by apply_to_process wins. Shown behaviourally in a temporary
    working directory whose fake .env holds the 'production' value (the real .env is untouched)."""
    from ai_service.src.agentic.config import APIKeysConfig
    assert "settings_customise_sources" not in APIKeysConfig.__dict__     # pydantic's default order
    assert APIKeysConfig.model_config.get("env_file") == ".env"
    (tmp_path / ".env").write_text(f"GOOGLE_API_KEY={FAKE_PROD}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GOOGLE_API_KEY", FAKE_TEST)
    assert APIKeysConfig().google_api_key == FAKE_TEST                   # process value wins
    monkeypatch.delenv("GOOGLE_API_KEY")
    assert APIKeysConfig().google_api_key == FAKE_PROD                   # (the file is only a lower layer)


# ---------------------------------------------------------------------------
# Phase 8 WS-A: Vertex AI and alternative credential paths fail closed
# ---------------------------------------------------------------------------

from ai_service.evaluation.live_bounded_v1 import credentials as cred  # noqa: E402

ALT = list(cred.ALTERNATIVE_PATH_ENV)


@pytest.mark.parametrize("name", ALT)
def test_V1_any_alternative_backend_or_key_variable_refuses_before_any_model(path_env, name, caplog):
    monkeypatch, seen, sockets, http = path_env
    monkeypatch.setenv(TEST_KEY_ENV, FAKE_TEST)
    monkeypatch.setenv(name, "fake-value-not-used-CCCCCCCCCCCC")
    import os
    with pytest.raises(TestCredentialError) as info:
        _prepare_live_process(monkeypatch, SETTINGS)
    assert name in str(info.value) and "fake-value-not-used" not in str(info.value)
    assert seen == [] and os.environ["GOOGLE_API_KEY"] == FAKE_PROD           # nothing set, nothing built
    assert cred.TESTING_MODE_ENV not in os.environ
    assert sockets == [] and http == [] and _no_fake_anywhere(caplog.text, str(info.value))


@pytest.mark.parametrize("extra", [{"project": "fake-project"}, {"vertexai": True}, {"location": "asia-southeast1"},
                                   {"credentials": object()}, {"base_url": "https://example.invalid"}])
def test_V2_explicit_vertex_or_project_configuration_in_the_factory_refuses_before_construction(
        path_env, extra, reports, production_evidence):
    """Inject configuration into the real factory path (_gemini_kwargs) after a valid setup."""
    monkeypatch, seen, sockets, http = path_env
    monkeypatch.setenv(TEST_KEY_ENV, FAKE_TEST)
    real_kwargs = models_factory._gemini_kwargs
    monkeypatch.setattr(models_factory, "_gemini_kwargs", lambda *a: {**real_kwargs(*a), **extra})
    app = _prepare_live_process(monkeypatch, SETTINGS)
    with pytest.raises(TestCredentialError, match="outside the approved Developer API path"):
        with TestClient(app):                                   # startup builds the agents' models
            pass                                                # refusal propagates (no fallback)
    assert seen == []                                            # the model constructor was never reached
    assert sockets == [] and http == []


def test_V3_a_model_that_selected_another_backend_is_refused_after_construction(monkeypatch):
    class VertexLike:
        _use_vertexai = True
    monkeypatch.setenv(cred.TESTING_MODE_ENV, "1")
    with pytest.raises(TestCredentialError, match="non-Developer-API backend"):
        cred.assert_developer_api_model(VertexLike())
    class ProjectLike:
        _use_vertexai = False
        project = "fake-project"
    with pytest.raises(TestCredentialError):
        cred.assert_developer_api_model(ProjectLike())


def test_V4_the_approved_path_still_builds_developer_api_models(path_env, reports, production_evidence):
    monkeypatch, seen, sockets, http = path_env
    monkeypatch.setenv(TEST_KEY_ENV, FAKE_TEST)
    app = _prepare_live_process(monkeypatch, SETTINGS)
    with TestClient(app) as client:
        send(client, new_session(), demo.DEMO_REQUEST)
    assert seen and all(s["client_has_test"] for s in seen)
    built = [s for s in seen]
    assert built and sockets == [] and http == []


def test_V5_testing_mode_is_never_active_in_production_processes(monkeypatch):
    monkeypatch.delenv(cred.TESTING_MODE_ENV, raising=False)
    assert cred.testing_mode_active() is False
    # Without the marker the factory behaves exactly as before (no testing guard).
    kwargs = models_factory._gemini_kwargs("m", "k", 10, None)
    assert set(kwargs) == cred.ALLOWED_MODEL_KWARGS


def test_V6_a_refusal_is_never_turned_into_a_fallback_attempt(monkeypatch):
    """get_model re-raises a refusal at the first candidate; later candidates are never tried."""
    tried = []

    def refuse(provider, model_name, config, role=None):
        tried.append(model_name)
        raise TestCredentialError("refused")
    monkeypatch.setattr(models_factory, "_build_model", refuse)
    monkeypatch.delenv("GOWELL_PIN_MODELS", raising=False)                 # even with fallbacks configured
    from types import SimpleNamespace
    from ai_service.src.agentic.config import ModelConfig
    with pytest.raises(TestCredentialError):
        models_factory.get_model("planner", SimpleNamespace(models=ModelConfig()))
    assert len(tried) == 1
