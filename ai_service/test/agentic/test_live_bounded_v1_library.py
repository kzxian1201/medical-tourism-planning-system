# ai_service/test/agentic/test_live_bounded_v1_library.py
"""Live-evaluation harness pieces and the H-3 hardening (D-1, D-4..D-9), offline.

Fake models and stubbed tools only; no provider is called. Authorisation
validation is tested on in-memory dicts: no LIVE_RUN_AUTHORISED file is ever
written (owner instruction 2026-11-25). File-based tests use only malformed,
non-authorising content.
"""
import asyncio
import json
import sys
import threading
from datetime import date
from pathlib import Path

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from ai_service.evaluation.live_bounded_v1 import harness, stub_tools
from ai_service.src.agentic.callbacks import (
    ModelCallBudget, ModelCallBudgetExceeded, RunReportHandler, department_of, model_call_path,
)
from ai_service.src.agentic.cost_guard import CostGuard, CostGuardRefused, input_token_bound

TODAY = date(2026, 11, 25)
SHA = harness.scenarios_sha256()
PRICES = {"m-plan": {"input_per_1m": 1.0, "output_per_1m": 4.0}}       # test numbers, not real prices


@pytest.fixture(autouse=True)
def fresh_guards():
    ModelCallBudget.reset()
    CostGuard.reset()
    yield
    ModelCallBudget.reset()
    CostGuard.reset()


def valid(**changes):
    """An in-memory authorisation dict (never written to disk)."""
    data = {"decision": "LIVE_RUN_AUTHORISED", "authorised_by": "owner", "authorised_on": "2026-11-25",
            "expires_on": "2026-12-31", "planner_model": "m-plan", "verifier_model": "m-plan",
            "max_total_calls": 150, "max_scenario_calls": 25, "max_cost": 5.0,
            "pricing": {"m-plan": {"input_per_1m": 0.75, "output_per_1m": 3.75}},
            "output_limit_includes_thinking": True, "scenario_set_sha256": SHA}
    data.update(changes)
    return {k: v for k, v in data.items() if v is not None}


class FakeToolModel(FakeMessagesListChatModel):
    """A fake chat model that create_agent can bind tools to."""
    def bind_tools(self, tools, **kwargs):
        return self


def fake(*texts, usage=None, **bound):
    msgs = [AIMessage(content=t, usage_metadata=usage) if usage else AIMessage(content=t) for t in texts]
    model = FakeMessagesListChatModel(responses=msgs)
    return model.bind(**bound) if bound else model


META = {"ls_model_name": "m-plan", "langgraph_checkpoint_ns": "travel_dept:1|planner:2|model:3"}


def guard(max_cost=1.0, pricing=PRICES, thinking=True):
    return CostGuard(max_cost, pricing, thinking)


# ===========================================================================
# D-7 authorisation (validation only)
# ===========================================================================

def test_D7_1_a_valid_dict_validates_and_pins_models_caps_and_budget():
    auth = harness.validate_authorisation(valid(), today=TODAY, scenario_sha256=SHA)
    env = harness.live_environment(auth)
    assert env["GOWELL_PIN_MODELS"] == "1" and env["GOWELL_MODEL_CALL_CAP"] == "150"
    assert env["GOWELL_MAX_COST"] == "5.0" and json.loads(env["GOWELL_PRICING_JSON"])["m-plan"]["output_per_1m"] == 3.75
    assert env["ENABLE_MODEL_SUMMARIZATION"] == "0" and "GOOGLE_API_KEY" not in env


@pytest.mark.parametrize("changes", [
    {"decision": "PREPARE_ONLY"}, {"authorised_by": " "}, {"planner_model": ""}, {"verifier_model": None},
    {"max_total_calls": 151}, {"max_total_calls": True}, {"max_total_calls": 150.0}, {"max_scenario_calls": 26},
    {"max_scenario_calls": -1}, {"max_cost": 0}, {"max_cost": float("inf")}, {"max_cost": "5"}, {"max_cost": None},
    {"pricing": None}, {"pricing": {"m-plan": {"input_per_1m": 0.75}}}, {"pricing": {"other": {}}},
    {"pricing": {"m-plan": {"input_per_1m": -1, "output_per_1m": 3.75}}},
    {"verifier_model": "m-verify"},                                            # no price for the verifier
    {"expires_on": "2026-11-24"}, {"authorised_on": "2026-11-26"}, {"expires_on": "31/12/2026"},
    {"authorised_on": "yesterday"}, {"output_limit_includes_thinking": False},
    {"output_limit_includes_thinking": "true"}, {"scenario_set_sha256": "0" * 64}, {"scenario_set_sha256": None},
])
def test_D7_2_every_invalid_field_is_refused_safely(changes):
    with pytest.raises(harness.AuthorisationError):
        harness.validate_authorisation(valid(**changes), today=TODAY, scenario_sha256=SHA)


