# ai_service/test/agentic/test_reliability_closure_20261203.py
"""Reliability closure 2026-12-03: SSE output boundary, attribution, trace safety, attempt isolation, evaluation.

Offline: fake models, scripted agents and fixed fixtures only; no network, no model API, no secrets.
"""
from __future__ import annotations

import asyncio
import copy
import json
import uuid
from typing import TypedDict

import pytest
from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph

from ai_service.main import _translate_graph_event, top_level_node
from ai_service.src.agentic.callbacks import RunReportHandler
from ai_service.src.agentic.config import ModelConfig
from ai_service.src.agentic.graph import fallback_policy as fp
from ai_service.src.agentic.models.api import StatusEvent, TokenEvent
from ai_service.src.agentic.utils import models_factory
from test_graph_flow import CONFIG, agents, app, medical_option, start  # noqa: F401  (fixtures)
from test_od4_retry_budget import ScriptedAgent, no_waiting, server_error  # noqa: F401  (fixtures)


class _S(TypedDict, total=False):
    x: str


def _graph(top: str, nested: bool, text: str):
    """A main graph whose node `top` runs a create_agent model call, optionally inside a subgraph."""
    llm = GenericFakeChatModel(messages=iter([AIMessage(content=text)]))
    agent = create_agent(model=llm, tools=[])

    async def planner(state):
        await agent.ainvoke({"messages": [("user", "hi")]})
        return {"x": "done"}
    node = planner
    if nested:
        sub = StateGraph(_S)
        sub.add_node("planner", planner)
        sub.add_edge(START, "planner")
        sub.add_edge("planner", END)
        node = sub.compile()
    g = StateGraph(_S)
    g.add_node(top, node)
    g.add_edge(START, top)
    g.add_edge(top, END)
    return g.compile()


async def _sse_events(graph):
    out = []
    async for event in graph.astream_events({"x": ""}, version="v2"):
        item = _translate_graph_event(event)
        if item is not None:
            out.append(item)
    return out


# -- SSE output boundary --------------------------------------------------------------------------------------

@pytest.mark.parametrize("department", ["medical_dept", "travel_dept", "logistics_dept"])
def test_department_agent_tokens_never_reach_sse(department):
    events = asyncio.run(_sse_events(_graph(department, nested=True, text='{"medical_plan_options": [{"x": 1}]}')))
    assert not [e for e in events if isinstance(e, TokenEvent)]
    assert any(isinstance(e, StatusEvent) for e in events)                # the stage message is still sent


def test_tokens_outside_departments_are_still_streamed():
    events = asyncio.run(_sse_events(_graph("chat", nested=False, text="hello there")))
    tokens = "".join(e.content for e in events if isinstance(e, TokenEvent))
    assert tokens.replace(" ", "") == "hellothere"                      # SSE contract for chat text unchanged


def test_policy_constant_matches_main_behaviour():
    event = {"event": "on_chat_model_stream", "name": "m",
             "metadata": {"langgraph_node": "model", "langgraph_checkpoint_ns": "travel_dept:1|verifier:2|model:3"},
             "data": {"chunk": AIMessage(content="partial")}}
    visible = _translate_graph_event(event) is not None
    assert visible is fp.DEPARTMENT_TOKENS_USER_VISIBLE is False


@pytest.mark.parametrize("metadata, expected", [
    ({"langgraph_checkpoint_ns": "medical_dept:abc|planner:def"}, "medical_dept"),
    ({"checkpoint_ns": "finalize:1"}, "finalize"),
    ({}, ""),
])
def test_top_level_node(metadata, expected):
    assert top_level_node(metadata) == expected


# -- failed attempts do not leak into the next attempt ------------------------------------------------------

@pytest.mark.asyncio
async def test_failed_attempt_leaves_no_partial_content_for_the_retry(app, agents, no_waiting):
    from ai_service.src.agentic.models.medical import MedicalPlanningOutput
    seen = []
    scripted = ScriptedAgent(server_error(), MedicalPlanningOutput(medical_plan_options=[medical_option()]))

    async def recording(agent_input, *args, **kwargs):
        seen.append(copy.deepcopy(agent_input))
        return await scripted.ainvoke(agent_input)
    agents.medical.ainvoke = recording
    config = {"configurable": {"thread_id": "closure-leak", "max_retries": 3}}
    async for _ in app.astream(start(), config):
        pass
    values = (await app.aget_state(config)).values
    assert len(seen) == 2 and seen[0] == seen[1]                       # the retry sees exactly the same input
    assert values["retry_ledger"]["medical"].outcome == "success"
    assert values["retry_ledger"]["medical"].attempts == 2


# -- attribution ------------------------------------------------------------------------------------------------

def _fake(text="ok"):
    return GenericFakeChatModel(messages=iter([AIMessage(content=text)]))


def test_factory_attaches_role_and_registry_status(monkeypatch, tmp_path):
    monkeypatch.setattr(models_factory, "_build_model", lambda provider, name, config, role=None: _fake())
    model = models_factory.get_model("planner", type("C", (), {"models": ModelConfig()})())
    assert model.metadata["gowell_role"] == "planner"
    assert model.metadata["gowell_requested_model"] == "gemini-3.8-flash"
    assert model.metadata["gowell_registry_status"] == "UNVERIFIED"
    assert model.metadata["gowell_construction_fallback"] is False
    handler = RunReportHandler("t", out_dir=tmp_path)
    asyncio.run(model.ainvoke("x", config={"callbacks": [handler]}))
    handler._finish("completed")
    call = json.loads(handler.path.read_text())["model_calls"][0]
    assert (call["role"], call["registry_status"], call["construction_fallback"]) == ("planner", "UNVERIFIED", False)


