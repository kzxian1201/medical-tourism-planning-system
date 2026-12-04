# ai_service/src/agentic/callbacks.py
"""Per-request run reports.

One JSON file per graph invocation with what ran, how long it took, which
models were called and how many tokens they used. Useful for spotting slow
nodes and cost regressions without LangSmith, and for attaching to eval runs.

Only metadata is recorded. Prompts, model outputs and tool arguments are left
out on purpose: they contain health details and stay out of plain log files.
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler

from .env import PROJECT_ROOT, is_production

logger = logging.getLogger(__name__)

REPORT_DIR = PROJECT_ROOT / "log" / "runs"
TRACKED_PACKAGES = ("langgraph", "langchain-core", "langchain", "langchain-google-genai", "langchain-groq")


def run_reports_enabled() -> bool:
    """On by default in dev, off in production unless asked for."""
    flag = os.getenv("GOCARE_RUN_REPORTS")
    if flag is None:
        return not is_production()
    return flag.strip().lower() in {"1", "true", "yes", "on"}


def _versions() -> Dict[str, str]:
    found = {}
    for name in TRACKED_PACKAGES:
        try:
            found[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            pass
    return found


def _node_path(meta: Dict[str, Any], node: str) -> str:
    """'medical_dept/planner' for a node inside the medical subgraph."""
    namespace = meta.get("langgraph_checkpoint_ns") or ""
    parts = [segment.split(":")[0] for segment in namespace.split("|") if segment]
    return "/".join(parts) if parts else node


UNKNOWN_MODEL = "UNKNOWN"


@dataclass
class _Span:
    name: str
    started: float
    node: Optional[str] = None
    ended: Optional[float] = None
    error: Optional[str] = None

    @property
    def ms(self) -> Optional[int]:
        return None if self.ended is None else round((self.ended - self.started) * 1000)


@dataclass
class _ModelCall(_Span):
    input_tokens: int = 0
    output_tokens: int = 0
    # D-4: where the call was made, e.g. "travel_dept/planner/model", from the
    # LangGraph checkpoint namespace; "planner" alone can't tell the departments apart.
    path: Optional[str] = None
    # D-9: the LangChain run id, so a call is never counted twice when aggregating.
    run_id: Optional[str] = None
    # True when the provider reported token usage for this call.
    usage_reported: bool = False
    # Sprint 2026-12-03 (structured observability). requested_model is what we asked for (ls_model_name);
    # actual_model is only ever what the provider said served the call, else UNKNOWN (never a copy of
    # requested_model). response_id only when the provider supplied one (not a LangChain-generated id).
    provider: Optional[str] = None
    requested_model: Optional[str] = None
    actual_model: str = UNKNOWN_MODEL
    response_id: Optional[str] = None
    # The nth run of the enclosing graph node within this report (for a retried planner node: the attempt
    # seen by this run; a resumed run starts again at 1 - the authoritative count is decisions.retry_detail).
    node_run_seq: Optional[int] = None
    status: str = "running"
    error_category: Optional[str] = None
    # Owner-priced estimate (GOWELL_PRICING_JSON); None when tokens or a price are missing.
    estimated_cost: Optional[float] = None
    cost_basis: Optional[str] = None
    # Master sprint: where the numbers come from. A cost is never provider-reported (no provider reports one).
    usage_source: str = "NOT_AVAILABLE"
    cost_kind: str = "ESTIMATED"
    provider_reported_cost: str = "NOT_AVAILABLE"
    cost_currency: Optional[str] = None
    price_source: Optional[str] = None
    price_verification: Optional[str] = None
    price_effective_from: Optional[str] = None
    # From the model factory's attribution metadata (models_factory.attribution); None for other models.
    role: Optional[str] = None
    registry_status: Optional[str] = None
    construction_fallback: Optional[bool] = None
    runtime_fallback: Optional[bool] = None
    fallback_reason: Optional[str] = None
    # Time to the first streamed token (None when the call did not stream: then ms is the only latency).
    first_token_at: Optional[float] = None

    @property
    def ttft_ms(self) -> Optional[int]:
        return None if self.first_token_at is None else round((self.first_token_at - self.started) * 1000)


# Providers whose LangChain integration fills response_metadata["model_name"] from the server's own field
# (langchain-google-genai: GenerateContentResponse.model_version). langchain-groq copies the requested
# name there, so it is not evidence of the served model.
SERVER_REPORTED_MODEL_PROVIDERS = {"google_genai"}
_LANGCHAIN_ID_PREFIXES = ("lc_run", "run-")


def actual_model_of(message: Any) -> str:
    """The model the provider says served the call, or UNKNOWN."""
    meta = getattr(message, "response_metadata", None) or {}
    name = meta.get("model_name")
    if meta.get("model_provider") in SERVER_REPORTED_MODEL_PROVIDERS and isinstance(name, str) and name.strip():
        return name.strip()
    return UNKNOWN_MODEL


def response_id_of(message: Any) -> Optional[str]:
    """A provider response id, if the message carries one that LangChain did not generate."""
    value = getattr(message, "id", None)
    if isinstance(value, str) and value and not value.startswith(_LANGCHAIN_ID_PREFIXES):
        return value
    return None


def _pricing():
    """The owner-set price table (pricing_registry.py); empty when unset or malformed (never raises)."""
    from .cost_guard import PRICING_ENV
    from .pricing_registry import PricingRegistry
    return PricingRegistry.parse(os.getenv(PRICING_ENV))


def estimate_cost(pricing, call: "_ModelCall", day: Optional[str] = None) -> None:
    """Fill estimated_cost / cost_basis and the price provenance. No usage or no positive finite price: no number.

    `pricing` is a PricingRegistry or the legacy {model: {input_per_1m, output_per_1m}} dict. Token counts are
    provider-reported (usage_metadata) or absent; the cost is always an ESTIMATE (no provider reports a cost).
    """
    from .pricing_registry import PricingRegistry
    registry = pricing if isinstance(pricing, PricingRegistry) else PricingRegistry.from_obj(pricing or {})
    call.usage_source = "provider_reported" if call.usage_reported else "NOT_AVAILABLE"
    if not call.usage_reported:
        call.estimated_cost, call.cost_basis = None, "no_usage_reported"
        return
    if call.actual_model != UNKNOWN_MODEL:
        model, basis = call.actual_model, "actual_model"
    else:
        model, basis = call.requested_model, "requested_model_actual_unknown"
    day = day or datetime.now(timezone.utc).date().isoformat()
    price = registry.price_for(model, day)
    if price is None:
        call.estimated_cost, call.cost_basis = None, "unpriced"
        return
    call.estimated_cost = (call.input_tokens * price.input_per_1m + call.output_tokens * price.output_per_1m) / 1_000_000
    call.cost_basis = basis
    call.cost_currency, call.price_source = price.currency, price.source
    call.price_verification, call.price_effective_from = price.verification, price.effective_from


def model_call_path(metadata: Optional[Dict[str, Any]]) -> Optional[str]:
    """'travel_dept/planner/...' for a model call, from its checkpoint namespace; None if unknown."""
    namespace = (metadata or {}).get("langgraph_checkpoint_ns") or ""
    parts = [segment.split(":")[0] for segment in namespace.split("|") if segment]
    return "/".join(parts) if parts else None


def department_of(path: Optional[str]) -> Optional[str]:
    """The graph department of a model call path ('travel_dept'), or None if it can't be told."""
    head = (path or "").split("/")[0]
    return head if head.endswith("_dept") else None


