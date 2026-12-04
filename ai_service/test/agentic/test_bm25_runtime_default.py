"""BM25 runtime default (owner decision 2026-12-02, controlled execution).

Proves on the REAL runtime path (AppConfig.from_env -> create_medical_knowledge_base_tool / create_main_graph with
the real medical agent and a scripted planner MODEL) that:
  * with GOWELL_KB_RETRIEVAL unset the tool executes BM25, and says so (output + trace);
  * GOWELL_KB_RETRIEVAL=keyword is an explicit override that executes keyword (rollback);
  * a BM25 failure is reported as a failure under bm25, never a silent fall back to keyword;
  * hard constraints still hold under the default: wrong treatment and wrong city never become accepted candidates,
    unanswerable lookups do not manufacture evidence.
No model or network call.
"""
from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from ai_service.src.agentic.agents import medical_planning_agent as mpa
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import graph as graph_module
from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
from ai_service.src.agentic.graph.subgraphs import medical_subgraph
from ai_service.src.agentic.graph.workflow_state import workflow_of
from ai_service.src.agentic.policies import intent_sovereignty as isov
from ai_service.src.agentic.policies import treatment_identity as ti
from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kbt
from test_graph_flow import CONFIG, agents, run, start_dated  # noqa: F401
from test_planner_retrieval_runtime_path import KNEE_PLAN, ScriptedPlanner, kb_call, plan_message  # noqa: F401

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")


REAL_DB = Path(__file__).resolve().parents[2] / "src" / "db" / "medical_knowledge.db"


@pytest.fixture
def default_config(monkeypatch, tmp_path):
    """AppConfig exactly as the runtime builds it with GOWELL_KB_RETRIEVAL unset, on a COPY of the real KB."""
    if not REAL_DB.exists():
        pytest.skip("knowledge base not present")
    monkeypatch.delenv(kr.STRATEGY_ENV, raising=False)
    config = AppConfig.from_env()
    config.storage.db_dir = tmp_path
    shutil.copy2(REAL_DB, tmp_path / "medical_knowledge.db")
    return config


@pytest.fixture
def trace():
    records = []
    kr.add_trace_sink(records.append)
    yield records
    kr.remove_trace_sink(records.append)


def lookup(config, category, query):
    return asyncio.run(kbt.create_medical_knowledge_base_tool(config).ainvoke({"category": category, "query": query}))


# ------------------------------------------------------------------ selection
def test_unset_env_gives_bm25_in_the_runtime_config_and_the_tool_executes_it(default_config):
    assert default_config.kb_retrieval == "bm25"
    out = lookup(default_config, "treatment", "knee replacement surgery cost")
    assert out.retrieval_strategy == "bm25" and out.retrieval_note is None
    assert [r["_entity_id"] for r in out.results][:1] == ["treatment_ortho_01"]
    assert "ranked candidate" in out.message                          # never "matching" for a ranked result


def test_explicit_keyword_override_executes_keyword(default_config, monkeypatch):
    monkeypatch.setenv(kr.STRATEGY_ENV, "keyword")
    config = AppConfig.from_env()
    config.storage.db_dir = default_config.storage.db_dir
    out = lookup(config, "treatment", "knee replacement")
    assert config.kb_retrieval == "keyword" and out.retrieval_strategy == "keyword"
    assert out.message.startswith("Retrieved 1 matching knowledge entities.")


def test_trace_records_bm25_as_configured_and_effective(default_config, trace):
    default_config.kb_trace = kr.TRACE_FINGERPRINT
    lookup(default_config, "hospital", "Kuala Lumpur")
    assert trace[0]["configured_strategy"] == "bm25" and trace[0]["effective_strategy"] == "bm25"
    assert "query_terms" not in trace[0]                              # fingerprint mode: no query text


def test_a_tool_built_without_any_strategy_attribute_uses_the_default():
    from types import SimpleNamespace
    out = asyncio.run(kbt.create_medical_knowledge_base_tool(
        SimpleNamespace(storage=SimpleNamespace(db_dir=REAL_DB.parent))).ainvoke({"category": "visa", "query": "MDAC"}))
    assert out.retrieval_strategy == "bm25"


