# ai_service/test/agentic/test_search_flights_tool.py
from datetime import datetime, timedelta, timezone

import pytest
import httpx

from ai_service.src.agentic.models.common import Money, OperationStatus
from ai_service.src.agentic.models.travel import SearchFlightsInput
from ai_service.src.agentic.tools import search_flights_tool as mod
from ai_service.src.agentic.tools.search_flights_tool import create_search_flights_tool
from test_tools_common import make_config


def test_build_skyscanner_params():
    request = SearchFlightsInput(
        origin="KUL", destination="SIN", departure_date="2026-09-01",
        return_date="2026-09-10", adults=2, children=1, infants=1,
        travel_class="BUSINESS", non_stop=True, currency_code="myr"
    )
    params = mod._build_skyscanner_params(request)
    assert params["placeIdFrom"] == "KUL-sky"
    assert params["placeIdTo"] == "SIN-sky"
    assert params["children"] == "1"
    assert params["infants"] == "1"
    assert params["stops"] == "direct"
    assert params["currency"] == "MYR"


def test_parse_duration():
    assert mod._parse_duration(0) == "0m"
    assert mod._parse_duration(90) == "1h 30m"
    assert mod._parse_duration("bad") == "0m"


def test_parse_skyscanner_results_maps_canonical_models():
    request = SearchFlightsInput(origin="KUL", destination="SIN", departure_date="2026-09-01")
    payload = {"data": {"itineraries": {"results": [{
        "id": "abc",
        "price": {"raw": 500},
        "legs": [{
            "durationInMinutes": 120,
            "stopCount": 0,
            "carriers": {"marketing": [{"name": "Example Air"}]},
            "segments": [{
                "origin": {"displayCode": "KUL"},
                "destination": {"displayCode": "SIN"},
                "departure": "2026-09-01T10:00",
                "arrival": "2026-09-01T12:00",
                "durationInMinutes": 120,
                "carrier": {"code": "EA"},
                "flightNumber": "123",
                "stopCount": 0,
            }],
        }],
    }]}}}
    result = mod._parse_skyscanner_results(payload, request)
    assert len(result) == 1
    assert result[0].id == "FLIGHT_abc"
    assert result[0].total_cost == Money(amount=500, currency="USD")
    assert result[0].segments[0].carrier_code == "EA"


def test_filters_non_stop_and_preferred_airline():
    request = SearchFlightsInput(
        origin="KUL", destination="SIN", departure_date="2026-09-01",
        non_stop=True, preferred_airlines=["Example Air"]
    )
    options = mod._parse_skyscanner_results({"data": {"itineraries": {"results": [
        {"id": "1", "price": {"raw": 100}, "legs": [{"durationInMinutes": 60, "stopCount": 0, "carriers": {"marketing": [{"name": "Example Air"}]}, "segments": [{"origin": {"displayCode": "KUL"}, "destination": {"displayCode": "SIN"}, "durationInMinutes": 60, "stopCount": 0}]}]},
        {"id": "2", "price": {"raw": 80}, "legs": [{"durationInMinutes": 90, "stopCount": 1, "carriers": {"marketing": [{"name": "Other Air"}]}, "segments": [{"origin": {"displayCode": "KUL"}, "destination": {"displayCode": "SIN"}, "durationInMinutes": 90, "stopCount": 1}]}]},
    ]}}}, request)
    filtered = mod._apply_basic_filters(options, request)
    assert [item.id for item in filtered] == ["FLIGHT_1"]


def future_date(days=30):
    return (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d")


@pytest.mark.asyncio
async def test_flight_tool_missing_api_key(tmp_path):
    result = await create_search_flights_tool(make_config(tmp_path)).ainvoke({
        "origin": "KUL", "destination": "SIN", "departure_date": future_date()
    })
    assert result.status == OperationStatus.FAILED
    assert "RapidAPI" in result.error


@pytest.mark.asyncio
async def test_flight_tool_success_with_mocked_provider(tmp_path, monkeypatch):
    async def fake_fetch(params, headers):
        return {"data": {"itineraries": {"results": [{
            "id": "x1", "price": {"raw": 250},
            "legs": [{"durationInMinutes": 90, "stopCount": 0,
                       "carriers": {"marketing": [{"name": "Example Air"}]},
                       "segments": [{"origin": {"displayCode": "KUL"}, "destination": {"displayCode": "SIN"}, "durationInMinutes": 90, "stopCount": 0}]}]
        }]}}}
    monkeypatch.setattr(mod, "_fetch_skyscanner_data", fake_fetch)
    result = await create_search_flights_tool(make_config(tmp_path, rapid_api_key="key")).ainvoke({
        "origin": "KUL", "destination": "SIN", "departure_date": future_date()
    })
    assert result.status == OperationStatus.SUCCESS
    assert result.flight_options[0].total_cost.amount == 250


@pytest.mark.asyncio
async def test_flight_tool_handles_provider_failure(tmp_path, monkeypatch):
    async def fail(*args, **kwargs):
        raise httpx.ConnectError("provider down")
    monkeypatch.setattr(mod, "_fetch_skyscanner_data", fail)
    result = await create_search_flights_tool(make_config(tmp_path, rapid_api_key="key")).ainvoke({
        "origin": "KUL", "destination": "SIN", "departure_date": future_date()
    })
    assert result.status == OperationStatus.FAILED
    assert "provider down" in result.error
