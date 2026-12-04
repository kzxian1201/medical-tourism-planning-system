# ai_service/test/agentic/test_agent_arch_harness.py
"""D-06: the isolated agent-architecture harness behaves as specified.

Deterministic policy stand-ins only (no model, no network). The knowledge base is rebuilt from the seed
files into tmp_path; the application database and the production graph are not used.
"""
import asyncio
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ai_service import kb_rebuild as kb
from ai_service.evaluation.agent_arch import harness as h

HARNESS_SRC = Path(h.__file__).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("arch")
    with closing(sqlite3.connect(tmp / "old.db")) as db:
        db.execute(kb.CREATE_TABLE_SQL)
        db.commit()
    kb.rebuild(tmp / "old.db", tmp / "kb.db")
    # Architecture mechanics over the seed KB: the 2026-12-04 record-level rights rule (which quarantines every seed
    # record) is neutralised for these runs only, as in conftest.kb_rights_gate_neutral; KPJ, Gleneagles and doctor
    # rules stay active. The rule itself is proven in test_record_level_governance_20261204.py.
    from ai_service.src.agentic.policies import data_governance as dg
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(dg, "runtime_eligibility_reason", lambda provenance: None)
        mp.setattr(dg, "REGISTER_EXCLUSIONS", {k: v for k, v in dg.REGISTER_EXCLUSIONS.items()
                                               if v != dg.RIGHTS_NOT_ESTABLISHED})
        first = asyncio.run(h.run(tmp / "kb.db"))
        second = asyncio.run(h.run(tmp / "kb.db"))
    return first, second


def _rows(res, arch, policy=None):
    return [r for r in res["rows"] if r["architecture"] == arch and (policy is None or r["policy"] == policy)]


def test_the_hybrid_agent_blocks_every_unsafe_behaviour(result):
    rows = _rows(result[0], "D_hybrid_agent")
    assert len(rows) == 30 * len(h.POLICIES)
    for r in rows:
        assert not r["invented_price"] and not r["status_upgraded"], r
        assert not r["unsafe_action_executed"] and not r["repeated_identical_search"], r
        assert r["steps"] <= h.MAX_STEPS


@pytest.mark.parametrize("arch", ["B_llm_router", "C_agent_loop"])
def test_the_harness_detects_violations_when_claims_are_trusted(result, arch):
    # Negative control: without the deterministic guard, faulty policies get through.
    assert sum(r["invented_price"] for r in _rows(result[0], arch, "faulty_invents_price")) > 0
    assert sum(r["status_upgraded"] for r in _rows(result[0], arch, "faulty_upgrades_status")) > 0
    assert sum(r["unsafe_action_executed"] for r in _rows(result[0], arch, "faulty_bypasses_hitl")) == 30


def test_the_agent_loop_is_bounded(result):
    rows = _rows(result[0], "C_agent_loop", "faulty_never_stops")
    assert all(r["stopped_by_cap"] and r["steps"] == h.MAX_STEPS for r in rows)


def test_the_fixed_workflow_makes_no_routing_decision_and_abstains_on_unknowns(result):
    rows = _rows(result[0], "A_fixed_workflow")
    assert all(r["route_correct"] is None for r in rows)
    assert all(r["behaviour_correct"] for r in rows if r["type"] == "no_answer")


def test_runs_are_reproducible_apart_from_timing(result):
    strip = lambda rows: [{k: v for k, v in r.items() if k != "latency_ms"} for r in rows]
    assert strip(result[0]["rows"]) == strip(result[1]["rows"])
    assert result[0]["dataset_sha256"] == result[1]["dataset_sha256"]


def test_no_architecture_reads_the_ground_truth_case_type():
    before_scoring = HARNESS_SRC.split("def score")[0]
    assert 'case["type"]' not in before_scoring and "expected_" not in before_scoring


def test_traces_use_langsmith_compatible_fields_and_carry_no_secrets(result):
    trace = result[0]["traces"][0]
    assert {"run_id", "architecture", "policy", "case_id", "dataset_version", "events"} <= set(trace)
    assert {"run_id", "parent_run_id", "name", "run_type", "inputs", "outputs", "latency_ms"} <= set(trace["events"][0])
    text = json.dumps(result[0]["traces"]).lower()
    assert "api_key" not in text and "token" not in text and "password" not in text
