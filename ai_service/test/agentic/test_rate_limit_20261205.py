"""Rate limits and request-resource limits (2026-12-05, ai_service/src/rate_limit.py). No network.

The planner-run concurrency limit through the real application is in
test_disconnect_integrity.py::test_one_active_run_per_user_across_sessions_by_default.
"""
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from ai_service import main
from ai_service.src import rate_limit as rl
from ai_service.src.auth import VerifiedIdentity
from ai_service.src.auth.identity import InvalidToken


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Verifier:
    async def verify(self, token):
        if not token.startswith("uid-"):
            raise InvalidToken()
        return VerifiedIdentity(uid=token, auth_time=1, issued_at=1, expires_at=2)


@pytest.fixture
def clean_env(monkeypatch):
    for name in ("GOWELL_RATE_LIMIT", "GOWELL_RATE_SESSIONS", "GOWELL_RATE_CHAT", "GOWELL_RATE_AUTH_FAILURES",
                 "GOWELL_RATE_IP", "GOWELL_MAX_ACTIVE_RUNS_PER_USER", "GOWELL_MAX_BODY_BYTES",
                 "GOWELL_TRUSTED_PROXIES"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def make_app(clock, **env):
    app = FastAPI()
    app.add_middleware(rl.RequestLimitMiddleware, public_paths=("/health",))
    app.state.token_verifier = Verifier()
    app.state.rate_limiter = rl.Limiter(rl.RatePolicy.from_env(), clock=clock)

    @app.get("/health")
    async def health():
        return {"ok": True}

    @app.post("/sessions")
    async def sessions(identity=Depends(rl.per_user("sessions"))):
        return {"uid": identity.uid}

    @app.post("/echo")
    async def echo(body: dict, identity=Depends(rl.per_user("chat"))):
        return {"n": len(body)}
    return app


def auth(uid):
    return {"Authorization": f"Bearer {uid}"}


# --------------------------------------------------------------------------- sliding window

def test_below_at_and_above_the_limit_with_retry_after():
    clock = Clock()
    w = rl.SlidingWindow(3, 60, clock=clock)
    assert [w.hit("u") for _ in range(3)] == [0, 0, 0]      # below and at the limit
    assert w.hit("u") == 60                                 # above: Retry-After, nothing recorded
    clock.now += 59.2
    assert w.hit("u") == 1
    clock.now += 0.8
    assert w.hit("u") == 0                                  # the oldest hit left the window


def test_keys_are_separate_and_memory_is_bounded():
    w = rl.SlidingWindow(1, 60, clock=Clock(), max_keys=3)
    assert w.hit("a") == 0 and w.hit("b") == 0 and w.hit("a") > 0
    for k in "cdef":
        w.hit(k)
    assert len(w._hits) == 3


def test_a_restart_resets_the_counters(clean_env):
    clock = Clock()
    first = rl.Limiter(rl.RatePolicy.from_env(), clock=clock)
    for _ in range(3):
        first.sessions.hit("u")
    assert first.sessions.hit("u") > 0
    assert rl.Limiter(rl.RatePolicy.from_env(), clock=clock).sessions.hit("u") == 0   # process-local by design


# --------------------------------------------------------------------------- per-user, per-IP, HTTP behaviour

def test_per_user_limit_returns_429_with_retry_after_and_users_are_separate(clean_env):
    client = TestClient(make_app(Clock()))
    assert [client.post("/sessions", headers=auth("uid-A")).status_code for _ in range(3)] == [200] * 3
    over = client.post("/sessions", headers=auth("uid-A"))
    assert over.status_code == 429 and over.headers["Retry-After"] == "60"
    assert over.json() == {"detail": rl.RATE_LIMITED_MESSAGE}
    assert client.post("/sessions", headers=auth("uid-B")).status_code == 200


def test_the_limit_key_is_the_verified_uid_not_a_client_supplied_id(clean_env):
    client = TestClient(make_app(Clock()))
    for i in range(3):
        client.post("/sessions?user_id=x%d" % i, headers={**auth("uid-A"), "X-User-Id": f"other-{i}"})
    assert client.post("/sessions", headers={**auth("uid-A"), "X-User-Id": "fresh"}).status_code == 429


def test_unauthenticated_requests_are_limited_per_ip_before_token_verification(clean_env):
    clean_env.setenv("GOWELL_RATE_AUTH_FAILURES", "3/60")
    clock = Clock()
    client = TestClient(make_app(clock))
    assert [client.post("/sessions", headers=auth("bad")).status_code for _ in range(3)] == [401] * 3
    blocked = client.post("/sessions", headers=auth("uid-A"))             # even a valid token from that IP
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) >= 1
    assert client.get("/health").status_code == 200                       # the public route is not locked
    clock.now += 61
    assert client.post("/sessions", headers=auth("uid-A")).status_code == 200


