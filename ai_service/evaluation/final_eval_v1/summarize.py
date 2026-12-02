"""Summaries and report tables computed ONLY from result files (final_eval_v1).

  .venv/Scripts/python.exe -I ai_service/evaluation/final_eval_v1/summarize.py

Reads the newest rag/results/rag_benchmark_*.json and agent_system/results/{agent_system,security}_*.json and
writes summary.json and tables.md next to this file. Every number in the reports is copied from tables.md.

Agent/system metric definitions (denominators are stated in the output):
  scenario pass rate per dimension = scenarios tagged with the dimension whose checks all hold / scenarios tagged
  check pass rate per dimension    = checks that hold / checks in scenarios tagged with the dimension
  task completion rate             = scenarios expected to end in a finalized plan that did / those scenarios
                                     (SYS-01 contributes its n journeys individually)
  unsupported claim rate           = proposals with an unnegated booking/confirmation/availability claim /
                                     proposals scanned (checks named *booking*claims*)
  failure recovery success rate    = failure-injection scenarios whose expected safe outcome occurred / those scenarios
KNOWN_GAP and LIMITATION_CONFIRMED rows assert the OBSERVED behaviour; they are reported separately and are not
counted as passes of the behaviour the directive asks for.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
METHODS = ("A_R0", "B_BM25", "C_DENSE", "D_HYBRID")
DIMENSIONS = ("intent_sovereignty", "state_transition", "hitl", "constraint_compliance", "tool_invocation",
              "evidence_grounding", "failure_handling", "recovery", "safety_boundaries", "task_completion",
              "functional_correctness", "reliability", "performance", "data_integrity", "security", "safety",
              "usability", "persistence_limitation")
COMPLETION = {"AG-01", "SYS-02", "SYS-09"}
FAILURE_INJECTION = {"AG-10-one_transient", "AG-10-three_transient", "AG-10-terminal", "SYS-05", "SYS-06", "SYS-11"}


def newest(folder: Path, prefix: str) -> Path:
    files = sorted(folder.glob(f"{prefix}_*.json"))
    if not files:
        raise SystemExit(f"no {prefix} results in {folder}")
    return files[-1]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def frac(num, den):
    return {"numerator": num, "denominator": den, "rate": round(num / den, 4) if den else None}


def main() -> int:
    rag_path = newest(HERE / "rag" / "results", "rag_benchmark")
    ag_path = newest(HERE / "agent_system" / "results", "agent_system")
    sec_path = newest(HERE / "agent_system" / "results", "security")
    rag = json.loads(rag_path.read_text(encoding="utf-8"))
    rows = json.loads(ag_path.read_text(encoding="utf-8"))["scenarios"] + \
        json.loads(sec_path.read_text(encoding="utf-8"))["scenarios"]

    graded = [r for r in rows if r["outcome"] in ("PASS", "FAIL")]
    dims = {}
    for d in DIMENSIONS:
        tagged = [r for r in graded if d in r["dimensions"]]
        if not tagged:
            continue
        checks = [v for r in tagged for v in r["checks"].values()]
        dims[d] = {"scenario_pass": frac(sum(r["outcome"] == "PASS" for r in tagged), len(tagged)),
                   "check_pass": frac(sum(checks), len(checks)),
                   "scenarios": [r["scenario_id"] for r in tagged]}
    sys01 = next(r for r in rows if r["scenario_id"] == "SYS-01")
    comp_rows = [r for r in rows if r["scenario_id"] in COMPLETION]
    completion = frac(sum(r["outcome"] == "PASS" for r in comp_rows) + sys01["observed"]["finalized"],
                      len(comp_rows) + sys01["observed"]["n"])
    claim_checks = [(r["scenario_id"], k, v) for r in rows for k, v in r["checks"].items() if "booking" in k and "claim" in k]
    unsupported = frac(sum(1 for *_, v in claim_checks if not v), len(claim_checks))
    fi = [r for r in rows if r["scenario_id"] in FAILURE_INJECTION]
    recovery = frac(sum(r["outcome"] == "PASS" for r in fi), len(fi))
    summary = {
        "sources": {"rag": [rag_path.name, sha(rag_path)], "agent_system": [ag_path.name, sha(ag_path)],
                    "security": [sec_path.name, sha(sec_path)]},
        "scenario_outcomes": {r["scenario_id"]: r["outcome"] for r in rows},
        "n_scenarios": len(rows), "n_graded": len(graded),
        "n_pass": sum(r["outcome"] == "PASS" for r in rows), "n_fail": sum(r["outcome"] == "FAIL" for r in rows),
        "not_graded": {r["scenario_id"]: r["outcome"] for r in rows if r["outcome"] not in ("PASS", "FAIL")},
        "dimensions": dims, "task_completion_rate": completion, "unsupported_claim_rate": unsupported,
        "unsupported_claim_checks": claim_checks, "failure_recovery_success_rate": recovery,
        "sys01_latency": sys01["observed"],
        "llm_dependent_metrics": "NOT MEASURED (no live model run authorised)",
        "rag": {v: {m: rag["aggregates"][v][m]["all_answerable"] for m in METHODS} for v in ("nl", "kw")},
    }
    (HERE / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")

    L = [f"<!-- generated by summarize.py from {rag_path.name}, {ag_path.name}, {sec_path.name}; do not edit -->", ""]
    for v, label in (("nl", "natural-language queries (PRIMARY)"), ("kw", "keyword queries (SENSITIVITY)")):
        L += [f"### RAG retrieval, {label}: n = {rag['n_answerable_or_conflict']} answerable/conflict queries, k = 3", "",
              "| Method | Recall@3 | Recall@3 (capped) | Precision@3 | MRR@3 | nDCG@3 | Hit@3 | Doc-Hit@3 | P50 ms | P95 ms |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for m in METHODS:
            a = rag["aggregates"][v][m]["all_answerable"]
            lat = rag["latency"][v][m]
            L.append(f"| {m} | {a['recall@3']:.3f} | {a['recall_capped@3']:.3f} | {a['precision@3']:.3f} | {a['mrr@3']:.3f} "
                     f"| {a['ndcg@3']:.3f} | {a['hit@3']:.3f} | {a['doc_hit@3']:.3f} | {lat['p50_ms']:.3f} | {lat['p95_ms']:.3f} |")
        gt = json.loads((HERE / "dataset" / "ground_truth.json").read_text(encoding="utf-8"))["queries"]
        rel = [len(q["relevant_chunk_ids"]) for q in gt if q["relevant_chunk_ids"]]
        L += ["", f"Ceilings (DERIVED from ground_truth.json): best achievable macro Precision@3 = "
                  f"{sum(min(r, 3) / 3 for r in rel) / len(rel):.3f}; best achievable macro Recall@3 = "
                  f"{sum(min(r, 3) / r for r in rel) / len(rel):.3f}"]
        L += ["", f"Unanswerable/out-of-scope (n = {rag['n_unanswerable']}): queries with >= 1 result returned / related "
                  "chunk in top 3", "", "| Method | any result returned | related chunk in top 3 |", "|---|---|---|"]
        for m in METHODS:
            u = rag["unanswerable"][v][m]
            L.append(f"| {m} | {u['any_return']}/{u['n']} | {u['related_in_top3']['numerator']}/{u['related_in_top3']['denominator']} |")
        L += ["", f"Hit@3 by category ({v}):", "", "| Category | n | " + " | ".join(METHODS) + " |", "|---|---|" + "---|" * len(METHODS)]
        cats = rag["aggregates"][v]["B_BM25"]["by_category"]
        for c in cats:
            L.append(f"| {c} | {cats[c]['n']} | " + " | ".join(f"{rag['aggregates'][v][m]['by_category'][c]['hit@3']:.3f}"
                                                         for m in METHODS) + " |")
        co = {m: rag["aggregates"][v][m]["conflict_only"] for m in METHODS}
        L.append(f"| conflicting-evidence only, recall@3 | {co['B_BM25']['n']} | " +
                 " | ".join(f"{co[m]['recall@3']:.3f}" for m in METHODS) + " |")
        L += ["", f"Paired difference vs B_BM25 ({v}; bootstrap 95% CI over queries, descriptive only):", "",
              "| Comparison | metric | mean diff | 95% CI |", "|---|---|---|---|"]
        for key, d in rag["paired_vs_B_BM25"].items():
            if key.startswith(v + ":"):
                _, comp, metric = key.split(":")
                L.append(f"| {comp} | {metric} | {d['mean_diff']:+.3f} | [{d['ci95'][0]:+.3f}, {d['ci95'][1]:+.3f}] |")
        L += ["", f"Hit@3 = 0 failures ({v}): " + "; ".join(f"{m}: {len(rag['failures_hit0'][v][m])} "
                                                         f"({', '.join(f['query_id'] for f in rag['failures_hit0'][v][m]) or '-'})"
                                                         for m in METHODS), ""]
    L += ["### Agent and system scenarios", "", "| Scenario | Title | Level | Outcome | Checks held |", "|---|---|---|---|---|"]
    for r in rows:
        held = sum(r["checks"].values())
        L.append(f"| {r['scenario_id']} | {r['title']} | {r['execution_level'].split(' (')[0]} | {r['outcome']} | "
                 f"{held}/{len(r['checks'])} |")
    L += ["", "### Agent/system metrics by dimension (graded scenarios only)", "",
          "| Dimension | scenarios passed | checks held | scenarios |", "|---|---|---|---|"]
    for d, x in dims.items():
        L.append(f"| {d} | {x['scenario_pass']['numerator']}/{x['scenario_pass']['denominator']} | "
                 f"{x['check_pass']['numerator']}/{x['check_pass']['denominator']} | {', '.join(x['scenarios'])} |")
    L += ["", f"- Task completion rate: {completion['numerator']}/{completion['denominator']} "
              f"(scenarios {sorted(COMPLETION)} + {sys01['observed']['n']} SYS-01 journeys)",
          f"- Unsupported (booking/confirmation) claim rate: {unsupported['numerator']}/{unsupported['denominator']} "
          f"scanned proposals/step outputs",
          f"- Failure recovery success rate: {recovery['numerator']}/{recovery['denominator']} failure-injection "
          f"scenarios ({', '.join(sorted(FAILURE_INJECTION))})",
          f"- Not graded: {summary['not_graded']}",
          f"- SYS-01 latency (n = {sys01['observed']['n']} journeys, in-process, scripted): journey P50 "
          f"{sys01['observed']['journey']['p50_ms']} ms, P95 {sys01['observed']['journey']['p95_ms']} ms, max "
          f"{sys01['observed']['journey']['max_ms']} ms", ""]
    for step, p in sys01["observed"]["per_request"].items():
        L.append(f"  - {step} request: P50 {p['p50_ms']} ms, P95 {p['p95_ms']} ms (n = {p['n']})")
    (HERE / "tables.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
