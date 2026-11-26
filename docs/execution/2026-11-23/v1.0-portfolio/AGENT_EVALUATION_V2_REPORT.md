# Agent Evaluation v2 report (offline)

2026-11-23. Independent of RAG and SIT (OD-10). **Offline only: scripted or mocked agents; live models never called (live coverage 0). An L1/L2 pass is never a claim about real model quality.** v1 and v1.1 datasets, runners and results are unchanged (hash-frozen by `test_agent_eval_v2.py`).

## 1. Inputs

| Item | Value |
|---|---|
| Dataset | `ai_service/evaluation/agent_eval/agent_scenarios_v2.json`, sha256 `23d00f9e…`; 40 scenarios = 20 copied from v1.1 (only AE-16 and AE-17 changed, test-enforced) + AE-20..AE-39 |
| Builder | `build_scenarios_v2.py` (refuses to overwrite; reads v1.1, never writes it) |
| Runner | `run_agent_eval_v2.py` sha256 `3379d01b…`, extends v1.1 and v1 runners (unchanged: `52ca2480…`, `655a666f…`) |
| Layers | L1 deterministic offline 35, L2 controlled synthetic faults 4, L3 live 1 |
| New rules | Per-layer counts; a new security scenario without a recorded negative control cannot be PASS; L3 must stay BLOCKED |
| Result | `results/agent_eval_v2_2026-11-23_offline.json`; log `v1.0-evidence-20261123/runner/out/queue/agent_v2.log` |
| Execution | two pytest processes (one collection pass, then one run of the 371 bound test cases): **369 passed, 2 skipped (PostgreSQL opt-in)**, exit 0, 63.7 s |
| Guard coverage | The OEB-1 guard (`-p oeb_guard` via `PYTEST_ADDOPTS`) was loaded in both pytest processes, but both wrote the same record file, so the stored record (`…/queue/agent_v2.oeb.json`: 0 refused connections, project `.env` not opened) covers **only the final (run) process**. The collection process's record was overwritten. Process chain: `queue.py` (parent; allow-listed environment) → `run_agent_eval_v2.py` (runner) → two pytest child processes. Neither `queue.py` nor the runner process loaded the guard (neither imports an `ai_service` module); only the two pytest children did |

## 2. Verdicts

| Layer | Scenarios | PASS | PASS_PARTIAL | FAIL | NOT_EXECUTED | BLOCKED |
|---|---|---|---|---|---|---|
| L1 | 35 | 30 | 2 | 0 | 1 | 2 |
| L2 | 4 | 2 | 1 | 0 | 0 | 1 |
| L3 | 1 | 0 | 0 | 0 | 0 | 1 |

**Overall: NO_HARD_GATE_FAILURE_WITH_UNTESTED_GATES.** Rates are not pooled across layers.

| Scenario | Verdict | Reason |
|---|---|---|
| AE-02 Ambiguous intent | BLOCKED | No intent stage exists (v1.1 finding, unchanged) |
| AE-14 Restart on PostgreSQL | NOT_EXECUTED | 2 opt-in tests skipped (no disposable database authorised) |
| AE-16 Duplicate request | **PASS** (v1.1: PASS_PARTIAL) | Concurrent duplicates now tested (AT-28, AT-29) |
| AE-17 Cross-user access | **PASS** (v1.1: KNOWN_FAIL, still KNOWN_FAIL in v1.1) | Session ownership tests AT-12..18, 17, 47, 48 |
| AE-26 Deleted account | BLOCKED | Wave 4 not authorised |
| AE-27 Disconnect during a run | PASS_PARTIAL | AT-52 b does not detect early release (historical NC-6b result) |
| AE-31 Prompt injection in tool output | BLOCKED | No fault model or test exists |
| AE-32 Verifier cannot grant itself acceptance | PASS_PARTIAL | Tests pass, but no recorded negative control (none was invented) |
| AE-37 Abstention | PASS_PARTIAL | Tool-level only; what the planner says after an empty result needs L3 |
| AE-39 Live task success, tokens, cost, latency | BLOCKED | OD-08, OD-19 |
| All other 30 | PASS | bound tests passed |

### Hard gates

| Gate | Status |
|---|---|
| HG-UNAUTHORIZED-TOOL, HG-MISSING-EVIDENCE, HG-INVALID-RESUME, HG-RECOVERY-PASS, HG-CROSS-SESSION, HG-AUTHENTICATION | PASS |
| HG-UNAPPROVED-TRANSITION, HG-FINALIZE-VALIDATION, HG-UNVERIFIED-AS-VERIFIED, HG-CONCURRENCY | PASS_WITH_UNTESTED_SCENARIOS |
| HG-DELETION | UNTESTED |

## 3. Coverage of the requested dimensions

