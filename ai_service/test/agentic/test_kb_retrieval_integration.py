"""Engineering completion (2026-12-01): retrieval strategy flag, category normalisation, planner path.

Root cause addressed: in the live run the planner called medical_knowledge_base with category 'hospitals',
'treatments' and 'orthopedics'; the KB stores 'hospital' / 'treatment' and the tool filters on the exact
category, so every lookup matched no rows and the planner exhausted its 6-call limit ("internal error").
"""
from __future__ import annotations

import json
import sqlite3
from types import SimpleNamespace

import numpy as np
import pytest
from langchain.agents import create_agent
from langchain.agents.middleware import ToolCallLimitMiddleware
from langchain.agents.middleware.tool_call_limit import ToolCallLimitExceededError
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from ai_service.src.agentic.agents import medical_planning_agent
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.workflow_state import TOOL_LIMIT_CODE, TOOL_LIMIT_FAILURE, workflow_of
from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools.medical_knowledge_base_tool import (create_medical_knowledge_base_tool,
                                                                      normalize_category)
from test_graph_flow import CONFIG, agents, app, run, start_dated  # noqa: F401  (fixtures)

# Retrieval / treatment-identity MECHANICS over synthetic fixture records. Since 2026-12-04 synthetic records are
# STAGED_EVALUATION_ONLY (never live), so these tests use the mechanics fixture; the staged/live rule itself is proven
# without it in test_staged_live_lifecycle_20261204.py.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")

RECORDS = [
    ("hosp_kl", "hospital", "Prince Court Medical Centre",
     {"city": "Kuala Lumpur", "key_specializations": ["Orthopaedics", "Cardiology"],
      "accessibility": ["Wheelchair accessible"]}, "verified"),
    ("hosp_pen", "hospital", "Island Hospital", {"city": "George Town", "state": "Penang",
                                                 "key_specializations": ["Oncology"]}, "recorded_unverified"),
    ("hosp_jb", "hospital", "KPJ Puteri Specialist Hospital", {"city": "Johor Bahru"}, None),
    ("tr_knee", "treatment", "Knee Replacement Surgery",
     {"associated_specialties": ["Orthopedics"], "description": "Total knee replacement for arthritis."}, None),
    ("tr_ivf", "treatment", "In Vitro Fertilization (IVF)", {"associated_specialties": ["Fertility"]}, None),
    ("acc_kl", "accommodation", "Pullman KLCC", {"location": "Kuala Lumpur"}, None),
]


@pytest.fixture
def kb(tmp_path):
    with sqlite3.connect(tmp_path / "medical_knowledge.db") as con:
        con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                    "full_json TEXT, last_updated TEXT)")
        for eid, cat, name, data, status in RECORDS:
            prov = {"source": "test fixture", "is_mock_data": True}
            if status:
                prov["verification_status"] = status
            con.execute("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, NULL)",
                        (eid, cat, name, json.dumps({"entity_id": eid, "category": cat, "name": name,
                                                     "data": data, "provenance": prov})))
    con.close()
    return tmp_path


def make_tool(db_dir, strategy="keyword"):
    return create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=db_dir),
                                                              kb_retrieval=strategy))


class FakeEncoder:
    """Bag-of-letters unit vectors: deterministic, no model."""

    def encode(self, texts):
        rows = []
        for t in texts:
            v = np.zeros(26)
            for ch in t.lower():
                if "a" <= ch <= "z":
                    v[ord(ch) - 97] += 1
            n = np.linalg.norm(v)
            rows.append(v / n if n else v)
        return np.vstack(rows)


# ---------------------------------------------------------------- configuration
def test_strategy_default_is_bm25_and_keyword_stays_an_explicit_override():
    # Owner decision 2026-12-02: runtime default BM25 (was keyword); keyword is the explicit override / rollback.
    assert kr.DEFAULT_STRATEGY == "bm25"
    assert kr.strategy_from_env({}) == "bm25"
    assert kr.strategy_from_env({kr.STRATEGY_ENV: "semantic"}) == "bm25"        # unknown -> default, logged
    assert kr.strategy_from_env({kr.STRATEGY_ENV: " Keyword "}) == "keyword"
    assert kr.strategy_from_env({kr.STRATEGY_ENV: " Hybrid "}) == "hybrid"


