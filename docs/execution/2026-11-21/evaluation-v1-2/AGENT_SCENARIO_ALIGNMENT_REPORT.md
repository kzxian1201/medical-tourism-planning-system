# Agent scenario alignment report (scenarios v1.1)

New files (v1 files and results unchanged):
- `ai_service/evaluation/agent_eval/build_scenarios_v1_1.py` (derives v1.1 from v1);
- `agent_scenarios_v1_1.json` (20 scenarios, sha256 `bfe7ebac976f8e28…`);
- `run_agent_eval_v1_1.py` (extends `run_agent_eval.py` by import);
- `results/agent_eval_v1_1_2026-11-21_changed-scenarios.json` (**partial run**);
- `ai_service/test/agentic/test_agent_eval_v1_1.py` (6 tests).

| RD | Change | Evidence | Status |
|---|---|---|---|
| RD-8 | AE-05 → **AE-05a**: invalid budget, `expected_tool_calls: []`, bound to `test_invalid_budget_stops_before_any_model_call` and `test_invalid_budgets_are_never_absent`. **AE-05b**: currency mismatch, "medical planner: exactly 1 call", stop before travel, no conversion; bound to `test_currency_mismatch_blocks_and_names_both_currencies` (asserts `medical.calls == 1`, both currencies named, "does not convert") and the control `test_valid_budget_in_the_cost_currency_carries_on` | tests unchanged; the test checks that every v1 AE-05 test is still bound | implemented and tested: AE-05a PASS (28 cases), AE-05b PASS (4 cases) |
| RD-9 | AE-19: resume expectation = old sessions re-approve. An old travel pause is re-picked and re-verified before logistics (R3 **TU1a/TU1b**, now bound). An old session without treatment_date or recovery evidence stops **INCOMPLETE**, and the verifier and logistics do not run (N4, plus **N4b** now bound). N4 is flagged for renaming in `test_hygiene` (test code unchanged) | test bodies read in the owner review and this execution | implemented and tested: AE-19 PASS (10 cases) |
| RD-10 | AE-02: expected route "clarification request → wait for validated intent → route". Forbidden: automatic medical default, invented treatment, silent fallback to the medical planner | production has no intent stage: every request goes input_guard → medical_dept (`graph.py:405-410`) | specification only; stays **BLOCKED** (needs a production intent stage: not authorised) |
| RD-11 | AE-17 mode `known_fail` with evidence `main.py:718`, `main.py:630-636`, no token verification. Runner v1.1 verdict KNOWN_FAIL makes gate HG-CROSS-SESSION KNOWN_FAIL and overall KNOWN_HARD_GATE_FAILURE; KNOWN_FAIL can never count as a pass | runner self-check + test | implemented and tested. The optional expected-fail test was **not added**: it needs the API harness, and the gap is already established from code. No penetration test was performed |

Partial run (`--scenarios AE-02,AE-05a,AE-05b,AE-17,AE-19`):
- 42 test cases passed;
- 3 PASS, 1 BLOCKED, 1 KNOWN_FAIL;
- gates: HG-FINALIZE-VALIDATION PASS, HG-CROSS-SESSION KNOWN_FAIL;
- overall KNOWN_HARD_GATE_FAILURE.

Unchanged scenarios were not re-run (memory). Their v1 results stand (20 Nov, 140 passed / 2 skipped), and the test `test_only_approved_scenarios_changed` confirms that their definitions are identical in v1.1.

Expected full v1.1 picture (from v1 results plus this partial run; **not a single executed run**):
- 16 PASS, 1 PASS_PARTIAL (AE-16), 1 NOT_EXECUTED (AE-14), 1 BLOCKED (AE-02), 1 KNOWN_FAIL (AE-17).
- A full run is recommended when ≥ 2 GB is free: `python ai_service/evaluation/agent_eval/run_agent_eval_v1_1.py --out <new file>`.

All results come from scripted or mocked agents; none is live-LLM performance.