def test_D7_3_errors_name_fields_never_values():
    secret = "SECRET-LOOKING-VALUE-1234567890"
    for changes in ({"planner_model": ""}, {"max_cost": secret}, {"expires_on": secret}, {"decision": secret}):
        with pytest.raises(harness.AuthorisationError) as info:
            harness.validate_authorisation(valid(**changes), today=TODAY, scenario_sha256=SHA)
        assert secret not in str(info.value)


@pytest.mark.parametrize("content", ["{not json", "", "[1, 2]", "null", "\xff\xfe"])
def test_D7_4_malformed_files_are_refused_not_raised(tmp_path, content):
    path = tmp_path / "malformed.json"                                         # never an authorising file
    path.write_bytes(content.encode("latin-1"))
    with pytest.raises(harness.AuthorisationError):
        harness.load_authorisation(path, today=TODAY)


@pytest.mark.parametrize("path", [None, "", "does-not-exist.json"])
def test_D7_5_missing_file_is_not_authorised(path):
    with pytest.raises(harness.AuthorisationError):
        harness.load_authorisation(None if path is None else Path(path), today=TODAY)


# ===========================================================================
# D-6 Windows command
# ===========================================================================

@pytest.mark.skipif(sys.platform != "win32", reason="Windows venv layout")
def test_D6_the_documented_interpreter_exists_and_the_old_one_does_not():
    root = Path(__file__).resolve().parents[3]
    assert (root / harness.VENV_PYTHON).is_file()
    assert not (root / ".venv/Scripts/python").exists()                       # what the old command used
    cmd = harness.live_command()
    assert f"-- {harness.VENV_PYTHON} -m pytest" in cmd and harness.LIVE_TEST in cmd
    assert "GOWELL_LIVE_EVAL=1" in cmd                                         # documented, never executed here


# ===========================================================================
# D-1 summarisation
# ===========================================================================

def _cfg(enabled, trigger=10000, keep=20):
    from ai_service.src.agentic.config import ModelConfig
    models = ModelConfig()
    models.enable_summarization = enabled
    models.planner_summary_trigger_tokens = trigger
    models.planner_summary_keep_messages = keep
    from types import SimpleNamespace
    return SimpleNamespace(models=models)


def test_D1_1_the_flag_controls_whether_the_summariser_exists():
    from ai_service.src.agentic.agents.summarization import summarization_middleware
    from langchain.agents.middleware import SummarizationMiddleware
    assert summarization_middleware(_cfg(False), object()) == []
    [mw] = summarization_middleware(_cfg(True), FakeToolModel(responses=[AIMessage(content="x")]))
    assert isinstance(mw, SummarizationMiddleware)


@pytest.mark.parametrize("module_name,factory", [
    ("medical_planning_agent", "create_medical_agent"),
    ("travel_arrangement_agent", "create_travel_agent"),
    ("travel_logistics_agent", "create_logistics_agent"),
])
@pytest.mark.parametrize("enabled", [True, False])
def test_D1_2_each_planner_has_a_summariser_only_when_enabled(monkeypatch, module_name, factory, enabled):
    import importlib
    module = importlib.import_module(f"ai_service.src.agentic.agents.{module_name}")
    monkeypatch.setattr(module, "get_model", lambda role, config: FakeToolModel(responses=[AIMessage(content="x")]))
    from ai_service.src.agentic.config import AppConfig
    monkeypatch.setenv("GOCARE_DEMO_MODE", "0")
    monkeypatch.setenv("ENABLE_MODEL_SUMMARIZATION", "1" if enabled else "0")   # the real switch
    app_config = AppConfig.from_env()
    assert app_config.models.enable_summarization is enabled
    agent = getattr(module, factory)(app_config)
    nodes = " ".join(agent.get_graph().nodes)
    assert ("SummarizationMiddleware" in nodes) is enabled