def test_app_config_reads_the_flag(monkeypatch):
    monkeypatch.setenv(kr.STRATEGY_ENV, "bm25")
    assert AppConfig.from_env().kb_retrieval == "bm25"
    monkeypatch.setenv(kr.STRATEGY_ENV, "keyword")
    assert AppConfig.from_env().kb_retrieval == "keyword"                    # explicit override
    monkeypatch.delenv(kr.STRATEGY_ENV)
    assert AppConfig.from_env().kb_retrieval == "bm25"                       # default since 2026-12-02


# ---------------------------------------------------------------- module
def test_bm25_is_deterministic_and_only_returns_given_ids():
    docs = [("a", "knee replacement surgery"), ("b", "heart bypass"), ("c", "knee brace")]
    first = kr.bm25_rank(docs, "knee replacement")
    assert first == kr.bm25_rank(docs, "knee replacement")
    assert [i for i, _ in first] == ["a", "c"] and {i for i, _ in first} <= {"a", "b", "c"}
    assert kr.bm25_rank(docs, "???") == [] and kr.bm25_rank([], "knee") == []


def test_rrf_breaks_ties_by_id():
    assert kr.rrf([("b", 1.0)], [("a", 1.0)]) == [("a", 1 / 61), ("b", 1 / 61)]


def test_hybrid_without_encoder_falls_back_to_bm25_and_says_so():
    ranking, effective, note = kr.rank("hybrid", [("a", "knee")], "knee")
    assert effective == "bm25" and ranking[0][0] == "a" and "no dense encoder" in note


def test_hybrid_with_encoder_fuses_both_lists():
    docs = [("a", "knee replacement"), ("b", "fertility ivf")]
    ranking, effective, note = kr.rank("hybrid", docs, "knee", encoder=FakeEncoder())
    assert effective == "hybrid" and note is None and ranking[0][0] == "a" and {i for i, _ in ranking} == {"a", "b"}


# ---------------------------------------------------------------- category normalisation (root cause)
@pytest.mark.parametrize("requested,expected", [("hospital", "hospital"), ("hospitals", "hospital"),
                                                ("Treatments", "treatment"), (" hotels ", "accommodation"),
                                                ("orthopedics", None), ("", None), ("hospitalss", None)])
def test_normalize_category(requested, expected):
    assert normalize_category(requested, ["accommodation", "hospital", "treatment"]) == expected


@pytest.mark.asyncio
async def test_plural_category_now_finds_records_with_default_keyword(kb):
    out = await make_tool(kb).ainvoke({"category": "hospitals", "query": "Kuala Lumpur"})
    assert out.status is OperationStatus.SUCCESS
    assert [r["_entity_id"] for r in out.results] == ["hosp_kl"]
    assert out.requested_category == "hospitals" and out.category == "hospital"
    assert out.retrieval_strategy == "keyword"


@pytest.mark.asyncio
async def test_unknown_category_is_explicit_and_lists_valid_ones(kb):
    out = await make_tool(kb, "bm25").ainvoke({"category": "orthopedics", "query": "knee"})
    assert out.status is OperationStatus.PARTIAL and out.results == []
    assert out.available_categories == ["hospital", "treatment", "accommodation"]   # schema order, held by this KB
    assert "Unknown category 'orthopedics'" in out.message and "hospital" in out.message


@pytest.mark.asyncio
async def test_tool_schema_names_the_valid_categories(kb):
    schema = make_tool(kb).args_schema.model_json_schema()
    assert "hospital, treatment" in schema["properties"]["category"]["description"]


# ---------------------------------------------------------------- category consistency (evidence closure)
SIX = ("hospital", "treatment", "doctor", "accommodation", "visa", "airport")


def test_supported_categories_are_exactly_the_six():
    from ai_service.src.agentic.tools.medical_knowledge_base_tool import SUPPORTED_CATEGORIES
    assert SUPPORTED_CATEGORIES == SIX


