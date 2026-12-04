# ai_service/test/agentic/test_e22_budget_lite.py
"""E-2.2 / E-2.3: Budget Lite arithmetic, value classes and the budget comparison.

Owner decisions: D-3 (KB seed ranges stated in USD), D-4 (model-reported amounts
count towards an indicative total, labelled), D-4c (a model currency counts only
if the parsed output stated it), D-14 (return flight unknown; tri-state
within_budget; an incomplete estimate never blocks the final proposal).

Offline. The seed-range tests use a throwaway knowledge base in tmp_path, never
the project database.
"""
import json
import sqlite3

import pytest

from ai_service.src.agentic.models.budget import BudgetStatus, BudgetValueClass
from ai_service.src.agentic.models.common import Money, MoneyRange, OperationStatus, ProposalStatus
from ai_service.src.agentic.policies.budget import BUDGET_TOLERANCE
from ai_service.src.agentic.tools.calculate_budget_tool import (
    _accommodation_price,
    _amount,
    _get_trip_days,
    _parse_cost,
    compare_with_budget,
    create_calculate_budget_tool,
    summarise_budget,
)
from test_graph_flow import CONFIG, agents, app, run, start_dated, travel_output  # noqa: F401
from test_tools_common import make_config

# Seed-range mechanics on a fixture KB; the record-level rights rule (2026-12-04) is proven in
# test_record_level_governance_20261204.py (the real seed treatment records give no seed range).
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")


AI = BudgetValueClass.AI_REPORTED_UNVERIFIED


def dated(departure="2026-12-01", return_date="2026-12-11", budget=None):
    trip = {"departure_date": departure, "return_date": return_date}
    if budget is not None:
        trip["estimated_budget"] = budget
    return {"user_profile": {"current_trip": trip}}


def stated_state(**extra):
    """A full selection whose parsed outputs stated USD everywhere (10 nights)."""
    state = {
        **dated(),
        "final_selected_medical_plan": {"id": "m-1", "treatment_name": "Knee replacement",
                                        "estimated_cost": {"min": 3000, "max": 4000, "currency": "USD"}},
        "final_selected_flight": {"id": "f-1", "total_cost": {"amount": 500, "currency": "USD"}},
        "final_selected_accommodation": {"id": "h-1", "cost_per_night": {"amount": 100, "currency": "USD"}},
        "currency_evidence": {
            "medical": {"medical:m-1": {"estimated_cost": "USD"}},
            "travel": {"flight:f-1": {"total_cost": "USD"}, "hotel:h-1": {"cost_per_night": "USD"}},
        },
    }
    state.update(extra)
    return state


def component(summary, category):
    return next(c for c in summary.components if c.category == category)


def summarise(tmp_path, state):
    return summarise_budget(make_config(tmp_path), state)[0]


# ---------------------------------------------------------------------------
# 1-5: money values
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value, expected", [
    (1000, 1000.0), (12.5, 12.5), ("1,000", 1000.0), ("$1,000 - $2,000", 1500.0), ("1000-2000", 1500.0),
    (0, 0.0), ("0", 0.0),                                         # 2: a genuine zero stays zero
    (True, None), (False, None),                                  # 3: booleans are not money
    (None, None),                                                 # 4
    ("N/A", None), ("", None), ("pending", None), ("about a lot", None), ("contact for price", None),  # 5
    (-5, None), ("-500", None), ("-$500", None), (float("nan"), None), (float("inf"), None),
])
def test_parse_cost(value, expected):
    assert _parse_cost(value) == expected


def test_a_genuine_zero_is_counted_and_unknown_is_not(tmp_path):
    zero = stated_state()
    zero["final_selected_flight"]["total_cost"] = {"amount": 0, "currency": "USD"}
    assert component(summarise(tmp_path, zero), "flight").estimated_cost == Money(amount=0, currency="USD")

    missing = stated_state()
    missing["final_selected_flight"] = {"id": "f-1", "total_cost": None}
    flight = component(summarise(tmp_path, missing), "flight")
    assert flight.estimated_cost is None and flight.value_class == BudgetValueClass.UNKNOWN
    assert flight.counted_in_total is False


@pytest.mark.parametrize("bad", [{"amount": True}, {"amount": "N/A"}, {"amount": "lots"}])
def test_an_invalid_amount_is_invalid_not_zero(tmp_path, bad):
    state = stated_state()
    state["final_selected_flight"]["total_cost"] = {**bad, "currency": "USD"}
    summary = summarise(tmp_path, state)
    flight = component(summary, "flight")
    assert flight.value_class in (BudgetValueClass.INVALID, BudgetValueClass.UNKNOWN)
    assert flight.estimated_cost is None and flight.counted_in_total is False
    assert "flight" in summary.missing_components


