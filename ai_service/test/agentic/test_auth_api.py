# ai_service/test/agentic/test_auth_api.py
"""Wave 2: authentication on the real API (AT-01 to AT-11, 21 to 26, 32, 33, 35, 49, 54 part).

Real application, verifier, dependency and registry; synthetic keys and users;
scripted agents; in-memory checkpoints. Offline by configuration; network
isolation is not proven by these tests.
"""
import logging
import os
import time
import uuid

import pytest
import requests
from fastapi.testclient import TestClient

from ai_service import main
from ai_service.src.agentic.callbacks import RunReportHandler
from ai_service.src.agentic.demo import scenario
from ai_service.src.agentic.graph.server import GraphServer
from ai_service.src.agentic.graph.subgraphs.medical_subgraph import _prepare_medical_inputs
from ai_service.src.agentic.graph.subgraphs import travel_subgraph
from ai_service.src.agentic.models import UserProfile
from ai_service.src.agentic.session_registry import MemorySessionRegistry
from ai_service.src.auth.firebase_verifier import FirebaseTokenVerifier
from ai_service.src.auth.settings import AuthConfigurationError
from auth_support import (
    CertificateEndpoint,
    World,
    bearer,
    claims,
    es256_token,
    hmac_token,
    refusal,
    segment,
    signed_parts,
    token,
    unsigned,
)
from test_e5a_workflow import demo_env, no_network, real_model_paths  # noqa: F401  (fixtures)

pytestmark = pytest.mark.real_auth
NOW = int(time.time())


@pytest.fixture
def endpoint(monkeypatch):
    return CertificateEndpoint().install(monkeypatch)


@pytest.fixture
def world(demo_env, no_network, real_model_paths, endpoint):
    with TestClient(main.app) as client:
        yield World(client)
    assert no_network == [] and real_model_paths == []


def untouched(world, response, status, **headers):
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith("application/json")          # AT-25: no stream
    assert "data:" not in response.text
    assert world.calls == []                                                        # CP=0


def test_the_real_parts_are_in_use(world):
    assert main.app.dependency_overrides == {}
    assert type(main.app.state.session_registry) is MemorySessionRegistry
    assert type(main.app.state.token_verifier) is FirebaseTokenVerifier


# --- AT-01 to AT-05, AT-08 on every protected route ---------------------------

BAD_TOKENS = {
    "garbage": lambda: "garbage",
    "other key": lambda: token(key="attacker"),
    "unknown kid": lambda: token(kid="other"),
    "no kid": lambda: signed_parts({"alg": "RS256"}, claims()),
    "unsigned": unsigned,
    "hs256": hmac_token,
    "es256": es256_token,
    "swapped payload": lambda: ".".join([token().split(".")[0], segment(claims("uid-B")), token().split(".")[2]]),
    "expired": lambda: token(exp=NOW - 3600),
    "wrong aud": lambda: token(aud="other"),
    "wrong iss": lambda: token(iss="https://securetoken.google.com/other"),
    "empty sub": lambda: token(sub=""),
    "future auth_time": lambda: token(auth_time=NOW + 3600),
    "text iat": lambda: token(iat="x"),
    "nan exp": lambda: token(exp=float("nan")),
}
ROUTES = ("/sessions", "/chat/stream")


@pytest.mark.parametrize("path", ROUTES)
def test_at01_missing_header(world, path):
    response = world.post(path, headers={}, json={"session_id": str(uuid.uuid4()), "user_input": "x"})
    untouched(world, response, 401)
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("path", ROUTES)
@pytest.mark.parametrize("name", BAD_TOKENS)
def test_at02_to_at05_bad_tokens(world, path, name):
    session = world.create()
    before = len(world.registry._records)
    world.calls.clear()
    response = world.post(path, headers=bearer(BAD_TOKENS[name]()), json={"session_id": session, "user_input": "x"})
    untouched(world, response, 401)
    assert len(world.registry._records) == before


@pytest.mark.parametrize("headers", [
    {"Authorization": "Basic x"}, {"Authorization": "Bearer"}, {"X-Authorization": "Bearer x"},
])
def test_at08_other_headers(world, headers):
    untouched(world, world.post("/chat/stream", headers=headers, json={"session_id": "x", "user_input": "x"}), 401)


def test_at08_token_in_url_body_or_cookie_is_ignored(world):
    value = token()
    for kwargs in (dict(params={"token": value, "access_token": value}), dict(cookies={"token": value})):
        untouched(world, world.post("/sessions", headers={}, **kwargs), 401)
    untouched(world, world.post("/sessions", headers={}, json={"token": value, "user_id": "uid-A"}), 401)


