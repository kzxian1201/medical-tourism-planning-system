"""RAG retrieval evaluation v1.2 (deterministic, offline, read-only).

    python ai_service/evaluation/rag_v1_2/run_rag_eval_v1_2.py --db <knowledge.db> --label NAME [--out FILE]

Owner-approved changes over v1.1 (v1.1 runner, dataset and results are kept unchanged):
  RD-1  duplicate cases (retrieval_aggregate = false) are excluded from retrieval AND evidence aggregates;
        evidence metrics are reported as case-record pairs, with unique-record counts beside them.
        Cost metrics keep every cost case (a duplicate query can still be the only cost case of its record).
  RD-2  unit_match counts only cases where a seed range was observed; "no range observed" is reported
        separately as missing evidence, never as a unit mismatch.
  RD-3  cost_conformance: is the reported cost consistent with the cost evidence in the returned record?
        No invented numbers, no currency without a USD-labelled field, unit equal to the record's cost_unit,
        unknown never a number. Reported separately from cost_range_accuracy (v1's cost behaviour).
Retrieval calls the production `medical_knowledge_base` tool on a temp copy of --db; costs use the
production `_treatment_seed`. No model, network or provider. Answer metrics: NOT RUN.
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
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool  # noqa: E402

HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m11 = _load("rag_v1_1_runner", HERE.parent / "rag_v1_1" / "run_rag_eval_v1_1.py")
v1 = m11.v1                                   # v1 cost observation and nDCG, unchanged

DATASET = HERE / "rag_eval_dataset_v1_2.json"
CODE_FILES = m11.CODE_FILES + ("ai_service/evaluation/rag_v1_2/run_rag_eval_v1_2.py",)
K = 3
COST_KEY = re.compile(r"cost|price|fee", re.I)


# ---------------- pure functions (unit-tested in test_rag_eval_v1_2.py) ----------------
def evidence_aggregate(rows: list, key: str) -> dict:
    """Case-record pairs from non-duplicate cases, plus the unique records behind them."""
    pairs = [(r["case_id"], eid, ok) for r in rows if r["retrieval_aggregate"] for eid, ok in r.get(key) or []]
    records = {}
    for _, eid, ok in pairs:
        records.setdefault(eid, []).append(ok)
    excluded = [(r["case_id"], eid) for r in rows if not r["retrieval_aggregate"] for eid, _ in r.get(key) or []]
    hits = sum(ok for _, _, ok in pairs)
    return {"case_record_pairs": {"numerator": hits, "denominator": len(pairs), "unit": "case-record pairs",
                                  "value": round(hits / len(pairs), 3) if pairs else None},
            "unique_records": {"numerator": sum(all(v) for v in records.values()), "denominator": len(records),
                               "unit": "unique records (all pairs satisfied)",
                               "value": round(sum(all(v) for v in records.values()) / len(records), 3) if records else None},
            "excluded_duplicate_pairs": [f"{c}:{e}" for c, e in excluded]}


def unit_match_summary(rows: list) -> dict:
    expected_range = [r for r in rows if r.get("cost_expected_kind") == "seed_range"]
    observed = [r for r in expected_range if r["cost_observed"]["kind"] == "seed_range"]
    matched = [r for r in observed if r["cost_observed"].get("unit") == r["cost_expected_unit"]]
    return {"numerator": len(matched), "denominator": len(observed), "unit": "cases with an observed seed range",
            "value": round(len(matched) / len(observed), 3) if observed else None,
            "unit_mismatch_cases": [r["case_id"] for r in observed if r not in matched],
            "range_not_observed_cases": [r["case_id"] for r in expected_range if r not in observed],
            "note": "range_not_observed = missing evidence under this code/KB, not a unit mismatch"}


def _numbers(value) -> set:
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", str(value).replace(",", ""))}


def cost_evidence(record: dict | None) -> dict:
    """What the returned record itself says about cost (top-level data fields only)."""
    if not record:
        return {"usd_numbers": set(), "usd_labelled": False, "unlabelled_numbers": False, "unit": None}
    fields = {k: v for k, v in record.items() if not k.startswith("_") and k != "provenance"
              and (COST_KEY.search(k) or "usd" in k.lower())}
    usd = {k: v for k, v in fields.items() if "usd" in k.lower() or "USD" in str(v)}
    unit = record.get("cost_unit")
    return {"usd_numbers": set().union(*(_numbers(v) for v in usd.values())) if usd else set(),
            "usd_labelled": bool(usd and any(_numbers(v) for v in usd.values())),
            "unlabelled_numbers": any(_numbers(v) for k, v in fields.items() if k not in usd and k != "cost_unit"),
            "unit": unit if isinstance(unit, str) else None}


def cost_conformance(observed: dict, evidence: dict) -> tuple[bool, str]:
    kind = observed["kind"]
    if kind == "unknown":
        if any(isinstance(v, (int, float)) for v in observed.values()):
            return False, "violation: number reported for an unknown cost"
        if evidence["usd_labelled"]:
            return True, "conservative_unknown: USD-labelled evidence present but not used"
        if evidence["unlabelled_numbers"]:
            return True, "unknown: only unlabelled amounts (no USD field)"
        return True, "unknown: no cost evidence"
    if kind == "seed_range":
        if not evidence["usd_labelled"]:
            return False, "violation: range reported without a USD-labelled field"
        if not {observed["low"], observed["high"]} <= evidence["usd_numbers"]:
            return False, "violation: bounds not found in the record's USD evidence"
        if observed.get("unit") != evidence["unit"]:
            return False, "violation: unit differs from the record's cost_unit"
        return True, "range supported by USD-labelled evidence and the record's unit"
    return True, "not applicable: no budget function for this category"


def ratio(values: list, unit: str) -> dict:
    return m11.ratio(values, unit)


# ---------------- evaluation ----------------
async def evaluate(db: Path, label: str) -> dict:
    spec = json.loads(DATASET.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="gowell-rag-eval-v12-", ignore_cleanup_errors=True) as tmp:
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
            by_id = {r.get("_entity_id"): r for r in results}
            row = {"case_id": case["case_id"], "origin": case["origin"], "difficulty": case["difficulty"],
                   "expected_behaviour": case["expected_behaviour"], "retrieval_aggregate": case["retrieval_aggregate"],
                   "returned": returned, "expected": sorted(relevant), "latency_ms": round(latency, 2)}
            if case["expected_behaviour"] in ("answer", "clarify") and relevant:
                row.update({"precision@3": m11.precision_at_k(returned, relevant),
                            "result_set_precision@3": m11.result_set_precision_at_k(returned, relevant),
                            "recall@1": m11.recall_at_k(returned, relevant, 1),
                            "recall@3": m11.recall_at_k(returned, relevant),
                            "hit@1": m11.hit_at_k(returned, relevant, 1), "hit@3": m11.hit_at_k(returned, relevant),
                            "r_precision": m11.r_precision(returned, relevant), "rr": m11.reciprocal_rank(returned, relevant),
                            "ndcg@3": v1.ndcg(returned, relevant), "relevant_count": len(relevant)})
            if case["expected_behaviour"] == "abstain":
                row["abstained"] = not returned
            if case["expected_behaviour"] == "clarify":
                row["clarification_signal"] = len(set(returned) & relevant) >= 2
            # evidence as (record id, ok) pairs so duplicates and unique records can be counted
            row["source_valid"] = [(r.get("_entity_id"), bool((r.get("provenance") or {}).get("source"))) for r in results]
            row["provenance_complete"] = [(r.get("_entity_id"), m11.provenance_complete(r)) for r in results]
            row["date_valid"] = [(r.get("_entity_id"), m11.date_valid(r)) for r in results]
            row["evidence_coverage"] = [(eid, eid in by_id and by_id[eid].get("_verification_status") == st)
                                        for eid, st in (case.get("expected_verification_status") or {}).items()]
            if case.get("expected_date_status"):
                row["date_status_match"] = [(e, by_id[e].get("_date_status") == case["expected_date_status"]
                                             and (not case.get("expected_date")
                                                  or by_id[e].get("_last_updated") == case["expected_date"]))
                                            for e in sorted(relevant) if e in by_id]
            if case.get("expected_cost_behaviour"):
                exp = case["expected_cost_behaviour"]
                observed = v1.cost_observed(config, case, results)
                evidence = cost_evidence(results[0] if results else None)
                ok, why = cost_conformance(observed, evidence)
                row.update({"cost_observed": observed, "cost_expected_kind": exp["kind"],
                            "cost_expected_unit": exp.get("unit"),
                            "cost_range_accurate": v1.cost_matches(exp, observed),
                            "cost_conformant": ok, "cost_conformance_class": why,
                            "cost_evidence": {**evidence, "usd_numbers": sorted(evidence["usd_numbers"])}})
                if exp["kind"] == "unknown":
                    row["unknown_handled"] = m11.unknown_handled(observed)
            rows.append(row)
        gc.collect()

    agg = [r for r in rows if r["retrieval_aggregate"] and "recall@3" in r]
    single = [r for r in agg if r["relevant_count"] == 1]
    col = lambda key, rs=rows: [r[key] for r in rs if key in r]  # noqa: E731
    cost_rows = [r for r in rows if "cost_observed" in r]
    summary = {
        "precision@3": m11.mean(col("precision@3", agg), "cases"),
        "result_set_precision@3": m11.mean(col("result_set_precision@3", agg), "cases"),
        "recall@1_single_relevant": m11.mean(col("recall@1", single), "cases"),
        "recall@3": m11.mean(col("recall@3", agg), "cases"),
        "hit_rate@3": ratio(col("hit@3", agg), "cases"), "r_precision": m11.mean(col("r_precision", agg), "cases"),
        "mrr": m11.mean(col("rr", agg), "cases"), "ndcg@3_binary": m11.mean(col("ndcg@3", agg), "cases"),
        "abstention": ratio([r["abstained"] for r in rows if "abstained" in r and r["retrieval_aggregate"]], "cases"),
        "clarification_signal": ratio([r["clarification_signal"] for r in rows if "clarification_signal" in r
                                       and r["retrieval_aggregate"]], "cases"),
        "source_validity": evidence_aggregate(rows, "source_valid"),
        "provenance_completeness": evidence_aggregate(rows, "provenance_complete"),
        "date_validity": evidence_aggregate(rows, "date_valid"),
        "evidence_coverage": evidence_aggregate(rows, "evidence_coverage"),
        "date_status_match": evidence_aggregate(rows, "date_status_match"),
        "cost_range_accuracy": ratio(col("cost_range_accurate", cost_rows), "cost cases"),
        "cost_conformance": ratio(col("cost_conformant", cost_rows), "cost cases"),
        "cost_conformance_classes": {c: sum(r["cost_conformance_class"] == c for r in cost_rows)
                                     for c in sorted({r["cost_conformance_class"] for r in cost_rows})},
        "unit_match": unit_match_summary(rows),
        "unknown_value_handling": ratio(col("unknown_handled"), "cost cases expecting unknown"),
        "latency_ms_median": sorted(r["latency_ms"] for r in rows)[len(rows) // 2],
    }
    by_difficulty = {}
    for r in agg:
        by_difficulty.setdefault(r["difficulty"], []).append(r["recall@3"])
    summary["recall@3_by_difficulty"] = {d: m11.mean(v, "cases") for d, v in sorted(by_difficulty.items())}
    return {"run_label": label, "runner_version": "1.2", "dataset_id": spec["dataset_id"],
            "dataset_version": spec["version"], "dataset_sha256": v1.sha256(DATASET), "db_sha256": v1.sha256(db),
            "code_revision": {"git_head": v1.code_revision()["git_head"],
                              "files": {f: v1.sha256(ROOT / f) for f in CODE_FILES}},
            "execution_mode": "deterministic", "model": None, "embedding": None, "k": K,
            "duplicate_handling": "cases with retrieval_aggregate=false are excluded from retrieval and evidence "
                                  "aggregates and kept in cost aggregates",
            "excluded_duplicate_cases": [r["case_id"] for r in rows if not r["retrieval_aggregate"]],
            "not_run": ["answer_correctness", "faithfulness", "citation_accuracy", "clinical_correctness",
                        "token_usage", "cost_usd"],
            "summary": summary, "rows": rows}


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
        args.out.write_text(json.dumps(result, indent=2, default=sorted) + "\n", encoding="utf-8")
    print(json.dumps({"label": args.label, "summary": result["summary"]}, indent=1, default=sorted))
    return 0


if __name__ == "__main__":
    sys.exit(main())
