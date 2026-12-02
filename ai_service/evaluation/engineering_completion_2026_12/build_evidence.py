"""Build summary.json, CHANGE_MANIFEST.json and SHA256_MANIFEST.json for this package (read-only on sources).

  .venv/Scripts/python.exe -I ai_service/evaluation/engineering_completion_2026_12/build_evidence.py
"""
from __future__ import annotations

import glob
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rel(p: Path) -> str:
    return str(p.relative_to(REPO)).replace("\\", "/")


def latest(pattern: str) -> Path:
    return Path(sorted(glob.glob(str(HERE / pattern)))[-1])


def junit(p: Path) -> dict:
    m = re.search(r'<testsuite [^>]*errors="(\d+)" failures="(\d+)" skipped="(\d+)" tests="(\d+)"',
                  p.read_text(encoding="utf-8"))
    e, f, s, t = map(int, m.groups())
    return {"tests": t, "passed": t - e - f - s, "failed": f, "errors": e, "skipped": s}


def git(*args: str) -> str:
    return subprocess.run(["git", "--no-optional-locks", *args], cwd=REPO, capture_output=True, text=True).stdout


CREATED = [
    "ai_service/src/agentic/tools/kb_retrieval.py",
    "ai_service/test/agentic/test_kb_retrieval_integration.py",
    "ai_service/test/agentic/test_ground_truth_v1_1.py",
    "ai_service/test/agentic/test_planner_retrieval_runtime_path.py",
    "ai_service/evaluation/engineering_completion_2026_12/",
]
MODIFIED_THIS_CYCLE = {
    "ai_service/src/agentic/tools/medical_knowledge_base_tool.py": "category normalisation, unknown-category response, SUPPORTED_CATEGORIES shared by schema/description/feedback, ranked-strategy branch, output fields; RAG cycle: retrieval body moved to _lookup, opt-in trace wrapper",
    "ai_service/src/agentic/config.py": "AppConfig.kb_retrieval from GOWELL_KB_RETRIEVAL (default keyword); AppConfig.kb_trace from GOWELL_KB_TRACE (default off)",
    "ai_service/src/agentic/graph/workflow_state.py": "TOOL_LIMIT_CODE / TOOL_LIMIT_FAILURE constants",
    "ai_service/src/agentic/graph/subgraphs/medical_subgraph.py": "specific user message + details.code for ToolCallLimitExceededError",
}


# Uncommitted work from earlier cycles (AG-11 fix, final_eval_v1, final_closure_2026_12), preserved unchanged.
PREEXISTING = [
    "ai_service/main.py",
    "ai_service/src/agentic/graph/graph.py",
    "ai_service/src/agentic/decision_trace.py",
    "ai_service/src/agentic/policies/clinical_boundary.py",
    "ai_service/evaluation/README.md",
    "ai_service/evaluation/final_eval_v1/",
    "ai_service/evaluation/final_closure_2026_12/",
    "ai_service/test/agentic/final_eval_v1_support.py",
    "ai_service/test/agentic/test_ag11_clinical_boundary.py",
    "ai_service/test/agentic/test_final_eval_v1_scenarios.py",
    "ai_service/test/agentic/test_final_eval_v1_security.py",
    "e2e/test_final_closure_signed_out.py",
]
CODE_PREFIXES = ("ai_service/src/", "ai_service/main.py", "ai_service/test/", "e2e/", "ai_service/evaluation/")


def _described(path: str, listed) -> bool:
    return any(path == d or (d.endswith("/") and path.startswith(d)) for d in listed)


