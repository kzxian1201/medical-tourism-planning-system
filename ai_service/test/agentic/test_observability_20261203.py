# ai_service/test/agentic/test_observability_20261203.py
"""Observability (master sprint 2026-12-03): pricing periods, cost provenance, tracing gate, redaction.

Offline only: no trace is sent anywhere, no model API, no secret value is read (dummy variable values only).
"""
from __future__ import annotations

import asyncio
import json

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from ai_service.src.agentic import callbacks, cost_guard, tracing_config
from ai_service.src.agentic.callbacks import RunReportHandler, UNKNOWN_MODEL, _ModelCall, estimate_cost
from ai_service.src.agentic.pricing_registry import PricingRegistry

RECORDS = {"records": [
    {"provider": "google", "model": "m1", "input_per_1m": 1.0, "output_per_1m": 2.0, "currency": "USD",
     "effective_from": "2026-01-01", "effective_to": "2027-01-01", "source": "owner table v1", "verification": "OWNER_SET"},
    {"provider": "google", "model": "m1", "input_per_1m": 3.0, "output_per_1m": 6.0, "currency": "USD",
     "effective_from": "2027-01-01", "source": "owner table v2", "verification": "OWNER_SET"},
    {"provider": "google", "model": "free", "input_per_1m": 0, "output_per_1m": 0},
]}


def _call(model="m1", usage=True):
    c = _ModelCall(name=model, started=0.0, requested_model=model)
    c.usage_reported, c.input_tokens, c.output_tokens = usage, 1_000_000, 500_000
    return c


# -- pricing registry -------------------------------------------------------------------------------------------

def test_pricing_periods_select_the_price_in_force():
    reg = PricingRegistry.from_obj(RECORDS)
    assert reg.price_for("m1", "2026-12-03").input_per_1m == 1.0
    assert reg.price_for("m1", "2027-01-01").input_per_1m == 3.0          # effective_to is exclusive
    assert reg.price_for("m1", "2025-06-01") is None                      # before any period: unknown
    assert reg.price_for("free", "2026-12-03") is None and reg.problems   # zero is not a price


def test_legacy_format_and_malformed_input():
    legacy = PricingRegistry.from_obj({"m1": {"input_per_1m": 1, "output_per_1m": 2}})
    rec = legacy.price_for("m1", "2030-01-01")
    assert rec.currency == "UNSPECIFIED" and rec.verification == "OWNER_SET_UNVERIFIED"
    assert PricingRegistry.parse("{not json").records == []
    assert PricingRegistry.parse(None).records == []
    assert PricingRegistry.from_obj({"records": [{"model": "x", "input_per_1m": 1, "output_per_1m": 1,
                                                  "effective_from": "not-a-date"}]}).records == []


def test_estimate_records_basis_and_provenance():
    call = _call()
    estimate_cost(PricingRegistry.from_obj(RECORDS), call, day="2026-12-03")
    assert call.estimated_cost == pytest.approx(2.0)
    assert (call.cost_basis, call.cost_kind, call.provider_reported_cost) == (
        "requested_model_actual_unknown", "ESTIMATED", "NOT_AVAILABLE")
    assert (call.cost_currency, call.price_source, call.usage_source) == ("USD", "owner table v1", "provider_reported")
    later = _call()
    estimate_cost(PricingRegistry.from_obj(RECORDS), later, day="2027-02-01")
    assert later.estimated_cost == pytest.approx(6.0)


@pytest.mark.parametrize("call, expected_basis", [
    (_call(usage=False), "no_usage_reported"),
    (_call(model="unknown-model"), "unpriced"),
    (_call(model="free"), "unpriced"),
])
def test_missing_usage_or_price_claims_no_number(call, expected_basis):
    estimate_cost(PricingRegistry.from_obj(RECORDS), call, day="2026-12-03")
    assert call.estimated_cost is None and call.cost_basis == expected_basis


def test_legacy_dict_still_accepted_by_estimate():
    call = _call()
    estimate_cost({"m1": {"input_per_1m": 1, "output_per_1m": 2}}, call)
    assert call.estimated_cost == pytest.approx(2.0)


def test_cost_guard_reads_record_format(monkeypatch):
    monkeypatch.setenv(cost_guard.MAX_COST_ENV, "1")
    monkeypatch.setenv(cost_guard.PRICING_ENV, json.dumps(RECORDS))
    guard = cost_guard.cost_guard_from_env()
    assert set(guard.pricing) == {"m1"}                                   # the zero-priced model stays unpriced


