# ai_service/test/agentic/test_rag_dataset_v4.py
"""RAG_DATASET_V4 schema, validator and V3->V4 migration (GOWELLMY-ODR-20261126-R2).

Reads RAG_DATASET_V3 and the seed files read-only. Writes only to pytest tmp folders. Mutation
tests change deep copies of the converted tables (SYNTHETIC defects), never a real file.
"""
import copy
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from ai_service.evaluation.rag_dataset_v4 import migrate_v3_to_v4 as M
from ai_service.evaluation.rag_dataset_v4 import schema as S
from ai_service.evaluation.rag_dataset_v4 import validator as V

ROOT = Path(__file__).resolve().parents[3]
V3 = ROOT / "ai_service/evaluation/rag_dataset_v3"
KB = ROOT / "ai_service/src/db/medical_knowledge.db"


def _hashes(d: Path):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.iterdir()) if p.is_file()}


@pytest.fixture(scope="module")
def converted():
    return M.convert()


@pytest.fixture(scope="module")
def written(tmp_path_factory):
    out = tmp_path_factory.mktemp("v4") / "candidate"
    return out, M.migrate(out, generated_at="2026-11-26T00:00:00+00:00")


def _errors(tables, check_no=None):
    rep = V.validate(tables)
    return [f for f in rep["findings"] if f["severity"] == "ERROR" and (check_no is None or f["check_no"] == check_no)]


def _q(tables, qid):
    return next(q for q in tables["queries"] if q["query_id"] == qid)


# ---------------------------------------------------------------- real candidate
def test_V01_real_candidate_is_valid_but_never_approved(written):
    out, m = written
    assert m["validation"]["errors"] == 0 and m["approved_for_evaluation"] is False
    rep = json.loads((out / "validation_report.json").read_text(encoding="utf-8"))
    assert rep["passed"] and rep["approved_for_evaluation"] is False and "does not mean approved" in rep["meaning"]
    assert m["counts"]["queries"] == 45 and m["counts"]["evidence"] == 47 and m["counts"]["sources"] == 30
    assert all(q["approved_for_evaluation"] is False and q["review"]["status"] == "PENDING" for q in
               json.loads((out / "queries.json").read_text(encoding="utf-8")))


def test_V02_per_source_rights_replace_the_sorted_list(converted):
    t = converted["tables"]
    t04 = _q(t, "V3-T04")
    assert {x["source_id"]: x["classification"] for x in t04["source_rights"]} == {
        "SRC-H-GJ-01": "RESTRICTED", "SRC-H-KPJ-01": "PROHIBITED"}
    assert t04["derived_rights"] == "PROHIBITED" and t04["corpus_eligible"] is False


def test_V03_rights_enforcement_kpj_gleneagles_nhs(converted):
    t = converted["tables"]
    src = {s["source_id"]: s for s in t["sources"]}
    rr = {r["rights_id"]: r for r in t["rights"]}
    for e in t["evidence"]:
        cls = rr[src[e["source_id"]]["rights_id"]]["classification"]
        assert e["corpus_eligible"] is False and e["excerpt"] is None and e["excerpt_storage"] == "NONE"
        assert e["excerpt_sha256"]                                     # verifiable against V3
        if cls == "PROHIBITED":
            assert e["incident_ref"] == "INC-01"
        if cls == "RESTRICTED":
            assert rr[src[e["source_id"]]["rights_id"]]["use_permitted"] == "METADATA_ONLY"
        if e["source_id"] == "SRC-C-NHS-01":
            assert cls == "ATTRIBUTION_REQUIRED"
    for s in t["sources"]:
        assert s["v3_carried"].get("evidence_excerpt") is None         # no excerpt text via the side door


def test_V04_missing_metadata_stays_null(converted):
    for e in converted["tables"]["evidence"]:
        p = e["provenance"]
        assert p["captured_at"] is None and p["content_sha256"] is None
        assert p["capture_window"] == "2026-11-25T12:54:29Z/2026-11-25T12:57:00Z"
        assert e["validity"] == {"valid_from": None, "valid_until": None, "validity_basis": "UNKNOWN",
                                 "v3_validity_period": None}
        assert e["review"]["reviewer_id"] is None and e["review"]["independent"] is False


def test_V05_traceability_is_separate_from_support_and_negative_controls_are_explicit(converted):
    t = converted["tables"]
    by = {q["query_id"]: q for q in t["queries"]}
    assert by["V3-H01"]["traceability_status"] == "UNRESOLVED"        # 2 answer points x 2 evidence, unpaired
    assert by["V3-T06"]["traceability_status"] == "TRACEABLE" and by["V3-T06"]["factual_support"] == "WEAK"
    for q in t["queries"]:
        assert (q["traceability_status"] == "NO_EVIDENCE") == (not q["evidence_ids"])
        if q["control_type"] == "CANNOT_VERIFY":
            assert q["negative_control_basis"] == "NOT_RECORDED"       # V3 does not say NOT_FOUND vs NOT_CHECKED
        assert q["negative_control_basis"] != "CONFIRMED_ABSENT" and q["basis_accepted_by_owner"] is False


