# ai_service/test/agentic/test_record_level_governance_20261204.py
"""Record-level, fail-closed runtime data governance (owner decision 2026-12-04; final data-governance closure).

Proves, without the mechanics fixture (`kb_rights_gate_neutral`) and on a copy of the real runtime KB where present:
  * the three Gleneagles records are EXCLUDED_PENDING_RIGHTS_CLEARANCE (not PROHIBITED) in every retrieval strategy,
    for direct-name queries, with no other provider substituted; a rebuilt record with a new id is excluded by name;
  * KPJ stays PROHIBITED (INC-01) and the doctor category stays withheld;
  * every runtime seed record without established rights is quarantined (lookup tool, catalogue, IC-2 evidence,
    budget seed ranges); a record whose own provenance establishes rights, source and claim evidence is eligible;
  * the register covers every non-airport KB record, agrees with the policy, holds metadata only, and the historical
    records are still stored unchanged.
No model or network call. The KB is read through a temporary copy or `mode=ro`.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.policies import data_governance as dg
from ai_service.test.agentic.governance_fixtures import promoted_provenance
from ai_service.src.agentic.policies import intent_sovereignty as isov
from ai_service.src.agentic.tools import calculate_budget_tool as cbt
from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools import medical_catalogue as mc
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kbt

ROOT = Path(__file__).resolve().parents[3]
REAL_DB = ROOT / "ai_service" / "src" / "db" / "medical_knowledge.db"
SEED_HOSPITALS = ROOT / "ai_service" / "src" / "data" / "hospitals.json"
STRATEGIES = (kr.BM25, kr.KEYWORD, kr.DENSE, kr.HYBRID)
GLENEAGLES = {"hosp_my_kl_02": "Gleneagles Hospital Kuala Lumpur", "hosp_my_pen_02": "Gleneagles Hospital Penang",
              "hosp_my_joh_01": "Gleneagles Hospital Medini Johor"}
MOCK = {"source": "test fixture", "is_mock_data": True}
SEED = {"source": "GoCare Curated Seed Data", "source_url": "internal://seed_file", "is_mock_data": False}
# 2026-12-04 staged/live lifecycle: a non-synthetic record is eligible only with a complete promotion block.
CLEARED = promoted_provenance("h_cleared")


def _write_kb(path: Path, rows) -> None:
    with closing(sqlite3.connect(path)) as con, con:
        con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                    "full_json TEXT, last_updated TEXT)")
        for eid, cat, name, data, prov in rows:
            payload = {"entity_id": eid, "category": cat, "name": name, "data": data, "provenance": prov}
            con.execute("INSERT INTO knowledge_entities VALUES (?,?,?,?,?)",
                        (eid, cat, name, json.dumps(payload), "2024-01-01"))


def _config(db_dir: Path, strategy: str = kr.BM25) -> AppConfig:
    config = AppConfig.from_env()
    config.storage.db_dir = db_dir
    config.kb_retrieval = strategy
    return config


def lookup(config, category, query):
    return asyncio.run(kbt.create_medical_knowledge_base_tool(config).ainvoke({"category": category, "query": query}))


def _ids(out):
    return [r["_entity_id"] for r in out.results]


@pytest.fixture
def real_kb(tmp_path):
    if not REAL_DB.exists():
        pytest.skip("runtime knowledge base not present (git-ignored)")
    shutil.copy2(REAL_DB, tmp_path / "medical_knowledge.db")
    return tmp_path


SYNTHETIC = [
    ("h_ok", "hospital", "Alpha Medical Centre", {"city": "Penang", "specializations": ["Cardiology"]}, MOCK),
    ("h_cleared", "hospital", "Beta Specialist Centre", {"city": "Penang", "specializations": ["Cardiology"]}, CLEARED),
    ("h_seed", "hospital", "Gamma Hospital", {"city": "Penang", "specializations": ["Cardiology"]}, SEED),
    ("h_noprov", "hospital", "Delta Hospital", {"city": "Penang"}, None),
    # A rebuilt Gleneagles record with a new id, even marked synthetic, is excluded by name.
    ("h_new_gle", "hospital", "Gleneagles Hospital Penang", {"city": "Penang", "specializations": ["Cardiology"]}, MOCK),
    ("hosp_my_pen_02", "hospital", "Renamed Record", {"city": "Penang"}, MOCK),
    ("h_kpj", "hospital", "KPJ Penang Specialist Hospital", {"city": "Penang"}, MOCK),
    ("t_seed", "treatment", "Knee Replacement Surgery", {"estimated_cost_usd": "9000-12000"}, SEED),
]


@pytest.fixture
def synthetic_kb(tmp_path):
    _write_kb(tmp_path / "medical_knowledge.db", SYNTHETIC)
    return tmp_path


# ------------------------------------------------------------------ decision vocabulary
def test_gleneagles_disposition_is_excluded_pending_rights_clearance_not_prohibited():
    assert dg.GLENEAGLES_RUNTIME_STATUS == "EXCLUDED_PENDING_RIGHTS_CLEARANCE"
    for eid, name in GLENEAGLES.items():
        reason = dg.exclusion_reason("hospital", eid, name, MOCK)
        assert reason == dg.RESTRICTED_RIGHTS_NOT_ESTABLISHED != dg.PROHIBITED_SOURCE
        assert dg.RUNTIME_STATUS[reason] == "EXCLUDED_PENDING_RIGHTS_CLEARANCE"
    assert dg.exclusion_reason("hospital", "hosp_my_joh_02", "x", MOCK) == dg.PROHIBITED_SOURCE     # KPJ unchanged
    assert dg.RUNTIME_STATUS[dg.PROHIBITED_SOURCE] == "EXCLUDED_PROHIBITED"
    assert dg.exclusion_reason("doctor", "d", "Dr. X", CLEARED) == dg.PERSONAL_DATA_UNKNOWN_ORIGIN  # doctors unchanged


@pytest.mark.parametrize("prov, expected", [
    (None, dg.RIGHTS_NOT_ESTABLISHED), ({}, dg.RIGHTS_NOT_ESTABLISHED), (SEED, dg.RIGHTS_NOT_ESTABLISHED),
    ({**CLEARED, "source_url": "internal://seed_file"}, dg.RIGHTS_NOT_ESTABLISHED),       # no external source
    ({**CLEARED, "verification_status": "unverified"}, dg.RIGHTS_NOT_ESTABLISHED),        # no claim evidence
    ({**CLEARED, "rights_status": "publicly_accessible"}, dg.RIGHTS_NOT_ESTABLISHED),     # public != permission
    (CLEARED, None), (MOCK, dg.STAGED_EVALUATION_ONLY_REASON),              # synthetic = staged, never live
])
def test_fail_closed_eligibility_rule(prov, expected):
    assert dg.exclusion_reason("hospital", "h_cleared", "Neutral Hospital", prov) == expected


def test_a_caller_that_omits_provenance_gets_the_fail_closed_result():
    assert dg.is_excluded("hospital", "h", "Neutral Hospital")


# ------------------------------------------------------------------ synthetic KB: every strategy
@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("query", ["Gleneagles Hospital Penang", "Gleneagles Penang", "Gleneagles", "gleneagles cardiology"])
def test_gleneagles_name_query_returns_nothing_and_substitutes_nothing(synthetic_kb, strategy, query):
    out = lookup(_config(synthetic_kb, strategy), "hospital", query)
    assert out.results == [] and out.matched_entities == []          # no other provider in its place
    assert out.status == OperationStatus.PARTIAL
    assert dg.EXCLUDED_PROVIDER_QUERY_MESSAGE in out.message
    assert {"h_new_gle", "hosp_my_pen_02"} <= set(out.withheld_by_governance)
    assert "Gleneagles" not in json.dumps(out.results)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_kpj_name_query_also_substitutes_nothing(synthetic_kb, strategy):
    out = lookup(_config(synthetic_kb, strategy), "hospital", "KPJ Penang Specialist Hospital")
    assert out.results == [] and "h_kpj" in out.withheld_by_governance


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_only_eligible_records_are_returned(synthetic_kb, strategy):
    out = lookup(_config(synthetic_kb, strategy), "hospital", "Penang cardiology")
    assert _ids(out) == ["h_cleared"]                                   # staged synthetic h_ok is not live
    assert {"h_ok", "h_seed", "h_noprov", "h_new_gle", "hosp_my_pen_02", "h_kpj"} == set(out.withheld_by_governance)


def test_catalogue_ic2_and_budget_use_only_eligible_records(synthetic_kb):
    catalogue = mc.load_catalogue(_config(synthetic_kb))
    assert catalogue.match("hospital", "Alpha Medical Centre") is None             # staged, not live
    assert catalogue.match("hospital", "Beta Specialist Centre").entity_id == "h_cleared"
    for name in ("Gamma Hospital", "Delta Hospital", "Gleneagles Hospital Penang", "KPJ Penang Specialist Hospital"):
        assert catalogue.match("hospital", name) is None
    assert set(isov.hospital_places(synthetic_kb)) == {"h_cleared"}
    assert cbt._treatment_seed(_config(synthetic_kb), "Knee Replacement Surgery") is None   # seed record: no range


# ------------------------------------------------------------------ real runtime KB (copy)
@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("eid, name", sorted(GLENEAGLES.items()))
def test_real_kb_gleneagles_never_returned(real_kb, strategy, eid, name):
    for query in (name, name.replace("Hospital ", ""), "Gleneagles", "Kuala Lumpur", "Penang", "Johor cardiology"):
        out = lookup(_config(real_kb, strategy), "hospital", query)
        assert eid not in _ids(out) and "Gleneagles" not in json.dumps(out.results)
        assert eid in out.withheld_by_governance


@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("category, query", [
    ("hospital", "Prince Court Medical Centre"), ("hospital", "Sunway Medical Centre"), ("hospital", "orthopaedics"),
    ("treatment", "knee replacement"), ("accommodation", "wheelchair accessible"), ("visa", "medical visa"),
    ("airport", "kuala lumpur"), ("doctor", "cardiology")])
def test_real_kb_no_runtime_seed_record_is_active(real_kb, strategy, category, query):
    out = lookup(_config(real_kb, strategy), category, query)
    assert out.results == [] and out.matched_entities == [] and out.status == OperationStatus.PARTIAL


def test_real_kb_catalogue_ic2_and_budget_are_empty(real_kb):
    catalogue = mc.load_catalogue(_config(real_kb))
    assert catalogue.entries == {"hospital": [], "treatment": []}
    assert isov.hospital_places(real_kb) == {}
    assert cbt._treatment_seed(_config(real_kb), "Knee Replacement Surgery") is None


# ------------------------------------------------------------------ register and historical records
REGISTER = json.loads(dg.REGISTER_PATH.read_text(encoding="utf-8"))


def test_register_records_the_decision_and_metadata_only():
    assert REGISTER["gleneagles_runtime_status"] == "EXCLUDED_PENDING_RIGHTS_CLEARANCE"
    assert "not an independent review" in REGISTER["decision"]
    by_id = {r["entity_id"]: r for r in REGISTER["records"]}
    for eid in GLENEAGLES:
        rec = by_id[eid]
        assert rec["runtime_eligible"] is False and rec["runtime_status"] == "EXCLUDED_PENDING_RIGHTS_CLEARANCE"
        assert rec["exclusion_reason"] == dg.RESTRICTED_RIGHTS_NOT_ESTABLISHED
        assert rec["provider_site_classification"].startswith("RESTRICTED")
        assert rec["rights_status"] == "RIGHTS_NOT_ESTABLISHED" and rec["effective_date"] == "2026-12-04"
    assert by_id["hosp_my_joh_02"]["exclusion_reason"] == dg.PROHIBITED_SOURCE
    for rec in REGISTER["records"]:
        assert rec["runtime_eligible"] is False                       # no record establishes rights today
        assert "data" not in rec and "description_overview" not in rec  # no record content copied
        if rec["category"] == "doctor":
            assert rec["name"] is None                                 # personal names not reproduced
    assert all(rule["runtime_eligible"] is False for rule in REGISTER["category_rules"])
    assert dg.REGISTER_EXCLUSIONS[next(iter(GLENEAGLES))] == dg.RESTRICTED_RIGHTS_NOT_ESTABLISHED


def test_register_covers_every_non_airport_record_and_agrees_with_the_policy():
    if not REAL_DB.exists():
        pytest.skip("runtime knowledge base not present (git-ignored)")
    with closing(sqlite3.connect(f"{REAL_DB.as_uri()}?mode=ro", uri=True)) as con:
        rows = con.execute("SELECT entity_id, category, name, full_json FROM knowledge_entities").fetchall()
    by_id = {r["entity_id"]: r for r in REGISTER["records"]}
    non_airport = [r for r in rows if r[1] != "airport"]
    assert set(by_id) == {r[0] for r in non_airport}
    for eid, cat, name, full_json in non_airport:
        assert by_id[eid]["exclusion_reason"] == dg.exclusion_reason(
            cat, eid, name, dg.provenance_of(json.loads(full_json)))
    assert sum(rule["records"] for rule in REGISTER["category_rules"]) == len(rows) - len(non_airport)


def test_historical_records_are_retained_not_deleted():
    seed_ids = {h["id"] for h in json.loads(SEED_HOSPITALS.read_text(encoding="utf-8"))}
    assert set(GLENEAGLES) <= seed_ids                                # seed file unchanged
    if REAL_DB.exists():
        with closing(sqlite3.connect(f"{REAL_DB.as_uri()}?mode=ro", uri=True)) as con:
            stored = {r[0] for r in con.execute("SELECT entity_id FROM knowledge_entities WHERE category='hospital'")}
        assert set(GLENEAGLES) | {"hosp_my_joh_02"} <= stored          # quarantined, still stored for audit
