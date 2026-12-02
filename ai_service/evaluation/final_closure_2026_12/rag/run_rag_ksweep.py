"""Offline RAG metrics at K = 1, 3, 5, 10 on the final_eval_v1 corpus and ground truth (final closure, 2026-12-01).

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m ai_service.evaluation.final_closure_2026_12.rag.run_rag_ksweep

Reuses the final_eval_v1 benchmark components unchanged (same corpus, labels, single category, indexed text,
BM25 / MiniLM / RRF configuration). Rankings are taken to depth 10. A_R0 is the production tool, which returns
at most TOP_K = 3 by design, so its @5 and @10 values equal @3 (reported, never extrapolated).

Also records per-query top scores (BM25, dense cosine) to inspect whether a score threshold could separate the
unanswerable queries; that is an observation on 5 queries, not a validated abstention rule.
"""
from __future__ import annotations

import hashlib
import json
import math
import statistics
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from ai_service.evaluation.final_eval_v1.rag import run_rag_benchmark as base
from ai_service.evaluation.rag_method_v2 import run_rag_method_eval_v2 as v2

HERE = Path(__file__).resolve().parent
DATASET = base.DATASET
KS = (1, 3, 5, 10)
METHODS = base.METHODS


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def metrics(ranked, rel, k):
    top = ranked[:k]
    hits = [c for c in top if c in rel]
    first = next((i for i, c in enumerate(top, 1) if c in rel), None)
    dcg = sum(1 / math.log2(i + 1) for i, c in enumerate(top, 1) if c in rel)
    idcg = sum(1 / math.log2(i + 1) for i in range(1, min(len(rel), k) + 1))
    return {"recall": len(hits) / len(rel), "recall_capped": len(hits) / min(len(rel), k),
            "precision": len(hits) / k, "mrr": 1 / first if first else 0.0, "ndcg": dcg / idcg,
            "hit": 1.0 if hits else 0.0, "n_returned": len(top)}


def main() -> int:
    chunks = [json.loads(l) for l in (DATASET / "chunks.jsonl").open(encoding="utf-8")]
    words = {c["chunk_id"]: c["words"] for c in chunks}
    gt = json.loads((DATASET / "ground_truth.json").read_text(encoding="utf-8"))
    freeze = json.loads((DATASET / "ground_truth_freeze.json").read_text(encoding="utf-8"))
    assert freeze["ground_truth_sha256"] == sha(DATASET / "ground_truth.json"), "ground truth changed after freeze"
    queries = gt["queries"]
    records = [{"entity_id": c["chunk_id"], "category": base.CATEGORY, "name": c["title"], "data": {"text": c["text"]}}
               for c in chunks]
    dense = base.Dense(base.HERE / "embeddings" / "minilm_l6_v2.npz")
    runs = {v: {m: {} for m in METHODS} for v in ("nl", "kw")}
    scores = {v: {} for v in ("nl", "kw")}
    with tempfile.TemporaryDirectory(prefix="gowell-ksweep-", ignore_cleanup_errors=True) as tmp:
        lexical = v2.Lexical(records, "unicode61 remove_diacritics 2")
        prod = v2.Production(records, Path(tmp))
        try:
            for variant, field in (("nl", "query"), ("kw", "keyword_query")):
                for q in queries:
                    a = prod.search(base.CATEGORY, q[field])
                    b = lexical.search(base.CATEGORY, q[field])
                    c = dense.search(variant, q["query_id"])
                    d = base.rrf(b, c)
                    for m, got in (("A_R0", a), ("B_BM25", b), ("C_DENSE", c), ("D_HYBRID", d)):
                        runs[variant][m][q["query_id"]] = list(dict.fromkeys(x for x, _ in got))[:10]
                    scores[variant][q["query_id"]] = {"bm25_top": [round(s, 4) for _, s in b[:3]],
                                                      "dense_top": [round(s, 4) for _, s in c[:3]]}
        finally:
            prod.close()

    answerable = [q for q in queries if q["relevant_chunk_ids"]]
    unans = [q for q in queries if not q["relevant_chunk_ids"]]
    agg, per_query, by_cat = {}, {}, {}
    for variant in ("nl", "kw"):
        agg[variant], per_query[variant], by_cat[variant] = {}, {}, {}
        for m in METHODS:
            per_query[variant][m] = {q["query_id"]: {"ranked": runs[variant][m][q["query_id"]],
                                                     **{f"@{k}": metrics(runs[variant][m][q["query_id"]],
                                                                         set(q["relevant_chunk_ids"]), k) for k in KS}}
                                     for q in answerable}
            agg[variant][m] = {f"@{k}": {name: round(statistics.fmean(per_query[variant][m][q["query_id"]][f"@{k}"][name]
                                                                     for q in answerable), 4)
                                         for name in ("recall", "recall_capped", "precision", "mrr", "ndcg", "hit")}
                               | {"mean_context_words": round(statistics.fmean(
                                   sum(words[c] for c in runs[variant][m][q["query_id"]][:k]) for q in answerable), 1)}
                               for k in KS}
            by_cat[variant][m] = {}
            for cat in sorted({q["category"] for q in answerable}):
                ids = [q["query_id"] for q in answerable if q["category"] == cat]
                by_cat[variant][m][cat] = {f"hit@{k}": round(statistics.fmean(per_query[variant][m][i][f"@{k}"]["hit"]
                                                                              for i in ids), 4) for k in (3, 5)} | {"n": len(ids)}
    # Score-distribution observation (dense, nl): top-1 cosine for answerable vs unanswerable.
    obs = {}
    for variant in ("nl", "kw"):
        a1 = sorted(scores[variant][q["query_id"]]["dense_top"][0] for q in answerable)
        u1 = sorted(scores[variant][q["query_id"]]["dense_top"][0] for q in unans)
        obs[variant] = {"dense_top1_answerable": {"min": a1[0], "p25": a1[len(a1) // 4], "median": statistics.median(a1),
                                                  "max": a1[-1], "n": len(a1)},
                        "dense_top1_unanswerable": {q["query_id"]: scores[variant][q["query_id"]]["dense_top"][0] for q in unans},
                        "answerable_below_max_unanswerable": sum(1 for s in a1 if s <= max(u1)),
                        "note": "a threshold set at the highest unanswerable top-1 score would wrongly drop this many "
                                "answerable queries; descriptive only (n_unanswerable = 5)"}
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    out = {"evaluation_run_id": f"final-closure-rag-ksweep-{stamp}", "execution_timestamp": stamp,
           "dataset_version": "final-eval-v1.0", "chunks_sha256": sha(DATASET / "chunks.jsonl"),
           "ground_truth_sha256": sha(DATASET / "ground_truth.json"), "runner_sha256": sha(__file__),
           "base_runner_sha256": sha(base.__file__), "ks": KS, "candidate_depth": 10,
           "r0_note": "A_R0 returns at most 3 (production TOP_K); its @5/@10 equal @3",
           "n_answerable_or_conflict": len(answerable), "n_unanswerable": len(unans),
           "aggregates": agg, "by_category": by_cat, "score_observation": obs, "per_query": per_query,
           "scores": scores, "result_kind": "MEASURED (retrieval only)"}
    (HERE / "results").mkdir(exist_ok=True)
    path = HERE / "results" / f"rag_ksweep_{stamp}.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(path)
    for variant in ("nl", "kw"):
        print("---", variant)
        for m in METHODS:
            print(m, {k: (v["recall"], v["precision"], v["ndcg"], v["hit"], v["mean_context_words"]) for k, v in agg[variant][m].items()})
    print(json.dumps(obs, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
