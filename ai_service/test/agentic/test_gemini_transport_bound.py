# ai_service/test/agentic/test_gemini_transport_bound.py
"""Wave 1A: Gemini transport bound (contract w2-wave0-retry-architecture-contract.md §8.1).

Decision: keep google-genai's aiohttp transport and count its hidden reconnect.
These tests drive the model our factory builds (models_factory.get_model:
max_retries=1, timeout=request_timeout_seconds) through the real
langchain-google-genai and google-genai code, with only the aiohttp session
replaced by an offline fake. No socket is opened, and no provider is called.

Proven:
- aiohttp is the transport selected (no httpx client is injected);
- a connection-level error is re-sent once by the SDK itself, never more, so
  one model call makes at most 2 HTTP requests;
- an HTTP status error (503, 429) is not retried by the SDK (1 request);
- control: a higher max_retries really would multiply requests;
- cancellation by our attempt deadline reaches the in-flight request;
- the reconnect reuses the same session, and closing the client closes it once.
"""
import asyncio
import json

import aiohttp
import pytest
import tenacity
from aiohttp.client_reqrep import ConnectionKey
from google.genai import _api_client as genai_api_client
from google.genai import errors as genai_errors

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.retry_budget import AttemptTimeout, run_attempt
from ai_service.src.agentic.graph.retry_classification import FailureReason, classify
from ai_service.src.agentic.utils import models_factory

OK_BODY = json.dumps({
    "candidates": [{"content": {"role": "model", "parts": [{"text": "ok"}]}, "finishReason": "STOP"}],
    "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1, "totalTokenCount": 2},
})


class FakeResponse(aiohttp.ClientResponse):
    """Passes google-genai's isinstance(aiohttp.ClientResponse) check without a connection."""

    def __init__(self, status, body):  # noqa: D107 - deliberately skips aiohttp's own __init__
        self.status, self._body, self.reason = status, body, "fake"

    @property
    def headers(self):
        return {"content-type": "application/json"}

    async def text(self, *args, **kwargs):
        return self._body

    async def json(self, *args, **kwargs):
        return json.loads(self._body)

    def __del__(self):
        pass


def error_body(code, status):
    return json.dumps({"error": {"code": code, "message": status.lower(), "status": status}})


class FakeSession:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.requests = 0
        self.close_calls = 0
        self.closed = False
        self.cancelled = False

    async def request(self, **kwargs):
        self.requests += 1
        outcome = self.outcomes.pop(0)
        if outcome == "hang":
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.cancelled = True
                raise
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    async def close(self):
        self.close_calls += 1
        self.closed = True


def connector_error():
    return aiohttp.ClientConnectorError(ConnectionKey("provider.invalid", 443, True, None, None, None, None),
                                        OSError("refused"))


def detach_client(model):
    """Close a test-built ChatGoogleGenerativeAI's client and detach it before garbage collection.

    ChatGoogleGenerativeAI.__del__ (langchain-google-genai 4.2.0), when it runs
    outside a running event loop, creates and closes its own loop and then calls
    asyncio.set_event_loop(None). If that happens after pytest-asyncio has set a
    test's loop but before the test starts, the test fails with "There is no
    current event loop". With the client detached, __del__ returns early
    (`if self.client is None: return`). Test-only: production models live for
    the server lifetime.
    """
    client, model.client = model.client, None
    if client is not None:
        client.close()                      # google.genai Client: closes the sync HTTP client


@pytest.fixture
def model(monkeypatch):
    config = AppConfig.from_env()
    config.api.google_api_key = "dummy"
    built = models_factory.get_model("planner", config)
    # The SDK sleeps 1 + randint(0, 9) s before its hidden re-send; keep it at 1 s.
    monkeypatch.setattr(genai_api_client.random, "randint", lambda a, b: 0)
    yield built
    detach_client(built)                    # runs even when the test failed


def attach(model, session, monkeypatch):
    api = model.client._api_client
    sessions = []

    async def get_session():
        sessions.append(session)
        return session

    monkeypatch.setattr(api, "_get_aiohttp_session", get_session)
    return sessions


