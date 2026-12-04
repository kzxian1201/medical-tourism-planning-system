# ai_service/src/agentic/graph/runtime_fallback.py
"""Call-time model fallback for the planner departments (master sprint, 2026-12-03).

Wires graph/fallback_policy.decide into the existing OD-4 attempt loop. It adds no attempt and no retry loop:
the reservation node (retry_budget.reserve_attempt) still decides whether an attempt runs at all, and this
module only chooses which agent that one attempt calls.

Rules (all enforced by fallback_policy.decide, here applied at the planner node):
* attempts 1 and 2 always use the primary; attempt 3 may use a fallback only after an infrastructure failure
  (connection, timeout, 5xx, rate limit) on attempt 2;
* semantic, evidence, business and safety outcomes never switch models (and are terminal under OD-4 anyway);
* the fallback must be VERIFIED for the role in model_registry.py: an UNVERIFIED, PREVIEW or deprecated model
  is never used. Today no planner candidate is VERIFIED, so every attempt uses the primary;
* department tokens never reach the SSE stream (main._translate_graph_event), so no partial output of a failed
  attempt can have been shown; if that ever changes, fallback_policy.DEPARTMENT_TOKENS_USER_VISIBLE blocks it;
* the fallback attempt gets exactly the same input (the failed attempt's messages are local to its call), and
  its output passes the same parsing, intent and business checks; it stays AGENT_SUGGESTED;
* CostGuard prices each call by its own model id, so an unpriced fallback model is refused before dispatch;
* off in demo mode, with GOWELL_PIN_MODELS (bounded live evaluation must stay attributable to one model),
  and with GOWELL_RUNTIME_FALLBACK=0 (kill switch).
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable, Dict, Optional, Sequence, Tuple

from ai_service.src.agentic.graph import fallback_policy as fp
from ai_service.src.agentic.models.retry import RetryRecord

logger = logging.getLogger(__name__)

KILL_SWITCH_ENV = "GOWELL_RUNTIME_FALLBACK"
Candidate = Tuple[str, str]


def runtime_fallback_enabled(config: Any = None) -> bool:
    """Whether call-time fallback may be considered at all (it still needs a VERIFIED candidate)."""
    from ai_service.src.agentic.utils.models_factory import pinned_models
    if os.getenv(KILL_SWITCH_ENV, "").strip().lower() in {"0", "false", "no", "off"}:
        return False
    if pinned_models() or getattr(config, "demo_mode", False):
        return False
    return fp.RUNTIME_FALLBACK_WIRED


def as_decision_input(record: Optional[RetryRecord]) -> Optional[RetryRecord]:
    """The ledger as decide() expects it (before the reservation) for the attempt that is about to run."""
    if record is None or record.attempts <= 1 or not record.failures:
        return None
    return record.model_copy(update={"attempts": record.attempts - 1, "retry_pending": True})


class RoleAgents:
    """The primary agent of one department plus fallback agents built lazily, one per fallback model."""

    def __init__(self, role: str, primary: Any, build: Callable[[str, str, str], Any],
                 candidates: Sequence[Candidate], *, enabled: bool, registry: Optional[Dict] = None):
        self.role, self.primary, self._build = role, primary, build
        self.candidates, self.enabled, self.registry = tuple(candidates), enabled, registry
        self._built: Dict[Candidate, Any] = {}

    def for_attempt(self, record: Optional[RetryRecord]) -> Tuple[Any, fp.FallbackDecision]:
        """(agent to call, decision). Never raises: any problem means the primary."""
        primary = self.candidates[0] if self.candidates else (None, None)
        if not self.enabled:
            return self.primary, fp.FallbackDecision(primary[0], primary[1], False, "runtime_fallback_disabled")
        try:
            decision = fp.decide(as_decision_input(record), role=self.role, candidates=self.candidates,
                                 registry=self.registry)
        except Exception:
            logger.exception("Fallback decision failed; staying on the primary")
            return self.primary, fp.FallbackDecision(primary[0], primary[1], False, "decision_failed")
        if not decision.use_fallback:
            return self.primary, decision
        key = (decision.provider, decision.model_id)
        try:
            if key not in self._built:
                self._built[key] = self._build(decision.provider, decision.model_id, decision.reason)
            return self._built[key], decision
        except Exception:
            logger.exception("Fallback model %s/%s could not be built; staying on the primary", *key)
            return self.primary, fp.FallbackDecision(primary[0], primary[1], False, "fallback_build_failed",
                                                     decision.category)


def mark_fallback(update: Dict[str, Any], operation: str, record: Optional[RetryRecord],
                  decision: fp.FallbackDecision, primary: Candidate) -> Dict[str, Any]:
    """Record a used fallback on the operation's ledger entry inside a settle_attempt update."""
    if not decision.use_fallback:
        return update
    ledger = dict(update.get("retry_ledger") or {})
    settled = ledger.get(operation)
    if settled is None:
        return update
    started = (record.first_started_at if record else 0.0) or 0.0
    ledger[operation] = settled.model_copy(update={"fallback": {
        "attempt": settled.attempts, "from_provider": primary[0], "from_model": primary[1],
        "to_provider": decision.provider, "to_model": decision.model_id, "reason": decision.reason,
        "category": decision.category.value if decision.category else None,
        "elapsed_s": round(time.time() - started, 3) if started else None}})
    return {**update, "retry_ledger": ledger}


def planner_agents(config: Any, primary: Any, factory: Callable[..., Any], *, registry: Optional[Dict] = None,
                   enabled: Optional[bool] = None) -> RoleAgents:
    """RoleAgents for a planner department. `factory(config, llm)` builds the department's agent."""
    from ai_service.src.agentic.utils import models_factory
    try:
        candidates = models_factory._get_model_candidates("planner", config)
    except Exception:
        candidates = []

    def build(provider: str, model_id: str, reason: str):
        llm = models_factory.build_specific_model("planner", provider, model_id, config,
                                                  runtime_fallback_reason=reason)
        return factory(config, llm)
    return RoleAgents("planner", primary, build, candidates,
                      enabled=runtime_fallback_enabled(config) if enabled is None else enabled, registry=registry)