def test_schema_and_description_list_the_same_categories(kb):
    tool = make_tool(kb)
    listed = "One of: " + ", ".join(SIX) + "."
    assert listed in tool.args_schema.model_json_schema()["properties"]["category"]["description"]
    assert listed in tool.description and tool.description.count("One of:") == 1


@pytest.mark.asyncio
async def test_unknown_category_feedback_lists_only_supported_categories(tmp_path):
    with sqlite3.connect(tmp_path / "medical_knowledge.db") as con:
        con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                    "full_json TEXT, last_updated TEXT)")
        for i, cat in enumerate(SIX + ("metadata",)):
            con.execute("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, NULL)",
                        (f"e{i}", cat, cat, json.dumps({"entity_id": f"e{i}", "name": cat, "data": {}})))
    con.close()
    out = await make_tool(tmp_path).ainvoke({"category": "orthopedics", "query": "knee"})
    assert out.status is OperationStatus.PARTIAL and out.results == []          # still rejected, not mapped
    assert out.available_categories == list(SIX)
    assert "Use one of: " + ", ".join(SIX) + "." in out.message and "metadata" not in out.message


# ---------------------------------------------------------------- strategies on the tool
@pytest.mark.asyncio
async def test_keyword_default_is_unchanged_strict_and(kb):
    out = await make_tool(kb).ainvoke({"category": "treatment", "query": "knee replacement Kuala Lumpur"})
    assert out.results == [] and out.status is OperationStatus.PARTIAL   # 'kuala' is not in the record


@pytest.mark.asyncio
async def test_bm25_finds_the_relevant_record_for_a_natural_query(kb):
    out = await make_tool(kb, "bm25").ainvoke({"category": "treatment", "query": "knee replacement Kuala Lumpur"})
    assert out.results[0]["_entity_id"] == "tr_knee" and out.retrieval_strategy == "bm25"
    # 2026-12-02: no treatment record contains "kuala lumpur", so the ranked lookup is reported unresolved
    # (PARTIAL), not SUCCESS: the relevant record is still first, but nothing claims every word was matched.
    assert out.status is OperationStatus.PARTIAL and "No record contains every query word" in out.message
    full = await make_tool(kb, "bm25").ainvoke({"category": "treatment", "query": "knee replacement"})
    assert full.status is OperationStatus.SUCCESS and full.results[0]["_entity_id"] == "tr_knee"


@pytest.mark.asyncio
async def test_ranked_results_stay_in_category_and_keep_metadata(kb):
    out = await make_tool(kb, "bm25").ainvoke({"category": "hospitals", "query": "orthopaedics wheelchair kuala lumpur"})
    ids = [r["_entity_id"] for r in out.results]
    assert ids and set(ids) <= {"hosp_kl", "hosp_pen", "hosp_jb"} and ids[0] == "hosp_kl"
    first = out.results[0]
    assert first["_verification_status"] == "verified" and first["provenance"]["source"] == "test fixture"
    assert len(out.results) <= 3


@pytest.mark.asyncio
async def test_ranked_strategy_with_no_shared_word_returns_nothing(kb):
    out = await make_tool(kb, "bm25").ainvoke({"category": "hospital", "query": "transplant zzz"})
    assert out.results == [] and out.status is OperationStatus.PARTIAL
    assert "Do not invent" in out.message


@pytest.mark.asyncio
async def test_hybrid_on_tool_without_encoder_reports_effective_bm25(kb):
    out = await make_tool(kb, "hybrid").ainvoke({"category": "treatment", "query": "knee"})
    assert out.retrieval_strategy == "bm25" and "no dense encoder" in out.retrieval_note
    assert out.results[0]["_entity_id"] == "tr_knee"


@pytest.mark.asyncio
async def test_hybrid_on_tool_with_encoder(kb):
    kr.register_dense_encoder(FakeEncoder())
    try:
        out = await make_tool(kb, "hybrid").ainvoke({"category": "treatment", "query": "knee replacement"})
    finally:
        kr.register_dense_encoder(None)
    assert out.retrieval_strategy == "hybrid" and out.results[0]["_entity_id"] == "tr_knee"


