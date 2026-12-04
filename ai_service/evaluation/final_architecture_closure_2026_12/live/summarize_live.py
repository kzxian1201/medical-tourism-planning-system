"""Summarise the live LLM experiments A/B and the live Judge (final architecture sprint, 2026-12-04).

Reads the harness outputs (live/A, live/B: live_pass_results.json) and the judge ledger; the provider's HTTP status per
failed call is taken from the app log lines named on the command line (status codes and Google's public status
strings only; no request content, no credential). Writes live/live_summary_2026-12-04.json.

Usage (repository root):
  python -m ai_service.evaluation.final_architecture_closure_2026_12.live.summarize_live --log-a <app log> --log-b <app log>
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path

LIVE = Path(__file__).resolve().parent
STATUS = re.compile(r"(?:ServerError|ClientError|ChatGoogleGenerativeAIError)[^\n]{0,120}?\b(4\d\d|5\d\d)\b[^\n]{0,40}"
                    r"?(?:\"status\": \"([A-Z_]+)\"|Too Many Requests|Service Unavailable|Gateway Timeout)?")


def _pct(values, q):
    if not values:
        return None
    values = sorted(values)
    return values[min(len(values) - 1, int(round(q * (len(values) - 1))))]


def _log_codes(path: str | None) -> dict:
    if not path or not Path(path).exists():
        return {"available": False}
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    codes = Counter(m.group(1) for m in re.finditer(r"(?:ServerError|ChatGoogleGenerativeAIError|ClientError): [^\n]*?"
                                                    r"\b(4\d\d|5\d\d)\b", text))
    reasons = Counter(m.group(1) for m in re.finditer(r'"status": "([A-Z_]+)"', text))
    return {"available": True, "http_status_counts_in_log_lines": dict(codes),
            "provider_status_strings": dict(reasons),
            "note": "counts of provider error lines in the app log (an exception can be logged more than once)"}


def experiment(name: str, log: str | None) -> dict:
    path = LIVE / name / "live_pass_results.json"
    if not path.exists():
        return {"status": "NOT_RUN"}
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = [m for r in data["results"] for m in r.get("model_rows", [])]
    ok = [m for m in rows if m.get("status") != "error"]
    errs = Counter(m.get("error") for m in rows if m.get("status") == "error")
    by_model = Counter(m.get("name") for m in rows)
    ok_ms = [m["ms"] for m in ok if isinstance(m.get("ms"), (int, float))]
    tokens_in = sum(int(m.get("input_tokens") or 0) for m in ok)
    tokens_out = sum(int(m.get("output_tokens") or 0) for m in ok)
    settled = [e for e in data.get("cost_guard_ledger", []) if e.get("event") in ("settled", "bound_exceeded")]
    settled_err = [e for e in data.get("cost_guard_ledger", []) if e.get("event") == "settled_error"]
    return {
        "planner_model": sorted(by_model),
        "coverage": data["coverage"],
        "run_statuses": [(r["scenario"], r["repeat"], r["status"]) for r in data["results"]],
        "model_calls": {"total": len(rows), "succeeded": len(ok), "failed": len(rows) - len(ok),
                        "failed_by_exception": dict(errs), "by_model": dict(by_model)},
        "provider_errors_from_log": _log_codes(log),
        "latency_ms_successful_calls": {"n": len(ok_ms), "p50": _pct(ok_ms, 0.5), "p95": _pct(ok_ms, 0.95),
                                        "max": max(ok_ms) if ok_ms else None},
        "tokens_reported_by_provider": {"input": tokens_in, "output": tokens_out,
                                        "calls_with_usage": sum(bool(m.get("usage_reported")) for m in ok)},
        "cost": {"usage_based_usd": round(sum(e.get("charged", 0.0) for e in settled), 6),
                 "guard_charged_usd_incl_failed_calls_at_worst_case": round(data.get("cost_guard_spent", 0.0), 6),
                 "note": "failed calls are charged at their worst-case reservation by design (conservative); "
                         "provider usage for failed calls was not reported",
                 "failed_calls_charged_at_bound": len(settled_err)},
        "overall_cost_from_harness": data.get("overall_cost"),
    }


def judge() -> dict:
    ledger = LIVE / "judge" / "judge_live_cost_ledger_2026-12-04.json"
    report = LIVE / "judge" / "independent_eval_v2_live_2026-12-04.json"
    if not ledger.exists():
        return {"status": "NOT_RUN"}
    led, rep = json.loads(ledger.read_text(encoding="utf-8")), json.loads(report.read_text(encoding="utf-8"))
    return {"attempts": {"1": "14/14 refused by the cost guard before dispatch (Groq limit not visible; fixed)",
                         "2": "5 settled, 9 Groq HTTP 429 (rate limit) -> unavailable, never PASS",
                         "3": "paced 20 s between calls; 14/14 settled"},
            "agreement": rep["agreement"], "human_review": rep.get("human_review"),
            "calls_settled": led["calls_settled"], "input_tokens": led["input_tokens"],
            "output_tokens": led["output_tokens"], "cost_usd": led["cost_usd_estimated"], "wall_ms": led["wall_ms"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log-a")
    ap.add_argument("--log-b")
    a = ap.parse_args()
    out = {"A_primary_gemini-3.8-flash": experiment("A", a.log_a),
           "B_secondary_gemini-3.6-flash": experiment("B", a.log_b), "judge_groq_gpt-oss-120b": judge()}
    (LIVE / "live_summary_2026-12-04.json").write_text(json.dumps(out, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
