# ai_service/test/agentic/test_rag_ablation_20261204.py
"""RAG retrieval ablation (final engineering completion sprint, 2026-12-04): metric and second-stage logic, the
keyword diagnosis, and a full offline run that must reproduce the frozen final_eval_v1 numbers."""
from __future__ import annotations

import json

import pytest

from ai_service.evaluation.final_engineering_completion_2026_12.rag_ablation import run_ablation as abl


CHUNKS = [{"chunk_id": "A#c1", "title": "Selangor beds", "text": "Selangor had 9,000 beds in 2024."},
          {"chunk_id": "B#c1", "title": "Johor clinics", "text": "Johor clinics and hospitals."},
          {"chunk_id": "C#c1", "title": "Visa", "text": "Medical visa rules for travellers."}]


def test_oracle_puts_every_relevant_candidate_first_and_keeps_the_rest():
    assert abl.oracle(["x", "r1", "y", "r2"], {"r1", "r2"}) == ["r1", "r2", "x", "y"]
    assert abl.oracle(["x", "y"], {"r"}) == ["x", "y"]          # cannot recover a missed chunk


def test_external_rerank_scores_never_promote_an_unscored_candidate():
    out = abl.score_rerank(["a", "b", "c"], {"c": 2.0, "a": -1.0})
    assert out == ["c", "a", "b"]
    assert abl.score_rerank(["b", "a"], {}) == ["a", "b"]       # no scores: id order, nothing invented


def test_binary_metrics():
    m = abl.final_metrics(["x", "r", "y", "z", "q"], {"r"})
    assert m["precision@3"] == pytest.approx(1 / 3) and m["recall@3"] == 1.0 and m["mrr@3"] == 0.5
    assert m["ndcg@3"] == pytest.approx(1 / 1.5849625, rel=1e-6) and m["hit@3"] == 1.0
    assert abl.final_metrics(["x", "y", "z"], {"r"})["ndcg@5"] == 0.0


def test_change_counts_improved_degraded_unchanged():
    c = abl.change({"q1": 0.5, "q2": 1.0, "q3": 0.0}, {"q1": 1.0, "q2": 0.5, "q3": 0.0})
    assert (c["improved"], c["degraded"], c["unchanged"]) == (1, 1, 1)


def test_overlap_and_tfidf_strip_punctuation_and_return_nothing_without_a_shared_word():
    ov, tf = abl.Overlap(CHUNKS), abl.TfIdf(CHUNKS)
    assert ov.search("How many beds did Selangor have?")[0][0] == "A#c1"
    assert tf.search("How many beds did Selangor have?")[0][0] == "A#c1"
    assert ov.search("zzz qqq") == [] and tf.search("zzz qqq") == [] and tf.search("?!") == []


def test_keyword_diagnosis_explains_each_failing_r0_term():
    q = [{"query_id": "Q1", "query": "How many beds did Selangor have in 2024?", "keyword_query": "Selangor beds 2024",
          "relevant_chunk_ids": ["A#c1"]}]
    d = abl.keyword_diagnosis(q, CHUNKS)
    nl, kw = d["rows"]
    reasons = {f["term"]: f["reason"] for f in nl["failing_terms_per_expected_chunk"]["A#c1"]}
    assert reasons["2024?"] == "punctuation_attached"            # "2024" is in the chunk; "2024?" is not
    assert reasons["how"] == "word_absent_from_chunk"
    assert nl["an_expected_chunk_satisfies_strict_and"] is False
    assert kw["an_expected_chunk_satisfies_strict_and"] is True
    assert d["nl_queries_where_an_expected_chunk_satisfies_strict_and"] == 0


@pytest.fixture(scope="module")
def full_run(tmp_path_factory):
    out = tmp_path_factory.mktemp("ablation")
    # KW_R0 runs the production KB tool over the EVALUATION_ONLY open-licence corpus. The record-level runtime rights
    # gate (2026-12-04) is a runtime control, not part of the method measured, so it is neutralised for this run only
    # (as in conftest.kb_rights_gate_neutral); otherwise KW_R0 would measure the gate, not the strict-AND matching.
    from ai_service.src.agentic.policies import data_governance as dg
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(dg, "runtime_eligibility_reason", lambda provenance: None)
        mp.setattr(dg, "REGISTER_EXCLUSIONS", {k: v for k, v in dg.REGISTER_EXCLUSIONS.items()
                                               if v != dg.RIGHTS_NOT_ESTABLISHED})
        assert abl.main(["--date", "test", "--out", str(out)]) == 0
    return json.loads((out / "rag_ablation_test.json").read_text(encoding="utf-8")), out


def test_full_run_reproduces_the_frozen_benchmark_through_the_runtime_functions(full_run):
    report, _ = full_run
    assert set(report["runtime_function_consistency_with_frozen_benchmark"].values()) == {"41/41 identical top-10 lists"}
    nl = report["results"]["nl"]
    # Frozen final_eval_v1 k=3 natural-language values (rag_method_comparison_2026-12-03.json).
    assert nl["BM25"]["first_stage"]["ndcg@3"] == 0.7845
    assert nl["DENSE"]["first_stage"]["ndcg@3"] == 0.8499
    assert nl["HYBRID"]["first_stage"]["ndcg@3"] == 0.9177
    assert nl["KW_R0"]["first_stage"]["ndcg@3"] == 0.0 and nl["KW_R0"]["empty_rate"] == 1.0
    # The same tool on keyword-style queries finds records (frozen 2026-12-04 value): the NL zero is strict AND.
    assert report["results"]["kw"]["KW_R0"]["first_stage"]["ndcg@3"] == 0.8125
    assert report["keyword_diagnosis"]["nl_queries_where_an_expected_chunk_satisfies_strict_and"] == 0
    assert isinstance(report["cross_encoder"], str) and report["cross_encoder"].startswith("NOT RUN")
    for meth in ("BM25", "DENSE", "HYBRID"):
        st = nl[meth]["second_stage"]["top10"]
        assert st["CROSS_ENCODER"].startswith("NOT RUN")
        assert st["ORACLE"]["ndcg@3"] >= nl[meth]["first_stage"]["ndcg@3"]      # a ceiling, never below
    # Rescoring the dense list by the same bi-encoder changes nothing (a sanity check of the second stage).
    assert nl["DENSE"]["second_stage"]["top10"]["BIENC_RESCORE"]["vs_first_stage_ndcg@3"]["unchanged"] == 36


def test_cross_encoder_path_consumes_a_scores_file(full_run, tmp_path):
    report, _ = full_run
    gt_rel = {}
    from ai_service.evaluation.final_eval_v1.rag import run_rag_benchmark as bench
    for q in json.loads((bench.DATASET / "ground_truth.json").read_text(encoding="utf-8"))["queries"]:
        gt_rel[q["query_id"]] = q["relevant_chunk_ids"]
    # A fake scorer that knows the labels behaves like the oracle: proves only the plumbing, not a model.
    fake = {v: {qid: {c: 1.0 for c in rel} for qid, rel in gt_rel.items()} for v in ("nl", "kw")}
    path = tmp_path / "scores.json"
    path.write_text(json.dumps(fake), encoding="utf-8")
    assert abl.main(["--date", "fake", "--out", str(tmp_path), "--rerank-scores", str(path)]) == 0
    got = json.loads((tmp_path / "rag_ablation_fake.json").read_text(encoding="utf-8"))
    st = got["results"]["nl"]["BM25"]["second_stage"]["top10"]
    assert st["CROSS_ENCODER"]["ndcg@3"] == st["ORACLE"]["ndcg@3"]
