# ai_service/test/agentic/test_tracing_http_boundary_20261204.py
"""External-trace redaction captured at the HTTP boundary (final data-governance closure sprint, 2026-12-04).

Complements test_redaction_boundary_20261204.py (which captures one level up, at Client.request_with_retries, with
batching off). Here the capture point is the transport itself: a requests adapter mounted on the SDK client's own
session receives every PreparedRequest (method, URL, headers, raw body bytes) and answers locally, so nothing leaves
the process. The SDK runs on its DEFAULT path: auto-batch tracing (background thread, /runs/multipart), with zstd
decompression applied to the body when the SDK compresses it.

The chain deliberately puts invented sensitive values in every field a tracer can carry: prompt template text (as a
system prompt built with an f-string would), human input, streamed model output, tool arguments, the tool's exception
message, callback metadata, tags and the run name. All values are invented test fixtures. No network, no API key.
"""
from __future__ import annotations

import io
import json

import pytest
import requests
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool
from langchain_core.tracers.langchain import LangChainTracer

from ai_service.src.agentic import tracing_config

EMAIL, PHONE, PASSPORT = "nur.hidayah@example.test", "+60 19-876 5432", "K98765432"
CONDITION, PROVIDER = "chronic kidney disease", "Lotus Valley Clinic"
FRAGMENTS = ["nur.hidayah", "hidayah", "example.test", "876 5432", PASSPORT, "kidney", "Lotus Valley", "Valley Clinic"]
ENDPOINT = "http://127.0.0.1:9"


class CaptureAdapter(requests.adapters.BaseAdapter):
    """The transport: records every request and answers 200 locally."""

    def __init__(self):
        super().__init__()
        self.requests = []

    def send(self, request, **kwargs):
        body = request.body
        if hasattr(body, "read"):
            body = body.read()
        body = body.encode("utf-8") if isinstance(body, str) else (body or b"")
        if (request.headers.get("Content-Encoding") or "").lower() == "zstd":
            import zstandard
            body = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(body)).read()
        self.requests.append({"method": request.method, "url": request.url, "headers": dict(request.headers),
                              "body": body})
        response = requests.Response()
        response.status_code = 200
        response._content = b"{}"
        response.headers["Content-Type"] = "application/json"
        response.url = request.url
        response.request = request
        return response

    def close(self):
        pass


@pytest.fixture
def boundary(monkeypatch):
    monkeypatch.setenv("LANGSMITH_API_KEY", "test-placeholder-not-a-key")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", ENDPOINT)
    for name in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING_V2"):
        monkeypatch.delenv(name, raising=False)
    adapter = CaptureAdapter()
    client = tracing_config.redacting_client()              # SDK defaults: auto-batch tracing on
    client.session.mount("http://", adapter)
    client.session.mount("https://", adapter)
    yield client, adapter
    client.flush()


@tool
def lookup_patient_record(patient: dict) -> str:
    """Look up a patient record."""
    raise ValueError(f"no record for {patient['contact']['email']} ({PASSPORT}) at {PROVIDER}")


def _run_chain(client):
    tracer = LangChainTracer(client=client, project_name="gowell-offline-capture")
    system = f"You plan care for a traveller with {CONDITION}; contact {EMAIL}."   # user data baked into a template
    prompt = ChatPromptTemplate.from_messages([("system", system), ("human", "{question}")])
    model = GenericFakeChatModel(messages=iter([AIMessage(content=f"Book {PROVIDER} and call {PHONE}.")]))
    chain = (prompt | model | StrOutputParser()).with_config(run_name=f"plan for {EMAIL}")
    config = {"callbacks": [tracer], "tags": [f"patient:{EMAIL}", "gowell-node"],
              "metadata": {"langgraph_node": "medical_planner", "user_email": EMAIL, "condition": CONDITION}}
    assert PROVIDER in "".join(chain.stream({"question": f"My passport is {PASSPORT}; phone {PHONE}."}, config=config))
    with pytest.raises(ValueError):
        lookup_patient_record.invoke({"patient": {"contact": {"email": EMAIL, "phone": PHONE}, "id": PASSPORT}},
                                     config={"callbacks": [tracer], "tags": [f"case {CONDITION}"],
                                             "run_name": f"lookup {PROVIDER}"})
    tracer.wait_for_futures()
    client.flush()


def test_default_batched_path_sends_no_sensitive_value_over_http(boundary):
    client, adapter = boundary
    _run_chain(client)
    posts = [r for r in adapter.requests if r["method"] == "POST" and "/runs" in r["url"]]
    assert posts, "the SDK sent no run payload: the capture is not on the send path"
    assert all(r["url"].startswith(ENDPOINT) for r in adapter.requests)          # nothing addressed elsewhere
    leaks = sorted({f for r in adapter.requests for f in FRAGMENTS
                    if f.casefold() in (r["body"].decode("latin-1") + r["url"]).casefold()})
    assert leaks == [], f"sensitive fragments reached the HTTP body: {leaks}"


def test_the_captured_payload_still_carries_the_trace_structure(boundary):
    client, adapter = boundary
    _run_chain(client)
    body = b"".join(r["body"] for r in adapter.requests if r["method"] == "POST").decode("latin-1")
    assert '"redacted": true' in body or '"redacted":true' in body          # shapes, not content
    assert "ValueError" in body                                                # error class kept, message gone
    assert "medical_planner" in body                                           # allow-listed metadata kept
    assert "gowell-node" in body                                               # a code-set tag kept


def test_negative_control_unredacted_client_leaks_at_the_http_boundary(monkeypatch):
    """Without the redacting client the same chain puts the values on the wire: the capture can see a leak."""
    monkeypatch.setenv("LANGSMITH_API_KEY", "test-placeholder-not-a-key")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", ENDPOINT)
    from langsmith import Client
    adapter = CaptureAdapter()
    client = Client()
    client.session.mount("http://", adapter)
    _run_chain(client)
    body = b"".join(r["body"] for r in adapter.requests).decode("latin-1")
    assert EMAIL in body and PASSPORT in body


@pytest.mark.parametrize("name", ["medical_planner", "LangGraph", "__start__", "seq:step:12", "RunnableSequence",
                                  "ChannelWrite<messages,medical_plan_options>", "medical_knowledge_base",
                                  "ChatGoogleGenerativeAI", "gowell-node", "langsmith:hidden"])
def test_code_set_names_and_tags_are_kept(name):
    assert tracing_config.redact_name(name) == name and tracing_config.redact_tags([name]) == [name]


@pytest.mark.parametrize("text", [f"plan for {EMAIL}", EMAIL, PHONE, f"case {CONDITION}", f"lookup {PROVIDER}", "",
                                  "x" * 129])
def test_free_text_names_and_tags_are_redacted(text):
    assert tracing_config.redact_name(text) == tracing_config.REDACTED_NAME
    assert tracing_config.redact_tags([text, "ok_tag"]) == [tracing_config.REDACTED_TAG, "ok_tag"]


def test_positional_run_name_and_serialized_manifest_are_redacted(boundary):
    client, adapter = boundary
    client.create_run(f"triage {EMAIL}", {"q": PASSPORT}, "prompt", tags=[f"p {PHONE}"],
                      serialized={"kwargs": {"template": f"care for {CONDITION}"}})
    client.flush()
    body = b"".join(r["body"] for r in adapter.requests).decode("latin-1")
    assert adapter.requests and not [f for f in FRAGMENTS if f.casefold() in body.casefold()]
    assert tracing_config.REDACTED_NAME in body and tracing_config.REDACTED_TAG in body
