# ai_service/test/agentic/test_retry_classification.py
"""Wave 1A: strict retry classification (contract w2-wave0-retry-architecture-contract.md §8.2).

Every documented error category; the outermost exception decides; only
allow-listed wrappers delegate to their explicit __cause__; __context__ is
never read; unknown errors are terminal; an ambiguous 429 is retried at most
once per chain. Fake exception objects only: no network, no provider call.
"""
import asyncio
import json

import aiohttp
import groq
import httpx
import openai
import pytest
from aiohttp.client_reqrep import ConnectionKey
from google.genai import errors as genai_errors
from langchain.agents.middleware.tool_call_limit import ToolCallLimitExceededError
from langchain.agents.structured_output import StructuredOutputValidationError
from langchain_google_genai._common import GoogleGenerativeAIError
from langchain_google_genai.chat_models import ChatGoogleGenerativeAIError
from pydantic import BaseModel, ValidationError

from ai_service.src.agentic.graph import retry_budget
from ai_service.src.agentic.graph.retry_classification import (AttemptTimeout, FailureReason as R,
                                                               classify, classify_429, classify_failure)
from ai_service.src.agentic.models.retry import FailureKind, RetryRecord

T, X = FailureKind.TRANSIENT, FailureKind.TERMINAL
REQUEST = httpx.Request("POST", "https://provider.invalid/v1")


def gemini(code, details=None, message="error"):
    body = {"error": {"code": code, "message": message, "status": "X"}}
    if details is not None:
        body["error"]["details"] = details
    cls = genai_errors.ServerError if code >= 500 else genai_errors.ClientError
    return cls(code, body)


