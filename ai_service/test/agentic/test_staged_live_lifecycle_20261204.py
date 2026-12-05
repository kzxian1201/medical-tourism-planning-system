# ai_service/test/agentic/test_staged_live_lifecycle_20261204.py
"""Staged / live data lifecycle, output labelling, currency provenance and fixture audit (final architecture sprint,
2026-12-04). Real governance: no test here uses the `kb_rights_gate_neutral` fixture.

  * five dispositions, kept separate from verification / source / rights fields;
  * promotion gate: every check required, human approval only, freshness, identity;
  * a staged open-licence evaluation corpus loaded into a KB is NOT live;
  * register v1.1 agrees with the policy, 0 LIVE_APPROVED;
  * restricted provider in model output is labelled (not withheld); prohibited still withheld;
  * currency tool keeps source, rate timestamp, retrieval time, staleness and attribution; unknown stays unknown;
  * `kb_rights_gate_neutral` is test-only and used only by designated retrieval-mechanics modules.
"""
from __future__ import annotations

import asyncio
import json
import re
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.subgraphs.medical_subgraph import restricted_provider_label
from ai_service.src.agentic.models.common import MoneyRange
from ai_service.src.agentic.models.medical import MedicalPlanOption
from ai_service.src.agentic.policies import data_governance as dg
from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kbt
from ai_service.src.agentic.tools.currency_converter_tool import create_currency_converter_tool
from ai_service.test.agentic.governance_fixtures import promoted_provenance
from http_mock_support import use_http
from test_graph_flow import CONFIG, run, start_dated  # noqa: F401
from test_planner_retrieval_runtime_path import (  # noqa: F401  (fixtures)
    KNEE_PLAN, agents, build_kb, plan_message, real_planner, trace)
from test_tools_common import make_config

ROOT = Path(__file__).resolve().parents[3]
CORPUS = ROOT / "ai_service" / "evaluation" / "final_eval_v1" / "dataset"
TODAY = date(2026, 12, 4)


# ------------------------------------------------------------------ vocabulary
def test_five_dispositions_and_reason_mapping():
    assert dg.DISPOSITIONS == ("LIVE_APPROVED", "STAGED_EVALUATION_ONLY", "QUARANTINED_PENDING_RIGHTS",
                               "EXCLUDED_PROHIBITED", "WITHHELD_PERSONAL_DATA")
    assert set(dg.DISPOSITION_BY_REASON) == set(dg.REASONS)
    assert dg.runtime_disposition("hospital", "hosp_my_joh_02", "x", promoted_provenance("hosp_my_joh_02")) \
        == dg.EXCLUDED_PROHIBITED
    assert dg.runtime_disposition("doctor", "d1", "Dr. X", promoted_provenance("d1")) == dg.WITHHELD_PERSONAL_DATA
    assert dg.runtime_disposition("hospital", "hosp_my_kl_02", "x", promoted_provenance("hosp_my_kl_02")) \
        == dg.QUARANTINED_PENDING_RIGHTS                                    # Gleneagles: not live even if promoted
    assert dg.GLENEAGLES_RUNTIME_STATUS == "EXCLUDED_PENDING_RIGHTS_CLEARANCE"
    assert dg.runtime_disposition("hospital", "h", "Neutral", {"is_mock_data": True}) == dg.STAGED_EVALUATION_ONLY
    assert dg.runtime_disposition("hospital", "h", "Neutral", None) == dg.QUARANTINED_PENDING_RIGHTS
    assert dg.runtime_disposition("hospital", "h", "Neutral", promoted_provenance("h")) == dg.LIVE_APPROVED


# ------------------------------------------------------------------ promotion gate
def test_complete_promotion_passes():
    assert dg.promotion_gate(promoted_provenance("h", TODAY), "h", TODAY) == (dg.LIVE_APPROVED, ())


