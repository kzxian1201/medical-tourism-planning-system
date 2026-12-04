# ai_service/test/agentic/test_prohibited_provider_output_guard.py
"""Prohibited-provider text on the output paths (final runtime governance closure, 2026-12-02).

Complements test_data_governance_exclusion.py (records withheld). Here: text that NAMES a prohibited provider inside an
allowed record or in model output.
  * KB tool: the Amari Johor Bahru hotel's "nearby KPJ Puteri" values are replaced before ranking and output;
  * medical planner node (real graph, scripted model): a KPJ option is withheld, never substituted; other providers
    are untouched; with none left the step stops with an explanation;
  * the SSE serializer every user-facing event passes through: a prohibited name never leaves the API; clean events
    are byte-identical to before.
No model or network call.
"""
from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from ai_service.main import _paused_payload, sse
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.workflow_state import workflow_of
from ai_service.src.agentic.models.api import InterruptEvent, ResultEvent, StatusEvent, TokenEvent
from ai_service.src.agentic.models.common import MoneyRange, ProposalStatus
from ai_service.src.agentic.models.medical import MedicalPlanOption
from ai_service.src.agentic.models.proposal import FinalProposal, MedicalPlanSection
from ai_service.src.agentic.models.travel import AccommodationOption, TravelArrangementOutput
from ai_service.src.agentic.policies import data_governance as dg
from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kbt
from test_graph_flow import CONFIG, run, start_dated  # noqa: F401
from test_planner_retrieval_runtime_path import (  # noqa: F401  (fixtures)

    KNEE_PLAN, agents, build_kb, plan_message, real_planner, trace)

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")

REAL_DB = Path(__file__).resolve().parents[2] / "src" / "db" / "medical_knowledge.db"
KPJ_PLAN = {**KNEE_PLAN, "id": "p-kpj", "clinic_name": "KPJ Damansara Specialist Hospital",
            "clinic_location": "Kuala Lumpur"}


def _no_kpj(text: str) -> bool:
    return not dg.names_prohibited_provider(text)


# ------------------------------------------------------------------ rule
def test_redact_replaces_whole_values_and_keeps_everything_else():
    value = {"nearby_landmarks": ["KPJ Puteri Specialist", "City Square Mall"], "kpj_note": 3,
             "proximity": {"distance": "N/A (Nearby KPJ Puteri)"}, "ok": "Sunway Medical Centre"}
    out, n = dg.redact(value)
    assert n == 2 and out["nearby_landmarks"] == [dg.WITHHELD_TEXT, "City Square Mall"]
    assert out["proximity"]["distance"] == dg.WITHHELD_TEXT and out["ok"] == "Sunway Medical Centre"
    assert out["kpj_note"] == 3 and value["nearby_landmarks"][0].startswith("KPJ")       # keys kept; input unchanged
    assert dg.redact("Kpjx Clinic") == ("Kpjx Clinic", 0)                                 # whole words only


# ------------------------------------------------------------------ KB tool: the Amari Johor Bahru record
@pytest.fixture
def real_kb(tmp_path):
    if not REAL_DB.exists():
        pytest.skip("knowledge base not present")
    shutil.copy2(REAL_DB, tmp_path / "medical_knowledge.db")
    config = AppConfig.from_env()
    config.storage.db_dir = tmp_path
    return config


def _lookup(config, category, query):
    return asyncio.run(kbt.create_medical_knowledge_base_tool(config).ainvoke({"category": category, "query": query}))


@pytest.mark.parametrize("strategy", [kr.BM25, kr.KEYWORD])
def test_amari_record_returned_without_the_prohibited_landmark(real_kb, strategy):
    real_kb.kb_retrieval = strategy
    out = _lookup(real_kb, "accommodation", "Amari Johor Bahru")
    amari = [r for r in out.results if r["_entity_id"] == "acc_my_joh_02"]
    assert amari, out.message
    assert _no_kpj(json.dumps(amari)) and dg.WITHHELD_TEXT in json.dumps(amari)
    assert "City Square Mall" in json.dumps(amari)                                     # unrelated landmark kept
    assert _no_kpj(out.model_dump_json())


@pytest.mark.parametrize("strategy", [kr.BM25, kr.KEYWORD])
def test_prohibited_name_no_longer_retrieves_the_hotel(real_kb, strategy):
    real_kb.kb_retrieval = strategy
    out = _lookup(real_kb, "accommodation", "KPJ Puteri")
    assert "acc_my_joh_02" not in [r["_entity_id"] for r in out.results]           # the landmark text is not indexed
    assert _no_kpj(json.dumps(out.results))


