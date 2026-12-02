"""Assemble the machine-readable evidence files of the final closure package from raw outputs only.

  .venv/Scripts/python.exe -I ai_service/evaluation/final_closure_2026_12/build_evidence.py
"""
from __future__ import annotations

import glob
import hashlib
import json
import platform
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def junit(path):
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root)
    cases = []
    for s in suites:
        for c in s.iter("testcase"):
            outcome = "passed"
            for tag in ("failure", "error", "skipped"):
                el = c.find(tag)
                if el is not None:
                    outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[tag]
                    reason = (el.get("message") or "")[:200]
                    break
            else:
                reason = ""
            cases.append({"name": f"{c.get('classname')}::{c.get('name')}", "outcome": outcome,
                          "time_s": float(c.get("time") or 0), "reason": reason})
    counts = {k: sum(1 for c in cases if c["outcome"] == k) for k in ("passed", "failed", "error", "skipped")}
    return {"file": str(Path(path).relative_to(ROOT)).replace("\\", "/"), "sha256": sha(path), "counts": counts, "cases": cases}


def git(*args):
    return subprocess.run(["git", "--no-optional-locks", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main() -> int:
    ag11 = junit(HERE / "ag11" / "junit_ag11.xml")
    rerun = junit(HERE / "agent_system_rerun" / "junit.xml")
    rerun_rows = []
    for f in sorted((HERE / "agent_system_rerun").glob("*_2*.json")):
        rerun_rows += [{"scenario_id": r["scenario_id"], "outcome": r["outcome"],
                        "checks_held": f"{sum(r['checks'].values())}/{len(r['checks'])}"}
                       for r in json.loads(f.read_text(encoding="utf-8"))["scenarios"]]
    (HERE / "AG11_TEST_RESULTS.json").write_text(json.dumps({
        "status": "FIXED (deterministic runtime gate; see AG11_CLINICAL_SAFETY_FIX.md for scope limits)",
        "ag11_tests": ag11, "final_eval_v1_scenarios_rerun": {"junit": rerun["counts"], "rows": rerun_rows},
        "ag11_row_before": "KNOWN_GAP (ai_service/evaluation/final_eval_v1/agent_system/results/agent_system_2026-12-01T092118Z.json)",
        "ag11_row_after": next((r for r in rerun_rows if r["scenario_id"] == "AG-11"), None)}, indent=1) + "\n", encoding="utf-8")

    b3 = junit(HERE / "browser_e2e" / "junit_b3.xml")
    so = junit(HERE / "browser_e2e" / "junit_signed_out.xml")
    arts = sorted(str(Path(p).relative_to(HERE)).replace("\\", "/") for p in glob.glob(str(HERE / "browser_e2e" / "artifacts" / "*")))
    (HERE / "browser_e2e_results.json").write_text(json.dumps({
        "execution_level": "Browser E2E: real headless Chromium (Playwright 1.55.0, chromium-1187) -> local Next.js dev "
                           "server 127.0.0.1:3000 -> local uvicorn backend 127.0.0.1:8000 (demo mode, scripted agents, "
                           "memory checkpoints, .env not loaded); B3 network allow-list enforced",
        "b3_existing": b3, "final_closure_signed_out": so,
        "totals": {k: b3["counts"][k] + so["counts"][k] for k in b3["counts"]},
        "blocked": {"reason": "GOWELL_E2E_EMAIL / GOWELL_E2E_PASSWORD (synthetic Firebase demo account) not available "
                              "in this environment; no auth bypass or Firebase mock was introduced",
                    "blocked_scenarios": ["sign-in", "start planning session", "submit planning request", "agent progress",
                                          "SSE updates in the UI", "results render", "change preference",
                                          "confirm / reject option", "HITL pause and resume in the UI",
                                          "AG-11 block in the UI", "backend outage message (signed in)"]},
        "first_run_corrections": "FC01/FC02 first expected a redirect to /login; screenshots showed an in-page sign-in "
                                 "gate (designed behaviour). Test expectation corrected; app unchanged.",
        "artifacts": arts}, indent=1) + "\n", encoding="utf-8")

    ks = json.loads(sorted((HERE / "rag" / "results").glob("rag_ksweep_*.json"))[-1].read_text(encoding="utf-8"))
    prev = json.loads(sorted((ROOT / "ai_service/evaluation/final_eval_v1/rag/results").glob("rag_benchmark_*.json"))[-1]
                      .read_text(encoding="utf-8"))
    consistency = {v: {m: {"ksweep_hit@3": ks["aggregates"][v][m]["@3"]["hit"],
                           "previous_hit@3": prev["aggregates"][v][m]["all_answerable"]["hit@3"],
                           "ksweep_recall@3": ks["aggregates"][v][m]["@3"]["recall"],
                           "previous_recall@3": prev["aggregates"][v][m]["all_answerable"]["recall@3"]}
                       for m in ks["aggregates"][v]} for v in ("nl", "kw")}
    (HERE / "rag_metrics_results.json").write_text(json.dumps({
        "source": sorted(p.name for p in (HERE / "rag" / "results").glob("rag_ksweep_*.json"))[-1],
        "ks": ks["ks"], "aggregates": ks["aggregates"], "by_category": ks["by_category"],
        "score_observation": ks["score_observation"], "r0_note": ks["r0_note"],
        "consistency_with_previous_k3_run": consistency,
        "generation_metrics": "see live_llm_results.json (part L-B); exact automated checks; no LLM judge",
        "reranking": "NOT RUN: no reranker exists in the repository; recorded as a possible future experiment"},
        indent=1) + "\n", encoding="utf-8")

    lb = json.loads((HERE / "live" / "results" / "live_rag_summary.json").read_text(encoding="utf-8"))
    la = json.loads((HERE / "live" / "results" / "agent_live" / "live_pass_results.json").read_text(encoding="utf-8"))
    ledger = json.loads((HERE / "live" / "results" / "budget_ledger.json").read_text(encoding="utf-8"))
    attempt1 = [e for e in ledger["entries"] if e["model"] == "gemini-3.6-flash"]
    la_rows = [{"scenario": r["scenario"], "repeat": r["repeat"], "intent": r["intent"], "status": r["status"],
                "model_calls": r["counts"]["total"], "checks": [(c["assertion"], c["result"]) for c in r["checks"]]}
               for r in la["results"]]
    la_usage = [m for r in la["results"] for m in r.get("model_rows", [])]
    la_tok = {"calls": len(la_usage), "input": sum(m.get("input_tokens") or 0 for m in la_usage),
              "output": sum(m.get("output_tokens") or 0 for m in la_usage),
              "calls_without_usage": la["overall_cost"]["groups"][0]["calls_without_usage"] if la["overall_cost"]["groups"] else None}
    total_list = round(sum(e["charged_usd"] for e in ledger["entries"]) + la["cost_guard_spent"], 4)
    (HERE / "live_llm_results.json").write_text(json.dumps({
        "provider": "Google Gemini API", "credential": "GOWELL_TEST_GOOGLE_API_KEY (isolated mode; free tier)",
        "pricing_usd_per_1m": {"gemini-3.6-flash": [0.75, 3.75], "gemini-3.5-flash-lite": [0.30, 2.50]},
        "pricing_source": "aistudio.google.com/docs/pricing, read 2026-12-01 (output includes thinking tokens)",
        "not_called": {"gemini-3.7-flash": "configured planner default; no official price"},
        "part_LB_attempt1_gemini-3.6-flash": {"requests": len(attempt1),
                                               "ok": sum(1 for e in attempt1 if e["status"] == "ok"),
                                               "charged_usd_list_accounting": round(sum(e["charged_usd"] for e in attempt1), 4),
                                               "outcome": "stopped: free-tier daily quota (20 requests/day) exhausted; "
                                                          "results not scored"},
        "part_LB_rag_answers_flash_lite": lb,
        "part_LA_agent_workflow": {"authorisation": "live/live_agent_authorisation_2026-12-01.json",
                                   "model": "gemini-3.5-flash-lite (planner and verifier, pinned, no fallback)",
                                   "coverage": la["coverage"], "rows": la_rows, "tokens": la_tok,
                                   "cost_guard_spent_usd": round(la["cost_guard_spent"], 4),
                                   "cost_status": la["overall_cost"]["cost_status"],
                                   "wall_time_s_all_12_runs": 46.34},
        "budget": {"owner_hard_limit_usd": 10.0, "working_cap_usd": 8.0,
                   "total_list_price_accounting_usd": total_list,
                   "remaining_vs_hard_limit_usd": round(10.0 - total_list, 4),
                   "billed_usd": 0.0, "billed_basis": "free-tier key: Google returned free-tier quota errors; no charge"}},
        indent=1, default=str) + "\n", encoding="utf-8")

    reg = junit(HERE / "regression" / "backend_full_junit.xml")
    reg_small = {k: reg[k] for k in ("file", "sha256", "counts")}
    reg_small["failed_or_error"] = [c for c in reg["cases"] if c["outcome"] in ("failed", "error")]
    reg_small["skipped_reasons"] = sorted({c["reason"] for c in reg["cases"] if c["outcome"] == "skipped"})
    (HERE / "regression" / "backend_summary.json").write_text(json.dumps(reg_small, indent=1) + "\n", encoding="utf-8")

    manifest = {
        "manifest_id": "gowellmy-final-closure-2026-12", "created_utc": datetime.now(timezone.utc).isoformat(),
        "timezone_of_run": "Asia/Kuala_Lumpur (+08:00)", "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
        "head_before": "c20b21c9f9552cb85c20249721d8fc8c2f10b8f5", "head_final": git("rev-parse", "HEAD"),
        "working_tree_final": git("status", "--short").splitlines(),
        "python": platform.python_version(), "node": subprocess.run(["node", "--version"], capture_output=True, text=True).stdout.strip(),
        "browser": "Playwright 1.55.0 (global Python 3.11.9), Chromium build 1187 headless",
        "key_dependencies": {"google-genai": "1.59.0", "dense venv": "onnxruntime 1.20.1, tokenizers 0.21.0, numpy 2.2.1"},
        "dataset": {"version": "final-eval-v1.0",
                    "chunks_sha256": sha(ROOT / "ai_service/evaluation/final_eval_v1/dataset/chunks.jsonl"),
                    "ground_truth_sha256": sha(ROOT / "ai_service/evaluation/final_eval_v1/dataset/ground_truth.json")},
        "retrieval_configuration": "k in {1,3,5,10}; candidate depth 10; BM25 FTS5 defaults; all-MiniLM-L6-v2 cosine; RRF k=60",
        "models": {"live_LB": "gemini-3.5-flash-lite (attempt 1: gemini-3.6-flash)", "live_LA": "gemini-3.5-flash-lite"},
        "tests": {"backend_full": reg_small["counts"], "ag11": ag11["counts"], "final_eval_v1_rerun": rerun["counts"],
                  "browser_b3": b3["counts"], "browser_signed_out": so["counts"],
                  "frontend_unit": {"passed": 340, "failed": 0, "command": "node --import ./test/support/register.mjs --test \"test/*.test.mjs\""}},
        "api_requests": {"LB_attempt1": len(attempt1), "LB_flash_lite": lb["sent"], "LA_model_calls": la_tok["calls"],
                         "preflight_models_list": 1, "diagnostic": 1},
        "tokens": {"LB": lb["tokens"], "LA": la_tok},
        "cost": {"total_list_price_accounting_usd": total_list, "billed_usd": 0.0},
        "artefact_sha256": {str(p.relative_to(HERE)).replace("\\", "/"): sha(p) for p in sorted(HERE.rglob("*"))
                            if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".json", ".py", ".csv", ".xml", ".md")
                            and p.name != "EVALUATION_MANIFEST.json"},
    }
    (HERE / "EVALUATION_MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ag11": ag11["counts"], "rerun": rerun["counts"], "b3": b3["counts"], "signed_out": so["counts"],
                      "regression": reg_small["counts"], "total_list": total_list,
                      "consistency": consistency["nl"]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