def test_an_inverted_range_is_invalid():
    assert _amount({"min": 5, "max": 1, "currency": "USD"}).invalid


# ---------------------------------------------------------------------------
# 6-8: dates
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("state", [
    {}, {"user_profile": None}, dated(departure=None), dated(return_date=None),
    dated(departure="bad"), dated(return_date="2026-13-40"), dated(return_date="2026-12-01"),   # zero nights
    dated(return_date="2026-11-20"),                                                            # before departure
])
def test_missing_or_invalid_dates_give_no_stay_length(state):
    assert _get_trip_days(state) is None
    assert _get_trip_days(state, 21) is None          # a default is never used


def test_valid_dates_give_the_nights():
    assert _get_trip_days(dated()) == 10


def test_without_a_stay_length_a_nightly_rate_is_not_turned_into_a_total(tmp_path):
    state = stated_state(**dated(return_date=None))
    summary = summarise(tmp_path, state)
    hotel = component(summary, "accommodation")
    assert hotel.estimated_cost is None and hotel.value_class == BudgetValueClass.UNKNOWN
    assert "Stay length unknown" in hotel.notes
    assert "accommodation" in summary.missing_components
    assert component(summary, "logistics").counted_in_total is False   # no days, no local transport


def test_a_hotel_total_estimate_does_not_need_the_stay_length():
    amount, field, _ = _accommodation_price({"total_cost_estimate": {"amount": 900, "currency": "USD"}}, None)
    assert (amount.mid, field) == (900, "total_cost_estimate")


# ---------------------------------------------------------------------------
# 9-11: missing components, mixed currencies, stated vs default currency
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_missing_core_costs_give_no_total_not_zero(tmp_path):
    result = await create_calculate_budget_tool(make_config(tmp_path)).ainvoke({"session_state": {}})
    summary = result.financial_summary
    assert result.status == OperationStatus.PARTIAL
    assert summary.estimated_total is None
    assert summary.budget_status == BudgetStatus.INCOMPLETE
    assert summary.missing_components == ["medical", "flight", "accommodation", "return flight"]


def test_mixed_currencies_are_kept_apart_not_summed_or_zeroed(tmp_path):
    state = stated_state()
    state["final_selected_accommodation"]["cost_per_night"] = {"amount": 250, "currency": "MYR"}
    state["currency_evidence"]["travel"]["hotel:h-1"] = {"cost_per_night": "MYR"}
    summary, error = summarise_budget(make_config(tmp_path), state)

    hotel = component(summary, "accommodation")
    assert hotel.estimated_cost == Money(amount=2500, currency="MYR")      # kept, own currency
    assert hotel.counted_in_total is False
    assert summary.estimated_total == Money(amount=3500 + 500, currency="USD")  # medical mid + flight only
    assert "MYR" in error and summary.within_budget is None
    assert any("no conversion" in n for n in summary.notes)


def test_a_currency_left_to_the_default_is_reported_but_not_counted(tmp_path):
    state = stated_state()
    state["currency_evidence"]["travel"]["flight:f-1"] = {}                # not stated
    flight = component(summarise(tmp_path, state), "flight")
    assert flight.estimated_cost is None
    assert flight.reported_amount == 500 and flight.currency_established is False
    assert flight.counted_in_total is False and flight.value_class == AI


@pytest.mark.parametrize("evidence", [None, {}, {"travel": {"flight:other": {"total_cost": "USD"}}},
                                      {"travel": {"flight:f-1": {"total_cost": "MYR"}}}])
def test_no_matching_record_means_the_currency_is_not_established(tmp_path, evidence):
    state = stated_state(currency_evidence=evidence)
    assert component(summarise(tmp_path, state), "flight").currency_established is False


def test_the_record_is_used_not_the_options_own_fields_set(tmp_path):
    # A Money object that claims "currency" is set (as after a checkpoint load)
    # is still not evidence without the parse-time record.
    restored = Money.model_validate(Money(amount=500).model_dump())
    assert "currency" in restored.model_fields_set
    state = stated_state(currency_evidence={})
    state["final_selected_flight"] = {"id": "f-1", "total_cost": restored}
    assert component(summarise(tmp_path, state), "flight").counted_in_total is False


# ---------------------------------------------------------------------------
# 12-13: value classes, AI-reported and KB seed ranges
# ---------------------------------------------------------------------------

