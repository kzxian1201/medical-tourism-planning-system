"""Summarise the 2026-12-05 live passes (reuses the 2026-12-04 summariser on a different folder).

Usage (repository root): python -m ai_service.evaluation.master_completion_2026_12_05.live.summarize P1 [P2 ...]
"""
import json, sys
from pathlib import Path
from ai_service.evaluation.final_architecture_closure_2026_12.live import summarize_live as s

HERE = Path(__file__).resolve().parent
s.LIVE = HERE


def detail(name):
    d = json.loads((HERE / name / "live_pass_results.json").read_text(encoding="utf-8"))
    rows = []
    for r in d.get("results", []):
        fails = [f'{c["assertion"]}: {c.get("detail")}' for c in r.get("checks", []) if c.get("result") == "FAIL"]
        unc = [c["assertion"] for c in r.get("checks", []) if c.get("result") == "UNCERTAIN"]
        rows.append({"scenario": r.get("scenario"), "run": r.get("repeat"), "status": r.get("status"),
                     "reason": r.get("reason"), "failed_checks": fails, "uncertain_checks": unc,
                     "counts": r.get("counts")})
    return {"kb_mode": d.get("kb_mode"), "runs": rows, "cost_guard_spent": d.get("cost_guard_spent")}


if __name__ == "__main__":
    out = {}
    for name in sys.argv[1:]:
        out[name] = {"summary": s.experiment(name, None), "detail": detail(name)}
    (HERE / "live_summary_2026-12-05.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    for name, v in out.items():
        sm = v["summary"]
        print(name, v["detail"]["kb_mode"], sm.get("planner_model"), sm["model_calls"]["total"], "calls,",
              sm["model_calls"]["succeeded"], "ok", sm["coverage"]["run_status_counts"],
              "p50", sm["latency_ms_successful_calls"]["p50"], "tokens", sm["tokens_reported_by_provider"],
              "usd", sm["cost"])
        for r in v["detail"]["runs"]:
            print("  ", r["scenario"], r["run"], r["status"], "FAIL:", r["failed_checks"], "UNC:", r["uncertain_checks"], (r["reason"] or "")[:80])