def main() -> int:
    rag = json.loads(latest("rag/results/rag-integrated-*.json").read_text(encoding="utf-8"))
    replay = json.loads(latest("agent/results/planner-replay-*.json").read_text(encoding="utf-8"))
    gtv = json.loads((HERE / "gt_v1_1" / "validation_report_v1_1.json").read_text(encoding="utf-8"))
    backend_path = next(HERE / "regression" / n for n in ("backend_full_rag_cycle.log", "backend_full_closure.log",
                                                          "backend_full.log") if (HERE / "regression" / n).exists())
    backend_log = backend_path.read_text(encoding="utf-8", errors="replace")
    bench = json.loads(latest("rag_eval/results/rag-rigorous-*.json").read_text(encoding="utf-8"))
    answ = json.loads(latest("rag_eval/results/rag-answerability-*.json").read_text(encoding="utf-8"))
    perf = json.loads(latest("rag_eval/results/rag-perf-*.json").read_text(encoding="utf-8"))
    audit = json.loads((HERE / "rag_eval" / "results" / "gt_audit.json").read_text(encoding="utf-8"))
    fe_log = (HERE / "regression" / "frontend_unit.log").read_text(encoding="utf-8", errors="replace")
    fe = {k: int(v) for k, v in re.findall(r"^# (tests|pass|fail|skipped) (\d+)", fe_log, re.M)}
    agent_junit = junit(HERE / "agent" / "scenario_rerun" / "junit.xml")
    b3 = junit(HERE / "browser_e2e" / "junit_b3.xml")
    fc = junit(HERE / "browser_e2e" / "junit_signed_out.xml")
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "repository": {"branch": git("rev-parse", "--abbrev-ref", "HEAD").strip(), "head": git("rev-parse", "HEAD").strip(),
                       "commits_made": 0, "pushed": False},
        "phases": {
            "1_ground_truth_v1_1": {"verdict": "VERIFIED", "validator": gtv["status"], "v1_0_sha256": gtv["v1_0_sha256"],
                                    "v1_1_sha256": gtv["v1_1_sha256"], "n_queries": gtv["n_queries"],
                                    "domain_review_required": gtv["queries_requiring_domain_review"],
                                    "domain_review_performed": False, "independent_human_review_performed": False},
            "2_hybrid_rag_integration": {"verdict": "OFFLINE_BENCHMARK_VERIFIED; HYBRID_RUNTIME_INTEGRATION_NOT_COMPLETE",
                                         "runtime_effective": {"keyword": "keyword", "bm25": "bm25",
                                                               "dense": "bm25 (no encoder)", "hybrid": "bm25 (no encoder; no fusion)"},
                                         "dense_hybrid_figures": "offline only (precomputed MiniLM vectors)",
                                         "integration_checks": {k: v["status"] for k, v in rag["integration_checks"].items()},
                                         "nl": {m: {k: rag["aggregates"]["nl"][m][k] for k in ("@3", "@5", "@10")}
                                                for m in ("keyword", "bm25", "dense", "hybrid")},
                                         "runtime_default": "keyword", "runtime_dense_encoder": None},
            "3_planner_integration": {"verdict": "VERIFIED_OFFLINE_LIVE_NOT_VERIFIED", "replay_summary": replay["summary"],
                                      "replay_query_note": replay["inputs"]["query_note"]},
            "4_agent_workflow": {"verdict": "VERIFIED_OFFLINE", "targeted_suite": agent_junit, "live_model_calls": 0},
            "5_browser_e2e": {"verdict": "PARTIALLY_VERIFIED", "b3": b3, "signed_out": fc,
                              "authenticated": "BLOCKED (GOWELL_E2E_EMAIL / GOWELL_E2E_PASSWORD not available)"},
            "6_evidence_package": {"verdict": "COMPLETE"},
        },
        "regression": {"backend": re.findall(r"(\d+ passed, \d+ skipped[^\n]*)", backend_log)[-1],
                       "backend_source": (f"regression/{backend_path.name}; earlier runs: backend_full.log 3043, "
                                          "backend_full_closure.log 3048 (all 0 failed, 16 skipped)"),
                       "frontend_unit": fe, "frontend_tsc": "exit 0", "frontend_lint": "no warnings or errors",
                       "frontend_build": "exit 0", "python_lint_typecheck": "NOT_APPLICABLE (none configured)"},
        "targeted_verification": {"report": "TARGETED_VERIFICATION.md",
                                  "svc05": "defect found; 16 state chunks ALTERNATIVE -> SUPPORTING; labels unchanged",
                                  "category_counts": {"hospitals": 12, "treatments": 4, "orthopedics": 2,
                                                      "runs": ["L01#1", "L01#2", "L07#1"], "executed_per_run": 6},
                                  "failed_replay_lookups": [7, 10],
                                  "replay_defect": "L07 lookups used L01 query text; fixed",
                                  "runtime_hybrid": "NOT COMPLETE (dense/hybrid execute as bm25)",
                                  "runtime_source_files_changed": 0,
                                  "evidence_closure": {
                                      "R-A": "IMPLEMENTED: SUPPORTED_CATEGORIES (6) shared by schema, description and "
                                             "unknown-category feedback; metadata not advertised",
                                      "unknown_categories": "rejected; no orthopedics mapping",
                                      "planner_prompts": "unchanged (name no categories)",
                                      "replay": "16/18 bm25 uses reconstructed queries; not evidence of live success",
                                      "runtime_source_files_changed": [
                                          "ai_service/src/agentic/tools/medical_knowledge_base_tool.py"]}},
        "rag_evaluation": {
            "reports": "rag_eval/RAG_*.md",
            "benchmark_run": bench["run_id"], "answerability_run": answ["run_id"], "performance_run": perf["run_id"],
            "ground_truth_audit": {"integrity": audit["integrity"], "n_queries": audit["n_queries"],
                                   "n_relevance_judgments": audit["n_relevance_judgments"],
                                   "queries_only_partial_evidence": len(audit["sources"]["queries_with_only_partial_relevant_evidence"])},
            "genuineness_probe": bench["runtime_genuineness_probe"],
            "grouped_metric_validation": bench["grouped_metric_validation"]["status"],
            "nl_primary_recall@3": {s: bench["overall"]["nl"][s]["recall@3"] for s in bench["overall"]["nl"]},
            "primary_endpoint_holm_p": bench["primary_endpoint_test"]["holm_adjusted_p"],
            "answerability": {"clinical_gate": {k: answ["A_clinical_gate"][k] for k in ("correct_decline", "false_decline_on_non_clinical")},
                              "recorded_live_conflict_flagged": answ["C_recorded_live_rescoring"]["conflicting"]["conflict_flagged"]},
            "verdicts": {
                "ground_truth": {"mechanically_valid": "PASS", "semantically_defensible": "PASS WITH LIMITATIONS",
                                 "independent_human_domain_review": "NOT EVALUATED", "internal_offline_use": "PASS WITH LIMITATIONS",
                                 "external_or_clinical_claims": "FAIL"},
                "retrieval_benchmark": {"reproducible": "PASS", "relevance_judgments_defensible": "PASS WITH LIMITATIONS",
                                        "uncertainty_reported": "PASS", "baselines_comparable": "PASS",
                                        "leakage": "PASS WITH LIMITATIONS"},
                "runtime_rag": {"keyword": "PASS WITH LIMITATIONS", "bm25": "PASS WITH LIMITATIONS",
                                "dense": "NOT EVALUATED", "hybrid": "NOT EVALUATED", "planner_query_provenance": "BLOCKED"},
                "end_to_end_answer_quality": {"answerability": "PASS WITH LIMITATIONS", "groundedness": "PASS WITH LIMITATIONS",
                                              "citation_correctness": "PASS WITH LIMITATIONS", "human_evaluation": "NOT EVALUATED"},
                "engineering_readiness": {"regression": "PASS", "evidence_integrity": "PASS",
                                          "production_blockers_documented": "PASS"}}},
        "cost": {"paid_api_calls": 0, "live_llm_calls": 0, "usd": 0.0},
        "production_ready": False,
    }
    (HERE / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")

    numstat = git("diff", "--numstat", "--", *MODIFIED_THIS_CYCLE)
    change = {
        "generated_at": summary["generated_at"], "base_head": summary["repository"]["head"],
        "created": CREATED,
        "modified_this_cycle": [{"path": p, "change": c} for p, c in MODIFIED_THIS_CYCLE.items()],
        "git_numstat_vs_head": [dict(zip(("added", "removed", "path"), l.split("\t"))) for l in numstat.splitlines()],
        "preexisting_uncommitted_work_preserved": PREEXISTING,
        "configuration": {"GOWELL_KB_RETRIEVAL": "new; keyword (default) | bm25 | dense | hybrid"},
        "unchanged": ["ai_service/evaluation/final_eval_v1/dataset/ground_truth.json (sha f51ccc35...)",
                      "ai_service/src/db/medical_knowledge.db (read via a temporary copy only)"],
    }
    # Completeness: every changed code/test/evaluation path in the working tree must be described.
    status = [l[3:].strip().strip('"') for l in git("status", "--porcelain").splitlines()]
    listed = CREATED + list(MODIFIED_THIS_CYCLE) + PREEXISTING
    changed_code = [p for p in status if p.startswith(CODE_PREFIXES)]
    undescribed = [p for p in changed_code if not _described(p, listed)]
    if undescribed:
        raise SystemExit(f"CHANGE_MANIFEST would omit changed files: {undescribed}")
    files = {}
    for p in changed_code:
        q = REPO / p
        for f in ([q] if q.is_file() else sorted(x for x in q.rglob("*.py") if "__pycache__" not in x.parts)):
            files[rel(f)] = {"sha256": sha(f), "lines": len(f.read_text(encoding="utf-8", errors="replace").splitlines()),
                             "group": ("this_cycle" if _described(rel(f), CREATED + list(MODIFIED_THIS_CYCLE))
                                       else "preexisting")}
    change["changed_code_paths_in_tree"] = changed_code
    change["code_files"] = files
    (HERE / "CHANGE_MANIFEST.json").write_text(json.dumps(change, indent=1) + "\n", encoding="utf-8")

    files = sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                   and p.name != "SHA256_MANIFEST.json")
    extra = [REPO / p for p in ("ai_service/src/agentic/tools/kb_retrieval.py",
                                "ai_service/src/agentic/tools/medical_knowledge_base_tool.py",
                                "ai_service/src/agentic/config.py", "ai_service/src/agentic/graph/workflow_state.py",
                                "ai_service/src/agentic/graph/subgraphs/medical_subgraph.py",
                                "ai_service/test/agentic/test_kb_retrieval_integration.py",
                                "ai_service/test/agentic/test_ground_truth_v1_1.py",
                                "ai_service/evaluation/final_eval_v1/dataset/ground_truth.json",
                                "ai_service/evaluation/final_eval_v1/dataset/chunks.jsonl")]
    manifest = {"generated_at": summary["generated_at"],
                "files": {rel(p): sha(p) for p in files + extra}}
    (HERE / "SHA256_MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"summary": "summary.json", "files_hashed": len(manifest["files"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
