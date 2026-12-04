# ai_service/evaluation/final_governance_closure_2026_12/rag_method_comparison/run_comparison.py
"""Retrieval-method comparison for the master sprint (2026-12-03): a re-run of the frozen final_eval_v1
benchmark at k = 3 and k = 5 with the extra metrics the sprint asks for. Offline; no API; no model download.

    PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
        ai_service.evaluation.final_governance_closure_2026_12.rag_method_comparison.run_comparison --date 2026-12-03

Reused unchanged: corpus, ground truth (hash-checked against its freeze record), the four method adapters,
the dense vectors (hash-checked against the corpus) and the scoring function of
final_eval_v1/rag/run_rag_benchmark.py. Nothing in final_eval_v1 is written.

Added metrics (definitions in the report):
  coverage@k        distinct relevant chunks found in some query's top k / distinct relevant chunks overall
  empty_rate        share of answerable queries for which the method returned nothing
  unanswerable_any  share of unanswerable queries for which the method returned something (retrieval cannot
                    abstain; abstention is an answer-level decision, measured in the agent evaluation)
  latency max       in addition to p50 / p95
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import tempfile
from pathlib import Path

from ai_service.evaluation.final_eval_v1.rag import run_rag_benchmark as bench

OUT = Path(__file__).resolve().parent / "results"
KS = (3, 5)


def _metrics(runs, lat, queries, k):
    by_id = {q["query_id"]: q for q in queries}
    answerable = [q["query_id"] for q in queries if q["relevant_chunk_ids"]]
    unanswerable = [q["query_id"] for q in queries if not q["relevant_chunk_ids"]]
    all_relevant = {c for q in answerable for c in by_id[q]["relevant_chunk_ids"]}
    out = {}
    for variant in ("nl", "kw"):
        out[variant] = {}
        for m in bench.METHODS:
            # bench.score labels its keys "@3" whatever bench.K is; the values are computed at the current K.
            rows = [bench.score(runs[variant][m][q], set(by_id[q]["relevant_chunk_ids"])) for q in answerable]
            mean = lambda key: round(statistics.fmean(r[key] for r in rows), 4)  # noqa: E731
            found = {c for q in answerable for c in runs[variant][m][q] if c in all_relevant}
            ms = lat[variant][m]
            out[variant][m] = {
                f"precision@{k}": mean("precision@3"), f"recall@{k}": mean("recall@3"),
                f"mrr@{k}": mean("mrr@3"), f"ndcg@{k}": mean("ndcg@3"),
                f"hit@{k}": mean("hit@3"),
                f"coverage@{k}": round(len(found) / len(all_relevant), 4),
                "empty_rate": round(sum(1 for q in answerable if not runs[variant][m][q]) / len(answerable), 4),
                "unanswerable_any_return": round(sum(1 for q in unanswerable if runs[variant][m][q])
                                                 / len(unanswerable), 4) if unanswerable else None,
                "latency_ms": {"p50": round(statistics.median(ms), 4), "p95": round(bench.p95(ms), 4),
                               "max": round(max(ms), 4), "n": len(ms)},
            }
    return out, len(answerable), len(unanswerable), len(all_relevant)


def _provenance(dataset: Path):
    rows = list(csv.DictReader((dataset / "sources.csv").open(encoding="utf-8")))
    tally = lambda key: {v: sum(1 for r in rows if r[key] == v) for v in sorted({r[key] for r in rows})}  # noqa
    text = (dataset / "chunks.jsonl").read_text(encoding="utf-8").lower()
    return {"n_documents": len(rows), "licence": tally("license"), "publisher": tally("publisher"),
            "verification_status": tally("verification_status"),
            "restricted_sources_present": {name: name.lower() in text for name in ("KPJ", "Gleneagles")},
            "data_kind": "evaluation-only open-licence corpus (not runtime KB); not synthetic"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--repeats", type=int, default=3)
    args = ap.parse_args(argv)
    ds = bench.DATASET
    chunks = [json.loads(l) for l in (ds / "chunks.jsonl").open(encoding="utf-8")]
    gt = json.loads((ds / "ground_truth.json").read_text(encoding="utf-8"))
    freeze = json.loads((ds / "ground_truth_freeze.json").read_text(encoding="utf-8"))
    assert freeze["ground_truth_sha256"] == bench.sha256(ds / "ground_truth.json"), "ground truth changed"
    meta = json.loads((bench.HERE / "embeddings" / "minilm_l6_v2.meta.json").read_text(encoding="utf-8"))
    assert meta["chunks_sha256"] == bench.sha256(ds / "chunks.jsonl"), "embeddings do not match the corpus"
    records = [{"entity_id": c["chunk_id"], "category": bench.CATEGORY, "name": c["title"],
                "data": {"text": c["text"]}} for c in chunks]
    dense = bench.Dense(bench.HERE / "embeddings" / "minilm_l6_v2.npz")
    queries = gt["queries"]

    results, identical = {}, {}
    original_k = bench.K
    try:
        for k in KS:
            bench.K = k                                    # run_once and score read the module's K
            reps = []
            for _ in range(args.repeats):
                with tempfile.TemporaryDirectory(prefix="gowell-rag-cmp-", ignore_cleanup_errors=True) as tmp:
                    reps.append(bench.run_once(records, queries, dense, Path(tmp)))
            identical[k] = all(r[0] == reps[0][0] for r in reps[1:])
            lat = {v: {m: [statistics.median(r[1][v][m][i] for r in reps) for i in range(len(queries))]
                       for m in bench.METHODS} for v in ("nl", "kw")}
            results[f"k{k}"], n_ans, n_unans, n_rel = _metrics(reps[0][0], lat, queries, k)
    finally:
        bench.K = original_k

    report = {
        "report_version": "1.0.0", "execution_date": args.date, "execution_mode": "OFFLINE (local, deterministic)",
        "dataset_version": json.loads((ds / "manifest.json").read_text(encoding="utf-8"))["dataset_version"],
        "chunks_sha256": bench.sha256(ds / "chunks.jsonl"), "ground_truth_sha256": bench.sha256(ds / "ground_truth.json"),
        "query_set_version": gt["query_set_version"], "n_queries": len(queries), "n_answerable_or_conflict": n_ans,
        "n_unanswerable": n_unans, "n_distinct_relevant_chunks": n_rel,
        "methods": {"A_R0": "keyword baseline (production keyword tool, unchanged)", "B_BM25": "SQLite FTS5 bm25()",
                    "C_DENSE": f"{meta['model']} cosine, exact", "D_HYBRID": "RRF(B, C), k_rrf=60",
                    "D_RERANK": "NOT RUN: " + bench.NOT_RUN["D_RERANK"]},
        "embedding_model": meta["model"], "embedding_model_sha256": meta["model_onnx_sha256"], "reranker": None,
        "configuration": {"ks": list(KS), "candidate_depth": bench.DEPTH, "rrf_k": bench.RRF_K, "tuning": "none",
                          "repeats": args.repeats, "repeats_identical": identical},
        "provenance": _provenance(ds),
        "results": results,
        "runner_sha256": bench.sha256(Path(__file__)), "benchmark_sha256": bench.sha256(Path(bench.__file__)),
        "scope": "retrieval only; answer generation, faithfulness and citation correctness are NOT measured here",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"rag_method_comparison_{args.date}.json"
    path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    for k in KS:
        for m in bench.METHODS:
            r = results[f"k{k}"]["nl"][m]
            print(k, m, {key: r[key] for key in r if key != "latency_ms"}, r["latency_ms"])
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
