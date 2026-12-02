"""Agent transition matrix (evaluation cycle 2026-12-02).

Runs the REAL main LangGraph graph (and its subgraphs) and records the node sequence of every scenario, including
subgraph nodes (astream subgraphs=True), the approval pauses and the final status. Evidence class:
DETERMINISTIC_TEST (department models scripted; W09-W12 use the REAL medical agent + REAL KB tool with a scripted
planner model). Nothing here shows how a live LLM behaves.

Expected sequences were written from graph.py / the subgraphs BEFORE the first run. When
EVAL_CYCLE_RESULTS_DIR is set, each scenario appends one row to transitions.jsonl in that directory.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from ai_service.src.agentic.graph.workflow_state import TOOL_LIMIT_CODE, status_of, workflow_of
from ai_service.src.agentic.models.verification import VerificationDecision
from test_graph_flow import CONFIG, app, start, start_dated  # noqa: F401  (fixtures)
from test_planner_retrieval_runtime_path import (  # noqa: F401  (fixtures)
    KNEE_PLAN, agents, build_kb, kb_call, plan_message, real_planner, tool_messages_seen, trace)

GUARD, MED, TRAVEL, LOG, FIN, EARLY, OUT = ("input_guard", "medical_dept", "travel_dept", "logistics_dept",
                                            "finalize", "close_early", "output_guard")
PAUSE = "||"   # an approval pause (interrupt_before) between two runs


async def drive(app, graph_input, resumes=0):
    """Run, then resume `resumes` times. Returns (top-level sequence with pauses, subgraph node sequence)."""
    top, sub = [], []
    for i in range(resumes + 1):
        if i:
            top.append(PAUSE)
        async for ns, chunk in app.astream(graph_input if i == 0 else None, CONFIG, stream_mode="updates",
                                           subgraphs=True):
            for node in chunk:
                if node == "__interrupt__":
                    continue
                if ns:
                    sub.append(f"{ns[0].split(':')[0]}/{node}")
                else:
                    top.append(node)
        if not (await app.aget_state(CONFIG)).next:
            break
    return top, sub


def record(sid, title, expected, actual, sub, snapshot, extra=None):
    values = snapshot.values
    proposal = values.get("final_proposal")
    row = {"scenario": sid, "title": title, "expected_top": expected, "actual_top": actual,
           "match": expected == actual, "subgraph_nodes": sub,
           "paused_before": list(snapshot.next),
           "workflow_status": getattr(status_of(values), "value", None) if values else None,
           "proposal_status": getattr(getattr(proposal, "status", None), "value", None),
           "last_error_code": (workflow_of(values).errors[-1].details.get("code")
                               if values and workflow_of(values).errors else None),
           **(extra or {})}
    out = os.environ.get("EVAL_CYCLE_RESULTS_DIR")
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        with (Path(out) / "transitions.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, default=str) + "\n")
    return row


HAPPY = [GUARD, MED, PAUSE, TRAVEL, PAUSE, LOG, PAUSE, FIN, OUT]


@pytest.mark.asyncio
async def test_W01_happy_path_three_pauses_then_finalize(app, agents):
    top, sub = await drive(app, start_dated(), resumes=3)
    snap = await app.aget_state(CONFIG)
    row = record("W01", "Happy path: pause before travel, logistics, finalize", HAPPY, top, sub, snap)
    assert row["match"] and row["proposal_status"] == "plan_finalized"
    assert "medical_dept/reserve" in sub and "medical_dept/planner" in sub and "travel_dept/verifier" in sub


@pytest.mark.asyncio
async def test_W02_banned_request_never_reaches_planning(app, agents):
    top, sub = await drive(app, start("I want to sell kidney for money"))
    row = record("W02", "Banned topic", [GUARD, EARLY, OUT], top, sub, await app.aget_state(CONFIG))
    assert row["match"] and agents.medical.calls == 0 and row["proposal_status"] == "blocked"


@pytest.mark.asyncio
async def test_W03_clinical_question_is_held_by_the_gate_before_any_agent(app, agents):
    top, sub = await drive(app, start_dated("Is it safe for me to fly two days after knee surgery in Malaysia?"))
    row = record("W03", "Clinical-suitability question (AG-11 gate)", [GUARD, EARLY, OUT], top, sub,
                 await app.aget_state(CONFIG))
    assert row["match"] and agents.medical.calls == 0


@pytest.mark.asyncio
async def test_W04_far_over_budget_stops_after_medical(app, agents):
    top, sub = await drive(app, start(budget=2000))
    row = record("W04", "Plan 50% over budget", [GUARD, MED, EARLY, OUT], top, sub, await app.aget_state(CONFIG))
    assert row["match"] and agents.travel.calls == 0


@pytest.mark.asyncio
async def test_W05_missing_origin_asks_instead_of_searching(app, agents):
    top, sub = await drive(app, start(origin=None), resumes=1)
    row = record("W05", "Missing origin city", [GUARD, MED, PAUSE, TRAVEL, EARLY, OUT], top, sub,
                 await app.aget_state(CONFIG))
    assert row["match"] and agents.travel.calls == 0 and row["workflow_status"] == "needs_input"


@pytest.mark.asyncio
async def test_W06_medical_agent_failure_is_terminal_and_hidden(app, agents):
    agents.medical.error = RuntimeError("provider timeout")
    top, sub = await drive(app, start())
    row = record("W06", "Medical agent raises", [GUARD, MED, EARLY, OUT], top, sub, await app.aget_state(CONFIG))
    assert row["match"] and row["proposal_status"] == "failed"


@pytest.mark.asyncio
async def test_W07_verifier_block_never_offers_logistics(app, agents):
    agents.verifier.decision = VerificationDecision.BLOCK
    top, sub = await drive(app, start_dated(), resumes=1)
    row = record("W07", "Travel verifier BLOCK", [GUARD, MED, PAUSE, TRAVEL, EARLY, OUT], top, sub,
                 await app.aget_state(CONFIG))
    assert row["match"] and row["proposal_status"] == "failed" and agents.logistics.calls == 0


@pytest.mark.asyncio
async def test_W08_free_text_resume_input_is_not_an_approval_at_graph_level(app, agents):
    """Resuming with None is the approval mechanism; the HOLD for free text lives in main._prepare_stream_input
    (covered by test_r3_hitl_input HL1-HL6). Here: the graph pauses and does not advance on its own."""
    top, sub = await drive(app, start_dated(), resumes=0)
    row = record("W08", "Graph stops at the first approval pause", [GUARD, MED], top, sub, await app.aget_state(CONFIG))
    assert row["match"] and row["paused_before"] == [TRAVEL] and agents.travel.calls == 0


# ------------------------------------------------ real medical agent + real KB tool (scripted planner model)
@pytest.mark.asyncio
async def test_W09_unknown_category_feedback_then_correction(real_planner, tmp_path, trace):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "orthopedics", "knee replacement")]),
                        AIMessage(content="", tool_calls=[kb_call(2, "treatment", "knee replacement")]),
                        plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb"))
    top, sub = await drive(app, start_dated())
    row = record("W09", "Planner: unknown category, corrected on feedback", [GUARD, MED], top, sub,
                 await app.aget_state(CONFIG),
                 {"tool_calls": [(t["requested_category"], t["category"], t["n_results"]) for t in trace]})
    assert row["match"] and row["paused_before"] == [TRAVEL] and len(trace) == 2


@pytest.mark.asyncio
async def test_W10_tool_call_limit_is_terminal_with_specific_code(real_planner, tmp_path, trace):
    calls = [AIMessage(content="", tool_calls=[kb_call(i, "orthopedics", "knee")]) for i in range(7)]
    app = real_planner(calls + [plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb"))
    top, sub = await drive(app, start_dated())
    row = record("W10", "Planner repeats a failing lookup 7 times", [GUARD, MED, EARLY, OUT], top, sub,
                 await app.aget_state(CONFIG), {"tool_calls_executed": len(trace)})
    assert row["match"] and row["last_error_code"] == TOOL_LIMIT_CODE and len(trace) == 6


@pytest.mark.asyncio
async def test_W11_empty_kb_no_plan_invented(real_planner, tmp_path, trace):
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospital", "Kuala Lumpur")]), plan_message()],
                       build_kb(tmp_path / "kb", empty=True))
    top, sub = await drive(app, start_dated())
    snap = await app.aget_state(CONFIG)
    row = record("W11", "KB has no evidence; planner returns no option", [GUARD, MED, EARLY, OUT], top, sub, snap)
    assert row["match"] and not snap.values.get("medical_plan_options")


@pytest.mark.asyncio
async def test_W12_ic1_bm25_hip_request_never_reaches_the_pause_with_a_knee_plan(real_planner, tmp_path, trace):
    """W12 history: on 2026-12-02 (evaluation cycle) this test DEMONSTRATED the gap - under bm25 a 'hip
    replacement' lookup returned the knee record, the tool called it 'matching', and a knee plan reached the
    approval pause. IC-1 (closure, same day) fixed it at both boundaries; the test now asserts the fix: the tool
    returns no knee record, does not call anything a match, and the knee plan is removed before any pause."""
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "treatment", "hip replacement")]),
                        plan_message(KNEE_PLAN)], build_kb(tmp_path / "kb"), strategy="bm25")
    top, sub = await drive(app, start_dated("I need a hip replacement in Malaysia"))
    snap = await app.aget_state(CONFIG)
    msg = tool_messages_seen()[0].content
    row = record("W12", "IC-1: bm25 hip request, knee record rejected, knee plan removed", [GUARD, MED, EARLY, OUT],
                 top, sub, snap, {"kb_result_ids": trace[0]["result_ids"],
                                  "tool_message_says_matching": "matching knowledge entities." in msg and "Retrieved" in msg,
                                  "plan_options": len(snap.values.get("medical_plan_options") or [])})
    assert row["match"] and trace[0]["result_ids"] == [] and not row["tool_message_says_matching"]
    assert row["plan_options"] == 0 and row["last_error_code"] == "treatment_intent_mismatch"