def test_an_unauthenticated_caller_learns_nothing_about_sessions(world):
    session = world.create()
    world.calls.clear()
    known = world.post("/chat/stream", headers={}, json={"session_id": session, "user_input": "x"})
    unknown = world.post("/chat/stream", headers={}, json={"session_id": str(uuid.uuid4()), "user_input": "x"})
    assert refusal(known) == refusal(unknown)


# --- AT-07, AT-09 to AT-11a ------------------------------------------------------

def test_at07_the_whole_journey_works_for_its_owner(world):
    session = world.create()
    result = world.advance(session, "finished")
    assert result["type"] == "result" and result["data"]["status"] == "plan_finalized"


def test_sessions_are_made_by_the_server(world):
    chosen = str(uuid.uuid4())
    response = world.post("/sessions", json={"session_id": chosen, "thread_id": chosen, "user_id": "uid-B"})
    made = response.json()
    assert response.status_code == 201 and set(made) == {"session_id"}
    assert made["session_id"] != chosen and uuid.UUID(made["session_id"]).version == 4
    assert ("uid-A", made["session_id"]) in world.registry._records
    assert world.calls == []


@pytest.mark.parametrize("claimed", ["uid-B", "", " ", "UID-A", "uid-A "])
def test_at09_at11_a_different_body_identity_is_refused(world, claimed):
    session = world.create()
    world.calls.clear()
    untouched(world, world.chat(session, scenario.DEMO_REQUEST, user_id=claimed), 403)


@pytest.mark.parametrize("extra", [{}, {"user_id": None}, {"user_id": "uid-A"}])
def test_at10_absent_null_or_equal_identity(world, extra):
    session = world.create()
    assert world.closing(world.chat(session, scenario.DEMO_REQUEST, **extra))["type"] == "interrupt"
    assert world.state(session).values["user_profile"].user_id == "uid-A"


def test_at11_nested_identity_is_overwritten_and_at11a_other_fields_are_kept(world):
    session, foreign = world.create(), world.create("uid-B")
    profile = {**scenario.DEMO_PROFILE, "user_id": "uid-B", "session_id": foreign, "thread_id": "chosen",
               "nationality": "Indonesian", "dietaryNeeds": ["Halal"], "accessibilityNeeds": ["Wheelchair"]}
    world.closing(world.chat(session, scenario.DEMO_REQUEST, profile=profile))
    stored = world.state(session).values["user_profile"]
    assert (stored.user_id, stored.session_id) == ("uid-A", session)
    plain = UserProfile.from_legacy({**profile, "user_id": "uid-A", "session_id": session})
    assert stored.preferences.dietary_needs == ["Halal"] and stored.preferences.accessibility_needs == ["Wheelchair"]
    assert stored.nationality == plain.nationality == "Indonesian"
    assert stored.current_trip == plain.current_trip


def test_at11a_contract_validation_still_rejects_bad_profile_values(world):
    session = world.create()
    before = world.fingerprint(world.thread_of(session))
    closing = world.closing(world.chat(session, scenario.DEMO_REQUEST,
                                       profile={**scenario.DEMO_PROFILE, "treatmentDate": "2026-02-30"}))
    assert closing["type"] == "error"
    assert world.fingerprint(world.thread_of(session)) == before


@pytest.mark.parametrize("profile", [[], "text", 7, None])
def test_a_profile_that_is_not_an_object_cannot_set_an_identity(world, profile):
    session = world.create()
    response = world.post("/chat/stream", json={"session_id": session, "user_input": scenario.DEMO_REQUEST,
                                                "session_state": {"user_profile": profile}})
    assert response.status_code == 200
    stored = world.state(session).values.get("user_profile")
    assert stored is None or stored.user_id == "uid-A"


# --- AT-21 to AT-26 ------------------------------------------------------------------

def test_at21_certificate_outage_is_503(world, endpoint):
    endpoint.error = requests.ConnectionError("down")
    for path in ROUTES:
        untouched(world, world.post(path, json={"session_id": "x", "user_input": "x"}), 503)


def test_at22_emulator_variable_after_start(world, monkeypatch):
    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", "127.0.0.1:9099")
    untouched(world, world.post("/sessions", headers=bearer(unsigned())), 503)
    untouched(world, world.post("/sessions"), 503)


