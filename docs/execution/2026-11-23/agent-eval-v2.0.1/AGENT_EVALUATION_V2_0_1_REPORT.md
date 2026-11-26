# Agent Evaluation v2.0.1 report: negative-control correction (offline)

2026-11-23. **Separate version.** Agent Evaluation v2.0.0 (dataset `agent_scenarios_v2.json` `23d00f9e…`, runner `run_agent_eval_v2.py` `3379d01b…`, authoritative result attempt 4 `969b21cc…`) is unchanged and remains the historical record; its report (`../v1.0-portfolio/AGENT_EVALUATION_V2_REPORT.md`) is not amended (F-08 not approved). **Offline only; live models never called (live coverage 0). Executor-prepared; not independently reviewed.**

## 1. Why v2.0.1

The v2 rule says a new security scenario without a negative control cannot be PASS. A reconciliation of the stored control logs found that 7 of the 29 v2.0.0 control references made none of that scenario's bound tests fail. The v2 runner checked only that the field was non-empty (F-06), so those references did not affect verdicts but overstated coverage.

## 2. Control evidence (v2.0.1)

Evidence index `ai_service/evaluation/agent_eval/nc_evidence_v2_0_1.json` (`433f6691…`): for each scenario and control, the cited log (backups or `v1.0-evidence-20261123`), its full sha256, and the bound tests that FAILED in it. The patched functions and the bound test files were compared with the code state at which each log was recorded.

| Scenario | v2.0.0 | v2.0.1 | Mutation and patched code | Specificity | Evidence (bound tests that failed) |
|---|---|---|---|---|---|
| AE-20 | NC-1, NC-1b, NC-2 | **NC-1, NC-2** | NC-1: `FirebaseTokenVerifier._verify` returns a fixed identity; NC-2: issuer check removed (SDK and wrapper) | NC-1 broad, NC-2 targeted | NC-1: AT-02 malformed, AT-02 signature, AT-03..05 claims; NC-2: AT-03..05 claims (W1; `auth/` and `test_auth_verifier.py` byte-identical W1 → now) |
| AE-21 | NC-8api, NC-9 | **NC-9, NC-15** | NC-9: `main._authorized_session` with `user_id` cleared; NC-15: `main._with_verified_identity` returns the request unchanged | targeted | NC-9: AT-09..11; NC-15: AT-10, AT-11 (W2; both functions and `test_auth_api.py` identical W2 → now; the rest of `main.py` changed after W2) |
| AE-22 | NC-3, NC-3b, NC-3c, NC-3api | **NC-3, NC-3api** | `MemorySessionRegistry.resolve` ignores the owner uid | targeted | AT-12..18, AT-20, AT-45, two-users, session-ownership error (NC-3 re-run on the final code today) |
| AE-24 | NC-10, NC-10b | **none (Option B)** | — | — | NC-10/10b broke only emulator and start-up tests. NC-1 breaks the AT-21 outage tests but bypasses verification entirely, so it is **not** used as an outage-specific control |
| AE-25 | NC-6, NC-12 | **NC-6** | `RunManager.start` with the lock disabled | targeted | AT-28, AT-29, AT-30, once-at-a-time (W3 and re-run today) |
| AE-16, 17, 23, 27, 28 | unchanged ids | schema only | as recorded | targeted | each control has ≥ 1 cited log in which a bound test failed |

Removed and not cited anywhere: NC-1b, NC-8api, NC-3b, NC-3c, NC-10, NC-10b, NC-12 (test-enforced).

## 3. Implementation (new files only)

| File | sha256 (16) | Role |
|---|---|---|
| `ai_service/evaluation/agent_eval/nc_evidence_v2_0_1.json` | `433f6691e73d100f` | Evidence index |
| `ai_service/evaluation/agent_eval/build_scenarios_v2_0_1.py` | `3c23554d47f54750` | Builds v2.0.1 from v2.0.0; changes only `negative_control` / `negative_control_note`; refuses to overwrite |
| `ai_service/evaluation/agent_eval/agent_scenarios_v2_0_1.json` | `6f981c78f2c84424` | Dataset v2.0.1 (40 scenarios; source hash = v2.0.0) |
| `ai_service/evaluation/agent_eval/run_agent_eval_v2_0_1.py` | `cf289de7d93abee3` | Entry point: loads the v2 runner unchanged, points it at v2.0.1 in its own process, adds control-evidence validation (unbound, missing, hash-mismatched or non-failing evidence → ERROR) |
| `ai_service/test/agentic/test_agent_eval_v2_0_1.py` | `df52d318f685df95` | Frozen historical hashes; field-only diff; removed controls absent; AE-24 → PASS_PARTIAL; evidence validation incl. negative cases; live check of every cited log |
| `ai_service/evaluation/agent_eval/results_v2_0_1/agent_eval_v2_0_1_2026-11-23_offline.json` | `67058aa87af3f99f` | Result |

The v2 runner file is not modified. The entry point replaces `DATASET` and `validate` in its own loaded copy of the v2 module only.

## 4. Validation (OEB-1; network isolation not proven)

| Run | Result |
|---|---|
| `run.py v201_tests` (first attempt) | 32 tests: 31 passed, **1 failed**: a fixture defect in the new test (names not in `test_*.py::test_*` form, which the evidence parser requires); the validator behaved correctly. Kept as evidence |
| `run.py v201_tests_2` (after fixing the fixture names only) | **32 / 32 passed** (`test_agent_eval_v2_0_1`, `test_agent_eval_v2`, `test_agent_eval_v1_1`, `test_agent_eval_runner`); guard: 0 refused, no `.env` |
| v2.0.1 evaluation (`queue_v201.py`, allow-listed environment, RAM gate 3.32 GB) | 371 bound cases: **369 passed, 2 skipped**; guard (final pytest process): 0 refused, no `.env` |

## 5. Effect of Option B

| Item | v2.0.0 (attempt 4) | v2.0.1 |
|---|---|---|
| AE-24 | PASS | **PASS_PARTIAL** (no valid outage-specific control) |
| L1 (PASS / PARTIAL / FAIL / NOT_EXECUTED / BLOCKED) | 30 / 2 / 0 / 1 / 2 | **29 / 3 / 0 / 1 / 2** |
| L2 | 2 / 1 / 0 / 0 / 1 | 2 / 1 / 0 / 0 / 1 |
| L3 | 0 / 0 / 0 / 0 / 1 | 0 / 0 / 0 / 0 / 1 |
| HG-AUTHENTICATION | PASS | **PASS_WITH_UNTESTED_SCENARIOS** |
| Gates with untested scenarios | 4 | **5** (plus HG-DELETION UNTESTED) |
| Overall | NO_HARD_GATE_FAILURE_WITH_UNTESTED_GATES | unchanged |
| Every other scenario verdict | — | identical |

**Portfolio claim impact:** "certificate-outage handling is tested" stays true (19 cases pass); "outage handling is mutation-verified" is **not** claimable. Authentication coverage should be described as PASS with one partially verified scenario.

## 6. Limitations

Historical controls NC-1, NC-2, NC-9 and NC-15 were not re-run on the final code (F-27, awaiting owner approval); their patched functions and bound test files are unchanged since the logs were recorded, but other code changed. Same author for system, tests and evaluation. Offline results say nothing about real model behaviour.