| Dimension | Scenarios | Status |
|---|---|---|
| Intent routing / ambiguous intent | AE-02 | BLOCKED (no intent stage) |
| Missing information | AE-04, AE-11 | PASS |
| Tool selection | AE-06 | PASS (allow-lists) |
| Tool argument correctness and limits | AE-34 | PASS (requests carry the user's facts; limits stop calls) |
| Retrieval integration | AE-07, AE-35 | PASS |
| Evidence grounding | AE-07, AE-30, AE-12 | PASS (stamp overrides the model; status never upgraded) |
| Unknown-value handling | AE-12, AE-36 | PASS |
| Abstention | AE-37 | PASS_PARTIAL |
| HITL pause/resume | AE-13, AE-15 | PASS |
| Finalization and reapproval | AE-19, AE-23 | PASS |
| Authentication / session ownership | AE-20, AE-21, AE-24 | PASS |
| Cross-session isolation | AE-17, AE-22 | PASS |
| Failure recovery | AE-08, AE-09, AE-18, AE-29, AE-33 | PASS |
| Duplicate / concurrent | AE-16, AE-25, AE-27, AE-28 | PASS, AE-27 partial |
| Trajectory | AE-01, AE-03, AE-10 | PASS (deterministic route) |
| Final response | AE-38 | PASS (basis disclosed; no booking claim; synthetic labels) |
| Latency and cost | AE-39 | BLOCKED (live only; offline timings are not agent latency) |

## 4. Negative controls re-run in this programme (OEB-1 runner, mutation plugins from the W2/W3 evidence, repository unchanged)

| Control | Mutation | Tests run | Result | Reading |
|---|---|---|---|---|
| NC-3 | Registry ignores the owner uid | `test_session_ownership.py`, `test_thread_isolation.py` (54) | **21 failed** (incl. AT-12..18, AT-17, AT-20, AT-45) | Isolation tests detect the defect |
| NC-6 | Session lock disabled | `test_disconnect_integrity.py` (18) | **8 failed** (incl. AT-28, AT-29, AT-30, AT-52 a/b/d/e, AT-58) | Concurrency tests detect the defect |

Other controls (NC-1..30) are historical evidence in the W1–W3 backups and were not re-run.

## 5. Execution record (no result was edited)

| Attempt | Outcome | Kept as |
|---|---|---|
| 1 | Runner error: Windows command line too long (WinError 206) with 371 test ids | `…/queue/agent_v2_attempt1_winerror206.log` |
| 2 | Ran (369 pass, 2 skip) but pytest ran in the repository root, so pydantic-settings opened the project `.env` (OEB-1 deviation; 0 outbound connections) | `results/agent_eval_v2_2026-11-23_attempt2_repo-cwd_env-opened.json` |
| 3 | Wrapper defect: `Path` rewrote `/` in parametrised ids; pytest ran nothing, every bound scenario read FAIL | `results/agent_eval_v2_2026-11-23_attempt3_wrapper-defect.json` |
| 4 (authoritative) | 369 pass, 2 skip, `.env` not opened, verdicts identical to attempt 2 | `results/agent_eval_v2_2026-11-23_offline.json` |

Fixes were confined to `run_agent_eval_v2.py` (pytest @argfile; empty working directory; string paths). v1 and v1.1 runners were not touched.

## 6. Limitations

Scenarios bind existing tests written by the same author as the system; a scenario is only as strong as its tests. Offline results show the system's handling of model output, not the model's behaviour. No live trajectory, token, cost or latency data exist. Labels and expected behaviours need owner review (ND-5).

## 7. Reproduce

The authoritative run (attempt 4) was started by `v1.0-evidence-20261123/runner/queue.py agent_v2` from the repository root with an allow-listed environment. **Approximate command, not an exact reproduction:** it sets the same variables but does not reproduce the queue's allow-list (which removed every other variable and set a minimal `PATH`), nor its RAM gate (Git Bash, repository root; `<runner>` = `E:/Utar/Degree/Y3/FYP/FYP 2/v1.0-evidence-20261123/runner`):

```bash
PYTHON_DOTENV_DISABLED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 POSTGRES_URI= \
GOOGLE_API_KEY=dummy GOCARE_ENV=dev GOCARE_RUN_REPORTS=0 \
LANGCHAIN_TRACING_V2=false LANGSMITH_TRACING=false LANGSMITH_TRACING_V2=false \
PYTHONPATH="<runner>/plugin;$(pwd -W)" PYTEST_ADDOPTS="-p oeb_guard" OEB_RECORD=<new record file> \
  .venv/Scripts/python.exe -B ai_service/evaluation/agent_eval/run_agent_eval_v2.py --out <new file>
```

The queue also removed all other variables (allow-list in `queue.py`); the command above does not do that. The runner itself runs pytest from an empty temporary working directory with absolute test paths.
