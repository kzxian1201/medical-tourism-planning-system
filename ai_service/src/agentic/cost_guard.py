# ai_service/src/agentic/cost_guard.py
"""Pre-dispatch monetary budget guard for the bounded live evaluation (D-5, owner-approved 2026-11-25).

Off unless GOWELL_MAX_COST is set. When on, every chat-model request is
checked in on_chat_model_start, which LangChain runs before the request is
sent; refusing raises (raise_error), so nothing is dispatched.

Per request:
1. Bound the request's worst-case cost:
   - input: the UTF-8 size of the whole provider-bound payload LangChain hands
     the model (every message, system instructions included, serialised in
     full, plus all invocation parameters: tool definitions, response schema,
     generation settings), plus fixed overheads for provider framing. A token
     is never shorter than one byte of UTF-8 text, so bytes bound tokens;
   - output: the request's own max_output_tokens, which the provider enforces.
     This relies on billed thinking tokens being inside that limit; the owner
     must confirm it (GOWELL_OUTPUT_LIMIT_INCLUDES_THINKING=1), otherwise the
     output cannot be bounded and every request is refused.
   Anything that can't be bounded is refused: non-text content, no output
   limit, no owner-confirmed price for the model, a non-finite number.
2. Reserve: under a lock (so concurrent requests can't jointly overrun),
   refuse if spent + reserved + this bound > GOWELL_MAX_COST, else reserve it.
3. Reconcile when the response arrives: with reported usage within the bound,
   charge the actual cost and release the rest. Without usage, charge the full
   reservation (billing unknown). On an error after dispatch, charge the full
   reservation too. Usage above the bound means the bound was wrong: it is
   charged in full and the guard trips, refusing every further request.

Prices: GOWELL_PRICING_JSON = {"<model id>": {"input_per_1m": x, "output_per_1m": y}}.
"""
from __future__ import annotations

import json
import math
import os
import threading
from typing import Any, Dict, List, Optional
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler

MAX_COST_ENV = "GOWELL_MAX_COST"
PRICING_ENV = "GOWELL_PRICING_JSON"
THINKING_ENV = "GOWELL_OUTPUT_LIMIT_INCLUDES_THINKING"

# Conservative allowances for provider framing that LangChain does not hand us
# (role markers, function-declaration formatting, safety settings, ...).
OVERHEAD_TOKENS_PER_REQUEST = 4096
OVERHEAD_TOKENS_PER_MESSAGE = 64
OVERHEAD_TOKENS_PER_TOOL = 256
OUTPUT_LIMIT_KEYS = ("max_output_tokens", "max_tokens", "max_completion_tokens")


class CostGuardRefused(RuntimeError):
    """The request was not sent: its worst-case cost can't be bounded or doesn't fit the budget."""


