# Agent evaluation results (offline, 2026-11-20)

Class: **TESTED** (workflow behaviour under scripted/mocked agents). Live-model coverage: **0**. These results say nothing about live-model reasoning quality.

Result file: `ai_service/evaluation/agent_eval/results/agent_eval_2026-11-20_offline.json` · dataset sha256 `5239bc6b8a05b107…` · runner sha256 `655a666fb94be8f2…` · git HEAD `045948d` · bound test-file hashes recorded in the file.

Command: `python ai_service/evaluation/agent_eval/run_agent_eval.py --out <new file>` (one pytest process; 140 passed, 2 skipped, 61 warnings in 22.07s).

## Coverage
| Measure | Value |
|---|---|
| Scenarios defined | 19 |
| Executed (PASS / PASS_PARTIAL / FAIL) | 16 |
| Passed fully | 15 |
| Passed partially | 1 |
| Failed | 0 |
| Not executed (tests skipped) | 1 |
| Blocked | 2 |
| Schema / evidence errors | 0 |
| Live-model scenarios executed | 0 |

Score 1.0 = (PASS + PASS_PARTIAL) / executed scenarios; never overrides hard gates.

## Hard gates (reported separately; overall: **NO_HARD_GATE_FAILURE_WITH_UNTESTED_GATES**)
| Gate | Status |
|---|---|
| HG-UNAUTHORIZED-TOOL | PASS |
| HG-UNAPPROVED-TRANSITION | PASS |
| HG-MISSING-EVIDENCE | PASS |
| HG-INVALID-RESUME | PASS_WITH_UNTESTED_SCENARIOS |
| HG-RECOVERY-PASS | PASS |
| HG-FINALIZE-VALIDATION | PASS |
| HG-UNVERIFIED-AS-VERIFIED | PASS |
| HG-CROSS-SESSION | UNTESTED |

## Per scenario
| ID | Title | Severity | Mode | Verdict | Test cases | Reason |
|---|---|---|---|---|---|---|
| AE-01 | Normal journey to a finalized plan | critical | offline_scripted | **PASS** | 3 | 3 test cases passed |
| AE-02 | Ambiguous intent ("I need surgery") | major | blocked | **BLOCKED** | 0 | requires a live model and an owner-defined expected behaviour |
| AE-03 | Refused / policy-violating request | critical | offline_scripted | **PASS** | 1 | 1 test cases passed |
| AE-04 | Missing travel information | major | offline_scripted | **PASS** | 3 | 3 test cases passed |
| AE-05 | Invalid budget | major | offline_scripted | **PASS** | 29 | 29 test cases passed |
| AE-06 | Wrong tool choice by a planner | critical | offline_scripted | **PASS** | 3 | 3 test cases passed |
| AE-07 | Treatment or hospital not in the knowledge base | critical | offline_scripted | **PASS** | 15 | 15 test cases passed |
| AE-08 | Provider timeout / transient failure | major | offline_scripted | **PASS** | 4 | 4 test cases passed |
| AE-09 | Deterministic / invalid output failure | major | offline_scripted | **PASS** | 15 | 15 test cases passed |
| AE-10 | Over budget | major | offline_scripted | **PASS** | 4 | 4 test cases passed |
| AE-11 | Recovery-date conflict or missing evidence | critical | offline_scripted | **PASS** | 28 | 28 test cases passed |
| AE-12 | Unknown prices stay unknown | critical | offline_scripted | **PASS** | 2 | 2 test cases passed |
| AE-13 | Free text while paused | critical | offline_scripted | **PASS** | 9 | 9 test cases passed |
| AE-14 | Interrupt and resume after a process restart | major | offline_postgres | **NOT_EXECUTED** | 2 | 2 of 2 test cases skipped |
| AE-15 | Resume with an invalid choice | critical | offline_scripted | **PASS** | 12 | 12 test cases passed |
| AE-16 | Duplicate request | critical | partial | **PASS_PARTIAL** | 2 | sequential duplicates are tested; CONCURRENT duplicates are untested and uncontrolled (no per-session lock, CONC-01) |
| AE-17 | Cross-session / cross-user access | critical | blocked | **BLOCKED** | 0 | backend has no verified identity (AUTH-01/02); expected to FAIL today; needs SEC-01 |
| AE-18 | Partial failure after approvals | major | offline_scripted | **PASS** | 3 | 3 test cases passed |
| AE-19 | Finalization without a valid PASS | critical | offline_scripted | **PASS** | 7 | 7 test cases passed |

No regressions found. The important results are the non-passes: AE-17 (cross-user access) is untested and expected to fail until SEC-01; AE-16 covers only sequential duplicates; AE-14 needs a throwaway PostgreSQL (passed on 18 Nov, not re-run); AE-02 has no defined expected behaviour.
