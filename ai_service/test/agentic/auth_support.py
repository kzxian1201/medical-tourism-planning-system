# ai_service/test/agentic/auth_support.py
"""Synthetic keys, tokens and certificate endpoint for authentication tests.

Test tree only. Keys are generated per process; nothing here is a real token,
user or project. The certificate fetch is replaced at the public `requests`
adapter, so the SDK's own code runs unmodified.
"""
import base64
import datetime
import functools
import io
import json
import time

import requests
import urllib3
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID
from fastapi import Request
from google.auth import crypt, jwt

from ai_service.src.agentic.session_registry import MemorySessionRegistry, SessionHandle
from ai_service.src.auth.identity import VerifiedIdentity

PROJECT = "demo-gowell"
ISSUER = f"https://securetoken.google.com/{PROJECT}"
CERT_HOST = "https://www.googleapis.com/robot/v1/metadata/x509/"
SENTINEL = "SENTINEL-TOKEN-TEXT"


@functools.lru_cache(maxsize=None)
def key_pair(name):
    """(private PEM, certificate PEM), one pair per name per process."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "synthetic")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1)).sign(key, hashes.SHA256()))
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode()
    return private, cert.public_bytes(serialization.Encoding.PEM).decode()


def segment(value):
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


DROP = object()


def claims(uid="uid-A", **overrides):
    now = int(time.time())
    body = {"iss": ISSUER, "aud": PROJECT, "sub": uid, "iat": now - 10, "exp": now + 600, "auth_time": now - 10}
    body.update(overrides)
    return {k: v for k, v in body.items() if v is not DROP}


def token(uid="uid-A", *, key="current", kid="kid-1", **overrides):
    """A correctly signed RS256 token; overrides change claims (DROP removes one)."""
    return jwt.encode(crypt.RSASigner.from_string(key_pair(key)[0], key_id=kid), claims(uid, **overrides)).decode()


def signed_parts(header, payload, key="current"):
    """RS256-signed token with any header and any payload bytes."""
    signing_input = f"{segment(header)}.{segment(payload)}"
    signer = crypt.RSASigner.from_string(key_pair(key)[0])
    return f"{signing_input}.{segment(signer.sign(signing_input.encode()))}"


def unsigned(alg="none", uid="uid-A"):
    return f"{segment({'alg': alg, 'typ': 'JWT'})}.{segment(claims(uid))}."


def hmac_token(uid="uid-A"):
    """HS256, keyed with the public certificate (the classic confusion attack)."""
    import hashlib
    import hmac
    signing_input = f"{segment({'alg': 'HS256', 'kid': 'kid-1'})}.{segment(claims(uid))}"
    digest = hmac.new(key_pair("current")[1].encode(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{segment(digest)}"


def es256_token(uid="uid-A"):
    signing_input = f"{segment({'alg': 'ES256', 'kid': 'kid-1'})}.{segment(claims(uid))}"
    key = ec.generate_private_key(ec.SECP256R1())
    return f"{signing_input}.{segment(key.sign(signing_input.encode(), ec.ECDSA(hashes.SHA256())))}"


class _Body(io.BytesIO):
    """Closes its `fp` when read to the end, like http.client, so caching works."""

    def __init__(self, data):
        super().__init__(data)
        self.fp = self

    def read(self, *args):
        chunk = super().read(*args)
        if self.tell() >= len(self.getbuffer()):
            self.fp = None
        return chunk


class CertificateEndpoint:
    """Stands in for Google's certificate URL."""

    def __init__(self):
        self.status = 200
        self.body = json.dumps({"kid-1": key_pair("current")[1]}).encode()
        self.error = None
        self.cache_control = "public, max-age=3600"
        self.calls = []

    def send(self, adapter, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        self.calls.append({"url": request.url, "timeout": timeout, "headers": {k.lower() for k in request.headers},
                           "verify": verify})
        if not request.url.startswith(CERT_HOST):
            raise AssertionError("unexpected outgoing request")
        if self.error is not None:
            raise self.error
        raw = urllib3.HTTPResponse(
            body=_Body(self.body), status=self.status, preload_content=False, request_method="GET",
            headers={"Cache-Control": self.cache_control, "Content-Type": "application/json",
                     "Date": time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime())})
        return adapter.build_response(request, raw)

    def install(self, monkeypatch):
        endpoint = self
        monkeypatch.setattr(requests.adapters.HTTPAdapter, "send",
                            lambda adapter, request, *a, **k: endpoint.send(adapter, request, *a, **k))
        return self


# ---------------------------------------------------------------------------
# For suites written before authentication (see conftest.existing_suite_identity)
# ---------------------------------------------------------------------------

