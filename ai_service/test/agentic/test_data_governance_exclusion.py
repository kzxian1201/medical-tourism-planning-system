# ai_service/test/agentic/test_data_governance_exclusion.py
"""Runtime data-governance exclusion (final engineering closure, 2026-12-02).

Proves that the records the provenance audit withheld (R-2: the KPJ provider, PROHIBITED source; R-3: doctor entries
with personal names of unknown origin) cannot reach a planner through any runtime reader of the KB:
  * the planner lookup tool, under BM25 (default), the keyword override and the dense/hybrid fall-back, for direct,
    indirect and empty queries, in every category;
  * the medical catalogue (E-4), so a model-proposed KPJ option is never "catalogue recorded";
  * the IC-2 place evidence, so a KPJ option's city is never taken from the withheld record.
Also: no returned record is presented as verified, and non-withheld records are unaffected.
Synthetic-KB tests always run; real-KB tests run on a copy of the runtime KB. No model or network call.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.policies import data_governance as dg
from ai_service.test.agentic.governance_fixtures import promoted_provenance
from ai_service.src.agentic.policies import intent_sovereignty as isov
from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools import medical_catalogue as mc
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kbt

REAL_DB = Path(__file__).resolve().parents[2] / "src" / "db" / "medical_knowledge.db"
STRATEGIES = (kr.BM25, kr.KEYWORD, kr.DENSE, kr.HYBRID)

SYNTHETIC = [
    ("hosp_a", "hospital", "Alpha Medical Centre", {"city": "Johor Bahru", "specializations": ["Orthopaedics"]}),
    ("hosp_x", "hospital", "KPJ Example Specialist Hospital", {"city": "Johor Bahru", "specializations": ["Orthopaedics"]}),
    ("hosp_my_joh_02", "hospital", "Renamed Record", {"city": "Johor Bahru", "specializations": ["Orthopaedics"]}),
    ("doc_a", "doctor", "Dr. Example Person", {"specialty": "Orthopaedics", "affiliated_hospital": "Alpha Medical Centre"}),
    ("trt_a", "treatment", "Knee Replacement Surgery", {"specialty": "Orthopaedics"}),
]


def _write_kb(path: Path, rows) -> None:
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                    "full_json TEXT, last_updated TEXT)")
        for eid, cat, name, data in rows:
            # 2026-12-04 staged/live lifecycle: synthetic records are STAGED_EVALUATION_ONLY, so the fixture records
            # carry a fictional, complete promotion block (LIVE_APPROVED) to stand for eligible records.
            payload = {"entity_id": eid, "category": cat, "name": name, "data": data,
                       "provenance": promoted_provenance(eid)}
            con.execute("INSERT INTO knowledge_entities VALUES (?,?,?,?,?)",
                        (eid, cat, name, json.dumps(payload), "2024-01-01"))


def _config(tmp_path: Path, strategy: str) -> AppConfig:
    config = AppConfig.from_env()
    config.storage.db_dir = tmp_path
    config.kb_retrieval = strategy
    return config


def lookup(config, category, query):
    return asyncio.run(kbt.create_medical_knowledge_base_tool(config).ainvoke({"category": category, "query": query}))


@pytest.fixture
def synthetic_kb(tmp_path):
    _write_kb(tmp_path / "medical_knowledge.db", SYNTHETIC)
    return tmp_path


@pytest.fixture
def real_kb(tmp_path):
    if not REAL_DB.exists():
        pytest.skip("knowledge base not present")
    shutil.copy2(REAL_DB, tmp_path / "medical_knowledge.db")
    return tmp_path


def _ids(out):
    return [r["_entity_id"] for r in out.results]


# ------------------------------------------------------------------ policy rule
def test_rule_excludes_by_id_by_provider_word_and_by_category_only():
    assert dg.exclusion_reason("hospital", "hosp_my_joh_02", "anything") == dg.PROHIBITED_SOURCE
    assert dg.exclusion_reason("hospital", "new_id", "KPJ Damansara Specialist Hospital") == dg.PROHIBITED_SOURCE
    assert dg.exclusion_reason("doctor", "doc_x", "Dr. Anyone") == dg.PERSONAL_DATA_UNKNOWN_ORIGIN
    # 2026-12-04 record-level eligibility: a real-named seed record without established rights is excluded (fail
    # closed); a synthetic record is not; the provider-word rule still matches whole words only.
    seed = {"source": "GoCare Curated Seed Data", "source_url": "internal://seed_file", "is_mock_data": False}
    assert dg.exclusion_reason("hospital", "hosp_my_kl_01", "Prince Court Medical Centre", seed) ==         dg.RIGHTS_NOT_ESTABLISHED
    assert dg.exclusion_reason("hospital", "h", "Kpjx Clinic", promoted_provenance("h")) is None   # whole words only


# ------------------------------------------------------------------ lookup tool, synthetic KB
@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("query", ["KPJ Example Specialist Hospital", "KPJ", "Johor Bahru orthopaedics",
                                   "Renamed Record", "hospital"])
def test_prohibited_records_never_returned_by_any_strategy(synthetic_kb, strategy, query):
    out = lookup(_config(synthetic_kb, strategy), "hospital", query)
    assert not {"hosp_x", "hosp_my_joh_02"} & set(_ids(out))
    assert not {"hosp_x", "hosp_my_joh_02"} & {e.entity_id for e in out.matched_entities}
    assert set(out.withheld_by_governance) == {"hosp_x", "hosp_my_joh_02"}
    assert "KPJ" not in json.dumps([r for r in out.results])


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_prohibited_name_query_is_unresolved_not_substituted(synthetic_kb, strategy):
    out = lookup(_config(synthetic_kb, strategy), "hospital", "KPJ Example Specialist Hospital")
    assert out.status == OperationStatus.PARTIAL                       # never SUCCESS for the withheld provider
    assert "withheld by data governance" in out.message


def test_non_withheld_record_still_returned(synthetic_kb):
    out = lookup(_config(synthetic_kb, kr.BM25), "hospital", "Alpha Medical Centre")
    assert _ids(out)[:1] == ["hosp_a"] and out.status == OperationStatus.SUCCESS


@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("category", ["doctor", "doctors", "Doctor"])
def test_doctor_category_withheld(synthetic_kb, strategy, category):
    out = lookup(_config(synthetic_kb, strategy), category, "Example Person orthopaedics")
    assert out.status == OperationStatus.PARTIAL and out.results == [] and out.matched_entities == []
    assert out.withheld_category == dg.PERSONAL_DATA_UNKNOWN_ORIGIN
    assert "Dr. Example Person" not in out.model_dump_json()


# ------------------------------------------------------------------ catalogue and IC-2 evidence
def test_catalogue_never_matches_a_withheld_hospital(synthetic_kb):
    catalogue = mc.load_catalogue(_config(synthetic_kb, kr.BM25))
    assert catalogue.match("hospital", "KPJ Example Specialist Hospital") is None
    assert catalogue.match("hospital", "Renamed Record") is None
    assert catalogue.match("hospital", "Alpha Medical Centre").entity_id == "hosp_a"


def test_ic2_place_evidence_ignores_withheld_hospitals(synthetic_kb):
    places = isov.hospital_places(synthetic_kb)
    assert "hosp_a" in places and not {"hosp_x", "hosp_my_joh_02"} & set(places)


# ------------------------------------------------------------------ real runtime KB (copy)
@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("query", ["KPJ Puteri Specialist Hospital", "Johor Bahru", "orthopaedics Johor",
                                   "pediatrics", "private specialist hospital"])
def test_real_kb_kpj_record_never_returned(real_kb, strategy, query):
    out = lookup(_config(real_kb, strategy), "hospital", query)
    assert "hosp_my_joh_02" not in _ids(out)
    assert "hosp_my_joh_02" in out.withheld_by_governance


def test_real_kb_kpj_name_query_is_partial_under_default(real_kb, monkeypatch):
    monkeypatch.delenv(kr.STRATEGY_ENV, raising=False)
    config = AppConfig.from_env()
    config.storage.db_dir = real_kb
    assert config.kb_retrieval == kr.BM25
    out = lookup(config, "hospital", "KPJ Puteri Specialist Hospital")
    assert out.retrieval_strategy == kr.BM25 and out.status == OperationStatus.PARTIAL
    assert all("KPJ" not in r["_entity_name"] for r in out.results)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_real_kb_doctor_names_never_returned(real_kb, strategy):
    for query in ("Ramesh Singh", "Sarah Tan pediatrics", "cardiology", "doctor"):
        out = lookup(_config(real_kb, strategy), "doctor", query)
        assert out.results == [] and out.status == OperationStatus.PARTIAL
        assert "Ramesh" not in out.model_dump_json() and "Sarah" not in out.model_dump_json()


def test_real_kb_catalogue_and_ic2_exclude_kpj(real_kb):
    catalogue = mc.load_catalogue(_config(real_kb, kr.BM25))
    assert catalogue.match("hospital", "KPJ Puteri Specialist Hospital") is None
    # 2026-12-04 record-level decision: no runtime seed record establishes usage rights, so none is a catalogue match.
    assert catalogue.match("hospital", "Prince Court Medical Centre") is None
    assert "hosp_my_joh_02" not in isov.hospital_places(real_kb)


def test_real_kb_no_record_presented_as_verified(real_kb):
    # 2026-12-04: no unverified record reaches the planner at all (record-level quarantine), so none can be presented
    # as verified; each lookup says records were withheld.
    config = _config(real_kb, kr.BM25)
    for category, query in (("hospital", "Kuala Lumpur"), ("hospital", "Penang"), ("treatment", "knee replacement"),
                            ("accommodation", "wheelchair accessible"), ("visa", "medical visa")):
        out = lookup(config, category, query)
        assert out.results == [] and out.status == OperationStatus.PARTIAL
        assert out.withheld_by_governance and "withheld by data governance" in out.message


def test_real_kb_gleneagles_now_excluded(real_kb):
    # Was test_real_kb_other_hospitals_unaffected (Gleneagles returned). Owner-directed disposition 2026-12-04:
    # GLENEAGLES_RUNTIME_STATUS = EXCLUDED_PENDING_RIGHTS_CLEARANCE.
    out = lookup(_config(real_kb, kr.BM25), "hospital", "Gleneagles Hospital Medini Johor")
    assert out.results == [] and "hosp_my_joh_01" in out.withheld_by_governance
