# ai_service/test/agentic/test_agent_eval_v2.py
"""Agent Evaluation v2 (Phase 5, 2026-11-23): dataset and runner rules. Evaluation tooling only; no live model."""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "ai_service" / "evaluation" / "agent_eval"
_spec = importlib.util.spec_from_file_location("agent_eval_v2", HERE / "run_agent_eval_v2.py")
v2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v2)

V11 = json.loads((HERE / "agent_scenarios_v1_1.json").read_text(encoding="utf-8"))
V2 = json.loads((HERE / "agent_scenarios_v2.json").read_text(encoding="utf-8"))
TEST_DIR = ROOT / "ai_service" / "test" / "agentic"

FROZEN = {  # v1 and v1.1 evidence preserved unchanged (OD-09)
    "agent_scenarios_v1.json": "5239bc6b8a05b107c5cfd66e297f4288dea989d8fceb4ba20bcaf1703153dde9",
    "agent_scenarios_v1_1.json": "bfe7ebac976f8e281eb13ce5fe33a1179d3d0aa778344a42401f57360510779c",
}


def test_v1_and_v1_1_datasets_are_unchanged():
    for name, digest in FROZEN.items():
        assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest
    assert V2["source"] == {"agent_scenarios_v1_1.json": FROZEN["agent_scenarios_v1_1.json"]}


def test_only_ae16_and_ae17_differ_from_v1_1():
    old = {s["scenario_id"]: s for s in V11["scenarios"]}
    changed = []
    for s in V2["scenarios"]:
        if s["scenario_id"] in old:
            core = {k: v for k, v in s.items() if k not in ("layer", "negative_control")}
            if core != old[s["scenario_id"]]:
                changed.append(s["scenario_id"])
    assert changed == ["AE-16", "AE-17"] == V2["changed_from_v1_1"]
    assert set(old) <= {s["scenario_id"] for s in V2["scenarios"]}


def test_every_v2_scenario_is_schema_valid():
    gates = set(V2["hard_gate_definitions"])
    for s in V2["scenarios"]:
        assert v2.validate(s, gates) == [], s["scenario_id"]


def test_every_bound_test_exists_in_the_test_tree():
    for s in V2["scenarios"]:
        for t in s["execution"].get("evidence_tests", []):
            f, func = t.split("::")
            assert f"def {func}(" in (TEST_DIR / f).read_text(encoding="utf-8"), t


def test_live_scenarios_stay_blocked_and_live_coverage_is_zero():
    live = [s for s in V2["scenarios"] if s["layer"] == "L3"]
    assert live and all(s["execution"]["mode"] == "blocked" for s in live)
    bad = {**live[0], "execution": {"mode": "offline_scripted", "evidence_tests": ["a::t"]}}
    assert any("L3" in e for e in v2.validate(bad, set(V2["hard_gate_definitions"])))


def test_the_negative_control_rule_applies_to_new_security_scenarios_only():
    v2._self_check()
    new_security = [s for s in V2["scenarios"] if v2.is_new(s) and "security_policy" in s["dimensions"]
                    and s["execution"]["mode"] != "blocked"]
    without = {s["scenario_id"] for s in new_security if not s["negative_control"]}
    # AE-32 has no recorded negative control, so the rule caps it at PASS_PARTIAL (no control was invented)
    assert new_security and without == {"AE-32"}
    ae32 = next(s for s in new_security if s["scenario_id"] == "AE-32")
    tests = ae32["execution"]["evidence_tests"]
    assert v2.verdict(ae32, [], {t: ["passed"] for t in tests})[0] == "PASS_PARTIAL"


def test_v1_1_known_fail_stays_known_fail_in_v1_1():
    ae17 = next(s for s in V11["scenarios"] if s["scenario_id"] == "AE-17")
    assert ae17["execution"]["mode"] == "known_fail"
