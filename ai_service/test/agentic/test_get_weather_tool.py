import pytest
import requests

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import get_weather_data_tool as mod
from ai_service.src.agentic.tools.get_weather_data_tool import create_get_weather_data_tool
from test_tools_common import make_config


@pytest.mark.parametrize("code,expected", [
    (0, "Clear"), (3, "Partly cloudy / cloudy"), (45, "Fog"),
    (61, "Rain"), (71, "Snow"), (95, "Thunderstorm"), (999, "Unknown")
])
def test_weather_code_mapping(code, expected):
    assert mod._weather_code_to_condition(code) == expected


def test_invalid_date_is_rejected():
    with pytest.raises(ValueError):
        mod._validate_requested_date("2026-02-31")


@pytest.mark.asyncio
async def test_weather_success(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "_geocode_sync", lambda destination: {
        "latitude": 3.14, "longitude": 101.69, "name": "Kuala Lumpur", "country": "Malaysia"
    })
    monkeypatch.setattr(mod, "_weather_sync", lambda *args: {
        "daily": {
            "time": ["2026-09-01"],
            "temperature_2m_max": [32],
            "temperature_2m_min": [25],
            "precipitation_probability_max": [70],
            "rain_sum": [5.2],
            "weather_code": [61],
        }
    })
    result = await create_get_weather_data_tool(make_config(tmp_path)).ainvoke({
        "destination": "Kuala Lumpur", "date": "2026-09-01"
    })
    assert result.status == OperationStatus.SUCCESS
    assert result.weather_data["temperature_max_c"] == 32
    assert result.weather_summary.condition == "Rain"
    assert result.provenance.source == "Open-Meteo"


@pytest.mark.asyncio
async def test_weather_returns_partial_when_date_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "_geocode_sync", lambda _: {"latitude": 3.1, "longitude": 101.7, "name": "KL"})
    monkeypatch.setattr(mod, "_weather_sync", lambda *args: {"daily": {"time": ["2026-09-02"]}})
    result = await create_get_weather_data_tool(make_config(tmp_path)).ainvoke({
        "destination": "KL", "date": "2026-09-01"
    })
    assert result.status == OperationStatus.PARTIAL


@pytest.mark.asyncio
async def test_weather_handles_geocoding_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "_geocode_sync", lambda _: (_ for _ in ()).throw(ValueError("not found")))
    result = await create_get_weather_data_tool(make_config(tmp_path)).ainvoke({
        "destination": "Nowhere", "date": "2026-09-01"
    })
    assert result.status == OperationStatus.FAILED
    assert "not found" in result.error


@pytest.mark.asyncio
async def test_weather_handles_provider_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "_geocode_sync", lambda _: {"latitude": 3.1, "longitude": 101.7, "name": "KL"})
    monkeypatch.setattr(mod, "_weather_sync", lambda *args: (_ for _ in ()).throw(requests.RequestException("down")))
    result = await create_get_weather_data_tool(make_config(tmp_path)).ainvoke({
        "destination": "KL", "date": "2026-09-01"
    })
    assert result.status == OperationStatus.FAILED
    assert "down" in result.error
