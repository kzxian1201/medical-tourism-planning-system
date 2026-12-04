# ai_service/src/agentic/models/retry.py
"""Retry ledger (owner decision OD-4, 2026-11-14): one record per logical operation.

Kept in graph state, so it is checkpointed with everything else and a resumed
workflow continues the same budget instead of starting a new one.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import Field

from .common import AgenticBaseModel


class FailureKind(str, Enum):
    # A provider or network problem that may clear on its own (timeouts, 5xx,
    # a per-minute rate limit). Only these are retried.
    TRANSIENT = "transient"
    # Anything else: invalid input or output, missing evidence, policy or
    # business-rule failures, a daily quota, and every unrecognised error.
    TERMINAL = "terminal"


class AttemptFailure(AgenticBaseModel):
    attempt: int
    kind: FailureKind
    error: str
    # FailureReason value from graph/retry_classification.py (None when set by
    # the caller, e.g. an unusable result).
    reason: Optional[str] = None


class RetryRecord(AgenticBaseModel):
    """The attempts made for one logical operation (e.g. "logistics")."""
    operation: str
    attempts: int = 0
    # Wall-clock time (epoch seconds) of the first attempt, for the total time budget.
    first_started_at: float = 0.0
    # True between a transient failure that will be retried and the next attempt.
    retry_pending: bool = False
    # None while running; "success" or "failed" once settled.
    outcome: Optional[str] = None
    failures: List[AttemptFailure] = Field(default_factory=list)
    # Call-time model fallback (graph/runtime_fallback.py), when an attempt used one:
    # {"attempt", "from_provider", "from_model", "to_provider", "to_model", "reason", "category", "elapsed_s"}.
    # None when every attempt used the primary. Codes and model ids only.
    fallback: Optional[Dict[str, Any]] = None
