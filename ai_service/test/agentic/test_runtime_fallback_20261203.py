# ai_service/test/agentic/test_runtime_fallback_20261203.py
"""Call-time model fallback wired into the planner attempts (master sprint 2026-12-03).

Scripted agents through the real graph and a TEST-ONLY registry in which one fallback is VERIFIED (none is in
the real registry). No model, no network. Proves the mechanism; it does not prove any provider's compatibility.
"""
from __future__ import annotations

import copy

import pytest

from ai_service.src.agentic.graph import fallback_policy as fp
from ai_service.src.agentic.graph import runtime_fallback as rf
from ai_service.src.agentic.graph.subgraphs import logistics_subgraph, medical_subgraph
from ai_service.src.agentic.models.logistics import TravelLogisticsOutput  # noqa: F401
from ai_service.src.agentic.models.medical import MedicalPlanningOutput
from ai_service.src.agentic.models.retry import AttemptFailure, FailureKind, RetryRecord
from test_graph_flow import CONFIG, agents, app, medical_option, start  # noqa: F401  (fixtures)
from test_od4_retry_budget import ScriptedAgent, client_error, no_waiting, server_error  # noqa: F401
from test_reliability_sprint_20261203 import PLANNER, _verified_registry


class Recording:
    """An agent that records the inputs it was given and plays scripted outcomes."""
    def __init__(self, name, *outcomes):
        self.name, self.inputs, self.script = name, [], ScriptedAgent(*outcomes)

    async def ainvoke(self, agent_input, *args, **kwargs):
        self.inputs.append(copy.deepcopy(agent_input))
        return await self.script.ainvoke(agent_input)


def _ok():
    return MedicalPlanningOutput(medical_plan_options=[medical_option()])


@pytest.fixture
def wired(monkeypatch, agents):
    """Patch the medical department so its RoleAgents uses a verified test registry and recording agents."""
    holder = {}

    def factory(config, primary, _factory, **_kw):
        primary = holder.get("primary_agent", primary)
        built = []

        def build(provider, model_id, reason):
            built.append((provider, model_id, reason))
            return holder["fallback"]
        holder["built"] = built
        holder["agents"] = rf.RoleAgents("planner", primary, build, PLANNER, enabled=True,
                                         registry=holder.get("registry", _verified_registry()))
        return holder["agents"]
    monkeypatch.setattr(medical_subgraph, "planner_agents", factory)
    return holder


async def _run(app, thread):
    config = {"configurable": {"thread_id": thread, "max_retries": 3}}
    async for _ in app.astream(start(), config):
        pass
    return (await app.aget_state(config)).values


@pytest.mark.asyncio
async def test_two_infrastructure_failures_then_verified_fallback_on_attempt_three(wired, agents, no_waiting):
    from ai_service.src.agentic.graph import graph as graph_module
    from ai_service.src.agentic.config import AppConfig
    from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
    primary = Recording("primary", server_error(), server_error())
    fallback = Recording("fallback", _ok())
    wired["fallback"] = fallback
    wired["primary_agent"] = primary
    app = graph_module.create_main_graph(AppConfig.from_env(), checkpointer=memory_checkpointer(),
                                         enable_interrupts=True)
    values = await _run(app, "fb-1")
    record = values["retry_ledger"]["medical"]
    assert len(primary.inputs) == 2 and len(fallback.inputs) == 1          # 3 attempts in total, never a 4th
    assert record.attempts == 3 and record.outcome == "success"
    assert fallback.inputs[0] == primary.inputs[0]                          # same request context, nothing leaked
    assert wired["built"] == [("google", "gemini-3.6-flash", "infrastructure_failure_fallback")]
    fb = record.fallback
    assert (fb["attempt"], fb["from_model"], fb["to_model"]) == (3, "gemini-3.8-flash", "gemini-3.6-flash")
    assert fb["reason"] == "infrastructure_failure_fallback" and fb["category"] == "infrastructure"
    assert values["final_selected_medical_plan"] is not None                # same validation path as the primary


@pytest.mark.asyncio
async def test_no_verified_candidate_keeps_the_primary_for_all_three_attempts(wired, agents, no_waiting):
    from ai_service.src.agentic.graph import graph as graph_module
    from ai_service.src.agentic.config import AppConfig
    from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
    from ai_service.src.agentic import model_registry as mr
    primary = Recording("primary", server_error(), server_error(), server_error())
    wired["registry"] = dict(mr.REGISTRY)                                    # the real registry: nothing VERIFIED
    wired["fallback"] = Recording("fallback", _ok())
    wired["primary_agent"] = primary
    app = graph_module.create_main_graph(AppConfig.from_env(), checkpointer=memory_checkpointer(),
                                         enable_interrupts=True)
    values = await _run(app, "fb-2")
    record = values["retry_ledger"]["medical"]
    assert len(primary.inputs) == 3 and wired["built"] == []
    assert record.outcome == "failed" and record.fallback is None


@pytest.mark.asyncio
async def test_terminal_failure_never_switches_model(wired, agents, no_waiting):
    from ai_service.src.agentic.graph import graph as graph_module
    from ai_service.src.agentic.config import AppConfig
    from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
    primary = Recording("primary", client_error(400), _ok())
    wired["fallback"] = Recording("fallback", _ok())
    wired["primary_agent"] = primary
    app = graph_module.create_main_graph(AppConfig.from_env(), checkpointer=memory_checkpointer(),
                                         enable_interrupts=True)
    values = await _run(app, "fb-3")
    assert len(primary.inputs) == 1 and wired["built"] == []                # 400 is terminal: no retry, no switch
    assert values["retry_ledger"]["medical"].fallback is None


