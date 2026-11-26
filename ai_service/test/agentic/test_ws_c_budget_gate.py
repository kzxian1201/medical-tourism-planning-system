# ai_service/test/agentic/test_ws_c_budget_gate.py
"""WS-C / P7-RM-24: one budget gate for every medical plan and every path to travel.

* item 9: the planner gates every option, not only options[0];
* items 3-5: a selected card is gated before travel (P-2, P-3), and a redo to
  travel never skips the gate (P-4, P-4b); the over-budget choice is keyed on
  its budget_review code (N-2) and an approval is recorded (N-3);
* item 10d (N-1): a cost whose currency was not stated is "currency unknown",
  never USD by default, and never passes;
* items 11-13: unknown is never 0 in the budget tool (disclosed, not counted);
* item 14 / D-14 (frozen): the return flight keeps the estimate INCOMPLETE and
  within_budget is never True. BUDGET_TOLERANCE stays 20 %.

Offline: scripted agents, in-memory checkpoints, no model, network or database.
"""
from types import SimpleNamespace

import pytest

from ai_service.main import InvalidDecision, _pending_step, _redo, _select
from ai_service.src.agentic.graph.subgraphs import medical_subgraph as med
from ai_service.src.agentic.graph.workflow_state import (BUDGET_REVIEW_CODE, BUDGET_STOP_CODES, budget_review,
                                                         budget_stop_message, status_of, update_workflow)
from ai_service.src.agentic.models.budget import BudgetStatus
from ai_service.src.agentic.models.common import MoneyRange, ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.currency_evidence import medical_currency_record
from ai_service.src.agentic.models.medical import MedicalPlanningOutput
from ai_service.src.agentic.policies import budget_gate as gate_module
from ai_service.src.agentic.policies.budget import BUDGET_TOLERANCE
from ai_service.src.agentic.policies.budget_gate import GateState, budget_gate
from ai_service.src.agentic.tools.calculate_budget_tool import RETURN_FLIGHT, summarise_budget
from test_e22_budget_lite import component, dated, stated_state
from test_graph_flow import CONFIG, agents, app, medical_option, profile, run, start_dated  # noqa: F401
from test_r3_hitl_input import assert_rejected_without_change, checkpoint
from test_tools_common import make_config


def server(app):
    return SimpleNamespace(graph=app)


def option(cost, plan_id, currency="USD"):
    plan = medical_option(cost=cost, plan_id=plan_id)
    if currency is None:
        plan.estimated_cost = MoneyRange(min=cost, max=cost)               # currency left to the default
    else:
        plan.estimated_cost = MoneyRange(min=cost, max=cost, currency=currency)
    return plan


def gate(plan, budget):
    reading = med.validate_budget(budget)
    return budget_gate(plan, reading, {"medical": medical_currency_record([plan])})


async def state_of(app):
    return (await app.aget_state(CONFIG)).values


# ---------------------------------------------------------------------------
# TD-W3-01 / TD-W3-15: the gate alone (pure), parity with the old G-0..G-4
# ---------------------------------------------------------------------------

def test_the_reading_states_agree_with_the_medical_subgraph():
    assert (gate_module.READING_ABSENT, gate_module.READING_VALID, gate_module.READING_INVALID) == (
        med.BUDGET_ABSENT, med.BUDGET_VALID, med.BUDGET_INVALID)


def test_frozen_values_are_unchanged():
    assert BUDGET_TOLERANCE == 0.20
    assert BUDGET_REVIEW_CODE not in BUDGET_STOP_CODES
    assert {"budget_invalid", "budget_currency_mismatch", "budget_currency_unknown"} == BUDGET_STOP_CODES
    assert RETURN_FLIGHT == "return flight"


