# Execution summary: RAG v1.2, agent evaluation alignment, engineering readiness

## Status by category
| Category | Items |
|---|---|
| **Implemented and tested** | RD-1, RD-2, RD-3 (runner v1.2; 8 tests; 2 runs); RD-6 (dataset v1.2; test proves only the 10 annotations changed); RD-5 and RD-4 preservation (asserted); RD-8, RD-9, RD-11 (scenarios v1.1 + runner v1.1; 6 tests; partial run 42 cases passed) |
| **Implemented, not fully tested** | the full 20-scenario v1.1 run was not executed (memory); unchanged scenarios rely on the 20 Nov v1 run; v1.2 reproducibility was not re-run |
| **Reviewed / specified only** | RD-10 (ambiguous-intent behaviour defined; AE-02 stays BLOCKED: no production intent stage); RD-14 (lock design) |
| **Appended** | ER-9, ER-10, ER-11 in `comprehensive-improvement/00_ERRATA_AND_SUPERSESSION.md` (original 14 lines byte-identical) |
| **Deferred** | RD-12 (Demo gate not met); RD-4 (owner deferral); the RD-11 optional expected-fail test |
| **Blocked by resources** | RD-13: 1.05-1.29 GB free RAM and no disposable test-database URI configured → AE-14 = **HISTORICAL_EVIDENCE_NOT_REPRODUCED** (18 Nov record in `docs/progress/wave0-phase0-status-2026-11-18.md` preserved). PostgreSQL 18 is running, but it was not configured or used |
| **Needs further owner approval** | per-session lock implementation (RD-14 design); intent stage for AE-02; SEC-01 (AE-17); AE-06/AE-07 coverage after the Demo; AE-14 re-run; a full v1.1 agent run when memory allows; renaming N4 (test code) |

## Key results
- **RAG v1.1 → v1.2:** retrieval unchanged (P@3 0.412, R@3 0.974). Evidence coverage active 16/27 → **15/26 pairs (11/19 unique records)**, staged 26/26 (19/19). Unit match active 2/2, staged **0/0 n/a** (4 ranges not observed; no mismatch). New cost conformance **7/7 on both KBs** (no invented price, currency or unit). Cost range accuracy unchanged (5/7, 3/7).
- **Agent v1.1:** AE-05a PASS (28 cases), AE-05b PASS (4), AE-19 PASS (10), AE-02 BLOCKED, AE-17 KNOWN_FAIL. HG-CROSS-SESSION = KNOWN_FAIL; overall KNOWN_HARD_GATE_FAILURE.
- **RD-14 findings:** work runs inside the SSE generator, so a lock acquired there can only report "busy" as an SSE event. Recommended: in-process per-thread lock + idempotency key now; PostgreSQL advisory lock for multi-worker deployments. 9 concurrency test scenarios specified.
- **Observation (not acted on):** PostgreSQL listens on all interfaces (`0.0.0.0:5432`).

## Tests executed
| Command | Result |
|---|---|
| `pytest ai_service/test/agentic/test_rag_eval_v1_2.py` | 8 passed |
| `pytest ai_service/test/agentic/test_agent_eval_v1_1.py ai_service/test/agentic/test_agent_eval_runner.py` | 12 passed |
| `run_rag_eval_v1_2.py` on the active KB and on the staged KB | 2 result files |
| `run_agent_eval_v1_1.py --scenarios AE-02,AE-05a,AE-05b,AE-17,AE-19` | 42 test cases passed |

Skipped: full suites, full agent run, PostgreSQL tests, browser E2E, live models.

## Git
- Before: 0 staged / 61 modified / 215 untracked.
- After: 0 / 61 / 234 (+19 new files). The only pre-existing file changed is the errata file, by append (it is untracked).
- Protected hashes unchanged: v1.1 dataset, runner and results; v1 scenarios, runner and result; both KBs; owner-review files.

## New files (19)
- **RAG v1.2:**
  - `ai_service/evaluation/rag_v1_2/build_dataset_v1_2.py`
  - `ai_service/evaluation/rag_v1_2/rag_eval_dataset_v1_2.json`
  - `ai_service/evaluation/rag_v1_2/run_rag_eval_v1_2.py`
  - `ai_service/evaluation/rag_v1_2/results/rag_v1_2_2026-11-21_active-db-repo-code.json`
  - `ai_service/evaluation/rag_v1_2/results/rag_v1_2_2026-11-21_staged-db-repo-code.json`
- **Agent scenarios v1.1:**
  - `ai_service/evaluation/agent_eval/build_scenarios_v1_1.py`
  - `ai_service/evaluation/agent_eval/agent_scenarios_v1_1.json`
  - `ai_service/evaluation/agent_eval/run_agent_eval_v1_1.py`
  - `ai_service/evaluation/agent_eval/results/agent_eval_v1_1_2026-11-21_changed-scenarios.json`
- **Tests:**
  - `ai_service/test/agentic/test_rag_eval_v1_2.py`
  - `ai_service/test/agentic/test_agent_eval_v1_1.py`
- **Documents** (8, in `docs/execution/2026-11-21/evaluation-v1-2/`): the deliverables listed in the brief, including this summary.

Stopped after this scope.