def quota(quota_id):
    return [{"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota_id}]}]


def retry_info(delay):
    return [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay}]


def groq_status(cls, code):
    return cls("groq error", response=httpx.Response(code, request=REQUEST), body=None)


def connector_error():
    return aiohttp.ClientConnectorError(ConnectionKey("provider.invalid", 443, True, None, None, None, None),
                                        OSError("refused"))


class _M(BaseModel):
    a: int


def validation_error():
    try:
        _M(a="x")
    except ValidationError as e:
        return e


def wrapped(outer, inner):
    """outer raised `from` inner: an explicit __cause__."""
    try:
        try:
            raise inner
        except BaseException as caught:
            raise outer from caught
    except BaseException as e:
        return e


def in_context(outer, inner):
    """outer raised while handling inner: only an implicit __context__."""
    try:
        try:
            raise inner
        except BaseException:
            raise outer
    except BaseException as e:
        return e


CASES = [
    # connection and timeouts
    ("connect: aiohttp ClientConnectorError", connector_error(), T, R.CONNECT),
    ("connect: httpx ConnectError", httpx.ConnectError("refused"), T, R.CONNECT),
    ("connect timeout: httpx ConnectTimeout", httpx.ConnectTimeout("slow"), T, R.CONNECT),
    ("read timeout: httpx ReadTimeout", httpx.ReadTimeout("slow"), T, R.READ_TIMEOUT),
    ("read timeout: aiohttp ServerTimeoutError", aiohttp.ServerTimeoutError("slow"), T, R.READ_TIMEOUT),
    ("read timeout: SDK asyncio.TimeoutError", asyncio.TimeoutError(), T, R.READ_TIMEOUT),
    ("own attempt timeout", AttemptTimeout("deadline"), T, R.OWN_TIMEOUT),
    ("server disconnected: aiohttp", aiohttp.ServerDisconnectedError(), T, R.DISCONNECT),
    ("connection reset: aiohttp ClientOSError", aiohttp.ClientOSError(), T, R.DISCONNECT),
    ("connection reset: httpx ReadError", httpx.ReadError("reset"), T, R.DISCONNECT),
    ("protocol error: httpx RemoteProtocolError", httpx.RemoteProtocolError("eof"), T, R.DISCONNECT),
    # HTTP status
    ("HTTP 408", gemini(408), T, R.HTTP_408),
    ("HTTP 500", gemini(500), T, R.HTTP_5XX),
    ("HTTP 502", gemini(502), T, R.HTTP_5XX),
    ("HTTP 503", gemini(503), T, R.HTTP_5XX),
    ("HTTP 504", gemini(504), T, R.HTTP_5XX),
    ("HTTP 501", gemini(501), X, R.HTTP_TERMINAL),
    ("HTTP 505", gemini(505), X, R.HTTP_TERMINAL),
    ("HTTP 400", gemini(400), X, R.HTTP_TERMINAL),
    ("HTTP 401", gemini(401), X, R.HTTP_TERMINAL),
    ("HTTP 403", gemini(403), X, R.HTTP_TERMINAL),
    ("HTTP 404", gemini(404), X, R.HTTP_TERMINAL),
    ("HTTP 422", gemini(422), X, R.HTTP_TERMINAL),
    # 429
    ("429 per-minute quota id", gemini(429, quota("GenerateRequestsPerMinutePerProjectPerModel")), T, R.RATE_LIMIT),
    ("429 RetryInfo only", gemini(429, retry_info("12s")), T, R.RATE_LIMIT),
    ("429 daily quota id", gemini(429, quota("GenerateRequestsPerDayPerProjectPerModel-FreeTier")), X, R.DAILY_QUOTA),
    ("429 daily quota in text only", gemini(429, message="Quota exceeded: requests per day"), X, R.DAILY_QUOTA),
    ("429 no details", gemini(429), T, R.AMBIGUOUS_429),
    ("429 malformed details", gemini(429, details=["not a dict", {"@type": 5}]), T, R.AMBIGUOUS_429),
    # Groq (auditor)
    ("groq timeout", groq.APITimeoutError(request=REQUEST), T, R.READ_TIMEOUT),
    ("groq connection", groq.APIConnectionError(request=REQUEST), T, R.CONNECT),
    ("groq 503", groq_status(groq.InternalServerError, 503), T, R.HTTP_5XX),
    ("groq 429 no details", groq_status(groq.RateLimitError, 429), T, R.AMBIGUOUS_429),
    ("groq 401", groq_status(groq.AuthenticationError, 401), X, R.HTTP_TERMINAL),
    # OpenAI SDK (the local Ollama lane through langchain_openai, 2026-12-06)
    ("ollama/openai timeout", openai.APITimeoutError(request=REQUEST), T, R.READ_TIMEOUT),
    ("ollama/openai connection", openai.APIConnectionError(request=REQUEST), T, R.CONNECT),
    ("ollama/openai 503", groq_status(openai.InternalServerError, 503), T, R.HTTP_5XX),
    ("ollama/openai 429 no details", groq_status(openai.RateLimitError, 429), T, R.AMBIGUOUS_429),
    ("ollama/openai 404 model not installed", groq_status(openai.NotFoundError, 404), X, R.HTTP_TERMINAL),
    # local errors
    ("invalid request ValueError", ValueError("bad request built"), X, R.INVALID_REQUEST),
    ("invalid input TypeError", TypeError("bad arg"), X, R.INVALID_REQUEST),
    ("missing evidence KeyError", KeyError("evidence"), X, R.INVALID_REQUEST),
    ("pydantic ValidationError", validation_error(), X, R.INVALID_OUTPUT),
    ("structured output parse", StructuredOutputValidationError("Out", ValueError("bad"), None), X, R.INVALID_OUTPUT),
    ("tool call limit", ToolCallLimitExceededError(1, 9, None, 8, None), X, R.TOOL_LIMIT),
    ("business rule (destination mismatch)", ValueError("destination mismatch"), X, R.INVALID_REQUEST),
    ("cancellation", asyncio.CancelledError(), X, R.CANCELLED),
    ("unknown RuntimeError", RuntimeError("?"), X, R.UNKNOWN),
    ("unknown NotImplementedError", NotImplementedError("parallel"), X, R.UNKNOWN),
    ("unknown wrapper with no cause", ChatGoogleGenerativeAIError("no cause"), X, R.UNKNOWN),
]


@pytest.mark.parametrize("exc,kind,reason", [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_C1_every_documented_category(exc, kind, reason):
    found = classify(exc)
    assert (found.kind, found.reason) == (kind, reason)
    assert classify_failure(exc) is kind


def test_C2_retry_delay_is_reported_for_rate_limits():
    assert classify_429(gemini(429, retry_info("12.5s"))).retry_after_seconds == 12.5
    assert classify_429(gemini(429, retry_info("soon"))).reason is R.AMBIGUOUS_429


@pytest.mark.parametrize("outer", [ValueError("destination mismatch"), RuntimeError("bug"),
                                   validation_error()], ids=["business rule", "unknown", "validation"])
@pytest.mark.parametrize("inner", [gemini(503), httpx.ReadTimeout("t"), AttemptTimeout("t")],
                         ids=["503", "read timeout", "own timeout"])
def test_C3_context_is_never_read(outer, inner):
    exc = in_context(outer, inner)
    assert exc.__context__ is inner and exc.__cause__ is None          # precondition
    assert classify(exc).kind is X                                       # stays terminal


@pytest.mark.parametrize("wrapper", [ChatGoogleGenerativeAIError, GoogleGenerativeAIError])
@pytest.mark.parametrize("inner,kind", [(gemini(429), T), (gemini(503), T), (gemini(400), X),
                                        (gemini(429, quota("RequestsPerDay")), X)],
                         ids=["429", "503", "400", "daily"])
def test_C4_allow_listed_wrapper_delegates_to_its_explicit_cause(wrapper, inner, kind):
    assert classify(wrapped(wrapper("Error calling model"), inner)).kind is kind


@pytest.mark.parametrize("outer", [RuntimeError("wrapper?"), ValueError("v"), Exception("e")])
def test_C5_a_non_allow_listed_exception_does_not_delegate_to_its_cause(outer):
    exc = wrapped(outer, gemini(503))
    assert exc.__cause__ is not None
    assert classify(exc).kind is X


def test_C6_a_wrapper_whose_context_is_transient_but_has_no_cause_is_terminal():
    exc = in_context(ChatGoogleGenerativeAIError("parse failed"), gemini(503))
    assert classify(exc).kind is X


def test_C7_retry_budget_re_exports_the_classifier():
    assert retry_budget.classify_failure is classify_failure
    assert retry_budget.AttemptTimeout is AttemptTimeout


def _settle(record, exc):
    state = {"retry_ledger": {"logistics": record}}
    update, will_retry = retry_budget.settle_attempt(state, "logistics", error=exc)
    return update["retry_ledger"]["logistics"], will_retry


def test_C8_an_ambiguous_429_is_retried_once_per_chain(monkeypatch):
    monkeypatch.setattr(retry_budget, "_now", lambda: 0.0)
    first = RetryRecord(operation="logistics", attempts=1, first_started_at=0.0)
    record, will_retry = _settle(first, gemini(429))
    assert will_retry and record.failures[-1].reason == R.AMBIGUOUS_429.value

    second = record.model_copy(update={"attempts": 2, "retry_pending": False})
    record, will_retry = _settle(second, gemini(429))
    assert not will_retry and record.outcome == "failed"
    assert record.failures[-1].kind is X


def test_C9_a_structured_rate_limit_is_not_limited_to_one_retry(monkeypatch):
    monkeypatch.setattr(retry_budget, "_now", lambda: 0.0)
    record = RetryRecord(operation="logistics", attempts=1, first_started_at=0.0)
    record, _ = _settle(record, gemini(429))                                     # one ambiguous
    record = record.model_copy(update={"attempts": 2, "retry_pending": False})
    record, will_retry = _settle(record, gemini(429, quota("RequestsPerMinute")))  # structured: still retryable
    assert will_retry


def test_C10_daily_quota_is_never_retried(monkeypatch):
    monkeypatch.setattr(retry_budget, "_now", lambda: 0.0)
    record, will_retry = _settle(RetryRecord(operation="logistics", attempts=1, first_started_at=0.0),
                                 gemini(429, quota("GenerateRequestsPerDayPerProjectPerModel")))
    assert not will_retry and record.outcome == "failed"


def test_C11_a_cause_cycle_terminates():
    a, b = ChatGoogleGenerativeAIError("a"), ChatGoogleGenerativeAIError("b")
    a.__cause__, b.__cause__ = b, a
    assert classify(a).kind is X


def test_C12_json_decode_error_is_invalid_request_not_transient():
    try:
        json.loads("{")
    except json.JSONDecodeError as e:
        assert classify(e).kind is X


# ---------------------------------------------------------------------------
# TLS (Wave 1A narrow correction). aiohttp's TLS errors are subclasses of
# ClientConnectorError; they must not fall through to its retryable branch.
# ---------------------------------------------------------------------------

import ssl  # noqa: E402

KEY = ConnectionKey("provider.invalid", 443, True, None, None, None, None)


def certificate_error():
    return aiohttp.ClientConnectorCertificateError(KEY, ssl.SSLCertVerificationError(1, "certificate verify failed"))


def tls_error(inner):
    return aiohttp.ClientConnectorSSLError(KEY, inner)


TLS_CASES = [
    ("certificate validation failure", certificate_error(), X, R.TLS_CERTIFICATE),
    ("SSL error carrying a certificate failure", tls_error(ssl.SSLCertVerificationError(1, "verify failed")),
     X, R.TLS_CERTIFICATE),
    ("TLS EOF during handshake", tls_error(ssl.SSLEOFError(8, "EOF occurred in violation of protocol")),
     T, R.DISCONNECT),
    ("TLS close_notify", tls_error(ssl.SSLZeroReturnError(6, "TLS/SSL connection has been closed")), T, R.DISCONNECT),
    ("TLS syscall error", tls_error(ssl.SSLSyscallError(5, "syscall")), T, R.DISCONNECT),
    ("TLS handshake/configuration failure", tls_error(ssl.SSLError(1, "[SSL: WRONG_VERSION_NUMBER] wrong version")),
     X, R.TLS_ERROR),
    ("TLS error with no os_error", tls_error(OSError()), X, R.TLS_ERROR),
    ("other ClientSSLError", aiohttp.ClientSSLError(KEY, OSError("tls")), X, R.TLS_ERROR),
    # unchanged neighbours
    ("ordinary ClientConnectorError", connector_error(), T, R.CONNECT),
    ("ServerTimeoutError", aiohttp.ServerTimeoutError("slow"), T, R.READ_TIMEOUT),
    ("ServerDisconnectedError", aiohttp.ServerDisconnectedError(), T, R.DISCONNECT),
    ("ClientOSError", aiohttp.ClientOSError(), T, R.DISCONNECT),
]


@pytest.mark.parametrize("exc,kind,reason", [c[1:] for c in TLS_CASES], ids=[c[0] for c in TLS_CASES])
def test_C13_tls_errors_are_classified_by_what_failed(exc, kind, reason):
    found = classify(exc)
    assert (found.kind, found.reason) == (kind, reason)


def test_C14_a_certificate_error_never_reaches_the_retryable_connector_branch():
    exc = certificate_error()
    # Precondition: it IS a ClientConnectorError (the retryable branch would match it).
    assert isinstance(exc, aiohttp.ClientConnectorError) and isinstance(exc, aiohttp.ClientOSError)
    assert classify(exc).kind is X
    assert classify(exc).reason is not R.CONNECT


def test_C15_a_wrapped_certificate_error_is_still_terminal():
    assert classify(wrapped(ChatGoogleGenerativeAIError("Error calling model"), certificate_error())).kind is X


def test_C16_tls_classification_does_not_read_context():
    # A TLS EOF only in __context__ of an unknown error does not make it retryable.
    exc = in_context(RuntimeError("bug"), tls_error(ssl.SSLEOFError(8, "EOF")))
    assert classify(exc).kind is X