# -- RoleAgents decisions (unit) --------------------------------------------------------------------------------

def _ledger(*reasons, messages=None):
    """The ledger as the planner node sees it: the attempt about to run is already reserved."""
    failures = [AttemptFailure(attempt=i + 1, kind=FailureKind.TRANSIENT, reason=r,
                               error=(messages or {}).get(i, "x")) for i, r in enumerate(reasons)]
    return RetryRecord(operation="medical", attempts=len(reasons) + 1, first_started_at=1.0, failures=failures)


def _role(registry=None, build=None, enabled=True):
    return rf.RoleAgents("planner", "PRIMARY", build or (lambda p, m, r: f"FALLBACK:{m}"), PLANNER,
                         enabled=enabled, registry=registry if registry is not None else _verified_registry())


@pytest.mark.parametrize("ledger, expected_agent, reason", [
    (None, "PRIMARY", "first_attempt"),
    (_ledger("http_5xx"), "PRIMARY", "retry_primary"),
    (_ledger("http_5xx", "read_timeout"), "FALLBACK:gemini-3.6-flash", "infrastructure_failure_fallback"),
    (_ledger("rate_limit", "connect"), "FALLBACK:gemini-3.6-flash", "infrastructure_failure_fallback"),
    (_ledger("http_5xx", None, messages={1: "treatment mismatch"}), "PRIMARY", "semantic_failure_never_falls_back"),
    (_ledger("http_5xx", None, messages={1: "prohibited provider"}), "PRIMARY", "business_failure_never_falls_back"),
])
def test_role_agents_decisions(ledger, expected_agent, reason):
    agent, decision = _role().for_attempt(ledger)
    assert agent == expected_agent and decision.reason == reason


def test_disabled_and_build_failure_stay_on_the_primary():
    assert _role(enabled=False).for_attempt(_ledger("http_5xx", "http_5xx"))[1].reason == "runtime_fallback_disabled"

    def broken(*_):
        raise RuntimeError("cannot build")
    agent, decision = _role(build=broken).for_attempt(_ledger("http_5xx", "http_5xx"))
    assert agent == "PRIMARY" and decision.reason == "fallback_build_failed" and not decision.use_fallback


def test_partial_output_visibility_blocks_the_switch(monkeypatch):
    monkeypatch.setattr(fp, "DEPARTMENT_TOKENS_USER_VISIBLE", True)
    # decide()'s default argument was bound at import; the policy is asked explicitly here.
    d = fp.decide(rf.as_decision_input(_ledger("http_5xx", "http_5xx")), role="planner", candidates=PLANNER,
                  partial_output_visible=True, registry=_verified_registry())
    assert not d.use_fallback and d.reason == "blocked_partial_output_visible"


@pytest.mark.parametrize("env, value, demo, expected", [
    ({}, None, False, True),
    ({"GOWELL_RUNTIME_FALLBACK": "0"}, None, False, False),
    ({"GOWELL_PIN_MODELS": "1"}, None, False, False),
    ({}, None, True, False),
])
def test_enablement_switches(monkeypatch, env, value, demo, expected):
    for name in ("GOWELL_RUNTIME_FALLBACK", "GOWELL_PIN_MODELS"):
        monkeypatch.delenv(name, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert rf.runtime_fallback_enabled(type("C", (), {"demo_mode": demo})()) is expected


def test_mark_fallback_records_models_reason_and_elapsed():
    record = _ledger("http_5xx", "http_5xx")
    settled = {"retry_ledger": {"medical": record.model_copy(update={"outcome": "success"})}}
    decision = fp.FallbackDecision("google", "gemini-3.6-flash", True, "infrastructure_failure_fallback",
                                   fp.FailureCategory.INFRASTRUCTURE)
    out = rf.mark_fallback(settled, "medical", record, decision, PLANNER[0])
    fb = out["retry_ledger"]["medical"].fallback
    assert fb["from_model"] == "gemini-3.8-flash" and fb["to_model"] == "gemini-3.6-flash"
    assert fb["elapsed_s"] is not None and fb["elapsed_s"] > 0
    same = rf.mark_fallback(settled, "medical", record, fp.FallbackDecision("google", "x", False, "retry_primary"),
                            PLANNER[0])
    assert same is settled


def test_trace_shows_applied_fallback():
    record = _ledger("http_5xx", "http_5xx").model_copy(update={"outcome": "success", "fallback": {"to_model": "m"}})
    trace = fp.trace_for({"medical": record}, {"medical": "planner"}, {"planner": PLANNER})
    assert trace["medical"]["fallback_applied"] == {"to_model": "m"}


def test_specific_model_builder_refuses_deprecated_and_unregistered():
    from ai_service.src.agentic.config import AppConfig
    from ai_service.src.agentic.utils import models_factory
    cfg = AppConfig.from_env()
    for model in ("gemini-3.7-flash", "gemini-unknown"):
        with pytest.raises(models_factory.DeprecatedModelError):
            models_factory.build_specific_model("planner", "google", model, cfg, runtime_fallback_reason="t")


def test_real_planner_subgraphs_are_wired():
    import inspect
    for module in (medical_subgraph, logistics_subgraph):
        source = inspect.getsource(module)
        assert "planner_agents(" in source and "mark_fallback(" in source
