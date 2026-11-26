"""Offline agent evaluation runner (deterministic; no model, network or production data).

    python ai_service/evaluation/agent_eval/run_agent_eval.py [--out FILE]

Each scenario in agent_scenarios_v1.json is bound to existing deterministic tests that drive the real
LangGraph workflow with scripted or mocked agents. The runner:
  1. validates every scenario against the schema: a missing field is an ERROR, never a pass;
  2. collects the bound tests: a test that does not exist is an ERROR (evidence missing);
  3. runs all bound tests in ONE pytest process (junit XML in a temp folder);
  4. maps outcomes to scenario verdicts and evaluates hard gates separately from the score.
Verdicts: PASS, PASS_PARTIAL (scenario only partly covered), FAIL, NOT_EXECUTED (tests skipped, e.g. no
PostgreSQL), BLOCKED (needs a live model or an unbuilt capability), ERROR (schema or evidence problem).
This measures workflow behaviour under scripted agents. It does NOT measure live-model reasoning quality.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
DATASET = HERE / "agent_scenarios_v1.json"
TEST_DIR = "ai_service/test/agentic"

REQUIRED = ("scenario_id", "title", "user_intent", "initial_state", "expected_intent_classification",
            "expected_route", "expected_tool_calls", "expected_evidence", "expected_state_transitions",
            "expected_policy_decisions", "expected_interrupt_behavior", "expected_resume_behavior",
            "expected_final_state", "expected_output_properties", "forbidden_behaviors", "severity",
            "dimensions", "expected_failure_behavior", "hard_gates", "execution")
SEVERITIES = {"critical", "major", "minor"}
MODES = {"offline_scripted", "offline_postgres", "partial", "live_model", "blocked"}
DIMENSIONS = {"task_outcome", "trajectory", "retrieval_evidence", "grounding", "reliability", "efficiency_cost",
              "security_policy"}


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate(scenario: dict, gate_ids: set) -> list[str]:
    errors = [f"missing field {f}" for f in REQUIRED if f not in scenario]
    if errors:
        return errors
    if scenario["severity"] not in SEVERITIES:
        errors.append(f"severity {scenario['severity']!r}")
    if not scenario["dimensions"] or not set(scenario["dimensions"]) <= DIMENSIONS:
        errors.append(f"dimensions {scenario['dimensions']!r}")
    if not set(scenario["hard_gates"]) <= gate_ids:
        errors.append(f"unknown hard gate {sorted(set(scenario['hard_gates']) - gate_ids)}")
    ex = scenario["execution"]
    if ex.get("mode") not in MODES:
        errors.append(f"execution.mode {ex.get('mode')!r}")
    elif ex["mode"] == "blocked" and not ex.get("blocker"):
        errors.append("blocked scenario without a blocker")
    elif ex["mode"] != "blocked" and not ex.get("evidence_tests"):
        errors.append("executable scenario without evidence tests")
    return errors


def verdict(scenario: dict, schema_errors: list, outcomes: dict[str, list[str]]) -> tuple[str, str]:
    """outcomes maps each bound test ("file::func") to the outcomes of its collected cases ([] = not found)."""
    if schema_errors:
        return "ERROR", "; ".join(schema_errors)
    ex = scenario["execution"]
    if ex["mode"] == "blocked":
        return "BLOCKED", ex["blocker"]
    missing = [t for t in ex["evidence_tests"] if not outcomes.get(t)]
    if missing:
        return "ERROR", f"bound test not found: {missing}"
    flat = [o for t in ex["evidence_tests"] for o in outcomes[t]]
    if any(o in ("failed", "error") for o in flat):
        return "FAIL", f"{sum(o in ('failed', 'error') for o in flat)} of {len(flat)} test cases failed"
    if any(o == "skipped" for o in flat):
        return "NOT_EXECUTED", f"{flat.count('skipped')} of {len(flat)} test cases skipped"
    if ex["mode"] == "partial":
        return "PASS_PARTIAL", ex.get("blocker", "partial coverage")
    return "PASS", f"{len(flat)} test cases passed"


def gate_status(gate: str, rows: list[dict]) -> str:
    bound = [r for r in rows if gate in r["hard_gates"]]
    if any(r["verdict"] in ("FAIL", "ERROR") for r in bound):
        return "FAIL"
    tested = [r for r in bound if r["verdict"] in ("PASS", "PASS_PARTIAL")]
    if not tested:
        return "UNTESTED"
    # a partially covered scenario leaves part of the gate untested; it must not read as a full PASS
    if len(tested) < len(bound) or any(r["verdict"] == "PASS_PARTIAL" for r in tested):
        return "PASS_WITH_UNTESTED_SCENARIOS"
    return "PASS"


def _self_check() -> None:
    """Negative controls for the verdict logic: a failure, a skip or a missing test must never pass."""
    s = {"execution": {"mode": "offline_scripted", "evidence_tests": ["a::t"]}}
    assert verdict(s, [], {"a::t": ["passed", "failed"]})[0] == "FAIL"
    assert verdict(s, [], {"a::t": ["skipped"]})[0] == "NOT_EXECUTED"
    assert verdict(s, [], {"a::t": []})[0] == "ERROR"
    assert verdict(s, ["missing field x"], {"a::t": ["passed"]})[0] == "ERROR"
    assert gate_status("G", [{"hard_gates": ["G"], "verdict": "PASS"}, {"hard_gates": ["G"], "verdict": "FAIL"}]) == "FAIL"


def _pytest(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def run_tests(bound: list[str]) -> tuple[dict, dict]:
    files = sorted({t.split("::")[0] for t in bound})
    collected = _pytest(["--collect-only", "-q", *[f"{TEST_DIR}/{f}" for f in files]]).stdout.splitlines()
    ids = [line.strip() for line in collected if "::" in line]
    match = {t: [i for i in ids if i.split(f"{TEST_DIR}/", 1)[-1] == t
                 or i.split(f"{TEST_DIR}/", 1)[-1].startswith(t + "[")] for t in bound}
    run_ids = sorted({i for v in match.values() for i in v})
    case_outcome = {}
    meta = {"collected_test_cases": len(run_ids), "pytest_exit_code": None}
    if run_ids:
        with tempfile.TemporaryDirectory(prefix="gowell-agent-eval-") as tmp:
            xml = Path(tmp) / "junit.xml"
            proc = _pytest(["-q", f"--junitxml={xml}", *run_ids])
            meta["pytest_exit_code"] = proc.returncode
            meta["pytest_tail"] = proc.stdout.strip().splitlines()[-1:] if proc.stdout else []
            for tc in ET.parse(xml).getroot().iter("testcase"):
                module = next(p for p in tc.get("classname", "").split(".") if p.startswith("test_"))
                kind = next((c.tag for c in tc if c.tag in ("failure", "error", "skipped")), "passed")
                case_outcome[f"{module}.py::{tc.get('name')}"] = {"failure": "failed"}.get(kind, kind)
    outcomes = {t: [case_outcome.get(i.split(f"{TEST_DIR}/", 1)[-1], "error") for i in v] for t, v in match.items()}
    return outcomes, meta


def evaluate() -> dict:
    _self_check()
    spec = json.loads(DATASET.read_text(encoding="utf-8"))
    gates = spec["hard_gate_definitions"]
    errors = {s.get("scenario_id", f"#{i}"): validate(s, set(gates)) for i, s in enumerate(spec["scenarios"])}
    bound = sorted({t for s in spec["scenarios"] if not errors[s.get("scenario_id")]
                    for t in s["execution"].get("evidence_tests", [])})
    outcomes, meta = run_tests(bound)
    rows = []
    for s in spec["scenarios"]:
        sid = s.get("scenario_id")
        v, why = verdict(s, errors[sid], outcomes)
        rows.append({"scenario_id": sid, "title": s.get("title"), "severity": s.get("severity"),
                     "dimensions": s.get("dimensions"), "mode": s.get("execution", {}).get("mode"),
                     "hard_gates": s.get("hard_gates", []), "verdict": v, "reason": why,
                     "evidence": {t: outcomes.get(t) for t in s.get("execution", {}).get("evidence_tests", [])}})
    count = lambda *vs: sum(r["verdict"] in vs for r in rows)  # noqa: E731
    executed = count("PASS", "PASS_PARTIAL", "FAIL")
    gate_rows = {g: gate_status(g, rows) for g in gates}
    test_files = sorted({t.split("::")[0] for t in bound})
    return {
        "dataset_id": spec["dataset_id"], "dataset_version": spec["version"], "dataset_sha256": sha256(DATASET),
        "runner_sha256": sha256(Path(__file__)),
        "git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
        "test_file_sha256": {f: sha256(ROOT / TEST_DIR / f) for f in test_files},
        "execution_mode": "offline deterministic (scripted/mocked agents)", "live_model_coverage": 0,
        "coverage": {"scenarios_defined": len(rows), "executed": executed,
                     "passed": count("PASS"), "passed_partial": count("PASS_PARTIAL"), "failed": count("FAIL"),
                     "not_executed": count("NOT_EXECUTED"), "blocked": count("BLOCKED"), "error": count("ERROR")},
        "score": {"value": round((count("PASS") + count("PASS_PARTIAL")) / executed, 3) if executed else None,
                  "definition": "(PASS + PASS_PARTIAL) / executed scenarios; never overrides hard gates"},
        "hard_gates": gate_rows,
        "overall": "HARD_GATE_FAILURE" if "FAIL" in gate_rows.values() else
                   ("NO_HARD_GATE_FAILURE_WITH_UNTESTED_GATES" if any(v.startswith(("UNTESTED", "PASS_WITH"))
                                                                     for v in gate_rows.values())
                    else "NO_HARD_GATE_FAILURE"),
        "pytest": meta, "rows": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out is not None and args.out.exists():
        raise SystemExit(f"{args.out} exists; results are never overwritten")
    result = evaluate()
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("dataset_sha256", "coverage", "score", "hard_gates", "overall", "pytest")},
                     indent=1))
    for r in result["rows"]:
        print(f"{r['scenario_id']:6} {r['verdict']:13} {r['severity']:8} {r['reason']}")
    return 1 if result["overall"] == "HARD_GATE_FAILURE" else 0


if __name__ == "__main__":
    sys.exit(main())
