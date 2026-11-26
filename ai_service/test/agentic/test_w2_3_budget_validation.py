# ai_service/test/agentic/test_w2_3_budget_validation.py
"""W2-3: the profile budget is validated before the medical step uses it.

A budget that was not supplied stays optional (the plan carries on and says the
budget was not checked). A budget that was supplied but can't be used (zero,
negative, non-finite, unreadable, Boolean, unsupported currency) stops the
medical step with NEEDS_INPUT, before any model call. A budget in another
currency than the estimated cost also stops it (owner decision: block): no
exchange rate is invented or fetched.

The accepted E-2 reading of the budget (budget_ceiling, calculate_budget_tool
._budget) is unchanged; see test_budget_ceiling_reading_is_unchanged.
All offline: fake agents, in-memory checkpoints, no provider or currency API.
"""
import json
import math

import pytest

from ai_service.src.agentic.graph.subgraphs import medical_subgraph as med
from ai_service.src.agentic.graph.subgraphs.medical_subgraph import (BUDGET_ABSENT, BUDGET_INVALID, BUDGET_VALID,
                                                                    budget_ceiling, validate_budget)
from ai_service.src.agentic.graph.workflow_state import BUDGET_STOP_CODES, budget_stop_message, status_of
from ai_service.src.agentic.models.common import Money, MoneyRange, ProposalStatus, WorkflowStatus
from ai_service.src.agentic.models.workflow import WorkflowStage
from test_graph_flow import CONFIG, agents, app, run, start_dated  # noqa: F401  (fixtures)


# ---------------------------------------------------------------------------
# validate_budget (unit)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value, ceiling, currency", [
    (5000, 5000.0, "USD"),
    (2500.5, 2500.5, "USD"),
    ("5000", 5000.0, "USD"),                     # the profile page's number field arrives as a string
    ("5,000", 5000.0, "USD"),
    ("3000-5000", 5000.0, "USD"),                # older range text: the upper bound, as budget_ceiling reads it
    ({"max": 5000, "currency": "USD"}, 5000.0, "USD"),
    ({"min": 3000, "max": 5000, "currency": "myr"}, 5000.0, "MYR"),
    ({"amount": 4000}, 4000.0, "USD"),           # dict without a currency: USD, as budget_ceiling reads it
    ({"amount": "4000", "currency": "SGD"}, 4000.0, "SGD"),
    (Money(amount=4000, currency="USD"), 4000.0, "USD"),
    (MoneyRange(min=1000, max=6000, currency="EUR"), 6000.0, "EUR"),
])
def test_valid_budgets(value, ceiling, currency):
    reading = validate_budget(value)
    assert reading.state == BUDGET_VALID
    assert reading.ceiling == ceiling and reading.currency == currency
    assert reading.problem is None


@pytest.mark.parametrize("value", [None, "", "   "])
def test_absent_budget_stays_optional(value):
    assert validate_budget(value).state == BUDGET_ABSENT


@pytest.mark.parametrize("value, problem", [
    (True, "not an amount"),
    (False, "not an amount"),
    (0, "zero"),
    (0.0, "zero"),
    ("0", "zero"),
    (-500, "below zero"),
    ("-500", "below zero"),
    ("−500", "below zero"),
    (float("nan"), "not a finite amount"),
    (float("inf"), "not a finite amount"),
    (float("-inf"), "not a finite amount"),
    ("about a lot", "could not be read"),
    ("nan", "could not be read"),
    ({"max": 0, "currency": "USD"}, "zero"),
    ({"max": -1, "currency": "USD"}, "below zero"),
    ({"max": True, "currency": "USD"}, "not a number"),
    ({"max": "lots", "currency": "USD"}, "not a number"),
    ({"max": float("nan"), "currency": "USD"}, "not a finite amount"),
    ({"currency": "USD"}, "no amount"),
    ({"max": 5000, "currency": "XYZ"}, "currency is not supported"),
    ({"max": 5000, "currency": "DOLLARS"}, "currency is not supported"),
    ({"max": 5000, "currency": 840}, "currency is not supported"),
    ([5000], "not an amount"),
])
def test_invalid_budgets_are_never_absent(value, problem):
    reading = validate_budget(value)
    assert reading.state == BUDGET_INVALID
    assert problem in reading.problem
    assert reading.ceiling is None


def test_budget_ceiling_reading_is_unchanged():
    # E-2 (_budget in calculate_budget_tool) reads the budget through
    # budget_ceiling; its results for these inputs must not move.
    assert budget_ceiling(0) == (0.0, "USD")
    assert budget_ceiling(-500) == (-500.0, "USD")
    assert budget_ceiling("about a lot") == (None, "USD")
    assert budget_ceiling("-500") == (500.0, "USD")
    assert budget_ceiling({"max": 5000, "currency": "myr"}) == (5000.0, "MYR")
    assert budget_ceiling({"currency": "USD"}) == (None, "USD")
    assert budget_ceiling(None) == (None, "USD")
    assert math.isnan(budget_ceiling(float("nan"))[0])


# ---------------------------------------------------------------------------
# Graph flows
# ---------------------------------------------------------------------------

def _errors(state):
    return state["workflow"].errors


@pytest.mark.parametrize("bad_budget", [True, float("nan"), float("inf"), "-500",
                                        {"max": 5000, "currency": "XYZ"}])
