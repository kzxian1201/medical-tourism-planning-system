# ai_service/src/agentic/graph/retry_classification.py
"""Strict retry classification (Wave 1A; contract w2-wave0-retry-architecture-contract.md §8.2).

Rules:
1. The outermost exception is classified first.
2. Only allow-listed wrapper exceptions delegate, and only to their explicit
   ``__cause__`` (``raise ... from e``). Nothing else is unwrapped.
3. ``__context__`` (the exception that happened to be in flight when another
   was raised) is never read: a business-rule error raised while handling a
   transient one stays terminal.
4. Anything not recognised below is TERMINAL. Unknown errors are never retried.

The result says whether a retry is allowed in principle. Budgets (attempts per
chain and plan, the execution window, the one-retry rule for an ambiguous 429)
are applied by the caller, not here.
"""
from __future__ import annotations

import asyncio
import ssl
from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterable, Optional

from ai_service.src.agentic.models.retry import FailureKind


class FailureReason(str, Enum):
    OWN_TIMEOUT = "own_timeout"                 # our per-attempt deadline
    CONNECT = "connect"                         # connection could not be established (request not sent)
    READ_TIMEOUT = "read_timeout"               # timeout after the request may have been sent
    DISCONNECT = "disconnect"                   # connection lost; the provider may have processed and billed it
    HTTP_408 = "http_408"
    HTTP_5XX = "http_5xx"                       # 500/502/503/504
    RATE_LIMIT = "rate_limit"                   # 429 with per-minute evidence
    AMBIGUOUS_429 = "ambiguous_429"             # 429 without usable details: at most one retry per chain (C4)
    DAILY_QUOTA = "daily_quota"                 # 429 with per-day evidence
    HTTP_TERMINAL = "http_terminal"             # other 4xx, 501, 505+
    TLS_CERTIFICATE = "tls_certificate"         # certificate validation failed (deterministic)
    TLS_ERROR = "tls_error"                     # TLS configuration / handshake failure (deterministic)
    INVALID_REQUEST = "invalid_request"         # ValueError / TypeError / KeyError from our code
    INVALID_OUTPUT = "invalid_output"           # validation or structured-output parsing
    TOOL_LIMIT = "tool_limit"                   # ToolCallLimitExceededError
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Classification:
    kind: FailureKind
    reason: FailureReason
    # Provider-suggested wait for a 429 (RetryInfo.retryDelay), in seconds, if given.
    retry_after_seconds: Optional[float] = None

    @property
    def retryable(self) -> bool:
        return self.kind is FailureKind.TRANSIENT


def _t(reason: FailureReason, retry_after: Optional[float] = None) -> Classification:
    return Classification(FailureKind.TRANSIENT, reason, retry_after)


def _x(reason: FailureReason) -> Classification:
    return Classification(FailureKind.TERMINAL, reason)


class AttemptTimeout(Exception):
    """Our own per-attempt deadline expired (transient)."""


_TRANSIENT_HTTP = {408: FailureReason.HTTP_408, 500: FailureReason.HTTP_5XX, 502: FailureReason.HTTP_5XX,
                   503: FailureReason.HTTP_5XX, 504: FailureReason.HTTP_5XX}


def _wrapper_types() -> tuple:
    """Exceptions that only wrap a provider error raised ``from`` it."""
    try:
        from langchain_google_genai.chat_models import ChatGoogleGenerativeAIError
        from langchain_google_genai._common import GoogleGenerativeAIError
        return (ChatGoogleGenerativeAIError, GoogleGenerativeAIError)
    except ImportError:  # pragma: no cover - project dependency
        return ()


def _status_code(exc: BaseException) -> Optional[int]:
    for name in ("code", "status_code"):
        value = getattr(exc, name, None)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _error_details(exc: BaseException) -> Iterable[dict]:
    """The ``error.details`` entries of a Google API error body, if it has any."""
    body = getattr(exc, "details", None)
    if isinstance(body, dict):
        error = body.get("error", body)
        details = error.get("details") if isinstance(error, dict) else None
        if isinstance(details, list):
            return [item for item in details if isinstance(item, dict)]
    return []


def _seconds(value: Any) -> Optional[float]:
    if isinstance(value, str) and value.endswith("s"):
        try:
            return max(float(value[:-1]), 0.0)
        except ValueError:
            return None
    return None


def classify_429(exc: BaseException) -> Classification:
    """429 from structured details first; free text only to recognise a daily quota.

    The live Gemini 429 body is not verified (contract §17). Without structured
    details the 429 is ambiguous (at most one retry per chain, C4).
    """
    quota_ids, retry_after = [], None
    for item in _error_details(exc):
        kind = str(item.get("@type", ""))
        if kind.endswith("QuotaFailure"):
            for violation in item.get("violations") or []:
                if isinstance(violation, dict):
                    quota_ids.append(str(violation.get("quotaId", "")))
        elif kind.endswith("RetryInfo"):
            retry_after = _seconds(item.get("retryDelay"))
    if any("PerDay" in q for q in quota_ids):
        return _x(FailureReason.DAILY_QUOTA)
    if any("PerMinute" in q for q in quota_ids) or retry_after is not None:
        return _t(FailureReason.RATE_LIMIT, retry_after)
    text = f"{getattr(exc, 'message', '')} {exc}"
    if "PerDay" in text or "per day" in text.lower():
        return _x(FailureReason.DAILY_QUOTA)            # conservative: a daily limit is never retried
    return _t(FailureReason.AMBIGUOUS_429)


def _classify_http(exc: BaseException, code: Optional[int]) -> Classification:
    if code in _TRANSIENT_HTTP:
        return _t(_TRANSIENT_HTTP[code])
    if code == 429:
        return classify_429(exc)
    return _x(FailureReason.HTTP_TERMINAL)


