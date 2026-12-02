# ai_service/test/agentic/final_eval_v1_support.py
"""Recorder for the final_eval_v1 agent / whole-system scenario tests (evaluation only).

Each scenario test records one observation: what was expected, what was observed, the checks that decided
it, timings and the event/state trace. Results are written ONLY when FINAL_EVAL_RESULTS_DIR is set (the
evaluation run); an ordinary test run writes nothing. A test asserts its checks after recording, so a
failing check is both a failing test and a FAIL row in the results.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


class Recorder:
    def __init__(self, suite: str):
        self.suite = suite
        self.rows = []

    def record(self, scenario_id, *, title, level, dimensions, expected, checks, observed=None, timings_ms=None,
               trace=None, outcome=None, notes=""):
        """checks: {name: bool}. outcome defaults to PASS when every check is True, else FAIL."""
        passed = all(checks.values())
        row = {"scenario_id": scenario_id, "title": title, "execution_level": level, "dimensions": dimensions,
               "expected": expected, "checks": checks, "observed": observed or {},
               "timings_ms": timings_ms or {}, "trace": trace or [],
               "outcome": outcome or ("PASS" if passed else "FAIL"), "all_checks_passed": passed, "notes": notes,
               "result_kind": "MEASURED (offline; scripted agents; no model call)"}
        self.rows.append(row)
        return row

    def write(self):
        out = os.environ.get("FINAL_EVAL_RESULTS_DIR")
        if not out:
            return None
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
        try:
            commit = subprocess.run(["git", "--no-optional-locks", "rev-parse", "HEAD"], cwd=REPO, capture_output=True,
                                    text=True, timeout=20).stdout.strip()
        except Exception:  # pragma: no cover
            commit = "unknown"
        me = Path(__file__)
        doc = {"evaluation_run_id": f"final-eval-v1-{self.suite}-{stamp}", "execution_timestamp": stamp,
               "repository_commit": commit, "suite": self.suite,
               "support_sha256": hashlib.sha256(me.read_bytes()).hexdigest(),
               "environment": {"python": platform.python_version(), "platform": platform.platform(),
                               "GOCARE_DEMO_MODE": "1 (scripted agents)", "POSTGRES_URI": "'' (memory checkpoints)",
                               "network": "blocked at socket layer (non-loopback)", "model_identifier": "none"},
               "n_scenarios": len(self.rows), "scenarios": self.rows}
        path = out / f"{self.suite}_{stamp}.json"
        path.write_text(json.dumps(doc, indent=1, default=str) + "\n", encoding="utf-8")
        return path


class Timer:
    def __init__(self):
        self.ms = {}

    def __call__(self, name, fn, *args, **kwargs):
        t0 = time.perf_counter()
        result = fn(*args, **kwargs)
        self.ms[name] = round((time.perf_counter() - t0) * 1000, 3)
        return result


def brief(events):
    """Event types and planning types only (no payload text), for traces."""
    out = []
    for e in events:
        d = e.get("data") if isinstance(e.get("data"), dict) else {}
        out.append({"type": e.get("type"), "planning_type": d.get("planning_type"),
                    "status": d.get("status"), "n_cards": len(d.get("output") or []) if "output" in d else None})
    return out
