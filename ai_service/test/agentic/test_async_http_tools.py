# ai_service/test/agentic/test_async_http_tools.py
"""Wave 1B: async HTTP tools (contract §10.2).

The four tools that used asyncio.to_thread(requests...) now use
tools/async_http (httpx.AsyncClient, explicit timeout, AsyncHTTPTransport(retries=0)).
Offline through httpx.MockTransport: real httpx request building, response
parsing and raise_for_status, no socket.

- no transport retry: a connection error is one request, never re-sent;
- an HTTP error status is handled by the existing provider-failure branch;
- the explicit timeout reaches the request;
- cancellation stops the request and the client is closed;
- every call closes its client (success, error, cancellation);
- the flight tool makes at most 2 requests (search + one poll).
Existing response semantics are covered by the tool test files, unchanged
except for how HTTP is mocked.
"""
import asyncio
import json

import httpx
import pytest

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import async_http
from ai_service.src.agentic.tools import search_flights_tool as flights_mod
from ai_service.src.agentic.tools.currency_converter_tool import create_currency_converter_tool
from ai_service.src.agentic.tools.get_weather_data_tool import create_get_weather_data_tool
from ai_service.src.agentic.tools.search_flights_tool import create_search_flights_tool
from ai_service.src.agentic.tools.web_research_tool import create_web_research_tool
from http_mock_support import use_http
from test_search_flights_tool import future_date
from test_tools_common import make_config


def web(tmp_path):
    return create_web_research_tool(make_config(tmp_path, serper_api_key="key")), {"query": "medical tourism"}


def currency(tmp_path):
    return create_currency_converter_tool(make_config(tmp_path)), {
        "amount": 100, "base_currency": "USD", "target_currency": "MYR"}


def weather(tmp_path):
    return create_get_weather_data_tool(make_config(tmp_path)), {"destination": "KL", "date": "2026-09-01"}


def flights(tmp_path):
    return create_search_flights_tool(make_config(tmp_path, rapid_api_key="key")), {
        "origin": "KUL", "destination": "SIN", "departure_date": future_date()}


TOOLS = [web, currency, weather, flights]
IDS = ["web_research", "currency", "weather", "flights"]


def failed(result):
    if isinstance(result, str):                       # the currency tool returns JSON text
        return json.loads(result)["success"] is False
    return result.status is OperationStatus.FAILED


def production_client(monkeypatch, timeout=15.0):
    monkeypatch.setattr(async_http, "transport_factory", None)          # the production path
    return async_http.build_client(timeout)


def all_transports(client):
    """The default transport and every proxy mount (private httpx/httpcore attributes)."""
    return [client._transport, *[t for t in client._mounts.values() if t is not None]]


@pytest.mark.asyncio
async def test_H1_the_production_transport_never_retries(monkeypatch):
    # Constructed-client inspection, not a network test.
    async with production_client(monkeypatch) as client:
        assert isinstance(client._transport, httpx.AsyncHTTPTransport)
        assert all(t._pool._retries == 0 for t in all_transports(client))
        assert client.follow_redirects is True and client.max_redirects == async_http.MAX_REDIRECTS == 5
        assert client.trust_env is True


@pytest.mark.asyncio
@pytest.mark.parametrize("make", TOOLS, ids=IDS)
async def test_H2_a_connection_error_is_one_request_and_a_handled_failure(tmp_path, monkeypatch, make):
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    created = use_http(monkeypatch, refuse)
    tool, args = make(tmp_path)
    result = await tool.ainvoke(args)
    assert failed(result)
    assert sum(t.requests for t in created) == 1          # no hidden re-send
    assert all(t.closed == 1 for t in created)            # the client was closed


@pytest.mark.asyncio
@pytest.mark.parametrize("make", TOOLS, ids=IDS)
async def test_H3_an_http_error_status_is_a_handled_failure_without_retry(tmp_path, monkeypatch, make):
    created = use_http(monkeypatch, lambda request: httpx.Response(503, json={"error": "unavailable"}))
    tool, args = make(tmp_path)
    assert failed(await tool.ainvoke(args))
    assert sum(t.requests for t in created) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("make,expected", [(web, 15.0), (currency, 5.0), (weather, 10.0), (flights, 15.0)], ids=IDS)
