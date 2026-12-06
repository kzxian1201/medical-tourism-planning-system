"""Expected provider errors are typed, short and traceback-free (2026-12-06, pass-2 findings S-05 and S-08).

- Serper 401/403 is an authentication failure (category AUTH), with an actionable message that never holds the key.
- An Open-Meteo HTTP 400 (date outside the forecast window) is a typed "no forecast" result, logged on one line.
- Non-HTTP failures keep their existing typed text (a C1 refusal is still POLICY_BLOCKED).
Fake responses only: no network.
"""
from __future__ import annotations

import logging

import httpx
import pytest

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import async_http
from ai_service.src.agentic.tools import get_weather_data_tool as weather
from ai_service.src.agentic.tools import web_research_tool as web
from ai_service.src.agentic.tools.external_contract import (AUTH, HTTP_5XX, POLICY_BLOCKED, error_category,
                                                            from_web_output)

KEY = "serper-test-key-should-never-appear-0000"


def status_error(code, url="https://provider.invalid/x"):
    request = httpx.Request("GET", url)
    return httpx.HTTPStatusError(f"{code}", request=request, response=httpx.Response(code, request=request))


def search_tool():
    config = AppConfig.from_env()
    config.api.serper_api_key = KEY
    return web.create_web_research_tool(config)


def no_traceback_and_no_key(caplog):
    assert all(r.exc_info is None for r in caplog.records), "expected provider errors must not log a traceback"
    assert KEY not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("code", [401, 403])
async def test_E01_refused_search_key_is_AUTH_with_an_actionable_message(monkeypatch, caplog, code):
    async def refuse(*a, **k):
        raise status_error(code, "https://google.serper.dev/search")
    monkeypatch.setattr(web.async_http, "post", refuse)
    with caplog.at_level(logging.INFO):
        out = await search_tool().ainvoke({"query": "KLIA transfer"})
    assert out.status is OperationStatus.FAILED
    assert "authentication failed" in out.error and "SERPER_API_KEY" in out.error and KEY not in out.error
    assert from_web_output(out, {"query": "KLIA transfer"}).error_category == AUTH
    no_traceback_and_no_key(caplog)


@pytest.mark.asyncio
async def test_E02_search_5xx_is_typed_and_short(monkeypatch, caplog):
    async def fail(*a, **k):
        raise status_error(503)
    monkeypatch.setattr(web.async_http, "post", fail)
    with caplog.at_level(logging.INFO):
        out = await search_tool().ainvoke({"query": "KLIA transfer"})
    assert out.error == "Search provider returned HTTP 503."
    no_traceback_and_no_key(caplog)
    assert error_category(out.error, http_status=503) == HTTP_5XX


@pytest.mark.asyncio
async def test_E03_a_C1_refusal_keeps_its_blocked_text(monkeypatch):
    monkeypatch.delenv("EXTERNAL_TOOLS", raising=False)                 # stub mode: refused before any socket
    out = await search_tool().ainvoke({"query": "KLIA transfer"})
    assert out.status is OperationStatus.FAILED
    assert from_web_output(out, {"query": "KLIA transfer"}).error_category == POLICY_BLOCKED


@pytest.mark.asyncio
async def test_E04_weather_400_outside_the_forecast_window_is_a_typed_no_forecast(monkeypatch, caplog):
    calls = []

    class Geo:
        def raise_for_status(self):
            return None

        def json(self):
            return {"results": [{"name": "Kuala Lumpur", "latitude": 3.14, "longitude": 101.69,
                                 "country": "Malaysia", "timezone": "Asia/Kuala_Lumpur"}]}

    async def get(url, **kwargs):
        calls.append(url)
        if "geocoding" in url:
            return Geo()
        raise status_error(400, "https://api.open-meteo.com/v1/forecast?latitude=3.14&longitude=101.69")
    monkeypatch.setattr(weather.async_http, "get", get)
    tool = weather.create_get_weather_data_tool(AppConfig.from_env())
    with caplog.at_level(logging.INFO):
        out = await tool.ainvoke({"destination": "Kuala Lumpur", "date": "2027-06-01"})
    assert out.status is OperationStatus.FAILED and len(calls) == 2
    assert out.message == "No forecast is available for that date or place."
    assert out.error == "Weather provider returned HTTP 400." and "latitude" not in out.error
    assert all(r.exc_info is None for r in caplog.records)
    assert "latitude=" not in caplog.text


def test_E05_auth_wording_is_classified_before_generic_rules():
    assert error_category("Search provider refused the request (HTTP 403): authentication failed.") == AUTH
    assert error_category("401 Unauthorized") == AUTH
    assert error_category("Currency exchange service timed out.") != AUTH


def test_E06_async_http_still_exposes_the_error_types_the_tools_catch():
    assert async_http.HTTPError is httpx.HTTPError
