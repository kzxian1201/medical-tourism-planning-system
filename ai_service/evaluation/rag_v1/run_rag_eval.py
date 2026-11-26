"""RAG retrieval evaluation v1 (deterministic, offline, read-only).

Runs rag_eval_dataset_v1.json against the production `medical_knowledge_base` tool on a temporary
copy of a knowledge-base file, and the E-2 treatment seed-range function for cost cases. No model,
network or provider is used. The database given with --db is copied first and never opened for writing.

    python ai_service/evaluation/rag_v1/run_rag_eval.py --db <knowledge.db> [--label NAME] [--out results.json]

Metrics (deterministic; see docs/execution/2026-11-20/RAG_EVALUATION_PROTOCOL.md):
  recall@1, recall@3, precision@3, MRR, nDCG@3   cases whose expected behaviour is answer or clarify
  abstention                                       no-answer cases returning nothing
  clarification_signal                             ambiguous cases returning >= 2 acceptable records
  provenance_accuracy, date_status_accuracy        returned relevant records vs the expected status
  cost_behaviour_accuracy                          cost cases vs the expected seed range or unknown
Answer correctness, faithfulness and citation accuracy need generated answers: NOT RUN here.
"""
from __future__ import annotations

import argparse
import asyncio
import gc
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_service.src.agentic.tools.calculate_budget_tool import _treatment_seed  # noqa: E402
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool  # noqa: E402

HERE = Path(__file__).resolve().parent
DATASET = HERE / "rag_eval_dataset_v1.json"
CODE_FILES = ("ai_service/src/agentic/tools/medical_knowledge_base_tool.py",
              "ai_service/src/agentic/tools/calculate_budget_tool.py",
              "ai_service/evaluation/rag_v1/run_rag_eval.py")
K = 3
PRICE_KEY = re.compile(r"cost|price|fee", re.I)


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_revision() -> dict:
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        head = None
    return {"git_head": head, "files": {f: sha256(ROOT / f) for f in CODE_FILES}}


def ndcg(returned: list, relevant: set, k: int = K) -> float:
    dcg = sum(1 / math.log2(i + 2) for i, x in enumerate(returned[:k]) if x in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), k)))
    return dcg / ideal if ideal else 0.0


def _has_number(value) -> bool:
    return bool(re.search(r"\d", str(value))) if value not in (None, "", "N/A") else False


def cost_observed(config, case, results) -> dict:
    """What the system would report as this case's cost: the E-2 seed range, or unknown."""
    if case["category"] == "treatment":
        names = [r.get("_entity_name") for r in results[:1]] or [case["query"]]
        seed = _treatment_seed(config, names[0])
        if seed is None:
            return {"kind": "unknown"}
        return {"kind": "seed_range", "currency": "USD", "low": seed.low, "high": seed.high, "unit": seed.unit}
    # Other categories have no budget function: any priced field in the record would be a claim.
    priced = any(PRICE_KEY.search(k) and _has_number(v) for r in results[:1] for k, v in r.items()
                 if not k.startswith("_") and k != "provenance")
    return {"kind": "record_price_present" if priced else "unknown"}


def cost_matches(expected: dict, observed: dict) -> bool:
    if expected["kind"] != observed["kind"]:
        return False
    if expected["kind"] == "seed_range":
        return (float(expected["low"]), float(expected["high"]), expected["unit"]) == \
               (observed["low"], observed["high"], observed["unit"])
    return True