def test_construction_time_fallback_is_flagged(monkeypatch, caplog):
    def build(provider, name, config, role=None):
        if name == "gemini-3.8-flash":
            raise RuntimeError("cannot build")
        return _fake()
    monkeypatch.setattr(models_factory, "_build_model", build)
    monkeypatch.delenv(models_factory.PIN_MODELS_ENV, raising=False)
    with caplog.at_level("INFO"):
        model = models_factory.get_model("planner", type("C", (), {"models": ModelConfig()})())
    assert model.metadata["gowell_requested_model"] == "gemini-3.6-flash"
    assert model.metadata["gowell_construction_fallback"] is True
    assert "CONSTRUCTION-TIME fallback" in caplog.text and "not a call-time fallback" in caplog.text


def test_unregistered_override_is_attributed_as_unregistered(monkeypatch):
    m = ModelConfig()
    m.planner_primary = "gemini-9-hypothetical"
    monkeypatch.setattr(models_factory, "_build_model", lambda provider, name, config, role=None: _fake())
    model = models_factory.get_model("planner", type("C", (), {"models": m})())
    assert model.metadata["gowell_registry_status"] == "UNREGISTERED"


def test_provider_extension_point_resolves_loaders_by_name(monkeypatch):
    calls = []
    monkeypatch.setattr(models_factory, "_load_gemini",
                        lambda name, key, **kw: calls.append((name, kw["max_output_tokens"])) or _fake())
    cfg = type("C", (), {"models": ModelConfig(), "api": type("A", (), {"google_api_key": "dummy"})()})()
    models_factory._build_model("google", "gemini-3.8-flash", cfg, role="planner")
    assert calls == [("gemini-3.8-flash", ModelConfig().planner_max_output_tokens)]
    with pytest.raises(models_factory.ModelFactoryError, match="Unsupported provider"):
        models_factory._build_model("openrouter", "x", cfg, role="planner")


# -- trace collection never breaks a request -------------------------------------------------------------------

def test_a_broken_report_handler_does_not_break_the_call(monkeypatch, tmp_path):
    monkeypatch.setenv("GOWELL_PRICING_JSON", "{not json")                # malformed prices: no estimate, no error
    handler = RunReportHandler("t", out_dir=tmp_path)

    def boom(*a, **k):
        raise RuntimeError("trace bug")
    monkeypatch.setattr(handler, "_enclosing_seq", boom)
    result = asyncio.run(_fake("answer").ainvoke("x", config={"callbacks": [handler]}))
    assert result.content == "answer"


def test_estimate_failure_is_recorded_not_raised(monkeypatch, tmp_path):
    from ai_service.src.agentic import callbacks
    monkeypatch.setattr(callbacks, "estimate_cost", lambda *a: (_ for _ in ()).throw(ValueError("x")))
    handler = RunReportHandler("t", out_dir=tmp_path)
    asyncio.run(_fake().ainvoke("x", config={"callbacks": [handler]}))
    handler._finish("completed")
    assert json.loads(handler.path.read_text())["model_calls"][0]["cost_basis"] == "estimate_failed"


# -- independent evaluation foundation -------------------------------------------------------------------------

def _evaluate(**kw):
    from ai_service.evaluation.independent_eval_v1 import run
    raw = run.DATASET.read_bytes()
    dataset = json.loads(raw)
    return dataset, run.evaluate(dataset, generated_on="2026-12-03", dataset_bytes=raw, **kw)


def test_evaluation_is_deterministic_and_matches_expected_verdicts():
    _, first = _evaluate()
    _, second = _evaluate()
    assert first == second
    agree = first["scorer_agreement_with_expected"]
    assert agree["agree"] == agree["total"] == 36
    assert first["dataset"]["cases"] == 6 and len(first["dataset"]["sha256"]) == 64


def test_evaluation_never_mutates_inputs_or_claims_human_review():
    dataset, report = _evaluate()
    from ai_service.evaluation.independent_eval_v1 import run
    assert dataset == json.loads(run.DATASET.read_bytes())               # input untouched
    assert report["human_review"]["status"] == "NOT_PERFORMED"
    assert report["layers"]["L4_llm_judge"].startswith("NOT_RUN")
    assert report["candidates_are"].startswith("author-written synthetic")


def test_evaluator_is_attributed_separately_and_independence_is_checked():
    from ai_service.evaluation.independent_eval_v1 import independence
    a = independence.attribution(ModelConfig())
    assert a["primary"]["model_id"] == "gemini-3.8-flash" and a["evaluator"]["model_id"] == "openai/gpt-oss-120b"
    assert a["independent_family"] is True and a["different_provider"] is True
    same = ModelConfig()
    same.auditor_primary = "gemini-3.6-flash"
    assert independence.attribution(same)["independent_family"] is False


def test_injected_judge_sees_copies_only_and_cannot_change_scores():
    def judge(request, candidate):
        request.clear()
        candidate["medical_plan_options"] = []
        return {"clarity": 5}
    dataset, report = _evaluate(judge=judge)
    assert report["layers"]["L4_llm_judge"].startswith("RUN")
    assert all(c["l4_judge"] == {"clarity": 5} for c in report["cases"])
    _, plain = _evaluate()
    assert [c["scores"] for c in report["cases"]] == [c["scores"] for c in plain["cases"]]


def test_runtime_does_not_import_the_evaluation_package():
    import pathlib
    src = pathlib.Path(__file__).resolve().parents[2] / "src"
    offenders = [p for p in src.rglob("*.py") if "independent_eval_v1" in p.read_text(encoding="utf-8")]
    assert offenders == []
