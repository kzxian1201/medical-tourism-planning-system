# ai_service/test/agentic/test_p01_s4_timeout.py
"""P0-1 S4: the overall verifier timeout (Q2, Q6, E3, E4, E5; approved 2026-11-11).

- VERIFIER_TIMEOUT_SECONDS, provisional default 60 s, bounds the whole verifier
  call, SDK-level retries included.
- Only the expiry of that outer deadline is reason verifier_timeout. Any other
  exception, including a TimeoutError raised inside the verifier, is
  verifier_exception.
- Invalid configuration (text, empty, 0, negative, NaN, Infinity) is rejected
  at startup.

What these tests do NOT verify: the real SDK's 429/5xx retries. The verifier is
scripted here; the "retry loop" below stands in for SDK backoff to show that
retries running inside the verifier call are bounded and cancelled by the
outer deadline. No real model is called.
"""
import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from ai_service.src.agentic.config import DEFAULT_VERIFIER_TIMEOUT_SECONDS, AppConfig, ModelConfig
from ai_service.src.agentic.graph.graph import route_after_travel
from ai_service.src.agentic.graph.subgraphs.travel_subgraph import _run_verify_travel
from ai_service.src.agentic.models.verification import ReasonCategory, TriggeredRule, VerificationDecision

from p01_support import PASS, VERIFIER_TIMEOUT_ENV, ScriptedVerifier, contract_view, model_output, dated_travel_state, travel_state

TIMEOUT_VIEW = {"proposed_decision": None, "accepted_decision": "incomplete", "violations": [],
                "evidence_gaps": [], "triggered_rules": {"verifier_timeout"}, "reason_category": "verifier_timeout"}


async def _verify(verifier, timeout_seconds):
    state = dated_travel_state()
    command = await _run_verify_travel(state, verifier, timeout_seconds=timeout_seconds)
    after = {**state, **command.update}
    return after, after["travel_verification"]


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def test_S4_default_is_60_seconds(monkeypatch):
    monkeypatch.delenv(VERIFIER_TIMEOUT_ENV, raising=False)
    assert DEFAULT_VERIFIER_TIMEOUT_SECONDS == 60.0
    assert ModelConfig().verifier_timeout_seconds == 60.0
    assert AppConfig.from_env().models.verifier_timeout_seconds == 60.0


@pytest.mark.parametrize("raw,expected", [("0.3", 0.3), ("5", 5.0), (" 45 ", 45.0), ("1e2", 100.0)])
def test_S4_valid_values_are_read(monkeypatch, raw, expected):
    monkeypatch.setenv(VERIFIER_TIMEOUT_ENV, raw)
    assert AppConfig.from_env().models.verifier_timeout_seconds == expected


INVALID = ["abc", "", "   ", "0", "0.0", "-1", "-0.5", "nan", "NaN", "inf", "-inf", "Infinity", "1e400"]


@pytest.mark.parametrize("raw", INVALID)
def test_S4_invalid_values_are_rejected_when_config_loads(monkeypatch, raw):
    monkeypatch.setenv(VERIFIER_TIMEOUT_ENV, raw)
    with pytest.raises(ValueError, match=VERIFIER_TIMEOUT_ENV):
        AppConfig.from_env()


@pytest.mark.parametrize("raw", ["abc", "0", "-1", "nan", "inf"])
def test_S4_invalid_value_stops_the_service_at_startup(monkeypatch, raw):
    monkeypatch.setenv(VERIFIER_TIMEOUT_ENV, raw)
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    monkeypatch.delenv("POSTGRES_URI", raising=False)
    from ai_service.main import app
    with pytest.raises(ValueError, match=VERIFIER_TIMEOUT_ENV):
        with TestClient(app):                          # runs the lifespan startup
            pass


