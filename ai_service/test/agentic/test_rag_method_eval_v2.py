# ai_service/test/agentic/test_rag_method_eval_v2.py
"""RAG method evaluation v2 (Phase 4, 2026-11-23): tooling and data-integrity tests. Evaluation tooling only.

No model and no network. The production tool is exercised through the runner on a temporary copy of
the synthetic corpus; the repository knowledge base is never opened for writing.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "ai_service" / "evaluation" / "rag_method_v2"
_spec = importlib.util.spec_from_file_location("rag_method_v2_runner", HERE / "run_rag_method_eval_v2.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

CORPUS = json.loads((HERE / "corpus_v2.json").read_text(encoding="utf-8"))
QUERIES = json.loads((HERE / "queries_v2.json").read_text(encoding="utf-8"))

# Historical evidence preserved unchanged (OD-09).
FROZEN = {
    "ai_service/evaluation/rag_v1_2/rag_eval_dataset_v1_2.json": "6ec9901f36c54319b328481abd6e811ef0e070a2f81bfc254083c73d5c33ca2f",
    "ai_service/evaluation/rag_v1_2/run_rag_eval_v1_2.py": "dddb123a06a6c489c16d318d0584d63831fbb0dce51168f55073763a3055567e",
    "ai_service/evaluation/rag_v1_1/rag_eval_dataset_v1_1.json": "16f47027d048aaa8e045c6937dcf8418f6ce092f555ddacf6940f571cbb978d3",
}


@pytest.mark.parametrize("path,digest", sorted(FROZEN.items()))
def test_historical_rag_evidence_is_unchanged(path, digest):
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest


def test_every_corpus_record_is_labelled_synthetic_and_fictional():
    assert CORPUS["synthetic"] is True
    for r in CORPUS["records"]:
        assert r["name"].endswith("(synthetic)")
        assert r["provenance"]["is_mock_data"] is True and r["provenance"]["verification_status"] == "synthetic"
        assert r["provenance"]["source_url"] is None


def test_the_corpus_holds_no_price_rating_doctor_or_duration_claims():
    # name and data only: the provenance label itself says "not a real ... price"
    text = json.dumps([[r["name"], r["data"]] for r in CORPUS["records"]]).lower()
    for forbidden in ("usd", "rm ", "$", "price", "cost", "rating", "review_count", "stars", "dr. ", "accredit",
                      "weeks", "months", "days recovery"):
        assert forbidden not in text, forbidden


def test_recorded_hashes_match_the_content():
    body = json.dumps(CORPUS["records"], ensure_ascii=False, sort_keys=True).encode("utf-8")
    assert hashlib.sha256(body).hexdigest() == CORPUS["records_sha256"]
    body = json.dumps(QUERIES["cases"], ensure_ascii=False, sort_keys=True).encode("utf-8")
    assert hashlib.sha256(body).hexdigest() == QUERIES["cases_sha256"]


def test_every_label_refers_to_a_record_of_the_queried_category():
    cats = {r["entity_id"]: r["category"] for r in CORPUS["records"]}
    for c in QUERIES["cases"]:
        for e in c["relevant"] + c["partial"] + c["hard_negatives"]:
            assert cats[e] == c["category"], (c["case_id"], e)
        assert not set(c["relevant"]) & set(c["partial"]), c["case_id"]
        assert (c["expected_behaviour"] == "answer") == bool(c["relevant"]) or c["expected_behaviour"] == "clarify"


def test_the_dataset_mixes_the_required_query_types():
    types = {c["type"] for c in QUERIES["cases"]}
    assert {"keyword", "natural_language", "synonym", "misspelling", "malay", "ambiguous", "incomplete",
            "unanswerable", "multi_evidence", "hard_negative"} <= types
    assert QUERIES["review_status"] == "pending_owner_review"


def test_metric_functions_on_hand_computed_cases():
    rel = {"a", "b"}
    assert m.recall_at(["a", "x", "b"], rel, 1) == 0.5
    assert m.recall_at(["a", "x", "b"], rel, 3) == 1.0
    assert m.precision_at(["a", "x", "b"], rel, 3) == pytest.approx(2 / 3)
    assert m.rr(["x", "b"], rel) == 0.5 and m.rr([], rel) == 0.0
    assert m.ndcg_at(["a", "b"], {"a": 2, "b": 2}, 5) == pytest.approx(1.0)
    assert m.ndcg_at(["b", "a"], {"a": 2, "b": 1}, 5) < 1.0


def test_negative_controls_for_the_statistics():
    same = [1.0, 0.0, 1.0, 1.0]
    assert m.sign_test(same, same) == {"b_wins": 0, "a_wins": 0, "p_two_sided": 1.0}
    # 5 one-sided wins cannot reach p < 0.05; 6 can
    assert m.sign_test([0] * 5, [1] * 5)["p_two_sided"] > 0.05
    assert m.sign_test([0] * 6, [1] * 6)["p_two_sided"] < 0.05
    boot = m.bootstrap_diff([0.0] * 20, [0.0] * 20)
    assert boot["mean_diff"] == 0 and boot["ci95"] == [0.0, 0.0]


def test_an_unanswerable_case_is_never_scored_as_a_hit():
    case = {"relevant": [], "partial": [], "hard_negatives": ["h"]}
    row = m.score_case(case, ["h"])
    assert "recall@3" not in row and row["hard_negative_in_top3"] is True and row["returned_any"] is True


def test_lexical_and_vector_methods_rank_an_exact_name_first():
    recs = CORPUS["records"]
    for method in (m.Lexical(recs, "unicode61 remove_diacritics 2"), m.Lexical(recs, "trigram", 3), m.CharVector(recs)):
        assert method.search("hospital", "Kota Bharu Kidney Care Centre")[0][0] == "syn-hosp-16"
        assert all(e.startswith("syn-trt") for e, _ in method.search("treatment", "kidney"))   # category filter holds


# Mechanics over the synthetic v2 corpus. Since 2026-12-04 synthetic records are STAGED_EVALUATION_ONLY (never live),
# so this one test uses the designated mechanics fixture; the staged/live rule is tested in
# test_staged_live_lifecycle_20261204.py.
@pytest.mark.usefixtures("kb_rights_gate_neutral")
def test_the_production_tool_reads_only_a_temporary_copy(tmp_path):
    kb = ROOT / "ai_service" / "src" / "db" / "medical_knowledge.db"
    before = hashlib.sha256(kb.read_bytes()).hexdigest() if kb.exists() else None
    prod = m.Production(CORPUS["records"], tmp_path)
    try:
        assert [e for e, _ in prod.search("hospital", "Kota Bharu")] == ["syn-hosp-16"]
        assert prod.search("hospital", "liver transplant") == []
    finally:
        prod.close()
    after = hashlib.sha256(kb.read_bytes()).hexdigest() if kb.exists() else None
    assert before == after


def test_results_are_never_overwritten(tmp_path, monkeypatch):
    out = tmp_path / "r.json"
    out.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["run", "--out", str(out)])
    with pytest.raises(SystemExit):
        m.main()
    assert out.read_text(encoding="utf-8") == "{}"