@pytest.mark.parametrize("cost, budget, expected", [
    (3000, 5000, GateState.OK),
    (5000, 5000, GateState.OK),
    (6000, 5000, GateState.WITHIN_TOLERANCE),                  # exactly 20 % over: tolerated (strict ">")
    (6000.01, 5000, GateState.OVER_TOLERANCE),                 # 20 % + epsilon
    (3000, 2000, GateState.OVER_TOLERANCE),
    (3000, None, GateState.NO_BUDGET),
    (3000, 0, GateState.BUDGET_INVALID),
    (3000, {"max": 5000, "currency": "MYR"}, GateState.CURRENCY_MISMATCH),
])
def test_gate_states(cost, budget, expected):
    assert gate(option(cost, "kl-1"), budget).state is expected


def test_gate_notes_match_the_old_check_budget_text():
    plan = option(2700, "kl-1")
    result = gate(plan, 2500)
    assert result.state is GateState.WITHIN_TOLERANCE
    assert result.note == med.check_budget(plan, profile(budget=2500))
    assert gate(option(3000, "kl-1"), 5000).note is None              # within: nothing to say, never "within budget"


def test_no_cost_is_not_checked_and_not_zero():
    plan = option(3000, "kl-1")
    plan.estimated_cost = None
    result = gate(plan, 5000)
    assert result.state is GateState.COST_UNKNOWN and result.passes and result.cost is None


@pytest.mark.parametrize("budget", [5000, {"max": 5000, "currency": "MYR"}])
def test_N1_an_unstated_currency_is_unknown_never_usd(budget):
    result = gate(option(3000, "kl-1", currency=None), budget)
    assert result.state is GateState.CURRENCY_UNKNOWN
    assert not result.passes and not result.needs_approval
    assert result.cost_currency is None and result.over is None           # not compared
    assert "USD" not in result.note.replace("budget in USD", "")


def test_N1_a_plan_without_an_id_has_no_currency_evidence():
    plan = option(3000, None)
    assert gate(plan, 5000).state is GateState.CURRENCY_UNKNOWN
    assert budget_gate(plan, med.validate_budget(5000), None).state is GateState.CURRENCY_UNKNOWN


def test_N1_without_a_budget_an_unstated_currency_does_not_matter():
    assert gate(option(3000, "kl-1", currency=None), None).state is GateState.NO_BUDGET


# ---------------------------------------------------------------------------
# Item 9: the planner gates every option
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_every_option_gets_its_own_result_and_note(app, agents):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[
        option(3000, "kl-1"), option(2200, "kl-2"), option(1500, "kl-3"), option(1800, "kl-4", "EUR"),
        option(1800, "kl-5", None)])
    await run(app, start_dated(budget=2000))
    snapshot = await app.aget_state(CONFIG)
    state = snapshot.values
    plans = state["medical_plan_options"]

    assert snapshot.next == ("travel_dept",)                               # kl-2 and kl-3 pass
    assert status_of(state) == WorkflowStatus.ACTIVE
    # The first option is over tolerance, so it is not the default plan.
    assert state["final_selected_medical_plan"].id == "kl-2"
    assert "50% above your budget" in plans[0].brief_description
    assert "only if you choose it" in plans[0].brief_description
    assert "10% above your budget" in plans[1].brief_description
    assert "above your budget" not in (plans[2].brief_description or "")
    assert "EUR" in plans[3].brief_description and "does not convert" in plans[3].brief_description
    assert "without a currency" in plans[4].brief_description


@pytest.mark.asyncio
async def test_all_options_over_stops_for_review_with_a_code(app, agents):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option(3000, "kl-1"), option(2600, "kl-2")])
    await run(app, start_dated(budget=2000))
    snapshot = await app.aget_state(CONFIG)
    state = snapshot.values

    assert snapshot.next == () and agents.travel.calls == 0
    assert status_of(state) == WorkflowStatus.NEEDS_REVIEW
    error = state["workflow"].errors[-1]
    assert error.details["code"] == BUDGET_REVIEW_CODE
    assert error.details["option_position"] == 1 and error.details["blocked_positions"] == [1, 2]
    assert "Travel planning is paused" in error.message
    assert state["final_proposal"].status == ProposalStatus.NEEDS_REVIEW
    assert _pending_step(state, snapshot.next) == "over_budget"