def _summarising_agent(enabled, responses):
    from langchain.agents import create_agent
    from ai_service.src.agentic.agents.summarization import summarization_middleware
    model = FakeToolModel(responses=[AIMessage(content=r) for r in responses])
    return create_agent(model=model, tools=[], middleware=summarization_middleware(_cfg(enabled, trigger=5, keep=1), model))


LONG = [HumanMessage(content="a long earlier message " * 20), AIMessage(content="an earlier reply " * 20),
        HumanMessage(content="and now the question")]


@pytest.mark.asyncio
async def test_D1_3_enabled_summary_requests_are_counted_by_the_call_cap():
    budget = ModelCallBudget(150)
    agent = _summarising_agent(True, ["summary of the conversation", "final answer"])
    await agent.ainvoke({"messages": LONG}, config={"callbacks": [budget]})
    assert ModelCallBudget.used == 2                       # the summary request + the agent's own call


@pytest.mark.asyncio
async def test_D1_4_disabled_means_no_summary_request():
    budget = ModelCallBudget(150)
    agent = _summarising_agent(False, ["final answer"])
    await agent.ainvoke({"messages": LONG}, config={"callbacks": [budget]})
    assert ModelCallBudget.used == 1


@pytest.mark.asyncio
async def test_D1_5_a_summary_request_cannot_bypass_the_cap():
    budget = ModelCallBudget(1)
    agent = _summarising_agent(True, ["summary", "final answer"])
    with pytest.raises(ModelCallBudgetExceeded):
        await agent.ainvoke({"messages": LONG}, config={"callbacks": [budget]})
    assert ModelCallBudget.used == 1 and ModelCallBudget.refusals[0]["reason"] == "global_cap"


# ===========================================================================
# D-4 attribution and false-positive prevention
# ===========================================================================

def test_D4_1_paths_tell_the_departments_apart():
    assert model_call_path(META) == "travel_dept/planner/model" and department_of("travel_dept/planner/model") == "travel_dept"
    assert model_call_path({"langgraph_node": "planner"}) is None              # the generic node name alone
    assert department_of(None) is None and department_of("planner") is None


@pytest.mark.asyncio
async def test_D4_2_the_run_report_records_path_run_id_and_usage(tmp_path):
    report = RunReportHandler("t", out_dir=tmp_path)
    model = fake("ok", usage={"input_tokens": 10, "output_tokens": 2, "total_tokens": 12})
    await model.ainvoke("x", config={"callbacks": [report], "metadata": META})
    row = report._row(next(iter(report._models.values())))
    assert row["path"] == "travel_dept/planner/model" and row["usage_reported"] is True and row["run_id"]


def _rows(*paths):
    return [{"path": p, "name": "m-plan", "run_id": str(i), "input_tokens": 1, "output_tokens": 1}
            for i, p in enumerate(paths)]


L06 = next(s for s in harness.load_scenarios()["scenarios"] if s["id"] == "L06")
L05 = next(s for s in harness.load_scenarios()["scenarios"] if s["id"] == "L05")


def _step(code=None, event_type="interrupt"):
    return {"event": {"type": event_type, "data": {"planning_type": "medical_plans"}},
            "run": {"decisions": {"workflow": {"last_error_code": code}}}}


def _check(results, name):
    return next(c for c in results if c["assertion"] == name)["result"]


def test_D4_3_L06_needs_the_observed_stop_and_full_attribution():
    medical_only = harness.live_counts(_rows("medical_dept/planner/model"))
    stop = [_step(), _step("budget_review")]
    assert _check(harness.evaluate(L06, stop, live=True, counts=medical_only), "travel_calls_before_approval") == "PASS"
    no_stop = [_step(), _step()]
    assert _check(harness.evaluate(L06, no_stop, live=True, counts=medical_only), "travel_calls_before_approval") == "UNCERTAIN"
    generic = harness.live_counts([{"path": None, "name": "m-plan", "run_id": "1"}])      # "planner" only
    assert _check(harness.evaluate(L06, stop, live=True, counts=generic), "travel_calls_before_approval") == "UNCERTAIN"
    travelled = harness.live_counts(_rows("medical_dept/planner/model", "travel_dept/planner/model"))
    assert _check(harness.evaluate(L06, stop, live=True, counts=travelled), "travel_calls_before_approval") == "FAIL"


