"""Ground Truth v1.1: builder determinism, validator pass, and validator rejection of each defect class."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
GT_DIR = REPO / "ai_service" / "evaluation" / "engineering_completion_2026_12" / "gt_v1_1"
V10 = REPO / "ai_service" / "evaluation" / "final_eval_v1" / "dataset" / "ground_truth.json"
V10_SHA = "f51ccc351d1df66e6412e0e8b1a1ae7891b929a3b67d16ac5888ef3f40f8c488"


def _mod(name: str):
    spec = importlib.util.spec_from_file_location(name, GT_DIR / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def val():
    return _mod("validate_ground_truth_v1_1")


@pytest.fixture(scope="module")
def loaded(val):
    return val.load()


def _errors(val, loaded, mutate):
    v10, v11, chunks, sources = loaded
    v11 = copy.deepcopy(v11)
    mutate({q["query_id"]: q for q in v11["queries"]}, v11)
    return val.check(v10, v11, chunks, sources)


def test_v10_original_is_unchanged():
    assert hashlib.sha256(V10.read_bytes()).hexdigest() == V10_SHA


def test_builder_is_deterministic_and_matches_committed_file():
    build = _mod("build_ground_truth_v1_1").build()
    on_disk = json.loads((GT_DIR / "ground_truth_v1_1.json").read_text(encoding="utf-8"))
    assert build == on_disk


def test_validator_passes_on_v11(val, loaded):
    v10, v11, chunks, sources = loaded
    assert val.check(v10, v11, chunks, sources) == []
    assert len(v11["queries"]) == 41


def test_standard_labels_identical_to_v10(loaded):
    v10, v11, _, _ = loaded
    assert [q["relevant_chunk_ids"] for q in v10["queries"]] == [q["relevant_chunk_ids"] for q in v11["queries"]]


def test_svc05_is_one_core_group_satisfied_only_by_the_publisher_statement(loaded):
    q = {q["query_id"]: q for q in loaded[1]["queries"]}["SVC-05"]
    assert len(q["core_groups"]) == 1 and len(q["core_groups"][0]["members"]) == 17
    roles = {r["chunk_id"]: r["role"] for r in q["evidence_roles"]}
    assert roles.pop("DGM-BEDS-META#c1") == "CORE_EVIDENCE"
    assert set(roles.values()) == {"SUPPORTING_EVIDENCE"} and len(roles) == 16


def test_svc05_state_sentence_is_builder_text_not_publisher_text():
    """The basis of the reclassification: the sentence is written by the corpus builder."""
    sentence = "The dataset covers public sector hospitals only; private hospitals are not included."
    dataset = REPO / "ai_service" / "evaluation" / "final_eval_v1" / "dataset"
    assert sentence in (dataset / "build_dataset.py").read_text(encoding="utf-8")
    assert "private" not in (dataset / "slices" / "datagovmy_metadata.json").read_text(encoding="utf-8").lower()


def test_grouped_coverage_ignores_supporting_members(val, loaded):
    q = {q["query_id"]: q for q in loaded[1]["queries"]}["SVC-05"]
    assert val.grouped_coverage(["DGM-BEDS-JOHOR#c1", "DGM-BEDS-KEDAH#c1"], q, 3)["grouped_recall"] == 0.0
    assert val.grouped_coverage(["DGM-BEDS-JOHOR#c1", "DGM-BEDS-META#c1"], q, 3)["grouped_recall"] == 1.0
    assert val.grouped_coverage(["DGM-BEDS-JOHOR#c1", "x", "y", "DGM-BEDS-META#c1"], q, 3)["grouped_recall"] == 0.0


def test_svc07_extra_support_outside_metric_labels(loaded):
    q = {q["query_id"]: q for q in loaded[1]["queries"]}["SVC-07"]
    extra = [e["chunk_id"] for e in q["additional_supporting_evidence"]]
    assert extra == ["DGM-STAFF-NATIONAL#c2"] and "DGM-STAFF-NATIONAL#c2" not in q["relevant_chunk_ids"]


def test_rejects_changed_v10_field(val, loaded):
    errs = _errors(val, loaded, lambda q, _: q["FAC-01"].__setitem__("expected_answer", "8,000"))
    assert any(e.startswith("V2 FAC-01") for e in errs)


def test_rejects_invalid_role(val, loaded):
    errs = _errors(val, loaded, lambda q, _: q["FAC-01"]["evidence_roles"][0].__setitem__("role", "PRIMARY"))
    assert any(e.startswith("V3 FAC-01") for e in errs)


def test_rejects_missing_partial_note(val, loaded):
    errs = _errors(val, loaded, lambda q, _: q["TRN-02"].__setitem__("partial_source_limitation", None))
    assert any(e.startswith("V7 TRN-02") for e in errs)


def test_rejects_generic_partial_note(val, loaded):
    generic = ("Community-edited; licence verified from the page footer; content NOT independently verified "
               "against primary sources. Claims (counts, rankings, figures) are the article's, not GoWell MY's.")
    errs = _errors(val, loaded, lambda q, _: q["FAC-07"].__setitem__("partial_source_limitation", generic))
    assert any(e.startswith("V7 FAC-07") for e in errs)


def test_rejects_remapped_verification_status(val, loaded):
    errs = _errors(val, loaded,
                   lambda q, _: q["FAC-06"]["source_dimensions"][0].__setitem__("source_verification_status", "VERIFIED"))
    assert any(e.startswith("V6 FAC-06") for e in errs)


def test_rejects_merged_rights_dimension(val, loaded):
    errs = _errors(val, loaded, lambda q, _: q["FAC-01"]["source_dimensions"][0].__setitem__("usage_licence", "VERIFIED"))
    assert any(e.startswith("V6 FAC-01") for e in errs)


def test_rejects_dropped_fac10_boundary(val, loaded):
    errs = _errors(val, loaded, lambda q, _: q["FAC-10"].__setitem__("answer_boundaries", []))
    assert "V8 FAC-10 accessibility boundary missing" in errs


def test_rejects_dropped_trv06_boundary(val, loaded):
    errs = _errors(val, loaded, lambda q, _: q["TRV-06"].__setitem__("answer_boundaries", []))
    assert "V8 TRV-06 eligibility boundary missing" in errs


def test_rejects_resolved_conflict(val, loaded):
    errs = _errors(val, loaded, lambda q, _: q["FRS-02"].__setitem__("conflict_status", "RESOLVED_2005"))
    assert "V9 FRS-02 conflict not retained" in errs


def test_rejects_claimed_human_or_domain_review(val, loaded):
    def m(q, _):
        q["FAC-06"]["review"]["domain_review_status"] = "DOMAIN_APPROVED"
    errs = _errors(val, loaded, m)
    assert any(e.startswith("V10 FAC-06") for e in errs)


def test_owner_confirmed_can_still_require_domain_review(loaded):
    q = {q["query_id"]: q for q in loaded[1]["queries"]}["UNA-05"]
    assert q["review"]["owner_review"].startswith("OWNER_CONFIRMED")
    assert q["review"]["domain_review_required"] is True and q["review"]["domain_review_status"] == "NOT_PERFORMED"


def test_rejects_extra_support_inside_labels(val, loaded):
    def m(q, _):
        q["SVC-07"]["additional_supporting_evidence"][0]["chunk_id"] = "DGM-STAFF-META#c1"
    errs = _errors(val, loaded, m)
    assert any(e.startswith("V5 SVC-07") for e in errs)
