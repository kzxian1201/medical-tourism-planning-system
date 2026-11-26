# ai_service/test/agentic/test_rag_dataset_v3_and_gate.py
"""RAG_DATASET_V3 candidate dataset and the unified readiness gate (Phase 8 WS-C/WS-D), offline.

The builder and gate run with network blocked. Defect tests mutate a temporary copy only.
"""
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from ai_service.evaluation.data_integrity import readiness_gate as G

from test_e5a_workflow import no_network  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[3]
V3 = ROOT / "ai_service/evaluation/rag_dataset_v3"


def _builder():
    spec = importlib.util.spec_from_file_location("build_v3", V3 / "build_rag_dataset_v3.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _queries(folder=V3):
    return [q for p in ("dev", "validation", "test") for q in json.loads((folder / f"queries_{p}.json").read_text(encoding="utf-8"))]


# --- builder ----------------------------------------------------------------------

def test_B1_the_builder_is_deterministic_offline_and_matches_the_files(tmp_path, no_network):
    b = _builder()
    m1 = b.build(tmp_path / "a" if (tmp_path / "a").mkdir() is None else None)
    m2 = b.build(tmp_path / "b" if (tmp_path / "b").mkdir() is None else None)
    assert m1["files"] == m2["files"]
    committed = json.loads((V3 / "manifest.json").read_text(encoding="utf-8"))
    assert committed["files"] == m1["files"]                             # the folder is the builder's output
    assert no_network == []


def test_B2_nothing_claims_review_or_ground_truth():
    sources = json.loads((V3 / "source_registry.json").read_text(encoding="utf-8"))
    assert all(s["reviewer_status"] == "PENDING_INDEPENDENT_REVIEW" and s["reviewer_identity"] is None for s in sources)
    for q in _queries():
        assert q["reviewer_status"] == "Pending" and q["synthetic"] is False
        assert all(l["label_status"] == "PROVISIONAL" for l in q["relevance_labels"])


def test_B3_regression_cases_are_present_and_do_not_reward_guessing():
    q = {x["query_id"]: x for x in _queries()}
    assert q["V3-T04"]["forbidden_entity_ids"] == ["treatment_ortho_01"]            # hip must not hit the knee record
    assert q["V3-R04"]["expected_evidence_ids"] == [] and q["V3-R04"]["answerable_status"] == "Insufficient Evidence"
    assert q["V3-R03"]["expected_evidence_ids"] == []                                  # no fitness-to-fly evidence
    assert q["V3-R05"]["ambiguity_status"] == "Requires Clarification"                 # missing treatment date
    for qid in ("V3-A03", "V3-A04", "V3-D01", "V3-D02", "V3-P01", "V3-P02", "V3-H05", "V3-V02", "V3-V03"):
        assert q[qid]["answerable_status"] == "Insufficient Evidence" and not q[qid]["expected_evidence_ids"]
    assert "arthroplasty" in q["V3-T02"]["query_text"].lower()
    assert q["V3-H09"]["answerable_status"] == "Not in KB" and q["V3-T08"]["answerable_status"] == "Not in KB"


def test_B4_recovery_guidance_never_reaches_the_recovery_registry():
    registry = json.loads((ROOT / "ai_service/src/data/recovery_evidence.json").read_text(encoding="utf-8"))
    assert registry["entries"] == []                                                   # strict Q6 unchanged
    nhs = next(s for s in json.loads((V3 / "source_registry.json").read_text(encoding="utf-8"))
               if s["source_id"] == "SRC-C-NHS-01")
    assert nhs["verification_status"] != "Verified" and "NOT entered in the recovery evidence registry" in nhs["limitations"]


def test_B5_partitions_keep_groups_together_and_each_has_categories():
    parts = {}
    for q in _queries():
        parts.setdefault(q["query_group"], set()).add(q["partition"])
    assert all(len(p) == 1 for p in parts.values())
    assert {q["partition"] for q in _queries()} == {"dev", "validation", "test"}


# --- gate on the real candidate dataset -------------------------------------------------

def test_G1_the_real_dataset_is_structurally_clean_but_not_ready(no_network):
    r = G.run_gate(V3)
    assert r["blocking_findings"] == [] and r["overall_status"] == G.NOT_READY
    d = r["dimensions"]
    assert d["3_dataset_schema_readiness"] == G.READY and d["7_reproducibility_readiness"] == G.READY
    assert d["5_label_readiness"] == G.NOT_READY and d["6_independent_review_readiness"] == G.NOT_READY
    assert "NOT AUTHORIZED" in r["formal_experiment_authorization"] and "NOT ACTIVATED" in r["data02"]
    assert no_network == []


# --- gate catches injected defects (temporary copy) ------------------------------------------

def _copy(tmp_path):
    dst = tmp_path / "v3"
    shutil.copytree(V3, dst, ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def _edit(folder, name, fn):
    path = folder / name
    data = json.loads(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def _codes(folder):
    return {f["code"] for f in G.run_gate(folder)["blocking_findings"]}


@pytest.mark.parametrize("name,mutate,code", [
    ("queries_dev.json", lambda d: d[0].update(expected_evidence_ids=["EV-DOES-NOT-EXIST"]), "BROKEN_EVIDENCE_REF"),
    ("queries_dev.json", lambda d: d[0].update(expected_entity_ids=["nope"]), "UNKNOWN_ENTITY"),
    ("queries_dev.json", lambda d: d[0].update(reviewer_status="Reviewed"), "REVIEWED_WITHOUT_RECORDED_REVIEW"),
    ("queries_dev.json", lambda d: d[0].update(synthetic=True), "SYNTHETIC_IN_REAL_PARTITION"),
    ("queries_dev.json", lambda d: d[0].update(answerable_status="Answerable", expected_evidence_ids=[]),
     "ANSWERABLE_WITHOUT_EVIDENCE"),
    ("queries_dev.json", lambda d: d.append(dict(d[0])), "DUPLICATE_QUERY_ID"),
    ("source_registry.json", lambda d: d[0].update(verification_status="Verified"), "VERIFIED_WITHOUT_BASIS"),
    ("source_registry.json", lambda d: d[0].update(reviewer_status="Reviewed"), "REVIEW_WITHOUT_REVIEWER"),
    ("source_registry.json", lambda d: d[1].update(source_url="internal://seed_file"), "NOT_EXTERNAL_SOURCE"),
    ("source_registry.json", lambda d: d[1].update(accessed_at=None), "MISSING_ACCESS_TIMESTAMP"),
    ("evidence_records.json", lambda d: d[0].update(source_id="SRC-NOPE"), "EVIDENCE_SOURCE_MISSING"),
    ("evidence_records.json", lambda d: next(e for e in d if e["support"] == "weak").update(
        evidence_verification_status="Verified"), "WEAK_SUPPORT_MARKED_VERIFIED"),
])
def test_G2_each_defect_class_is_blocking(tmp_path, name, mutate, code):
    folder = _copy(tmp_path)
    _edit(folder, name, mutate)
    codes = _codes(folder)
    assert code in codes
    assert "MANIFEST_HASH_MISMATCH" in codes                         # any edit also breaks reproducibility
    assert G.run_gate(folder)["overall_status"] == G.BLOCKED


def test_G3_partition_leakage_by_group_and_by_near_duplicate_text(tmp_path):
    folder = _copy(tmp_path)
    dev = json.loads((folder / "queries_dev.json").read_text(encoding="utf-8"))
    test = json.loads((folder / "queries_test.json").read_text(encoding="utf-8"))
    leak = dict(dev[0], query_id="V3-LEAK", partition="test")      # same group and text in another partition
    test.append(leak)
    (folder / "queries_test.json").write_text(json.dumps(test), encoding="utf-8")
    codes = _codes(folder)
    assert {"PARTITION_LEAKAGE_GROUP", "PARTITION_LEAKAGE_TEXT"} <= codes


def test_G4_evidence_backed_label_needs_fully_verified_evidence(tmp_path):
    folder = _copy(tmp_path)
    weak = next(e["evidence_id"] for e in json.loads((folder / "evidence_records.json").read_text(encoding="utf-8"))
                if e["evidence_verification_status"] == "Partially Verified")
    _edit(folder, "queries_dev.json", lambda d: d[0].update(expected_evidence_ids=[weak], provenance_status="Evidence-backed"))
    assert "EVIDENCE_BACKED_WITHOUT_VERIFIED_EVIDENCE" in _codes(folder)


def test_G5_a_ready_dimension_never_means_authorised():
    r = G.run_gate(V3)
    assert r["formal_experiment_authorization"].startswith("NOT AUTHORIZED")
    assert all(v in {G.READY, G.PARTIAL, G.NOT_READY, G.BLOCKED} for v in r["dimensions"].values())
    assert r["overall_status"] != G.READY                            # labels and review are not done