@pytest.mark.asyncio
async def test_currency_stop_only_when_no_option_passes(app, agents):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option(3000, "kl-1", "EUR"),
                                                                          option(3000, "kl-2")])
    await run(app, start_dated(budget=5000))
    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)
    assert (await state_of(app))["final_selected_medical_plan"].id == "kl-2"

    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option(3000, "kl-1", "EUR"),
                                                                          option(3000, "kl-2", "EUR")])
    await run(app, start_dated(budget=5000))
    state = await state_of(app)
    assert state["workflow"].errors[-1].details["code"] == "budget_currency_mismatch"
    assert agents.travel.calls == 0


# ---------------------------------------------------------------------------
# N-1 through the graph (TD-W3-02 / TD-W3-03, after the fix)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("budget", [5000, {"max": 5000, "currency": "MYR"}])
@pytest.mark.asyncio
async def test_N1_unstated_currency_stops_before_travel(app, agents, budget):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option(3000, "kl-1", None)])
    await run(app, start_dated(budget=budget))
    snapshot = await app.aget_state(CONFIG)
    state = snapshot.values

    assert snapshot.next == () and agents.travel.calls == 0
    assert status_of(state) == WorkflowStatus.NEEDS_INPUT
    assert state["workflow"].errors[-1].details["code"] == "budget_currency_unknown"
    message = budget_stop_message(state)
    assert "did not say which currency" in message and "cost is in USD" not in message
    assert state["final_proposal"].status == ProposalStatus.DRAFT
    assert state["final_proposal"].financial_summary.within_budget is not True
    # Nothing waits for a choice at this stop.
    with pytest.raises(InvalidDecision):
        await _select(server(app), CONFIG, "kl-1")


@pytest.mark.asyncio
async def test_N1_unstated_currency_without_a_budget_carries_on(app, agents):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option(3000, "kl-1", None)])
    await run(app, start_dated(budget=None))
    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)


# ---------------------------------------------------------------------------
# Items 3-4: a selected card goes through the gate (P-2, P-3)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_P2_an_over_tolerance_card_at_the_medical_pause_stops_for_approval(app, agents):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option(1500, "kl-1"), option(3000, "kl-2")])
    await run(app, start_dated(budget=2000))
    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)

    await _select(server(app), CONFIG, "kl-2")
    await run(app, None)                                                   # what the API does after a choice
    snapshot = await app.aget_state(CONFIG)
    state = snapshot.values
    assert agents.travel.calls == 0                                        # not silently on to travel
    assert snapshot.next == ()
    assert status_of(state) == WorkflowStatus.NEEDS_REVIEW
    assert state["final_selected_medical_plan"].id == "kl-2"
    review = state["workflow"].errors[-1]
    assert review.details["code"] == BUDGET_REVIEW_CODE and review.details["card_id"] == "kl-2"
    assert _pending_step(state, snapshot.next) == "over_budget"

    # Choosing it again at the over-budget stop is the approval (recorded).
    await _select(server(app), CONFIG, "kl-2")
    approved = budget_review(await state_of(app))
    assert approved.details["approved"] is True and approved.details["approved_card_id"] == "kl-2"
    assert approved.details["approved_option_position"] == 2
    await run(app, None)
    assert agents.travel.calls == 1
    assert (await state_of(app))["final_selected_medical_plan"].id == "kl-2"


@pytest.mark.asyncio
async def test_P2_a_within_tolerance_card_carries_on(app, agents):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option(1500, "kl-1"), option(2200, "kl-2")])
    await run(app, start_dated(budget=2000))
    await _select(server(app), CONFIG, "kl-2")
    await run(app, None)
    assert agents.travel.calls == 1
    assert (await state_of(app))["final_selected_medical_plan"].id == "kl-2"


