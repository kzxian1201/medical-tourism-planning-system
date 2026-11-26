# ai_service/test/agentic/test_calculate_budget_tool.py
import pytest

from ai_service.src.agentic.models.budget import BudgetResult
from ai_service.src.agentic.models.common import Money, MoneyRange, OperationStatus
from ai_service.src.agentic.tools.calculate_budget_tool import (
    _calculate_accommodation_cost,
    _calculate_logistics_cost,
    _extract_insurance_cost,
    _get_trip_days,
    _parse_cost,
    create_calculate_budget_tool,
)
from test_tools_common import make_config


def test_parse_cost_handles_numbers_ranges_and_empty_values():
    assert _parse_cost(1000) == 1000.0
    assert _parse_cost("$1,000 - $2,000") == 1500.0
    # E-2 / D-13: unknown or invalid input is UNKNOWN (None), never 0.
    assert _parse_cost("N/A") is None
    assert _parse_cost(True) is None


def test_trip_days_uses_canonical_profile_dates():
    state = {
        "user_profile": {
            "current_trip": {
                "departure_date": "2026-09-01",
                "return_date": "2026-09-11",
            }
        }
    }
    assert _get_trip_days(state, 7) == 10


def test_trip_days_falls_back_for_invalid_dates():
    # E-2 / D-13: missing or invalid dates give no stay length; the default is not used.
    assert _get_trip_days({}, 7) is None
    assert _get_trip_days({"user_profile": {"current_trip": {
        "departure_date": "bad",
        "return_date": "2026-09-11",
    }}}, 7) is None


def test_canonical_accommodation_prefers_total_cost_estimate():
    cost, currency = _calculate_accommodation_cost(
        {"total_cost_estimate": {"amount": 900, "currency": "USD"}},
        5,
    )
    assert cost == 900
    assert currency == "USD"


def test_canonical_accommodation_falls_back_to_nightly_rate():
    cost, currency = _calculate_accommodation_cost(
        {"cost_per_night": {"amount": 100, "currency": "USD"}},
        5,
    )
    assert cost == 500
    assert currency == "USD"


def test_logistics_uses_canonical_transfer_money():
    cost, currency = _calculate_logistics_cost(
        {"airport_pick_up_details": {
            "estimated_cost_per_transfer": {"amount": 50, "currency": "USD"}
        }},
        20,
        5,
    )
    assert cost == 200
    assert currency == "USD"


def test_insurance_extracts_structured_cost():
    cost, currency = _extract_insurance_cost({
        "additional_local_services_suggestions": [
            {"type": "insurance", "premium": {"amount": 80, "currency": "USD"}}
        ]
    })
    assert cost == 80
    assert currency == "USD"


@pytest.mark.asyncio
async def test_budget_tool_returns_canonical_budget_result(tmp_path):
    config = make_config(tmp_path)
    tool = create_calculate_budget_tool(config)
    state = {
        "user_profile": {"current_trip": {
            "departure_date": "2026-09-01",
            "return_date": "2026-09-11",
        }},
        "requirements": {"budget": {"min": 5000, "max": 10000, "currency": "USD"}},
        "final_selected_medical_plan": {
            "id": "m-1", "estimated_cost": {"min": 3000, "max": 4000, "currency": "USD"}
        },
        "final_selected_flight": {
            "id": "f-1", "total_cost": {"amount": 500, "currency": "USD"}
        },
        "final_selected_accommodation": {
            "id": "h-1", "total_cost_estimate": {"amount": 1000, "currency": "USD"}
        },
        # E-2.1: what the parsed outputs stated (written at parse time in the graph).
        "currency_evidence": {
            "medical": {"medical:m-1": {"estimated_cost": "USD"}},
            "travel": {"flight:f-1": {"total_cost": "USD"}, "hotel:h-1": {"total_cost_estimate": "USD"}},
            "logistics": {"plan": {"estimated_cost_per_transfer": "USD"}},
        },
        "logistics_plan": {
            "airport_pick_up_details": {
                "estimated_cost_per_transfer": {"amount": 50, "currency": "USD"}
            },
            "additional_local_services_suggestions": [
                {"insurance_cost": {"amount": 100, "currency": "USD"}}
            ],
        },
    }
    result = await tool.ainvoke({"session_state": state})
    assert isinstance(result, BudgetResult)
    # E-2 / D-14: the flight search is one-way, so the return flight is unknown:
    # the estimate is incomplete and cannot be called within budget yet.
    assert result.status == OperationStatus.PARTIAL
    assert result.financial_summary.estimated_total.amount == 5400
    assert result.financial_summary.within_budget is None
    assert len(result.financial_summary.components) == 5


@pytest.mark.asyncio
async def test_budget_tool_uses_partial_when_core_costs_are_missing(tmp_path):
    tool = create_calculate_budget_tool(make_config(tmp_path))
    result = await tool.ainvoke({"session_state": {}})
    assert result.status == OperationStatus.PARTIAL
    # E-2 / D-13: nothing could be counted, so there is no total (not 0).
    assert result.financial_summary.estimated_total is None
    assert any("Medical cost pending" in note for note in result.financial_summary.notes)


@pytest.mark.asyncio
async def test_budget_tool_blocks_mixed_currency_sum(tmp_path):
    tool = create_calculate_budget_tool(make_config(tmp_path))
    result = await tool.ainvoke({"session_state": {
        "final_selected_medical_plan": {"id": "m-1", "estimated_cost": MoneyRange(min=1000, max=2000, currency="EUR")},
        "final_selected_flight": {"id": "f-1", "total_cost": Money(amount=500, currency="USD")},
        "currency_evidence": {"medical": {"medical:m-1": {"estimated_cost": "EUR"}},
                              "travel": {"flight:f-1": {"total_cost": "USD"}}},
    }})
    assert result.status == OperationStatus.PARTIAL
    # E-2 / D-13: the USD part is kept; the EUR part is not added (nor zeroed).
    assert result.financial_summary.estimated_total.amount == 500
    assert "EUR" in (result.error or "")
