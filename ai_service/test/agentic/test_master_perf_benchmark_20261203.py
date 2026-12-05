# ai_service/test/agentic/test_master_perf_benchmark_20261203.py
"""Repeatable performance benchmark (master sprint 2026-12-03): MOCK execution only.

The real FastAPI app and graph in process, scripted agents (GOCARE_DEMO_MODE), network blocked, run reports on.
Measures what this mode can measure: request latency per step, workflow latency, node latency and tool latency
from the run reports, cold (first journey in the process) vs warm. Model-call latency, time to first token,
tokens and cost are NOT AVAILABLE in this mode (no model is called) and are reported as such, never as zero.

Results are written only when MASTER_EVAL_RESULTS_DIR is set.
"""
from __future__ import annotations

import json
import os
import statistics
import time
from pathlib import Path

import pytest

from fastapi.testclient import TestClient

from ai_service.src.agentic.demo import scenario
from test_e5a_workflow import (  # noqa: F401  (fixtures)
    api, choose, demo_env, guards, new_session, no_network, real_model_paths, send,
)
from test_ws_f_e2e_acceptance import load_reports, reports  # noqa: F401  (fixture)

N = 30
WARN_N = 20   # below this many samples a p95 is not reported as meaningful



@pytest.fixture(autouse=True)
def evaluation_rate_limits(monkeypatch):
    """2026-12-05: a benchmark client sends runs faster than the per-user demo limits (ai_service/src/rate_limit.py);
    it gets the evaluation harness's documented rates. The limits themselves: test_rate_limit_20261205.py."""
    from ai_service.evaluation.live_bounded_v1.harness import EVALUATION_RATE_LIMITS
    for name, value in EVALUATION_RATE_LIMITS.items():
        monkeypatch.setenv(name, value)

def pct(values):
    s = sorted(values)
    if not s:
        return {"n": 0, "p50_ms": None, "p90_ms": None, "p95_ms": None, "max_ms": None}
    return {"n": len(s), "p50_ms": round(statistics.median(s), 3),
            "p90_ms": round(s[max(0, -(-90 * len(s) // 100) - 1)], 3) if len(s) >= WARN_N else None,
            "p95_ms": round(s[max(0, -(-95 * len(s) // 100) - 1)], 3) if len(s) >= WARN_N else None,
            "max_ms": round(s[-1], 3),
            **({} if len(s) >= WARN_N else {"warning": f"n={len(s)} < {WARN_N}: p95 not reported"})}


def test_mock_performance_benchmark(api, guards, reports):
    steps = {"medical": [], "travel": [], "logistics": [], "finalize": []}
    journeys, finalized = [], 0
    with TestClient(api) as client:
        for _ in range(N):
            s = new_session()
            t0 = time.perf_counter()
            for name, call in (("medical", lambda: send(client, s, scenario.DEMO_REQUEST)),
                               ("travel", lambda: choose(client, s, "demo-med-1")),
                               ("logistics", lambda: choose(client, s, "demo-htl-1")),
                               ("finalize", lambda: choose(client, s, "demo-diet-1"))):
                t = time.perf_counter()
                events = call()
                steps[name].append((time.perf_counter() - t) * 1000)
            journeys.append((time.perf_counter() - t0) * 1000)
            finalized += events[-1]["type"] == "result" and events[-1]["data"]["status"] == "plan_finalized"

    runs = load_reports(reports)
    nodes, tools, model_calls = {}, {}, []
    for run in runs:
        for row in run.get("nodes", []):
            if row.get("ms") is not None:
                nodes.setdefault(row["name"], []).append(row["ms"])
        for row in run.get("tool_calls", []):
            if row.get("ms") is not None:
                tools.setdefault(row["name"], []).append(row["ms"])
        model_calls += run.get("model_calls", [])

    assert finalized == N
    assert guards[0] == [] and guards[1] == []          # no network, no model path
    assert model_calls == []                            # scripted agents: no model call can be timed
    assert runs and all(r.get("trace_id") for r in runs)

    result = {
        "benchmark": "master_perf_benchmark_v1", "execution_mode": "MOCK (scripted agents, in-process, no network)",
        "date": os.environ.get("MASTER_EVAL_DATE", "unset"), "n_journeys": N, "finalized": finalized,
        "journey_ms": pct(journeys), "journey_cold_ms": round(journeys[0], 3), "journey_warm_ms": pct(journeys[1:]),
        "request_ms_per_step": {k: pct(v) for k, v in steps.items()},
        "node_ms": {k: pct(v) for k, v in sorted(nodes.items())},
        "tool_ms": {k: pct(v) for k, v in sorted(tools.items())},
        "n_run_reports": len(runs),
        "model_call_latency": "NOT_AVAILABLE (no model call in MOCK mode)",
        "time_to_first_token": "NOT_AVAILABLE (no model call in MOCK mode)",
        "tokens": "NOT_AVAILABLE (no model call in MOCK mode)",
        "cost": "NOT_AVAILABLE (no model call; no prices configured)",
        "retrieval": "cached in-process SQLite KB; no uncached/remote retrieval in this mode",
        "caveat": "Latency of the orchestration, guards, tools and API only; a live model adds seconds per call.",
    }
    out = os.environ.get("MASTER_EVAL_RESULTS_DIR")
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / "perf_benchmark_mock.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
