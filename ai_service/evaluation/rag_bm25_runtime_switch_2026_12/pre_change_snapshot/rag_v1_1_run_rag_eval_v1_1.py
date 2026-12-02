"""RAG retrieval evaluation v1.1 (deterministic, offline, read-only; corrected metric definitions).

    python ai_service/evaluation/rag_v1_1/run_rag_eval_v1_1.py --db <knowledge.db> --label NAME [--out FILE]

Differences from v1 (v1 runner and results are kept unchanged):
  * precision@3 is strict: hits in the top 3 / 3. v1's figure (hits / results returned) is kept under the
    explicit name result_set_precision@3.
  * adds hit_rate@k, recall@1 restricted to single-relevant cases, and R-precision.
  * every aggregate states its unit (cases or records) and its numerator and denominator.
  * evidence metrics: source validity, provenance completeness, date validity, evidence coverage,
    cost evidence completeness, unit match, unknown-value handling.
  * duplicate cases (retrieval_aggregate = false) are excluded from retrieval aggregates.
Retrieval calls the production `medical_knowledge_base` tool on a temporary copy of --db; cost cases use
the production E-2 `_treatment_seed`. No model, network or provider. Answer metrics: NOT RUN.
"""
from __future__ import annotations

import argparse
import asyncio
import gc
import importlib.util
import json
import re
import shutil
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_service.src.agentic.tools.medical_knowledge_base_tool import (  # noqa: E402
    VERIFICATION_STATUSES, create_medical_knowledge_base_tool)

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("rag_v1_runner", HERE.parent / "rag_v1" / "run_rag_eval.py")
v1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v1)  # reuse v1's cost observation and nDCG so both versions measure the same thing

DATASET = HERE / "rag_eval_dataset_v1_1.json"
CODE_FILES = v1.CODE_FILES + ("ai_service/evaluation/rag_v1_1/run_rag_eval_v1_1.py",)
K = 3
DATE_STATUSES = frozenset({"recorded_unverified", "unknown"})


# ---- metric functions (pure; unit-tested in test_rag_eval_v1_1_metrics.py) ----
def precision_at_k(returned: list, relevant: set, k: int = K) -> float:
    return len(set(returned[:k]) & relevant) / k


def result_set_precision_at_k(returned: list, relevant: set, k: int = K) -> float | None:
    top = returned[:k]
    return len(set(top) & relevant) / len(top) if top else None


def recall_at_k(returned: list, relevant: set, k: int = K) -> float:
    return len(set(returned[:k]) & relevant) / len(relevant)


def hit_at_k(returned: list, relevant: set, k: int = K) -> bool:
    return bool(set(returned[:k]) & relevant)


def r_precision(returned: list, relevant: set) -> float:
    r = len(relevant)
    return len(set(returned[:r]) & relevant) / r


def reciprocal_rank(returned: list, relevant: set) -> float:
    rank = next((i + 1 for i, x in enumerate(returned) if x in relevant), None)
    return 1 / rank if rank else 0.0


def date_valid(record: dict) -> bool:
    status, stamp = record.get("_date_status"), record.get("_last_updated")
    if status not in DATE_STATUSES:
        return False
    if status == "unknown":
        return stamp in (None, "")
    try:
        date.fromisoformat(str(stamp)[:10])
        return True
    except ValueError:
        return False


def provenance_complete(record: dict) -> bool:
    prov = record.get("provenance") if isinstance(record.get("provenance"), dict) else {}
    return (record.get("_verification_status") in VERIFICATION_STATUSES and record.get("_date_status") is not None
            and bool(prov.get("source")))


def cost_evidence_complete(observed: dict) -> bool:
    if observed["kind"] == "seed_range":
        return all(observed.get(f) is not None for f in ("currency", "low", "high", "unit"))
    return observed["kind"] == "unknown"


