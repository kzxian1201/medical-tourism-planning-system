# ai_service/test/agentic/test_agent_eval_runner.py
"""Offline agent evaluation runner: schema validation, verdicts and hard gates (evaluation tooling only)."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "ai_service" / "evaluation" / "agent_eval"
_spec = importlib.util.spec_from_file_location("agent_eval_runner", HERE / "run_agent_eval.py")
r = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r)

SPEC = json.loads((HERE / "agent_scenarios_v1.json").read_text(encoding="utf-8"))
GATES = set(SPEC["hard_gate_definitions"])
OK = {"execution": {"mode": "offline_scripted", "evidence_tests": ["f.py::t"]}}


def test_every_scenario_in_the_dataset_is_schema_valid():
    assert {s["scenario_id"]: r.validate(s, GATES) for s in SPEC["scenarios"]} == \
        {s["scenario_id"]: [] for s in SPEC["scenarios"]}


def test_a_missing_field_is_an_error_not_a_pass():
    s = dict(SPEC["scenarios"][0])
    del s["forbidden_behaviors"]
    errors = r.validate(s, GATES)
    assert errors == ["missing field forbidden_behaviors"]
    assert r.verdict(s, errors, {t: ["passed"] for t in s["execution"]["evidence_tests"]})[0] == "ERROR"


def test_failed_skipped_or_missing_evidence_never_passes():
    assert r.verdict(OK, [], {"f.py::t": ["passed", "failed"]})[0] == "FAIL"
    assert r.verdict(OK, [], {"f.py::t": ["error"]})[0] == "FAIL"
    assert r.verdict(OK, [], {"f.py::t": ["passed", "skipped"]})[0] == "NOT_EXECUTED"
    assert r.verdict(OK, [], {"f.py::t": []})[0] == "ERROR"
    assert r.verdict(OK, [], {})[0] == "ERROR"
    assert r.verdict(OK, [], {"f.py::t": ["passed"]})[0] == "PASS"


def test_blocked_and_partial_scenarios_are_reported_as_such():
    blocked = {"execution": {"mode": "blocked", "evidence_tests": [], "blocker": "needs SEC-01"}}
    assert r.verdict(blocked, [], {}) == ("BLOCKED", "needs SEC-01")
    partial = {"execution": {"mode": "partial", "evidence_tests": ["f.py::t"], "blocker": "concurrency untested"}}
    assert r.verdict(partial, [], {"f.py::t": ["passed"]})[0] == "PASS_PARTIAL"


def test_hard_gates_are_not_hidden_by_other_passes():
    rows = [{"hard_gates": ["G"], "verdict": "PASS"}] * 9 + [{"hard_gates": ["G"], "verdict": "FAIL"}]
    assert r.gate_status("G", rows) == "FAIL"
    assert r.gate_status("G", [{"hard_gates": ["G"], "verdict": "BLOCKED"}]) == "UNTESTED"
    assert r.gate_status("G", [{"hard_gates": ["G"], "verdict": "PASS"},
                               {"hard_gates": ["G"], "verdict": "PASS_PARTIAL"}]) == "PASS_WITH_UNTESTED_SCENARIOS"
    assert r.gate_status("G", [{"hard_gates": ["G"], "verdict": "PASS"}]) == "PASS"


def test_scenarios_never_read_ground_truth_into_execution():
    """Bound tests are fixed node ids; expected_* fields are documentation the runner never executes."""
    src = (HERE / "run_agent_eval.py").read_text(encoding="utf-8")
    assert "expected_" not in src.split("def verdict", 1)[1].split("def gate_status", 1)[0]