# ------------------------------------------------------------------ failure is never a silent keyword fallback
def test_bm25_failure_is_reported_as_a_bm25_failure(default_config, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("fts unavailable")
    monkeypatch.setattr(kr, "bm25_rank", boom)
    out = lookup(default_config, "treatment", "knee replacement")
    assert out.status.value == "failed" and out.results == [] and out.retrieval_strategy == "bm25"


def test_missing_kb_is_reported_under_the_configured_strategy(tmp_path, monkeypatch):
    monkeypatch.delenv(kr.STRATEGY_ENV, raising=False)
    config = AppConfig.from_env()
    config.storage.db_dir = tmp_path                                  # no database file
    out = lookup(config, "treatment", "knee")
    assert out.status.value == "failed" and out.retrieval_strategy == "bm25"


# ------------------------------------------------------------------ hard constraints under the default
def test_wrong_treatment_never_returned_under_the_default(default_config):
    out = lookup(default_config, "treatment", "hip replacement")
    assert out.results == [] and "treatment_ortho_01" in out.rejected_incompatible
    assert ti.compare("hip replacement", "Knee Replacement Surgery").outcome == ti.INCOMPATIBLE


def test_unanswerable_treatment_lookup_manufactures_no_evidence(default_config):
    out = lookup(default_config, "treatment", "liver transplant")
    assert out.results == [] and out.status.value == "partial" and "Do not invent" in out.message


@pytest.fixture
def default_graph(monkeypatch, agents, default_config):
    """The REAL main graph + REAL medical agent + REAL KB tool built from the default runtime config."""
    def build(turns):
        ScriptedPlanner.seen = []
        model = ScriptedPlanner(messages=iter(turns))
        monkeypatch.setattr(mpa, "get_model", lambda role, config: model)
        monkeypatch.setattr(medical_subgraph, "create_medical_agent", mpa.create_medical_agent)
        default_config.api.google_api_key = "dummy"
        default_config.demo_mode = False
        default_config.kb_trace = kr.TRACE_FINGERPRINT
        return graph_module.create_main_graph(default_config, checkpointer=memory_checkpointer(), enable_interrupts=True)
    return build


@pytest.mark.asyncio
async def test_planner_path_runs_bm25_by_default_and_a_wrong_city_candidate_never_becomes_a_plan(default_graph, trace):
    johor = {**KNEE_PLAN, "clinic_name": "Gleneagles Hospital Medini Johor", "clinic_location": "Johor"}
    app = default_graph([AIMessage(content="", tool_calls=[kb_call(1, "hospital", "orthopaedics Kuala Lumpur")]),
                         plan_message(johor)])
    await run(app, start_dated("I need a knee replacement in Kuala Lumpur", medicalDestinationCity="Kuala Lumpur"))
    state = (await app.aget_state(CONFIG)).values
    assert trace[0]["effective_strategy"] == "bm25"
    assert not state.get("medical_plan_options")                      # the Johor clinic is not a candidate
    assert workflow_of(state).errors[-1].details.get("code") == isov.CITY_MISMATCH_CODE


@pytest.mark.asyncio
async def test_planner_path_default_bm25_keeps_a_valid_kl_knee_plan(default_graph, trace):
    kl = {**KNEE_PLAN, "clinic_name": "Prince Court Medical Centre", "clinic_location": "Kuala Lumpur"}
    app = default_graph([AIMessage(content="", tool_calls=[kb_call(1, "treatment", "knee replacement")]),
                         plan_message(kl)])
    await run(app, start_dated("I need a knee replacement in Kuala Lumpur", medicalDestinationCity="Kuala Lumpur"))
    snap = await app.aget_state(CONFIG)
    option = snap.values["medical_plan_options"][0]
    assert trace[0]["effective_strategy"] == "bm25" and trace[0]["result_ids"][0] == "treatment_ortho_01"
    assert option.location_check["outcome"] == isov.MATCH
    assert option.location_check["evidence"] == isov.CATALOGUE_RECORDED   # recorded, never "verified"
    assert snap.next == ("travel_dept",)


# ------------------------------------------------------------------ unanswerable lookups stay unresolved under BM25
@pytest.mark.parametrize("query", ["Mount Elizabeth Hospital", "Bumrungrad International Hospital",
                                   "Pantai Hospital Kuala Lumpur"])          # reviewed not_in_kb cases KB-21..23
def test_a_provider_not_in_the_kb_is_unresolved_even_though_bm25_returns_records(default_config, query):
    out = lookup(default_config, "hospital", query)
    assert out.retrieval_strategy == "bm25" and out.results                  # related records are still shown...
    assert out.status.value == "partial"                                     # ...but the lookup is NOT resolved
    assert "may not be in the knowledge base" in out.message
    assert "do not present any of them as the requested one" in out.message


@pytest.mark.parametrize("query,first", [("Prince Court Medical Centre", "hosp_my_kl_01"),
                                         ("Sunway Medical Centre", "hosp_my_sel_01")])
def test_a_provider_in_the_kb_is_resolved_and_first(default_config, query, first):
    out = lookup(default_config, "hospital", query)
    assert out.status.value == "success" and out.results[0]["_entity_id"] == first


def test_keyword_override_still_abstains_on_a_provider_not_in_the_kb(default_config):
    default_config.kb_retrieval = "keyword"
    out = lookup(default_config, "hospital", "Mount Elizabeth Hospital")
    assert out.results == [] and out.status.value == "partial"
