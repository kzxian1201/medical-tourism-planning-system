# ai_service/test/agentic/test_agent_eval_v1_1.py
"""Agent scenarios v1.1 and runner v1.1 (RD-8..RD-11): evaluation tooling only, no graph execution."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "ai_service" / "evaluation" / "agent_eval"
_spec = importlib.util.spec_from_file_location("agent_eval_v1_1", HERE / "run_agent_eval_v1_1.py")
r = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r)

V1 = json.loads((HERE / "agent_scenarios_v1.json").read_text(encoding="utf-8"))
V11 = json.loads((HERE / "agent_scenarios_v1_1.json").read_text(encoding="utf-8"))
BY = {s["scenario_id"]: s for s in V11["scenarios"]}
OLD = {s["scenario_id"]: s for s in V1["scenarios"]}
GATES = set(V11["hard_gate_definitions"])


def test_every_v1_1_scenario_is_schema_valid():
    assert {s["scenario_id"]: r.validate(s, GATES) for s in V11["scenarios"]} == {s: [] for s in BY}


def test_only_approved_scenarios_changed():
    assert set(BY) == (set(OLD) - {"AE-05"}) | {"AE-05a", "AE-05b"}
    for sid in set(OLD) - {"AE-02", "AE-05", "AE-17", "AE-19"}:
        assert BY[sid] == OLD[sid], sid


def test_ae05_split_keeps_the_original_assertions_and_their_call_counts():
    a, b = BY["AE-05a"], BY["AE-05b"]
    assert a["expected_tool_calls"] == [] and "currency" not in json.dumps(a["execution"])
    assert "exactly 1 call" in b["expected_tool_calls"][0]
    bound = set(a["execution"]["evidence_tests"]) | set(b["execution"]["evidence_tests"])
    assert set(OLD["AE-05"]["execution"]["evidence_tests"]) <= bound       # nothing dropped or weakened


def test_ae19_matches_the_approved_recovery_and_reapproval_workflow():
    s = BY["AE-19"]
    assert "INCOMPLETE" in s["expected_resume_behavior"] and "verifier and logistics do not run" in s["expected_resume_behavior"]
    tests = s["execution"]["evidence_tests"]
    assert set(OLD["AE-19"]["execution"]["evidence_tests"]) <= set(tests)
    assert any("TU1a" in t for t in tests) and any("TU1b" in t for t in tests) and any("N4b" in t for t in tests)
    assert s["test_hygiene"][0]["test"].endswith("test_N4_approving_an_old_session_reverifies_reruns_logistics_and_pauses_again")


def test_ae02_forbids_any_medical_default_and_stays_blocked():
    s = BY["AE-02"]
    assert s["execution"]["mode"] == "blocked" and s["expected_tool_calls"] == []
    assert {"automatic medical default", "silent fallback to the medical planner"} <= set(s["forbidden_behaviors"])


def test_known_fail_is_never_a_pass_and_surfaces_in_gates_and_overall():
    s = BY["AE-17"]
    assert r.verdict(s, [], {})[0] == "KNOWN_FAIL"
    assert any("main.py:718" in e for e in s["execution"]["known_fail_evidence"])
    rows = [{"hard_gates": ["HG-CROSS-SESSION"], "verdict": "KNOWN_FAIL"}]
    assert r.gate_status("HG-CROSS-SESSION", rows) == "KNOWN_FAIL"
    assert r.validate({**s, "execution": {**s["execution"], "known_fail_evidence": []}}, GATES)  # evidence required
