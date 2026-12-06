"""Free text at a pause the user sees after an ended run is held (2026-12-06).

Found by the local Ollama staging pass (L09, 'yes go ahead'). When every option is over budget, the run ends at
the over-budget review (NEEDS_REVIEW) and is shown as a medical pause with options (_early_stop_payload). The
pending-choice HOLD only looked at snapshot.next, which is empty after an ended run, so the free text started a new
run on the session and the options were re-planned from the message. Now any pause shown from an ended run holds
free text exactly as a pending step does; the clinical-boundary check still comes first.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from ai_service import main
from ai_service.src.agentic.models.api import NextStepRequest
from ai_service.src.agentic.models.common import WorkflowStatus
from ai_service.src.agentic.models.medical import MedicalPlanningOutput
from test_graph_flow import CONFIG, agents, app, run, start_dated  # noqa: F401  (fixtures)
from test_ws_c_budget_gate import option

CLINICAL = "Is it safe for me to fly 3 days after surgery?"


def text(user_input):
    return NextStepRequest(user_input=user_input, session_id="s-1", user_id="user-a")


async def over_budget_review(app, agents):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option(3000, "kl-1"), option(2600, "kl-2")])
    await run(app, start_dated(budget=2000))
    snap = await app.aget_state(CONFIG)
    assert snap.next == () and snap.values["workflow"].status == WorkflowStatus.NEEDS_REVIEW
    return snap


@pytest.mark.asyncio
@pytest.mark.parametrize("words", ["yes go ahead", "the first one", "make it cheaper please"])
async def test_free_text_at_the_over_budget_review_is_held_and_runs_nothing(app, agents, words):
    before = await over_budget_review(app, agents)
    calls = (agents.medical.calls, agents.travel.calls, agents.logistics.calls)
    held = await main._prepare_stream_input(SimpleNamespace(graph=app), CONFIG, text(words))
    assert held is main.HOLD
    after = await app.aget_state(CONFIG)
    assert after.values == before.values and after.next == before.next
    assert (agents.medical.calls, agents.travel.calls, agents.logistics.calls) == calls


@pytest.mark.asyncio
async def test_the_held_reply_shows_the_same_options_with_the_hold_note(app, agents):
    before = await over_budget_review(app, agents)
    closing = await main._closing_event(SimpleNamespace(graph=app), CONFIG, note=main.HOLD_NOTE)
    assert isinstance(closing, main.InterruptEvent) and closing.data.planning_type == "medical_plans"
    assert closing.data.message == main.HOLD_NOTE
    assert [o.id for o in closing.data.output] == [o.id for o in before.values["medical_plan_options"]]


@pytest.mark.asyncio
async def test_a_clinical_question_at_an_ended_run_pause_gets_the_clinical_hold(app, agents):
    before = await over_budget_review(app, agents)
    held = await main._prepare_stream_input(SimpleNamespace(graph=app), CONFIG, text(CLINICAL))
    assert isinstance(held, main._ClinicalHold)
    assert (await app.aget_state(CONFIG)).values == before.values


@pytest.mark.asyncio
async def test_an_explicit_selection_at_the_review_is_still_accepted(app, agents):
    await over_budget_review(app, agents)
    await main._select(SimpleNamespace(graph=app), CONFIG, "kl-2")          # the structured choice still works
    assert (await app.aget_state(CONFIG)).values["final_selected_medical_plan"].id == "kl-2"