async def test_H4_each_request_carries_its_explicit_timeout(tmp_path, monkeypatch, make, expected):
    seen = []

    def capture(request):
        seen.append(request.extensions["timeout"])
        raise httpx.ConnectError("stop", request=request)

    use_http(monkeypatch, capture)
    tool, args = make(tmp_path)
    await tool.ainvoke(args)
    assert seen and all(t == {"connect": expected, "read": expected, "write": expected, "pool": expected}
                        for t in seen)


@pytest.mark.asyncio
@pytest.mark.parametrize("make", TOOLS, ids=IDS)
async def test_H5_cancellation_stops_the_request_and_closes_the_client(tmp_path, monkeypatch, make):
    state = {"cancelled": False}

    async def hang(request):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            state["cancelled"] = True
            raise

    created = use_http(monkeypatch, hang)
    tool, args = make(tmp_path)
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(tool.ainvoke(args), timeout=0.05)
    assert state["cancelled"] is True                     # the in-flight request was cancelled, not left running
    assert len(created) == 1 and created[0].closed == 1   # and its client closed


@pytest.mark.asyncio
async def test_H6_web_research_sends_the_same_json_body_and_headers(tmp_path, monkeypatch):
    seen = {}

    def capture(request):
        seen["body"] = json.loads(request.content)
        seen["headers"] = request.headers
        seen["method"] = request.method
        return httpx.Response(200, json={"organic": [{"title": "A"}]})

    use_http(monkeypatch, capture)
    tool, _ = web(tmp_path)
    result = await tool.ainvoke({"query": "q", "num_results": 5, "gl": "my", "hl": "en"})
    assert result.status is OperationStatus.SUCCESS and result.organic_results == [{"title": "A"}]
    assert seen["method"] == "POST"
    assert seen["body"] == {"q": "q", "num": 5, "gl": "my", "hl": "en"}
    assert seen["headers"]["X-API-KEY"] == "key" and seen["headers"]["Content-Type"] == "application/json"


@pytest.mark.asyncio
async def test_H7_weather_runs_both_requests_through_httpx(tmp_path, monkeypatch):
    def respond(request):
        if request.url.host == "geocoding-api.open-meteo.com":
            assert request.url.params["name"] == "KL"
            return httpx.Response(200, json={"results": [{"latitude": 3.1, "longitude": 101.7, "name": "KL"}]})
        assert request.url.params["start_date"] == "2026-09-01"
        return httpx.Response(200, json={"daily": {"time": ["2026-09-01"], "temperature_2m_max": [31],
                                                   "temperature_2m_min": [24], "weather_code": [0]}})

    created = use_http(monkeypatch, respond)
    tool, args = weather(tmp_path)
    result = await tool.ainvoke(args)
    assert result.status is OperationStatus.SUCCESS
    assert len(created) == 2 and all(t.closed == 1 for t in created)


@pytest.mark.asyncio
async def test_H8_flight_search_makes_at_most_two_requests(tmp_path, monkeypatch):
    async def no_wait(seconds):
        return None

    monkeypatch.setattr(flights_mod.asyncio, "sleep", no_wait)
    urls = []

    def respond(request):
        urls.append(request.url.path)
        if request.url.path.endswith("search-one-way"):
            return httpx.Response(200, json={"data": {"context": {"status": "incomplete", "sessionId": "s1"}}})
        assert request.url.params["sessionId"] == "s1"
        return httpx.Response(200, json={"data": {"context": {"status": "complete"}, "itineraries": {"results": []}}})

    created = use_http(monkeypatch, respond)
    tool, args = flights(tmp_path)
    result = await tool.ainvoke(args)
    assert urls == ["/web/flights/search-one-way", "/web/flights/search-incomplete"]
    assert result.status is OperationStatus.PARTIAL                 # no options: the existing semantics
    assert len(created) == 2 and all(t.closed == 1 for t in created)


# ---------------------------------------------------------------------------
# 1B narrow correction: environment, redirects, cross-origin credentials.
# ---------------------------------------------------------------------------

import pathlib  # noqa: E402
import ssl  # noqa: E402

import certifi  # noqa: E402
import httpcore  # noqa: E402


