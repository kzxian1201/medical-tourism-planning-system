"""Offline agent evaluation v2.0.1 entry point (2026-11-23).

    python ai_service/evaluation/agent_eval/run_agent_eval_v2_0_1.py [--scenarios ...] --out FILE

Uses run_agent_eval_v2.py UNCHANGED (its file and hash stay as recorded for v2.0.0, attempt 4). In this
process only, it points the v2 runner at agent_scenarios_v2_0_1.json and adds negative-control evidence
validation to the v2 schema check:

- each control has id, mutation, patched, specificity (targeted|broad), code_state and >= 1 evidence entry;
- every detected test is one of the scenario's bound tests;
- every cited log exists under PATH_BASE, matches its sha256, and lists each detected test as FAILED.

A control that fails any check makes the scenario ERROR (never a pass). Verdict rules are otherwise the v2
rules: a new (AE-20+) security scenario without a valid control is PASS_PARTIAL.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("agent_eval_v2", HERE / "run_agent_eval_v2.py")
v2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v2)

DATASET = HERE / "agent_scenarios_v2_0_1.json"
PATH_BASE = Path(r"E:/Utar/Degree/Y3/FYP/FYP 2")
REQUIRED = ("id", "mutation", "patched", "specificity", "code_state", "evidence")
_FAILED = re.compile(r"^FAILED .*?agentic.(test_[A-Za-z0-9_]+[.]py::[A-Za-z0-9_]+)", re.M)


def control_errors(scenario: dict, base: Path = PATH_BASE) -> list[str]:
    controls = scenario.get("negative_control")
    if controls is None:
        return []
    if not isinstance(controls, list) or not controls:
        return ["negative_control must be null or a non-empty list (v2.0.1 schema)"]
    bound = set(scenario["execution"].get("evidence_tests", []))
    errors = []
    for c in controls:
        cid = c.get("id", "?")
        missing = [f for f in REQUIRED if not c.get(f)]
        if missing:
            errors.append(f"{cid}: missing {missing}")
            continue
        if c["specificity"] not in ("targeted", "broad"):
            errors.append(f"{cid}: specificity {c['specificity']!r}")
        for e in c["evidence"]:
            detected = set(e.get("detected_tests") or [])
            if not detected:
                errors.append(f"{cid}: evidence without detected tests")
            if detected - bound:
                errors.append(f"{cid}: detected tests not bound to this scenario {sorted(detected - bound)}")
            log = base / e.get("log", "")
            if not log.is_file():
                errors.append(f"{cid}: evidence log not found {e.get('log')}")
                continue
            data = log.read_bytes()
            if hashlib.sha256(data).hexdigest() != e.get("sha256"):
                errors.append(f"{cid}: evidence log hash differs {e.get('log')}")
            failed = set(_FAILED.findall(data.decode("utf-8", errors="replace")))
            if detected - failed:
                errors.append(f"{cid}: not FAILED in the cited log {sorted(detected - failed)}")
    return errors


_v2_validate = v2.validate


def validate(scenario: dict, gate_ids: set) -> list[str]:
    return _v2_validate(scenario, gate_ids) + control_errors(scenario)


v2.DATASET = DATASET          # this process only; run_agent_eval_v2.py on disk is unchanged
v2.validate = validate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenarios")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out is not None and args.out.exists():
        raise SystemExit(f"{args.out} exists; results are never overwritten")
    result = v2.evaluate(set(args.scenarios.split(",")) if args.scenarios else None)
    result["entrypoint"] = "run_agent_eval_v2_0_1.py"
    result["entrypoint_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({k: result[k] for k in ("dataset_version", "dataset_sha256", "coverage_by_layer", "hard_gates",
                                             "overall", "pytest")}, indent=1))
    for r in result["rows"]:
        print(f"{r['scenario_id']:7} {r['layer']} {r['verdict']:13} {r['reason'][:100]}")
    return 1 if result["overall"] == "HARD_GATE_FAILURE" else 0


if __name__ == "__main__":
    sys.exit(main())
