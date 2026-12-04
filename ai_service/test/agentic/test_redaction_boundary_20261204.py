# ai_service/test/agentic/test_redaction_boundary_20261204.py
"""Redaction boundary of the external-tracing client (final engineering completion sprint, 2026-12-04).

End to end and OFFLINE: a real LangChain chain (streaming fake chat model, a failing tool with nested arguments,
sensitive metadata) runs under the real LangChainTracer with tracing_config.redacting_client(); every request
body the LangSmith SDK would send is captured at Client.request_with_retries, and nothing leaves the process.
All values below are invented test fixtures, not real people or providers.

Covered: e-mail, phone, passport-style id, medical condition, provider name, nested tool arguments, structured
output, exception message, streaming token boundaries (identifiers split across tokens), callback metadata.
Not covered (documented residual risk): run names and tags, which this code base sets from code, never user text.
The batched (multipart) path sends the same dicts after the same hooks; it is not separately exercised here.
"""
from __future__ import annotations

import json
import re

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool
from langchain_core.tracers.langchain import LangChainTracer

from ai_service.src.agentic import tracing_config

EMAIL, PHONE, PASSPORT = "siti.aminah@example.test", "+60 12-345 6789", "A12345678"
CONDITION, PROVIDER = "type 2 diabetes", "Sunrise Heart Centre"
FRAGMENTS = ["siti", "aminah", "example.test", "345", "6789", PASSPORT, "diabetes", "Sunrise", "Heart Centre"]
# Run/trace ids (UUIDs) and ISO timestamps are random or clock values, never user data; short digit fragments such as
# "345" can occur in them by chance (flake seen 2026-12-04: "...-d345-..."). They are removed before the scan, and
# nothing else is: every other byte of the export is still scanned for every fragment.
_RANDOM_VALUES = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|\d{4}-\d{2}-\d{2}T[0-9:.+-]+|\d{8}T\d{6,}[0-9a-zZ.]*",
    re.IGNORECASE)


def _scannable(text: str) -> str:
    return _RANDOM_VALUES.sub("<id>", text)


@pytest.fixture
def captured(monkeypatch):
    monkeypatch.setenv("LANGSMITH_API_KEY", "test-placeholder-not-a-key")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "http://127.0.0.1:9")
    client = tracing_config.redacting_client(auto_batch_tracing=False)
    sent = []

    def capture(method, path, *args, request_kwargs=None, **kwargs):
        sent.append({"method": method, "path": path, "body": (request_kwargs or {}).get("data")})

    monkeypatch.setattr(client, "request_with_retries", capture)
    tracer = LangChainTracer(client=client, project_name="redaction-test")
    return client, tracer, sent


def _bodies(sent):
    out = []
    for row in sent:
        body = row["body"]
        out.append(body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else str(body))
    return out


def test_streamed_chain_with_sensitive_text_exports_only_shapes(captured):
    _, tracer, sent = captured
    reply = f"Contact {EMAIL} at {PHONE} about {CONDITION} care at {PROVIDER}, passport {PASSPORT}."
    model = GenericFakeChatModel(messages=iter([AIMessage(content=reply)]))
    chain = ChatPromptTemplate.from_messages([("human", "{question}")]) | model | StrOutputParser()
    tokens = list(chain.stream({"question": f"I am {EMAIL}, {PHONE}, with {CONDITION}; plan {PROVIDER}"},
                               config={"callbacks": [tracer],
                                       "metadata": {"user_email": EMAIL, "gowell_role": "planner"}}))
    assert len(tokens) > 5 and "".join(tokens) == reply            # really streamed, identifiers split
    tracer.wait_for_futures()
    bodies = _bodies(sent)
    assert any(r["method"] == "POST" for r in sent) and any(r["method"] == "PATCH" for r in sent)
    text = _scannable("\n".join(bodies))
    for fragment in FRAGMENTS:
        assert fragment not in text, fragment
    assert '"redacted": true' in text.replace('"redacted":true', '"redacted": true')
    assert "planner" in text                                        # allow-listed metadata survives


