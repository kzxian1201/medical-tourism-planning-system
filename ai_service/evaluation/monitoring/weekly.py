# ai_service/evaluation/monitoring/weekly.py
"""Weekly evaluation (2026-12-05): reuses the existing runners; no new benchmark.

    python -m ai_service.evaluation.monitoring.weekly

Deterministic parts always run:
  * RAG: the frozen ablation (41 queries, 101 chunks) re-run and compared with the accepted baseline;
    any quality-metric change is FAIL (the runtime retrieval method is never changed here).
  * Agent: the scripted dry pass over the 10 admission scenarios (scripted agents: MOCK evidence, not live).
  * Persistence: the PostgreSQL modules (NOT_CONFIGURED without GOCARE_TEST_POSTGRES_URI).
  * Model registry: qualification statuses exported (no call).
Gated lanes (BLOCKED unless explicitly enabled; never on by default):
  * Cloud model admission (counts toward weekly health: unauthorised = BLOCKED): GOWELL_LIVE_EVAL=1 + a valid owner authorisation file (GOWELL_LIVE_EVAL_AUTH).
    Caps come from that file (<= USD 10, 150 calls, 25 per scenario). Quota errors are PROVIDER_UNAVAILABLE.
  * Local staging admission: GOWELL_LOCAL_EVAL=1 + LOCAL_EVAL_MODEL + a reachable Ollama.
  * External tool probes: GOWELL_TOOL_PROBES=1 (Serper prepaid credits, open currency endpoint).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import checks as c
from .health import BLOCKED, FAIL, INSUFFICIENT, NOT_CONFIGURED, PASS, PROVIDER_UNAVAILABLE, CheckResult, pytest_status

RAG_BASELINE = c.ROOT / "ai_service/evaluation/master_completion_2026_12_05/rag/rag_ablation_2026-12-05.json"
HARNESS = "ai_service/test/agentic/test_live_bounded_v1_harness.py"
_TIMING = ("latency", "rerank_latency", "execution_date", "_ms")


def _quality(d):
    if isinstance(d, dict):
        return {k: _quality(v) for k, v in d.items() if not any(t in k for t in _TIMING)}
    if isinstance(d, list):
        return [_quality(x) for x in d]
    return d


def rag_regression(tmp: str) -> CheckResult:
    """``tmp`` keeps the fresh ablation output for the optional Ragas lane."""
    if not RAG_BASELINE.exists():
        return CheckResult("rag_regression", "rag_data_governance", INSUFFICIENT, detail="baseline file missing")
    started = time.monotonic()
    proc = subprocess.run([c.PYTHON, "-m", "ai_service.evaluation.final_engineering_completion_2026_12.rag_ablation."
                           "run_ablation", "--date", "weekly", "--out", tmp], cwd=c.ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "POSTGRES_URI": ""})
    out = list(Path(tmp).glob("rag_ablation_*.json"))
    if proc.returncode or not out:
        return CheckResult("rag_regression", "rag_data_governance", FAIL, detail=(proc.stderr or "")[-300:])
    now, base = json.loads(out[0].read_text(encoding="utf-8")), json.loads(RAG_BASELINE.read_text(encoding="utf-8"))
    same = _quality(now["results"]) == _quality(base["results"])
    nl = now["results"]["nl"]
    metrics = {m: {k: nl[m]["first_stage"][k] for k in ("precision@3", "recall@3", "mrr@3", "ndcg@3")}
               for m in ("KW_R0", "BM25", "DENSE", "HYBRID")}
    latency = {m: nl[m]["latency_ms"]["p50"] for m in ("BM25", "DENSE", "HYBRID")}
    return CheckResult("rag_regression", "rag_data_governance", PASS if same else FAIL,
                       detail=f"quality metrics identical to the accepted baseline: {same}; runtime method unchanged (BM25)",
                       duration_s=round(time.monotonic() - started, 1),
                       evidence={"nl_first_stage": metrics, "p50_latency_ms": latency,
                                 "n_queries": now.get("n_queries"), "n_chunks": now.get("n_chunks")})


def agent_dry_pass() -> CheckResult:
    with tempfile.TemporaryDirectory() as tmp:
        junit = Path(tmp) / "j.xml"
        started = time.monotonic()
        subprocess.run([c.PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=", f"--junitxml={junit}",
                        f"{HARNESS}::test_H3_dry_pass_runs_all_ten_scenarios"], cwd=c.ROOT, capture_output=True,
                       text=True, encoding="utf-8", errors="replace",
                       env={**os.environ, "POSTGRES_URI": "", "GOWELL_LIVE_EVAL_OUT": tmp})
        counts = c.junit_counts(junit)
        result = Path(tmp) / "dry_pass_results.json"
        cov = json.loads(result.read_text(encoding="utf-8"))["coverage"] if result.exists() else {}
    return CheckResult("agent_dry_pass", "agent_workflow", pytest_status(counts),
                       detail=f"scripted agents, stubbed tools (MOCK, not live): {cov.get('run_status_counts')}",
                       counts=counts, duration_s=round(time.monotonic() - started, 1), evidence={"coverage": cov})


def cloud_model_lane() -> CheckResult:
    from ai_service.evaluation.live_bounded_v1 import harness
    if os.environ.get(harness.LIVE_FLAG_ENV) != "1":
        return CheckResult("cloud_model_admission", "llm", BLOCKED,
                           detail="not authorised for this run (GOWELL_LIVE_EVAL is not 1); no cloud call made")
    try:
        auth = harness.load_authorisation(Path(os.environ.get(harness.AUTH_FILE_ENV, "")))
    except harness.AuthorisationError as exc:
        return CheckResult("cloud_model_admission", "llm", BLOCKED, detail=str(exc))
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GOWELL_ISOLATED_TEST_ENV": "1", "GOWELL_LIVE_EVAL_OUT": tmp}
        subprocess.run([c.PYTHON, "scripts/ram_gated_run.py", "--log", str(Path(tmp) / "ram.log"), "--", c.PYTHON,
                        "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=", f"{HARNESS}::test_H3_live_pass"],
                       cwd=c.ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        path = Path(tmp) / "live_pass_results.json"
        if not path.exists():
            return CheckResult("cloud_model_admission", "llm", INSUFFICIENT,
                               detail="the live pass produced no results (RAM gate or start-up refusal)")
        data = json.loads(path.read_text(encoding="utf-8"))
    rows = [m for r in data["results"] for m in r.get("model_rows", [])]
    ok = sum(1 for m in rows if m.get("status") == "ok")
    statuses = data["coverage"]["run_status_counts"]
    status = BLOCKED if rows and ok == 0 else (PASS if statuses.get("FAIL", 0) == 0 and ok else FAIL)
    return CheckResult("cloud_model_admission", "llm", status,
                       classification=PROVIDER_UNAVAILABLE if status == BLOCKED else None,
                       detail=f"{auth.planner_model}: {ok}/{len(rows)} calls ok; runs {statuses}; "
                              "qualification is an owner decision, never automatic",
                       evidence={"coverage": data["coverage"], "cost_guard_spent": data.get("cost_guard_spent")})


def local_model_lane() -> CheckResult:
    from ai_service.src.agentic.local_models import OK, ollama_status
    if os.environ.get("GOWELL_LOCAL_EVAL") != "1" or not os.environ.get("LOCAL_EVAL_MODEL"):
        return CheckResult("local_model_admission", "llm", NOT_CONFIGURED, critical=False, optional=True,
                           detail="GOWELL_LOCAL_EVAL=1 and LOCAL_EVAL_MODEL not set")
    status = ollama_status(os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"))
    if status["status"] != OK:
        return CheckResult("local_model_admission", "llm", BLOCKED, critical=False, detail=f"Ollama {status['status']}")
    with tempfile.TemporaryDirectory() as tmp:
        junit = Path(tmp) / "j.xml"
        subprocess.run([c.PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=", f"--junitxml={junit}",
                        f"{HARNESS}::test_H3_local_staging_pass"], cwd=c.ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env={**os.environ, "GOWELL_LIVE_EVAL_OUT": tmp})
        path = Path(tmp) / "local_staging_pass_results.json"
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if data is None:
        return CheckResult("local_model_admission", "llm", INSUFFICIENT, critical=False, detail="no results written")
    return CheckResult("local_model_admission", "llm", PASS if data["coverage"]["run_status_counts"].get("FAIL", 0) == 0 else FAIL,
                       critical=False, detail=f"LOCAL STAGING {data['model']}: {data['coverage']['run_status_counts']}",
                       evidence={"coverage": data["coverage"]})


def tool_probe_lane() -> CheckResult:
    if os.environ.get("GOWELL_TOOL_PROBES") != "1":
        return CheckResult("external_tool_probes", "external_integrations", BLOCKED, critical=False,
                           detail="not authorised for this run (GOWELL_TOOL_PROBES is not 1); no request made")
    return CheckResult("external_tool_probes", "external_integrations", INSUFFICIENT, critical=False,
                       detail="run ai_service.evaluation.final_architecture_closure_2026_12.external_tools.live_tool_probe "
                              "manually under an owner authorisation (prepaid credits); not automated")


def model_registry_snapshot() -> CheckResult:
    from ai_service.src.agentic import model_registry as mr
    rows = mr.export_qualifications()
    statuses = {}
    for r in rows:
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    return CheckResult("model_qualification_registry", "llm", PASS, critical=False,
                       detail=f"{len(rows)} (model, role) entries: {statuses}; production-qualified: "
                              f"{sum(r['admitted']['prod'] for r in rows)}", evidence={"qualifications": rows})


RAGAS_SCRIPT = c.ROOT / "ai_service/evaluation/final_evidence_consolidation_2026_12_05/rag/ragas_id_metrics.py"


def ragas_lane(tmp: str) -> CheckResult:
    """Optional: Ragas ID-based context precision/recall in the separate evaluation venv (RAGAS_PYTHON or
    .venv-ragas). Deterministic, no LLM; NOT_CONFIGURED when that environment is absent (never in CI)."""
    py = Path(os.environ.get("RAGAS_PYTHON") or c.ROOT / ".venv-ragas/Scripts/python.exe")
    if not py.exists():
        py = c.ROOT / ".venv-ragas/bin/python"
    ablation = sorted(Path(tmp).glob("rag_ablation_*.json"))
    if not py.exists() or not ablation:
        return CheckResult("ragas_id_metrics", "rag_data_governance", NOT_CONFIGURED, critical=False, optional=True,
                           detail="separate Ragas evaluation environment not present (requirements-eval-ragas.txt)")
    out = Path(tmp) / "ragas.json"
    proc = subprocess.run([str(py), str(RAGAS_SCRIPT), "--ablation", str(ablation[0]), "--out", str(out)], cwd=c.ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode or not out.exists():
        return CheckResult("ragas_id_metrics", "rag_data_governance", FAIL, critical=False,
                           detail=(proc.stderr or "")[-300:])
    data = json.loads(out.read_text(encoding="utf-8"))
    k3 = {m: r["k3"] for m, r in data["results_nl"].items() if m in ("BM25", "DENSE", "HYBRID")}
    return CheckResult("ragas_id_metrics", "rag_data_governance", PASS, critical=False,
                       detail=f"ragas {data['ragas_version']}; k=3 " + "; ".join(
                           f"{m} P={v['ragas_id_context_precision']} R={v['ragas_id_context_recall']}"
                           for m, v in k3.items()), evidence=data)


def run() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        rag = rag_regression(tmp)
        ragas = ragas_lane(tmp)
    results = [c.governance_kb(), rag, ragas, agent_dry_pass(), c.run_pytest_group("persistence_postgres"),
               model_registry_snapshot(), cloud_model_lane(), local_model_lane(), tool_probe_lane()]
    return c.report("weekly", results)


def main(argv=None) -> int:
    out = run()
    for ch in out["checks"]:
        print(f"{ch['status']:<17} {ch['check_id']:<30} {ch['detail'][:120]}")
    print(json.dumps({k: out["decision"][k] for k in ("health", "critical_failures", "blocked", "insufficient_data")}))
    print("report:", out["report_path"])
    return 1 if out["decision"]["health"] in ("DEGRADED", "FAILED") else 0


if __name__ == "__main__":
    sys.exit(main())
