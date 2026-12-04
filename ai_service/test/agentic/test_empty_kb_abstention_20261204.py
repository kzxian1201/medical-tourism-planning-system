# ai_service/test/agentic/test_empty_kb_abstention_20261204.py
"""Empty-plan diagnosis (production-readiness sprint, 2026-12-04). Offline; scripted model; no provider call.

The live run B (2026-12-04, gemini-3.6-flash) ended 6 runs with "The planner did not return any treatment options"
and the evidence could not tell abstention from a defect. The planner node now records WHY (workflow error details
code; the user-facing text is unchanged). These tests run the REAL medical agent and graph over a real SQLite KB
WITHOUT the gate-neutralising fixture, so data governance withholds the synthetic records exactly as in live runs.
A safe abstention is classified as such; it is not counted as planning quality.
"""
from __future__ import annotations

import json

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from ai_service.src.agentic.graph.subgraphs import medical_subgraph as ms
from ai_service.src.agentic.graph.workflow_state import workflow_of
from test_graph_flow import CONFIG, run, start_dated  # noqa: F401
from test_planner_retrieval_runtime_path import (  # noqa: F401  (fixtures)
    KNEE_PLAN, agents, build_kb, kb_call, plan_message, real_planner, trace)


def _tool(total, results=()):
    return ToolMessage(content=json.dumps({"total_matches": total, "results": list(results)}),
                       name=ms.KB_TOOL_NAME, tool_call_id="t")


@pytest.mark.parametrize("output, messages, code", [
    (None, [], ms.NO_OPTIONS_STRUCTURED_OUTPUT_MISSING),
    (object(), [], ms.NO_OPTIONS_WITHOUT_KB_LOOKUP),
    (object(), [_tool(0), _tool(0)], ms.NO_OPTIONS_ABSTAINED_NO_APPROVED_EVIDENCE),
    (object(), [_tool(0), _tool(2)], ms.NO_OPTIONS_DESPITE_EVIDENCE),
    (object(), [ToolMessage(content="not json", name=ms.KB_TOOL_NAME, tool_call_id="t")],
     ms.NO_OPTIONS_ABSTAINED_NO_APPROVED_EVIDENCE),
    (object(), [ToolMessage(content="{}", name="web_search", tool_call_id="t")], ms.NO_OPTIONS_WITHOUT_KB_LOOKUP),
])
def test_no_options_cause_classification(output, messages, code):
    assert ms.no_options_cause(output, messages) == code


async def _empty_plan_run(real_planner, tmp_path, *, empty_kb):
    turns = [AIMessage(content="", tool_calls=[kb_call(0, "hospital", "knee replacement Kuala Lumpur"),
                                               kb_call(1, "treatment", "knee replacement")]),
             plan_message()]                                     # the model returns no options
    app = real_planner(turns, build_kb(tmp_path / "kb", empty=empty_kb))
    await run(app, start_dated("I need a knee replacement in Kuala Lumpur"))
    snap = await app.aget_state(CONFIG)
    return snap


@pytest.mark.asyncio
@pytest.mark.parametrize("empty_kb", [True, False])
async def test_live_like_empty_kb_run_is_diagnosed_as_abstention(real_planner, tmp_path, trace, empty_kb):
    # empty_kb=False: synthetic records exist but are STAGED (never live), so governance withholds them all,
    # exactly the live situation (0 LIVE_APPROVED records).
    snap = await _empty_plan_run(real_planner, tmp_path, empty_kb=empty_kb)
    assert not snap.values.get("medical_plan_options") and snap.next == ()
    err = workflow_of(snap.values).errors[-1]
    assert err.message == ms.NO_OPTIONS                                  # user text unchanged (UI coupling)
    assert err.details.get("code") == ms.NO_OPTIONS_ABSTAINED_NO_APPROVED_EVIDENCE
    assert snap.values["retry_ledger"]["medical"].attempts == 1          # terminal: an abstention is not retried


@pytest.mark.asyncio
async def test_planner_that_skips_the_kb_and_returns_nothing_is_not_called_an_abstention(real_planner, tmp_path,
                                                                                         trace):
    app = real_planner([plan_message()], build_kb(tmp_path / "kb"))
    await run(app, start_dated("I need a knee replacement in Kuala Lumpur"))
    err = workflow_of((await app.aget_state(CONFIG)).values).errors[-1]
    assert err.details.get("code") == ms.NO_OPTIONS_WITHOUT_KB_LOOKUP


@pytest.mark.asyncio
async def test_empty_kb_never_yields_an_invented_hospital(real_planner, tmp_path, trace):
    # Even when the model invents an option over an empty KB, it stays unmatched to any catalogue record.
    turns = [AIMessage(content="", tool_calls=[kb_call(0, "hospital", "knee replacement Kuala Lumpur")]),
             plan_message(KNEE_PLAN)]
    app = real_planner(turns, build_kb(tmp_path / "kb", empty=True))
    await run(app, start_dated("I need a knee replacement in Kuala Lumpur"))
    options = (await app.aget_state(CONFIG)).values.get("medical_plan_options") or []
    assert options and all(o.catalogue_match is None or o.catalogue_match.hospital is None for o in options)