# ------------------------------------------------------------------ medical planner node (real graph)
@pytest.mark.asyncio
async def test_only_kpj_options_stop_the_step_and_nothing_is_substituted(real_planner, tmp_path, trace):
    app = real_planner([plan_message(KPJ_PLAN)], build_kb(tmp_path / "kb"))
    await run(app, start_dated("I need a knee replacement in Kuala Lumpur"))
    snap = await app.aget_state(CONFIG)
    assert not snap.values.get("medical_plan_options") and snap.next == ()
    err = workflow_of(snap.values).errors[-1]
    assert err.details.get("code") == dg.PROHIBITED_PROVIDER_CODE and "No other hospital" in err.message
    assert snap.values["retry_ledger"]["medical"].attempts == 1                       # terminal, not retried
    proposal = FinalProposal.model_validate(snap.values["final_proposal"])            # what the user is sent
    assert proposal.medical_plan.selected_plan is None and not proposal.medical_plan.alternatives
    assert dg.PROHIBITED_OPTIONS_MESSAGE in proposal.model_dump_json()                # the user is told why


@pytest.mark.asyncio
async def test_mixed_options_keep_the_permitted_provider_unchanged(real_planner, tmp_path, trace):
    app = real_planner([plan_message(KPJ_PLAN, KNEE_PLAN)], build_kb(tmp_path / "kb"))
    await run(app, start_dated("I need a knee replacement in Kuala Lumpur"))
    snap = await app.aget_state(CONFIG)
    options = snap.values["medical_plan_options"]
    assert [o.clinic_name for o in options] == ["Synthbrook Hospital Kuala Lumpur"]
    assert snap.next == ("travel_dept",)


@pytest.mark.asyncio
async def test_a_mention_inside_a_permitted_option_is_replaced(real_planner, tmp_path, trace):
    plan = {**KNEE_PLAN, "brief_description": "Second opinion available from KPJ Tawakkal."}
    app = real_planner([plan_message(plan)], build_kb(tmp_path / "kb"))
    await run(app, start_dated("I need a knee replacement in Kuala Lumpur"))
    snap = await app.aget_state(CONFIG)
    option = snap.values["medical_plan_options"][0]
    assert option.clinic_name == "Synthbrook Hospital Kuala Lumpur"
    assert dg.WITHHELD_TEXT in option.brief_description and _no_kpj(option.model_dump_json())


# ------------------------------------------------------------------ SSE: the final output path
def _hotel(**kw):
    base = {"id": "h1", "name": "Amari Johor Bahru", "location": "Johor Bahru", "country": "Malaysia",
            "city": "Johor Bahru", "notes": "Five minutes from KPJ Puteri Specialist Hospital."}
    return AccommodationOption.model_validate({**base, **kw})


def test_travel_pause_never_sends_a_prohibited_name():
    state = {"travel_options": TravelArrangementOutput(flight_suggestions=[], accommodation_suggestions=[_hotel()])}
    line = sse(InterruptEvent(data=_paused_payload("logistics_dept", state)))
    body = json.loads(line[len("data: "):])
    assert _no_kpj(line) and body["data"]["output"][0]["notes"] == dg.WITHHELD_TEXT
    assert body["data"]["output"][0]["name"] == "Amari Johor Bahru"                    # the hotel itself stays


def test_final_result_never_sends_a_prohibited_name():
    kpj = MedicalPlanOption(id="p1", clinic_name="KPJ Puteri Specialist Hospital", estimated_cost=MoneyRange(min=1, max=2))
    ok = MedicalPlanOption(id="p2", clinic_name="Sunway Medical Centre", estimated_cost=MoneyRange(min=1, max=2))
    proposal = FinalProposal(document_title="t", status=ProposalStatus.DRAFT, disclaimer="",
                             medical_plan=MedicalPlanSection(selected_plan=kpj, alternatives=[kpj, ok]))
    line = sse(ResultEvent(data=proposal))
    assert _no_kpj(line) and "Sunway Medical Centre" in line and dg.WITHHELD_TEXT in line


def test_streamed_text_is_guarded():
    assert _no_kpj(sse(TokenEvent(content="KPJ Puteri is nearby")))


@pytest.mark.parametrize("event", [StatusEvent(content="Using medical knowledge base..."),
                                   TokenEvent(content="Sunway Medical Centre, Kuala Lumpur — café ✓")])
def test_clean_events_are_byte_identical(event):
    assert sse(event) == f"data: {event.model_dump_json()}\n\n"
