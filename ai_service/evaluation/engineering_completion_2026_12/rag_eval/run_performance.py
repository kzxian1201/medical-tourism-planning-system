"""Retrieval-only latency and memory (RAG evaluation cycle, 2026-12-01). No model or network call.

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe \
      -m ai_service.evaluation.engineering_completion_2026_12.rag_eval.run_performance

Measured: per-lookup wall time (time.perf_counter) after one discarded warm-up pass, REPS passes; peak Python
heap per strategy (tracemalloc, separate pass, excludes SQLite's C allocations); index construction time.
Two corpora: the 101-chunk benchmark corpus and a read-only COPY of the runtime KB (per category).
Retrieval-only: these numbers must not be compared with end-to-end planner/LLM latency.
"""
from __future__ import annotations

import asyncio
import ctypes
import json
import os
import platform
import shutil
import sqlite3
import statistics
import tempfile
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool

HERE = Path(__file__).resolve().parent
AI = HERE.parents[2]
REPO = AI.parent
DS = AI / "evaluation" / "final_eval_v1" / "dataset"
NPZ = AI / "evaluation" / "final_eval_v1" / "rag" / "embeddings" / "minilm_l6_v2.npz"
KB = AI / "src" / "db" / "medical_knowledge.db"
REPS = 5
GATE_GB = 3.0
RUNTIME_QUERIES = {"hospital": ["Kuala Lumpur", "orthopaedics wheelchair Kuala Lumpur"],
                   "treatment": ["knee replacement", "total knee replacement arthritis"],
                   "airport": ["Kuala Lumpur", "KUL international airport"]}


def free_gb() -> float:
    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 1024 ** 3, m.ullTotalPhys / 1024 ** 3


def stats(ms):
    s = sorted(ms)
    p = lambda q: round(s[min(len(s) - 1, max(0, int(round(q * len(s) + 0.5)) - 1))], 3)  # noqa: E731
    return {"n": len(ms), "mean_ms": round(statistics.mean(ms), 3), "p50_ms": p(0.5), "p95_ms": p(0.95),
            "max_ms": round(max(ms), 3)}


def timed(fn, items):
    for it in items:      # warm-up pass, discarded
        fn(it)
    out = []
    for _ in range(REPS):
        for it in items:
            t = time.perf_counter()
            fn(it)
            out.append((time.perf_counter() - t) * 1000)
    return out


def peak_kib(fn, items):
    tracemalloc.start()
    for it in items:
        fn(it)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return round(peak / 1024, 1)


