"""Four-method retrieval benchmark on the final_eval_v1 corpus (2026-12-01).

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe \
      -m ai_service.evaluation.final_eval_v1.rag.run_rag_benchmark [--repeats 3]

(run from the repository root, project .venv; Method C's vectors come from dense_embed.py, run beforehand in its
isolated venv.)

Methods - same 101 chunks, same 41 queries, same labels, same single category, same k = 3:
  A_R0      the production medical_knowledge_base tool, UNCHANGED, on a temporary SQLite copy of the corpus
            (reused adapter rag_method_v2.Production). Every whitespace-split, case-folded query term must occur
            as a substring of name + str(data) + entity id; ranked by matched terms, name relevance, name, id; top 3.
  B_BM25    SQLite FTS5 bm25() (k1 = 1.2, b = 0.75, FTS5 defaults), unicode61 remove_diacritics 2 tokenizer,
            query words [0-9a-z]+ OR-ed, no stop-word list, no stemming (reused adapter rag_method_v2.Lexical).
  C_DENSE   all-MiniLM-L6-v2 cosine similarity, exact search (vectors from dense_embed.py).
  D_HYBRID  Reciprocal Rank Fusion of B_BM25 and C_DENSE top-10 lists, k_rrf = 60, ties by chunk id.
  D_RERANK  optional cross-encoder rerank: NOT RUN (no local reranker model; would need a new download).

Indexed text for every method: chunk title + chunk text (R0: name = title, data = {"text": text}).
Nothing is tuned: all parameters are library or literature defaults fixed before the run.

Query variants: "nl" (natural-language question; PRIMARY) and "kw" (short keyword query of the kind an agent
sends to the tool; SENSITIVITY). Each variant is run identically for every method.

Metrics @3, macro-averaged over the answerable + conflicting-evidence queries (relevant set R non-empty):
  recall@3 = |R n top3| / |R|;  recall_capped@3 = |R n top3| / min(|R|, 3);
  precision@3 = |R n top3| / 3 (a method returning fewer than 3 is not rewarded);
  mrr@3 = 1/rank of first relevant in top 3, else 0;  hit@3 = 1 if any relevant in top 3;
  ndcg@3 binary gains, ideal = min(|R|, 3) relevant at the top.
  Micro precision/recall: summed numerators over summed denominators.
  Duplicates: chunk ids are de-duplicated keeping the first rank (none occur).
  Unanswerable / out-of-scope queries (R empty) are excluded from these metrics and reported separately:
  any-return rate and related-chunk-in-top3 rate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import random
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ai_service.evaluation.rag_method_v2 import run_rag_method_eval_v2 as v2

HERE = Path(__file__).resolve().parent
DATASET = HERE.parent / "dataset"
ROOT = HERE.parents[3]
K = 3
DEPTH = 10
RRF_K = 60
SEED = 20261201
CATEGORY = "eval_corpus"
METHODS = ("A_R0", "B_BM25", "C_DENSE", "D_HYBRID")
NOT_RUN = {"D_RERANK": "cross-encoder reranking: no local reranker model available; downloading one was not done"}


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Dense:
    def __init__(self, npz: Path):
        z = np.load(npz)
        self.ids = [str(x) for x in z["chunk_ids"]]
        self.C = z["chunks"]
        self.Q = {"nl": dict(zip((str(x) for x in z["query_ids"]), z["queries_nl"])),
                  "kw": dict(zip((str(x) for x in z["query_ids"]), z["queries_kw"]))}

    def search(self, variant: str, query_id: str):
        scores = self.C @ self.Q[variant][query_id]
        order = sorted(range(len(self.ids)), key=lambda i: (-float(scores[i]), self.ids[i]))
        return [(self.ids[i], float(scores[i])) for i in order[:DEPTH]]


def rrf(*lists):
    score = {}
    for ranked in lists:
        for rank, (cid, _) in enumerate(ranked, start=1):
            score[cid] = score.get(cid, 0.0) + 1.0 / (RRF_K + rank)
    return sorted(score.items(), key=lambda x: (-x[1], x[0]))[:DEPTH]


def run_once(records, queries, dense, workdir):
    lexical = v2.Lexical(records, "unicode61 remove_diacritics 2")
    prod = v2.Production(records, workdir)
    runs = {v: {m: {} for m in METHODS} for v in ("nl", "kw")}
    lat = {v: {m: [] for m in METHODS} for v in ("nl", "kw")}
    try:
        for variant, field in (("nl", "query"), ("kw", "keyword_query")):
            for q in queries:
                text = q[field]
                t = time.perf_counter(); a = prod.search(CATEGORY, text); ta = (time.perf_counter() - t) * 1000
                t = time.perf_counter(); b = lexical.search(CATEGORY, text); tb = (time.perf_counter() - t) * 1000
                t = time.perf_counter(); c = dense.search(variant, q["query_id"]); tc = (time.perf_counter() - t) * 1000
                t = time.perf_counter(); d = rrf(b, c); td = (time.perf_counter() - t) * 1000 + tb + tc
                for m, got, ms in (("A_R0", a, ta), ("B_BM25", b, tb), ("C_DENSE", c, tc), ("D_HYBRID", d, td)):
                    runs[variant][m][q["query_id"]] = list(dict.fromkeys(cid for cid, _ in got))[:K]
                    lat[variant][m].append(ms)
    finally:
        prod.close()
    return runs, lat


def score(returned, relevant):
    top = returned[:K]
    hits = [c for c in top if c in relevant]
    first = next((i for i, c in enumerate(top, 1) if c in relevant), None)
    dcg = sum(1 / math.log2(i + 1) for i, c in enumerate(top, 1) if c in relevant)
    idcg = sum(1 / math.log2(i + 1) for i in range(1, min(len(relevant), K) + 1))
    return {"returned": top, "n_returned": len(top), "hits": len(hits), "n_relevant": len(relevant),
            "recall@3": len(hits) / len(relevant), "recall_capped@3": len(hits) / min(len(relevant), K),
            "precision@3": len(hits) / K, "mrr@3": 1 / first if first else 0.0, "hit@3": 1.0 if hits else 0.0,
            "ndcg@3": dcg / idcg}


def doc_of(cid):
    return cid.split("#")[0]


def aggregate(rows, qids):
    if not qids:
        return None
    out = {m: round(statistics.fmean(rows[q][m] for q in qids), 4)
           for m in ("recall@3", "recall_capped@3", "precision@3", "mrr@3", "hit@3", "ndcg@3")}
    out["micro_precision@3"] = round(sum(rows[q]["hits"] for q in qids) / (K * len(qids)), 4)
    out["micro_recall@3"] = round(sum(rows[q]["hits"] for q in qids) / sum(rows[q]["n_relevant"] for q in qids), 4)
    out["doc_hit@3"] = round(statistics.fmean(rows[q]["doc_hit@3"] for q in qids), 4)
    out["n"] = len(qids)
    return out


def bootstrap_diff(a, b, iters=2000, seed=SEED):
    rng = random.Random(seed)
    n = len(a)
    diffs = sorted(statistics.fmean(b[i] - a[i] for i in (rng.randrange(n) for _ in range(n))) for _ in range(iters))
    return {"n": n, "mean_diff": round(statistics.fmean(y - x for x, y in zip(a, b)), 4),
            "ci95": [round(diffs[int(0.025 * iters)], 4), round(diffs[int(0.975 * iters) - 1], 4)],
            "interpretation": "descriptive bootstrap over queries; no significance claim (n is small)"}


def p95(values):
    s = sorted(values)
    return s[max(0, math.ceil(0.95 * len(s)) - 1)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    a = ap.parse_args(argv)
    chunks = [json.loads(l) for l in (DATASET / "chunks.jsonl").open(encoding="utf-8")]
    gt = json.loads((DATASET / "ground_truth.json").read_text(encoding="utf-8"))
    freeze = json.loads((DATASET / "ground_truth_freeze.json").read_text(encoding="utf-8"))
    if freeze["ground_truth_sha256"] != sha256(DATASET / "ground_truth.json"):
        print("ground_truth.json changed after the freeze record; refusing to run", file=sys.stderr)
        return 2
    emb_meta = json.loads((HERE / "embeddings" / "minilm_l6_v2.meta.json").read_text(encoding="utf-8"))
    if emb_meta["chunks_sha256"] != sha256(DATASET / "chunks.jsonl") or \
            emb_meta["npz_sha256"] != sha256(HERE / "embeddings" / "minilm_l6_v2.npz"):
        print("embeddings do not match the corpus; re-run dense_embed.py", file=sys.stderr)
        return 2
    queries = gt["queries"]
    records = [{"entity_id": c["chunk_id"], "category": CATEGORY, "name": c["title"], "data": {"text": c["text"]}}
               for c in chunks]
    dense = Dense(HERE / "embeddings" / "minilm_l6_v2.npz")

    all_runs, all_lat = [], []
    for _ in range(a.repeats):
        with tempfile.TemporaryDirectory(prefix="gowell-final-eval-", ignore_cleanup_errors=True) as tmp:
            runs, lat = run_once(records, queries, dense, Path(tmp))
        all_runs.append(runs)
        all_lat.append(lat)
    identical = all(r == all_runs[0] for r in all_runs[1:])
    runs = all_runs[0]

    answerable = [q["query_id"] for q in queries if q["relevant_chunk_ids"]]
    unanswerable = [q for q in queries if not q["relevant_chunk_ids"]]
    cats = sorted({q["category"] for q in queries if q["relevant_chunk_ids"]})
    by_id = {q["query_id"]: q for q in queries}
    per_query, aggregates, unans, latency, failures = {}, {}, {}, {}, {}
    for variant in ("nl", "kw"):
        per_query[variant], aggregates[variant], unans[variant], latency[variant] = {}, {}, {}, {}
        failures[variant] = {}
        for m in METHODS:
            rows = {}
            for qid in answerable:
                rel = set(by_id[qid]["relevant_chunk_ids"])
                r = score(runs[variant][m][qid], rel)
                r["doc_hit@3"] = 1.0 if {doc_of(c) for c in r["returned"]} & {doc_of(c) for c in rel} else 0.0
                rows[qid] = r
            for q in unanswerable:
                ret = runs[variant][m][q["query_id"]]
                rows[q["query_id"]] = {"returned": ret, "n_returned": len(ret), "unanswerable": True,
                                       "related_in_top3": bool(set(ret) & set(q.get("related_chunk_ids", [])))}
            per_query[variant][m] = rows
            aggregates[variant][m] = {"all_answerable": aggregate(rows, answerable),
                                      "by_category": {c: aggregate(rows, [q for q in answerable
                                                                          if by_id[q]["category"] == c]) for c in cats},
                                      "conflict_only": aggregate(rows, [q for q in answerable if by_id[q][
                                          "expected_answerability"] == "CONFLICTING_EVIDENCE"])}
            unans[variant][m] = {"n": len(unanswerable),
                                 "any_return": sum(1 for q in unanswerable if rows[q["query_id"]]["n_returned"]),
                                 "related_in_top3": {"numerator": sum(1 for q in unanswerable if q.get("related_chunk_ids")
                                                                      and rows[q["query_id"]]["related_in_top3"]),
                                                     "denominator": sum(1 for q in unanswerable if q.get("related_chunk_ids"))},
                                 "note": "BM25/dense/hybrid always return k results unless no term matches; returning "
                                         "nothing is not abstention by itself - abstention is an answer-level decision"}
            per_q_ms = [statistics.median(r[variant][m][i] for r in all_lat) for i in range(len(queries))]
            latency[variant][m] = {"n_queries": len(per_q_ms), "repeats": a.repeats,
                                   "p50_ms": round(statistics.median(per_q_ms), 4), "p95_ms": round(p95(per_q_ms), 4),
                                   "scope": "in-process retrieval call only; C_DENSE excludes query encoding (see "
                                            "embeddings meta); D_HYBRID = fusion + B + C"}
            failures[variant][m] = [{"query_id": qid, "query": by_id[qid]["query" if variant == "nl" else "keyword_query"],
                                     "relevant": by_id[qid]["relevant_chunk_ids"][:5], "returned": rows[qid]["returned"]}
                                    for qid in answerable if rows[qid]["hit@3"] == 0]
    paired = {}
    for variant in ("nl", "kw"):
        for m in ("A_R0", "C_DENSE", "D_HYBRID"):
            for metric in ("hit@3", "ndcg@3"):
                base = [per_query[variant]["B_BM25"][q][metric] for q in answerable]
                other = [per_query[variant][m][q][metric] for q in answerable]
                paired[f"{variant}:{m}_minus_B_BM25:{metric}"] = bootstrap_diff(base, other)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    result = {
        "evaluation_run_id": f"final-eval-v1-rag-{stamp}", "execution_timestamp": stamp,
        "repository_commit": _git_head(), "working_tree": "uncommitted evaluation files (see final report)",
        "dataset_version": json.loads((DATASET / "manifest.json").read_text(encoding="utf-8"))["dataset_version"],
        "dataset_manifest_sha256": sha256(DATASET / "manifest.json"),
        "chunks_sha256": sha256(DATASET / "chunks.jsonl"), "evaluation_query_set_version": gt["query_set_version"],
        "ground_truth_sha256": sha256(DATASET / "ground_truth.json"), "ground_truth_frozen_at": freeze["frozen_at_utc"],
        "runner_sha256": sha256(Path(__file__)), "reused_adapter_sha256": sha256(Path(v2.__file__)),
        "production_tool_sha256": sha256(ROOT / "ai_service/src/agentic/tools/medical_knowledge_base_tool.py"),
        "embeddings": {k: emb_meta[k] for k in ("model", "model_licence", "model_onnx_sha256", "dimensions",
                                                "pooling", "similarity", "index", "max_seq_len", "truncated_chunks",
                                                "query_encode_latency_ms", "npz_sha256", "environment")},
        "retrieval_configuration": {"k": K, "candidate_depth": DEPTH, "rrf_k": RRF_K, "category": CATEGORY,
                                    "bm25": "FTS5 bm25() defaults k1=1.2 b=0.75; unicode61 remove_diacritics 2; OR",
                                    "indexed_text": "title + text", "tuning": "none"},
        "model_identifier": "none for A/B/D-lexical; all-MiniLM-L6-v2 for C and D (embedding only); no LLM",
        "random_seed": SEED, "repeats": a.repeats, "repeats_identical": identical,
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "platform": platform.platform()},
        "methods": METHODS, "not_run": NOT_RUN,
        "n_queries": len(queries), "n_answerable_or_conflict": len(answerable), "n_unanswerable": len(unanswerable),
        "aggregates": aggregates, "unanswerable": unans, "paired_vs_B_BM25": paired, "latency": latency,
        "failures_hit0": failures, "per_query": per_query,
        "execution_status": "COMPLETE",
        "result_kind": "MEASURED (retrieval only; answer quality NOT measured)",
    }
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"rag_benchmark_{stamp}.json"
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(out)
    for variant in ("nl", "kw"):
        print(f"--- {variant}")
        for m in METHODS:
            agg = aggregates[variant][m]["all_answerable"]
            print(m, {k: agg[k] for k in ("recall@3", "recall_capped@3", "precision@3", "mrr@3", "ndcg@3", "hit@3")},
                  "unans any_return", unans[variant][m]["any_return"], "p50", latency[variant][m]["p50_ms"])
    print("repeats identical:", identical)
    return 0


def _git_head():
    try:
        import subprocess
        return subprocess.run(["git", "--no-optional-locks", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, timeout=20).stdout.strip()
    except Exception:  # pragma: no cover
        return "unknown"


if __name__ == "__main__":
    if __package__ in (None, ""):
        print("run as: python -m ai_service.evaluation.final_eval_v1.rag.run_rag_benchmark", file=sys.stderr)
        sys.exit(2)
    sys.exit(main())
