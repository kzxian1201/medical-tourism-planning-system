# ai_service/src/agentic/graph/retry_budget.py
"""Globally bounded retry (owner decision OD-4, 2026-11-14).

One logical operation (one medical planning run, one logistics planning run)
gets at most MAX_ATTEMPTS = 3 attempts: the first and up to 2 retries.

Who owns the budget: the graph. Lower layers never retry on their own:
- SDK: every model is built with a single HTTP attempt (models_factory:
  Gemini max_retries=1, Groq max_retries=0).
- Agent: create_agent has no retry or fallback middleware; a structured-output
  parse error raises (ProviderStrategy).
- Node: a planner node makes exactly one agent call per attempt.
- Graph: no LangGraph RetryPolicy. A retry is the subgraph routing back to
  its "reserve" node, which counts the attempt in state before the call.

Because the count lives in state (RetryRecord in `retry_ledger`), it is
checkpointed after every reservation, so an interrupt or resume continues the
same budget. A new user message starts a new budget (input_guard clears the
ledger), and so does entering the step again after it settled (a new run).

Known limit: a hard process crash *during* an attempt leaves its reservation
checkpointed but not its outcome; LangGraph re-runs that pending node on the
next resume, so the crashed attempt is executed again under the same count.
Each such re-run needs a crash plus an explicit resume.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

from langgraph.graph import END

from ai_service.src.agentic.models.retry import AttemptFailure, FailureKind, RetryRecord

MAX_ATTEMPTS = 3
# Wait before attempt 2 and attempt 3.
BACKOFF_SECONDS = (1.0, 2.0)
# Limit on one attempt (one agent run, which is up to planner_run_limit model calls).
ATTEMPT_TIMEOUT_SECONDS = 180.0
# Limit on all attempts of one operation together, waits included. No retry
# starts once it would be exceeded.
TOTAL_BUDGET_SECONDS = 420.0

RESERVE = "reserve"

# Indirection so tests can run without real waiting or a real clock.
_now: Callable[[], float] = time.time
_sleep = asyncio.sleep

# Classification lives in retry_classification (Wave 1A); re-exported here so
# existing callers and tests keep their imports.
from ai_service.src.agentic.graph.retry_classification import (  # noqa: E402
    AttemptTimeout, FailureReason, classify, classify_failure)


def ledger_of(state: Mapping[str, Any]) -> Dict[str, RetryRecord]:
    raw = state.get("retry_ledger") or {}
    return {key: RetryRecord.model_validate(value) for key, value in raw.items()}


def record_of(state: Mapping[str, Any], operation: str) -> Optional[RetryRecord]:
    return ledger_of(state).get(operation)


def _with(state: Mapping[str, Any], record: RetryRecord) -> Dict[str, Any]:
    return {"retry_ledger": {**ledger_of(state), record.operation: record}}


async def reserve_attempt(state: Mapping[str, Any], operation: str) -> Dict[str, Any]:
    """Count the next attempt in state before it runs (a node of its own, so it is checkpointed)."""
    record = record_of(state, operation)
    if record is not None and record.retry_pending:
        if record.attempts >= MAX_ATTEMPTS:
            # Never reached through settle_attempt; fail closed if state says otherwise.
            return _with(state, record.model_copy(update={"retry_pending": False, "outcome": "failed"}))
        await _sleep(BACKOFF_SECONDS[record.attempts - 1])
        record = record.model_copy(update={"attempts": record.attempts + 1, "retry_pending": False})
    else:
        record = RetryRecord(operation=operation, attempts=1, first_started_at=_now())
    return _with(state, record)


def attempt_allowed(state: Mapping[str, Any], operation: str) -> Tuple[bool, Optional[RetryRecord]]:
    """Whether a reserved attempt may run now (checked by the planner before calling)."""
    record = record_of(state, operation)
    ok = (record is not None and record.outcome is None and not record.retry_pending
          and 1 <= record.attempts <= MAX_ATTEMPTS)
    return ok, record


def settle_attempt(state: Mapping[str, Any], operation: str, *, error: Optional[BaseException] = None,
                   kind: Optional[FailureKind] = None, message: Optional[str] = None,
                   max_attempts: int = MAX_ATTEMPTS) -> Tuple[Dict[str, Any], bool]:
    """Record the outcome of the current attempt. Returns (state update, will_retry)."""
    record = record_of(state, operation) or RetryRecord(operation=operation, attempts=1, first_started_at=_now())
    if error is None and kind is None:
        return _with(state, record.model_copy(update={"outcome": "success", "retry_pending": False})), False

    reason = None
    if kind is None:
        found = classify(error)
        kind, reason = found.kind, found.reason
        # C4: an ambiguous 429 (no usable details) is retried at most once per chain.
        if reason is FailureReason.AMBIGUOUS_429 and any(
                f.reason == FailureReason.AMBIGUOUS_429.value for f in record.failures):
            kind = FailureKind.TERMINAL
    failures = [*record.failures, AttemptFailure(attempt=record.attempts, kind=kind,
                                                 reason=reason.value if reason else None,
                                                 error=message or f"{type(error).__name__}: {error}")]
    limit = min(max(int(max_attempts), 1), MAX_ATTEMPTS)
    will_retry = False
    if kind is FailureKind.TRANSIENT and record.attempts < limit:
        elapsed = _now() - record.first_started_at
        will_retry = elapsed + BACKOFF_SECONDS[record.attempts - 1] < TOTAL_BUDGET_SECONDS
    update = {"failures": failures, "retry_pending": will_retry, "outcome": None if will_retry else "failed"}
    return _with(state, record.model_copy(update=update)), will_retry


def failure_suffix(state: Mapping[str, Any], operation: str) -> str:
    record = record_of(state, operation)
    if record is None or record.attempts <= 1:
        return ""
    return f" (after {record.attempts} attempts)"


async def run_attempt(call: Callable[[], Any], timeout_seconds: Optional[float] = None):
    """Await one attempt under our own deadline. Only that deadline becomes AttemptTimeout."""
    if timeout_seconds is None:
        timeout_seconds = ATTEMPT_TIMEOUT_SECONDS
    deadline = None
    try:
        async with asyncio.timeout(timeout_seconds) as deadline:
            return await call()
    except TimeoutError:
        if deadline is not None and deadline.expired():
            raise AttemptTimeout(f"the attempt did not finish within {timeout_seconds:g} s") from None
        raise


def route_retry(operation: str, reserve_node: str = RESERVE):
    """Subgraph edge after an attempt: back to the reservation for a pending retry, else end."""
    def _route(state: Mapping[str, Any]) -> str:
        record = record_of(state, operation)
        if record is not None and record.retry_pending and record.attempts < MAX_ATTEMPTS:
            return reserve_node
        return END
    return _route