def test_per_ip_ceiling_covers_every_route(clean_env):
    clean_env.setenv("GOWELL_RATE_IP", "2/60")
    client = TestClient(make_app(Clock()))
    assert [client.get("/health").status_code for _ in range(3)] == [200, 200, 429]


@pytest.mark.parametrize("peer_trusted, xff, expected", [
    (False, ["203.0.113.9"], "testclient"),                   # untrusted peer: a spoofed header is ignored
    (True, ["203.0.113.9"], "203.0.113.9"),
    (True, ["198.51.100.1, 203.0.113.9, 10.0.0.2"], "203.0.113.9"),   # right-most untrusted hop
    (True, ["not-an-ip"], "10.0.0.2"),                       # malformed: trust none of it
])
def test_client_ip_behind_trusted_proxies(peer_trusted, xff, expected):
    peer = "10.0.0.2" if peer_trusted else "testclient"
    assert rl.client_ip(peer, xff, frozenset({"10.0.0.2"})) == expected


def test_spoofed_forwarded_for_cannot_reset_the_ip_limit(clean_env):
    clean_env.setenv("GOWELL_RATE_IP", "2/60")
    client = TestClient(make_app(Clock()))
    codes = [client.get("/health", headers={"X-Forwarded-For": f"198.51.100.{i}"}).status_code for i in range(3)]
    assert codes == [200, 200, 429]


def test_request_body_limit_with_and_without_content_length(clean_env):
    clean_env.setenv("GOWELL_MAX_BODY_BYTES", "64")
    client = TestClient(make_app(Clock()))
    assert client.post("/echo", headers=auth("uid-A"), json={"a": "x"}).status_code == 200
    assert client.post("/echo", headers=auth("uid-A"), json={"a": "x" * 100}).status_code == 413

    def chunks():
        yield b'{"a": "'
        yield b"x" * 100
        yield b'"}'
    streamed = client.post("/echo", headers={**auth("uid-A"), "Content-Type": "application/json"}, content=chunks())
    assert streamed.status_code == 413


def test_switching_limits_off_keeps_the_body_limit(clean_env):
    clean_env.setenv("GOWELL_RATE_LIMIT", "off")
    clean_env.setenv("GOWELL_MAX_BODY_BYTES", "64")
    client = TestClient(make_app(Clock()))
    assert all(client.post("/sessions", headers=auth("uid-A")).status_code == 200 for _ in range(10))
    assert client.post("/echo", headers=auth("uid-A"), json={"a": "x" * 100}).status_code == 413


@pytest.mark.parametrize("name, value", [("GOWELL_RATE_CHAT", "ten"), ("GOWELL_RATE_CHAT", "0/60"),
                                         ("GOWELL_MAX_BODY_BYTES", "-1"), ("GOWELL_TRUSTED_PROXIES", "proxy.local"),
                                         ("GOWELL_MAX_ACTIVE_RUNS_PER_USER", "x")])
def test_malformed_configuration_is_an_error(clean_env, name, value):
    clean_env.setenv(name, value)
    with pytest.raises(rl.RateLimitConfigError):
        rl.RatePolicy.from_env()


def test_defaults_match_the_documented_policy(clean_env):
    p = rl.RatePolicy.from_env()
    assert (p.sessions, p.chat, p.auth_failures, p.ip) == ((3, 60), (10, 60), (10, 60), (120, 60))
    assert p.max_active_runs == 1 and p.max_body_bytes == 1024 * 1024 and p.enabled


# --------------------------------------------------------------------------- application wiring

def test_the_application_routes_use_the_limits():
    routes = {r.path: r for r in main.app.routes if hasattr(r, "dependant")}
    names = {d.call.__name__ for d in routes["/sessions"].dependant.dependencies}
    assert "rate_limited_sessions" in names
    assert any(m.cls is rl.RequestLimitMiddleware for m in main.app.user_middleware)
    text = open(main.__file__, encoding="utf-8").read()
    assert 'check_user_rate(app, "chat", identity.uid)' in text and "try_start_run" in text


@pytest.mark.parametrize("value, ok", [("", True), ("120", True), ("29", False), ("901", False), ("x", False)])
def test_run_limit_is_configurable_and_bounded(monkeypatch, value, ok):
    monkeypatch.setenv("GOWELL_RUN_LIMIT_SECONDS", value)
    if ok:
        assert 30 <= main._run_limit_seconds() <= 900
    else:
        with pytest.raises(ValueError):
            main._run_limit_seconds()
