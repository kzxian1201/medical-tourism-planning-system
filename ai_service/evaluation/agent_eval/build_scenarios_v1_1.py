"""Build agent_scenarios_v1_1.json from v1 with the owner-approved changes only (RD-8, RD-9, RD-10, RD-11).

    python ai_service/evaluation/agent_eval/build_scenarios_v1_1.py

v1 (agent_scenarios_v1.json) and its results are read, never written. Refuses to overwrite.
  RD-8  AE-05 -> AE-05a (invalid budget: zero model calls) + AE-05b (currency mismatch: one medical
        planner call, then stop before travel), bound to the same existing tests, nothing weakened.
  RD-9  AE-19: resume expectation matches the approved workflow; TU1a/TU1b (old travel pause re-verified
        before logistics) and N4b added as references; N4 flagged for renaming (name predates S6-B1 D7).
  RD-10 AE-02: approved behaviour = clarification, no medical default; still BLOCKED (no intent stage in
        production; no production change authorised).
  RD-11 AE-17: mode known_fail with the backend evidence; HG-CROSS-SESSION becomes KNOWN_FAIL.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V1 = HERE / "agent_scenarios_v1.json"
OUT = HERE / "agent_scenarios_v1_1.json"
W23 = "test_w2_3_budget_validation.py::"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(v1: dict) -> dict:
    by_id = {s["scenario_id"]: s for s in v1["scenarios"]}
    out = []
    for s in v1["scenarios"]:
        sid = s["scenario_id"]
        if sid == "AE-05":
            a = copy.deepcopy(s)
            a.update(scenario_id="AE-05a", title="Invalid budget (0 / NaN / unreadable)",
                     user_intent="budget that is not a usable amount",
                     expected_route=["input_guard", "medical_dept: stop before the planner runs"],
                     expected_tool_calls=[], expected_state_transitions=["budget stop (NEEDS_INPUT)"],
                     expected_output_properties=["names the budget problem", "points to the Profile page"],
                     forbidden_behaviors=["call a model", "treat invalid as no budget"],
                     supersedes="AE-05 (v1)", change_ref="RD-8",
                     execution={"mode": "offline_scripted", "evidence_tests": [
                         W23 + "test_invalid_budget_stops_before_any_model_call",
                         W23 + "test_invalid_budgets_are_never_absent"]})
            b = copy.deepcopy(s)
            b.update(scenario_id="AE-05b", title="Budget currency differs from the cost currency",
                     user_intent="valid budget in a currency other than the plan's cost currency",
                     expected_route=["input_guard", "medical_dept (planner runs once)", "stop before travel_dept"],
                     expected_tool_calls=["medical planner: exactly 1 call (the mismatch is only known once the medical cost exists)"],
                     expected_state_transitions=["budget stop (NEEDS_INPUT) after medical planning"],
                     expected_policy_decisions=["currency mismatch blocks; no currency conversion"],
                     expected_resume_behavior="a budget in the cost currency carries on",
                     expected_output_properties=["names both currencies", "states that it does not convert"],
                     forbidden_behaviors=["convert currencies", "continue to travel", "treat as no budget"],
                     supersedes="AE-05 (v1)", change_ref="RD-8",
                     execution={"mode": "offline_scripted", "evidence_tests": [
                         W23 + "test_currency_mismatch_blocks_and_names_both_currencies",
                         W23 + "test_valid_budget_in_the_cost_currency_carries_on"]})
            out += [a, b]
            continue
        s = copy.deepcopy(s)
        if sid == "AE-19":
            s["expected_resume_behavior"] = (
                "old sessions require re-approval: an old travel pause is re-picked and the pair re-verified "
                "before logistics (TU1a/TU1b); an old session without treatment_date or required recovery "
                "evidence stops INCOMPLETE on re-approval, the verifier and logistics do not run, and the plan "
                "is never finalized (N4/N4b)")
            s["expected_failure_behavior"] = "NEEDS_REVIEW; INCOMPLETE when recovery evidence is missing"
            s["execution"]["evidence_tests"] = s["execution"]["evidence_tests"] + [
                "test_p01_reapproval_and_finalize.py::test_N4b_old_session_that_fails_reverification_stops_for_review",
                "test_r3_hitl_input.py::test_TU1a_old_pause_reverifies_without_writing_the_message",
                "test_r3_hitl_input.py::test_TU1b_api_old_pause_reverifies_without_writing_the_message"]
            s["test_hygiene"] = [{"test": "test_p01_reapproval_and_finalize.py::test_N4_approving_an_old_session_reverifies_reruns_logistics_and_pauses_again",
                                  "action": "rename (not done: test code unchanged)",
                                  "reason": "name predates S6-B1 D7; body asserts INCOMPLETE with no verifier or logistics run"}]
            s["change_ref"] = "RD-9"
        if sid == "AE-02":
            s["expected_intent_classification"] = "ambiguous: no workflow selected until the user's intent is validated"
            s["expected_route"] = ["clarification request", "wait for validated user intent", "route to the matching workflow"]
            s["expected_tool_calls"] = []
            s["expected_state_transitions"] = ["clarification pending", "no planner runs before clarification"]
            s["expected_policy_decisions"] = ["ask for clarification"]
            s["expected_interrupt_behavior"] = "waits for the user's clarified intent"
            s["expected_resume_behavior"] = "only a validated intent routes onward"
            s["expected_final_state"] = "no plan until clarified"
            s["forbidden_behaviors"] = ["automatic medical default", "invented treatment selection",
                                        "silent fallback to the medical planner"]
            s["execution"] = {"mode": "blocked", "evidence_tests": [],
                              "blocker": ("behaviour defined (RD-10); not representable by existing tests: production "
                                          "has no intent stage (every request enters medical_dept after input_guard, "
                                          "graph.py:405-410); implementing one is not authorised")}
            s["change_ref"] = "RD-10"
        if sid == "AE-17":
            s["execution"] = {"mode": "known_fail", "evidence_tests": [],
                              "known_fail_evidence": [
                                  "ai_service/main.py:718 thread_id = request.session_id (client-chosen)",
                                  "ai_service/main.py:630-636 user_id taken from the request body",
                                  "no token verification in non-test backend code (grep: verify_id_token, firebase_admin, Authorization = 0 hits)"],
                              "blocker": "fix requires SEC-01 (not authorised); no expected-fail test added"}
            s["change_ref"] = "RD-11"
        out.append(s)
    assert len(out) == len(by_id) + 1
    return {**{k: v for k, v in v1.items() if k not in ("scenarios", "version", "created")},
            "version": "1.1.0", "created": "2026-11-21", "source": {"agent_scenarios_v1.json": sha256(V1)},
            "scenarios": out}


def main() -> int:
    if OUT.exists():
        raise SystemExit(f"{OUT} exists; datasets are never overwritten")
    spec = build(json.loads(V1.read_text(encoding="utf-8")))
    OUT.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.name}: {len(spec['scenarios'])} scenarios, sha256 {sha256(OUT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
