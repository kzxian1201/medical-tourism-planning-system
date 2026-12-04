# ai_service/src/agentic/graph/fallback_policy.py
"""Call-time model fallback policy (reliability sprint, 2026-12-03).

A pure decision function: given the retry ledger of one operation, which model
the *next reserved attempt* may use. It never adds an attempt (the OD-4 budget
in retry_budget.py decides whether there is a next attempt at all), never
writes state, and never retries on its own.

Policy:
* infrastructure failure: attempt 2 retries the primary; attempt 3 may use a
  fallback, only if one is VERIFIED for the role (model_registry.py), the cost
  budget is not exhausted, and no partial output of the failed attempt can
  have been shown to the user.
* structural failure (invalid structured output / schema): never (final closure
  sprint 2026-12-04, Phase E: "no fallback on invalid structured output"; was "at
  most one fallback"). Under OD-4 such a failure is also TERMINAL, so no next
  attempt exists either way.
* semantic / evidence and business / safety failures: never. A model switch
  must not be a way around validation, user intent or business rules.
* fallback output is a new attempt's output: it passes the same parsing and
  validation (`revalidate`) and is AGENT_SUGGESTED like any planner output;
  nothing here can touch USER_SELECTED state.

Wired (master sprint, 2026-12-03) into the medical and logistics planner attempts by
graph/runtime_fallback.py. It can only switch to a candidate VERIFIED for the role. Today none
is (the planner call shape - structured output combined with tool calling - has no project
evidence for any model; see current_blockers), so every attempt still uses the primary and the
trace says no_verified_fallback_candidate. Travel makes one attempt and has no fallback.
Resolved 2026-12-03 (closure): department agent tokens no longer reach the SSE
stream (main._translate_graph_event drops on_chat_model_stream events whose
outermost checkpoint namespace is a department), so a failed department
attempt cannot have shown partial output. Wiring, once a model is VERIFIED,
must still pass partial_output_visible for any node whose tokens are forwarded.
Until then the planners keep retrying the same model, as before;
decision_trace records what this policy decided and why.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, Iterable, Optional, Sequence, Tuple

from ai_service.src.agentic.graph.retry_classification import FailureReason
from ai_service.src.agentic.model_registry import ModelRecord, call_time_fallbacks
from ai_service.src.agentic.models.retry import RetryRecord

MAX_ATTEMPTS = 3            # same constant as retry_budget.MAX_ATTEMPTS (asserted by tests)
FALLBACK_FROM_ATTEMPT = 3   # attempts 1 and 2 use the primary
MAX_FALLBACK_ATTEMPTS = 1

# Whether a department attempt's model tokens can reach the user. Measured 2026-12-03 with a fake model run
# through astream_events: True before the closure fix (langgraph_node="model" escaped main's filter); False after
# it. A test keeps this constant in step with main._translate_graph_event.
DEPARTMENT_TOKENS_USER_VISIBLE = False

# Runtime fallback is disabled while any of these holds.
BLOCKERS = (
    "no_verified_fallback_candidate",
    "department_tokens_user_visible",
)
# The planner attempts call decide() (graph/runtime_fallback.py). Kill switch: GOWELL_RUNTIME_FALLBACK=0.
RUNTIME_FALLBACK_WIRED = True


class FailureCategory(str, Enum):
    INFRASTRUCTURE = "infrastructure"
    STRUCTURAL = "structural"
    SEMANTIC = "semantic"
    BUSINESS = "business"
    TERMINAL = "terminal"       # code or configuration problem (TLS, invalid request, tool limit, ...)
    UNKNOWN = "unknown"


_INFRA = {FailureReason.CONNECT, FailureReason.READ_TIMEOUT, FailureReason.DISCONNECT, FailureReason.HTTP_408,
          FailureReason.HTTP_5XX, FailureReason.RATE_LIMIT, FailureReason.AMBIGUOUS_429,
          FailureReason.DAILY_QUOTA, FailureReason.OWN_TIMEOUT}
# Failure messages the planner nodes set themselves (kind TERMINAL, no FailureReason).
# (medical_subgraph.NO_OPTIONS is the third; a test keeps the copy in step.)
SEMANTIC_MESSAGES = {"treatment mismatch", "clinic city mismatch",
                     "The planner did not return any treatment options."}
BUSINESS_MESSAGES = {"invalid budget", "prohibited provider", "retry budget exhausted"}


def categorize(reason: Optional[str], message: Optional[str] = None) -> FailureCategory:
    """Failure category of one AttemptFailure (its FailureReason value, or the node's own message)."""
    if reason is not None:
        try:
            value = FailureReason(reason)
        except ValueError:
            return FailureCategory.UNKNOWN
        if value in _INFRA:
            return FailureCategory.INFRASTRUCTURE
        if value is FailureReason.INVALID_OUTPUT:
            return FailureCategory.STRUCTURAL
        if value is FailureReason.UNKNOWN:
            return FailureCategory.UNKNOWN
        return FailureCategory.TERMINAL
    if message in SEMANTIC_MESSAGES:
        return FailureCategory.SEMANTIC
    if message in BUSINESS_MESSAGES:
        return FailureCategory.BUSINESS
    return FailureCategory.UNKNOWN


@dataclass(frozen=True)
class FallbackDecision:
    provider: Optional[str]
    model_id: Optional[str]
    use_fallback: bool
    reason: str
    category: Optional[FailureCategory] = None
    revalidate: bool = True             # any attempt's output goes through the same parsing and validation

    def as_trace(self) -> Dict[str, object]:
        return {"use_fallback": self.use_fallback, "reason": self.reason,
                "category": self.category.value if self.category else None,
                "model": self.model_id if self.use_fallback else None}


def decide(record: Optional[RetryRecord], *, role: str, candidates: Sequence[Tuple[str, str]],
           partial_output_visible: bool = DEPARTMENT_TOKENS_USER_VISIBLE,
           cost_budget_remaining: Optional[float] = None,
           fallback_attempts_used: int = 0,
           registry: Optional[Dict[Tuple[str, str], ModelRecord]] = None) -> FallbackDecision:
    """Which model the next reserved attempt may use. `candidates` is the role's list, primary first."""
    if not candidates:
        return FallbackDecision(None, None, False, "no_candidates")
    primary = candidates[0]
    stay = lambda reason, category=None: FallbackDecision(primary[0], primary[1], False, reason, category)  # noqa: E731

    if record is None or not record.failures:
        return stay("first_attempt")
    last = record.failures[-1]
    category = categorize(last.reason, last.error)
    if not record.retry_pending or record.attempts >= MAX_ATTEMPTS:
        # The budget decides whether there is another attempt; the policy never creates one.
        return stay("no_further_attempt", category)
    next_attempt = record.attempts + 1

    if category in (FailureCategory.SEMANTIC, FailureCategory.BUSINESS, FailureCategory.STRUCTURAL):
        return stay(f"{category.value}_failure_never_falls_back", category)
    if category in (FailureCategory.TERMINAL, FailureCategory.UNKNOWN):
        return stay("not_a_fallback_failure", category)
    if category is FailureCategory.INFRASTRUCTURE and next_attempt < FALLBACK_FROM_ATTEMPT:
        return stay("retry_primary", category)

    if fallback_attempts_used >= MAX_FALLBACK_ATTEMPTS:
        return stay("fallback_already_used", category)
    if partial_output_visible:
        return stay("blocked_partial_output_visible", category)
    if cost_budget_remaining is not None and cost_budget_remaining <= 0:
        return stay("cost_budget_exhausted", category)
    eligible = [c for c in call_time_fallbacks(role, candidates[1:], registry) if c != primary]
    if not eligible:
        return stay("no_verified_fallback_candidate", category)
    provider, model_id = eligible[0]
    return FallbackDecision(provider, model_id, True, f"{category.value}_failure_fallback", category)


def trace_for(ledger: Dict[str, RetryRecord], roles: Dict[str, str],
              candidates_by_role: Dict[str, Sequence[Tuple[str, str]]]) -> Dict[str, Dict[str, object]]:
    """Per operation: what the policy decided after its last failure (for decision_trace; codes only)."""
    out: Dict[str, Dict[str, object]] = {}
    for operation, record in ledger.items():
        role = roles.get(operation, "planner")
        decision = decide(record, role=role, candidates=candidates_by_role.get(role, ()))
        out[operation] = {
            "attempts": record.attempts,
            "outcome": record.outcome,
            "failure_reasons": [f.reason for f in record.failures],
            "failure_categories": [categorize(f.reason, f.error).value for f in record.failures],
            "fallback": decision.as_trace(),
            # What an attempt actually used (set by runtime_fallback.mark_fallback); None: primary throughout.
            "fallback_applied": record.fallback,
        }
    return out


def current_blockers(candidates_by_role: Dict[str, Iterable[Tuple[str, str]]]) -> Tuple[str, ...]:
    """Which wiring blockers hold right now."""
    found = []
    if not any(call_time_fallbacks(role, list(c)[1:]) for role, c in candidates_by_role.items()):
        found.append("no_verified_fallback_candidate")
    if DEPARTMENT_TOKENS_USER_VISIBLE:
        found.append("department_tokens_user_visible")
    return tuple(found)
