# ai_service/src/agentic/tools/async_http.py
"""Async HTTP for agent tools (Wave 1B; contract w2-wave0-retry-architecture-contract.md §10.2).

Replaces ``asyncio.to_thread(requests...)``. A thread cannot be interrupted, so
when an attempt timed out or was cancelled, the ``requests`` call kept running
(and could still be billed) until its socket timeout. Here the request runs on
the event loop and is cancelled with the awaiting task.

Rules:
- one ``httpx.AsyncClient`` per call, always closed (also on cancellation or
  error), so no connection or client outlives the tool call;
- an explicit timeout on every call;
- no automatic retry: the client is built **without** a custom transport, so
  httpx uses its default transport and, for environment proxies, its proxy
  transports, all with ``retries=0``. Retries belong to the graph's retry
  budget only (OD-4);
- redirects are followed, as requests did, but at most ``MAX_REDIRECTS`` times,
  so one logical request is at most ``1 + MAX_REDIRECTS`` HTTP requests;
- a request carrying provider credentials is never redirected to another
  origin (scheme, host and effective port): that redirect is refused instead
  of forwarding the key. This is stricter than requests, which kept custom
  headers such as X-API-KEY on cross-origin redirects.

Environment (``trust_env=True``, httpx 0.28):
- ``HTTP_PROXY``, ``HTTPS_PROXY``, ``ALL_PROXY`` and ``NO_PROXY`` are used;
- ``SSL_CERT_FILE`` / ``SSL_CERT_DIR`` are used by httpx itself;
- ``REQUESTS_CA_BUNDLE`` (requests-only) is honoured here when neither of
  those is set: a file is used as ``cafile``, a directory as ``capath``.
Not reproduced: ``CURL_CA_BUNDLE`` and ``.netrc`` credentials (requests reads
both; nothing here does).

The response body is read before the client closes, so callers can use
``.json()``, ``.text`` and ``.raise_for_status()`` afterwards.

External-tool switch (C1, 2026-11-26):
- ``EXTERNAL_TOOLS`` selects the mode. Only the exact value ``live`` (case and
  surrounding spaces ignored) enables outbound calls. Unset, empty, ``stub`` or
  any other value means **stub**: every request is refused before a client or
  socket exists (fail closed; a typo never enables live calls).
- In live mode the destination host must also appear in ``EXTERNAL_TOOLS_ALLOW``
  (comma-separated, exact host match, no wildcards). Every redirect target is
  re-checked against the same rule before it is followed.
- A refusal raises ``ExternalToolsDisabled``, an ``httpx.RequestError``, so each
  tool's existing ``HTTPError`` handling returns its typed unavailable result.
- The refusal log line holds only the method, host and mode: never headers,
  query strings, parameters or keys.
- Scope: only HTTP sent through this module. The Gemini client and the
  Firebase Admin SDK use their own stacks and are not covered.
"""
from __future__ import annotations

import logging
import os
import ssl
from typing import Any, Callable, Optional, Union

import httpx

DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_REDIRECTS = 5
# One logical request (one tool HTTP call) is at most this many HTTP requests.
MAX_HTTP_REQUESTS_PER_CALL = 1 + MAX_REDIRECTS

# Headers that carry provider credentials (compared case-insensitively).
CREDENTIAL_HEADERS = frozenset({"x-api-key", "x-rapidapi-key", "authorization"})
_DEFAULT_PORTS = {"http": 80, "https": 443}

HTTPError = httpx.HTTPError
TimeoutException = httpx.TimeoutException


class CrossOriginRedirectBlocked(httpx.RequestError):
    """A credentialed request was redirected to a different origin; not followed."""


class ExternalToolsDisabled(httpx.RequestError):
    """An external-tool request was refused by the C1 switch (stub mode or host not allowed)."""


EXTERNAL_TOOLS_ENV = "EXTERNAL_TOOLS"
EXTERNAL_TOOLS_ALLOW_ENV = "EXTERNAL_TOOLS_ALLOW"
_logger = logging.getLogger(__name__)


def external_tools_mode() -> str:
    """``"live"`` only for the exact value live; everything else (unset, empty, invalid) is ``"stub"``."""
    raw = (os.environ.get(EXTERNAL_TOOLS_ENV) or "").strip().lower()
    return "live" if raw == "live" else "stub"


def allowed_hosts() -> frozenset:
    raw = os.environ.get(EXTERNAL_TOOLS_ALLOW_ENV) or ""
    return frozenset(h.strip().lower() for h in raw.split(",") if h.strip())