@pytest.mark.asyncio
async def test_invalid_budget_stops_before_any_model_call(app, agents, bad_budget):
    await run(app, start_dated(budget=bad_budget))
    snapshot = await app.aget_state(CONFIG)
    state = snapshot.values

    assert snapshot.next == ()
    assert status_of(state) == WorkflowStatus.NEEDS_INPUT
    error = _errors(state)[-1]
    assert error.stage == WorkflowStage.MEDICAL_PLANNING
    assert error.details["code"] == "budget_invalid"
    assert "budget" in error.message.lower() and "Profile page" in error.message
    # Nothing ran for an input the user has to fix.
    assert agents.medical.calls == 0
    assert agents.travel.calls == 0 and agents.verifier.calls == 0
    proposal = state["final_proposal"]
    assert proposal.status == ProposalStatus.DRAFT
    assert proposal.next_steps == [error.message]


@pytest.mark.asyncio
async def test_currency_mismatch_blocks_and_names_both_currencies(app, agents):
    await run(app, start_dated(budget={"max": 5000, "currency": "MYR"}))
    snapshot = await app.aget_state(CONFIG)
    state = snapshot.values

    assert snapshot.next == ()
    assert status_of(state) == WorkflowStatus.NEEDS_INPUT
    error = _errors(state)[-1]
    assert error.details["code"] == "budget_currency_mismatch"
    assert "MYR" in error.message and "USD" in error.message
    assert "does not convert" in error.message
    assert agents.medical.calls == 1
    assert agents.travel.calls == 0
    # No note pretends the budget was compared.
    assert "above your budget" not in (state["final_selected_medical_plan"].brief_description or "")
    proposal = state["final_proposal"]
    assert proposal.status == ProposalStatus.DRAFT
    assert proposal.financial_summary.within_budget is not True


@pytest.mark.parametrize("good_budget", [5000, "5000", {"max": 5000, "currency": "usd"}])
@pytest.mark.asyncio
async def test_valid_budget_in_the_cost_currency_carries_on(app, agents, good_budget):
    await run(app, start_dated(budget=good_budget))
    snapshot = await app.aget_state(CONFIG)

    assert snapshot.next == ("travel_dept",)
    assert status_of(snapshot.values) == WorkflowStatus.ACTIVE
    assert not any(e.details.get("code") in BUDGET_STOP_CODES for e in _errors(snapshot.values))


@pytest.mark.asyncio
async def test_unknown_cost_with_another_currency_is_not_a_mismatch(app, agents):
    # No cost means nothing to compare (unchanged): the plan carries on and E-2
    # reports the cost as unknown later.
    agents.medical.response.medical_plan_options[0].estimated_cost = None
    await run(app, start_dated(budget={"max": 5000, "currency": "MYR"}))
    assert (await app.aget_state(CONFIG)).next == ("travel_dept",)


@pytest.mark.asyncio
async def test_a_fixed_budget_in_a_new_run_clears_the_stop(app, agents):
    await run(app, start_dated(budget=0))
    assert budget_stop_message((await app.aget_state(CONFIG)).values) is not None

    await run(app, start_dated(budget=5000))
    snapshot = await app.aget_state(CONFIG)
    assert snapshot.next == ("travel_dept",)
    assert budget_stop_message(snapshot.values) is None
    assert not any(e.details.get("code") in BUDGET_STOP_CODES for e in _errors(snapshot.values))


@pytest.mark.asyncio
async def test_travel_missing_details_stop_is_not_a_budget_stop(app, agents):
    # After a budget stop, a later run that stops in travel for missing details
    # must keep the travel wording (the old budget error is gone).
    await run(app, start_dated(budget=0))
    await run(app, start_dated(budget=5000, origin=""))
    await run(app, None)  # approve the medical plan -> travel needs the departure city
    state = (await app.aget_state(CONFIG)).values
    assert status_of(state) == WorkflowStatus.NEEDS_INPUT
    assert budget_stop_message(state) is None
    assert state["final_proposal"].next_steps == ["Tell us your departure city and preferred travel dates."]


# ---------------------------------------------------------------------------
# API: what the frontend receives
# ---------------------------------------------------------------------------

def _closing_event(monkeypatch, budget, session):
    from fastapi.testclient import TestClient
    from pydantic import TypeAdapter
    from ai_service.main import app as api
    from ai_service.src.agentic.models.api import StreamEvent

    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    events = TypeAdapter(StreamEvent)
    body = {"session_id": session, "user_input": "I need a knee replacement in Malaysia",
            "session_state": {"user_profile": {"originCity": "Jakarta", "departureDate": "2026-12-01",
                                               "returnDate": "2026-12-20", "treatmentDate": "2026-12-03",
                                               "estimatedBudget": budget}}}
    with TestClient(api) as client:
        with client.stream("POST", "/chat/stream", json=body) as r:
            lines = [l[6:] for l in r.iter_lines() if l.startswith("data: ") and l != "data: [DONE]"]
    return events.validate_python(json.loads(lines[-1]))


@pytest.mark.parametrize("budget, code_word", [(0, "zero"), ({"max": 5000, "currency": "MYR"}, "MYR")])
def test_api_sends_a_medical_budget_stop_not_the_travel_template(monkeypatch, agents, budget, code_word):
    closing = _closing_event(monkeypatch, budget, f"w2-3-api-{code_word}")
    assert closing.type == "interrupt"
    assert closing.data.planning_type == "medical_plans"
    assert closing.data.output == []
    assert "budget" in closing.data.message.lower() and code_word in closing.data.message
    assert closing.data.recovery_stop is None