def test_V06_contradictions_link_claims_both_ways_and_cx05_is_a_duplicate_conflict(converted):
    x = {r["contradiction_id"]: r for r in converted["tables"]["contradictions"]}
    assert x["CX-05"]["v3_finding"] == "SUPPORTED" and x["CX-05"]["finding"] == "CONFLICT"
    assert x["CX-05"]["duplicate_of"] == "CX-14" and x["CX-14"]["claim_ids"] == ["SC-089"]
    assert x["CX-15"]["claim_ids"] == ["SC-102"]


def test_V07_lossless_carry_and_lineage(converted, written):
    out, _ = written
    q3 = {q["query_id"]: q for p in S.PARTITIONS for q in json.loads((V3 / f"queries_{p}.json").read_text(encoding="utf-8"))}
    for q in converted["tables"]["queries"]:
        src = q3[q["query_id"]]
        for k, v in q["v3_carried"].items():
            assert src[k] == v
        assert q["evidence_ids"] == src["expected_evidence_ids"] and q["entity_ids"] == src["expected_entity_ids"]
        assert [c["claim_id"] for c in q["claim_links"]] == [f"QC-{q['query_id']}-{n:02d}"
                                                             for n in range(1, len(src["expected_answer_points"]) + 1)]
    unmapped = json.loads((out / "unmapped_fields.json").read_text(encoding="utf-8"))
    assert unmapped["lossy_transformations"] and json.loads((out / "field_lineage.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- migration, determinism, rollback
def test_V08_migration_is_deterministic_and_never_overwrites(tmp_path):
    a = M.migrate(tmp_path / "a", generated_at="fixed")
    b = M.migrate(tmp_path / "b", generated_at="later")
    assert a["logical_sha256"] == b["logical_sha256"] and a["outputs"] == b["outputs"]
    with pytest.raises(FileExistsError):
        M.migrate(tmp_path / "a")
    with pytest.raises(ValueError):
        M.migrate(V3 / "v4_inside_v3")


# The Active KB is git-ignored and not reproducible from tracked data; skip only when it is absent.
@pytest.mark.skipif(not KB.is_file(),
                    reason="Active KB fixture absent: ai_service/src/db/medical_knowledge.db (git-ignored, not reproducible from tracked data)")
def test_V09_v3_and_active_kb_are_unchanged_and_rollback_is_removing_the_candidate(tmp_path):
    v3_before, kb_before = _hashes(V3), hashlib.sha256(KB.read_bytes()).hexdigest()
    out = tmp_path / "candidate"
    m = M.migrate(out, generated_at="fixed")
    assert _hashes(V3) == v3_before and hashlib.sha256(KB.read_bytes()).hexdigest() == kb_before
    assert all(m["inputs"][f"rag_dataset_v3/{k}"] == v for k, v in v3_before.items())
    shutil.rmtree(out)                                                 # rollback = discard the candidate
    assert _hashes(V3) == v3_before and not out.exists()


def test_V10_manifest_tampering_is_detected(written, tmp_path):
    out, _ = written
    copy_dir = tmp_path / "copy"
    shutil.copytree(out, copy_dir)
    assert V.verify_manifest(copy_dir) == []
    (copy_dir / "queries.json").write_text("[]\n", encoding="utf-8")
    (copy_dir / "stray.json").write_text("{}", encoding="utf-8")
    problems = V.verify_manifest(copy_dir)
    assert any("queries.json hash differs" in p for p in problems) and any("stray.json" in p for p in problems)


def test_V11_invalid_records_are_quarantined_not_dropped(tmp_path):
    bad = tmp_path / "v3copy"
    shutil.copytree(V3, bad, ignore=shutil.ignore_patterns("__pycache__"))
    dev = json.loads((bad / "queries_dev.json").read_text(encoding="utf-8"))
    dev[0]["expected_evidence_ids"] = dev[0]["expected_evidence_ids"] + ["EV-SYNTHETIC-DANGLING"]
    (bad / "queries_dev.json").write_text(json.dumps(dev), encoding="utf-8")
    m = M.migrate(tmp_path / "out", v3_dir=bad, generated_at="fixed")
    q = json.loads((tmp_path / "out/quarantine.json").read_text(encoding="utf-8"))
    queries = json.loads((tmp_path / "out/queries.json").read_text(encoding="utf-8"))
    assert m["counts"]["queries"] == 45 and m["validation"]["errors"] > 0 and m["counts"]["quarantined"] >= 1
    assert any(r["record_id"] == dev[0]["query_id"] for r in q)
    assert next(x for x in queries if x["query_id"] == dev[0]["query_id"]).get("quarantined") is True


# ---------------------------------------------------------------- SYNTHETIC mutations (each check rejects)
def _mut(converted):
    return copy.deepcopy(converted["tables"])


def test_M01_duplicate_ids_are_rejected(converted):
    t = _mut(converted)
    t["evidence"].append(copy.deepcopy(t["evidence"][0]))
    assert _errors(t, 2)


def test_M02_dangling_relationships_are_rejected(converted):
    t = _mut(converted)
    t["evidence_claim_links"][0]["evidence_id"] = "EV-SYNTHETIC-NONE"
    t["sources"][0]["rights_id"] = "RR-SYNTHETIC"
    assert _errors(t, 3) and _errors(t, 7)


def test_M03_schema_and_closed_vocabularies(converted):
    t = _mut(converted)
    t["queries"][0]["traceability_status"] = "MOSTLY_TRACEABLE"
    del t["evidence"][0]["provenance"]
    sc = next(c for c in t["claims"] if c["claim_origin"] == "SEED_KB")
    sc["disposition"] = None
    assert len(_errors(t, 1)) >= 3


def test_M04_rights_eligibility_violations(converted):
    t = _mut(converted)
    gj = next(e for e in t["evidence"] if e["source_id"] == "SRC-H-GJ-01")
    gj["excerpt_storage"], gj["excerpt"] = "VERBATIM", "SYNTHETIC excerpt"
    kpj = next(e for e in t["evidence"] if e["incident_ref"] == "INC-01")
    kpj["corpus_eligible"] = True
    t04 = _q(t, "V3-T04")
    t04["source_rights"][0]["classification"] = "PROHIBITED"           # positional mis-pairing
    errs = " | ".join(f["detail"] for f in _errors(t, 8))
    assert "excerpt stored" in errs and "corpus_eligible" in errs and "disagree" in errs


def test_M05_validity_and_unsupported_dispositions(converted):
    t = _mut(converted)
    c = next(c for c in t["claims"] if c["claim_id"] == "SC-021")
    c["disposition"] = "CONFIRMED"
    g = next(c for c in t["claims"] if c["claim_id"] == "SC-089")
    g["disposition"] = "CONFIRMED"
    n = next(c for c in t["claims"] if c["claim_id"] == "SC-091")
    n["disposition"] = "CONFIRMED_ABSENT"
    assert _errors(t, 10) and len(_errors(t, 19)) >= 3 and _errors(t, 12)


def test_M06_reviewer_metadata_cannot_be_self_asserted(converted):
    t = _mut(converted)
    t["queries"][0]["review"] = {**S.REVIEW_PENDING, "status": "ACCEPTED"}
    t["evidence"][0]["review"] = {**S.REVIEW_PENDING, "independent": True}
    assert len(_errors(t, 11)) == 2


def test_M07_partition_duplicate_group_and_evidence_leakage(converted):
    t = _mut(converted)
    dev = [q for q in t["queries"] if q["partition"] == "dev" and q["evidence_ids"]]
    test = [q for q in t["queries"] if q["partition"] == "test" and q["evidence_ids"]]
    clone = copy.deepcopy(dev[0])
    clone.update(query_id="V3-SYN-DUP", partition="test", claim_links=[])
    t["queries"].append(clone)
    test[0]["evidence_ids"] = test[0]["evidence_ids"] + [dev[1]["evidence_ids"][0]]
    t["queries"][1]["partition"] = "train"
    assert _errors(t, 14) and _errors(t, 15) and _errors(t, 16) and _errors(t, 13)


def test_M08_negative_control_semantics(converted):
    t = _mut(converted)
    neg = next(q for q in t["queries"] if q["control_type"] == "CANNOT_VERIFY" and not q["evidence_ids"])
    neg["negative_control_basis"] = "CONFIRMED_ABSENT"
    pos = next(q for q in t["queries"] if q["control_type"] == "NONE")
    pos["traceability_status"] = "NO_EVIDENCE"
    assert len(_errors(t, 17)) >= 2


def test_M09_claim_to_evidence_entity_and_mapping_method(converted):
    t = _mut(converted)
    link = next(l for l in t["evidence_claim_links"] if l["mapping_method"] == "RULE_TABLE")
    other = next(e for e in t["evidence"] if e["entity_id"] != next(
        c for c in t["claims"] if c["claim_id"] == link["claim_id"])["subject"])
    link["evidence_id"] = other["evidence_id"]
    assert _errors(t, 5)