@pytest.mark.parametrize("change, failed", [
    ({"promotion": {"origin": ""}}, "identity_and_origin"),
    ({"source_url": "internal://seed_file"}, "publisher_evidence"),
    ({"promotion": {"claim_evidence": []}}, "claim_evidence"),
    ({"promotion": {"claim_evidence": [{"field": "name"}]}}, "claim_evidence"),
    ({"rights_status": "publicly_accessible"}, "usage_and_redistribution_rights"),     # public != permission
    ({"promotion": {"redistribution_permitted": False}}, "usage_and_redistribution_rights"),
    ({"promotion": {"rights_basis": ""}}, "usage_and_redistribution_rights"),
    ({"verification_status": "unverified"}, "verification_status"),
    ({"promotion": {"last_verified_on": "2025-01-01"}}, "freshness"),                 # older than 365 days
    ({"promotion": {"last_verified_on": "2027-01-01"}}, "freshness"),                 # future date
    ({"promotion": {"last_verified_on": None}}, "freshness"),
    ({"promotion": {"approval": {"approved_by": "gemini", "approved_on": "2026-11-30", "method": "llm_judgement",
                                 "evidence_ref": "x"}}}, "approval_evidence"),       # an LLM never approves
    ({"promotion": {"approval": {"approved_by": "pipeline", "approved_on": "2026-11-30", "method": "automatic",
                                 "evidence_ref": "x"}}}, "approval_evidence"),
    ({"promotion": {"approval": {}}}, "approval_evidence"),
    ({"promotion": {"audit_history": []}}, "audit_history"),
])
def test_every_failed_check_gives_a_non_live_disposition(change, failed):
    prov = promoted_provenance("h", TODAY, **change)
    disposition, checks = dg.promotion_gate(prov, "h", TODAY)
    assert disposition == dg.QUARANTINED_PENDING_RIGHTS and failed in checks
    assert dg.exclusion_reason("hospital", "h", "Neutral Hospital", promoted_provenance("h", **change)) \
        == dg.RIGHTS_NOT_ESTABLISHED


def test_promotion_block_must_match_the_record_it_is_attached_to():
    prov = promoted_provenance("other_id")
    assert dg.promotion_gate(prov, "h")[1] == ("identity_and_origin",)
    assert dg.exclusion_reason("hospital", "h", "Neutral Hospital", prov) == dg.RIGHTS_NOT_ESTABLISHED


def test_synthetic_records_are_staged_never_promoted_even_with_a_promotion_block():
    prov = promoted_provenance("h", is_mock_data=True)
    assert dg.promotion_gate(prov, "h") == (dg.STAGED_EVALUATION_ONLY, ("synthetic_record_not_promotable",))
    assert dg.exclusion_reason("hospital", "h", "Neutral Hospital", prov) == dg.STAGED_EVALUATION_ONLY_REASON


def test_verification_source_rights_and_disposition_stay_separate_dimensions():
    """A verified, rights-cleared, sourced record without approval is still not live: no single field implies it."""
    prov = promoted_provenance("h", promotion={"approval": {}})
    assert prov["verification_status"] == "partial" and prov["rights_status"] == "provider_agreement"
    assert dg.runtime_disposition("hospital", "h", "Neutral", prov) == dg.QUARANTINED_PENDING_RIGHTS