def test_failing_tool_with_nested_arguments_exports_the_error_class_only(captured):
    _, tracer, sent = captured

    @tool
    def provider_lookup(profile: dict) -> str:
        """Look up a provider for a profile."""
        raise ValueError(f"no record for {profile['contact']['email']} ({PROVIDER})")

    with pytest.raises(ValueError):
        provider_lookup.invoke({"profile": {"contact": {"email": EMAIL, "phone": PHONE}, "passport": PASSPORT,
                                            "condition": CONDITION}}, config={"callbacks": [tracer]})
    tracer.wait_for_futures()
    text = _scannable("\n".join(_bodies(sent)))
    for fragment in FRAGMENTS:
        assert fragment not in text, fragment
    errors = [json.loads(b).get("error") for b in _bodies(sent) if b.startswith("{")]
    assert "ValueError" in errors and not any(e and e != "ValueError" for e in errors)


def test_structured_output_and_non_identifier_keys_are_never_listed():
    out = tracing_config.redact_payload({"plan": {"provider": PROVIDER}, EMAIL: 1, PROVIDER: 2, "status": "ok"})
    assert out == {"redacted": True, "type": "object", "keys": ["plan", "status"], "unlisted_keys": 2}
    assert tracing_config.redact_payload(AIMessage(content=PROVIDER)) == {"redacted": True, "type": "AIMessage"}


@pytest.mark.parametrize("raw,expected", [
    ("ValueError('no record for a@b.test')\n\nTraceback (most recent call last): ...", "ValueError"),
    ("langchain_google_genai.chat_models.ChatGoogleGenerativeAIError: 429 quota for project x", 
     "langchain_google_genai.chat_models.ChatGoogleGenerativeAIError"),
    ("'Sunrise Heart Centre' not found", "REDACTED_ERROR"),
    ("", "REDACTED_ERROR"),
    (None, None),
])
def test_error_text_is_reduced_to_a_class_name(raw, expected):
    assert tracing_config.redact_error(raw) == expected


def test_negative_control_sdk_hooks_alone_leak_the_exception_message(monkeypatch):
    """Why RedactingClient overrides create_run/update_run: the 2026-12-03 client (SDK hide_* hooks only) exported
    the exception message verbatim. If a langsmith upgrade starts redacting errors itself, this test fails and the
    override can be reviewed."""
    from langsmith import Client
    monkeypatch.setenv("LANGSMITH_API_KEY", "test-placeholder-not-a-key")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "http://127.0.0.1:9")

    class HooksOnly(Client):
        pass

    client = HooksOnly(hide_inputs=tracing_config.redact_payload, hide_outputs=tracing_config.redact_payload,
                       hide_metadata=tracing_config.redact_metadata, auto_batch_tracing=False)
    sent = []
    monkeypatch.setattr(client, "request_with_retries",
                        lambda m, p, *a, request_kwargs=None, **k: sent.append({"method": m, "body": (request_kwargs or {}).get("data")}))
    tracer = LangChainTracer(client=client, project_name="redaction-test")

    @tool
    def failing(x: dict) -> str:
        """Always fails."""
        raise ValueError(f"no record for {EMAIL}")

    with pytest.raises(ValueError):
        failing.invoke({"x": {"a": 1}}, config={"callbacks": [tracer]})
    tracer.wait_for_futures()
    assert EMAIL in "\n".join(_bodies(sent))


def test_scan_scrubber_removes_only_random_ids_and_timestamps():
    """Negative control for _scannable (2026-12-04): user data is never scrubbed, only UUIDs and ISO timestamps."""
    sample = f'{{"id":"01a23f1b-d345-7329-ac8c-8f0735c77cb7","t":"2026-12-04T03:31:57.893332+00:00","x":"{PHONE} {EMAIL} {PASSPORT}"}}'
    out = _scannable(sample)
    assert "d345" not in out and "03:31:57" not in out
    for value in (PHONE, EMAIL, PASSPORT):
        assert value in out
