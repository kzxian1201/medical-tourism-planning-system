# ai_service/test/agentic/test_auth_verifier.py
"""Wave 1: token verification (AT-02 to AT-06, AT-21, AT-22 runtime part, AT-32 part)."""
import asyncio
import json
import logging
import time
import traceback

import pytest
import requests

from ai_service.src.auth import firebase_verifier
from ai_service.src.auth.firebase_verifier import MAX_TOKEN_CHARS, FirebaseTokenVerifier
from ai_service.src.auth.identity import InvalidToken, VerifiedIdentity, VerifierUnavailable
from ai_service.src.auth.settings import AuthSettings
from auth_support import (
    DROP,
    ISSUER,
    PROJECT,
    SENTINEL,
    CertificateEndpoint,
    claims,
    es256_token,
    hmac_token,
    key_pair,
    segment,
    signed_parts,
    token,
    unsigned,
)

NOW = int(time.time())


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.delenv("FIREBASE_AUTH_EMULATOR_HOST", raising=False)
    return CertificateEndpoint().install(monkeypatch)


@pytest.fixture
def verifier(endpoint):
    made = FirebaseTokenVerifier(AuthSettings(project_id=PROJECT, environment="dev"))
    yield made
    made.close()


def verify(verifier, value):
    return asyncio.run(verifier.verify(value))


def test_valid_token_gives_only_the_verified_identity(verifier):
    got = verify(verifier, token("uid-A", iat=NOW - 20, auth_time=NOW - 30, exp=NOW + 900,
                                 email="a@example.test", admin=True))
    assert type(got) is VerifiedIdentity
    assert (got.uid, got.issued_at, got.auth_time, got.expires_at) == ("uid-A", NOW - 20, NOW - 30, NOW + 900)
    assert not hasattr(got, "email") and not hasattr(got, "admin")
    with pytest.raises(Exception):
        got.uid = "uid-B"
    assert "uid-A" not in repr(got) and "uid-A" not in f"{got}"


# --- AT-02 -----------------------------------------------------------------

BAD_FORM = {
    "empty": "",
    "text": "not-a-token",
    "two parts": "a.b",
    "four parts": "a.b.c.d",
    "bad base64": "!!.!!.!!",
    "not text": None,
    "bytes": b"abc",
    "too long": "a" * (MAX_TOKEN_CHARS + 1),
    "non-ascii": "é.é.é",
}


@pytest.mark.parametrize("name", BAD_FORM)
def test_at02_malformed(verifier, name):
    with pytest.raises(InvalidToken):
        verify(verifier, BAD_FORM[name])


SIGNATURE = {
    "other key": lambda: token(key="attacker"),
    "unknown kid": lambda: token(kid="kid-unknown"),
    "no kid": lambda: signed_parts({"alg": "RS256"}, claims()),
    "empty kid": lambda: token(kid=""),
    "alg none": lambda: unsigned("none"),
    "alg None with kid": lambda: f"{segment({'alg': 'none', 'kid': 'kid-1'})}.{segment(claims())}.",
    "HS256 with the public certificate": hmac_token,
    "ES256": es256_token,
    "no alg": lambda: signed_parts({"kid": "kid-1"}, claims()),
    "stripped signature": lambda: token().rsplit(".", 1)[0] + ".",
    "payload swapped": lambda: ".".join([token().split(".")[0], segment(claims("uid-B")), token().split(".")[2]]),
}


@pytest.mark.parametrize("name", SIGNATURE)
def test_at02_signature(verifier, name):
    with pytest.raises(InvalidToken):
        verify(verifier, SIGNATURE[name]())


# --- AT-03, AT-04, AT-05 ---------------------------------------------------

