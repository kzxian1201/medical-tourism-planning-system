# ai_service/src/rate_limit.py
"""Rate limiting and request-resource limits for the single-worker engineering demo (2026-12-05).

Routes and their controls (route audit, 2026-12-05):

  * ``GET /health``      public read            per-IP ceiling only.
  * ``POST /sessions``   planning-session start per-user: 3 per minute (a new planning session is a workflow start).
  * ``POST /chat/stream`` planner run (SSE)     per-user: 10 per minute (one run to the next pause each); and at most
                                                 1 active planner run per user across all of their sessions, so a new
                                                 session id cannot bypass it. The per-session run lock and the 15-minute
                                                 run supervisor (``agentic/session_runs.py``) are unchanged.
  * every API route      authentication        per-IP: after 10 refused (401) requests in a minute, further requests
                                                 from that IP get 429 before any token is verified.
  * every request        body size             413 above ``GOWELL_MAX_BODY_BYTES`` (default 1 MiB), with or without a
                                                 Content-Length header.

Sign-in, sign-up and password reset are Firebase Authentication client calls, not routes of this API; Firebase applies
its own abuse limits to them. Profile photos are uploaded by the browser to Firebase Storage, not to this API.

Identity for per-user limits is the verified token's uid (``current_identity``), never a client-supplied id. The client
IP is the socket peer; ``X-Forwarded-For`` is used only when the peer is listed in ``GOWELL_TRUSTED_PROXIES``, and then
the right-most address that is not itself a trusted proxy is taken.

Rejections are 429 with ``Retry-After`` (whole seconds) and a plain message. A rejected planner request starts no run,
takes no session lock and writes no checkpoint.

Boundaries: counters are process-local and in memory. They reset on restart and are not shared between workers or
hosts, so this is not a control for a horizontally scaled deployment (that would need a shared store such as Redis;
not added). Configuration (all optional): ``GOWELL_RATE_LIMIT`` (``off`` disables the per-user and per-IP limits; the
body-size limit always applies), ``GOWELL_RATE_SESSIONS`` / ``GOWELL_RATE_CHAT`` / ``GOWELL_RATE_AUTH_FAILURES`` /
``GOWELL_RATE_IP`` as ``<count>/<seconds>``, ``GOWELL_MAX_ACTIVE_RUNS_PER_USER``, ``GOWELL_MAX_BODY_BYTES``,
``GOWELL_TRUSTED_PROXIES`` (comma-separated IPs).
"""
from __future__ import annotations

import ipaddress
import json
import math
import os
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from typing import Callable, Deque, Dict, Iterable, Optional, Tuple

from fastapi import Depends, HTTPException, Request

from ai_service.src.auth import VerifiedIdentity, current_identity

RATE_LIMITED_MESSAGE = "Too many requests. Please wait a moment and try again."
ACTIVE_RUN_MESSAGE = "You already have a plan being prepared. Wait for it to pause or finish, then try again."
TOO_LARGE_MESSAGE = "The request is too large."

DEFAULTS = {
    "GOWELL_RATE_SESSIONS": (3, 60),
    "GOWELL_RATE_CHAT": (10, 60),
    "GOWELL_RATE_AUTH_FAILURES": (10, 60),
    "GOWELL_RATE_IP": (120, 60),
}
DEFAULT_MAX_ACTIVE_RUNS = 1
DEFAULT_MAX_BODY_BYTES = 1024 * 1024
MAX_TRACKED_KEYS = 10_000           # bounded memory: least-recently-used keys are dropped beyond this


class RateLimitConfigError(ValueError):
    pass


def _rate(name: str) -> Tuple[int, float]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return DEFAULTS[name]
    try:
        count, seconds = raw.split("/")
        out = int(count), float(seconds)
    except ValueError:
        raise RateLimitConfigError(f"{name} must be <count>/<seconds>") from None
    if out[0] < 1 or out[1] <= 0:
        raise RateLimitConfigError(f"{name} must be positive")
    return out


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        raise RateLimitConfigError(f"{name} must be an integer") from None
    if value < 1:
        raise RateLimitConfigError(f"{name} must be positive")
    return value


