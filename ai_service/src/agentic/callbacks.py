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


@dataclass
class RunReport:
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
        self.report = RunReport(thread_id=thread_id, started_at=datetime.now(timezone.utc).isoformat())
        self.path: Optional[Path] = None
        self._root: Optional[UUID] = None
        self._t0 = time.perf_counter()
        self._nodes: Dict[UUID, _Span] = {}
        self._models: Dict[UUID, _ModelCall] = {}
        self._tools: Dict[UUID, _Span] = {}

    # -- graph nodes -------------------------------------------------------

    def on_chain_start(self, serialized, inputs, *, run_id, parent_run_id=None, metadata=None, **kwargs):
        if self._root is None and parent_run_id is None:
            self._root = run_id
            return
        meta = metadata or {}
        node = meta.get("langgraph_node")
        # A node's own run is the one named after it; inner chains share the
        # metadata but have other names.
        if node and kwargs.get("name") == node:
            self._nodes[run_id] = _Span(name=_node_path(meta, node), started=time.perf_counter())

    def on_chain_end(self, outputs, *, run_id, **kwargs):
        if run_id == self._root:
            self._finish("completed")
        elif run_id in self._nodes:
            self._nodes[run_id].ended = time.perf_counter()

    def on_chain_error(self, error, *, run_id, **kwargs):
        if run_id == self._root:
            # interrupt() inside a node surfaces here as GraphInterrupt.
            paused = type(error).__name__ in {"GraphInterrupt", "NodeInterrupt"}
            self._finish("paused" if paused else "failed", None if paused else repr(error))
        elif run_id in self._nodes:
            span = self._nodes[run_id]
            span.ended, span.error = time.perf_counter(), type(error).__name__

    # -- model calls -------------------------------------------------------

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        meta = metadata or {}
        model = meta.get("ls_model_name") or (serialized or {}).get("name") or "unknown"
        self._models[run_id] = _ModelCall(name=model, node=meta.get("langgraph_node"), started=time.perf_counter())

    def on_llm_end(self, response, *, run_id, **kwargs):
        call = self._models.get(run_id)
        if call is None:
            return
        call.ended = time.perf_counter()
        for generations in response.generations:
            for gen in generations:
                usage = getattr(getattr(gen, "message", None), "usage_metadata", None) or {}
                call.input_tokens += usage.get("input_tokens", 0)
                call.output_tokens += usage.get("output_tokens", 0)

    def on_llm_error(self, error, *, run_id, **kwargs):
        call = self._models.get(run_id)
        if call is not None:
            call.ended, call.error = time.perf_counter(), type(error).__name__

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

    def record_outcome(self, outcome: str) -> None:
        self.report.outcome = outcome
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
            row.update(input_tokens=span.input_tokens, output_tokens=span.output_tokens)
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
        r.versions = _versions()
        self._write()

    def _write(self) -> None:
        try:
            day = self.report.started_at[:10]
            stamp = self.report.started_at[11:19].replace(":", "")
            folder = self.out_dir / day
            folder.mkdir(parents=True, exist_ok=True)
            safe_thread = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in self.thread_id)[:64]
            self.path = folder / f"{stamp}-{safe_thread}.json"
            self.path.write_text(json.dumps(asdict(self.report), indent=2), encoding="utf-8")
        except OSError:
            # A missing report must never break a user's request.
            logger.exception("Could not write run report")
