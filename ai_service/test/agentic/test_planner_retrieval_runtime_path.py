"""Planner-to-retrieval runtime path (RAG evaluation cycle, 2026-12-01).

What runs for real: the main LangGraph graph, the medical subgraph, create_medical_agent (its real tool-call
limit middleware and structured-output parsing), the real medical_knowledge_base tool against a fixture
SQLite KB, the catalogue match, the AG-11 gate, and the opt-in retrieval trace.
What is scripted: the planner MODEL only (GenericFakeChatModel). These tests therefore prove the integration
path and the deterministic behaviour around the model; they do NOT prove how a live LLM behaves.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from ai_service.src.agentic.agents import medical_planning_agent as mpa
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import graph as graph_module
from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
from ai_service.src.agentic.graph.subgraphs import medical_subgraph
from ai_service.src.agentic.graph.workflow_state import TOOL_LIMIT_CODE, workflow_of
from ai_service.src.agentic.tools import kb_retrieval as kr
from test_graph_flow import CONFIG, agents, run, start_dated  # noqa: F401  (fixture)

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")


HOSPITALS = [("hosp_kl_a", "Synthbrook Hospital Kuala Lumpur", {"city": "Kuala Lumpur",
                                                                "key_specializations": ["Orthopaedics"]}),
             ("hosp_pen_a", "Island Hospital", {"city": "George Town", "state": "Penang"})]
TREATMENTS = [("tr_knee", "Knee Replacement Surgery", {"associated_specialties": ["Orthopedics"],
                                                       "description": "Total knee replacement for arthritis."})]


def build_kb(path: Path, *, hospitals=HOSPITALS, treatments=TREATMENTS, conflict=None, empty=False) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path / "medical_knowledge.db") as con:
        con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                    "full_json TEXT, last_updated TEXT)")
        if not empty:
            for cat, rows in (("hospital", hospitals), ("treatment", treatments)):
                for eid, name, data in rows:
                    payload = {"entity_id": eid, "category": cat, "name": name, "data": data,
                               "provenance": {"source": "fixture", "is_mock_data": True}}
                    if conflict and eid == conflict[0]:
                        payload["conflict_warning"] = conflict[1]
                    con.execute("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, NULL)",
                                (eid, cat, name, json.dumps(payload)))
    con.close()
    return path


class ScriptedPlanner(GenericFakeChatModel):
    """Scripted planner model that records the messages it is given (to see what evidence reached it)."""
    seen: list = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        type(self).seen.append(list(messages))
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


def kb_call(i, category, query):
    return {"name": "medical_knowledge_base", "args": {"category": category, "query": query},
            "id": f"kb-{i}", "type": "tool_call"}


def plan_message(*options):
    return AIMessage(content=json.dumps({"medical_plan_options": list(options)}))


KNEE_PLAN = {"id": "p1", "treatment_name": "Knee Replacement Surgery", "clinic_name": "Synthbrook Hospital Kuala Lumpur",
             "clinic_location": "Kuala Lumpur",
             "estimated_cost": {"min": 3000, "max": 3000, "currency": "USD"}, "required_recovery_days": 7}


@pytest.fixture
def trace():
    records = []
    kr.add_trace_sink(records.append)
    yield records
    kr.remove_trace_sink(records.append)


@pytest.fixture
def real_planner(monkeypatch, agents, tmp_path):
    """Returns build(turns, kb_dir, strategy) -> compiled graph using the REAL medical agent."""
    def build(turns, kb_dir, strategy="keyword"):
        ScriptedPlanner.seen = []
        model = ScriptedPlanner(messages=iter(turns))
        monkeypatch.setattr(mpa, "get_model", lambda role, config: model)
        monkeypatch.setattr(medical_subgraph, "create_medical_agent", mpa.create_medical_agent)
        config = AppConfig.from_env()
        config.api.google_api_key = "dummy"
        config.demo_mode = False
        config.storage.db_dir = kb_dir
        config.kb_retrieval = strategy
        config.kb_trace = kr.TRACE_TERMS
        return graph_module.create_main_graph(config, checkpointer=memory_checkpointer(), enable_interrupts=True)
    return build


def tool_messages_seen():
    msgs = [m for batch in ScriptedPlanner.seen for m in batch if isinstance(m, ToolMessage)]
    return list({m.tool_call_id: m for m in msgs}.values())


# ---------------------------------------------------------------- supported category, evidence reaches planner
@pytest.mark.asyncio
async def test_rt01_supported_category_evidence_reaches_planner_and_plan_is_catalogue_matched(real_planner, tmp_path, trace):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospitals", "Kuala Lumpur")]),
                        plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb"))
    await run(app, start_dated())
    state = (await app.aget_state(CONFIG)).values
    assert [t["category"] for t in trace] == ["hospital"] and trace[0]["result_ids"] == ["hosp_kl_a"]
    assert trace[0]["requested_category"] == "hospitals" and trace[0]["effective_strategy"] == "keyword"
    assert "hosp_kl_a" in tool_messages_seen()[0].content            # the evidence the planner received
    option = state["medical_plan_options"][0]
    assert option.catalogue_match.hospital is not None and option.catalogue_match.hospital.entity_id == "hosp_kl_a"
    assert option.catalogue_match.treatment is None or option.catalogue_match.treatment.entity_id == "tr_knee"
    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)


@pytest.mark.asyncio
async def test_rt02_unknown_category_feedback_then_correction(real_planner, tmp_path, trace):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "orthopedics", "knee replacement")]),
                        AIMessage(content="", tool_calls=[kb_call(2, "treatment", "knee replacement")]),
                        plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb"))
    await run(app, start_dated())
    assert [(t["requested_category"], t["unknown_category"], t["n_results"]) for t in trace] == [
        ("orthopedics", True, 0), ("treatment", False, 1)]
    first = tool_messages_seen()[0].content
    assert "Unknown category 'orthopedics'" in first and "hospital, treatment" in first


@pytest.mark.asyncio
async def test_rt03_empty_kb_no_evidence_no_plan_invented(real_planner, tmp_path, trace):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospital", "Kuala Lumpur")]),
                        plan_message()], build_kb(tmp_path / "kb", empty=True))
    await run(app, start_dated())
    state = (await app.aget_state(CONFIG)).values
    assert trace[0]["status"] == "partial" and trace[0]["n_results"] == 0 and not trace[0]["unknown_category"]
    assert not state.get("medical_plan_options")
    assert "did not return any treatment options" in workflow_of(state).errors[-1].message


@pytest.mark.asyncio
async def test_rt04_category_mismatch_returns_only_records_of_the_requested_category(real_planner, tmp_path, trace):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospital", "knee replacement")]),
                        plan_message()], build_kb(tmp_path / "kb"), strategy="bm25")
    await run(app, start_dated())
    assert set(trace[0]["result_ids"]) <= {"hosp_kl_a", "hosp_pen_a"}         # never the treatment record


@pytest.mark.asyncio
async def test_rt05_query_without_category_is_rejected_by_the_schema_before_retrieval(real_planner, tmp_path, trace):
    bad = {"name": "medical_knowledge_base", "args": {"query": "knee"}, "id": "kb-x", "type": "tool_call"}
    app = real_planner([AIMessage(content="", tool_calls=[bad]), plan_message()], build_kb(tmp_path / "kb"))
    await run(app, start_dated())
    assert trace == []                                                          # the tool body never ran
    msg = tool_messages_seen()[0]
    assert msg.status == "error" and "category" in msg.content


@pytest.mark.asyncio
@pytest.mark.parametrize("strategy,effective", [("keyword", "keyword"), ("bm25", "bm25"),
                                                ("dense", "bm25"), ("hybrid", "bm25")])
async def test_rt06_strategy_selection_and_honest_fallback(real_planner, tmp_path, trace, strategy, effective):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "treatment", "knee")]), plan_message()],
                       build_kb(tmp_path / "kb"), strategy=strategy)
    await run(app, start_dated())
    assert trace[0]["configured_strategy"] == strategy and trace[0]["effective_strategy"] == effective
    assert (trace[0]["strategy_note"] is not None) == (strategy in ("dense", "hybrid"))


@pytest.mark.asyncio
async def test_rt07_retrieval_failure_is_failed_and_no_plan_invented(real_planner, tmp_path, trace):
    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "medical_knowledge.db").write_bytes(b"not a sqlite database")
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospital", "Kuala Lumpur")]), plan_message()], kb)
    await run(app, start_dated())
    state = (await app.aget_state(CONFIG)).values
    assert trace[0]["status"] == "failed" and trace[0]["n_results"] == 0
    assert not state.get("medical_plan_options")


@pytest.mark.asyncio
async def test_rt08_tool_call_limit_stops_after_six_lookups_with_specific_message(real_planner, tmp_path, trace):
    calls = [AIMessage(content="", tool_calls=[kb_call(i, "orthopedics", "knee")]) for i in range(7)]
    app = real_planner(calls + [plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb"))
    await run(app, start_dated())
    state = (await app.aget_state(CONFIG)).values
    assert len(trace) == mpa.TOOL_CALL_LIMIT == 6                               # the 7th request never ran
    err = workflow_of(state).errors[-1]
    assert err.details.get("code") == TOOL_LIMIT_CODE and not state.get("medical_plan_options")
    assert state["retry_ledger"]["medical"].attempts == 1                       # terminal, not retried


@pytest.mark.asyncio
async def test_rt09_conflict_warning_reaches_the_planner(real_planner, tmp_path, trace):
    kb = build_kb(tmp_path / "kb", conflict=("hosp_kl_a", "Bed count differs between two sources"))
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospital", "Kuala Lumpur")]),
                        plan_message(KNEE_PLAN)], kb)
    await run(app, start_dated())
    content = tool_messages_seen()[0].content
    assert "_ATTENTION_CONFLICT" in content and "Bed count differs" in content


@pytest.mark.asyncio
async def test_rt10_clinical_question_never_reaches_planner_or_retrieval(real_planner, tmp_path, trace):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospital", "x")]), plan_message(KNEE_PLAN)],
                       build_kb(tmp_path / "kb"))
    from test_graph_flow import start
    await run(app, start("Am I medically fit to fly home 10 days after a knee replacement?"))
    assert trace == [] and ScriptedPlanner.seen == []                           # no model call, no lookup


@pytest.mark.asyncio
async def test_rt11_trace_never_contains_raw_user_input(real_planner, tmp_path, trace, monkeypatch):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospitals", "Kuala Lumpur, my name is Siti")]),
                        plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb"))
    await run(app, start_dated())
    blob = json.dumps(trace)
    assert "Kuala Lumpur, my name is Siti" not in blob and "user_input" not in blob
    assert trace[0]["n_query_terms"] == 6 and len(trace[0]["query_fingerprint"]) == 16


def test_rt12_trace_is_off_by_default(monkeypatch):
    monkeypatch.delenv(kr.TRACE_ENV, raising=False)
    assert AppConfig.from_env().kb_trace == "off"
    monkeypatch.setenv(kr.TRACE_ENV, "fingerprint")
    assert AppConfig.from_env().kb_trace == "fingerprint"
    monkeypatch.setenv(kr.TRACE_ENV, "everything")
    assert AppConfig.from_env().kb_trace == "off"


def test_rt13_fingerprint_mode_omits_terms():
    out = type("O", (), {"category": "hospital", "available_categories": [], "retrieval_strategy": "bm25",
                         "retrieval_note": None, "status": None, "results": [], "total_matches": 0})()
    rec = kr.emit_trace(kr.TRACE_FINGERPRINT, requested_category="hospital", configured_strategy="bm25",
                        query_terms=["knee"], output=out, latency_ms=1.0)
    assert "query_terms" not in rec and rec["n_query_terms"] == 1
    assert kr.emit_trace(kr.TRACE_OFF, requested_category="h", configured_strategy="bm25", query_terms=[],
                         output=out, latency_ms=0) is None