# The TLS connection was cut during or after the handshake (EOF, close_notify,
# OS-level error): the same request may succeed on a new connection.
_TRANSIENT_TLS = (ssl.SSLEOFError, ssl.SSLZeroReturnError, ssl.SSLSyscallError)


def _classify_tls(os_error: Optional[BaseException]) -> Classification:
    """A ClientConnectorSSLError, by the ssl error it explicitly carries (its os_error attribute).

    Only a cut connection is retried; a certificate failure or any other TLS
    error (protocol version, handshake, configuration) is deterministic.
    """
    if isinstance(os_error, ssl.SSLCertVerificationError):
        return _x(FailureReason.TLS_CERTIFICATE)
    if isinstance(os_error, _TRANSIENT_TLS):
        return _t(FailureReason.DISCONNECT)
    return _x(FailureReason.TLS_ERROR)


def _classify_one(exc: BaseException) -> Optional[Classification]:
    """The class of this exception alone, or None if it is not recognised."""
    if isinstance(exc, asyncio.CancelledError):
        return _x(FailureReason.CANCELLED)
    if isinstance(exc, AttemptTimeout):
        return _t(FailureReason.OWN_TIMEOUT)

    try:
        from google.genai import errors as genai_errors
        if isinstance(exc, genai_errors.APIError):
            return _classify_http(exc, _status_code(exc))
    except ImportError:  # pragma: no cover
        pass

    try:
        import groq
        if isinstance(exc, groq.APITimeoutError):
            return _t(FailureReason.READ_TIMEOUT)
        if isinstance(exc, groq.APIConnectionError):
            return _t(FailureReason.CONNECT)
        if isinstance(exc, groq.APIStatusError):
            return _classify_http(exc, _status_code(exc))
    except ImportError:  # pragma: no cover
        pass

    # 2026-12-06: the local Ollama lane talks through langchain_openai, so its failures are OpenAI SDK errors (the
    # same shape as Groq's). Without this branch a local timeout or dropped connection was UNKNOWN and terminal.
    try:
        import openai
        if isinstance(exc, openai.APITimeoutError):
            return _t(FailureReason.READ_TIMEOUT)
        if isinstance(exc, openai.APIConnectionError):
            return _t(FailureReason.CONNECT)
        if isinstance(exc, openai.APIStatusError):
            return _classify_http(exc, _status_code(exc))
    except ImportError:  # pragma: no cover
        pass

    try:
        import aiohttp
        # Order matters. The TLS classes are subclasses of ClientConnectorError,
        # which is a subclass of ClientOSError, so they are checked first: a
        # certificate or TLS configuration failure must not fall through to the
        # retryable connector branch.
        if isinstance(exc, aiohttp.ClientConnectorCertificateError):
            return _x(FailureReason.TLS_CERTIFICATE)
        if isinstance(exc, aiohttp.ClientConnectorSSLError):
            return _classify_tls(getattr(exc, "os_error", None))
        if isinstance(exc, aiohttp.ClientSSLError):
            return _x(FailureReason.TLS_ERROR)
        if isinstance(exc, aiohttp.ClientConnectorError):
            return _t(FailureReason.CONNECT)
        if isinstance(exc, aiohttp.ServerTimeoutError):
            return _t(FailureReason.READ_TIMEOUT)
        if isinstance(exc, (aiohttp.ServerDisconnectedError, aiohttp.ClientOSError)):
            return _t(FailureReason.DISCONNECT)
    except ImportError:  # pragma: no cover
        pass

    try:
        import httpx
        if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
            return _t(FailureReason.CONNECT)
        if isinstance(exc, httpx.TimeoutException):
            return _t(FailureReason.READ_TIMEOUT)
        if isinstance(exc, (httpx.ReadError, httpx.RemoteProtocolError)):
            return _t(FailureReason.DISCONNECT)
    except ImportError:  # pragma: no cover
        pass

    # A timeout that is not our own deadline: the SDK request timeout (aiohttp
    # raises asyncio.TimeoutError, an alias of TimeoutError on Python 3.11+).
    if isinstance(exc, TimeoutError):
        return _t(FailureReason.READ_TIMEOUT)

    try:
        from langchain.agents.middleware.tool_call_limit import ToolCallLimitExceededError
        if isinstance(exc, ToolCallLimitExceededError):
            return _x(FailureReason.TOOL_LIMIT)
    except ImportError:  # pragma: no cover
        pass
    try:
        from pydantic import ValidationError
        if isinstance(exc, ValidationError):
            return _x(FailureReason.INVALID_OUTPUT)
    except ImportError:  # pragma: no cover
        pass
    try:
        from langchain.agents.structured_output import StructuredOutputValidationError
        if isinstance(exc, StructuredOutputValidationError):
            return _x(FailureReason.INVALID_OUTPUT)
    except ImportError:  # pragma: no cover
        pass
    if isinstance(exc, (ValueError, TypeError, KeyError)):
        return _x(FailureReason.INVALID_REQUEST)
    return None


def classify(exc: BaseException) -> Classification:
    """Classify an attempt failure (see the module docstring for the rules)."""
    wrappers = _wrapper_types()
    current: Optional[BaseException] = exc
    for _ in range(8):                                  # bounded: no cycles through __cause__
        if current is None:
            break
        found = _classify_one(current)
        if found is not None:
            return found
        if wrappers and isinstance(current, wrappers) and current.__cause__ is not None:
            current = current.__cause__                 # explicit cause only; __context__ is never read
            continue
        break
    return _x(FailureReason.UNKNOWN)


def classify_failure(exc: BaseException) -> FailureKind:
    """Just the kind (TRANSIENT or TERMINAL)."""
    return classify(exc).kind
