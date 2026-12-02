"""Final RAG evaluation on the current code (final engineering closure, 2026-12-02).

  PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
      ai_service.evaluation.engineering_completion_2026_12.final_engineering_closure.rag.run_final_rag

1. Re-runs the RKB-PQ v1.0 benchmark UNCHANGED (rkb/run_rkb_benchmark.run: same dataset, same precomputed MiniLM
   vectors, same seeds) through the REAL medical_knowledge_base tool of the current tree, writing here.
2. Adds error-type counts with denominators: unanswerable leakage, irrelevant records, wrong-city, wrong-specialist
   and wrong-treatment records; paired effect sizes with bootstrap CIs.
3. Probes runtime readiness in THIS (application) environment: encoder dependencies importable? what does the tool
   actually execute for each GOWELL_KB_RETRIEVAL value?
Evidence class: OFFLINE_BENCHMARK (real tool code path; dense = precomputed vectors, NOT a runtime capability).
"""
from __future__ import annotations

import asyncio
import glob
import hashlib
import importlib.util
import json
import random
import shutil
import sqlite3
import statistics
import tempfile
from pathlib import Path
from types import SimpleNamespace

from ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.rkb import run_rkb_benchmark as rb
from ai_service.src.agentic.policies import intent_sovereignty as isov
from ai_service.src.agentic.policies import treatment_identity as ti
from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kbt

HERE = Path(__file__).resolve().parent
OUT = HERE / "results"
SEED = 20261202


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def kb_meta():
    con = sqlite3.connect(f"file:{rb.KB}?mode=ro", uri=True)
    rows = con.execute("SELECT entity_id, category, name, full_json FROM knowledge_entities "
                       "WHERE category IN ('hospital','treatment','doctor','accommodation','visa')").fetchall()
    con.close()
    meta = {}
    for eid, cat, name, fj in rows:
        data = (json.loads(fj) or {}).get("data") or {}
        loc = isov._location_text(data)
        if cat == "doctor":
            loc = f"{loc} {data.get('location', '')} {data.get('hospital_affiliation', '')}"
        meta[eid] = {"category": cat, "name": name, "place": isov.resolve_place(loc), "specialty": data.get("specialty")}
    return meta


def error_counts(post, meta):
    out = {}
    for m in rb.METHODS:
        c = {"answerable_queries": 0, "records_returned_answerable": 0, "irrelevant_records": 0,
             "unanswerable_queries": 0, "unanswerable_queries_returning_records": 0, "records_returned_unanswerable": 0,
             "place_queries": 0, "wrong_city_records": 0, "records_returned_place_queries": 0,
             "doctor_queries": 0, "wrong_specialist_records": 0, "records_returned_doctor_queries": 0,
             "treatment_queries": 0, "wrong_treatment_records": 0, "records_returned_treatment_queries": 0}
        for r in post["per_query"]:
            ids = r[m]["ids"]
            rel = set(r["relevant"])
            if r["kind"] == "ANSWERABLE":
                c["answerable_queries"] += 1
                c["records_returned_answerable"] += len(ids)
                c["irrelevant_records"] += sum(1 for i in ids if i not in rel)
            else:
                c["unanswerable_queries"] += 1
                c["unanswerable_queries_returning_records"] += bool(ids)
                c["records_returned_unanswerable"] += len(ids)
            qplace = isov.resolve_place(r["query"])
            if qplace is not None:
                c["place_queries"] += 1
                c["records_returned_place_queries"] += len(ids)
                c["wrong_city_records"] += sum(1 for i in ids if meta[i]["place"] is not None
                                               and isov.compare_places(qplace, meta[i]["place"]) == isov.MISMATCH)
            if r["category"] == "doctor":
                c["doctor_queries"] += 1
                c["records_returned_doctor_queries"] += len(ids)
                c["wrong_specialist_records"] += sum(1 for i in ids if i not in rel)
            if r["category"] == "treatment":
                c["treatment_queries"] += 1
                c["records_returned_treatment_queries"] += len(ids)
                c["wrong_treatment_records"] += sum(1 for i in ids if ti.compare(r["query"], meta[i]["name"]).outcome
                                                    == ti.INCOMPATIBLE)
        out[m] = c
    return out