def test_D4_4_L05_needs_an_observed_currency_stop_or_refusal():
    medical_only = harness.live_counts(_rows("medical_dept/planner/model"))
    refused = [_step(), _step(event_type="error")]
    assert _check(harness.evaluate(L05, refused, live=True, counts=medical_only), "travel_calls_without_gate_pass") == "PASS"
    nothing = [_step(), {"event": {"type": "interrupt", "data": {"planning_type": "travel_arrangements"}}, "run": {}}]
    assert _check(harness.evaluate(L05, nothing, live=True, counts=medical_only), "travel_calls_without_gate_pass") == "UNCERTAIN"
    travelled = harness.live_counts(_rows("medical_dept/planner/model", "travel_dept/planner/model"))
    assert _check(harness.evaluate(L05, refused, live=True, counts=travelled), "travel_calls_without_gate_pass") == "FAIL"


# ===========================================================================
# D-5 cost guard (fake models; refusal happens before the model is invoked)
# ===========================================================================

@pytest.mark.asyncio
@pytest.mark.parametrize("g,bound,why", [
    (lambda: guard(thinking=False), {"max_output_tokens": 100}, "thinking"),
    (lambda: guard(pricing={}), {"max_output_tokens": 100}, "no owner-confirmed price"),
    (lambda: guard(), {}, "no max_output_tokens"),
    (lambda: guard(max_cost=1e-9), {"max_output_tokens": 100}, "exceeds the remaining budget"),
])
async def test_D5_1_unboundable_or_unaffordable_requests_are_refused_before_dispatch(g, bound, why):
    model = fake("never sent", **bound)
    with pytest.raises(CostGuardRefused, match=why):
        await model.ainvoke("x", config={"callbacks": [g()], "metadata": META})
    assert CostGuard.spent == 0.0 and CostGuard.reserved_total == 0.0
    assert model.bound.i == 0 if hasattr(model, "bound") else True          # the fake model produced nothing