def _finite(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        return None
    return float(value)


def _dump(obj: Any) -> str:
    if hasattr(obj, "model_dump"):
        obj = obj.model_dump()
    return json.dumps(obj, default=str, ensure_ascii=False, sort_keys=True)


def _non_text(message: Any) -> bool:
    content = getattr(message, "content", None)
    if isinstance(content, str) or content is None:
        return False
    if isinstance(content, list):
        for part in content:
            if isinstance(part, str):
                continue
            if not (isinstance(part, dict) and part.get("type") in ("text", None) and "text" in part):
                return True
        return False
    return True


def input_token_bound(messages: List[List[Any]], invocation_params: Dict[str, Any]) -> int:
    """Upper bound on the input tokens of one request (see module docstring)."""
    flat = [m for batch in (messages or []) for m in batch]
    payload_bytes = sum(len(_dump(m).encode("utf-8")) for m in flat)
    payload_bytes += len(_dump(invocation_params or {}).encode("utf-8"))
    tools = (invocation_params or {}).get("tools") or []
    return (payload_bytes + OVERHEAD_TOKENS_PER_REQUEST + OVERHEAD_TOKENS_PER_MESSAGE * len(flat)
            + OVERHEAD_TOKENS_PER_TOOL * (len(tools) if isinstance(tools, list) else 1))


def output_token_bound(invocation_params: Dict[str, Any], metadata: Optional[Dict[str, Any]] = None) -> Optional[int]:
    """The request's output-token limit. Falls back to LangChain's standard ``ls_max_tokens`` tracing metadata
    (2026-12-04): langchain_groq 1.1.1 sends ``max_tokens`` to the provider but leaves it out of
    ``invocation_params``, so a Groq call could never be bounded and was always refused. Still fail closed: no
    positive integer limit in either place means None (refused)."""
    for key in OUTPUT_LIMIT_KEYS:
        value = (invocation_params or {}).get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value
    value = (metadata or {}).get("ls_max_tokens")
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


def _model_id(metadata: Optional[Dict[str, Any]], invocation_params: Dict[str, Any]) -> Optional[str]:
    name = (metadata or {}).get("ls_model_name") or (invocation_params or {}).get("model")
    if isinstance(name, str) and name:
        return name[len("models/"):] if name.startswith("models/") else name
    return None


class CostGuard(BaseCallbackHandler):
    """Process-wide pre-dispatch cost guard (one ledger for every run in the process)."""

    raise_error = True
    run_inline = True

    _lock = threading.Lock()
    spent = 0.0
    reserved_total = 0.0
    reservations: Dict[str, Dict[str, Any]] = {}
    ledger: List[Dict[str, Any]] = []
    tripped: Optional[str] = None

    def __init__(self, max_cost: float, pricing: Dict[str, Dict[str, Any]], output_limit_includes_thinking: bool):
        cost = _finite(max_cost)
        if cost is None or cost <= 0:
            raise ValueError("max cost must be a positive finite number")
        self.max_cost = cost
        self.pricing = pricing
        self.thinking_confirmed = output_limit_includes_thinking is True

    @classmethod
    def reset(cls) -> None:
        with cls._lock:
            cls.spent, cls.reserved_total, cls.reservations, cls.ledger, cls.tripped = 0.0, 0.0, {}, [], None

    @classmethod
    def remaining(cls, max_cost: float) -> float:
        return max_cost - cls.spent - cls.reserved_total

    # -- before dispatch ---------------------------------------------------------

    def _refuse(self, run_id: UUID, metadata: Optional[Dict[str, Any]], reason: str, **detail: Any) -> None:
        from .callbacks import ModelCallBudget
        ModelCallBudget.uncount(run_id)                     # it was never sent
        ModelCallBudget.record_refusal("cost_guard", metadata)
        CostGuard.ledger.append({"run_id": str(run_id), "event": "refused", "reason": reason, **detail})
        raise CostGuardRefused(f"request not sent: {reason}")

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, invocation_params=None, **kwargs):
        params = invocation_params or kwargs.get("invocation_params") or {}
        if CostGuard.tripped:
            self._refuse(run_id, metadata, f"guard tripped earlier ({CostGuard.tripped})")
        if not self.thinking_confirmed:
            self._refuse(run_id, metadata, "output cost unbounded: the owner has not confirmed that billed thinking "
                                           "tokens are within max_output_tokens")
        if any(_non_text(m) for batch in (messages or []) for m in batch):
            self._refuse(run_id, metadata, "non-text content: input size can't be bounded")
        model = _model_id(metadata, params)
        price = self.pricing.get(model) if model else None
        rate_in = _finite((price or {}).get("input_per_1m"))
        rate_out = _finite((price or {}).get("output_per_1m"))
        # C6: a zero (or negative) price is not an owner-confirmed price; it would make every bound 0.
        if rate_in is None or rate_out is None or rate_in <= 0 or rate_out <= 0:
            self._refuse(run_id, metadata, f"no owner-confirmed price for model {model!r}")
        out_bound = output_token_bound(params, metadata)
        if out_bound is None:
            self._refuse(run_id, metadata, "no max_output_tokens on the request: output can't be bounded")
        in_bound = input_token_bound(messages, params)
        bound = (in_bound * rate_in + out_bound * rate_out) / 1_000_000
        with CostGuard._lock:
            if CostGuard.spent + CostGuard.reserved_total + bound > self.max_cost:
                fits = False
            else:
                fits = True
                CostGuard.reserved_total += bound
                CostGuard.reservations[str(run_id)] = {
                    "model": model, "bound": bound, "in_bound": in_bound, "out_bound": out_bound,
                    "rate_in": rate_in, "rate_out": rate_out}
        if not fits:
            # Evidence of what was bounded: sizes and parameter NAMES only, never values.
            tools = params.get("tools")
            self._refuse(run_id, metadata, f"worst-case cost {bound:.6f} exceeds the remaining budget "
                                           f"{CostGuard.remaining(self.max_cost):.6f}",
                         model=model, in_token_bound=in_bound, out_token_bound=out_bound,
                         messages=sum(len(b) for b in (messages or [])), param_keys=sorted(params),
                         tool_count=len(tools) if isinstance(tools, list) else (1 if tools else 0))
        CostGuard.ledger.append({"run_id": str(run_id), "event": "reserved", "model": model, "bound": bound,
                                 "in_token_bound": in_bound, "out_token_bound": out_bound})

    # -- after dispatch -----------------------------------------------------------

    def _settle(self, run_id: UUID, charge: Optional[float], event: str, **detail: Any) -> None:
        with CostGuard._lock:
            res = CostGuard.reservations.pop(str(run_id), None)
            if res is None:
                return
            CostGuard.reserved_total -= res["bound"]
            if not CostGuard.reservations:
                CostGuard.reserved_total = 0.0          # no float residue once nothing is reserved
            amount = res["bound"] if charge is None else charge
            CostGuard.spent += amount
        CostGuard.ledger.append({"run_id": str(run_id), "event": event, "charged": amount, **detail})

    def on_llm_end(self, response, *, run_id, **kwargs):
        res = CostGuard.reservations.get(str(run_id))
        if res is None:
            return
        usages = [getattr(getattr(g, "message", None), "usage_metadata", None)
                  for gens in response.generations for g in gens]
        usages = [u for u in usages if u]
        if not usages:
            self._settle(run_id, None, "settled_no_usage", note="no usage reported: full reservation charged")
            return
        tokens_in = sum(int(u.get("input_tokens") or 0) for u in usages)
        tokens_out = sum(int(u.get("output_tokens") or 0) for u in usages)
        actual = (tokens_in * res["rate_in"] + tokens_out * res["rate_out"]) / 1_000_000
        if tokens_in > res["in_bound"] or tokens_out > res["out_bound"] or actual > res["bound"]:
            CostGuard.tripped = f"usage above the bound on run {run_id}"
            self._settle(run_id, max(actual, res["bound"]), "bound_exceeded", input_tokens=tokens_in,
                         output_tokens=tokens_out)
            return
        self._settle(run_id, actual, "settled", input_tokens=tokens_in, output_tokens=tokens_out)

    def on_llm_error(self, error, *, run_id, **kwargs):
        # Dispatched (or possibly dispatched) and failed: billing is unknown, keep it all.
        self._settle(run_id, None, "settled_error", error=type(error).__name__)


def cost_guard_from_env() -> Optional[CostGuard]:
    """The guard when GOWELL_MAX_COST is set, else None. A malformed setting raises."""
    raw = os.getenv(MAX_COST_ENV)
    if raw is None or not raw.strip():
        return None
    try:
        max_cost = float(raw)
        pricing = json.loads(os.getenv(PRICING_ENV) or "{}")
    except ValueError:
        raise ValueError(f"{MAX_COST_ENV} / {PRICING_ENV} are malformed") from None
    if not isinstance(pricing, dict):
        raise ValueError(f"{PRICING_ENV} must be a JSON object")
    if "records" in pricing:
        # pricing_registry.py records with effective periods: today's prices (unpriced models stay refused).
        from .pricing_registry import PricingRegistry
        pricing = PricingRegistry.from_obj(pricing).flat()
    thinking = (os.getenv(THINKING_ENV) or "").strip().lower() in {"1", "true", "yes", "on"}
    return CostGuard(max_cost, pricing, thinking)
