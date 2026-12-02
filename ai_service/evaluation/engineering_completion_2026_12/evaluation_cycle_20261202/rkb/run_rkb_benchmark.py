"""RKB-PQ v1.0 benchmark through the REAL medical_knowledge_base tool (evaluation cycle 2026-12-02).

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
      ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.rkb.run_rkb_benchmark export
  <dense-venv python> -I .../rkb/embed_texts.py --model-dir ... --texts results/rkb_texts.json --out results/rkb_vectors.npz
  ... run_rkb_benchmark run

export  runs the tool once per query (bm25) on a COPY of the runtime KB and records the exact (docs, query) texts
        the tool hands to kb_retrieval.rank -> results/rkb_texts.json. No model call.
run     registers a LOOKUP encoder (precomputed MiniLM vectors keyed by sha256 of the exact text; a missing text
        raises, it never falls back) through kb_retrieval.register_dense_encoder - the tool's own extension point -
        and runs the real tool for keyword / bm25 / dense / hybrid. The tool's own effective strategy is checked
        on every call (a fallback is a hard error). Query encoding cost is therefore EXCLUDED from tool latency
        and reported separately from the dense venv (rkb_vectors.meta.json).

Evidence class: OFFLINE_BENCHMARK (runtime code path; precomputed vectors; AI-authored queries).

PRE-DECLARED (written before the first run, not changed after):
  primary endpoint   nDCG@3 on held_out ANSWERABLE queries (what the planner sees is the tool's top 3)
  secondary          Hit@1, Hit@3, MRR@3, capped Recall@3, Precision@3; all-split figures; per style / category
  comparisons        all 6 method pairs, paired sign-flip permutation (10,000, seed 20261202), Holm correction
  intervals          percentile bootstrap 95% (10,000 resamples, seed 20261202)
  abstention         UNANSWERABLE + OUT_OF_SCOPE: share of lookups that return any record
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import math
import random
import shutil
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kbt

HERE = Path(__file__).resolve().parent
RES = HERE / "results"
REPO = HERE.parents[4]
KB = REPO / "ai_service" / "src" / "db" / "medical_knowledge.db"
DATASET = HERE / "rkb_pq_v1_0.json"
METHODS = ("keyword", "bm25", "dense", "hybrid")
SEED = 20261202
B = 10_000


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tsha(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def make_tool(db_dir: Path, strategy: str):
    return kbt.create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=db_dir),
                                                                  kb_retrieval=strategy))


def export(db_dir: Path, queries) -> int:
    captured, real_rank = [], kr.rank

    def spy(strategy, docs, query, depth=kr.DEPTH, encoder=None):
        captured.append({"docs": [t for _, t in docs], "query": query})
        return real_rank(strategy, docs, query, depth, encoder)

    kr.rank = spy
    loop = asyncio.new_event_loop()
    by_cat, qtexts = {}, []
    try:
        for q in queries:
            n = len(captured)
            loop.run_until_complete(make_tool(db_dir, "bm25").ainvoke({"category": q["category"], "query": q["query"]}))
            if len(captured) != n + 1:
                raise SystemExit(f"{q['query_id']}: rank not called exactly once")
            by_cat.setdefault(q["category"], captured[-1]["docs"])
            qtexts.append(captured[-1]["query"])
    finally:
        kr.rank = real_rank
        loop.close()
    out = {"kb_sha256": sha(KB), "dataset_sha256": sha(DATASET),
           "docs": sorted({d for docs in by_cat.values() for d in docs}), "queries": qtexts,
           "docs_by_category": by_cat}
    RES.mkdir(exist_ok=True)
    (RES / "rkb_texts.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"docs": len(out["docs"]), "queries": len(qtexts)}, indent=1))
    return 0


class LookupEncoder:
    def __init__(self, npz: Path):
        z = np.load(npz)
        self.vec = {str(k): v for k, v in zip(z["keys"], z["vectors"])}

    def encode(self, texts):
        return np.stack([self.vec[tsha(str(t))] for t in texts])  # KeyError = text not precomputed: hard fail


def metrics(ranked, rel):
    rel = set(rel)
    g = [1 if r in rel else 0 for r in ranked[:3]]
    ideal = min(len(rel), 3)
    dcg = sum(x / math.log2(i + 2) for i, x in enumerate(g))
    idcg = sum(1 / math.log2(i + 2) for i in range(ideal))
    first = next((i for i, x in enumerate(g) if x), None)
    return {"hit@1": float(bool(g[:1] and g[0])), "hit@3": float(any(g)), "mrr@3": 0.0 if first is None else 1 / (first + 1),
            "ndcg@3": dcg / idcg, "recall@3_capped": sum(g) / ideal, "precision@3": sum(g) / 3}


def boot(xs, rng):
    n = len(xs)
    means = sorted(statistics.fmean(rng.choices(xs, k=n)) for _ in range(B))
    return [round(means[int(0.025 * B)], 4), round(means[int(0.975 * B) - 1], 4)]


def signflip(a, b, rng):
    d = [x - y for x, y in zip(a, b)]
    obs = abs(sum(d))
    if obs == 0:
        return 1.0
    hits = sum(1 for _ in range(B) if abs(sum(x if rng.random() < .5 else -x for x in d)) >= obs - 1e-12)
    return (hits + 1) / (B + 1)


def holm(ps):
    order = sorted(ps, key=ps.get)
    out, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, ps[k] * (len(order) - i)))
        out[k] = round(run, 4)
    return out


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


def run(db_dir: Path, queries) -> int:
    npz = RES / "rkb_vectors.npz"
    kr.register_dense_encoder(LookupEncoder(npz))
    loop = asyncio.new_event_loop()
    rows, lat = [], {m: [] for m in METHODS}
    try:
        tools = {m: make_tool(db_dir, m) for m in METHODS}
        for q in queries:  # warm-up
            for m in METHODS:
                loop.run_until_complete(tools[m].ainvoke({"category": q["category"], "query": q["query"]}))
        for q in queries:
            row = {k: q[k] for k in ("query_id", "category", "style", "kind", "split", "query")}
            row["relevant"] = q["relevant"]
            for m in METHODS:
                times = []
                for _ in range(5):
                    t = time.perf_counter()
                    out = loop.run_until_complete(tools[m].ainvoke({"category": q["category"], "query": q["query"]}))
                    times.append((time.perf_counter() - t) * 1000)
                lat[m] += times
                if out.retrieval_strategy != m:
                    raise SystemExit(f"{q['query_id']} {m}: tool ran {out.retrieval_strategy} ({out.retrieval_note})")
                ids = [r["_entity_id"] for r in out.results]
                row[m] = {"ids": ids, "status": out.status.value, **(metrics(ids, q["relevant"]) if q["relevant"] else {})}
            rows.append(row)
    finally:
        kr.register_dense_encoder(None)
        loop.close()

    rng = random.Random(SEED)
    keys = ("hit@1", "hit@3", "mrr@3", "ndcg@3", "recall@3_capped", "precision@3")

    def agg(sel):
        out = {}
        for m in METHODS:
            out[m] = {"n": len(sel)}
            for k in keys:
                xs = [r[m][k] for r in sel]
                out[m][k] = round(statistics.fmean(xs), 4) if xs else None
            if sel:
                out[m]["ndcg@3_ci95"] = boot([r[m]["ndcg@3"] for r in sel], rng)
                out[m]["hit@3_ci95"] = boot([r[m]["hit@3"] for r in sel], rng)
        return out

    ans = [r for r in rows if r["kind"] == "ANSWERABLE"]
    held = [r for r in ans if r["split"] == "held_out"]
    pairs = [(a, b) for i, a in enumerate(METHODS) for b in METHODS[i + 1:]]

    def compare(sel, k):
        raw = {f"{a} vs {b}": round(signflip([r[a][k] for r in sel], [r[b][k] for r in sel], rng), 4) for a, b in pairs}
        diff = {f"{a} vs {b}": round(statistics.fmean([r[a][k] - r[b][k] for r in sel]), 4) for a, b in pairs}
        return {"mean_diff (first - second)": diff, "raw_p": raw, "holm_p": holm(raw)}

    unans = [r for r in rows if r["kind"] != "ANSWERABLE"]
    result = {
        "run_id": "rkb-pq-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "evidence_class": "OFFLINE_BENCHMARK (real tool code path; dense vectors precomputed in an isolated venv; "
                          "AI-authored queries; not live planner queries)",
        "inputs": {"kb_sha256": sha(KB), "dataset": DATASET.name, "dataset_sha256": sha(DATASET),
                   "vectors_sha256": sha(npz), "texts_sha256": sha(RES / "rkb_texts.json"),
                   "tool_top_k": kbt.TOP_K, "rrf_k": kr.RRF_K, "rank_depth": max(kbt.TOP_K, kr.DEPTH)},
        "genuineness": "every call's KnowledgeBaseOutput.retrieval_strategy equalled the requested method (checked)",
        "primary_endpoint": {"definition": "nDCG@3, held_out ANSWERABLE", "n": len(held),
                             "values": {m: agg(held)[m]["ndcg@3"] for m in METHODS},
                             "comparisons": compare(held, "ndcg@3")},
        "held_out_answerable": agg(held),
        "dev_answerable": agg([r for r in ans if r["split"] == "dev"]),
        "all_answerable": agg(ans),
        "all_answerable_hit@3_comparisons": compare(ans, "hit@3"),
        "by_style (all answerable)": {s: agg([r for r in ans if r["style"] == s])
                                      for s in sorted({r["style"] for r in ans})},
        "by_category (all answerable)": {c: agg([r for r in ans if r["category"] == c])
                                         for c in sorted({r["category"] for r in ans})},
        "abstention (UNANSWERABLE + OUT_OF_SCOPE_CLINICAL)": {
            m: {"n": len(unans), "returned_any": sum(1 for r in unans if r[m]["ids"]),
                "query_ids_returning_records": [r["query_id"] for r in unans if r[m]["ids"]]} for m in METHODS},
        "tool_latency_ms (5 reps x 68 queries after warm-up; dense/hybrid exclude query+doc encoding)": {
            m: {"n": len(v), "p50": round(pct(v, 50), 3), "p95": round(pct(v, 95), 3), "max": round(max(v), 3),
                "mean": round(statistics.fmean(v), 3)} for m, v in lat.items()},
        "per_query": rows,
    }
    out = RES / f"{result['run_id']}.json"
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    import csv
    with (RES / "rkb_per_query.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["query_id", "category", "style", "kind", "split", "method", "returned_ids", "hit@1", "hit@3",
                    "mrr@3", "ndcg@3", "recall@3_capped", "precision@3"])
        for r in rows:
            for m in METHODS:
                w.writerow([r["query_id"], r["category"], r["style"], r["kind"], r["split"], m, " ".join(r[m]["ids"])]
                           + [r[m].get(k, "") for k in keys])
    print(json.dumps({k: result[k] for k in ("run_id", "primary_endpoint")}, indent=1))
    print(json.dumps(result["abstention (UNANSWERABLE + OUT_OF_SCOPE_CLINICAL)"], indent=1))
    return 0


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    queries = json.loads(DATASET.read_text(encoding="utf-8"))["queries"]
    with tempfile.TemporaryDirectory(prefix="gowell-rkb-", ignore_cleanup_errors=True) as tmp:
        shutil.copy2(KB, Path(tmp) / "medical_knowledge.db")
        return export(Path(tmp), queries) if mode == "export" else run(Path(tmp), queries)


if __name__ == "__main__":
    raise SystemExit(main())
