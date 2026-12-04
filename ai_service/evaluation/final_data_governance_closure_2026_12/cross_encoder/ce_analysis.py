# ai_service/evaluation/final_data_governance_closure_2026_12/cross_encoder/ce_analysis.py
"""Per-query analysis of the cross-encoder experiment (offline, deterministic; project .venv; no model is loaded).

    PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
        ai_service.evaluation.final_data_governance_closure_2026_12.cross_encoder.ce_analysis

Rebuilds the BM25 / DENSE / HYBRID candidate lists with the frozen ablation's own first-stage functions, reorders them
with the recorded cross-encoder pair scores (results/ce_scores.json), and:
  * checks that the macro nDCG@3 it reproduces equals rag_ablation_2026-12-04-ce.json for every pipeline (consistency);
  * adds reranked top-5 precision / recall (the ablation reports nDCG@5 only for the top 5);
  * paired comparisons on per-query nDCG@3 (answerable + conflicting-evidence queries, n = 36): mean difference,
    95 % paired bootstrap interval (10,000 resamples, seed 20261204, fixed before the run) and the exact two-sided
    sign test (ties dropped). Comparisons were fixed before the run: each X->CE@10 vs X; BM25->CE@10 vs HYBRID (the
    evaluation winner); HYBRID vs BM25 (re-stated for reference).
Labels, corpus and parameters are unchanged; nothing is tuned.
"""
from __future__ import annotations

import json
import math
import random
import statistics
import tempfile
from pathlib import Path

from ai_service.evaluation.final_eval_v1.rag import run_rag_benchmark as bench
from ai_service.evaluation.final_engineering_completion_2026_12.rag_ablation import run_ablation as ra

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
SEED, RESAMPLES = 20261204, 10_000
PIPES = ("BM25", "DENSE", "HYBRID")


def top5(ranked, rel):
    hits = len(set(ranked[:5]) & rel)
    return {"precision@5": hits / 5, "recall@5": hits / len(rel)}


def bootstrap(diffs):
    rng = random.Random(SEED)
    n = len(diffs)
    means = sorted(statistics.fmean(diffs[rng.randrange(n)] for _ in range(n)) for _ in range(RESAMPLES))
    return [round(means[int(0.025 * RESAMPLES)], 4), round(means[int(0.975 * RESAMPLES) - 1], 4)]


def sign_test(diffs):
    pos, neg = sum(d > 1e-12 for d in diffs), sum(d < -1e-12 for d in diffs)
    n, k = pos + neg, min(pos, neg)
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0
    return {"better": pos, "worse": neg, "ties": len(diffs) - n, "p_two_sided": round(p, 4)}


def compare(a, b):
    d = [a[q] - b[q] for q in a]
    return {"mean_diff": round(statistics.fmean(d), 4), "bootstrap95": bootstrap(d), "sign_test": sign_test(d)}


def main() -> int:
    ds = bench.DATASET
    chunks = [json.loads(l) for l in (ds / "chunks.jsonl").open(encoding="utf-8")]
    queries = json.loads((ds / "ground_truth.json").read_text(encoding="utf-8"))["queries"]
    answerable = [q for q in queries if q["relevant_chunk_ids"]]
    records = [{"entity_id": c["chunk_id"], "category": bench.CATEGORY, "name": c["title"],
                "data": {"text": c["text"]}} for c in chunks]
    dense = bench.Dense(bench.HERE / "embeddings" / "minilm_l6_v2.npz")
    ce = json.loads((RESULTS / "ce_scores.json").read_text(encoding="utf-8"))
    ablation = json.loads((RESULTS / "rag_ablation_2026-12-04-ce.json").read_text(encoding="utf-8"))
    out = {"seed": SEED, "resamples": RESAMPLES, "n_queries": len(answerable), "variants": {}}
    with tempfile.TemporaryDirectory(prefix="gowell-ce-", ignore_cleanup_errors=True) as tmp:
        m = ra.Methods(chunks, records, dense, Path(tmp))
        try:
            for variant in ("nl", "kw"):
                per = {}       # pipeline -> query -> ndcg@3
                top5s, consistency = {}, {}
                for meth in PIPES:
                    first = {q["query_id"]: [c for c, _ in m.first_stage(meth, q, variant, 10 if meth == "HYBRID" else ra.DEPTH)]
                             for q in answerable}
                    per[meth] = {q: ra.final_metrics(first[q], set(next(x for x in answerable if x["query_id"] == q)["relevant_chunk_ids"]))["ndcg@3"]
                                 for q in first}
                    for n in ra.RERANK_N:
                        name = f"{meth}->CE@{n}"
                        rows, t5 = {}, []
                        for q in answerable:
                            cands = ([c for c, _ in m.first_stage("HYBRID", q, variant, n)] if meth == "HYBRID"
                                     else first[q["query_id"]][:n])
                            ranked = ra.score_rerank(cands, ce[variant][q["query_id"]])
                            rel = set(q["relevant_chunk_ids"])
                            rows[q["query_id"]] = ra.final_metrics(ranked, rel)["ndcg@3"]
                            t5.append(top5(ranked, rel))
                        per[name] = rows
                        top5s[name] = {k: round(statistics.fmean(r[k] for r in t5), 4) for k in t5[0]}
                        recorded = ablation["results"][variant][meth]["second_stage"][f"top{n}"]["CROSS_ENCODER"]["ndcg@3"]
                        consistency[name] = round(statistics.fmean(rows.values()), 4) == recorded
                comps = {f"{p}->CE@10 vs {p}": compare(per[f"{p}->CE@10"], per[p]) for p in PIPES}
                comps["BM25->CE@10 vs HYBRID"] = compare(per["BM25->CE@10"], per["HYBRID"])
                comps["HYBRID->CE@10 vs BM25->CE@10"] = compare(per["HYBRID->CE@10"], per["BM25->CE@10"])
                comps["HYBRID vs BM25"] = compare(per["HYBRID"], per["BM25"])
                out["variants"][variant] = {"consistency_with_ablation_ndcg@3": consistency,
                                            "reranked_top5": top5s, "paired_ndcg@3": comps,
                                            "per_query_ndcg@3": {k: v for k, v in per.items()}}
        finally:
            m.close()
    path = RESULTS / "ce_analysis_2026-12-04.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for v, blk in out["variants"].items():
        print("==", v, "consistent:", all(blk["consistency_with_ablation_ndcg@3"].values()))
        for k, c in blk["paired_ndcg@3"].items():
            print(f"  {k:34s} diff {c['mean_diff']:+.4f} CI {c['bootstrap95']} sign {c['sign_test']}")
        print("  top5", blk["reranked_top5"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
