# ai_service/test/agentic/test_live_eval_guards.py
"""Execution conditions for a bounded live evaluation, tested offline (no provider is called).

- GOWELL_MODEL_CALL_CAP: a hard process-wide cap on model calls; the call that
  would exceed it raises before anything is sent.
- GOWELL_PIN_MODELS: exactly the configured primary model per role (no fallback).
Both are off unless their environment variable is set.
"""
import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from ai_service.src.agentic import callbacks
from ai_service.src.agentic.callbacks import ModelCallBudget, ModelCallBudgetExceeded, model_call_budget
from ai_service.src.agentic.utils import models_factory


@pytest.fixture(autouse=True)
def fresh_counter():
    ModelCallBudget.used = 0
    yield
    ModelCallBudget.used = 0


def test_G1_the_cap_is_off_by_default(monkeypatch):
    monkeypatch.delenv(callbacks.MODEL_CALL_CAP_ENV, raising=False)
    assert model_call_budget() is None


@pytest.mark.asyncio
async def test_G2_the_call_over_the_cap_raises_and_is_not_made(monkeypatch):
    monkeypatch.setenv(callbacks.MODEL_CALL_CAP_ENV, "2")
    budget = model_call_budget()
    model = FakeListChatModel(responses=["a", "b", "c"])
    cfg = {"callbacks": [budget]}
    assert (await model.ainvoke("x", config=cfg)).content == "a"
    assert (await model.ainvoke("x", config=cfg)).content == "b"
    with pytest.raises(ModelCallBudgetExceeded):
        await model.ainvoke("x", config=cfg)
    assert ModelCallBudget.used == 2                      # the third call was never counted as made


@pytest.mark.asyncio
async def test_G3_the_cap_is_shared_by_every_run_in_the_process(monkeypatch):
    monkeypatch.setenv(callbacks.MODEL_CALL_CAP_ENV, "1")
    model = FakeListChatModel(responses=["a", "b"])
    await model.ainvoke("x", config={"callbacks": [model_call_budget()]})
    with pytest.raises(ModelCallBudgetExceeded):          # a new handler for a new run: same budget
        await model.ainvoke("x", config={"callbacks": [model_call_budget()]})


@pytest.mark.parametrize("bad", ["-1", "two", "1.5"])
def test_G4_an_unusable_cap_is_refused(monkeypatch, bad):
    monkeypatch.setenv(callbacks.MODEL_CALL_CAP_ENV, bad)
    with pytest.raises(ValueError):
        model_call_budget()


def test_G5_pinning_builds_only_the_primary_model(monkeypatch):
    from types import SimpleNamespace
    from ai_service.src.agentic.config import ModelConfig
    app_config = SimpleNamespace(models=ModelConfig())
    built = []

    def fake_build(provider, model_name, config, role=None):
        built.append(model_name)
        raise RuntimeError("cannot build")                # force the fallback path
    monkeypatch.setattr(models_factory, "_build_model", fake_build)
    monkeypatch.setenv(models_factory.PIN_MODELS_ENV, "1")
    with pytest.raises(models_factory.ModelFactoryError):
        models_factory.get_model("planner", app_config)
    assert built == [app_config.models.planner_primary]   # no fallback was tried

    built.clear()
    monkeypatch.delenv(models_factory.PIN_MODELS_ENV)
    with pytest.raises(models_factory.ModelFactoryError):
        models_factory.get_model("planner", app_config)
    # Unpinned: the fallbacks as before, minus any the environment does not admit (2026-12-05: a model
    # REJECTED for the planner role, gemini-3.5-flash-lite, is never a construction-time planner fallback).
    from ai_service.src.agentic.model_registry import admission
    admitted = [m for m in app_config.models.planner_fallbacks if admission("dev", "google", m, "planner")[0]]
    assert built == [app_config.models.planner_primary, *admitted]
    assert "gemini-3.5-flash-lite" in app_config.models.planner_fallbacks and "gemini-3.5-flash-lite" not in built