def test_run_report_carries_cost_provenance_and_unknown_model(monkeypatch, tmp_path):
    monkeypatch.setenv(cost_guard.PRICING_ENV, "{broken")                # a lookup failure never breaks the call
    handler = RunReportHandler("t", out_dir=tmp_path)
    llm = GenericFakeChatModel(messages=iter([AIMessage(content="ok")]))
    assert asyncio.run(llm.ainvoke("x", config={"callbacks": [handler]})).content == "ok"
    handler._finish("completed")
    row = json.loads(handler.path.read_text())["model_calls"][0]
    assert row["actual_model"] == UNKNOWN_MODEL and row["provider_reported_cost"] == "NOT_AVAILABLE"
    assert row["estimated_cost"] is None and row["usage_source"] == "NOT_AVAILABLE"
    assert "ttft_ms" in row and "runtime_fallback" in row


def test_streamed_call_records_time_to_first_token(tmp_path):
    handler = RunReportHandler("t", out_dir=tmp_path)
    llm = GenericFakeChatModel(messages=iter([AIMessage(content="a b c")]))

    async def consume():
        async for _ in llm.astream("x", config={"callbacks": [handler]}):
            pass
    asyncio.run(consume())
    handler._finish("completed")
    row = json.loads(handler.path.read_text())["model_calls"][0]
    assert row["ttft_ms"] is not None and row["ttft_ms"] <= row["ms"]


# -- tracing gate -----------------------------------------------------------------------------------------------

FULL = {"GOCARE_TRACING": "1", "GOWELL_EXTERNAL_TRACING_AUTHORIZED": "1", "LANGSMITH_API_KEY": "dummy"}


def test_external_tracing_needs_every_condition():
    assert tracing_config.external_tracing_status(FULL, "0.8.18")["external_allowed"] is True
    assert tracing_config.external_tracing_status({}, "0.8.18") == {
        "mode": "off", "external_allowed": False, "langsmith_version": "0.8.18",
        "blockers": ["not_opted_in", "external_tracing_not_authorized", "no_api_key_variable"]}
    for missing in FULL:
        env = {k: v for k, v in FULL.items() if k != missing}
        assert tracing_config.external_tracing_status(env, "0.8.18")["external_allowed"] is False
    assert "langsmith_below_0.8.18" in tracing_config.external_tracing_status(FULL, "0.6.6")["blockers"]
    off = tracing_config.external_tracing_status({**FULL, "GOWELL_TRACING_REDACTION": "off"}, "0.8.18")
    assert off["blockers"] == ["redaction_disabled_refused"]
    assert tracing_config.external_tracing_status({"GOCARE_RUN_REPORTS": "1"}, "0.8.18")["mode"] == "local"


def test_installed_langsmith_is_patched():
    assert tracing_config._version_tuple(tracing_config.installed_langsmith()) >= tracing_config.MIN_SAFE_LANGSMITH


def test_redaction_keeps_shape_only():
    payload = {"messages": [{"content": "I have diabetes, passport X123"}], "user_profile": {"name": "A"}}
    red = tracing_config.redact_payload(payload)
    assert red == {"redacted": True, "type": "object", "keys": ["messages", "user_profile"]}
    assert "diabetes" not in json.dumps(red) and "X123" not in json.dumps(red)
    assert tracing_config.redact_payload(["a", "b"]) == {"redacted": True, "type": "array", "length": 2}
    meta = tracing_config.redact_metadata({"thread_id": "t-1", "user_email": "x@y", "ls_provider": "google_genai",
                                          "gowell_role": "planner", "nested": {"a": 1}})
    assert meta == {"ls_provider": "google_genai", "gowell_role": "planner"}


def test_redacting_client_wires_the_hooks():
    import inspect
    src = inspect.getsource(tracing_config.redacting_client)
    assert "hide_inputs=redact_payload" in src and "hide_outputs=redact_payload" in src
    assert "hide_metadata=redact_metadata" in src


def test_startup_keeps_tracing_off_when_only_opted_in(monkeypatch):
    import langsmith
    from ai_service import main
    calls = []
    monkeypatch.setattr(langsmith, "configure", lambda **kw: calls.append(kw))
    monkeypatch.setenv("GOCARE_TRACING", "1")
    monkeypatch.delenv("GOWELL_EXTERNAL_TRACING_AUTHORIZED", raising=False)
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    main._keep_tracing_off()
    import os
    assert os.environ["LANGSMITH_TRACING"] == "false" and calls == [{"enabled": False}]


def test_startup_uses_redacting_client_when_fully_authorised(monkeypatch):
    import langsmith
    from ai_service import main
    calls = []
    monkeypatch.setattr(langsmith, "configure", lambda **kw: calls.append(kw))
    monkeypatch.setattr(tracing_config, "redacting_client", lambda: "REDACTING")
    for k, v in FULL.items():
        monkeypatch.setenv(k, v)
    main._keep_tracing_off()
    assert calls == [{"client": "REDACTING", "enabled": True}]           # nothing is sent by configuring
