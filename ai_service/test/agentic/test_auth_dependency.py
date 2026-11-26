# ai_service/test/agentic/test_auth_dependency.py
"""Wave 1: the identity dependency on a throwaway app (AT-01, AT-08, AT-21, AT-25 and AT-32 parts).

Not the real application: nothing is wired to live routes in Wave 1.
"""
import logging

import pytest
import requests
from fastapi import Depends, FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from ai_service.src.auth import VerifiedIdentity, current_identity
from ai_service.src.auth.firebase_verifier import FirebaseTokenVerifier
from ai_service.src.auth.identity import InvalidToken, VerifierUnavailable
from ai_service.src.auth.settings import AuthSettings
from auth_support import PROJECT, SENTINEL, CertificateEndpoint, token, unsigned


class Probe:
    """Throwaway app recording whether the endpoint body ever ran."""

    def __init__(self, verifier):
        self.ran = []
        app = FastAPI()
        app.state.token_verifier = verifier

        @app.post("/protected")
        async def protected(identity: VerifiedIdentity = Depends(current_identity)):
            self.ran.append(identity.uid)

            async def body():
                yield f"data: {identity.uid}\n\n"
            return StreamingResponse(body(), media_type="text/event-stream")

        self.client = TestClient(app)

    def post(self, headers=None, **kwargs):
        return self.client.post("/protected", headers=headers, **kwargs)


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.delenv("FIREBASE_AUTH_EMULATOR_HOST", raising=False)
    return CertificateEndpoint().install(monkeypatch)


@pytest.fixture
def probe(endpoint):
    verifier = FirebaseTokenVerifier(AuthSettings(project_id=PROJECT, environment="dev"))
    yield Probe(verifier)
    verifier.close()


def bearer(value):
    return {"Authorization": f"Bearer {value}"}


def assert_refused(response, status, probe):
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/json")
    assert "data:" not in response.text
    assert probe.ran == []


def test_valid_token_reaches_the_endpoint(probe):
    response = probe.post(bearer(token("uid-A")))
    assert response.status_code == 200 and response.text == "data: uid-A\n\n"


def test_at01_missing_header(probe):
    response = probe.post()
    assert_refused(response, 401, probe)
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {"detail": "Sign in again to continue."}


@pytest.mark.parametrize("header", [
    "", "Bearer", "Bearer ", "Basic dXNlcjpwYXNz", "Token {t}", "{t}", "Bearer  {t}", "Bearer {t} extra",
    "Bearer\t{t}", "Bearer {t},Bearer {t}", "BearerX {t}",
])
def test_at08_header_form(probe, header):
    assert_refused(probe.post({"Authorization": header.replace("{t}", token())}), 401, probe)


def test_at08_two_headers(probe):
    value = f"Bearer {token()}"
    assert_refused(probe.post([("Authorization", value), ("Authorization", value)]), 401, probe)


def test_at08_token_elsewhere_is_ignored(probe):
    value = token()
    for kwargs in (dict(params={"access_token": value, "token": value, "Authorization": f"Bearer {value}"}),
                   dict(json={"token": value, "user_id": "uid-A"}), dict(cookies={"token": value, "session": value})):
        assert_refused(probe.post(**kwargs), 401, probe)


def test_scheme_case_is_not_significant(probe):
    assert probe.post({"Authorization": f"bearer {token()}"}).status_code == 200


@pytest.mark.parametrize("make", [lambda: token(key="attacker"), unsigned, lambda: token(aud="x"), lambda: token(exp=1),
                                  lambda: token(iat="x"), lambda: SENTINEL])
def test_rejected_tokens_are_401(probe, make):
    response = probe.post(bearer(make()))
    assert_refused(response, 401, probe)
    assert response.headers["www-authenticate"] == "Bearer"


def test_every_401_is_identical(probe):
    bodies = {probe.post(h).text for h in (None, bearer("x"), bearer(token(key="attacker")), bearer(token(exp=1)))}
    assert len(bodies) == 1


def test_at21_outage_is_503(probe, endpoint):
    endpoint.error = requests.ConnectionError("down")
    assert_refused(probe.post(bearer(token())), 503, probe)


def test_no_verifier_is_503(endpoint):
    probe = Probe(None)
    assert_refused(probe.post(bearer(token())), 503, probe)


class Stub:
    def __init__(self, result):
        self.result = result

    async def verify(self, _token):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.mark.parametrize("result, status", [
    (InvalidToken(), 401), (VerifierUnavailable(), 503), (RuntimeError(SENTINEL), 503),
    (None, 401), ("uid-A", 401), ({"uid": "uid-A"}, 401), (True, 401),
])
def test_verifier_results_fail_closed(result, status):
    probe = Probe(Stub(result))
    response = probe.post(bearer("anything"))
    assert_refused(response, status, probe)
    assert SENTINEL not in response.text


def test_body_identity_changes_nothing(probe):
    response = probe.post(bearer(token("uid-A")), json={"user_id": "uid-B", "uid": "uid-B"})
    assert response.text == "data: uid-A\n\n" and probe.ran == ["uid-A"]


def test_at32_tokens_and_uids_are_not_logged(probe, endpoint, caplog):
    caplog.set_level(logging.DEBUG)
    good, bad = token("uid-secret"), token("uid-secret", key="attacker")
    probe.post(bearer(good))
    bad_response = probe.post(bearer(bad))
    endpoint.error = requests.ConnectionError("down")
    for text in (caplog.text, bad_response.text, str(bad_response.headers)):
        assert good not in text and bad not in text and "uid-secret" not in text
