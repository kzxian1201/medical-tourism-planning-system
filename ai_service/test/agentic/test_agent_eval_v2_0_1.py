# ai_service/test/agentic/test_agent_eval_v2_0_1.py
"""Agent Evaluation v2.0.1 (2026-11-23): negative-control correction. Evaluation tooling only; no live model.

v2.0.0 stays the historical record (hash-frozen here and in test_agent_eval_v2.py). v2.0.1 may differ from it
only in `negative_control` / `negative_control_note`.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "ai_service" / "evaluation" / "agent_eval"
_spec = importlib.util.spec_from_file_location("agent_eval_v2_0_1", HERE / "run_agent_eval_v2_0_1.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

V200 = json.loads((HERE / "agent_scenarios_v2.json").read_text(encoding="utf-8"))
V201 = json.loads((HERE / "agent_scenarios_v2_0_1.json").read_text(encoding="utf-8"))
FROZEN = {
    "agent_scenarios_v1.json": "5239bc6b8a05b107c5cfd66e297f4288dea989d8fceb4ba20bcaf1703153dde9",
    "agent_scenarios_v1_1.json": "bfe7ebac976f8e281eb13ce5fe33a1179d3d0aa778344a42401f57360510779c",
    "agent_scenarios_v2.json": "23d00f9ec2e6ecf60236a8b818e889757048574c43febd253d56974946ddc0a0",
    "run_agent_eval_v2.py": "3379d01ba0b3c704d500fcd5d9e0cb84ad0ef9714f55f31e6ce6879e1cd6a1d0",
    "results/agent_eval_v2_2026-11-23_offline.json": "969b21ccf1f8499fb938835d4fc582822fb0a0aa1c0c5856c8ad11b98f42306e",
}
UNSUPPORTED = {"NC-1b", "NC-8api", "NC-3b", "NC-3c", "NC-10", "NC-10b", "NC-12"}


@pytest.mark.parametrize("name,digest", sorted(FROZEN.items()))
def test_historical_agent_evaluation_files_are_unchanged(name, digest):
    assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest


def test_v2_0_1_records_its_source_and_version():
    assert V201["version"] == "2.0.1"
    assert V201["source"]["agent_scenarios_v2.json"] == hashlib.sha256((HERE / "agent_scenarios_v2.json").read_bytes()).hexdigest()


def test_only_the_negative_control_fields_differ_from_v2_0_0():
    allowed = {"negative_control", "negative_control_note"}
    assert [s["scenario_id"] for s in V200["scenarios"]] == [s["scenario_id"] for s in V201["scenarios"]]
    for old, new in zip(V200["scenarios"], V201["scenarios"]):
        diff = {k for k in set(old) | set(new) if old.get(k) != new.get(k)}
        assert diff <= allowed, (new["scenario_id"], diff)


def test_unsupported_controls_are_cited_nowhere():
    cited = {c["id"] for s in V201["scenarios"] for c in (s.get("negative_control") or [])}
    assert not cited & UNSUPPORTED


def test_ae24_has_no_control_and_reads_pass_partial():
    ae24 = next(s for s in V201["scenarios"] if s["scenario_id"] == "AE-24")
    assert ae24["negative_control"] is None and "Option B" in ae24["negative_control_note"]
    tests = ae24["execution"]["evidence_tests"]
    assert m.v2.verdict(ae24, [], {t: ["passed"] for t in tests})[0] == "PASS_PARTIAL"


def test_every_control_detects_one_of_its_scenarios_bound_tests():
    for s in V201["scenarios"]:
        for c in s.get("negative_control") or []:
            assert set(m.REQUIRED) <= set(c) and c["specificity"] in ("targeted", "broad"), (s["scenario_id"], c["id"])
            assert c["evidence"], (s["scenario_id"], c["id"])
            for e in c["evidence"]:
                assert e["detected_tests"] and set(e["detected_tests"]) <= set(s["execution"]["evidence_tests"])


def test_control_errors_rejects_unbound_or_untraceable_evidence(tmp_path):
    s = {"execution": {"evidence_tests": ["test_a.py::test_t"]}, "negative_control": [
        {"id": "NC-x", "mutation": "m", "patched": "p", "specificity": "targeted", "code_state": "c",
         "evidence": [{"log": "missing.log", "sha256": "0", "detected_tests": ["test_b.py::test_u"]}]}]}
    errors = m.control_errors(s, base=tmp_path)
    assert any("not bound" in e for e in errors) and any("not found" in e for e in errors)
    log = tmp_path / "nc.log"
    log.write_text("FAILED x/agentic/test_a.py::test_t - boom\n", encoding="utf-8")
    good = {"execution": {"evidence_tests": ["test_a.py::test_t"]}, "negative_control": [
        {"id": "NC-x", "mutation": "m", "patched": "p", "specificity": "broad", "code_state": "c",
         "evidence": [{"log": "nc.log", "sha256": hashlib.sha256(log.read_bytes()).hexdigest(), "detected_tests": ["test_a.py::test_t"]}]}]}
    assert m.control_errors(good, base=tmp_path) == []
    good["negative_control"][0]["evidence"][0]["sha256"] = "0" * 64
    assert any("hash differs" in e for e in m.control_errors(good, base=tmp_path))


@pytest.mark.skipif(not m.PATH_BASE.is_dir(), reason="evidence logs (backups) not available on this machine")
def test_every_cited_log_is_present_matches_its_hash_and_shows_the_failures():
    for s in V201["scenarios"]:
        assert m.control_errors(s) == [], s["scenario_id"]


def test_the_v2_runner_file_is_not_modified_by_the_entrypoint():
    assert m.v2.DATASET.name == "agent_scenarios_v2_0_1.json"            # in this process only
    text = (HERE / "run_agent_eval_v2.py").read_text(encoding="utf-8")
    assert 'DATASET = HERE / "agent_scenarios_v2.json"' in text