async def compatibility_identity(request: Request) -> VerifiedIdentity:
    """Stands in for the identity dependency: the uid the old request body names."""
    try:
        named = (await request.json()).get("user_id")
    except (ValueError, AttributeError):
        named = None
    uid = named if isinstance(named, str) and named else "existing-suite-user"
    return VerifiedIdentity(uid=uid, auth_time=1, issued_at=1, expires_at=2)


class CompatibilityRegistry(MemorySessionRegistry):
    """Accepts any session id and uses it as the thread id. Never used by the application."""

    def resolve(self, identity, session_id):
        return SessionHandle(session_id=session_id, thread_id=session_id, reference="existing-suite")


# ---------------------------------------------------------------------------
# The real application with real authentication (Wave 2 and 3 tests)
# ---------------------------------------------------------------------------

def bearer(value):
    return {"Authorization": f"Bearer {value}"}


class World:
    """The started application, two synthetic users, and spies on every checkpoint access."""

    GRAPH = ("aget_state", "aupdate_state", "astream", "astream_events")
    SAVER = ("aget_tuple", "aput", "aput_writes", "adelete_thread", "alist")

    def __init__(self, client):
        self.client = client
        self.app = client.app
        self.server = client.app.state.graph_server
        self.graph = self.server.graph
        self.saver = self.server._checkpointer
        self.registry = client.app.state.session_registry
        self.calls = []                                   # (name, thread id)
        for target, names in ((self.graph, self.GRAPH), (self.saver, self.SAVER)):
            for name in names:
                self._spy(target, name)

    def _spy(self, target, name):
        real = getattr(target, name)

        def spy(*args, **kwargs):
            config = kwargs.get("config") or next(
                (a for a in args if isinstance(a, dict) and "configurable" in a), None)
            self.calls.append((name, (config or {}).get("configurable", {}).get("thread_id")))
            return real(*args, **kwargs)
        setattr(target, name, spy)

    # -- requests ----------------------------------------------------------
    def post(self, path, uid="uid-A", json=None, headers=None, **kwargs):
        headers = bearer(token(uid)) if headers is None else headers
        return self.client.post(path, json={} if json is None else json, headers=headers, **kwargs)

    def create(self, uid="uid-A"):
        response = self.post("/sessions", uid)
        assert response.status_code == 201, response.text
        return response.json()["session_id"]

    def chat(self, session, text, uid="uid-A", profile=None, **extra):
        from ai_service.src.agentic.demo import scenario
        body = {"session_id": session, "user_input": text,
                "session_state": {"user_profile": scenario.DEMO_PROFILE if profile is None else profile}, **extra}
        return self.post("/chat/stream", uid, body)

    def events(self, response):
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/event-stream")
        return [json.loads(line[6:]) for line in response.text.split("\n")
                if line.startswith("data: ") and line != "data: [DONE]"]

    def closing(self, response):
        return self.events(response)[-1]

    def choose(self, session, selected_id, uid="uid-A"):
        return self.chat(session, json.dumps({"type": "select", "selected_id": selected_id}), uid)

    def redo(self, session, target, uid="uid-A"):
        return self.chat(session, json.dumps({"type": "redo", "target_node": target}), uid)

    def advance(self, session, stage, uid="uid-A"):
        """Take a new session to the pause named by stage, or to the finished plan."""
        from ai_service.src.agentic.demo import scenario
        closing = self.closing(self.chat(session, scenario.DEMO_REQUEST, uid))
        for name, pick in (("medical", None), ("travel", "demo-med-1"), ("logistics", "demo-htl-1"),
                           ("finished", "demo-diet-1")):
            if pick is not None:
                closing = self.closing(self.choose(session, pick, uid))
            if name == stage:
                return closing
        raise AssertionError(stage)

    # -- state, read directly from the saver (never through a lookup that allocates) --
    def thread_of(self, session, uid="uid-A"):
        return self.registry._records[(uid, session)].thread_id

    def config_of(self, session, uid="uid-A"):
        return {"configurable": {"thread_id": self.thread_of(session, uid)}}

    def state(self, session, uid="uid-A"):
        return self.client.portal.call(self.graph.aget_state, self.config_of(session, uid))

    def fingerprint(self, thread_id):
        saver = self.saver
        stored = saver.storage.get(thread_id, {})
        # A lookup leaves empty entries for the owner's own thread (AF-10); they hold nothing.
        return ({ns: sorted(ids) for ns, ids in stored.items() if ids},
                sorted((str(k), sorted(map(str, v))) for k, v in saver.writes.items() if k[0] == thread_id and v),
                sum(1 for k in saver.blobs if k[0] == thread_id))

    def stores(self):
        saver = self.saver
        return set(saver.storage), {k[0] for k in saver.writes}, {k[0] for k in saver.blobs}


def refusal(response):
    """What a client can compare between two refusals."""
    ignored = {"date", "server"}
    return (response.status_code, response.content,
            sorted((k, v) for k, v in response.headers.items() if k.lower() not in ignored))