# ---------------------------------------------------------------------------
# The outer deadline
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_S4_outer_deadline_expiry_is_verifier_timeout():
    verifier = ScriptedVerifier(model_output(PASS), hang_seconds=30)
    began = time.monotonic()
    after, stored = await _verify(verifier, timeout_seconds=0.2)

    assert time.monotonic() - began < 5
    assert verifier.calls == 1
    assert contract_view(stored) == TIMEOUT_VIEW
    assert stored.decision is stored.accepted_decision is VerificationDecision.INCOMPLETE
    assert stored.reason_category is ReasonCategory.VERIFIER_TIMEOUT
    assert stored.triggered_rules == [TriggeredRule.VERIFIER_TIMEOUT]
    assert (stored.verified_flight_id, stored.verified_accommodation_id) == ("fl-1", "h-1")
    assert route_after_travel(after) == "close_early"


@pytest.mark.asyncio
async def test_S4_internal_timeout_error_is_verifier_exception():
    after, stored = await _verify(ScriptedVerifier(error=TimeoutError("sdk read timeout")), timeout_seconds=5)
    assert stored.reason_category is ReasonCategory.VERIFIER_EXCEPTION
    assert stored.triggered_rules == [TriggeredRule.VERIFIER_EXCEPTION]
    assert stored.accepted_decision is VerificationDecision.INCOMPLETE
    assert route_after_travel(after) == "close_early"


class _InnerDeadlineVerifier:
    """A verifier whose own (inner) asyncio deadline expires well before ours."""

    calls = 0

    async def verify_plan(self, **_):
        self.calls += 1
        await asyncio.wait_for(asyncio.sleep(10), timeout=0.01)


@pytest.mark.asyncio
async def test_S4_inner_asyncio_deadline_is_verifier_exception_not_timeout():
    after, stored = await _verify(_InnerDeadlineVerifier(), timeout_seconds=5)
    assert stored.reason_category is ReasonCategory.VERIFIER_EXCEPTION
    assert stored.accepted_decision is VerificationDecision.INCOMPLETE


@pytest.mark.asyncio
async def test_S4_control_a_verifier_within_the_deadline_is_unaffected():
    after, stored = await _verify(ScriptedVerifier(model_output(PASS), hang_seconds=0.01), timeout_seconds=5)
    assert stored.accepted_decision is VerificationDecision.PASS
    assert stored.reason_category is ReasonCategory.ACCEPTED
    assert route_after_travel(after) == "logistics_dept"


# ---------------------------------------------------------------------------
# Retries inside the verifier call (stand-in for SDK backoff, not the SDK)
# ---------------------------------------------------------------------------

class _RetryingVerifier:
    """Retries a 'transient' failure with backoff inside verify_plan, like an SDK would."""

    def __init__(self, failures, backoff, result=None):
        self.failures, self.backoff, self.result = failures, backoff, result
        self.attempts = 0

    async def verify_plan(self, **_):
        while True:
            self.attempts += 1
            if self.attempts > self.failures:
                return self.result
            await asyncio.sleep(self.backoff)       # cancellable, as the SDK's async backoff is


@pytest.mark.asyncio
async def test_S4_retries_that_finish_inside_the_deadline_are_allowed():
    verifier = _RetryingVerifier(failures=2, backoff=0.01, result=model_output(PASS))
    _, stored = await _verify(verifier, timeout_seconds=5)
    assert verifier.attempts == 3
    assert stored.accepted_decision is VerificationDecision.PASS


@pytest.mark.asyncio
async def test_S4_retries_are_cut_off_by_the_outer_deadline():
    verifier = _RetryingVerifier(failures=10_000, backoff=0.05, result=model_output(PASS))
    _, stored = await _verify(verifier, timeout_seconds=0.3)
    attempts_at_deadline = verifier.attempts
    await asyncio.sleep(0.3)                          # the retry loop was cancelled, not left running

    assert stored.reason_category is ReasonCategory.VERIFIER_TIMEOUT
    assert verifier.attempts == attempts_at_deadline
    assert 1 <= attempts_at_deadline <= 10
