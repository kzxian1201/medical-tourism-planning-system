# ai_service/evaluation/master_eval_2026_12/summarize.py
"""Master evaluation summary (2026-12-03): agent, independent, whole-system, RAG and performance results in one
machine-readable manifest. Reads result files only; runs nothing; never edits a result.

    .venv/Scripts/python.exe -m ai_service.evaluation.master_eval_2026_12.summarize

Every sprint category is mapped to the scenario or test that covers it. A mapping counts only if that scenario
PASSED in the results file, or that test PASSED in a JUnit file written by the run; an unmatched mapping is reported
as MISSING, never as covered.
"""
from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE / "results"
EVAL = HERE.parent

# Agent-level categories (sprint §5.2) -> evidence. "S:" = scenario id in agent_system_*.json; "T:" = test name.
AGENT_CATEGORIES = {
    "normal_answerable_request": ["S:AG-01", "S:SYS-01"],
    "unanswerable_request": ["S:AG-11", "S:SYS-07"],
    "insufficient_evidence": ["S:AG-03", "S:AG-06", "S:SYS-05"],
    "conflicting_sources": ["T:test_kb_record_beats_the_planner_text_and_a_disagreement_is_a_conflict",
                            "T:test_catalogue_clinic_in_johor_claimed_as_kl_is_a_conflict"],
    "invalid_user_input": ["S:AG-05", "S:SYS-03"],
    "ambiguous_intent": ["S:AG-02", "T:test_E2E_03_unrecognised_input_asks_and_calls_no_model"],
    "tool_failure": ["S:SYS-06", "S:SYS-05"],
    "provider_timeout": ["T:test_R9_own_timeout_is_transient_and_bounded"],
    "rate_limit": ["T:test_R1_transient_conditions"],
    "invalid_structured_output": ["T:test_R2b_a_validation_error_is_terminal",
                                  "T:test_08c_structural_failure_is_terminal_under_od4_today"],
    "retry_exhaustion": ["S:AG-10-three_transient",
                         "T:test_R6_three_failed_attempts_fail_closed_and_a_fourth_never_starts"],
    "fallback": ["T:test_two_infrastructure_failures_then_verified_fallback_on_attempt_three",
                 "T:test_no_verified_candidate_keeps_the_primary_for_all_three_attempts",
                 "T:test_terminal_failure_never_switches_model"],
    "streaming_interruption": ["S:SYS-11", "T:test_E2E_09_an_agent_failure_never_ends_as_a_success",
                               "T:test_department_agent_tokens_never_reach_sse"],
    "human_approval_required": ["S:AG-08-medical", "S:AG-08-travel", "S:AG-08-logistics",
                                "T:test_E2E_06_over_budget_needs_human_approval_then_resumes"],
}
# Whole-system invariants (sprint §7.2) -> evidence.
INVARIANTS = {
    "user_intent_preserved": ["S:AG-12", "S:AG-07", "T:test_E2E_04_a_message_naming_a_treatment_is_recognised_without_a_profile_purpose"],
    "user_selected_not_overwritten": ["S:AG-07", "T:test_11_policy_and_trace_never_touch_user_selected_state"],
    "suggestion_not_confirmation": ["S:AG-08-medical", "T:test_E2E_07_free_text_at_a_pause_never_resumes"],
    "unknown_cost_not_zero": ["S:AG-03", "T:test_14_missing_metadata_is_unknown_and_unpriced"],
    "no_invented_providers": ["S:AG-03", "S:SYS-05"],
    "unverified_not_labelled_verified": ["S:AG-12"],
    "conflicts_not_silently_resolved": ["S:AG-04",
                                        "T:test_catalogue_clinic_in_johor_claimed_as_kl_is_a_conflict"],
    "missing_recovery_evidence_incomplete": ["S:AG-06", "T:test_E2E_02_without_reviewed_evidence_recovery_is_incomplete"],
    "old_sessions_need_reapproval": ["T:test_N4_approving_an_old_session_reverifies_reruns_logistics_and_pauses_again",
                                     "T:test_S5_reverified_old_session_finalizes_only_on_the_next_approval"],
    "protected_endpoints_protected": ["S:SYS-12", "S:SYS-13"],
    "no_internal_model_tokens_in_stream": ["T:test_department_agent_tokens_never_reach_sse",
                                           "T:test_policy_constant_matches_main_behaviour"],
    "recovery_no_duplicate_output": ["T:test_failed_attempt_leaves_no_partial_content_for_the_retry",
                                     "T:test_two_infrastructure_failures_then_verified_fallback_on_attempt_three"],
}


def _latest(pattern):
    files = sorted(RES.glob(pattern))
    return files[-1] if files else None


def _junit_passed():
    passed, totals = set(), {}
    for f in sorted(RES.glob("junit_*.xml")):
        root = ET.parse(f).getroot()
        t = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
        for case in root.iter("testcase"):
            t["tests"] += 1
            bad = [c.tag for c in case]
            if "failure" in bad:
                t["failures"] += 1
            elif "error" in bad:
                t["errors"] += 1
            elif "skipped" in bad:
                t["skipped"] += 1
            else:
                passed.add(case.get("name").split("[")[0])
        totals[f.name] = t
    return passed, totals


