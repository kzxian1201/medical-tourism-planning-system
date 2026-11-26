# ai_service/test/agentic/test_c6_positive_prices.py
"""C6 (2026-11-26): zero or negative unit prices never pass Agent Live validation.

Offline only: fake chat models, in-memory authorisation dicts. No authorisation
file is written; no model is called.

Before C6, harness._rate accepted 0, so an authorisation with a zero price
validated and every cost-guard bound became 0, disabling the cost cap. The
runtime CostGuard had the same gap, and cost_summary reported such a run as a
computed cost of 0.
"""
import pytest

from ai_service.evaluation.live_bounded_v1 import harness
from ai_service.src.agentic.cost_guard import CostGuard, CostGuardRefused
from test_live_bounded_v1_library import META, SHA, TODAY, fake, valid

BAD = [0, 0.0, -0.0, -1, -1e-12, float("nan"), float("inf"), float("-inf"), True, False, "0.75", None, [], {}]


@pytest.fixture(autouse=True)
def fresh_guard():
    CostGuard.reset()
    yield
    CostGuard.reset()


@pytest.mark.parametrize("field", ["input_per_1m", "output_per_1m"])
@pytest.mark.parametrize("bad", BAD, ids=repr)
def test_C6_1_authorisation_refuses_non_positive_or_non_numeric_prices(field, bad):
    price = {"input_per_1m": 0.75, "output_per_1m": 3.75, field: bad}
    with pytest.raises(harness.AuthorisationError):
        harness.validate_authorisation(valid(pricing={"m-plan": price}), today=TODAY, scenario_sha256=SHA)


def test_C6_2_both_prices_zero_is_refused():
    with pytest.raises(harness.AuthorisationError):
        harness.validate_authorisation(valid(pricing={"m-plan": {"input_per_1m": 0, "output_per_1m": 0}}),
                                       today=TODAY, scenario_sha256=SHA)


def test_C6_3_smallest_positive_prices_are_accepted():
    auth = harness.validate_authorisation(valid(pricing={"m-plan": {"input_per_1m": 1e-9, "output_per_1m": 1e-9}}),
                                          today=TODAY, scenario_sha256=SHA)
    assert auth.pricing["m-plan"] == {"input_per_1m": 1e-9, "output_per_1m": 1e-9}


@pytest.mark.parametrize("max_cost", [0, -1, -0.0])
def test_C6_4_non_positive_max_cost_is_refused(max_cost):
    with pytest.raises(harness.AuthorisationError):
        harness.validate_authorisation(valid(max_cost=max_cost), today=TODAY, scenario_sha256=SHA)


def test_C6_5_error_message_names_fields_never_values():
    with pytest.raises(harness.AuthorisationError) as info:
        harness.validate_authorisation(valid(pricing={"m-plan": {"input_per_1m": 0, "output_per_1m": 987654.321}}),
                                       today=TODAY, scenario_sha256=SHA)
    assert "987654" not in str(info.value) and "pricing" in str(info.value)


@pytest.mark.asyncio
@pytest.mark.parametrize("price", [{"input_per_1m": 0, "output_per_1m": 3.75},
                                   {"input_per_1m": 0.75, "output_per_1m": 0},
                                   {"input_per_1m": 0, "output_per_1m": 0},
                                   {"input_per_1m": -1, "output_per_1m": 3.75}])
async def test_C6_6_runtime_cost_guard_refuses_zero_price_before_dispatch(price):
    model = fake("never sent", max_output_tokens=100)
    with pytest.raises(CostGuardRefused, match="no owner-confirmed price"):
        await model.ainvoke("x", config={"callbacks": [CostGuard(1.0, {"m-plan": price}, True)], "metadata": META})
    assert CostGuard.spent == 0.0 and CostGuard.reserved_total == 0.0


@pytest.mark.parametrize("price", [{"input_per_1m": 0, "output_per_1m": 0}, {"input_per_1m": -2, "output_per_1m": 1},
                                   {"input_per_1m": "1", "output_per_1m": 1}, "not a dict"])
def test_C6_7_cost_summary_never_reports_zero_price_as_computed_cost(price):
    row = {"run_id": "a", "path": "medical_dept/planner/model", "name": "m-plan", "input_tokens": 10,
           "output_tokens": 2, "usage_reported": True}
    summary = harness.cost_summary([row], {"m-plan": price})
    assert summary["total_cost"] is None and summary["cost_status"].startswith("UNKNOWN")
