# ai_service/test/agentic/http_mock_support.py
"""Offline HTTP for the async tools (Wave 1B).

Every tools/async_http request is routed to an httpx.MockTransport, so the real
httpx client, response parsing and raise_for_status run, but no socket opens.
"""
import httpx

from ai_service.src.agentic.tools import async_http


class CountingMockTransport(httpx.MockTransport):
    def __init__(self, handler):
        super().__init__(handler)
        self.requests = 0
        self.closed = 0

    async def handle_async_request(self, request):
        self.requests += 1
        return await super().handle_async_request(request)

    async def aclose(self):
        self.closed += 1
        await super().aclose()


# Hosts the transport-level tests address. C1: the external-tool switch is stub by
# default, so these tests opt in to live mode for exactly these hosts; the switch
# itself is tested in test_external_tools_switch.py.
MOCK_LIVE_HOSTS = (
    "api.exchangerate-api.com", "open.er-api.com", "geocoding-api.open-meteo.com", "api.open-meteo.com",
    "sky-scanner3.p.rapidapi.com", "google.serper.dev", "x.google.serper.dev",
    "raw.githubusercontent.com", "api.invalid", "cdn.invalid", "elsewhere.invalid",
    "evil.invalid", "proxy.invalid",
)


def allow_live_hosts(monkeypatch, hosts=MOCK_LIVE_HOSTS):
    monkeypatch.setenv("EXTERNAL_TOOLS", "live")
    monkeypatch.setenv("EXTERNAL_TOOLS_ALLOW", ",".join(hosts))


def use_http(monkeypatch, handler, live_hosts=MOCK_LIVE_HOSTS):
    """Route every async_http request to handler(request), which returns an httpx.Response or raises.

    Returns the list of transports created (one per tool HTTP call). The C1
    switch is set to live for ``live_hosts`` only (pass ``None`` to leave the
    environment untouched, e.g. to test the stub default).
    """
    if live_hosts is not None:
        allow_live_hosts(monkeypatch, live_hosts)
    created = []

    def factory():
        transport = CountingMockTransport(handler)
        created.append(transport)
        return transport

    monkeypatch.setattr(async_http, "transport_factory", factory)
    return created


def returns(value):
    async def fake(*args, **kwargs):
        return value
    return fake


def raises(exc):
    async def fake(*args, **kwargs):
        raise exc
    return fake