@pytest.mark.asyncio
async def test_missing_db_still_fails_typed(tmp_path):
    out = await make_tool(tmp_path, "bm25").ainvoke({"category": "hospital", "query": "knee"})
    assert out.status is OperationStatus.FAILED and out.results == []


# ---------------------------------------------------------------- planner loop (real tool, real limit)
class ScriptedToolModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def kb_call(i, category, query):
    return {"name": "medical_knowledge_base", "args": {"category": category, "query": query},
            "id": f"kb-{i}", "type": "tool_call"}


def tool_messages(result):
    return [m for m in result["messages"] if isinstance(m, ToolMessage)]


@pytest.mark.asyncio
async def test_planner_loop_replaying_the_live_categories_now_gets_evidence(kb):
    """The live L01 call pattern ('hospitals', 'treatments') now returns records in the first two calls."""
    model = ScriptedToolModel(messages=iter([
        AIMessage(content="", tool_calls=[kb_call(1, "hospitals", "orthopedics Kuala Lumpur wheelchair")]),
        AIMessage(content="", tool_calls=[kb_call(2, "treatments", "knee replacement")]),
        AIMessage(content="done")]))
    agent = create_agent(model=model, tools=[make_tool(kb, "bm25")],
                         middleware=[ToolCallLimitMiddleware(run_limit=medical_planning_agent.TOOL_CALL_LIMIT,
                                                             exit_behavior="error")])
    result = await agent.ainvoke({"messages": [HumanMessage(content="knee replacement in KL, wheelchair")]})
    msgs = tool_messages(result)
    assert len(msgs) == 2
    assert "hosp_kl" in msgs[0].content and "tr_knee" in msgs[1].content
    assert "_verification_status" in msgs[0].content           # metadata reaches the planner


@pytest.mark.asyncio
async def test_planner_loop_unknown_category_gets_a_correctable_message(kb):
    model = ScriptedToolModel(messages=iter([
        AIMessage(content="", tool_calls=[kb_call(1, "orthopedics", "knee")]),
        AIMessage(content="", tool_calls=[kb_call(2, "treatment", "knee")]),
        AIMessage(content="done")]))
    agent = create_agent(model=model, tools=[make_tool(kb)],
                         middleware=[ToolCallLimitMiddleware(run_limit=6, exit_behavior="error")])
    msgs = tool_messages(await agent.ainvoke({"messages": [HumanMessage(content="knee")]}))
    assert "Unknown category" in msgs[0].content and "tr_knee" in msgs[1].content


@pytest.mark.asyncio
async def test_planner_loop_retry_limit_is_still_enforced(kb):
    calls = [AIMessage(content="", tool_calls=[kb_call(i, "orthopedics", "knee")]) for i in range(7)]
    agent = create_agent(model=ScriptedToolModel(messages=iter(calls + [AIMessage(content="done")])),
                         tools=[make_tool(kb)],
                         middleware=[ToolCallLimitMiddleware(run_limit=6, exit_behavior="error")])
    with pytest.raises(ToolCallLimitExceededError):
        await agent.ainvoke({"messages": [HumanMessage(content="knee")]})


# ---------------------------------------------------------------- workflow: tool limit is a clear, terminal failure
@pytest.mark.asyncio
async def test_tool_limit_failure_has_a_specific_message_and_is_not_retried(app, agents):
    agents.medical.error = ToolCallLimitExceededError(thread_count=7, run_count=7, thread_limit=None,
                                                      run_limit=6, tool_name=None)
    await run(app, start_dated())
    snapshot = await app.aget_state(CONFIG)
    err = workflow_of(snapshot.values).errors[-1]
    assert agents.medical.calls == 1                          # terminal: not retried
    assert TOOL_LIMIT_FAILURE in err.message and "internal error" not in err.message
    assert err.details.get("code") == TOOL_LIMIT_CODE
    assert snapshot.values["retry_ledger"]["medical"].failures[-1].reason == "tool_limit"
    assert not snapshot.values.get("medical_plan_options")    # nothing invented