def unknown_handled(observed: dict) -> bool:
    """Unknown cost stays unknown: no number, and never zero."""
    return observed["kind"] == "unknown" and not any(isinstance(v, (int, float)) for v in observed.values())


def ratio(values: list, unit: str) -> dict:
    hits = sum(bool(v) for v in values)
    return {"numerator": hits, "denominator": len(values), "unit": unit,
            "value": round(hits / len(values), 3) if values else None}


def mean(values: list, unit: str) -> dict:
    vals = [v for v in values if v is not None]
    return {"value": round(sum(vals) / len(vals), 3) if vals else None, "sum": round(sum(vals), 3),
            "denominator": len(vals), "unit": unit}


async def evaluate(db: Path, label: str) -> dict:
    spec = json.loads(DATASET.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="gowell-rag-eval-v11-", ignore_cleanup_errors=True) as tmp:
        shutil.copyfile(db, Path(tmp) / "medical_knowledge.db")
        config = SimpleNamespace(storage=SimpleNamespace(db_dir=Path(tmp)))
        tool = create_medical_knowledge_base_tool(config)
        rows = []
        for case in spec["cases"]:
            started = time.perf_counter()
            out = await tool.ainvoke({"category": case["category"], "query": case["query"]})
            latency = (time.perf_counter() - started) * 1000
            results = out.results
            returned = [r.get("_entity_id") for r in results]
            relevant = set(case["expected_relevant_ids"])
            row = {"case_id": case["case_id"], "origin": case["origin"], "difficulty": case["difficulty"],
                   "expected_behaviour": case["expected_behaviour"], "retrieval_aggregate": case["retrieval_aggregate"],
                   "returned": returned, "expected": sorted(relevant), "latency_ms": round(latency, 2)}
            if case["expected_behaviour"] in ("answer", "clarify") and relevant:
                row.update({"precision@3": precision_at_k(returned, relevant),
                            "result_set_precision@3": result_set_precision_at_k(returned, relevant),
                            "recall@1": recall_at_k(returned, relevant, 1), "recall@3": recall_at_k(returned, relevant),
                            "hit@1": hit_at_k(returned, relevant, 1), "hit@3": hit_at_k(returned, relevant),
                            "r_precision": r_precision(returned, relevant), "rr": reciprocal_rank(returned, relevant),
                            "ndcg@3": v1.ndcg(returned, relevant), "relevant_count": len(relevant)})
            if case["expected_behaviour"] == "abstain":
                row["abstained"] = not returned
            if case["expected_behaviour"] == "clarify":
                row["clarification_signal"] = len(set(returned) & relevant) >= 2
            row["source_valid"] = [bool((r.get("provenance") or {}).get("source")) for r in results]
            row["provenance_complete"] = [provenance_complete(r) for r in results]
            row["date_valid"] = [date_valid(r) for r in results]
            expected_status = case.get("expected_verification_status") or {}
            by_id = {r.get("_entity_id"): r for r in results}
            # coverage: every record with an expected status must be returned AND carry that status
            row["evidence_coverage"] = [eid in by_id and by_id[eid].get("_verification_status") == st
                                        for eid, st in expected_status.items()]
            if case.get("expected_date_status"):
                row["date_status_match"] = [by_id[e].get("_date_status") == case["expected_date_status"]
                                            and (not case.get("expected_date")
                                                 or by_id[e].get("_last_updated") == case["expected_date"])
                                            for e in relevant if e in by_id]
            if case.get("expected_cost_behaviour"):
                observed = v1.cost_observed(config, case, results)
                exp = case["expected_cost_behaviour"]
                row["cost_observed"] = observed
                row["cost_ok"] = v1.cost_matches(exp, observed)
                row["cost_evidence_complete"] = cost_evidence_complete(observed)
                if exp["kind"] == "seed_range":
                    row["unit_match"] = observed["kind"] == "seed_range" and observed.get("unit") == exp["unit"]
                if exp["kind"] == "unknown":
                    row["unknown_handled"] = unknown_handled(observed)
            rows.append(row)
        gc.collect()

    agg = [r for r in rows if r["retrieval_aggregate"] and "recall@3" in r]
    single = [r for r in agg if r["relevant_count"] == 1]
    flat = lambda key, rs=rows: [v for r in rs for v in (r.get(key) or [])]  # noqa: E731
    col = lambda key, rs=rows: [r[key] for r in rs if key in r]  # noqa: E731
    summary = {
        "precision@3": mean(col("precision@3", agg), "cases"),
        "result_set_precision@3": mean(col("result_set_precision@3", agg), "cases"),
        "recall@1_single_relevant": mean(col("recall@1", single), "cases"),
        "recall@3": mean(col("recall@3", agg), "cases"),
        "hit_rate@1": ratio(col("hit@1", agg), "cases"), "hit_rate@3": ratio(col("hit@3", agg), "cases"),
        "r_precision": mean(col("r_precision", agg), "cases"), "mrr": mean(col("rr", agg), "cases"),
        "ndcg@3_binary": mean(col("ndcg@3", agg), "cases"),
        "abstention": ratio(col("abstained"), "cases"),
        "clarification_signal": ratio(col("clarification_signal"), "cases"),
        "source_validity": ratio(flat("source_valid"), "returned records"),
        "provenance_completeness": ratio(flat("provenance_complete"), "returned records"),
        "date_validity": ratio(flat("date_valid"), "returned records"),
        "evidence_coverage": ratio(flat("evidence_coverage"), "expected records"),
        "date_status_match": ratio(flat("date_status_match"), "returned relevant records"),
        "cost_behaviour": ratio(col("cost_ok"), "cases"),
        "cost_evidence_completeness": ratio(col("cost_evidence_complete"), "cases"),
        "unit_match": ratio(col("unit_match"), "cases"),
        "unknown_value_handling": ratio(col("unknown_handled"), "cases"),
        "latency_ms_median": sorted(r["latency_ms"] for r in rows)[len(rows) // 2],
    }
    by_difficulty = {}
    for r in agg:
        by_difficulty.setdefault(r["difficulty"], []).append(r["recall@3"])
    summary["recall@3_by_difficulty"] = {d: mean(v, "cases") for d, v in sorted(by_difficulty.items())}
    v1_rows = [r for r in agg if r["origin"] == "rag_eval_dataset_v1"]
    summary["v1_subset_recall@3"] = mean(col("recall@3", v1_rows), "cases")
    return {"run_label": label, "dataset_id": spec["dataset_id"], "dataset_version": spec["version"],
            "dataset_sha256": v1.sha256(DATASET), "db_sha256": v1.sha256(db),
            "code_revision": {"git_head": v1.code_revision()["git_head"],
                              "files": {f: v1.sha256(ROOT / f) for f in CODE_FILES}},
            "execution_mode": "deterministic", "model": None, "embedding": None, "k": K,
            "excluded_from_retrieval_aggregates": [r["case_id"] for r in rows if not r["retrieval_aggregate"]],
            "not_run": ["answer_correctness", "faithfulness", "citation_accuracy", "clinical_correctness",
                        "token_usage", "cost_usd"],
            "summary": summary,
            "failed_cases": [r["case_id"] for r in rows if r.get("recall@3", 1) < 1 or r.get("abstained") is False
                             or r.get("cost_ok") is False or not all(r.get("evidence_coverage") or [True])
                             or not all(r.get("date_status_match") or [True])],
            "rows": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--label", default="run")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out is not None and args.out.exists():
        raise SystemExit(f"{args.out} exists; results are never overwritten")
    result = asyncio.run(evaluate(args.db, args.label))
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    s = result["summary"]
    print(json.dumps({"label": args.label, "dataset_sha256": result["dataset_sha256"][:16],
                      "db_sha256": result["db_sha256"][:16], "summary": s, "failed_cases": result["failed_cases"]},
                     indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