def test_model_prices_are_ai_reported_unverified(tmp_path):
    summary = summarise(tmp_path, stated_state())
    for category in ("medical", "flight", "accommodation"):
        assert component(summary, category).value_class == AI
    assert any("not verified" in n for n in summary.notes)
    assert "verified" not in {c.value_class.value for c in summary.components}
    medical = component(summary, "medical")
    assert medical.cost_range == MoneyRange(min=3000, max=4000, currency="USD")
    assert medical.estimated_cost == Money(amount=3500, currency="USD")


def test_local_transport_is_a_system_estimate(tmp_path):
    summary = summarise(tmp_path, stated_state(logistics_plan={"dietary_recommendations": [{"name": "x"}]}))
    logistics = component(summary, "logistics")
    assert logistics.value_class == BudgetValueClass.SYSTEM_ESTIMATE
    assert logistics.estimated_cost == Money(amount=200, currency="USD")      # 20 USD x 10 days
    assert logistics.required is False


def _kb(tmp_path, rows):
    db_dir = tmp_path / "db"
    db_dir.mkdir(exist_ok=True)
    with sqlite3.connect(db_dir / "medical_knowledge.db") as db:
        db.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                   "full_json TEXT, last_updated TEXT)")
        for i, (name, data) in enumerate(rows):
            db.execute("INSERT INTO knowledge_entities VALUES (?, 'treatment', ?, ?, '2024-05-22T00:00:00Z')",
                       (f"t{i}", name, json.dumps({"data": data})))
    return make_config(tmp_path)


KNEE = ("Knee Replacement Surgery", {"cost_estimate": "$10,000 - $16,000", "cost_estimate_usd": "$10,000 - $16,000",
                                     "cost_unit": "per knee"})
RHINO = ("Rhinoplasty", {"cost_estimate": "$3,000 - $6,000"})                 # bare "$" only


def _unpriced_plan(name):
    return {"id": "m-1", "treatment_name": name, "estimated_cost": None}


def test_a_usd_seed_range_stands_in_when_the_model_gave_no_price(tmp_path):
    config = _kb(tmp_path, [KNEE, RHINO])
    summary, _ = summarise_budget(config, stated_state(final_selected_medical_plan=_unpriced_plan("Knee replacement")))
    medical = component(summary, "medical")

    assert medical.value_class == BudgetValueClass.SEED_RANGE
    assert medical.cost_range == MoneyRange(min=10000, max=16000, currency="USD")
    assert medical.source_date == "2024-05-22"
    assert "seed data" in medical.notes and "not a hospital quote" in medical.notes
    assert medical.counted_in_total is True


def test_a_bare_dollar_seed_range_is_not_used(tmp_path):
    config = _kb(tmp_path, [KNEE, RHINO])
    summary, _ = summarise_budget(config, stated_state(final_selected_medical_plan=_unpriced_plan("Rhinoplasty")))
    medical = component(summary, "medical")
    assert medical.value_class == BudgetValueClass.UNKNOWN and "medical" in summary.missing_components


def test_a_stated_model_price_wins_and_the_seed_range_is_only_a_reference(tmp_path):
    config = _kb(tmp_path, [KNEE])
    summary, _ = summarise_budget(config, stated_state())
    assert component(summary, "medical").value_class == AI
    assert any(n.startswith("Reference: GoWell MY knowledge-base seed range") for n in summary.notes)


def test_an_unstated_model_price_is_reported_next_to_the_seed_range(tmp_path):
    config = _kb(tmp_path, [KNEE])
    state = stated_state()
    state["currency_evidence"]["medical"] = {"medical:m-1": {}}
    medical = component(summarise_budget(config, state)[0], "medical")
    assert medical.value_class == BudgetValueClass.SEED_RANGE
    assert medical.reported_amount == 3500 and "without a currency" in medical.notes


def test_an_ambiguous_treatment_name_gets_no_seed_range(tmp_path):
    config = _kb(tmp_path, [KNEE, ("Knee Replacement Revision", {"cost_estimate_usd": "$20,000"})])
    summary, _ = summarise_budget(config, stated_state(final_selected_medical_plan=_unpriced_plan("Knee replacement")))
    assert component(summary, "medical").value_class == BudgetValueClass.UNKNOWN


# ---------------------------------------------------------------------------
# 14-16: return flight, subtotal vs total, within_budget
# ---------------------------------------------------------------------------

def test_the_return_flight_is_always_unknown_so_the_estimate_is_incomplete(tmp_path):
    summary = summarise(tmp_path, stated_state())
    assert summary.missing_components == ["return flight"]
    assert summary.budget_status == BudgetStatus.INCOMPLETE
    assert "Outbound flight only." in component(summary, "flight").notes
    assert any("Return flight not priced" in n for n in summary.notes)