def main() -> int:
    free, total = free_gb()
    if free < GATE_GB:
        print(json.dumps({"refused": f"free RAM {free:.2f} GB < {GATE_GB} GB"}))
        return 75
    chunks = [json.loads(l) for l in (DS / "chunks.jsonl").open(encoding="utf-8")]
    gt = json.loads((HERE.parent / "gt_v1_1" / "ground_truth_v1_1.json").read_text(encoding="utf-8"))
    queries = gt["queries"]
    docs = [(c["chunk_id"], f"{c['title']} {c['text']}") for c in chunks]
    t = time.perf_counter(); z = np.load(NPZ); ids = [str(x) for x in z["chunk_ids"]]; M = np.array(z["chunks"])
    npz_load_ms = (time.perf_counter() - t) * 1000
    qv = dict(zip((str(x) for x in z["query_ids"]), z["queries_nl"]))
    res = {"run_id": "rag-perf-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
           "environment": {"python": platform.python_version(), "platform": platform.platform(),
                           "processor": platform.processor(), "cpu_count": os.cpu_count(),
                           "ram_total_gb": round(total, 2), "ram_free_gb_at_start": round(free, 2),
                           "sqlite": sqlite3.sqlite_version, "numpy": np.__version__},
           "procedure": {"warm_up": "one full pass discarded", "repetitions": REPS, "timer": "time.perf_counter",
                         "memory": "tracemalloc peak of the Python heap in a separate pass (SQLite C memory not included)"},
           "benchmark_corpus": {}, "runtime_kb_copy": {}}

    with tempfile.TemporaryDirectory(prefix="gowell-perf-", ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        (tmp / "eval").mkdir()
        with sqlite3.connect(tmp / "eval" / "medical_knowledge.db") as con:
            con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                        "full_json TEXT, last_updated TEXT)")
            con.executemany("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, NULL)",
                            [(c["chunk_id"], "eval_corpus", c["title"],
                              json.dumps({"entity_id": c["chunk_id"], "category": "eval_corpus", "name": c["title"],
                                          "data": {"text": c["text"]}})) for c in chunks])
        con.close()
        loop = asyncio.new_event_loop()
        try:
            tool = {s: create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=tmp / "eval"),
                                                                          kb_retrieval=s)) for s in ("keyword", "bm25")}
            qtext = [q["query"] for q in queries]
            call = {
                "keyword_tool (full tool path)": lambda q: loop.run_until_complete(tool["keyword"].ainvoke({"category": "eval_corpus", "query": q})),
                "bm25_tool (full tool path)": lambda q: loop.run_until_complete(tool["bm25"].ainvoke({"category": "eval_corpus", "query": q})),
                "bm25_module (index build + query, as at runtime)": lambda q: kr.bm25_rank(docs, q, 10),
            }
            for name, fn in call.items():
                res["benchmark_corpus"][name] = {**stats(timed(fn, qtext)), "peak_python_heap_kib": peak_kib(fn, qtext)}
            # BM25 index build vs query split
            def build_only(_):
                db = sqlite3.connect(":memory:")
                db.execute(f"CREATE VIRTUAL TABLE d USING fts5(eid UNINDEXED, body, tokenize='{kr.FTS_TOKENIZER}')")
                db.executemany("INSERT INTO d VALUES (?, ?)", docs)
                db.close()
            res["benchmark_corpus"]["bm25 FTS5 index build only (per call at runtime)"] = stats(timed(build_only, qtext))
            dq = [qv[q["query_id"]] for q in queries]
            res["benchmark_corpus"]["dense_offline search only (precomputed query vectors)"] = {
                **stats(timed(lambda v: kr.dense_rank(ids, M, v, 10), dq)), "peak_python_heap_kib": peak_kib(lambda v: kr.dense_rank(ids, M, v, 10), dq),
                "index_load_ms (npz)": round(npz_load_ms, 3), "query_encoding": "NOT MEASURED here (offline; 12.4 ms p50 in final_eval_v1)"}
            pairs = list(zip(qtext, dq))
            res["benchmark_corpus"]["hybrid_offline (bm25 module + dense search + RRF)"] = {
                **stats(timed(lambda p: kr.rrf(kr.bm25_rank(docs, p[0], 10), kr.dense_rank(ids, M, p[1], 10)), pairs)),
                "query_encoding": "excluded (precomputed)"}

            shutil.copy2(KB, tmp / "medical_knowledge.db")
            rt = {s: create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=tmp), kb_retrieval=s))
                  for s in ("keyword", "bm25")}
            con = sqlite3.connect(tmp / "medical_knowledge.db")
            counts = dict(con.execute("SELECT category, COUNT(*) FROM knowledge_entities GROUP BY category").fetchall())
            con.close()
            for cat, qs in RUNTIME_QUERIES.items():
                for s in ("keyword", "bm25"):
                    fn = lambda q, s=s, cat=cat: loop.run_until_complete(rt[s].ainvoke({"category": cat, "query": q}))  # noqa: E731
                    res["runtime_kb_copy"][f"{cat} ({counts.get(cat)} records) / {s}"] = {
                        **stats(timed(fn, qs)), "peak_python_heap_kib": peak_kib(fn, qs)}
        finally:
            loop.close()
    res["notes"] = ["The bm25 strategy rebuilds an in-memory FTS5 index from the category's rows on every lookup; "
                    "cost grows with category size (see the airport category).",
                    "Dense and hybrid figures are offline only; the runtime has no encoder."]
    dest = HERE / "results" / f"{res['run_id']}.json"
    dest.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
