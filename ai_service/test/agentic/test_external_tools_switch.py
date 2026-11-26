# ai_service/test/agentic/test_external_tools_switch.py
"""C1: runtime external-tool switch in tools/async_http (2026-11-26).

Offline. Every test routes async_http through an httpx.MockTransport whose
handler records each request, so "refused" is proven by zero transport requests
(no client was ever given a request), never by a network failure.

Acceptance (R2.6 07 §C1):
1. stub by default (unset / empty / invalid): all 7 call sites refused, transport never reached;
2. live without an allow-list entry: refused;
3. live with an allowed host: reaches the transport;
4. a redirect to a host not on the allow-list: refused before it is followed;
5. each tool returns its typed unavailable/failed result;
6. the refusal log contains no header, key, query or parameter text.
"""
import json
import logging

import httpx
import pytest

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import async_http
from ai_service.src.agentic.tools import city_to_iata_code_tool as iata_mod
from ai_service.src.agentic.tools import get_weather_data_tool as weather_mod
from ai_service.src.agentic.tools import search_flights_tool as flights_mod
from http_mock_support import use_http
from test_async_http_tools import TOOLS, IDS, failed

SECRET = "dummy-secret-key-c1"


def recording_handler(seen):
    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(200, json={})
    return handler


@pytest.fixture
def no_switch_env(monkeypatch):
    monkeypatch.delenv("EXTERNAL_TOOLS", raising=False)
    monkeypatch.delenv("EXTERNAL_TOOLS_ALLOW", raising=False)