@pytest.mark.asyncio
async def test_H9_environment_proxies_are_discovered_with_zero_retries(monkeypatch):
    # Constructed-client inspection: shows the mounts httpx builds, not a request through a real proxy.
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid:3128")
    monkeypatch.setenv("NO_PROXY", "internal.invalid")
    async with production_client(monkeypatch) as client:
        patterns = {pattern.pattern: transport for pattern, transport in client._mounts.items()}
        assert "https://" in patterns and "http://" in patterns
        assert isinstance(patterns["https://"]._pool, httpcore.AsyncHTTPProxy)
        assert any("internal.invalid" in key and value is None for key, value in patterns.items())   # NO_PROXY
        assert all(t._pool._retries == 0 for t in all_transports(client))


@pytest.mark.asyncio
async def test_H10_all_proxy_is_discovered(monkeypatch):
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ALL_PROXY", "http://proxy.invalid:3128")
    async with production_client(monkeypatch) as client:
        assert "all://" in {pattern.pattern for pattern in client._mounts}
        assert all(t._pool._retries == 0 for t in all_transports(client))


@pytest.mark.asyncio
async def test_H11_a_mock_transport_disables_environment_proxies_only_in_tests(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
    use_http(monkeypatch, lambda request: httpx.Response(200))
    async with async_http.build_client(15.0) as client:
        assert client._mounts == {}


def _record_ssl_contexts(monkeypatch):
    calls = []
    original = ssl.create_default_context

    def recording(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(ssl, "create_default_context", recording)
    return calls


def _clear_ca_variables(monkeypatch):
    for name in ("SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE"):
        monkeypatch.delenv(name, raising=False)


CA_FILE = certifi.where()
CA_DIR = str(pathlib.Path(certifi.where()).parent)


@pytest.mark.asyncio
@pytest.mark.parametrize("variable,value,expected", [
    ("SSL_CERT_FILE", CA_FILE, {"cafile": CA_FILE}),
    ("SSL_CERT_DIR", CA_DIR, {"capath": CA_DIR}),
    ("REQUESTS_CA_BUNDLE", CA_FILE, {"cafile": CA_FILE}),
    ("REQUESTS_CA_BUNDLE", CA_DIR, {"capath": CA_DIR}),
], ids=["SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE file", "REQUESTS_CA_BUNDLE directory"])
async def test_H12_custom_ca_configuration_is_applied(monkeypatch, variable, value, expected):
    # Constructed-client inspection: the CA location reaches the SSL context; no TLS handshake is made.
    _clear_ca_variables(monkeypatch)
    monkeypatch.setenv(variable, value)
    calls = _record_ssl_contexts(monkeypatch)
    async with production_client(monkeypatch):
        pass
    assert expected in calls


@pytest.mark.asyncio
async def test_H13_httpx_variables_take_precedence_over_requests_ca_bundle(monkeypatch, tmp_path):
    _clear_ca_variables(monkeypatch)
    monkeypatch.setenv("SSL_CERT_FILE", CA_FILE)
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(tmp_path / "missing.pem"))     # would raise if it were used
    calls = _record_ssl_contexts(monkeypatch)
    async with production_client(monkeypatch):
        pass
    assert {"cafile": CA_FILE} in calls


def _redirector(steps, final=None):
    """Redirect while steps remain (each step is a Location), then answer with final."""
    remaining = list(steps)

    def respond(request):
        if remaining:
            return httpx.Response(302, headers={"Location": remaining.pop(0)})
        if final is not None:
            return final(request)
        return httpx.Response(200, json={"organic": [{"title": "A"}]})
    return respond


@pytest.mark.asyncio
async def test_H14_a_302_then_200_is_followed(monkeypatch):
    created = use_http(monkeypatch, _redirector(["/moved"]))
    response = await async_http.get("https://api.invalid/start")
    assert response.status_code == 200 and str(response.url) == "https://api.invalid/moved"
    assert created[0].requests == 2


@pytest.mark.asyncio
async def test_H15_exactly_max_redirects_is_allowed(monkeypatch):
    created = use_http(monkeypatch, _redirector([f"/hop{i}" for i in range(5)]))
    response = await async_http.get("https://api.invalid/start")
    assert response.status_code == 200
    assert created[0].requests == async_http.MAX_HTTP_REQUESTS_PER_CALL == 6


@pytest.mark.asyncio
@pytest.mark.parametrize("steps", [[f"/hop{i}" for i in range(6)], ["/start"] * 50], ids=["six redirects", "loop"])
async def test_H16_too_many_redirects_fails_within_the_request_bound(monkeypatch, steps):
    created = use_http(monkeypatch, _redirector(steps))
    with pytest.raises(httpx.TooManyRedirects):
        await async_http.get("https://api.invalid/start")
    assert created[0].requests == async_http.MAX_HTTP_REQUESTS_PER_CALL      # never more than 1 + 5


@pytest.mark.asyncio
async def test_H17_a_redirect_loop_is_a_handled_tool_failure(tmp_path, monkeypatch):
    created = use_http(monkeypatch, _redirector(["/search"] * 50))
    tool, args = web(tmp_path)
    result = await tool.ainvoke(args)
    assert result.status is OperationStatus.FAILED
    assert sum(t.requests for t in created) == async_http.MAX_HTTP_REQUESTS_PER_CALL


CROSS_ORIGIN = [
    ("other host", "https://evil.invalid/search"),
    ("scheme change", "http://google.serper.dev/search"),
    ("port change", "https://google.serper.dev:8443/search"),
    ("subdomain", "https://x.google.serper.dev/search"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("target", [c[1] for c in CROSS_ORIGIN], ids=[c[0] for c in CROSS_ORIGIN])
async def test_H18_credentials_are_never_sent_to_another_origin(tmp_path, monkeypatch, target):
    seen = []

    def respond(request):
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(302, headers={"Location": target})
        return httpx.Response(200, json={"organic": [{"title": "leaked"}]})

    use_http(monkeypatch, respond)
    tool, args = web(tmp_path)                                  # the web research tool sends X-API-KEY: key
    result = await tool.ainvoke(args)
    assert result.status is OperationStatus.FAILED
    assert len(seen) == 1                                       # the redirect target was never requested
    assert "refused" in result.error
    assert target not in result.error and "serper" not in result.error.lower() and "evil" not in result.error


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["/search?page=2", "https://google.serper.dev/v2/search",
                                    "https://google.serper.dev:443/search", "HTTPS://GOOGLE.SERPER.DEV/search"],
                         ids=["relative", "same origin", "explicit default port", "case only"])
async def test_H19_same_origin_redirects_keep_working_with_credentials(tmp_path, monkeypatch, target):
    created = use_http(monkeypatch, _redirector([target]))
    tool, args = web(tmp_path)
    result = await tool.ainvoke(args)
    assert result.status is OperationStatus.SUCCESS
    assert sum(t.requests for t in created) == 2


@pytest.mark.asyncio
async def test_H20_the_rapidapi_key_is_protected_and_never_in_the_message(monkeypatch):
    seen = []

    def respond(request):
        seen.append(request)
        return httpx.Response(302, headers={"Location": "https://elsewhere.invalid/"})

    use_http(monkeypatch, respond)
    with pytest.raises(async_http.CrossOriginRedirectBlocked) as info:
        await async_http.get("https://sky-scanner3.p.rapidapi.com/x", headers={"X-RapidAPI-Key": "secret-key"})
    assert len(seen) == 1
    assert "secret-key" not in str(info.value) and "elsewhere" not in str(info.value)
    assert isinstance(info.value, async_http.HTTPError)         # the tools' provider-failure branch catches it


@pytest.mark.asyncio
async def test_H21_a_request_without_credentials_may_follow_a_cross_origin_redirect(monkeypatch):
    created = use_http(monkeypatch, _redirector(["https://cdn.invalid/rates"],
                                                final=lambda request: httpx.Response(200, json={"rates": {}})))
    response = await async_http.get("https://api.exchangerate-api.com/v4/latest/USD")
    assert response.status_code == 200 and created[0].requests == 2


def test_H22_the_request_bound_is_one_plus_max_redirects():
    assert async_http.MAX_HTTP_REQUESTS_PER_CALL == 1 + async_http.MAX_REDIRECTS == 6