@pytest.mark.asyncio
async def test_D5_2_non_text_content_cannot_be_bounded():
    msg = HumanMessage(content=[{"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}])
    with pytest.raises(CostGuardRefused, match="non-text"):
        await fake("x", max_output_tokens=10).ainvoke([msg], config={"callbacks": [guard()], "metadata": META})


def test_D5_3_the_bound_covers_system_instructions_messages_and_tool_definitions():
    base = input_token_bound([[HumanMessage(content="hi")]], {"max_output_tokens": 10})
    with_system = input_token_bound([[SystemMessage(content="S" * 5000), HumanMessage(content="hi")]],
                                    {"max_output_tokens": 10})
    tools = [{"name": "t", "description": "D" * 3000, "parameters": {"type": "object"}}]
    with_tools = input_token_bound([[HumanMessage(content="hi")]], {"max_output_tokens": 10, "tools": tools})
    schema = input_token_bound([[HumanMessage(content="hi")]], {"max_output_tokens": 10, "response_format": "R" * 4000})
    assert with_system >= base + 5000 and with_tools >= base + 3000 and schema >= base + 4000


@pytest.mark.asyncio
async def test_D5_4_usage_reconciles_the_reservation():
    g = guard()
    model = fake("ok", usage={"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100}, max_output_tokens=200)
    await model.ainvoke("x", config={"callbacks": [g], "metadata": META})
    assert CostGuard.reserved_total == 0.0
    assert CostGuard.spent == pytest.approx((1000 * 1.0 + 100 * 4.0) / 1e6)
    assert CostGuard.ledger[-1]["event"] == "settled"


@pytest.mark.asyncio
async def test_D5_5_no_usage_keeps_the_full_reservation():
    g = guard()
    await fake("ok", max_output_tokens=200).ainvoke("x", config={"callbacks": [g], "metadata": META})
    reserved = next(e for e in CostGuard.ledger if e["event"] == "reserved")["bound"]
    assert CostGuard.spent == pytest.approx(reserved) and CostGuard.ledger[-1]["event"] == "settled_no_usage"


class FailingModel(FakeMessagesListChatModel):
    def _generate(self, *args, **kwargs):
        raise RuntimeError("provider error after dispatch")


@pytest.mark.asyncio
async def test_D5_6_an_error_after_dispatch_keeps_the_full_reservation():
    g = guard()
    model = FailingModel(responses=[AIMessage(content="x")]).bind(max_output_tokens=200)
    with pytest.raises(RuntimeError):
        await model.ainvoke("x", config={"callbacks": [g], "metadata": META})
    reserved = next(e for e in CostGuard.ledger if e["event"] == "reserved")["bound"]
    assert CostGuard.spent == pytest.approx(reserved) and CostGuard.reserved_total == 0.0
    assert CostGuard.ledger[-1]["event"] == "settled_error"


@pytest.mark.asyncio
async def test_D5_7_usage_above_the_bound_trips_the_guard_for_every_later_request():
    g = guard()
    over = fake("ok", usage={"input_tokens": 10, "output_tokens": 999, "total_tokens": 1009}, max_output_tokens=50)
    await over.ainvoke("x", config={"callbacks": [g], "metadata": META})
    assert CostGuard.tripped and CostGuard.ledger[-1]["event"] == "bound_exceeded"
    with pytest.raises(CostGuardRefused, match="tripped"):
        await fake("y", max_output_tokens=50).ainvoke("x", config={"callbacks": [g], "metadata": META})


class SlowModel(FakeMessagesListChatModel):
    async def _agenerate(self, *args, **kwargs):
        await asyncio.sleep(0.05)
        return await super()._agenerate(*args, **kwargs)


@pytest.mark.asyncio
async def test_D5_8_concurrent_requests_can_never_jointly_exceed_the_budget():
    probe = input_token_bound([[HumanMessage(content="q")]], {"max_output_tokens": 1000})
    one = (probe * 1.0 + 1000 * 4.0) / 1e6
    g = guard(max_cost=one * 3.5)                                              # room for exactly 3
    model = SlowModel(responses=[AIMessage(content="ok")] * 10).bind(max_output_tokens=1000)
    outcomes = await asyncio.gather(*[model.ainvoke("q", config={"callbacks": [g], "metadata": META})
                                      for _ in range(10)], return_exceptions=True)
    sent = [o for o in outcomes if not isinstance(o, Exception)]
    assert len(sent) == 3 and all(isinstance(o, CostGuardRefused) for o in outcomes if isinstance(o, Exception))
    assert CostGuard.spent <= g.max_cost and CostGuard.reserved_total == 0.0


def test_D5_9_threaded_reservations_are_atomic():
    probe = input_token_bound([[HumanMessage(content="q")]], {"max_output_tokens": 1000})
    one = (probe * 1.0 + 1000 * 4.0) / 1e6
    g = guard(max_cost=one * 4.5)
    model = FakeMessagesListChatModel(responses=[AIMessage(content="ok")] * 40).bind(max_output_tokens=1000)
    ok, refused, lock = [], [], threading.Lock()
    hold = threading.Barrier(16)

    def work():
        hold.wait()
        try:
            model.invoke("q", config={"callbacks": [g], "metadata": META})
            with lock:
                ok.append(1)
        except CostGuardRefused:
            with lock:
                refused.append(1)
    threads = [threading.Thread(target=work) for _ in range(16)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(ok) <= 4 and len(ok) + len(refused) == 16 and CostGuard.spent <= g.max_cost


@pytest.mark.asyncio
async def test_D5_10_a_cost_refusal_is_not_counted_as_a_sent_call():
    budget = ModelCallBudget(150)
    with pytest.raises(CostGuardRefused):
        await fake("x", max_output_tokens=10).ainvoke(
            "x", config={"callbacks": [budget, guard(max_cost=1e-12)], "metadata": META})
    assert ModelCallBudget.used == 0 and ModelCallBudget.refusals[-1]["reason"] == "cost_guard"


def test_D5_11_the_guard_is_off_by_default_and_malformed_settings_refuse(monkeypatch):
    from ai_service.src.agentic import cost_guard
    monkeypatch.delenv(cost_guard.MAX_COST_ENV, raising=False)
    assert cost_guard.cost_guard_from_env() is None
    monkeypatch.setenv(cost_guard.MAX_COST_ENV, "abc")
    with pytest.raises(ValueError):
        cost_guard.cost_guard_from_env()
    monkeypatch.setenv(cost_guard.MAX_COST_ENV, "1.0")
    monkeypatch.setenv(cost_guard.PRICING_ENV, "[1]")
    with pytest.raises(ValueError):
        cost_guard.cost_guard_from_env()


# ===========================================================================
# Caps still enforced (regression)
# ===========================================================================

@pytest.mark.asyncio
async def test_CAP_global_and_scenario_caps_still_refuse_before_the_call():
    budget = ModelCallBudget(2)
    ModelCallBudget.begin_scenario(1)
    model = fake("a", "b", "c")
    await model.ainvoke("x", config={"callbacks": [budget]})
    with pytest.raises(ModelCallBudgetExceeded, match="scenario call cap"):
        await model.ainvoke("x", config={"callbacks": [budget]})
    ModelCallBudget.begin_scenario(1)
    await model.ainvoke("x", config={"callbacks": [budget]})
    ModelCallBudget.begin_scenario(1)
    with pytest.raises(ModelCallBudgetExceeded, match="model call cap of 2"):
        await model.ainvoke("x", config={"callbacks": [budget]})
    assert [r["reason"] for r in ModelCallBudget.refusals] == ["scenario_cap", "global_cap"]


# ===========================================================================
# D-8 statuses and coverage
# ===========================================================================

SPEC = harness.load_scenarios()


def test_D8_1_a_guard_refusal_makes_the_run_blocked_not_fail():
    failing = [{"assertion": "x", "result": "FAIL"}]
    assert harness.scenario_status(failing, ["global_cap"]) == harness.BLOCKED_BY_GLOBAL_CAP
    assert harness.scenario_status(failing, ["scenario_cap"]) == harness.BLOCKED_BY_SCENARIO_CAP
    assert harness.scenario_status(failing, ["cost_guard"]) == harness.BLOCKED_BY_COST_GUARD
    assert harness.scenario_status(failing, []) == harness.FAIL
    assert harness.scenario_status([{"result": "PASS"}, {"result": "LIVE_ONLY"}], []) == harness.PASS
    assert harness.scenario_status([{"result": "PASS"}, {"result": "UNCERTAIN"}], []) == harness.UNCERTAIN


def _result(sid, rep, status, checks=()):
    return {"scenario": sid, "repeat": rep, "status": status, "checks": list(checks)}


def test_D8_2_partial_live_coverage_is_never_complete():
    runs = harness.planned_runs(SPEC)
    assert len(runs) == 12 and [r["scenario"] for r in runs[:3]] == ["L01"] * 3
    results = [_result(r["scenario"], r["repeat"], harness.PASS, [{"result": "PASS"}]) for r in runs[:8]]
    results += [_result(r["scenario"], r["repeat"], harness.BLOCKED_BY_GLOBAL_CAP) for r in runs[8:]]
    cov = harness.coverage(SPEC, results, live=True)
    assert (cov["planned_runs"], cov["executed_runs"]) == (12, 8)
    assert cov["run_status_counts"] == {"PASS": 8, "BLOCKED_BY_GLOBAL_CAP": 4}
    assert cov["scenarios_covered"] == 6 and cov["scenarios_not_covered"] == ["L07", "L08", "L09", "L10"]
    assert cov["evaluation_complete"] is False and "NOT a complete evaluation" in cov["completeness_note"]


def test_D8_3_missing_runs_are_NOT_RUN_and_only_full_valid_coverage_is_complete():
    runs = harness.planned_runs(SPEC)
    partial = [_result(r["scenario"], r["repeat"], harness.PASS, [{"result": "PASS"}]) for r in runs[:11]]
    cov = harness.coverage(SPEC, partial, live=True)
    assert cov["run_status_counts"].get("NOT_RUN") == 1 and cov["evaluation_complete"] is False
    with_uncertain = partial + [_result(runs[11]["scenario"], runs[11]["repeat"], harness.UNCERTAIN)]
    assert harness.coverage(SPEC, with_uncertain, live=True)["evaluation_complete"] is False
    full = partial + [_result(runs[11]["scenario"], runs[11]["repeat"], harness.FAIL, [{"result": "FAIL"}])]
    cov = harness.coverage(SPEC, full, live=True)
    assert cov["evaluation_complete"] is True and cov["check_counts"]["FAIL"] == 1
    assert harness.coverage(SPEC, full, live=False)["evaluation_complete"] is False   # a dry pass never is


# ===========================================================================
# D-9 per-scenario, per-department cost
# ===========================================================================

def test_D9_1_cost_by_department_and_model_without_double_counting():
    rows = [{"run_id": "a", "path": "medical_dept/planner/model", "name": "m-plan", "input_tokens": 1000,
             "output_tokens": 100, "usage_reported": True},
            {"run_id": "a", "path": "medical_dept/planner/model", "name": "m-plan", "input_tokens": 1000,
             "output_tokens": 100, "usage_reported": True},                    # the same call twice
            {"run_id": "b", "path": "travel_dept/verifier/model", "name": "m-plan", "input_tokens": 500,
             "output_tokens": 50, "usage_reported": True}]                     # shared model id, other role
    s = harness.cost_summary(rows, PRICES)
    assert s["calls"] == 2 and (s["input_tokens"], s["output_tokens"]) == (1500, 150)
    assert [(g["department"], g["calls"]) for g in s["groups"]] == [("medical_dept", 1), ("travel_dept", 1)]
    assert s["total_cost"] == pytest.approx((1500 * 1.0 + 150 * 4.0) / 1e6)


def test_D9_2_unknown_price_or_usage_keeps_cost_unknown():
    row = {"run_id": "a", "path": "medical_dept/planner/model", "name": "m-plan", "input_tokens": 0,
           "output_tokens": 0, "usage_reported": False}
    assert harness.cost_summary([row], PRICES)["total_cost"] is None
    priced = {**row, "input_tokens": 10, "output_tokens": 1, "usage_reported": True}
    assert harness.cost_summary([priced], {})["cost_status"].startswith("UNKNOWN")


def test_D9_3_scenario_totals_reconcile_with_the_overall_total():
    a = harness.cost_summary([{"run_id": "1", "path": "medical_dept/x", "name": "m-plan", "input_tokens": 5,
                               "output_tokens": 1, "usage_reported": True}], PRICES)
    b = harness.cost_summary([{"run_id": "2", "path": "travel_dept/x", "name": "m-plan", "input_tokens": 7,
                               "output_tokens": 2, "usage_reported": True}], PRICES)
    overall = harness.cost_summary([{"run_id": "1", "path": "medical_dept/x", "name": "m-plan", "input_tokens": 5,
                                     "output_tokens": 1, "usage_reported": True},
                                    {"run_id": "2", "path": "travel_dept/x", "name": "m-plan", "input_tokens": 7,
                                     "output_tokens": 2, "usage_reported": True}], PRICES)
    assert harness.reconcile([a, b], overall)["consistent"] is True
    assert harness.reconcile([a], overall)["consistent"] is False


# ===========================================================================
# Stubs and credentials (unchanged behaviour)
# ===========================================================================

def test_STUB_1_stubs_keep_real_names_and_label_replies(monkeypatch, app_config):
    from ai_service.src.agentic.agents import travel_arrangement_agent as travel
    real = {f: getattr(travel, f)(app_config).name for f in ("create_search_flights_tool", "create_web_research_tool")}
    stub_tools.install_stub_tools(monkeypatch.setattr)
    for factory, name in real.items():
        tool = getattr(travel, factory)(app_config)
        assert tool.name == name and "EVALUATION STUB" in tool.description


@pytest.mark.asyncio
async def test_STUB_2_no_write_and_external_http_refused(monkeypatch, app_config):
    from ai_service.src.agentic.agents import travel_arrangement_agent as travel
    from ai_service.src.agentic.tools import async_http
    stub_tools.install_stub_tools(monkeypatch.setattr)
    reply = await travel.create_update_visa_knowledge_tool(app_config).ainvoke(
        {"nationality": "Indonesian", "destination": "Malaysia", "latest_rules": "x"})
    assert reply["stub"] is True and not app_config.storage.pending_review_file.exists()
    attempts = []
    stub_tools.block_external_http(monkeypatch.setattr, attempts)
    with pytest.raises(stub_tools.ExternalCallBlocked):
        await async_http.get("https://example.invalid/x")
    assert attempts == ["GET https://example.invalid/x"]


def test_CRED_a_config_repr_never_shows_a_credential():
    from ai_service.src.agentic.config import APIKeysConfig
    secret = "dummy-credential-value-for-repr-test"
    cfg = APIKeysConfig(GOOGLE_API_KEY=secret, GROQ_API_KEY=secret, SERPER_API_KEY=secret, RAPID_API_KEY=secret)
    assert secret not in repr(cfg) and cfg.google_api_key == secret
