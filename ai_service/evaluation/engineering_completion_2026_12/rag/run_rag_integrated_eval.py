"""Offline retrieval evaluation of the INTEGRATED retrieval code against Ground Truth v1.1 (2026-12-01).

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe \
      -m ai_service.evaluation.engineering_completion_2026_12.rag.run_rag_integrated_eval [--repeats 3]

What is evaluated (same 101 chunks, same 41 queries, same labels as final_eval_v1):
  keyword  the production medical_knowledge_base tool, default strategy, on a temporary SQLite copy of the corpus
  bm25     ai_service.src.agentic.tools.kb_retrieval.bm25_rank (the runtime module)
  dense    kb_retrieval.dense_rank on the stored MiniLM vectors (final_eval_v1/rag/embeddings; the runtime has
           no encoder, so query vectors come from that file: same model, same query text)
  hybrid   kb_retrieval.rrf(bm25, dense)

Integration checks:
  P1 parity: module rankings equal the historical K-sweep rankings (final_closure_2026_12) for every query,
     method and variant (proves the integrated code reproduces the benchmark).
  P2 tool path: the real tool with kb_retrieval = bm25 / hybrid (a lookup encoder serving the stored vectors)
     returns the same top-3 ids as the module; keyword strategy equals the historical A_R0.
  P3 grounding: every returned id exists in the corpus and carries licence + verification metadata.
Metrics: standard (v1.0 labels, unchanged) Recall/Precision/MRR/nDCG/Hit @K for K = 1, 3, 5, 10, plus grouped
metrics defined in Ground Truth v1.1 (GroupedRecall@K, AllCoreGroups@K). Retrieval-only: this does not
measure answer quality.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import math
import sqlite3
import statistics
import tempfile
import time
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
DATASET = AI / "evaluation" / "final_eval_v1" / "dataset"
NPZ = AI / "evaluation" / "final_eval_v1" / "rag" / "embeddings" / "minilm_l6_v2.npz"
HIST = AI / "evaluation" / "final_closure_2026_12" / "rag" / "results" / "rag_ksweep_2026-12-01T101700Z.json"
GT11 = PKG / "gt_v1_1" / "ground_truth_v1_1.json"
CATEGORY = "eval_corpus"
KS = (1, 3, 5, 10)
METHODS = ("keyword", "bm25", "dense", "hybrid")
HIST_NAME = {"keyword": "A_R0", "bm25": "B_BM25", "dense": "C_DENSE", "hybrid": "D_HYBRID"}
VARIANTS = (("nl", "query"), ("kw", "keyword_query"))


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def std_metrics(ranked, rel, k):
    top = ranked[:k]
    hits = [c for c in top if c in rel]
    first = next((i for i, c in enumerate(top, 1) if c in rel), None)
    dcg = sum(1 / math.log2(i + 1) for i, c in enumerate(top, 1) if c in rel)
    idcg = sum(1 / math.log2(i + 1) for i in range(1, min(len(rel), k) + 1))
    return {"recall": len(hits) / len(rel), "precision": len(hits) / k, "mrr": 1 / first if first else 0.0,
            "ndcg": dcg / idcg, "hit": 1.0 if hits else 0.0}


def grouped_metrics(ranked, query, k):
    # The Ground Truth v1.1 reference implementation (SUPPORTING members never count).
    return grouped_coverage(ranked, query, k)


class LookupEncoder:
    """Serves stored MiniLM vectors by exact text (documents as the tool builds them; queries as it passes them)."""

    def __init__(self, table: dict):
        self.table = table
        self.misses = 0

    def encode(self, texts):
        out = []
        for t in texts:
            v = self.table.get(t)
            if v is None:
                self.misses += 1
                raise KeyError(f"no stored vector for text: {t[:60]!r}")
            out.append(v)
        return np.vstack(out)


def build_db(chunks, workdir: Path) -> None:
    db = workdir / "medical_knowledge.db"
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                    "full_json TEXT, last_updated TEXT)")
        con.executemany("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, NULL)",
                        [(c["chunk_id"], CATEGORY, c["title"],
                          json.dumps({"entity_id": c["chunk_id"], "category": CATEGORY, "name": c["title"],
                                      "data": {"text": c["text"]}}, ensure_ascii=False)) for c in chunks])
    con.close()


def p(values, q):
    if not values:
        return None
    s = sorted(values)
    return round(s[min(len(s) - 1, max(0, math.ceil(q * len(s)) - 1))], 3)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    a = ap.parse_args(argv)

    chunks = [json.loads(l) for l in (DATASET / "chunks.jsonl").open(encoding="utf-8")]
    by_id = {c["chunk_id"]: c for c in chunks}
    with (DATASET / "sources.csv").open(encoding="utf-8", newline="") as fh:
        sources = {r["document_id"]: r for r in csv.DictReader(fh)}
    gt = json.loads(GT11.read_text(encoding="utf-8"))
    queries = gt["queries"]
    hist = json.loads(HIST.read_text(encoding="utf-8"))
    z = np.load(NPZ)
    ids = [str(x) for x in z["chunk_ids"]]
    M = z["chunks"]
    qv = {"nl": dict(zip((str(x) for x in z["query_ids"]), z["queries_nl"])),
          "kw": dict(zip((str(x) for x in z["query_ids"]), z["queries_kw"]))}
    docs = [(c["chunk_id"], f"{c['title']} {c['text']}") for c in chunks]

    runs = {v: {m: {} for m in METHODS} for v, _ in VARIANTS}
    lat = {v: {m: [] for m in METHODS} for v, _ in VARIANTS}
    tool_top3 = {v: {s: {} for s in ("keyword", "bm25", "hybrid")} for v, _ in VARIANTS}
    with tempfile.TemporaryDirectory(prefix="gowell-integrated-", ignore_cleanup_errors=True) as tmp:
        build_db(chunks, Path(tmp))
        tools = {s: create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=Path(tmp)),
                                                                       kb_retrieval=s))
                 for s in ("keyword", "bm25", "hybrid")}
        loop = asyncio.new_event_loop()
        try:
            for rep in range(a.repeats):
                for v, field in VARIANTS:
                    for q in queries:
                        text = q[field]
                        t = time.perf_counter()
                        out = loop.run_until_complete(tools["keyword"].ainvoke({"category": CATEGORY, "query": text}))
                        tk = (time.perf_counter() - t) * 1000
                        t = time.perf_counter(); b = kr.bm25_rank(docs, text, kr.DEPTH); tb = (time.perf_counter() - t) * 1000
                        t = time.perf_counter(); c = kr.dense_rank(ids, M, qv[v][q["query_id"]], kr.DEPTH); tc = (time.perf_counter() - t) * 1000
                        t = time.perf_counter(); d = kr.rrf(b, c); td = (time.perf_counter() - t) * 1000 + tb + tc
                        got = {"keyword": [r["_entity_id"] for r in out.results], "bm25": [x for x, _ in b],
                               "dense": [x for x, _ in c], "hybrid": [x for x, _ in d]}
                        for m, ms in (("keyword", tk), ("bm25", tb), ("dense", tc), ("hybrid", td)):
                            lat[v][m].append(ms)
                            prev = runs[v][m].get(q["query_id"])
                            if prev is not None and prev != got[m]:
                                raise SystemExit(f"non-deterministic ranking {v}/{m}/{q['query_id']}")
                            runs[v][m][q["query_id"]] = got[m]
                        if rep == 0:
                            tool_top3[v]["keyword"][q["query_id"]] = got["keyword"]
                            ob = loop.run_until_complete(tools["bm25"].ainvoke({"category": CATEGORY, "query": text}))
                            tool_top3[v]["bm25"][q["query_id"]] = [r["_entity_id"] for r in ob.results]
                            # the tool passes " ".join(normalised terms) as the dense query text
                            table = {dt: M[ids.index(cid)] for cid, dt in docs}
                            from ai_service.src.agentic.tools.medical_knowledge_base_tool import _normalize_terms
                            table[" ".join(_normalize_terms(text)) or text] = qv[v][q["query_id"]]
                            kr.register_dense_encoder(LookupEncoder(table))
                            try:
                                oh = loop.run_until_complete(tools["hybrid"].ainvoke({"category": CATEGORY, "query": text}))
                            finally:
                                kr.register_dense_encoder(None)
                            assert oh.retrieval_strategy == "hybrid", oh.retrieval_note
                            tool_top3[v]["hybrid"][q["query_id"]] = [r["_entity_id"] for r in oh.results]
        finally:
            loop.close()

    # P1 parity with the historical K-sweep (depth 10; A_R0 depth 3)
    parity_mismatch, parity_compared = [], 0
    for v, _ in VARIANTS:
        for m in METHODS:
            for q in queries:
                old = hist["per_query"][v][HIST_NAME[m]].get(q["query_id"])
                if old is None:  # the historical file stores answerable/conflict queries only
                    continue
                parity_compared += 1
                if old["ranked"] != runs[v][m][q["query_id"]]:
                    parity_mismatch.append(f"{v}/{m}/{q['query_id']}")
    # P2 tool path
    tool_mismatch = []
    for v, _ in VARIANTS:
        for s in ("keyword", "bm25", "hybrid"):
            for q in queries:
                if tool_top3[v][s][q["query_id"]] != runs[v][s][q["query_id"]][:3]:
                    tool_mismatch.append(f"{v}/{s}/{q['query_id']}")
    # P3 grounding
    returned = {x for v in runs for m in runs[v] for r in runs[v][m].values() for x in r}
    ungrounded = sorted(x for x in returned if x not in by_id)
    meta_missing = sorted(x for x in returned if x in by_id and not (
        sources[by_id[x]["document_id"]]["license"] and sources[by_id[x]["document_id"]]["verification_status"]))

    ans = [q for q in queries if q["relevant_chunk_ids"]]
    una = [q for q in queries if not q["relevant_chunk_ids"]]
    agg = {}
    per_query = {}
    for v, _ in VARIANTS:
        agg[v], per_query[v] = {}, {}
        for m in METHODS:
            agg[v][m], per_query[v][m] = {}, {}
            for k in KS:
                rows = [std_metrics(runs[v][m][q["query_id"]], set(q["relevant_chunk_ids"]), k) for q in ans]
                grows = [grouped_metrics(runs[v][m][q["query_id"]], q, k) for q in ans]
                agg[v][m][f"@{k}"] = {**{x: round(statistics.mean(r[x] for r in rows), 4) for x in rows[0]},
                                      **{x: round(statistics.mean(r[x] for r in grows), 4) for x in grows[0]}}
            for q in queries:
                per_query[v][m][q["query_id"]] = runs[v][m][q["query_id"]]
            # unanswerable behaviour: does the method return anything, and how much is PARTIAL-sourced
            agg[v][m]["unanswerable"] = {
                "n": len(una),
                "returned_any_rate": round(sum(1 for q in una if runs[v][m][q["query_id"]]) / len(una), 4),
                "related_in_top3_rate": round(sum(1 for q in una if set(runs[v][m][q["query_id"]][:3])
                                                  & set(q.get("related_chunk_ids", []))) / len(una), 4)}
            top3 = [x for q in ans for x in runs[v][m][q["query_id"]][:3]]
            agg[v][m]["source_confidence_top3"] = {
                "n_returned": len(top3),
                "partial_share": round(sum(1 for x in top3 if by_id[x]["verification_status"] == "PARTIAL")
                                       / len(top3), 4) if top3 else None,
                "empty_result_rate": round(sum(1 for q in ans if not runs[v][m][q["query_id"]]) / len(ans), 4)}
            agg[v][m]["context_words_top"] = {
                f"@{k}": round(statistics.mean(sum(by_id[x]["words"] for x in runs[v][m][q["query_id"]][:k])
                                               for q in ans), 1) for k in (3, 5)}
            agg[v][m]["latency_ms"] = {"n": len(lat[v][m]), "p50": p(lat[v][m], 0.5), "p95": p(lat[v][m], 0.95)}

    out = {
        "evaluation_run_id": "rag-integrated-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "execution_timestamp": datetime.now(timezone.utc).isoformat(),
        "ground_truth": {"version": gt["dataset_version"], "sha256": sha(GT11),
                         "derived_from_sha256": gt["derived_from"]["sha256"]},
        "chunks_sha256": sha(DATASET / "chunks.jsonl"),
        "embeddings_sha256": sha(NPZ),
        "historical_baseline": {"path": str(HIST.relative_to(AI.parent)).replace("\\", "/"), "sha256": sha(HIST)},
        "runtime_module_sha256": sha(Path(kr.__file__)),
        "repeats": a.repeats, "ks": KS, "depth": kr.DEPTH, "rrf_k": kr.RRF_K,
        "n_answerable_or_conflict": len(ans), "n_unanswerable_or_out_of_scope": len(una),
        "integration_checks": {
            "P1_parity_with_historical_rankings": {"status": "PASS" if not parity_mismatch else "FAIL",
                                                   "mismatches": parity_mismatch,
                                                   "compared": parity_compared},
            "P2_tool_path_equals_module_top3": {"status": "PASS" if not tool_mismatch else "FAIL",
                                                "mismatches": tool_mismatch,
                                                "compared": len(queries) * 3 * 2},
            "P3_grounding": {"status": "PASS" if not (ungrounded or meta_missing) else "FAIL",
                             "returned_unique_ids": len(returned), "ungrounded_ids": ungrounded,
                             "missing_metadata": meta_missing},
        },
        "aggregates": agg,
        "per_query_rankings": per_query,
        "notes": ["keyword returns at most TOP_K = 3 by design, so its @5 and @10 equal @3.",
                  "Grouped metrics follow ground_truth_v1_1 grouped_metric_rule; they differ from standard recall "
                  "only where a query has an explicit multi-member group (SVC-05).",
                  "Dense query vectors are the stored final_eval_v1 vectors (same query text in v1.1).",
                  "Retrieval-only evaluation: it does not show end-to-end answer quality."],
        "result_kind": "MEASURED_OFFLINE",
    }
    dest = HERE / "results" / f"{out['evaluation_run_id']}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"written": str(dest.relative_to(AI.parent)), "checks": {k: v["status"] for k, v in
                      out["integration_checks"].items()},
                      "nl@3": {m: agg["nl"][m]["@3"] for m in METHODS},
                      "nl@5": {m: agg["nl"][m]["@5"] for m in METHODS}}, indent=1))
    return 0 if all(v["status"] == "PASS" for v in out["integration_checks"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