def test_the_total_is_the_known_subtotal_and_says_so(tmp_path):
    summary = summarise(tmp_path, stated_state())
    # medical 3500 (mid) + flight 500 + 10 nights x 100; no logistics plan.
    assert summary.estimated_total == Money(amount=5000, currency="USD")
    assert any("incomplete" in n.lower() and "5,000.00 USD" in n for n in summary.notes)


@pytest.mark.parametrize("ceiling, minimum, total, complete, expected", [
    (None, 100, 100, True, None),          # no budget: not checked
    (1000, 1200, 1300, False, False),      # the known costs alone exceed it
    (1000, 1200, 1300, True, False),
    (1000, 800, 900, True, True),          # complete and within
    (1000, 800, 900, False, None),         # within so far, but incomplete
    (1000, 900, 1100, True, None),         # complete, the range straddles the budget
    (1000, None, None, False, None),
])
def test_within_budget_is_tri_state(ceiling, minimum, total, complete, expected):
    assert compare_with_budget(ceiling, minimum, total, complete) is expected


def test_over_budget_on_known_costs_is_false(tmp_path):
    summary = summarise(tmp_path, stated_state(**dated(budget=3000)))
    assert summary.within_budget is False                 # minimum 3000 + 500 + 1000 > 3000
    assert any("already exceed" in n for n in summary.notes)


def test_within_budget_so_far_is_none_while_incomplete(tmp_path):
    summary = summarise(tmp_path, stated_state(**dated(budget=20000)))
    assert summary.within_budget is None
    assert summary.budget_range == MoneyRange(min=20000, max=20000, currency="USD")


def test_the_budget_string_the_frontend_sends_is_read(tmp_path):
    assert summarise(tmp_path, stated_state(**dated(budget="20000"))).budget_range.max == 20000


@pytest.mark.parametrize("bad", [0, -500, "about a lot", True])
def test_an_unreadable_budget_is_not_compared(tmp_path, bad):
    summary = summarise(tmp_path, stated_state(**dated(budget=bad)))
    assert summary.within_budget is None
    assert any("could not be read" in n for n in summary.notes)


def test_a_missing_budget_is_reported(tmp_path):
    summary = summarise(tmp_path, stated_state())
    assert summary.within_budget is None
    assert any("Budget not provided" in n for n in summary.notes)


def test_a_budget_in_another_currency_compares_only_that_currency(tmp_path):
    summary = summarise(tmp_path, stated_state(**dated(budget={"max": 5000, "currency": "MYR"})))
    assert summary.currency == "MYR" and summary.estimated_total is None and summary.within_budget is None


# ---------------------------------------------------------------------------
# 17-18: the graph: incomplete budget, valid final proposal; tolerance untouched
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_an_incomplete_budget_still_gives_a_finalized_proposal(app, agents):
    await run(app, start_dated())
    for _ in range(3):
        await run(app, None)
    proposal = (await app.aget_state(CONFIG)).values["final_proposal"]
    summary = proposal.financial_summary

    assert proposal.status == ProposalStatus.PLAN_FINALIZED
    assert summary.budget_status == BudgetStatus.INCOMPLETE
    assert "return flight" in summary.missing_components
    assert proposal.total_estimated_budget == summary.estimated_total
    # medical 3000 + flight 250 + 19 nights x 60 (fixtures state USD since E-2.3)
    assert summary.estimated_total == Money(amount=3000 + 250 + 19 * 60, currency="USD")
    assert summary.within_budget is None                              # budget 5000, but incomplete


@pytest.mark.asyncio
async def test_unstated_currencies_in_the_graph_are_not_counted(app, agents):
    out = travel_output()
    out.flight_suggestions[0].total_cost = Money(amount=250)          # left to the default
    agents.travel.response = out
    await run(app, start_dated())
    for _ in range(3):
        await run(app, None)
    summary = (await app.aget_state(CONFIG)).values["final_proposal"].financial_summary
    flight = component(summary, "flight")
    assert flight.counted_in_total is False and flight.reported_amount == 250
    assert "flight" in summary.missing_components


def test_the_medical_tolerance_is_unchanged_and_not_used_by_the_budget_tool():
    import inspect
    from ai_service.src.agentic.tools import calculate_budget_tool
    assert BUDGET_TOLERANCE == 0.20
    assert "BUDGET_TOLERANCE" not in inspect.getsource(calculate_budget_tool)