@dataclass(frozen=True)
class RatePolicy:
    enabled: bool
    sessions: Tuple[int, float]
    chat: Tuple[int, float]
    auth_failures: Tuple[int, float]
    ip: Tuple[int, float]
    max_active_runs: int
    max_body_bytes: int
    trusted_proxies: frozenset

    @classmethod
    def from_env(cls) -> "RatePolicy":
        proxies = frozenset(p.strip() for p in os.environ.get("GOWELL_TRUSTED_PROXIES", "").split(",") if p.strip())
        for p in proxies:
            try:
                ipaddress.ip_address(p)
            except ValueError:
                raise RateLimitConfigError("GOWELL_TRUSTED_PROXIES must list IP addresses") from None
        return cls(enabled=os.environ.get("GOWELL_RATE_LIMIT", "on").strip().lower() not in ("off", "0", "false"),
                   sessions=_rate("GOWELL_RATE_SESSIONS"), chat=_rate("GOWELL_RATE_CHAT"),
                   auth_failures=_rate("GOWELL_RATE_AUTH_FAILURES"), ip=_rate("GOWELL_RATE_IP"),
                   max_active_runs=_int("GOWELL_MAX_ACTIVE_RUNS_PER_USER", DEFAULT_MAX_ACTIVE_RUNS),
                   max_body_bytes=_int("GOWELL_MAX_BODY_BYTES", DEFAULT_MAX_BODY_BYTES), trusted_proxies=proxies)

    def describe(self) -> dict:
        """For reports: limits only, nothing about callers."""
        return {"enabled": self.enabled, "sessions_per_user": self.sessions, "chat_per_user": self.chat,
                "auth_failures_per_ip": self.auth_failures, "requests_per_ip": self.ip,
                "max_active_runs_per_user": self.max_active_runs, "max_body_bytes": self.max_body_bytes,
                "trusted_proxies": len(self.trusted_proxies), "scope": "process-local, in memory, single worker"}


class SlidingWindow:
    """Sliding-window counter per key; thread-safe; bounded number of keys. ``clock`` is injectable for tests."""

    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic,
                 max_keys: int = MAX_TRACKED_KEYS) -> None:
        self.limit, self.window, self._clock, self._max_keys = limit, window, clock, max_keys
        self._hits: "OrderedDict[str, Deque[float]]" = OrderedDict()
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> Deque[float]:
        hits = self._hits.get(key)
        if hits is None:
            hits = self._hits[key] = deque()
            while len(self._hits) > self._max_keys:
                self._hits.popitem(last=False)
        else:
            self._hits.move_to_end(key)
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        return hits

    def retry_after(self, key: str) -> int:
        """0 when another hit is allowed now; else whole seconds until it is."""
        with self._lock:
            now = self._clock()
            hits = self._prune(key, now)
            if len(hits) < self.limit:
                return 0
            return max(1, math.ceil(self.window - (now - hits[0])))

    def hit(self, key: str) -> int:
        """Record a hit if allowed and return 0; else return Retry-After seconds and record nothing."""
        with self._lock:
            now = self._clock()
            hits = self._prune(key, now)
            if len(hits) >= self.limit:
                return max(1, math.ceil(self.window - (now - hits[0])))
            hits.append(now)
            return 0

    def record(self, key: str) -> None:
        with self._lock:
            self._prune(key, self._clock()).append(self._clock())


class Limiter:
    """All counters of one application instance (``app.state.rate_limiter``)."""

    def __init__(self, policy: RatePolicy, clock: Callable[[], float] = time.monotonic) -> None:
        self.policy = policy
        self.sessions = SlidingWindow(*policy.sessions, clock=clock)
        self.chat = SlidingWindow(*policy.chat, clock=clock)
        self.auth_failures = SlidingWindow(*policy.auth_failures, clock=clock)
        self.ip = SlidingWindow(*policy.ip, clock=clock)
        self._threads: Dict[str, set] = {}
        self._active_lock = threading.Lock()

    # ----------------------------------------------------------- concurrent planner runs (per verified uid)
    def try_start_run(self, uid: str, thread_id: str, runs) -> bool:
        """True (and the thread is remembered for ``uid``) when the user has fewer than the allowed active runs.

        Active = a run the run manager still holds for one of the user's threads and that is not RECOVERY_REQUIRED
        (a run the supervisor could not stop keeps its own session locked, but does not lock the user out of their
        other sessions). Computed from the run manager each time, so nothing has to be released.
        """
        with self._active_lock:
            threads = self._threads.setdefault(uid, set())
            threads.intersection_update({t for t in threads if runs.holds(t)})
            active = sum(1 for t in threads if not runs.recovery_required(t))
            if self.policy.enabled and active >= self.policy.max_active_runs:
                return False
            threads.add(thread_id)
            return True

    def active_runs(self, uid: str, runs) -> int:
        with self._active_lock:
            return sum(1 for t in self._threads.get(uid, ()) if runs.holds(t) and not runs.recovery_required(t))