# --- the seven call sites, called directly ----------------------------------------
CALL_SITES = {
    "iata_download": lambda: iata_mod._download_airport_database(),
    "currency": lambda: async_http.get("https://api.exchangerate-api.com/v4/latest/USD"),
    "weather_geocode": lambda: weather_mod._geocode("Kuala Lumpur"),
    "weather_forecast": lambda: weather_mod._fetch_weather(3.1, 101.7, "2026-12-01"),
    "flights_search": lambda: async_http.get(flights_mod.SEARCH_URL, headers={"X-RapidAPI-Key": SECRET}),
    "flights_poll": lambda: async_http.get(flights_mod.POLL_URL, headers={"X-RapidAPI-Key": SECRET},
                                           params={"sessionId": "s"}),
    "serper": lambda: async_http.post("https://google.serper.dev/search", headers={"X-API-KEY": SECRET},
                                      content="{}"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", [None, "", "stub", "STUB", "Live!", "1", "true", "yes", "on", "livee"])
@pytest.mark.parametrize("site", sorted(CALL_SITES))
async def test_1_every_call_site_is_refused_unless_mode_is_exactly_live(monkeypatch, no_switch_env, raw, site):
    if raw is not None:
        monkeypatch.setenv("EXTERNAL_TOOLS", raw)
    # Even a fully populated allow-list does not help outside live mode.
    monkeypatch.setenv("EXTERNAL_TOOLS_ALLOW", ",".join(
        ["api.exchangerate-api.com", "raw.githubusercontent.com", "geocoding-api.open-meteo.com",
         "api.open-meteo.com", flights_mod.SKYSCANNER_HOST, "google.serper.dev"]))
    seen = []
    created = use_http(monkeypatch, recording_handler(seen), live_hosts=None)
    with pytest.raises(async_http.ExternalToolsDisabled):
        await CALL_SITES[site]()
    assert seen == [] and created == []                # no client was even built


def test_1b_mode_parsing_is_fail_closed(monkeypatch, no_switch_env):
    assert async_http.external_tools_mode() == "stub"
    for raw in ["", " ", "stub", "off", "LIVE ", " live", "Live"]:
        monkeypatch.setenv("EXTERNAL_TOOLS", raw)
        expected = "live" if raw.strip().lower() == "live" else "stub"
        assert async_http.external_tools_mode() == expected


@pytest.mark.asyncio
async def test_2_live_without_allow_list_entry_is_refused(monkeypatch, no_switch_env):
    seen = []
    use_http(monkeypatch, recording_handler(seen), live_hosts=("api.open-meteo.com",))
    with pytest.raises(async_http.ExternalToolsDisabled):
        await async_http.get("https://api.exchangerate-api.com/v4/latest/USD")
    monkeypatch.setenv("EXTERNAL_TOOLS_ALLOW", "")
    with pytest.raises(async_http.ExternalToolsDisabled):
        await async_http.get("https://api.open-meteo.com/v1/forecast")
    assert seen == []


@pytest.mark.asyncio
@pytest.mark.parametrize("url", ["https://sub.api.open-meteo.com/x", "https://api.open-meteo.com.evil.invalid/x",
                                 "https://open-meteo.com/x", "not a url", ""])
async def test_2b_no_suffix_or_prefix_matching(monkeypatch, no_switch_env, url):
    seen = []
    use_http(monkeypatch, recording_handler(seen), live_hosts=("api.open-meteo.com",))
    with pytest.raises(async_http.ExternalToolsDisabled):
        await async_http.get(url)
    assert seen == []


@pytest.mark.asyncio
async def test_3_live_with_allowed_host_reaches_the_transport(monkeypatch, no_switch_env):
    seen = []
    use_http(monkeypatch, recording_handler(seen), live_hosts=("API.Open-Meteo.com",))
    response = await async_http.get("https://api.open-meteo.com/v1/forecast")
    assert response.status_code == 200 and seen == ["https://api.open-meteo.com/v1/forecast"]


@pytest.mark.asyncio
async def test_4_redirect_to_a_host_not_allowed_is_refused_before_following(monkeypatch, no_switch_env):
    seen = []

    def handler(request):
        seen.append(request.url.host)
        if request.url.host == "api.invalid":
            return httpx.Response(302, headers={"Location": "https://elsewhere.invalid/next"})
        return httpx.Response(200)

    use_http(monkeypatch, handler, live_hosts=("api.invalid",))
    with pytest.raises(async_http.ExternalToolsDisabled):
        await async_http.get("https://api.invalid/start")      # no credentials: only C1 can refuse
    assert seen == ["api.invalid"]


@pytest.mark.asyncio
async def test_4b_redirect_within_allowed_hosts_is_followed(monkeypatch, no_switch_env):
    def handler(request):
        if request.url.host == "api.invalid":
            return httpx.Response(302, headers={"Location": "https://cdn.invalid/next"})
        return httpx.Response(200, json={"ok": True})

    use_http(monkeypatch, handler, live_hosts=("api.invalid", "cdn.invalid"))
    response = await async_http.get("https://api.invalid/start")
    assert response.json() == {"ok": True}


@pytest.mark.asyncio
@pytest.mark.parametrize("make", TOOLS, ids=IDS)
async def test_5_each_tool_returns_its_typed_failed_result_in_stub_mode(tmp_path, monkeypatch, no_switch_env, make):
    seen = []
    created = use_http(monkeypatch, recording_handler(seen), live_hosts=None)
    tool, args = make(tmp_path)
    result = await tool.ainvoke(args)
    assert failed(result)
    assert seen == [] and created == []


@pytest.mark.asyncio
async def test_5b_iata_tool_handles_the_refusal(tmp_path, monkeypatch, no_switch_env):
    from test_tools_common import make_config
    seen = []
    use_http(monkeypatch, recording_handler(seen), live_hosts=None)
    tool = iata_mod.create_city_to_iata_code_tool(make_config(tmp_path))
    result = await tool.ainvoke({"city_name": "Kuala Lumpur"})
    assert seen == []
    assert getattr(result, "status", None) is OperationStatus.FAILED


@pytest.mark.asyncio
async def test_6_refusal_log_has_no_credential_query_or_parameter_text(monkeypatch, no_switch_env, caplog):
    use_http(monkeypatch, recording_handler([]), live_hosts=None)
    caplog.set_level(logging.DEBUG)
    with pytest.raises(async_http.ExternalToolsDisabled) as info:
        await async_http.get(f"https://google.serper.dev/search?key={SECRET}&q=private-query",
                             headers={"X-API-KEY": SECRET}, params={"apikey": SECRET})
    text = caplog.text + str(info.value)
    assert SECRET not in text and "private-query" not in text and "apikey" not in text
    assert "host=google.serper.dev" in caplog.text and "mode=stub" in caplog.text


def test_7_refusal_is_an_httpx_request_error_so_existing_handlers_catch_it():
    assert issubclass(async_http.ExternalToolsDisabled, httpx.RequestError)
    assert issubclass(async_http.ExternalToolsDisabled, async_http.HTTPError)