def host_permitted(host: Optional[str]) -> bool:
    """True only in live mode for a host listed exactly in the allow-list."""
    return external_tools_mode() == "live" and bool(host) and host.lower() in allowed_hosts()


def _refuse(method: str, host: Optional[str], request: Optional[httpx.Request] = None) -> None:
    mode = external_tools_mode()
    # Method, host and mode only: never the URL query, headers or credentials.
    _logger.info("external_call_blocked method=%s host=%s mode=%s", method.upper(), host or "", mode)
    raise ExternalToolsDisabled(
        f"External tool call blocked (mode={mode}, host={host or 'unknown'}).", request=request
    )


def _guard_url(method: str, url: Any) -> None:
    try:
        host = httpx.URL(str(url)).host
    except httpx.InvalidURL:
        host = None
    if not host_permitted(host):
        _refuse(method, host)


async def _refuse_disallowed_redirect(response: httpx.Response) -> None:
    """Response hook: a redirect target must also pass the switch before it is followed."""
    if not response.has_redirect_location:
        return
    try:
        target = _redirect_target(response)
    except httpx.InvalidURL:
        target = None
    host = target.host if target is not None else None
    if not host_permitted(host):
        _refuse(response.request.method, host, request=response.request)


# Test seam: None in production (httpx's default transport and environment
# proxies). Tests set a factory returning an httpx.MockTransport.
transport_factory: Optional[Callable[[], httpx.AsyncBaseTransport]] = None


def _origin(url: httpx.URL) -> tuple:
    scheme = url.scheme.lower()
    return scheme, (url.host or "").lower(), url.port or _DEFAULT_PORTS.get(scheme)


def _redirect_target(response: httpx.Response) -> Optional[httpx.URL]:
    location = response.headers.get("Location")
    if location is None:
        return None
    target = httpx.URL(location)
    return target if target.host else response.request.url.join(target)


async def _refuse_cross_origin_credentials(response: httpx.Response) -> None:
    """Response hook: runs before httpx follows a redirect."""
    if not response.has_redirect_location:
        return
    request = response.request
    if not any(name.lower() in CREDENTIAL_HEADERS for name in request.headers.keys()):
        return
    try:
        target = _redirect_target(response)
    except httpx.InvalidURL:
        target = None
    if target is None or _origin(target) != _origin(request.url):
        # Neither the credential nor the redirect target URL is put in the message.
        raise CrossOriginRedirectBlocked(
            "A redirect to a different origin was refused for a request carrying credentials.",
            request=request,
        )


def _ca_bundle_verify() -> Union[ssl.SSLContext, bool]:
    """``verify`` for the client: httpx's own handling, plus REQUESTS_CA_BUNDLE when that is the only CA setting."""
    if os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"):
        return True                                   # httpx applies these itself (trust_env)
    bundle = os.environ.get("REQUESTS_CA_BUNDLE")
    if not bundle:
        return True                                   # certifi default
    if os.path.isdir(bundle):
        return ssl.create_default_context(capath=bundle)
    return ssl.create_default_context(cafile=bundle)


def build_client(timeout: float) -> httpx.AsyncClient:
    """The client every tool call uses (exposed so its configuration can be tested)."""
    transport = transport_factory() if transport_factory is not None else None
    return httpx.AsyncClient(
        transport=transport,
        timeout=httpx.Timeout(timeout),
        follow_redirects=True,
        max_redirects=MAX_REDIRECTS,
        trust_env=True,
        verify=_ca_bundle_verify(),
        event_hooks={"response": [_refuse_cross_origin_credentials, _refuse_disallowed_redirect]},
    )


async def request(method: str, url: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS, **kwargs: Any) -> httpx.Response:
    """Send one logical request (at most MAX_HTTP_REQUESTS_PER_CALL HTTP requests) and return the read response.

    The C1 switch runs first: in stub mode, or for a host not on the allow-list,
    ``ExternalToolsDisabled`` is raised before any client or transport is created.
    """
    _guard_url(method, url)
    async with build_client(timeout) as client:
        response = await client.request(method, url, **kwargs)
        await response.aread()
        return response


async def get(url: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS, **kwargs: Any) -> httpx.Response:
    return await request("GET", url, timeout=timeout, **kwargs)


async def post(url: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS, **kwargs: Any) -> httpx.Response:
    return await request("POST", url, timeout=timeout, **kwargs)