BAD_CLAIMS = {
    "expired": dict(exp=NOW - 3600),
    "no exp": dict(exp=DROP),
    "no iat": dict(iat=DROP),
    "wrong aud": dict(aud="other-project"),
    "no aud": dict(aud=DROP),
    "aud list": dict(aud=[PROJECT]),
    "custom token aud": dict(aud="https://identitytoolkit.googleapis.com/google.identity."
                                 "identitytoolkit.v1.IdentityToolkit"),
    "wrong iss": dict(iss="https://securetoken.google.com/other-project"),
    "session cookie iss": dict(iss=f"https://session.firebase.google.com/{PROJECT}"),
    "iss without scheme": dict(iss=ISSUER.removeprefix("https://")),
    "no iss": dict(iss=DROP),
    "no sub": dict(sub=DROP),
    "empty sub": dict(sub=""),
    "blank sub": dict(sub=" "),
    "padded sub": dict(sub="uid-A "),
    "number sub": dict(sub=7),
    "list sub": dict(sub=["uid-A"]),
    "long sub": dict(sub="u" * 129),
    "future auth_time": dict(auth_time=NOW + 3600),
    "no auth_time": dict(auth_time=DROP),
    "text auth_time": dict(auth_time="soon"),
    "bool auth_time": dict(auth_time=True),
    "null auth_time": dict(auth_time=None),
    "future iat": dict(iat=NOW + 3600),
    "text iat": dict(iat="x"),
    "text exp": dict(exp="x"),
    "numeric text exp": dict(exp=str(NOW + 600)),
    "null exp": dict(exp=None),
    "list exp": dict(exp=[NOW + 600]),
    "NaN exp": dict(exp=float("nan")),
    "infinite exp": dict(exp=float("inf")),
    "float exp": dict(exp=NOW + 600.5),
    "negative iat": dict(iat=-1),
}


@pytest.mark.parametrize("name", BAD_CLAIMS)
def test_at03_to_at05_claims(verifier, name):
    with pytest.raises(InvalidToken):
        verify(verifier, token(**BAD_CLAIMS[name]))


@pytest.mark.parametrize("payload", [b"[]", b'"text"', b"7", b"null", b"{", b"\xff\xfe", b""])
def test_at05_payload_that_is_not_an_object(verifier, payload):
    with pytest.raises(InvalidToken):
        verify(verifier, signed_parts({"alg": "RS256", "kid": "kid-1"}, payload))


@pytest.mark.parametrize("header", [b"[]", b'"text"', b"null", b"{"])
def test_at05_header_that_is_not_an_object(verifier, header):
    with pytest.raises(InvalidToken):
        verify(verifier, f"{segment(header)}.{segment(claims())}.AAAA")


def test_small_clock_skew_is_accepted_and_no_more(verifier):
    assert verify(verifier, token(iat=int(time.time()) + 2, auth_time=int(time.time()) + 2)).uid == "uid-A"
    with pytest.raises(InvalidToken):
        verify(verifier, token(iat=int(time.time()) + 60))