@dataclass
class RunReport:
    # A keyed reference from the API, not the checkpoint thread id.
    thread_id: str
    started_at: str
    duration_ms: Optional[int] = None
    status: str = "running"
    # What the user got back: "result:plan_finalized", "interrupt:medical_plans", ...
    # Set by the API layer, which is the only place that knows.
    outcome: Optional[str] = None
    error: Optional[str] = None
    nodes: List[Dict[str, Any]] = field(default_factory=list)
    model_calls: List[Dict[str, Any]] = field(default_factory=list)
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    totals: Dict[str, int] = field(default_factory=dict)
    versions: Dict[str, str] = field(default_factory=dict)
    # Why the run ended where it did (decision_trace.py): gate outcomes, codes
    # and counts read from the graph state after the run. Never health details.
    decisions: Dict[str, Any] = field(default_factory=dict)
    # Sprint 2026-12-03: a random id per report (no user data), and the LangChain run id of the outermost run.
    trace_id: str = ""
    workflow_run_id: Optional[str] = None
    schema_version: int = 2


MODEL_CALL_CAP_ENV = "GOWELL_MODEL_CALL_CAP"


class ModelCallBudgetExceeded(RuntimeError):
    """The process has used its whole model-call budget (bounded live evaluation)."""


class ModelCallBudget(BaseCallbackHandler):
    """A hard, process-wide cap on model calls (bounded live evaluation).

    Off unless GOWELL_MODEL_CALL_CAP is set. Every chat-model start is counted
    before the request is sent; the call that would exceed the cap raises
    instead (raise_error makes LangChain propagate it), so the cap can't be
    overrun by retries, fallbacks or tool loops. The run then ends as a failure.
    """

    raise_error = True
    run_inline = True
    used = 0
    # Per-scenario budget (bounded live evaluation): set by begin_scenario().
    scenario_cap: Optional[int] = None
    scenario_used = 0

    def __init__(self, cap: int):
        if isinstance(cap, bool) or not isinstance(cap, int) or cap < 0:
            raise ValueError("model call cap must be a non-negative integer")
        self.cap = cap

    @classmethod
    def begin_scenario(cls, cap: Optional[int]) -> None:
        """Start a new scenario's own budget (None: no per-scenario limit)."""
        if cap is not None and (isinstance(cap, bool) or not isinstance(cap, int) or cap < 0):
            raise ValueError("scenario call cap must be a non-negative integer")
        cls.scenario_cap, cls.scenario_used = cap, 0

    refused = 0      # calls stopped by a cap (evidence that the guard was reached)
    # Every refused call, in order: {"reason": global_cap|scenario_cap|cost_guard|..., "path": ...}.
    refusals: List[Dict[str, Any]] = []
    _last_counted: Optional[UUID] = None

    @classmethod
    def reset(cls) -> None:
        cls.used = cls.refused = cls.scenario_used = 0
        cls.scenario_cap, cls._last_counted, cls.refusals = None, None, []

    @classmethod
    def record_refusal(cls, reason: str, metadata: Optional[Dict[str, Any]]) -> None:
        cls.refused += 1
        cls.refusals.append({"reason": reason, "path": model_call_path(metadata)})

    @classmethod
    def uncount(cls, run_id: UUID) -> None:
        """A later guard (the cost guard) refused this call after it was counted: it was never sent."""
        if cls._last_counted == run_id:
            cls.used -= 1
            cls.scenario_used -= 1
            cls._last_counted = None

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        # Both checks come before the counter moves and before any request is sent.
        if ModelCallBudget.used >= self.cap:
            ModelCallBudget.record_refusal("global_cap", metadata)
            raise ModelCallBudgetExceeded(f"model call cap of {self.cap} reached; no further model call is made")
        if ModelCallBudget.scenario_cap is not None and ModelCallBudget.scenario_used >= ModelCallBudget.scenario_cap:
            ModelCallBudget.record_refusal("scenario_cap", metadata)
            raise ModelCallBudgetExceeded(
                f"scenario call cap of {ModelCallBudget.scenario_cap} reached; no further model call is made")
        ModelCallBudget.used += 1
        ModelCallBudget.scenario_used += 1
        ModelCallBudget._last_counted = run_id

    on_llm_start = on_chat_model_start


