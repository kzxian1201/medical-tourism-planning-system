"""IC-1 treatment-identity consistency (2026-12-02).

Invariant: an incompatible treatment record must never be represented as a valid match for the user's selected
treatment - not by the KB tool, not by a plan option that reaches the approval pause.

Layers: the rule (policies/treatment_identity.py); the REAL medical_knowledge_base tool on a fixture KB for each
strategy; the REAL graph + medical agent + tool with a scripted planner MODEL (no live model call).
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from langchain_core.messages import AIMessage

from ai_service.src.agentic.graph.workflow_state import workflow_of
from ai_service.src.agentic.policies import treatment_identity as ti
from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kbt
from test_graph_flow import CONFIG, run, start_dated  # noqa: F401
from test_planner_retrieval_runtime_path import (  # noqa: F401  (fixtures)
    HOSPITALS, KNEE_PLAN, agents, build_kb, kb_call, plan_message, real_planner, tool_messages_seen, trace)

# Retrieval / treatment-identity MECHANICS over synthetic fixture records. Since 2026-12-04 synthetic records are
# STAGED_EVALUATION_ONLY (never live), so these tests use the mechanics fixture; the staged/live rule itself is proven
# without it in test_staged_live_lifecycle_20261204.py.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")

KNEE = ("tr_knee", "Knee Replacement Surgery", {"associated_specialties": ["Orthopedics"],
                                                "description": "Total knee replacement for arthritis."})
HIP = ("tr_hip", "Hip Replacement Surgery", {"associated_specialties": ["Orthopedics"],
                                             "description": "Total hip replacement."})
CABG = ("tr_cabg", "Heart Bypass Surgery (CABG)", {"associated_specialties": ["Cardiology"],
                                                   "description": "Surgery to restore blood flow to the heart."})
HIP_PLAN = {**KNEE_PLAN, "id": "p2", "treatment_name": "Hip Replacement Surgery"}


# ------------------------------------------------------------------ 1-6: the rule
@pytest.mark.parametrize("requested,candidate,expected", [
    ("hip replacement", "Hip Replacement Surgery", ti.COMPATIBLE),                       # 1
    ("knee replacement", "Knee Replacement Surgery", ti.COMPATIBLE),                     # 2
    ("hip replacement", "Knee Replacement Surgery", ti.INCOMPATIBLE),                    # 3
    ("knee replacement", "Hip Replacement Surgery", ti.INCOMPATIBLE),                    # 4
    ("joint replacement", "Knee Replacement Surgery", ti.UNDETERMINED),                  # 5 ambiguous (no site)
    ("knee or hip replacement", "Knee Replacement Surgery", ti.COMPATIBLE),              # 5 user names both
    ("I need medical treatment in Malaysia", "Knee Replacement Surgery", ti.UNDETERMINED),  # 6 unknown
    ("hip resurfacing", "Knee Replacement Surgery", ti.INCOMPATIBLE),                    # site still differs
    ("total knee arthroplasty", "Knee Replacement Surgery", ti.COMPATIBLE),              # H-2 synonym
    ("CABG", "Heart Bypass Surgery (CABG)", ti.COMPATIBLE),
    ("knee arthroscopy", "Knee Replacement Surgery", ti.INCOMPATIBLE),                   # same site, other kind
    ("heart surgery", "Heart Bypass Surgery (CABG)", ti.COMPATIBLE),
    ("knee replacement", "Orthopaedic Surgery", ti.UNDETERMINED),                        # candidate silent
    ("liver transplant", "Heart Bypass Surgery (CABG)", ti.INCOMPATIBLE),
    ("", "Knee Replacement Surgery", ti.UNDETERMINED),
])
def test_rule(requested, candidate, expected):
    assert ti.compare(requested, candidate).outcome == expected


def test_rule_is_symmetric_on_conflict_and_never_compatible_across_sites():
    for a, b in [("hip", "knee"), ("knee", "shoulder"), ("heart", "nose")]:
        assert ti.compare(f"{a} replacement", f"{b} replacement").outcome == ti.INCOMPATIBLE
        assert ti.compare(f"{b} replacement", f"{a} replacement").outcome == ti.INCOMPATIBLE


# ------------------------------------------------------------------ 7-9: the real KB tool
def lookup(kb: Path, strategy: str, category: str, query: str):
    tool = kbt.create_medical_knowledge_base_tool(SimpleNamespace(storage=SimpleNamespace(db_dir=kb),
                                                                  kb_retrieval=strategy))
    return asyncio.run(tool.ainvoke({"category": category, "query": query}))


class BagEncoder:
    """Deterministic test encoder (hashed bag of words, L2-normalised) so dense/hybrid run their real code."""

    def encode(self, texts):
        out = np.zeros((len(texts), 64), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in kr.query_words(t):
                out[i, sum(map(ord, w)) % 64] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1, norms)


@pytest.fixture
def encoder():
    kr.register_dense_encoder(BagEncoder())
    yield
    kr.register_dense_encoder(None)


@pytest.mark.parametrize("strategy", ["bm25", "dense", "hybrid"])
def test_ranked_hip_query_returns_hip_not_knee(tmp_path, encoder, strategy):          # 8 + dense/hybrid paths
    out = lookup(build_kb(tmp_path, treatments=[KNEE, HIP, CABG]), strategy, "treatment", "hip replacement")
    assert out.retrieval_strategy == strategy
    ids = [r["_entity_id"] for r in out.results]
    assert "tr_knee" not in ids and "tr_hip" in ids
    assert "tr_knee" in out.rejected_incompatible
    assert "none is a confirmed match" in out.message and "matching knowledge entities" not in out.message
    assert all("_query_terms_found" in r for r in out.results)


@pytest.mark.parametrize("strategy", ["bm25", "dense", "hybrid"])
def test_ranked_hip_query_with_only_a_knee_record_returns_nothing(tmp_path, encoder, strategy):   # 3 + 7
    out = lookup(build_kb(tmp_path, treatments=[KNEE]), strategy, "treatment", "hip replacement")
    assert out.results == [] and out.status.value == "partial"
    assert out.rejected_incompatible == ["tr_knee"]
    assert "different procedure" in out.message and "Do not invent" in out.message


def test_ranked_knee_query_with_only_a_hip_record_returns_nothing(tmp_path):            # 4
    out = lookup(build_kb(tmp_path, treatments=[HIP]), "bm25", "treatment", "knee replacement")
    assert out.results == [] and out.rejected_incompatible == ["tr_hip"]


def test_unknown_procedure_rejects_every_different_procedure(tmp_path):                  # 6
    out = lookup(build_kb(tmp_path, treatments=[KNEE, CABG]), "bm25", "treatment", "liver transplant surgery")
    assert out.results == [] and sorted(out.rejected_incompatible) == ["tr_cabg", "tr_knee"]


def test_query_without_a_procedure_keeps_undetermined_records(tmp_path):                 # 5 conservative keep
    out = lookup(build_kb(tmp_path, treatments=[KNEE, HIP]), "bm25", "treatment", "orthopedics")
    assert {r["_entity_id"] for r in out.results} == {"tr_knee", "tr_hip"} and out.rejected_incompatible == []


def test_keyword_rollback_unchanged(tmp_path):                                            # 9
    kb = build_kb(tmp_path, treatments=[KNEE, HIP])
    knee = lookup(kb, "keyword", "treatment", "knee replacement")
    assert [r["_entity_id"] for r in knee.results] == ["tr_knee"]
    assert knee.message.startswith("Retrieved 1 matching knowledge entities.")
    hip_only_knee = lookup(build_kb(tmp_path / "k2", treatments=[KNEE]), "keyword", "treatment", "hip replacement")
    assert hip_only_knee.results == [] and hip_only_knee.rejected_incompatible == []   # strict AND excluded it


def test_other_categories_are_not_filtered(tmp_path):
    out = lookup(build_kb(tmp_path, hospitals=HOSPITALS, treatments=[KNEE]), "bm25", "hospital", "hip replacement Kuala Lumpur")
    assert out.rejected_incompatible == [] and out.results


# ------------------------------------------------------------------ 10: planner boundary (real graph)
@pytest.mark.asyncio
async def test_hip_request_knee_plan_is_removed_and_the_step_stops(real_planner, tmp_path, trace):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "treatment", "hip replacement")]),
                        plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb", treatments=[KNEE]), strategy="bm25")
    await run(app, start_dated("I need a hip replacement in Malaysia"))
    snap = await app.aget_state(CONFIG)
    assert trace[0]["result_ids"] == []                              # the tool no longer returns the knee record
    assert "different procedure" in tool_messages_seen()[0].content
    assert not snap.values.get("medical_plan_options")              # the knee plan never reaches the user
    assert snap.next == ()                                          # no approval pause offered
    err = workflow_of(snap.values).errors[-1]
    assert err.details.get("code") == ti.MISMATCH_CODE and "Nothing was substituted" in err.message
    assert snap.values["retry_ledger"]["medical"].attempts == 1     # terminal, not retried


@pytest.mark.asyncio
async def test_knee_request_knee_plan_unchanged(real_planner, tmp_path, trace):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "treatment", "knee replacement")]),
                        plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb", treatments=[KNEE, HIP]), strategy="bm25")
    await run(app, start_dated("I need a knee replacement in Malaysia"))
    snap = await app.aget_state(CONFIG)
    assert trace[0]["result_ids"] == ["tr_knee"]
    assert snap.next == ("travel_dept",)
    assert snap.values["medical_plan_options"][0].catalogue_match.treatment.entity_id == "tr_knee"


@pytest.mark.asyncio
async def test_mixed_options_keep_only_the_requested_procedure(real_planner, tmp_path, trace):
    app = real_planner([plan_message(KNEE_PLAN, HIP_PLAN)], build_kb(tmp_path / "kb", treatments=[KNEE, HIP]))
    await run(app, start_dated("I need a hip replacement in Malaysia"))
    snap = await app.aget_state(CONFIG)
    assert [o.treatment_name for o in snap.values["medical_plan_options"]] == ["Hip Replacement Surgery"]
    assert snap.next == ("travel_dept",)


@pytest.mark.asyncio
async def test_selected_medical_purpose_wins_over_vague_request_text(real_planner, tmp_path, trace):
    app = real_planner([plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb", treatments=[KNEE]))
    await run(app, start_dated("Please plan my medical trip to Malaysia", medicalPurpose="Hip replacement"))
    snap = await app.aget_state(CONFIG)
    assert not snap.values.get("medical_plan_options")
    assert workflow_of(snap.values).errors[-1].details.get("code") == ti.MISMATCH_CODE


@pytest.mark.asyncio
async def test_request_without_a_named_procedure_keeps_the_option(real_planner, tmp_path, trace):
    app = real_planner([plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb", treatments=[KNEE]))
    await run(app, start_dated("I need medical treatment in Malaysia"))
    snap = await app.aget_state(CONFIG)
    assert snap.next == ("travel_dept",)                            # undetermined: kept, approval pause guards it


@pytest.mark.asyncio
async def test_no_valid_kb_match_and_no_option_invents_nothing(real_planner, tmp_path, trace):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "treatment", "hip replacement")]),
                        plan_message()], build_kb(tmp_path / "kb", treatments=[KNEE]), strategy="bm25")
    await run(app, start_dated("I need a hip replacement in Malaysia"))
    snap = await app.aget_state(CONFIG)
    assert trace[0]["n_results"] == 0 and not snap.values.get("medical_plan_options")
    assert "did not return any treatment options" in workflow_of(snap.values).errors[-1].message