# ------------------------------------------------------------------ staged corpus is not live
def _corpus_kb(path: Path) -> int:
    docs = [json.loads(line) for line in (CORPUS / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
    with closing(sqlite3.connect(path)) as con, con:
        con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                    "full_json TEXT, last_updated TEXT)")
        for d in docs:
            # The corpus's own recorded metadata: open licence, real source URL, VERIFIED/PARTIAL; no approval.
            prov = {"source": d["publisher"], "source_url": d["source_url"], "is_mock_data": False,
                    "rights_status": "open_licence", "verification_status": str(d["verification_status"]).lower()}
            payload = {"entity_id": d["document_id"], "category": "hospital", "name": d["title"],
                       "data": {"text": d["text"][:400]}, "provenance": prov}
            con.execute("INSERT INTO knowledge_entities VALUES (?,?,?,?,?)",
                        (d["document_id"], "hospital", d["title"], json.dumps(payload), "2026-12-01"))
    return len(docs)


@pytest.mark.parametrize("strategy", (kr.BM25, kr.KEYWORD, kr.DENSE, kr.HYBRID))
def test_staged_open_licence_corpus_is_not_reachable_through_live_retrieval(tmp_path, strategy):
    n = _corpus_kb(tmp_path / "medical_knowledge.db")
    config = AppConfig.from_env()
    config.storage.db_dir = tmp_path
    config.kb_retrieval = strategy
    tool = kbt.create_medical_knowledge_base_tool(config)
    for query in ("hospital", "Malaysia", "Kuala Lumpur airport", "immigration"):
        out = asyncio.run(tool.ainvoke({"category": "hospital", "query": query}))
        assert out.results == []
    assert n == 43


# ------------------------------------------------------------------ register v1.1
def test_register_v11_agrees_with_the_policy_and_has_no_live_record():
    reg = json.loads(dg.REGISTER_PATH.read_text(encoding="utf-8"))
    assert reg["version"] == "1.1" and reg["lifecycle"]["live_approved_records"] == 0
    assert reg["dispositions"] == list(dg.DISPOSITIONS) and reg["promotion_checks"] == list(dg.PROMOTION_CHECKS)
    for rec in reg["records"]:
        assert rec["disposition"] == dg.DISPOSITION_BY_REASON[rec["exclusion_reason"]]
        assert rec["runtime_eligible"] is False and rec["disposition"] != dg.LIVE_APPROVED
    counts = {d: sum(r["disposition"] == d for r in reg["records"]) for d in dg.DISPOSITIONS}
    assert counts == {"LIVE_APPROVED": 0, "STAGED_EVALUATION_ONLY": 0, "QUARANTINED_PENDING_RIGHTS": 27,
                      "EXCLUDED_PROHIBITED": 1, "WITHHELD_PERSONAL_DATA": 7}
    assert [r["disposition"] for r in reg["category_rules"]] == [dg.QUARANTINED_PENDING_RIGHTS]
    staged = {d["dataset"]: d["disposition"] for d in reg["staged_datasets"]}
    assert staged["final_eval_v1 open-licence corpus"] == dg.STAGED_EVALUATION_ONLY
    assert staged["rag_dataset_v3 provider-site evidence"] == dg.QUARANTINED_PENDING_RIGHTS


# ------------------------------------------------------------------ output: restricted vs prohibited
def _option(clinic, desc="Knee replacement package."):
    return MedicalPlanOption(id="o", clinic_name=clinic, clinic_location="Kuala Lumpur", brief_description=desc,
                             estimated_cost=MoneyRange(min=1, max=2))


def test_restricted_provider_option_is_labelled_once_not_removed():
    options = [_option("Gleneagles Hospital Kuala Lumpur"), _option("Synthbrook Hospital")]
    assert restricted_provider_label(options) == 1
    assert restricted_provider_label(options) == 1                       # idempotent: label added once
    assert options[0].brief_description.startswith(dg.RESTRICTED_PROVIDER_NOTE)
    assert options[0].brief_description.count(dg.RESTRICTED_PROVIDER_NOTE) == 1
    assert options[0].clinic_name == "Gleneagles Hospital Kuala Lumpur"  # not withheld: restricted, not prohibited
    assert options[1].brief_description == "Knee replacement package."
    assert not dg.names_prohibited_provider("Gleneagles Hospital") and dg.names_restricted_provider("Gleneagles")
    # 2026-12-04 production-readiness sprint: spacing/punctuation variants are now normalised (the gap this line
    # used to record is closed); misspellings are still not guessed and the alias table needs evidence.
    assert dg.names_restricted_provider("Glen Eagles Hospital")
    assert not dg.names_restricted_provider("Glenegles Hospital") and dg.APPROVED_PROVIDER_ALIASES == {}


@pytest.mark.asyncio
async def test_planner_option_naming_a_restricted_provider_is_kept_and_labelled(real_planner, tmp_path, trace):
    plan = {**KNEE_PLAN, "id": "p-gle", "clinic_name": "Gleneagles Hospital Kuala Lumpur"}
    app = real_planner([plan_message(plan)], build_kb(tmp_path / "kb"))
    await run(app, start_dated("I need a knee replacement in Kuala Lumpur"))
    snap = await app.aget_state(CONFIG)
    options = snap.values.get("medical_plan_options") or []
    assert [o.clinic_name for o in options] == ["Gleneagles Hospital Kuala Lumpur"]
    assert options[0].brief_description.startswith(dg.RESTRICTED_PROVIDER_NOTE)
    assert options[0].catalogue_match is None or options[0].catalogue_match.hospital is None   # not in catalogue


# ------------------------------------------------------------------ currency provenance
def _convert(tmp_path, monkeypatch, response):
    use_http(monkeypatch, lambda request: response)
    tool = create_currency_converter_tool(make_config(tmp_path))
    return json.loads(asyncio.run(tool.ainvoke({"amount": 100, "base_currency": "USD", "target_currency": "MYR"})))


def test_currency_keeps_source_timestamp_and_attribution(tmp_path, monkeypatch):
    stamp = int((__import__("datetime").datetime.now(__import__("datetime").timezone.utc)
                 - timedelta(hours=3)).timestamp())
    out = _convert(tmp_path, monkeypatch, httpx.Response(200, json={
        "result": "success", "time_last_update_unix": stamp, "rates": {"MYR": 4.17}}))
    assert out["success"] and out["converted_amount"] == 417.0
    assert out["provider"] == "ExchangeRate-API (open access)" and out["source_url"].startswith("https://open.er-api.com/v6/")
    assert out["attribution"].startswith("Rates By Exchange Rate API")
    assert out["rate_timestamp_utc"] and out["retrieved_at_utc"] and out["stale"] is False
    assert out["verification_status"] == "external_unverified"


def test_currency_stale_and_unknown_timestamps_are_reported_not_invented(tmp_path, monkeypatch):
    old = _convert(tmp_path, monkeypatch, httpx.Response(200, json={"time_last_update_unix": 1_700_000_000,
                                                                   "rates": {"MYR": 4.5}}))
    assert old["stale"] is True
    unknown = _convert(tmp_path, monkeypatch, httpx.Response(200, json={"rates": {"MYR": 4.5}}))
    assert unknown["rate_timestamp_utc"] is None and unknown["stale"] is None


def test_currency_provider_error_result_is_a_failure_not_a_rate(tmp_path, monkeypatch):
    out = _convert(tmp_path, monkeypatch, httpx.Response(200, json={"result": "error", "error-type": "unsupported-code"}))
    assert out["success"] is False and "rate" not in out


# ------------------------------------------------------------------ fixture audit
DESIGNATED_MECHANICS_MODULES = {
    "test_bm25_runtime_default.py", "test_data02_deterministic_kb.py", "test_data06_provenance_status.py",
    "test_e4_medical_catalogue.py", "test_e22_budget_lite.py", "test_gap_kb1_record_dates.py",
    "test_h2_kb_alias_and_order.py", "test_ic2_intent_sovereignty.py", "test_kb_schema_compat.py",
    "test_medical_knowledge_base_tool.py", "test_planner_retrieval_runtime_path.py",
    "test_prohibited_provider_output_guard.py",
    # added 2026-12-04 (staged/live lifecycle: synthetic fixtures are staged, not live)
    "test_ic1_treatment_identity.py", "test_kb_retrieval_integration.py",
    "test_rag_method_eval_v2.py",   # one test: the frozen v2 runner's production path over its synthetic corpus
}


def test_gate_neutralising_fixture_is_test_only_and_used_only_by_designated_modules():
    src = ROOT / "ai_service" / "src"
    for path in src.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "kb_rights_gate_neutral" not in text, path
        assert not re.search(r"runtime_eligibility_reason\s*=", text), path            # never reassigned in runtime
    tests = list((ROOT / "ai_service" / "test").rglob("*.py"))
    usage = re.compile(r'usefixtures\(\s*"kb_rights_gate_neutral"\s*\)|def \w+\([^)]*kb_rights_gate_neutral')
    users = {p.name for p in tests if usage.search(p.read_text(encoding="utf-8"))}
    assert users == DESIGNATED_MECHANICS_MODULES
    # Inline neutralisation (module-scoped, not the fixture) only where an evaluation runs the production tool over
    # the evaluation corpus or a negative-control harness; plus the fixture's own definition.
    inline = re.compile(r'setattr\(\s*(dg|data_governance)\s*,\s*"runtime_eligibility_reason"')
    # test_live_bounded_v1_harness.py (added 2026-12-05): the live evaluation runner's opt-in
    # GOWELL_LIVE_EVAL_KB_MODE=rights_neutral_evaluation (default governed), with its own test proving the default.
    assert {p.name for p in tests if inline.search(p.read_text(encoding="utf-8"))} == {
        "conftest.py", "test_agent_arch_harness.py", "test_rag_ablation_20261204.py",
        "test_live_bounded_v1_harness.py"}
    # The real-governance modules never use it.
    for name in ("test_record_level_governance_20261204.py", "test_data_governance_exclusion.py"):
        assert not usage.search((ROOT / "ai_service" / "test" / "agentic" / name).read_text("utf-8"))