def model_call_budget() -> Optional[ModelCallBudget]:
    """The cap handler when GOWELL_MODEL_CALL_CAP is set, else None."""
    raw = os.getenv(MODEL_CALL_CAP_ENV)
    if raw is None or not raw.strip():
        return None
    return ModelCallBudget(int(raw.strip()))


class RunReportHandler(BaseCallbackHandler):
    """Collects timing and token usage for one graph invocation.

    Create a new handler per request and pass it in the run config's
    `callbacks`. The report is written when the outermost run finishes.
    """

    # Bookkeeping only, so run on the caller's thread and keep event order.
    run_inline = True

    def __init__(self, thread_id: str, out_dir: Path = REPORT_DIR):
        self.thread_id = thread_id
        self.out_dir = Path(out_dir)
        self.report = RunReport(thread_id=thread_id, started_at=datetime.now(timezone.utc).isoformat(),
                                trace_id=uuid.uuid4().hex)
        self.path: Optional[Path] = None
        self._root: Optional[UUID] = None
        self._t0 = time.perf_counter()
        self._nodes: Dict[UUID, _Span] = {}
        self._models: Dict[UUID, _ModelCall] = {}
        self._tools: Dict[UUID, _Span] = {}
        self._node_ns: Dict[str, int] = {}          # node checkpoint namespace -> run sequence of its path
        self._node_seq: Dict[str, int] = {}         # node path -> runs seen so far
        self._pricing = _pricing()

    # -- graph nodes -------------------------------------------------------

    def on_chain_start(self, serialized, inputs, *, run_id, parent_run_id=None, metadata=None, **kwargs):
        if self._root is None and parent_run_id is None:
            self._root = run_id
            self.report.workflow_run_id = str(run_id)
            return
        meta = metadata or {}
        node = meta.get("langgraph_node")
        # A node's own run is the one named after it; inner chains share the
        # metadata but have other names.
        if node and kwargs.get("name") == node:
            path = _node_path(meta, node)
            self._nodes[run_id] = _Span(name=path, started=time.perf_counter())
            self._node_seq[path] = self._node_seq.get(path, 0) + 1
            namespace = meta.get("langgraph_checkpoint_ns") or ""
            if namespace:
                self._node_ns[namespace] = self._node_seq[path]

    def on_chain_end(self, outputs, *, run_id, **kwargs):
        if run_id == self._root:
            self._finish("completed")
        elif run_id in self._nodes:
            self._nodes[run_id].ended = time.perf_counter()

    def on_chain_error(self, error, *, run_id, **kwargs):
        if run_id == self._root:
            # interrupt() inside a node surfaces here as GraphInterrupt.
            paused = type(error).__name__ in {"GraphInterrupt", "NodeInterrupt"}
            # The type only: an error message can quote the user's text.
            self._finish("paused" if paused else "failed", None if paused else type(error).__name__)
        elif run_id in self._nodes:
            span = self._nodes[run_id]
            span.ended, span.error = time.perf_counter(), type(error).__name__

    # -- model calls -------------------------------------------------------

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        meta = metadata or {}
        model = meta.get("ls_model_name") or (serialized or {}).get("name") or "unknown"
        self._models[run_id] = _ModelCall(name=model, node=meta.get("langgraph_node"), started=time.perf_counter(),
                                          path=model_call_path(meta), run_id=str(run_id),
                                          provider=meta.get("ls_provider"), requested_model=model,
                                          node_run_seq=self._enclosing_seq(meta.get("langgraph_checkpoint_ns")),
                                          role=meta.get("gowell_role"),
                                          registry_status=meta.get("gowell_registry_status"),
                                          construction_fallback=meta.get("gowell_construction_fallback"),
                                          runtime_fallback=meta.get("gowell_runtime_fallback"),
                                          fallback_reason=meta.get("gowell_fallback_reason"))

    def _enclosing_seq(self, namespace: Optional[str]) -> Optional[int]:
        """Run sequence of the innermost recorded node whose namespace contains this call."""
        if not namespace:
            return None
        best, best_len = None, -1
        for node_ns, seq in self._node_ns.items():
            if (namespace == node_ns or namespace.startswith(node_ns + "|")) and len(node_ns) > best_len:
                best, best_len = seq, len(node_ns)
        return best

    def on_llm_new_token(self, token, *, run_id, **kwargs):
        call = self._models.get(run_id)
        if call is not None and call.first_token_at is None:
            call.first_token_at = time.perf_counter()

    def on_llm_end(self, response, *, run_id, **kwargs):
        call = self._models.get(run_id)
        if call is None:
            return
        call.ended = time.perf_counter()
        call.status = "ok"
        for generations in response.generations:
            for gen in generations:
                message = getattr(gen, "message", None)
                usage = getattr(message, "usage_metadata", None) or {}
                if usage:
                    call.usage_reported = True
                call.input_tokens += usage.get("input_tokens", 0)
                call.output_tokens += usage.get("output_tokens", 0)
                served = actual_model_of(message)
                if served != UNKNOWN_MODEL:
                    call.actual_model = served
                call.response_id = call.response_id or response_id_of(message)
        try:
            estimate_cost(self._pricing, call)
        except Exception:  # an estimate must never break a request
            call.estimated_cost, call.cost_basis = None, "estimate_failed"

    def on_llm_error(self, error, *, run_id, **kwargs):
        call = self._models.get(run_id)
        if call is not None:
            call.ended, call.error = time.perf_counter(), type(error).__name__
            call.status = "error"
            try:
                from .graph.retry_classification import classify
                call.error_category = classify(error).reason.value
            except Exception:  # classification must never break the request
                call.error_category = "unknown"

    # -- tools -------------------------------------------------------------

    def on_tool_start(self, serialized, input_str, *, run_id, metadata=None, **kwargs):
        name = (serialized or {}).get("name") or kwargs.get("name") or "unknown"
        self._tools[run_id] = _Span(name=name, node=(metadata or {}).get("langgraph_node"), started=time.perf_counter())

    def on_tool_end(self, output, *, run_id, **kwargs):
        if run_id in self._tools:
            self._tools[run_id].ended = time.perf_counter()

    def on_tool_error(self, error, *, run_id, **kwargs):
        if run_id in self._tools:
            span = self._tools[run_id]
            span.ended, span.error = time.perf_counter(), type(error).__name__

    # -- output ------------------------------------------------------------

    def record_outcome(self, outcome: str, decisions: Optional[Dict[str, Any]] = None) -> None:
        self.report.outcome = outcome
        if decisions is not None:
            self.report.decisions = decisions
        if self.path is not None:
            self._write()

    @staticmethod
    def _row(span: _Span) -> Dict[str, Any]:
        row = {"name": span.name, "ms": span.ms}
        if span.node:
            row["node"] = span.node
        if span.error:
            row["error"] = span.error
        if isinstance(span, _ModelCall):
            row.update(input_tokens=span.input_tokens, output_tokens=span.output_tokens, path=span.path,
                       run_id=span.run_id, usage_reported=span.usage_reported, provider=span.provider,
                       requested_model=span.requested_model, actual_model=span.actual_model,
                       response_id=span.response_id, node_run_seq=span.node_run_seq, status=span.status,
                       error_category=span.error_category, estimated_cost=span.estimated_cost,
                       cost_basis=span.cost_basis, usage_source=span.usage_source, cost_kind=span.cost_kind,
                       provider_reported_cost=span.provider_reported_cost, cost_currency=span.cost_currency,
                       price_source=span.price_source, price_verification=span.price_verification,
                       price_effective_from=span.price_effective_from, role=span.role, registry_status=span.registry_status,
                       construction_fallback=span.construction_fallback,
                       runtime_fallback=span.runtime_fallback, fallback_reason=span.fallback_reason,
                       ttft_ms=span.ttft_ms)
        return row

    def _finish(self, status: str, error: Optional[str] = None) -> None:
        r = self.report
        r.status, r.error = status, error
        r.duration_ms = round((time.perf_counter() - self._t0) * 1000)
        r.nodes = [self._row(s) for s in self._nodes.values()]
        r.model_calls = [self._row(s) for s in self._models.values()]
        r.tool_calls = [self._row(s) for s in self._tools.values()]
        r.totals = {
            "model_calls": len(self._models),
            "tool_calls": len(self._tools),
            "input_tokens": sum(c.input_tokens for c in self._models.values()),
            "output_tokens": sum(c.output_tokens for c in self._models.values()),
        }
        priced = [c.estimated_cost for c in self._models.values() if c.estimated_cost is not None]
        # Only a complete sum is a total; a partial one would understate the cost.
        r.totals["estimated_cost"] = (sum(priced) if self._models and len(priced) == len(self._models) else None)
        r.versions = _versions()
        self._write()

    def _write(self) -> None:
        try:
            day = self.report.started_at[:10]
            # HHMMSS plus microseconds: several runs of one session (each pause
            # is its own run) can start within the same second, and must not
            # overwrite each other's report (WS-E).
            stamp = self.report.started_at[11:26].replace(":", "").replace(".", "-")
            folder = self.out_dir / day
            folder.mkdir(parents=True, exist_ok=True)
            safe_thread = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in self.thread_id)[:64]
            self.path = folder / f"{stamp}-{safe_thread}.json"
            self.path.write_text(json.dumps(asdict(self.report), indent=2), encoding="utf-8")
        except OSError:
            # A missing report must never break a user's request.
            logger.exception("Could not write run report")