def effect_sizes(post):
    held = [r for r in post["per_query"] if r["kind"] == "ANSWERABLE" and r["split"] == "held_out"]
    rng = random.Random(SEED)
    res = {}
    for a, b in (("bm25", "keyword"), ("hybrid", "bm25"), ("dense", "bm25"), ("hybrid", "dense")):
        d = [r[a]["ndcg@3"] - r[b]["ndcg@3"] for r in held]
        boots = sorted(statistics.fmean(rng.choices(d, k=len(d))) for _ in range(10_000))
        sd = statistics.pstdev(d)
        res[f"{a} - {b}"] = {"n": len(d), "mean_diff_ndcg@3": round(statistics.fmean(d), 4),
                             "ci95": [round(boots[250], 4), round(boots[9749], 4)],
                             "cohens_dz": round(statistics.fmean(d) / sd, 3) if sd else None,
                             "wins_ties_losses": [sum(x > 0 for x in d), sum(x == 0 for x in d), sum(x < 0 for x in d)]}
    return res


def runtime_probe():
    deps = {m: importlib.util.find_spec(m) is not None for m in ("onnxruntime", "tokenizers", "sentence_transformers",
                                                                  "torch", "numpy")}
    executed = {}
    with tempfile.TemporaryDirectory(prefix="gowell-probe-", ignore_cleanup_errors=True) as tmp:
        shutil.copy2(rb.KB, Path(tmp) / "medical_knowledge.db")
        kr.register_dense_encoder(None)
        for m in rb.METHODS:
            tool = kbt.create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=Path(tmp)),
                                                                          kb_retrieval=m))
            o = asyncio.run(tool.ainvoke({"category": "treatment", "query": "knee replacement"}))
            executed[m] = {"effective_strategy": o.retrieval_strategy, "note": o.retrieval_note}
    return {"python_env": "project .venv (application runtime)", "dependencies_importable": deps,
            "registered_encoder_at_runtime": kr.dense_encoder() is not None,
            "default_strategy_when_unset": kr.strategy_from_env({}), "tool_executes": executed}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    probe = runtime_probe()                                  # BEFORE any encoder is registered
    queries = json.loads(rb.DATASET.read_text(encoding="utf-8"))["queries"]
    original = rb.RES
    with tempfile.TemporaryDirectory(prefix="gowell-rkb-final-", ignore_cleanup_errors=True) as tmp:
        shutil.copy2(rb.KB, Path(tmp) / "medical_knowledge.db")
        rb.RES = OUT
        rb.export(Path(tmp), queries)
        if sha(OUT / "rkb_texts.json") != sha(original / "rkb_texts.json"):
            raise SystemExit("ranked texts changed: precomputed vectors would not apply")
        shutil.copy2(original / "rkb_vectors.npz", OUT / "rkb_vectors.npz")
        rb.run(Path(tmp), queries)
        rb.RES = original
    post_path = Path(sorted(glob.glob(str(OUT / "rkb-pq-*.json")))[-1])
    post = json.loads(post_path.read_text(encoding="utf-8"))
    closure = Path(sorted(glob.glob(str(rb.RES.parents[1] / "closure_20261202" / "results" / "rkb-pq-*.json")))[-1])
    prev = json.loads(closure.read_text(encoding="utf-8"))
    same = all(a[m]["ids"] == b[m]["ids"] for a, b in zip(prev["per_query"], post["per_query"]) for m in rb.METHODS)
    summary = {"run": post_path.name, "run_sha256": sha(post_path), "dataset_sha256": sha(rb.DATASET),
               "kb_sha256": sha(rb.KB), "rankings_identical_to_closure_run": same, "closure_run": closure.name,
               "primary_endpoint": post["primary_endpoint"], "held_out_answerable": post["held_out_answerable"],
               "all_answerable": post["all_answerable"],
               "abstention": post["abstention (UNANSWERABLE + OUT_OF_SCOPE_CLINICAL)"],
               "tool_latency_ms": post[next(k for k in post if k.startswith("tool_latency_ms"))],
               "error_counts": error_counts(post, kb_meta()), "effect_sizes_held_out": effect_sizes(post),
               "runtime_probe": probe,
               "evidence_class": "OFFLINE_BENCHMARK (real tool code path; dense = precomputed vectors)"}
    (OUT / "final_rag_summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("rankings_identical_to_closure_run", "error_counts",
                                              "effect_sizes_held_out", "runtime_probe")}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