@pytest.mark.parametrize("currency", ["EUR", None])
@pytest.mark.asyncio
async def test_P2_a_card_that_cannot_be_compared_is_rejected_without_change(app, agents, currency):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option(1500, "kl-1"),
                                                                          option(1500, "kl-2", currency)])
    await run(app, start_dated(budget=2000))
    await assert_rejected_without_change(app, agents, _select(server(app), CONFIG, "kl-2"))
    with pytest.raises(InvalidDecision, match="Pick another option"):
        await _select(server(app), CONFIG, "kl-2")


@pytest.mark.asyncio
async def test_P3_an_uncomparable_card_at_the_over_budget_stop_is_rejected(app, agents):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option(3000, "kl-1"),
                                                                          option(1500, "kl-2", "EUR")])
    await run(app, start_dated(budget=2000))
    assert status_of(await state_of(app)) == WorkflowStatus.NEEDS_REVIEW
    await assert_rejected_without_change(app, agents, _select(server(app), CONFIG, "kl-2"))


@pytest.mark.asyncio
async def test_P3_approving_the_stopped_card_is_recorded_and_resumes_travel(app, agents):
    await run(app, start_dated(budget=2000))                               # 3000 vs 2000: 50 % over
    await _select(server(app), CONFIG, "kl-1")
    review = budget_review(await state_of(app))
    assert review.details["approved"] is True and review.details["approved_gate_state"] == "over_tolerance"
    await run(app, None)
    assert agents.travel.calls == 1


def test_N2_a_review_stop_without_the_budget_code_is_not_the_over_budget_choice():
    state = {"medical_plan_options": [medical_option()], "final_selected_medical_plan": medical_option()}
    state.update(update_workflow(state, status=WorkflowStatus.NEEDS_REVIEW))
    assert _pending_step(state, ()) is None


# ---------------------------------------------------------------------------
# Item 5: redo to travel never skips the gate (P-4, P-4b)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_P4_redo_travel_at_the_over_budget_stop_is_refused(app, agents):
    await run(app, start_dated(budget=2000))
    await assert_rejected_without_change(app, agents, _redo(server(app), CONFIG, "travel_dept", None))
    await assert_rejected_without_change(app, agents, _redo(server(app), CONFIG, "logistics_dept", None))


@pytest.mark.asyncio
async def test_P4_redo_travel_at_a_currency_stop_is_refused(app, agents):
    await run(app, start_dated(budget={"max": 5000, "currency": "MYR"}))
    assert budget_stop_message(await state_of(app)) is not None
    await assert_rejected_without_change(app, agents, _redo(server(app), CONFIG, "travel_dept", None))


@pytest.mark.asyncio
async def test_P4b_redo_travel_with_stale_options_at_an_invalid_budget_stop_is_refused(app, agents):
    await run(app, start_dated(budget=5000))                               # options written by a good run
    await run(app, start_dated(budget=0))                                  # G-0 stop; options stay in state
    state = await state_of(app)
    assert state["medical_plan_options"] and budget_stop_message(state) is not None
    await assert_rejected_without_change(app, agents, _redo(server(app), CONFIG, "travel_dept", None))
    await assert_rejected_without_change(app, agents, _redo(server(app), CONFIG, "logistics_dept", None))


@pytest.mark.asyncio
async def test_redo_medical_at_a_budget_stop_still_works(app, agents):
    await run(app, start_dated(budget=2000))
    await _redo(server(app), CONFIG, "medical_dept", None)
    await run(app, None)
    assert agents.medical.calls == 2


@pytest.mark.asyncio
async def test_redo_travel_after_an_approval_is_allowed_and_regated(app, agents):
    await run(app, start_dated(budget=2000))
    await _select(server(app), CONFIG, "kl-1")                             # approved
    await run(app, None)
    assert (await app.aget_state(CONFIG)).next == ("logistics_dept",)
    await _redo(server(app), CONFIG, "travel_dept", "a cheaper hotel please")
    await run(app, None)
    assert agents.travel.calls == 2


