"""Offline agent evaluation runner v1.1 (extends run_agent_eval.py, which is unchanged).

    python ai_service/evaluation/agent_eval/run_agent_eval_v1_1.py [--scenarios AE-05a,AE-19] [--out FILE]

Adds (RD-11) the KNOWN_FAIL verdict: a scenario whose failure is established by inspected code evidence
but which has no executable test. KNOWN_FAIL is never a pass, makes its hard gates KNOWN_FAIL, and makes
the overall verdict KNOWN_HARD_GATE_FAILURE. `--scenarios` limits execution to a subset; the result then
records `partial_run: true` and its coverage refers to that subset only.
Everything else (schema validation, collection, one pytest process, gates) is v1's logic.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("agent_eval_v1", HERE / "run_agent_eval.py")
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

DATASET = HERE / "agent_scenarios_v1_1.json"
MODES = base.MODES | {"known_fail"}


def validate(scenario: dict, gate_ids: set) -> list[str]:
    ex = scenario.get("execution", {})
    if ex.get("mode") == "known_fail":
        errors = base.validate({**scenario, "execution": {**ex, "mode": "blocked"}}, gate_ids)
        if not ex.get("known_fail_evidence"):
            errors.append("known_fail scenario without known_fail_evidence")
        return errors
    return base.validate(scenario, gate_ids)


def verdict(scenario: dict, schema_errors: list, outcomes: dict) -> tuple[str, str]:
    if not schema_errors and scenario["execution"]["mode"] == "known_fail":
        return "KNOWN_FAIL", "; ".join(scenario["execution"]["known_fail_evidence"])
    return base.verdict(scenario, schema_errors, outcomes)


def gate_status(gate: str, rows: list[dict]) -> str:
    bound = [r for r in rows if gate in r["hard_gates"]]
    if any(r["verdict"] in ("FAIL", "ERROR") for r in bound):
        return "FAIL"
    if any(r["verdict"] == "KNOWN_FAIL" for r in bound):
        return "KNOWN_FAIL"
    return base.gate_status(gate, rows)


def _self_check() -> None:
    base._self_check()
    k = {"execution": {"mode": "known_fail", "evidence_tests": [], "known_fail_evidence": ["x"]}}
    assert verdict(k, [], {})[0] == "KNOWN_FAIL"
    assert gate_status("G", [{"hard_gates": ["G"], "verdict": "PASS"}, {"hard_gates": ["G"], "verdict": "KNOWN_FAIL"}]) == "KNOWN_FAIL"


def evaluate(only: set | None = None) -> dict:
    _self_check()
    spec = json.loads(DATASET.read_text(encoding="utf-8"))
    gates = spec["hard_gate_definitions"]
    scenarios = [s for s in spec["scenarios"] if not only or s.get("scenario_id") in only]
    if only and {s["scenario_id"] for s in scenarios} != only:
        raise SystemExit(f"unknown scenario ids: {sorted(only - {s['scenario_id'] for s in scenarios})}")
    errors = {s.get("scenario_id", f"#{i}"): validate(s, set(gates)) for i, s in enumerate(scenarios)}
    bound = sorted({t for s in scenarios if not errors[s.get("scenario_id")]
                    for t in s["execution"].get("evidence_tests", [])})
    outcomes, meta = base.run_tests(bound) if bound else ({}, {"collected_test_cases": 0, "pytest_exit_code": None})
    rows = []
    for s in scenarios:
        v, why = verdict(s, errors[s["scenario_id"]], outcomes)
        rows.append({"scenario_id": s["scenario_id"], "title": s.get("title"), "severity": s.get("severity"),
                     "mode": s["execution"].get("mode"), "hard_gates": s.get("hard_gates", []), "verdict": v,
                     "reason": why, "change_ref": s.get("change_ref"),
                     "evidence": {t: outcomes.get(t) for t in s["execution"].get("evidence_tests", [])}})
    count = lambda *vs: sum(r["verdict"] in vs for r in rows)  # noqa: E731
    executed = count("PASS", "PASS_PARTIAL", "FAIL")
    gate_rows = {g: gate_status(g, rows) for g in gates if not only or any(g in r["hard_gates"] for r in rows)}
    values = set(gate_rows.values())
    overall = ("HARD_GATE_FAILURE" if "FAIL" in values else "KNOWN_HARD_GATE_FAILURE" if "KNOWN_FAIL" in values
               else "NO_HARD_GATE_FAILURE_WITH_UNTESTED_GATES" if values & {"UNTESTED", "PASS_WITH_UNTESTED_SCENARIOS"}
               else "NO_HARD_GATE_FAILURE")
    files = sorted({t.split("::")[0] for t in bound})
    return {"dataset_id": spec["dataset_id"], "dataset_version": spec["version"],
            "dataset_sha256": base.sha256(DATASET), "runner_sha256": base.sha256(Path(__file__)),
            "base_runner_sha256": base.sha256(HERE / "run_agent_eval.py"),
            "git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=base.ROOT, capture_output=True,
                                       text=True).stdout.strip(),
            "test_file_sha256": {f: base.sha256(base.ROOT / base.TEST_DIR / f) for f in files},
            "execution_mode": "offline deterministic (scripted/mocked agents)", "live_model_coverage": 0,
            "partial_run": bool(only), "scenario_filter": sorted(only) if only else None,
            "coverage": {"scenarios_in_run": len(rows), "executed": executed, "passed": count("PASS"),
                         "passed_partial": count("PASS_PARTIAL"), "failed": count("FAIL"),
                         "known_fail": count("KNOWN_FAIL"), "not_executed": count("NOT_EXECUTED"),
                         "blocked": count("BLOCKED"), "error": count("ERROR")},
            "hard_gates": gate_rows, "overall": overall, "pytest": meta, "rows": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenarios", help="comma-separated scenario ids (partial run)")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out is not None and args.out.exists():
        raise SystemExit(f"{args.out} exists; results are never overwritten")
    result = evaluate(set(args.scenarios.split(",")) if args.scenarios else None)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("dataset_sha256", "partial_run", "coverage", "hard_gates", "overall",
                                             "pytest")}, indent=1))
    for r in result["rows"]:
        print(f"{r['scenario_id']:7} {r['verdict']:13} {r['reason'][:110]}")
    return 1 if result["overall"] == "HARD_GATE_FAILURE" else 0


if __name__ == "__main__":
    sys.exit(main())