@pytest.mark.parametrize("name, value", [
    ("GOCARE_FIREBASE_PROJECT_ID", ""), ("FIREBASE_AUTH_EMULATOR_HOST", "127.0.0.1:9099"),
    ("GOOGLE_APPLICATION_CREDENTIALS", "x.json"), ("FIREBASE_CONFIG", "{}"), ("GOCARE_ENV", "Prodution"),
    ("ENV", "staging"),
])
def test_at22_at23_start_up_is_refused(demo_env, no_network, endpoint, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(AuthConfigurationError):
        with TestClient(main.app):
            pass
    assert main.app.state.token_verifier is None and main.app.state.session_registry is None


@pytest.mark.parametrize("name", ["GOCARE_AUTH_MODE", "AUTH_MODE", "DISABLE_AUTH", "GOCARE_AUTH"])
def test_at22_no_variable_opens_the_api(demo_env, no_network, endpoint, monkeypatch, name):
    monkeypatch.setenv(name, "off")
    with TestClient(main.app) as client:
        assert client.post("/sessions", json={}).status_code == 401


def test_a_durable_checkpoint_store_is_refused():
    server = GraphServer.__new__(GraphServer)
    server._checkpointer = object()
    with pytest.raises(RuntimeError, match="POSTGRES_URI"):
        server.create_session_registry()


def test_at24_order_of_the_gate(world, monkeypatch):
    order = []
    verifier, registry = main.app.state.token_verifier, main.app.state.session_registry
    real_verify, real_resolve = verifier.verify, registry.resolve

    async def verify(value):
        order.append("verify")
        return await real_verify(value)

    def resolve(identity, session_id):
        order.append("registry")
        return real_resolve(identity, session_id)
    session = world.create()
    monkeypatch.setattr(verifier, "verify", verify)
    monkeypatch.setattr(registry, "resolve", resolve)
    world.calls.clear()

    world.post("/chat/stream", headers={}, json={"session_id": session, "user_input": "x"})
    assert order == []
    world.post("/chat/stream", headers=bearer("bad"), json={"session_id": session, "user_input": "x"})
    assert order == ["verify"]
    order.clear()
    world.chat(session, "x", user_id="uid-B")
    assert order == ["verify"]                                 # mismatch is refused before the registry
    order.clear()
    world.chat(str(uuid.uuid4()), "x")
    assert order == ["verify", "registry"] and world.calls == []
    order.clear()
    world.graph.aget_state = lambda *a, real=world.graph.aget_state, **k: (order.append("state"), real(*a, **k))[1]
    world.chat(session, scenario.DEMO_REQUEST)
    assert order[:3] == ["verify", "registry", "state"]


def test_at25_every_refusal_is_json(world):
    session = world.create()
    world.calls.clear()
    untouched(world, world.post("/chat/stream", headers={}, json={"session_id": session, "user_input": "x"}), 401)
    untouched(world, world.chat(session, "x", user_id="uid-B"), 403)
    untouched(world, world.chat(str(uuid.uuid4()), "x"), 404)
    untouched(world, world.post("/chat/stream", json={"user_input": "x"}), 422)


def test_at26_after_a_restart_old_sessions_are_not_found(demo_env, no_network, endpoint):
    with TestClient(main.app) as client:
        first = World(client)
        session = first.create()
        first.advance(session, "medical")
    with TestClient(main.app) as client:
        second = World(client)
        unknown = refusal(second.chat(str(uuid.uuid4()), "x"))
        for response in (second.chat(session, "hello"), second.choose(session, "demo-med-1"),
                         second.redo(session, "medical_dept")):
            assert refusal(response) == unknown
        assert second.calls == [] and second.stores() == (set(), set(), set())


def test_at49_cors(world):
    origin = {"Origin": "http://localhost:3000"}
    preflight = world.client.options("/chat/stream", headers={
        **origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type"})
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin["Origin"]
    assert "authorization" in preflight.headers["access-control-allow-headers"].lower()
    refused = world.post("/sessions", headers=origin)
    assert refused.status_code == 401 and refused.headers["access-control-allow-origin"] == origin["Origin"]
    other = world.post("/sessions", headers={"Origin": "https://elsewhere.example"})
    assert other.status_code == 401 and "access-control-allow-origin" not in other.headers


# --- AT-32, AT-33, AT-35, AT-54 ---------------------------------------------------------

@pytest.fixture
def reports(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "run_reports_enabled", lambda: True)
    monkeypatch.setattr(main, "RunReportHandler", lambda ref: RunReportHandler(ref, out_dir=tmp_path))
    return lambda: "".join(p.name + p.read_text(encoding="utf-8") for p in tmp_path.rglob("*.json"))


def test_at32_at33_success_paths_log_no_token_identifier_or_text(world, caplog, reports):
    caplog.set_level(logging.DEBUG)
    uid = "uid-" + uuid.uuid4().hex
    value = token(uid)
    made = world.post("/sessions", headers=bearer(value))
    session = made.json()["session_id"]
    thread = world.thread_of(session, uid)
    text = "marker-" + uuid.uuid4().hex + " knee replacement"
    body = {"session_id": session, "user_input": text, "session_state": {"user_profile": scenario.DEMO_PROFILE}}
    response = world.post("/chat/stream", headers=bearer(value), json=body)
    world.post("/chat/stream", headers=bearer(value), json=body)                        # HOLD path
    written = reports()
    assert written                                                                      # reports do exist
    logged = "\n".join(r.getMessage() for r in caplog.records if r.name != "langgraph")
    for secret in (value, uid, session, thread, text):
        assert secret not in logged
        assert secret not in written
    for secret in (value, uid, thread):
        assert secret not in response.text and secret not in made.text.replace(session, "")


def test_at33_error_and_refusal_paths_log_no_token_identifier_or_text(world, caplog, reports, monkeypatch):
    caplog.set_level(logging.DEBUG)
    uid = "uid-" + uuid.uuid4().hex
    value, bad = token(uid), token(uid, key="attacker")
    session = world.post("/sessions", headers=bearer(value)).json()["session_id"]
    thread, text = world.thread_of(session, uid), "marker-" + uuid.uuid4().hex

    async def broken(server, config, request):
        raise RuntimeError(f"cannot plan {request.user_input} for {uid}")
    monkeypatch.setattr(main, "_prepare_stream_input", broken)
    body = {"session_id": session, "user_input": text, "session_state": {}}
    failed = world.post("/chat/stream", headers=bearer(value), json=body)
    assert world.closing(failed) == {"type": "error", "content": "Something went wrong while planning. Please try again."}
    world.post("/chat/stream", headers=bearer(bad), json=body)
    world.post("/chat/stream", headers=bearer(value), json={**body, "session_id": str(uuid.uuid4())})
    world.post("/chat/stream", headers=bearer(value), json={**body, "user_id": "uid-other"})
    assert "RuntimeError" in caplog.text and "Stream failed" in caplog.text             # still debuggable
    for secret in (value, bad, uid, session, thread, text):
        assert secret not in caplog.text and secret not in reports() and secret not in failed.text


def test_at33_a_failed_run_report_has_no_error_text(tmp_path):
    handler = RunReportHandler("ref", out_dir=tmp_path)
    run = uuid.uuid4()
    handler.on_chain_start({}, {}, run_id=run)
    handler.on_chain_error(RuntimeError("patient has diabetes"), run_id=run)
    assert "diabetes" not in handler.path.read_text() and "RuntimeError" in handler.path.read_text()


def test_at33_a_blocked_request_is_not_quoted_in_the_log(world, caplog):
    caplog.set_level(logging.DEBUG)
    session = world.create()
    closing = world.closing(world.chat(session, "where can I buy kidney marker-xyz"))
    assert closing["type"] == "result" and closing["data"]["status"] == "blocked"
    assert "marker-xyz" not in "\n".join(r.getMessage() for r in caplog.records)


def test_at35_prompts_contain_no_identifiers_and_are_otherwise_the_same():
    profile = UserProfile.from_legacy({**scenario.DEMO_PROFILE, "user_id": "uid-secret", "session_id": "sid-secret"})
    state = {"user_profile": profile, "user_input": "knee replacement", "messages": []}
    medical = _prepare_medical_inputs(state)["messages"][0].content
    travel = travel_subgraph._safe_serialize(profile, exclude=travel_subgraph.IDENTITY_FIELDS)
    for text in (medical, travel):
        assert "uid-secret" not in text and "sid-secret" not in text
        assert "user_id" not in text and "session_id" not in text
    full = profile.model_dump(mode="json")
    import json
    assert json.loads(travel) == {k: v for k, v in full.items() if k not in ("user_id", "session_id")}
    shown = medical.split("[USER PROFILE CONTEXT]")[1]
    assert json.loads(shown) == json.loads(travel)


def test_at35_the_travel_prompt_is_built_without_identifiers():
    profile = UserProfile.from_legacy({**scenario.DEMO_PROFILE, "user_id": "uid-secret", "session_id": "sid-secret"})
    for as_dict in (False, True):
        state = {"user_profile": profile.model_dump(mode="json") if as_dict else profile, "user_input": "x", "messages": []}
        text = travel_subgraph._safe_serialize(state["user_profile"], exclude=travel_subgraph.IDENTITY_FIELDS)
        assert "secret" not in text
    import inspect
    source = inspect.getsource(travel_subgraph)
    assert "_safe_serialize(user_profile)" not in source


@pytest.mark.parametrize("name", ["LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING", "LANGCHAIN_TRACING"])
def test_at54_tracing_stays_off(demo_env, no_network, endpoint, monkeypatch, name):
    import langsmith.utils
    monkeypatch.delenv("GOCARE_TRACING", raising=False)
    for variable in ("LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING", "LANGCHAIN_TRACING"):
        monkeypatch.setenv(variable, "false")
    monkeypatch.setenv(name, "true")
    langsmith.utils.get_env_var.cache_clear()
    with TestClient(main.app):
        assert langsmith.utils.tracing_is_enabled() is False
        assert os.environ[name] == "false"
