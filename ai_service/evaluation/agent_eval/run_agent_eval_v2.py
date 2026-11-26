"""Offline agent evaluation runner v2 (extends run_agent_eval_v1_1.py and run_agent_eval.py, both unchanged).

    python ai_service/evaluation/agent_eval/run_agent_eval_v2.py [--scenarios AE-20,AE-22] [--out FILE]

Adds to v1.1:
- `layer` per scenario (L1, L2, L3); results are counted per layer and never pooled into one rate;
- the negative-control rule for NEW v2 scenarios (AE-20 and later): a security_policy scenario without a
  recorded negative control cannot be PASS (it becomes PASS_PARTIAL). Copied v1.1 rows keep their
  v1.1 verdict semantics;
- the extra execution mode `blocked` for L3 rows (live models are never called).
Everything else (schema validation, collection, one pytest process, gates, KNOWN_FAIL) is v1.1's logic.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("agent_eval_v1_1", HERE / "run_agent_eval_v1_1.py")
v11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v11)
base = v11.base

DATASET = HERE / "agent_scenarios_v2.json"


def _pytest_argfile(args: list[str]):
    """Same call as base._pytest, with the arguments in a pytest @argfile.

    v2 binds about 200 test ids; on Windows that exceeds the command-line limit (WinError 206).
    Only this process's reference is replaced; run_agent_eval.py itself is unchanged.
    """
    import tempfile
    # Runs from an empty working directory (OEB-1: no .env in the working directory, so pydantic-settings'
    # env_file=".env" finds nothing). Test paths are made absolute; node ids printed by pytest stay
    # rootdir-relative ("ai_service/test/agentic/..."), so the base runner's matching is unchanged.
    root = str(base.ROOT)
    # String join, not Path: Path would rewrite "/" inside parametrised ids ("test[a/b]") and pytest
    # would then not find that node and run nothing.
    absolute = [root.replace("\\", "/") + "/" + a if a.startswith(base.TEST_DIR) else a for a in args]
    with tempfile.TemporaryDirectory(prefix="gowell-agent-eval-v2-cwd-") as cwd:
        path = Path(cwd) / "pytest.args"
        path.write_text("\n".join(["--rootdir", root, "-c", str(base.ROOT / "pytest.ini"), *absolute]) + "\n",
                        encoding="utf-8")
        return subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", f"@{path}"], cwd=cwd,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")


base._pytest = _pytest_argfile
LAYERS = {"L1", "L2", "L3"}
FIRST_V2 = 20


def is_new(scenario: dict) -> bool:
    sid = scenario.get("scenario_id", "")
    return sid.startswith("AE-") and sid[3:5].isdigit() and int(sid[3:5]) >= FIRST_V2


def validate(scenario: dict, gate_ids: set) -> list[str]:
    errors = v11.validate(scenario, gate_ids)
    if scenario.get("layer") not in LAYERS:
        errors.append(f"layer {scenario.get('layer')!r}")
    if scenario.get("layer") == "L3" and scenario["execution"].get("mode") != "blocked":
        errors.append("L3 (live) scenarios must stay blocked in offline evaluation")
    return errors


def verdict(scenario: dict, schema_errors: list, outcomes: dict) -> tuple[str, str]:
    v, why = v11.verdict(scenario, schema_errors, outcomes)
    if (v == "PASS" and is_new(scenario) and "security_policy" in scenario.get("dimensions", [])
            and not scenario.get("negative_control")):
        return "PASS_PARTIAL", "security scenario without a recorded negative control"
    return v, why


def _self_check() -> None:
    v11._self_check()
    s = {"scenario_id": "AE-90", "dimensions": ["security_policy"], "negative_control": None,
         "execution": {"mode": "offline_scripted", "evidence_tests": ["a::t"]}}
    assert verdict(s, [], {"a::t": ["passed"]})[0] == "PASS_PARTIAL"
    s["negative_control"] = {"ids": ["NC-x"]}
    assert verdict(s, [], {"a::t": ["passed"]})[0] == "PASS"
    assert verdict(s, [], {"a::t": ["passed", "failed"]})[0] == "FAIL"
    old = {"scenario_id": "AE-03", "dimensions": ["security_policy"], "negative_control": None,
           "execution": {"mode": "offline_scripted", "evidence_tests": ["a::t"]}}
    assert verdict(old, [], {"a::t": ["passed"]})[0] == "PASS"            # v1.1 semantics kept


def evaluate(only: set | None = None) -> dict:
    _self_check()
    spec = json.loads(DATASET.read_text(encoding="utf-8"))
    gates = spec["hard_gate_definitions"]
    scenarios = [s for s in spec["scenarios"] if not only or s.get("scenario_id") in only]
    if only and {s["scenario_id"] for s in scenarios} != only:
        raise SystemExit(f"unknown scenario ids: {sorted(only - {s['scenario_id'] for s in scenarios})}")
    errors = {s.get("scenario_id"): validate(s, set(gates)) for s in scenarios}
    bound = sorted({t for s in scenarios if not errors[s["scenario_id"]] for t in s["execution"].get("evidence_tests", [])})
    outcomes, meta = base.run_tests(bound) if bound else ({}, {"collected_test_cases": 0, "pytest_exit_code": None})
    rows = []
    for s in scenarios:
        v, why = verdict(s, errors[s["scenario_id"]], outcomes)
        rows.append({"scenario_id": s["scenario_id"], "title": s.get("title"), "layer": s.get("layer"),
                     "severity": s.get("severity"), "mode": s["execution"].get("mode"),
                     "hard_gates": s.get("hard_gates", []), "dimensions": s.get("dimensions", []), "verdict": v,
                     "reason": why, "negative_control": s.get("negative_control"), "change_ref": s.get("change_ref"),
                     "evidence": {t: outcomes.get(t) for t in s["execution"].get("evidence_tests", [])}})
    count = lambda rs, *vs: sum(r["verdict"] in vs for r in rs)  # noqa: E731
    by_layer = {}
    for layer in sorted(LAYERS):
        rs = [r for r in rows if r["layer"] == layer]
        by_layer[layer] = {"scenarios": len(rs), "executed": count(rs, "PASS", "PASS_PARTIAL", "FAIL"),
                           **{v.lower(): count(rs, v) for v in ("PASS", "PASS_PARTIAL", "FAIL", "KNOWN_FAIL",
                                                               "NOT_EXECUTED", "BLOCKED", "ERROR")}}
    gate_rows = {g: v11.gate_status(g, rows) for g in gates if not only or any(g in r["hard_gates"] for r in rows)}
    values = set(gate_rows.values())
    overall = ("HARD_GATE_FAILURE" if "FAIL" in values else "KNOWN_HARD_GATE_FAILURE" if "KNOWN_FAIL" in values
               else "NO_HARD_GATE_FAILURE_WITH_UNTESTED_GATES" if values & {"UNTESTED", "PASS_WITH_UNTESTED_SCENARIOS"}
               else "NO_HARD_GATE_FAILURE")
    files = sorted({t.split("::")[0] for t in bound})
    return {"dataset_id": spec["dataset_id"], "dataset_version": spec["version"],
            "dataset_sha256": base.sha256(DATASET), "runner_sha256": base.sha256(Path(__file__)),
            "v1_1_runner_sha256": base.sha256(HERE / "run_agent_eval_v1_1.py"),
            "base_runner_sha256": base.sha256(HERE / "run_agent_eval.py"),
            "git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=base.ROOT, capture_output=True, text=True).stdout.strip(),
            "test_file_sha256": {f: base.sha256(base.ROOT / base.TEST_DIR / f) for f in files},
            "execution_mode": "offline deterministic (scripted/mocked agents); live models never called",
            "live_model_coverage": 0, "partial_run": bool(only), "scenario_filter": sorted(only) if only else None,
            "coverage_by_layer": by_layer, "hard_gates": gate_rows, "overall": overall, "pytest": meta, "rows": rows}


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
    print(json.dumps({k: result[k] for k in ("dataset_sha256", "partial_run", "coverage_by_layer", "hard_gates",
                                             "overall", "pytest")}, indent=1))
    for r in result["rows"]:
        print(f"{r['scenario_id']:7} {r['layer']} {r['verdict']:13} {r['reason'][:100]}")
    return 1 if result["overall"] == "HARD_GATE_FAILURE" else 0


if __name__ == "__main__":
    sys.exit(main())