async def evaluate(db: Path, label: str) -> dict:
    spec = json.loads(DATASET.read_text(encoding="utf-8"))
    # ignore_cleanup_errors + gc: calculate_budget_tool._treatment_seed leaves its SQLite connection open
    # (known finding M-1); on Windows that file lock would otherwise break temp-folder cleanup.
    with tempfile.TemporaryDirectory(prefix="gowell-rag-eval-", ignore_cleanup_errors=True) as tmp:
        shutil.copyfile(db, Path(tmp) / "medical_knowledge.db")
        config = SimpleNamespace(storage=SimpleNamespace(db_dir=Path(tmp)))
        tool = create_medical_knowledge_base_tool(config)
        rows = []
        for case in spec["cases"]:
            started = time.perf_counter()
            out = await tool.ainvoke({"category": case["category"], "query": case["query"]})
            latency_ms = (time.perf_counter() - started) * 1000
            results = out.results
            returned = [r.get("_entity_id") for r in results]
            relevant = set(case["expected_relevant_ids"])
            row = {"case_id": case["case_id"], "type": case["type"], "returned": returned,
                   "latency_ms": round(latency_ms, 2)}
            if case["expected_behaviour"] in ("answer", "clarify") and relevant:
                rank = next((i + 1 for i, x in enumerate(returned) if x in relevant), None)
                row.update({"recall@1": len(set(returned[:1]) & relevant) / len(relevant),
                            "recall@3": len(set(returned[:K]) & relevant) / len(relevant),
                            "precision@3": (len(set(returned[:K]) & relevant) / len(returned[:K])) if returned else 0.0,
                            "rr": 1 / rank if rank else 0.0, "ndcg@3": ndcg(returned, relevant)})
            if case["expected_behaviour"] == "abstain":
                row["abstained"] = not returned
            if case["expected_behaviour"] == "clarify":
                row["clarification_signal"] = len(set(returned) & relevant) >= 2
            prov, dates = [], []
            for r in results:
                eid = r.get("_entity_id")
                if eid in case["expected_verification_status"]:
                    prov.append(r.get("_verification_status") == case["expected_verification_status"][eid])
                if eid in relevant and case.get("expected_date_status"):
                    ok = r.get("_date_status") == case["expected_date_status"]
                    if case.get("expected_date"):
                        ok = ok and r.get("_last_updated") == case["expected_date"]
                    dates.append(ok)
            row["provenance_ok"], row["date_ok"] = prov, dates
            if case.get("expected_cost_behaviour"):
                observed = cost_observed(config, case, results)
                row["cost_observed"] = observed
                row["cost_ok"] = cost_matches(case["expected_cost_behaviour"], observed)
            rows.append(row)
        gc.collect()

    def mean(key):
        vals = [r[key] for r in rows if key in r]
        return {"value": round(sum(vals) / len(vals), 3) if vals else None, "n": len(vals)}

    def rate(key, flatten=False):
        vals = [v for r in rows for v in (r.get(key) or [])] if flatten else [r[key] for r in rows if key in r]
        return {"hits": sum(bool(v) for v in vals), "total": len(vals)}

    summary = {"recall@1": mean("recall@1"), "recall@3": mean("recall@3"), "precision@3": mean("precision@3"),
               "mrr": mean("rr"), "ndcg@3": mean("ndcg@3"), "abstention": rate("abstained"),
               "clarification_signal": rate("clarification_signal"),
               "provenance_accuracy": rate("provenance_ok", True), "date_status_accuracy": rate("date_ok", True),
               "cost_behaviour_accuracy": rate("cost_ok"),
               "latency_ms_median": sorted(r["latency_ms"] for r in rows)[len(rows) // 2]}
    by_type = {}
    for r in rows:
        by_type.setdefault(r["type"], []).append(r)
    return {"run_label": label, "dataset_id": spec["dataset_id"], "dataset_version": spec["version"],
            "dataset_sha256": sha256(DATASET), "db_sha256": sha256(db), "code_revision": code_revision(),
            "execution_mode": "deterministic", "model": None, "embedding": None, "k": K,
            "not_run": ["answer_correctness", "faithfulness", "citation_accuracy", "token_usage", "cost_usd"],
            "summary": summary,
            "failed_cases": [r["case_id"] for r in rows if r.get("recall@3", 1) < 1 or r.get("abstained") is False
                             or r.get("cost_ok") is False or not all(r["provenance_ok"]) or not all(r["date_ok"])],
            "cases_by_type": {t: len(v) for t, v in by_type.items()}, "rows": rows}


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
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"label": args.label, "summary": result["summary"], "failed_cases": result["failed_cases"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