def client_ip(peer: Optional[str], forwarded_for: Iterable[str], trusted: frozenset) -> str:
    """The socket peer, or, behind a trusted proxy, the right-most X-Forwarded-For address that is not trusted."""
    peer = peer or "unknown"
    if peer not in trusted:
        return peer
    chain = [p.strip() for value in forwarded_for for p in value.split(",") if p.strip()]
    for candidate in reversed(chain):
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            return peer                                  # malformed header: do not trust any of it
        if candidate not in trusted:
            return candidate
    return peer


def too_many(retry_after: int, message: str = RATE_LIMITED_MESSAGE) -> HTTPException:
    return HTTPException(status_code=429, detail=message, headers={"Retry-After": str(int(retry_after))})


def _limiter(request: Request) -> Optional[Limiter]:
    return getattr(request.app.state, "rate_limiter", None)


def per_user(bucket: str):
    """Route dependency: the verified caller, counted against ``bucket`` ("sessions" or "chat")."""

    async def dependency(request: Request, identity: VerifiedIdentity = Depends(current_identity)) -> VerifiedIdentity:
        limiter = _limiter(request)
        if limiter is not None and limiter.policy.enabled:
            wait = getattr(limiter, bucket).hit(identity.uid)
            if wait:
                raise too_many(wait)
        return identity

    dependency.__name__ = f"rate_limited_{bucket}"
    return dependency


class RequestLimitMiddleware:
    """Pure ASGI: body-size limit on every request; per-IP ceiling and auth-failure limit on every non-public route."""

    def __init__(self, app, public_paths: Iterable[str] = ("/health",)) -> None:
        self.app = app
        self.public_paths = frozenset(public_paths)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limiter: Optional[Limiter] = getattr(scope.get("app").state, "rate_limiter", None) if scope.get("app") else None
        policy = limiter.policy if limiter is not None else RatePolicy.from_env()
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}

        length = headers.get("content-length")
        if length is not None:
            try:
                if int(length) > policy.max_body_bytes:
                    return await _reply(send, 413, TOO_LARGE_MESSAGE)
            except ValueError:
                return await _reply(send, 400, "Invalid Content-Length.")

        ip_key = None
        if limiter is not None and policy.enabled:
            forwarded = [v.decode("latin-1") for k, v in scope.get("headers", []) if k.lower() == b"x-forwarded-for"]
            ip_key = client_ip((scope.get("client") or (None,))[0], forwarded, policy.trusted_proxies)
            wait = limiter.ip.hit(ip_key)
            if not wait and scope.get("path") not in self.public_paths:
                wait = limiter.auth_failures.retry_after(ip_key)
            if wait:
                return await _reply(send, 429, RATE_LIMITED_MESSAGE, retry_after=wait)

        received = 0
        too_large = False

        async def limited_receive():
            nonlocal received, too_large
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > policy.max_body_bytes:
                    too_large = True
                    raise _BodyTooLarge()
            return message

        started = False
        replaced = False

        async def watching_send(message):
            nonlocal started, replaced
            if replaced:
                return                                   # the application's own answer to an oversized body is dropped
            if message["type"] == "http.response.start":
                started = True
                if too_large:                            # the framework turned our refusal into its own 400
                    replaced = True
                    return await _reply(send, 413, TOO_LARGE_MESSAGE)
                if message["status"] == 401 and ip_key is not None:
                    limiter.auth_failures.record(ip_key)
            await send(message)

        try:
            await self.app(scope, limited_receive, watching_send)
        except _BodyTooLarge:
            if not started:
                await _reply(send, 413, TOO_LARGE_MESSAGE)
        except Exception:
            if too_large and not started:
                await _reply(send, 413, TOO_LARGE_MESSAGE)
            else:
                raise


class _BodyTooLarge(Exception):
    pass


async def _reply(send, status: int, message: str, retry_after: Optional[int] = None) -> None:
    body = json.dumps({"detail": message}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    if retry_after is not None:
        headers.append((b"retry-after", str(int(retry_after)).encode()))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def check_user_rate(app, bucket: str, uid: str) -> None:
    """Count one hit for a verified uid in ``bucket``; 429 with Retry-After when over the limit."""
    limiter: Optional[Limiter] = getattr(app.state, "rate_limiter", None)
    if limiter is not None and limiter.policy.enabled:
        wait = getattr(limiter, bucket).hit(uid)
        if wait:
            raise too_many(wait)
