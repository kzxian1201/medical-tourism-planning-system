"""Rigorous offline retrieval benchmark (RAG evaluation cycle, 2026-12-01). No model or network call.

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe \
      -m ai_service.evaluation.engineering_completion_2026_12.rag_eval.run_benchmark

Strategies (same 101 chunks, same 41 queries, same v1.0 labels; see RAG_EVALUATION_METHODOLOGY.md):
  keyword         production medical_knowledge_base tool, default strategy (genuine runtime code; returns <= 3)
  bm25            ai_service.src.agentic.tools.kb_retrieval.bm25_rank (genuine runtime code)
  dense_offline   kb_retrieval.dense_rank over STORED all-MiniLM-L6-v2 vectors (final_eval_v1); genuine vector
                  search, but the vectors were computed offline: NOT a runtime capability
  hybrid_offline  kb_retrieval.rrf(bm25, dense_offline): genuine fusion code over offline vectors: NOT runtime
The runtime 'dense' / 'hybrid' settings are also probed: without an encoder they return BM25 and are reported
as such (fallback), never as dense/hybrid.

Primary endpoint (declared before this run): Recall@3 on natural-language queries (runtime TOP_K = 3).
Everything else is secondary/descriptive. Paired query-level bootstrap (B = 10000, seed 20261201) for CIs; paired
sign-flip permutation test (10000, seed) with Holm correction across the 6 strategy pairs for the primary
endpoint only. Ablations are EXPLORATORY on the same queries (no separate tuning set exists).
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import itertools
import json
import math
import platform
import random
import sqlite3
import statistics
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ai_service.evaluation.engineering_completion_2026_12.gt_v1_1.validate_ground_truth_v1_1 import grouped_coverage
from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
AI = PKG.parents[1]
REPO = AI.parent
DS = AI / "evaluation" / "final_eval_v1" / "dataset"
RAGDIR = AI / "evaluation" / "final_eval_v1" / "rag"
NPZ = RAGDIR / "embeddings" / "minilm_l6_v2.npz"
GT11 = PKG / "gt_v1_1" / "ground_truth_v1_1.json"
GT10 = DS / "ground_truth.json"
CATEGORY = "eval_corpus"
KS = (1, 3, 5, 10)
METRICS = ("recall", "precision", "hit", "mrr", "ndcg")
STRATS = ("keyword", "bm25", "dense_offline", "hybrid_offline")
SEED = 20261201
B = 10000
PRIMARY = ("nl", "recall", 3)
VARIANTS = (("nl", "query"), ("kw", "keyword_query"))


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def metrics_at(ranked, rel, k):
    top = ranked[:k]
    hits = [c for c in top if c in rel]
    first = next((i for i, c in enumerate(top, 1) if c in rel), None)
    dcg = sum(1 / math.log2(i + 1) for i, c in enumerate(top, 1) if c in rel)
    idcg = sum(1 / math.log2(i + 1) for i in range(1, min(len(rel), k) + 1))
    return {"recall": len(hits) / len(rel), "precision": len(hits) / k, "hit": 1.0 if hits else 0.0,
            "mrr": 1 / first if first else 0.0, "ndcg": dcg / idcg}


def bm25_variant(docs, query, tokenizer, mode, depth=10):
    """Exploratory BM25 variants (same FTS5 bm25(); tokenizer and OR/AND differ). Not runtime code."""
    terms = kr.query_words(query)
    if not terms:
        return []
    db = sqlite3.connect(":memory:")
    try:
        db.execute(f"CREATE VIRTUAL TABLE d USING fts5(eid UNINDEXED, body, tokenize='{tokenizer}')")
        db.executemany("INSERT INTO d VALUES (?, ?)", docs)
        joiner = " OR " if mode == "OR" else " "
        match = joiner.join('"' + w.replace('"', '""') + '"' for w in terms)
        rows = db.execute("SELECT eid, bm25(d) FROM d WHERE d MATCH ? ORDER BY bm25(d), eid LIMIT ?",
                          (match, depth)).fetchall()
    finally:
        db.close()
    return [(e, -s) for e, s in rows]


def chunk_config() -> dict:
    """CHUNK_CONFIG literal from the corpus builder (read with ast; the builder is not imported or run)."""
    import ast
    tree = ast.parse((DS / "build_dataset.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "CHUNK_CONFIG" for t in node.targets):
            return ast.literal_eval(node.value)
    return {}


def bootstrap_ci(values, rng_seed=SEED, b=B):
    n = len(values)
    rng = random.Random(rng_seed)
    arr = values
    means = []
    for _ in range(b):
        s = 0.0
        for _ in range(n):
            s += arr[rng.randrange(n)]
        means.append(s / n)
    means.sort()
    return [round(means[int(0.025 * b)], 4), round(means[int(0.975 * b) - 1], 4)]


def paired_bootstrap(a, b_, rng_seed=SEED, b=B):
    d = [x - y for x, y in zip(a, b_)]
    return round(statistics.mean(d), 4), bootstrap_ci(d, rng_seed, b)


def sign_flip_p(a, b_, rng_seed=SEED, n=B):
    d = [x - y for x, y in zip(a, b_)]
    obs = abs(sum(d))
    rng = random.Random(rng_seed)
    nz = [x for x in d if x != 0]
    if not nz:
        return 1.0
    count = sum(1 for _ in range(n) if abs(sum(x if rng.random() < 0.5 else -x for x in nz)) >= obs - 1e-12)
    return round((count + 1) / (n + 1), 4)


def holm(pvals: dict) -> dict:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m, out, running = len(items), {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = round(running, 4)
    return out


def main() -> int:
    chunks = [json.loads(l) for l in (DS / "chunks.jsonl").open(encoding="utf-8")]
    by_id = {c["chunk_id"]: c for c in chunks}
    gt = json.loads(GT11.read_text(encoding="utf-8"))
    queries = gt["queries"]
    ans = [q for q in queries if q["relevant_chunk_ids"]]
    una = [q for q in queries if not q["relevant_chunk_ids"]]
    z = np.load(NPZ)
    ids = [str(x) for x in z["chunk_ids"]]
    M = z["chunks"]
    qv = {"nl": dict(zip((str(x) for x in z["query_ids"]), z["queries_nl"])),
          "kw": dict(zip((str(x) for x in z["query_ids"]), z["queries_kw"]))}
    docs = [(c["chunk_id"], f"{c['title']} {c['text']}") for c in chunks]
    meta = json.loads((RAGDIR / "embeddings" / "minilm_l6_v2.meta.json").read_text(encoding="utf-8"))

    # ---------------- genuineness probe of the runtime settings + runs
    runs = {v: {s: {} for s in STRATS} for v, _ in VARIANTS}
    probe = {}
    with tempfile.TemporaryDirectory(prefix="gowell-bench-", ignore_cleanup_errors=True) as tmp:
        with sqlite3.connect(Path(tmp) / "medical_knowledge.db") as con:
            con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                        "full_json TEXT, last_updated TEXT)")
            con.executemany("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, NULL)",
                            [(c["chunk_id"], CATEGORY, c["title"],
                              json.dumps({"entity_id": c["chunk_id"], "category": CATEGORY, "name": c["title"],
                                          "data": {"text": c["text"]}}, ensure_ascii=False)) for c in chunks])
        con.close()
        loop = asyncio.new_event_loop()
        try:
            tools = {s: create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=Path(tmp)),
                                                                           kb_retrieval=s))
                     for s in ("keyword", "bm25", "dense", "hybrid")}
            kr.register_dense_encoder(None)
            for s in ("keyword", "bm25", "dense", "hybrid"):
                o = loop.run_until_complete(tools[s].ainvoke({"category": CATEGORY, "query": queries[0]["query"]}))
                probe[s] = {"configured": s, "effective": o.retrieval_strategy, "note": o.retrieval_note,
                            "genuine": o.retrieval_strategy == s}
            for v, field in VARIANTS:
                for q in queries:
                    text = q[field]
                    out = loop.run_until_complete(tools["keyword"].ainvoke({"category": CATEGORY, "query": text}))
                    b = kr.bm25_rank(docs, text, 10)
                    d = kr.dense_rank(ids, M, qv[v][q["query_id"]], 10)
                    runs[v]["keyword"][q["query_id"]] = [r["_entity_id"] for r in out.results]
                    runs[v]["bm25"][q["query_id"]] = [x for x, _ in b]
                    runs[v]["dense_offline"][q["query_id"]] = [x for x, _ in d]
                    runs[v]["hybrid_offline"][q["query_id"]] = [x for x, _ in kr.rrf(b, d)]
        finally:
            loop.close()

    # ---------------- per-query metrics
    perq = {v: {s: {} for s in STRATS} for v, _ in VARIANTS}
    for v, _ in VARIANTS:
        for s in STRATS:
            for q in ans:
                rel = set(q["relevant_chunk_ids"])
                r = runs[v][s][q["query_id"]]
                perq[v][s][q["query_id"]] = {f"{m}@{k}": val for k in KS for m, val in metrics_at(r, rel, k).items()}
                for k in KS:
                    g = grouped_coverage(r, q, k)
                    perq[v][s][q["query_id"]][f"grouped_recall@{k}"] = g["grouped_recall"]
                    perq[v][s][q["query_id"]][f"all_core_groups@{k}"] = g["all_core_groups"]

    # independent validation of the role-aware metric against the labels
    gval = []
    for v, _ in VARIANTS:
        for s in STRATS:
            for q in ans:
                singleton_core = all(len(g["members"]) == 1 for g in q["core_groups"]) and all(
                    r["role"] == "CORE_EVIDENCE" for r in q["evidence_roles"])
                for k in KS:
                    pq = perq[v][s][q["query_id"]]
                    if singleton_core and abs(pq[f"grouped_recall@{k}"] - pq[f"recall@{k}"]) > 1e-12:
                        gval.append(f"{v}/{s}/{q['query_id']}@{k}: singleton-core grouped != standard")
                    if q["query_id"] == "SVC-05":
                        expect = 1.0 if "DGM-BEDS-META#c1" in runs[v][s][q["query_id"]][:k] else 0.0
                        if pq[f"grouped_recall@{k}"] != expect:
                            gval.append(f"{v}/{s}/SVC-05@{k}: grouped != META-in-top-k")

    # ---------------- aggregates with bootstrap CIs
    def agg(v, s, qids):
        out = {}
        for k in KS:
            for m in METRICS + ("grouped_recall", "all_core_groups"):
                vals = [perq[v][s][qid][f"{m}@{k}"] for qid in qids]
                out[f"{m}@{k}"] = {"mean": round(statistics.mean(vals), 4), "ci95": bootstrap_ci(vals)} \
                    if m in METRICS else {"mean": round(statistics.mean(vals), 4)}
        out["n"] = len(qids)
        out["zero_relevant_in_topk"] = {f"@{k}": sum(1 for qid in qids if perq[v][s][qid][f"hit@{k}"] == 0) for k in KS}
        return out

    qids = [q["query_id"] for q in ans]
    overall = {v: {s: agg(v, s, qids) for s in STRATS} for v, _ in VARIANTS}
    groups_cat = defaultdict(list)
    groups_ans = defaultdict(list)
    for q in ans:
        groups_cat[q["category"]].append(q["query_id"])
        groups_ans[q["expected_answerability"]].append(q["query_id"])

    def light(v, s, qs_):
        return {"n": len(qs_), **{f"{m}@{k}": round(statistics.mean(perq[v][s][x][f"{m}@{k}"] for x in qs_), 4)
                                  for k in (3, 5) for m in ("recall", "hit", "mrr", "ndcg")}}

    by_category = {v: {c: {s: light(v, s, x) for s in STRATS} for c, x in sorted(groups_cat.items())} for v, _ in VARIANTS}
    by_answerability = {v: {a: {s: light(v, s, x) for s in STRATS} for a, x in sorted(groups_ans.items())} for v, _ in VARIANTS}

    # ---------------- paired comparisons
    pairs = list(itertools.combinations(STRATS, 2))
    comps = {}
    for v, _ in VARIANTS:
        comps[v] = {}
        for a, b in pairs:
            row = {}
            for m, k in (("recall", 3), ("recall", 5), ("mrr", 10), ("ndcg", 5), ("hit", 3)):
                xa = [perq[v][a][q][f"{m}@{k}"] for q in qids]
                xb = [perq[v][b][q][f"{m}@{k}"] for q in qids]
                diff, ci = paired_bootstrap(xa, xb)
                ma, mb = statistics.mean(xa), statistics.mean(xb)
                row[f"{m}@{k}"] = {"a": round(ma, 4), "b": round(mb, 4), "diff_a_minus_b": diff, "ci95": ci,
                                   "ci_excludes_0": ci[0] > 0 or ci[1] < 0,
                                   "relative_diff": round((ma - mb) / mb, 4) if mb > 0 else None,
                                   "wins_ties_losses": [sum(x > y for x, y in zip(xa, xb)),
                                                        sum(x == y for x, y in zip(xa, xb)),
                                                        sum(x < y for x, y in zip(xa, xb))]}
            comps[v][f"{a} vs {b}"] = row
    pv = {}
    v, m, k = PRIMARY
    for a, b in pairs:
        xa = [perq[v][a][q][f"{m}@{k}"] for q in qids]
        xb = [perq[v][b][q][f"{m}@{k}"] for q in qids]
        pv[f"{a} vs {b}"] = sign_flip_p(xa, xb)
    primary = {"endpoint": "Recall@3, natural-language queries", "raw_p_sign_flip": pv, "holm_adjusted_p": holm(pv),
               "alpha": 0.05}

    # ---------------- failures and unanswerable
    failures = {v: {s: [{"query_id": q["query_id"], "category": q["category"], "relevant": q["relevant_chunk_ids"][:5],
                         "returned_top3": runs[v][s][q["query_id"]][:3]}
                        for q in ans if perq[v][s][q["query_id"]]["hit@3"] == 0] for s in STRATS} for v, _ in VARIANTS}
    unans = {v: {s: {"n": len(una), "returned_any": sum(1 for q in una if runs[v][s][q["query_id"]]),
                     "related_in_top3": sum(1 for q in una if set(runs[v][s][q["query_id"]][:3]) & set(q.get("related_chunk_ids", [])))}
                 for s in STRATS} for v, _ in VARIANTS}

    # ---------------- exploratory ablations (nl and kw), all on the same queries
    def ab_runs(fn):
        return {v: {q["query_id"]: fn(v, q, q[f]) for q in ans} for v, f in VARIANTS}

    def summarise(rs, base):
        out = {}
        for v, _ in VARIANTS:
            row = {}
            for m, k in (("recall", 3), ("recall", 5), ("mrr", 10), ("ndcg", 5)):
                xa = [metrics_at(rs[v][q["query_id"]], set(q["relevant_chunk_ids"]), k)[m] for q in ans]
                xb = [perq[v][base][q["query_id"]][f"{m}@{k}"] for q in ans]
                d, ci = paired_bootstrap(xa, xb)
                row[f"{m}@{k}"] = {"value": round(statistics.mean(xa), 4), "diff_vs_default": d, "ci95": ci}
            out[v] = row
        return out

    ablations = {}
    for rk in (10, 30, 100):
        rs = ab_runs(lambda v, q, t, rk=rk: [x for x, _ in kr.rrf(kr.bm25_rank(docs, t, 10),
                                                                  kr.dense_rank(ids, M, qv[v][q["query_id"]], 10), k=rk)])
        ablations[f"hybrid rrf_k={rk} (default 60)"] = summarise(rs, "hybrid_offline")
    for depth in (5, 20, 50):
        rs = ab_runs(lambda v, q, t, d=depth: [x for x, _ in kr.rrf(kr.bm25_rank(docs, t, d),
                                                                    kr.dense_rank(ids, M, qv[v][q["query_id"]], d),
                                                                    depth=max(d, 10))])
        ablations[f"hybrid fusion input depth={depth} (default 10)"] = summarise(rs, "hybrid_offline")
    for tok in ("porter unicode61 remove_diacritics 2",):
        rs = ab_runs(lambda v, q, t, tok=tok: [x for x, _ in bm25_variant(docs, t, tok, "OR")])
        ablations["bm25 tokenizer=porter stemming (default unicode61)"] = summarise(rs, "bm25")
        rs = ab_runs(lambda v, q, t, tok=tok: [x for x, _ in kr.rrf(bm25_variant(docs, t, tok, "OR"),
                                                                    kr.dense_rank(ids, M, qv[v][q["query_id"]], 10))])
        ablations["hybrid with porter bm25"] = summarise(rs, "hybrid_offline")
    rs = ab_runs(lambda v, q, t: [x for x, _ in bm25_variant(docs, t, kr.FTS_TOKENIZER, "AND")])
    ablations["bm25 query=AND of terms (default OR)"] = summarise(rs, "bm25")
    not_evaluated = {
        "bm25 k1/b": "SQLite FTS5 bm25() fixes k1 = 1.2, b = 0.75 (only column weights are configurable)",
        "weighted score fusion": "not implemented in the repository; adding and choosing weights on the only test set "
                                 "would be tuning on the test set (proposed experiment)",
        "reranking": "no reranker exists in the repository or the environment (proposed experiment)",
        "category filtering": "the benchmark corpus is a single category; category effects were only observed in the "
                              "runtime-KB replay, which uses reconstructed queries",
        "runtime dense / hybrid": "no encoder at runtime; the settings execute BM25 (see genuineness probe)",
    }

    # ---------------- leakage / ordering evidence
    freeze = json.loads((DS / "ground_truth_freeze.json").read_text(encoding="utf-8"))
    first_results = sorted(p.name for p in (RAGDIR / "results").glob("rag_benchmark_*.json"))

    env = {"python": platform.python_version(), "platform": platform.platform(), "processor": platform.processor(),
           "cpu_count": __import__("os").cpu_count(), "sqlite": sqlite3.sqlite_version, "numpy": np.__version__}
    config = {
        "corpus": {"chunks_sha256": sha(DS / "chunks.jsonl"), "documents_sha256": sha(DS / "documents.jsonl"),
                   "n_chunks": len(chunks), "dataset_version": "final-eval-v1.0",
                   "chunking": chunk_config()},
        "queries": {"ground_truth_v1_0_sha256": sha(GT10), "ground_truth_v1_1_sha256": sha(GT11), "n_queries": len(queries),
                    "n_answerable_or_conflict": len(ans), "n_unanswerable_or_out_of_scope": len(una),
                    "n_relevance_judgments": sum(len(q["relevant_chunk_ids"]) for q in ans)},
        "indexed_text": "chunk title + ' ' + chunk text (all strategies)",
        "keyword": "production tool, strict AND of whitespace terms (case-folded substring), H-2 alias, TOP_K = 3",
        "bm25": {"engine": f"SQLite FTS5 bm25() k1=1.2 b=0.75 (sqlite {sqlite3.sqlite_version})", "tokenizer": kr.FTS_TOKENIZER,
                 "query": "[0-9a-z]+ words after case folding, de-duplicated, OR-ed; no stop-words, no stemming"},
        "dense": {"model": meta["model"], "licence": meta.get("model_licence"), "onnx_sha256": meta["model_onnx_sha256"],
                  "dimensions": meta["dimensions"], "pooling": meta["pooling"], "similarity": meta["similarity"],
                  "index": meta["index"], "max_seq_len": meta["max_seq_len"], "embeddings_sha256": sha(NPZ),
                  "computed": "offline in an isolated venv (final_eval_v1/rag/dense_embed.py); not runtime"},
        "fusion": {"method": "Reciprocal Rank Fusion", "k": kr.RRF_K, "input_depth": 10, "ties": "chunk id"},
        "reranking": None, "ks": KS, "candidate_depth": 10, "bootstrap": {"B": B, "seed": SEED, "unit": "query, paired"},
        "permutation": {"n": B, "seed": SEED, "type": "paired sign-flip, two-sided", "correction": "Holm, 6 pairs"},
        "primary_endpoint": "Recall@3 nl", "environment": env,
        "determinism": "all rankings deterministic (ties by id); bootstrap/permutation seeded",
    }
    out = {
        "run_id": "rag-rigorous-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "config": config,
        "runtime_genuineness_probe": probe,
        "grouped_metric_validation": {"status": "PASS" if not gval else "FAIL", "violations": gval,
                                      "definition": "GroupedRecall@k = (core groups with a CORE/ALTERNATIVE member in "
                                                    "top k) / (number of core groups); SUPPORTING never counts"},
        "overall": overall, "by_category": by_category, "by_answerability": by_answerability,
        "paired_comparisons": comps, "primary_endpoint_test": primary,
        "failures_hit@3_zero": failures, "unanswerable_behaviour": unans,
        "ablations_exploratory": ablations, "not_evaluated": not_evaluated,
        "leakage_and_ordering": {"ground_truth_frozen_at": freeze["frozen_at_utc"],
                                 "first_benchmark_result_files": first_results,
                                 "parameters_tuned": False,
                                 "v1_1_annotations_after_results": ("Ground Truth v1.1 roles/groups (incl. the SVC-05 "
                                                                    "reclassification) were written AFTER retrieval results "
                                                                    "were known; they affect only the supplementary grouped "
                                                                    "metric, not the standard metrics."),
                                 "query_authoring": ("queries and labels written by the AI evaluator from reading the chunks; "
                                                     "lexical overlap with chunk text may favour lexical methods")},
        "per_query": perq,
        "rankings": runs,
        "result_kind": "MEASURED_OFFLINE",
    }
    dest = HERE / "results" / f"{out['run_id']}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "results" / "benchmark_config.json").write_text(json.dumps(config, indent=1, ensure_ascii=False) + "\n",
                                                           encoding="utf-8")
    with (HERE / "results" / "per_query_results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        cols = [f"{m}@{k}" for k in KS for m in METRICS] + [f"grouped_recall@{k}" for k in KS]
        w.writerow(["variant", "strategy", "query_id", "category", "answerability"] + cols + ["top3"])
        for v, _ in VARIANTS:
            for s in STRATS:
                for q in ans:
                    pq = perq[v][s][q["query_id"]]
                    w.writerow([v, s, q["query_id"], q["category"], q["expected_answerability"]]
                               + [round(pq[c], 4) for c in cols] + [" ".join(runs[v][s][q["query_id"]][:3])])
    print(json.dumps({"written": str(dest.relative_to(REPO)), "probe": probe, "grouped_validation": out["grouped_metric_validation"]["status"],
                      "nl": {s: {x: overall["nl"][s][x] for x in ("recall@3", "recall@5", "mrr@10", "ndcg@5", "hit@3")} for s in STRATS},
                      "primary": primary}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