def test_T0_aiohttp_is_the_selected_transport(model):
    assert model.max_retries == models_factory.GEMINI_SDK_ATTEMPTS == 1
    assert model.client._api_client._use_aiohttp() is True


@pytest.mark.asyncio
async def test_T1_success_is_one_request(model, monkeypatch):
    session = FakeSession([FakeResponse(200, OK_BODY)])
    attach(model, session, monkeypatch)
    assert (await model.ainvoke("hi")).content == "ok"
    assert session.requests == 1


@pytest.mark.asyncio
async def test_T2_connect_error_is_resent_once_by_the_sdk(model, monkeypatch):
    session = FakeSession([connector_error(), FakeResponse(200, OK_BODY)])
    sessions = attach(model, session, monkeypatch)
    assert (await model.ainvoke("hi")).content == "ok"
    assert session.requests == 2                                    # the hidden reconnect
    assert len(set(map(id, sessions))) == 1                         # same session, no new one


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [connector_error, aiohttp.ServerDisconnectedError, aiohttp.ClientOSError],
                         ids=["connector", "server disconnected", "os error"])
async def test_T3_one_model_call_never_makes_more_than_two_requests(model, monkeypatch, error):
    session = FakeSession([error(), error(), FakeResponse(200, OK_BODY)])
    attach(model, session, monkeypatch)
    with pytest.raises(aiohttp.ClientError) as info:
        await model.ainvoke("hi")
    assert session.requests == 2                                    # bound: 2, the success is never reached
    assert classify(info.value).retryable                           # our graph budget decides any further attempt


@pytest.mark.asyncio
@pytest.mark.parametrize("code,status,error_type", [(503, "UNAVAILABLE", genai_errors.ServerError),
                                                    (429, "RESOURCE_EXHAUSTED", genai_errors.ClientError)])
async def test_T4_http_status_errors_are_not_retried_by_the_sdk(model, monkeypatch, code, status, error_type):
    session = FakeSession([FakeResponse(code, error_body(code, status)), FakeResponse(200, OK_BODY)])
    attach(model, session, monkeypatch)
    with pytest.raises(Exception) as info:
        await model.ainvoke("hi")
    assert session.requests == 1
    cause = info.value.__cause__ if not isinstance(info.value, error_type) else info.value
    assert isinstance(cause, error_type) and cause.code == code


@pytest.mark.asyncio
async def test_T5_control_a_higher_sdk_retry_setting_would_multiply_requests(model, monkeypatch):
    # Shows the max_retries=1 setting is what bounds the SDK: with 3, a 503 is sent 3 times.
    monkeypatch.setattr(genai_api_client.tenacity, "wait_exponential_jitter", lambda **_: tenacity.wait_none())
    model.max_retries = 3
    session = FakeSession([FakeResponse(503, error_body(503, "UNAVAILABLE"))] * 3)
    attach(model, session, monkeypatch)
    with pytest.raises(genai_errors.ServerError):
        await model.ainvoke("hi")
    assert session.requests == 3


@pytest.mark.asyncio
async def test_T6_our_attempt_deadline_cancels_the_in_flight_request(model, monkeypatch):
    session = FakeSession(["hang"])
    attach(model, session, monkeypatch)
    with pytest.raises(AttemptTimeout):
        await run_attempt(lambda: model.ainvoke("hi"), timeout_seconds=0.05)
    assert session.cancelled is True
    assert session.requests == 1
    assert classify(AttemptTimeout("x")).reason is FailureReason.OWN_TIMEOUT


@pytest.mark.asyncio
async def test_T7_closing_the_client_closes_the_session_exactly_once(model, monkeypatch):
    session = FakeSession([connector_error(), FakeResponse(200, OK_BODY)])
    attach(model, session, monkeypatch)
    await model.ainvoke("hi")
    api = model.client._api_client
    api._aiohttp_session = session                                  # what the SDK would hold after use
    await model.client.aio.aclose()
    assert session.close_calls == 1