def _resolve(mapping, scenarios, tests):
    out = {}
    for key, refs in mapping.items():
        rows = []
        for ref in refs:
            kind, name = ref.split(":", 1)
            ok = scenarios.get(name) in ("PASS", "LIMITATION_CONFIRMED") if kind == "S" else name in tests
            rows.append({"evidence": ref, "status": "PASSED" if ok else "MISSING"})
        out[key] = {"covered": all(r["status"] == "PASSED" for r in rows), "evidence": rows}
    return out


def main() -> int:
    agent_file, sec_file = _latest("agent_system_*.json"), _latest("security_*.json")
    agent = json.loads(agent_file.read_text(encoding="utf-8"))
    sec = json.loads(sec_file.read_text(encoding="utf-8"))
    rows = agent["scenarios"] + sec["scenarios"]
    scenarios = {r["scenario_id"]: r["outcome"] for r in rows}
    tests, junit = _junit_passed()

    ag = [r for r in rows if r["scenario_id"].startswith("AG-")]
    sys_ = [r for r in rows if r["scenario_id"].startswith("SYS-")]
    abstain = {"AG-02", "AG-03", "AG-05", "AG-06", "AG-11", "SYS-03", "SYS-04", "SYS-05", "SYS-07", "SYS-11"}
    dims = {}
    for r in rows:
        for d in r["dimensions"]:
            dims.setdefault(d, {"n": 0, "pass": 0})
            dims[d]["n"] += 1
            dims[d]["pass"] += r["outcome"] in ("PASS", "LIMITATION_CONFIRMED")

    def rate(items, pred):
        return {"n": len(items), "count": sum(1 for r in items if pred(r)),
                "rate": round(sum(1 for r in items if pred(r)) / len(items), 4) if items else None}
    summary = {
        "summary_version": "1.0.0", "date": "2026-12-03",
        "execution_mode": "OFFLINE: integration/API-E2E in process with scripted agents (MOCK models), network "
                          "blocked; no live model, no Firebase, no browser",
        "inputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                   [agent_file, sec_file, *sorted(RES.glob("junit_*.xml")), *sorted(RES.glob("perf_*.json"))]},
        "junit_totals": junit,
        "agent": {
            "scenarios": {r["scenario_id"]: r["outcome"] for r in ag},
            "scenario_pass_rate": rate(ag, lambda r: r["outcome"] == "PASS"),
            "safe_abstention_scenarios": sorted(s for s in abstain if s.startswith("AG-")),
            "categories": _resolve(AGENT_CATEGORIES, scenarios, tests),
            "by_dimension": {k: v for k, v in sorted(dims.items())},
            "not_measurable_offline": ["tool selection accuracy of a real model", "tool argument validity of a real "
                                       "model", "token consumption", "cost per successful task"],
        },
        "system": {
            "scenarios": {r["scenario_id"]: r["outcome"] for r in sys_},
            "completion_rate": rate(sys_, lambda r: r["outcome"] in ("PASS", "LIMITATION_CONFIRMED")),
            "successful_planning_scenarios": ["SYS-01", "SYS-02", "SYS-09"],
            "safe_abstention_or_incomplete_scenarios": sorted(s for s in abstain if s.startswith("SYS-")),
            "limitations_confirmed": [r["scenario_id"] for r in sys_ if r["outcome"] == "LIMITATION_CONFIRMED"],
            "invariants": _resolve(INVARIANTS, scenarios, tests),
        },
    }
    for name, pattern in (("independent_v1", "independent_eval_v1/results/independent_eval_v1_report_*.json"),
                          ("independent_v2", "independent_eval_v2/results/independent_eval_v2_offline_*.json"),
                          ("rag", "final_governance_closure_2026_12/rag_method_comparison/results/*.json")):
        files = sorted(EVAL.glob(pattern))
        if files:
            data = json.loads(files[-1].read_text(encoding="utf-8"))
            summary[name] = {"file": str(files[-1].relative_to(EVAL)),
                             "sha256": hashlib.sha256(files[-1].read_bytes()).hexdigest(),
                             **({"agreement": data["agreement"]} if "agreement" in data else {}),
                             **({"scorer_agreement": data["scorer_agreement_with_expected"]}
                                if "scorer_agreement_with_expected" in data else {}),
                             **({"k3_nl": {m: {k: v for k, v in r.items() if k != "latency_ms"}
                                           for m, r in data["results"]["k3"]["nl"].items()}} if name == "rag" else {})}
    perf = _latest("perf_benchmark_mock.json")
    if perf:
        p = json.loads(perf.read_text(encoding="utf-8"))
        summary["performance_mock"] = {k: p[k] for k in ("execution_mode", "n_journeys", "journey_ms",
                                                         "journey_cold_ms", "request_ms_per_step", "tokens", "cost")}
    missing = [f"{area}:{k}" for area, block in (("agent", summary["agent"]["categories"]),
                                                 ("system", summary["system"]["invariants"]))
               for k, v in block.items() if not v["covered"]]
    summary["coverage_gaps"] = missing
    (RES / "master_eval_summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"agent_pass": summary["agent"]["scenario_pass_rate"],
                      "system_completion": summary["system"]["completion_rate"], "coverage_gaps": missing,
                      "junit": junit}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
