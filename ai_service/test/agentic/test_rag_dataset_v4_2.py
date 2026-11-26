# ai_service/test/agentic/test_rag_dataset_v4_2.py
"""R2.1 V4.2 candidate: OD-ACC-04 neutralisation (INC-01 and RESTRICTED-source text).

Writes only to pytest tmp folders. The restricted texts come from RAG_DATASET_V3 (read-only) and are
never printed. Neutraliser unit tests use SYNTHETIC strings only.
"""
import json
from pathlib import Path

import pytest

from ai_service.evaluation.rag_dataset_v4 import migrate_v3_to_v4 as M
from ai_service.evaluation.rag_dataset_v4 import neutralise as NZ
from ai_service.evaluation.rag_dataset_v4 import validator as V

ROOT = Path(__file__).resolve().parents[3]
V3 = ROOT / "ai_service/evaluation/rag_dataset_v3"


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    d = tmp_path_factory.mktemp("v42") / "candidate"
    M.migrate(d, generated_at="fixed")
    return d


def _l(d, n):
    return json.loads((d / n).read_text(encoding="utf-8"))


def test_N01_no_restricted_residue_and_validator_passes(out):
    assert _l(out, "restricted_text_audit.json")["residue"] == []
    m = _l(out, "manifest.json")
    assert m["migration_version"] == M.MIGRATION_VERSION and m["validation"]["errors"] == 0
    assert m["approved_for_evaluation"] is False and V.verify_manifest(out) == []


def test_N02_inc01_fields_are_withheld_but_ids_and_incident_links_kept(out):
    ev = {e["evidence_id"]: e for e in _l(out, "evidence.json")}
    for eid in ("EV-KPJ-ADDR", "EV-KPJ-INTL", "EV-KPJ-ORTHO"):
        assert ev[eid]["incident_ref"] == "INC-01" and ev[eid]["claim_text"] == NZ.N1_MARK and ev[eid]["corpus_eligible"] is False
        assert ev[eid]["excerpt"] is None and ev[eid]["excerpt_sha256"]
    claims = {c["claim_id"]: c for c in _l(out, "claims.json")}
    assert claims["QC-V3-H08-01"]["value"] == NZ.N1_MARK
    cx = {x["contradiction_id"]: x for x in _l(out, "contradictions.json")}
    assert cx["CX-15"]["detail"] == NZ.N1_MARK and cx["CX-15"]["claim_ids"] == ["SC-102"] and cx["CX-15"]["status"].startswith("OPEN")
    q = {x["query_id"]: x for x in _l(out, "queries.json")}
    assert q["V3-H08"]["v3_carried"]["reviewer_notes"] == NZ.N1_MARK and q["V3-H08"]["corpus_eligible"] is False
    src = {s["source_id"]: s for s in _l(out, "sources.json")}
    for sid in ("SRC-H-KPJ-01", "SRC-H-KPJ-02"):
        assert src[sid]["v3_carried"]["source_name"] == NZ.N1_MARK
        assert src[sid]["v3_carried"]["accessed_at"]                     # process metadata kept


def test_N03_change_register_records_hashes_never_text(out):
    reg = (out / "content_change_register.json").read_text(encoding="utf-8")
    changes = json.loads(reg)["changes"]
    assert changes and all(set(c) == {"table", "record_id", "field", "rule", "previous_sha256", "new_sha256", "note"} for c in changes)
    excerpts = [e["evidence_excerpt"] for e in json.loads((V3 / "evidence_records.json").read_text(encoding="utf-8"))
                if e["source_id"].startswith(("SRC-H-KPJ", "SRC-H-GJ", "SRC-H-GKL", "SRC-H-GP"))]
    assert not any(x in reg for x in excerpts if len(x) > 12)
    assert {(c["record_id"], c["rule"]) for c in changes} >= {("QC-V3-H08-01", "N1"), ("CX-15", "N1"), ("QC-V3-H07-01", "N2")}


def test_N04_no_restricted_excerpt_run_survives_outside_exempt_fields(out):
    v3e = json.loads((V3 / "evidence_records.json").read_text(encoding="utf-8"))
    restricted = [e["evidence_excerpt"] for e in v3e if e["source_id"].startswith(("SRC-H-KPJ", "SRC-H-GJ", "SRC-H-GKL", "SRC-H-GP"))]
    names = [h["name"] for h in json.loads((ROOT / "ai_service/src/data/hospitals.json").read_text(encoding="utf-8"))]
    tables = {t: _l(out, f"{t}.json") for t in ("queries", "claims", "evidence_claim_links", "evidence", "sources", "rights", "contradictions")}
    from ai_service.evaluation.rag_dataset_v4 import schema as S
    assert NZ.Neutraliser(restricted, names).residue(tables, S.ID_FIELD) == []


def test_N05_eligibility_cannot_return_through_another_field(out):
    for e in _l(out, "evidence.json"):
        assert e["corpus_eligible"] is False
    for q in _l(out, "queries.json"):
        assert q["corpus_eligible"] is False and q["approved_for_evaluation"] is False
    withheld = [c for c in _l(out, "claims.json") if c.get("content_withheld")]
    assert {"QC-V3-H08-01", "QC-V3-H07-01"} <= {c["claim_id"] for c in withheld}


def test_N06_v4_2_is_deterministic(tmp_path):
    a = M.migrate(tmp_path / "a", generated_at="x")
    b = M.migrate(tmp_path / "b", generated_at="y")
    assert a["logical_sha256"] == b["logical_sha256"]


# ---------------------------------------------------------------- SYNTHETIC neutraliser unit tests
SYN = "SYNTHETIC restricted page says the alpha beta gamma delta epsilon service runs daily"


def test_N07_runs_of_four_tokens_are_withheld_three_are_not():
    nz = NZ.Neutraliser([SYN], [])
    assert nz.restricted_spans("label: alpha beta gamma delta here") and not nz.restricted_spans("label: alpha beta gamma here")
    out = nz.scrub({"v": "Note: Alpha, beta-gamma  DELTA epsilon! end"}, "t", "r1")
    assert out["v"] == "Note: " + NZ.N2_MARK + "! end"                  # punctuation, case and spacing normalised
    assert nz.changes[0]["previous_sha256"] != nz.changes[0]["new_sha256"]


def test_N08_institution_names_and_exempt_keys_are_kept():
    nz = NZ.Neutraliser(["Welcome to Synthetic General Hospital Riverside today"], ["Synthetic General Hospital Riverside"])
    assert nz.scrub({"v": "Synthetic General Hospital Riverside"}, "t", "r")["v"] == "Synthetic General Hospital Riverside"
    assert nz.scrub({"v": "Welcome to Synthetic General Hospital"}, "t", "r")["v"] == NZ.N2_MARK
    assert nz.scrub({"query_text": "Welcome to Synthetic General Hospital"}, "t", "r")["query_text"].startswith("Welcome")