@pytest.mark.asyncio
async def test_redo_travel_with_an_ungated_selected_plan_is_refused(app, agents):
    # A plan in state that is over tolerance and was never approved (e.g.
    # written by an older code path) cannot be released by a travel redo.
    await run(app, start_dated(budget=5000))
    await run(app, None)
    assert (await app.aget_state(CONFIG)).next == ("logistics_dept",)
    over = option(9000, "kl-1")
    await app.aupdate_state(CONFIG, {"final_selected_medical_plan": over, "medical_plan_options": [over],
                                     "currency_evidence": {"medical": medical_currency_record([over])}})
    before = await checkpoint(app)
    with pytest.raises(InvalidDecision, match="budget decision"):
        await _redo(server(app), CONFIG, "travel_dept", None)
    assert await checkpoint(app) == before


# ---------------------------------------------------------------------------
# Items 11-13: unknown is never 0 in the budget tool (TD-W3-10, TD-W3-11)
# ---------------------------------------------------------------------------

def _logistics(**pickup):
    return {"airport_pick_up_details": {"id": "t-1", "service_name": "Pick-up", "type": "car", "provider": "x",
                                        "country": "MY", "city": "KL", **pickup}}


def _summary(tmp_path, state, daily=None):
    config = make_config(tmp_path)
    if daily is not None:
        config.domain.local_transport_daily_cost_usd = daily
    return summarise_budget(config, state)[0]


def test_item11_a_pickup_without_a_price_is_disclosed_not_zero(tmp_path):
    summary = _summary(tmp_path, stated_state(logistics_plan=_logistics(estimated_cost_per_transfer=None)))
    logistics = component(summary, "logistics")
    assert "Airport transfer price unknown" in logistics.notes
    assert "Airport transfers:" not in logistics.notes
    # Local transport (10 days x 20 USD) is the only logistics amount counted.
    assert logistics.estimated_cost.amount == 200


def test_item11_an_invalid_pickup_price_is_disclosed_not_zero(tmp_path):
    summary = _summary(tmp_path, stated_state(logistics_plan=_logistics(estimated_cost_per_transfer_usd="abc")))
    logistics = component(summary, "logistics")
    assert "not a valid amount" in logistics.notes
    assert logistics.estimated_cost.amount == 200


@pytest.mark.parametrize("daily", [0, -5])
def test_item13_a_zero_or_negative_daily_rate_is_disclosed_not_added(tmp_path, daily):
    summary = _summary(tmp_path, stated_state(logistics_plan={"dietary_recommendations": [{"name": "x"}]}), daily)
    logistics = component(summary, "logistics")
    assert "no usable daily rate" in logistics.notes
    assert logistics.estimated_cost is None and logistics.counted_in_total is False


def test_item12_non_usd_local_transport_is_disclosed_not_added(tmp_path):
    state = stated_state(logistics_plan={"dietary_recommendations": [{"name": "x"}]},
                         **dated(budget={"max": 50000, "currency": "MYR"}))
    logistics = component(_summary(tmp_path, state), "logistics")
    assert "rate is in USD" in logistics.notes and "MYR" in logistics.notes
    assert logistics.estimated_cost is None and logistics.counted_in_total is False


# ---------------------------------------------------------------------------
# Item 14 / D-14 (frozen): the return flight keeps the estimate incomplete
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("budget", [None, 3000, 20000, 10 ** 9])
def test_D14_within_budget_is_never_true_while_the_return_flight_is_unpriced(tmp_path, budget):
    state = stated_state(logistics_plan=_logistics(estimated_cost_per_transfer={"amount": 10, "currency": "USD"}),
                         currency_evidence={**stated_state()["currency_evidence"],
                                            "logistics": {"plan": {"estimated_cost_per_transfer": "USD"}}},
                         **dated(budget=budget))
    summary = _summary(tmp_path, state)
    assert RETURN_FLIGHT in summary.missing_components
    assert summary.budget_status == BudgetStatus.INCOMPLETE
    assert summary.within_budget is not True
    assert any("Return flight not priced" in n for n in summary.notes)
    if budget is not None:
        assert not any("Within your budget" in n for n in summary.notes)
