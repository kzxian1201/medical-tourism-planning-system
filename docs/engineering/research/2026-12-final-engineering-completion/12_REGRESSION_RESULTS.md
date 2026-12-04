# 12 — Regression results (2026-12-04)

**Code under test:**
- HEAD `1aea18b` plus the uncommitted working tree (doc 01).
- All runs offline.
- Run sequentially, with RAM checked before heavy runs: 4.0–4.2 GB free (gate 3 GB).

**Evidence:** `ai_service/evaluation/final_engineering_completion_2026_12/results/`.

| # | Suite | Command | Passed | Failed | Skipped | Duration | Exit | Mode |
|---|---|---|---|---|---|---|---|---|
| 1 | **Backend, full**: unit, integration, agent, API, SSE, auth, session, governance, RAG, reliability, fallback, observability, redaction, judge, perf | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider ai_service/test --junitxml=…/junit_backend_full.xml` | **3361** | 0 | **16** | 202 s | 0 | Offline; mock/scripted models |
| 2 | Targeted sprint set: completion 3, RAG ablation 8, redaction 9, perf 1, agent/system scenarios + security 30, runtime fallback 19, observability 16, judge 10 | `PYTHON_DOTENV_DISABLED=1 MASTER_EVAL_RESULTS_DIR=… FINAL_EVAL_RESULTS_DIR=… pytest <9 files> --junitxml=…/junit_targeted.xml` | 96 | 0 | 0 | 27.7 s | 0 | Offline; writes the agent/system/perf results |
| 3 | **Frontend unit** | `cd frontend && node --import ./test/support/register.mjs --test "test/*.test.mjs"` | **340** | 0 | 0 | 7.5 s | 0 | Local |
| 4 | **TypeScript strict** | `npx tsc --noEmit -p tsconfig.json --strict` | 0 errors | — | — | — | 0 | Local |
| 5 | **Production build** | `npm run build` | 11/11 static pages | — | — | — | 0 | Local |
| 6 | Backend ↔ frontend contract | `python scripts/gen_frontend_types.py --check` | No drift | — | — | — | 0 | Local |
| 7 | RAG ablation | `python -m …rag_ablation.run_ablation --date 2026-12-04 --write-candidates` | Complete; runtime functions = frozen lists 41/41 | — | — | ≈ 6 s | 0 | Local model (precomputed) |
| 8 | Coverage summary | `master_eval_2026_12.summarize` (RES → today's results) | 16/16 agent, 14/14 system, `coverage_gaps: []` | — | — | — | 0 | Reads results |

**Comparison with the baseline:**
- Backend: 3341 → **3361** passed (+20: the three new test files). Skipped 16 → **16**. 0 failures.
- Frontend: 340 → 340.
- The frontend working tree is unchanged (`git status frontend`: clean).

## Skipped tests: 16, unchanged and explained

| Count | Test file | Reason (legitimate requirement, preserved) |
|---|---|---|
| 2 | `test_db01_postgres_process_restart` | Needs `GOCARE_TEST_POSTGRES_URI` (throwaway Postgres) |
| 3 | `test_r2b_persistence_and_api` | Same |
| 6 | `test_r3_s1_redo_session` | Same |
| 4 | `test_wave0_1c_retry_ledger_migration` | Same. Includes the retry-ledger migration that would carry the new optional `RetryRecord.fallback` field |
| 1 | `test_live_bounded_v1_harness` | Real Gemini calls not authorised |

## Assertions changed this sprint

**None.** The only edit to an existing test file added a p90 value to the benchmark's percentile helper (`test_master_perf_benchmark_20261203.py`). No assertion was touched, and no failure was converted into a skip.

## Integration checks

| Check | Result |
|---|---|
| Streaming contract | Frontend 340/340 against the unchanged contract; backend SSE and disconnect suites in run 1; department tokens never reach SSE |
| Error boundary | Exception text reaches the log only (WS-F suites); run reports hold the class name only; external traces hold the class name only (new, doc 06) |
| Evidence metadata | Governance and IC-1 suites over all retrieval strategies; `test_real_kb_no_record_presented_as_verified` |
| CI | **Not run.** Nothing is committed or pushed. CI runs only after the owner commits (doc 13) |