def test_unexpected_sdk_error_denies(verifier, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("unexpected")
    monkeypatch.setattr(firebase_verifier.firebase_auth, "verify_id_token", boom)
    with pytest.raises(InvalidToken):
        verify(verifier, token())


@pytest.mark.parametrize("result", [None, [], "uid-A", {}, {"uid": "uid-A"}, {"sub": "uid-A"}])
def test_sdk_result_is_not_trusted_blindly(verifier, monkeypatch, result):
    monkeypatch.setattr(firebase_verifier.firebase_auth, "verify_id_token", lambda *a, **k: result)
    with pytest.raises(InvalidToken):
        verify(verifier, token())


# --- AT-06: the documented window ------------------------------------------

def test_at06_revocation_is_not_checked_and_this_is_documented(verifier, monkeypatch):
    seen = {}
    real = firebase_verifier.firebase_auth.verify_id_token

    def spy(*a, **k):
        seen.update(k)
        return real(*a, **k)
    monkeypatch.setattr(firebase_verifier.firebase_auth, "verify_id_token", spy)
    assert verify(verifier, token()).uid == "uid-A"      # nobody asked whether uid-A was disabled
    assert seen["check_revoked"] is False
    assert "Revocation is not checked" in firebase_verifier.__doc__


# --- AT-21: certificates ----------------------------------------------------

OUTAGE = {
    "connection error": dict(error=requests.ConnectionError("down")),
    "timeout": dict(error=requests.Timeout("slow")),
    "tls error": dict(error=requests.exceptions.SSLError("tls")),
    "status 500": dict(status=500),
    "status 404": dict(status=404),
    "not json": dict(body=b"<html>"),
    "not text": dict(body=b"\xff\xfe"),
    "empty body": dict(body=b""),
}


@pytest.mark.parametrize("name", OUTAGE)
def test_at21_no_usable_certificates_is_unavailable(verifier, endpoint, name):
    vars(endpoint).update(OUTAGE[name])
    with pytest.raises(VerifierUnavailable):
        verify(verifier, token())


@pytest.mark.parametrize("body", [b"[]", b"null", b"{}", b'"text"', b"7", json.dumps({"kid-1": "not a certificate"}).encode(),
                                  json.dumps({"kid-1": None}).encode(), b'{"keys": []}', b'{"keys": null}'])
def test_at21_wrong_certificate_content_never_verifies(verifier, endpoint, body):
    endpoint.body = body
    with pytest.raises((InvalidToken, VerifierUnavailable)):
        verify(verifier, token())


def test_at21_cached_certificates_survive_an_outage(verifier, endpoint):
    assert verify(verifier, token()).uid == "uid-A"
    endpoint.error = requests.ConnectionError("down")
    assert verify(verifier, token("uid-B")).uid == "uid-B"
    assert len(endpoint.calls) == 1
    with pytest.raises(InvalidToken):
        verify(verifier, token(key="attacker"))


def test_at21_uncacheable_certificates_do_not_survive_an_outage(verifier, endpoint):
    endpoint.cache_control = "no-store"
    assert verify(verifier, token()).uid == "uid-A"
    endpoint.error = requests.ConnectionError("down")
    with pytest.raises(VerifierUnavailable):
        verify(verifier, token())


def test_k1_sends_no_credential_and_uses_the_short_timeout(verifier, endpoint):
    verify(verifier, token())
    (call,) = endpoint.calls
    assert call["timeout"] == 5 and call["verify"] is True
    assert not call["headers"] & {"authorization", "x-goog-user-project", "cookie"}


def test_certificate_fetch_does_not_block_the_event_loop(verifier, monkeypatch):
    real = firebase_verifier.firebase_auth.verify_id_token

    def slow(*a, **k):
        time.sleep(0.4)
        return real(*a, **k)
    monkeypatch.setattr(firebase_verifier.firebase_auth, "verify_id_token", slow)

    async def scenario():
        task = asyncio.create_task(verifier.verify(token()))
        ticks = 0
        while not task.done():
            await asyncio.sleep(0.02)
            ticks += 1
        return ticks, (await task).uid
    ticks, uid = asyncio.run(scenario())
    assert uid == "uid-A" and ticks >= 5


# --- AT-22: emulator variable ------------------------------------------------

def test_at22_emulator_variable_set_after_start_is_refused(verifier, monkeypatch):
    assert verify(verifier, token()).uid == "uid-A"
    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", "127.0.0.1:9099")
    for value in (unsigned(), token()):
        with pytest.raises(VerifierUnavailable):
            verify(verifier, value)


def test_at22_emulator_variable_appearing_during_verification_is_refused(verifier, monkeypatch):
    real = firebase_verifier.firebase_auth.verify_id_token

    def switched(*a, **k):
        monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", "127.0.0.1:9099")
        return real(*a, **k)
    monkeypatch.setattr(firebase_verifier.firebase_auth, "verify_id_token", switched)
    with pytest.raises(VerifierUnavailable):
        verify(verifier, unsigned())


def test_at22_control_the_sdk_alone_accepts_the_unsigned_token(verifier, monkeypatch):
    """Shows the refusals above matter: without them this forged token passes."""
    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", "127.0.0.1:9099")
    assert firebase_verifier.firebase_auth.verify_id_token(unsigned(uid="forged"), app=verifier._app)["uid"] == "forged"


# --- Leakage ------------------------------------------------------------------

@pytest.mark.parametrize("make", [
    lambda: SENTINEL, lambda: f"{SENTINEL}.{SENTINEL}.{SENTINEL}",
    lambda: token(sub=SENTINEL, exp=NOW - 3600), lambda: token(sub=SENTINEL, aud=SENTINEL),
    lambda: token(sub=SENTINEL, iat="x"),
])
def test_rejection_leaks_nothing(verifier, caplog, make):
    caplog.set_level(logging.DEBUG)
    value = make()
    with pytest.raises(InvalidToken) as caught:
        verify(verifier, value)
    shown = "".join(traceback.format_exception(caught.value)) + repr(caught.value) + caplog.text
    assert SENTINEL not in shown and value not in shown
    assert caught.value.__cause__ is None and caught.value.__context__ is None


def test_outage_leaks_nothing(verifier, endpoint, caplog):
    caplog.set_level(logging.DEBUG)
    endpoint.error = requests.ConnectionError(SENTINEL)
    value = token()
    with pytest.raises(VerifierUnavailable) as caught:
        verify(verifier, value)
    assert value not in caplog.text and SENTINEL not in caplog.text
    assert caught.value.__cause__ is None and caught.value.__context__ is None


def test_certificate_pair_is_synthetic():
    assert "PRIVATE KEY" in key_pair("current")[0] and key_pair("current") != key_pair("attacker")
