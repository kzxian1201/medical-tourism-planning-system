# 10 — Regression test results (2026-12-03)

- **Code:** HEAD `1aea18b` + the uncommitted working tree (doc 12 §F).
- **Mode:** offline. No live model, Firebase or browser.
- **RAM:** 4.4–5.2 GB free before each heavy run (gate: 3 GB). Suites ran sequentially.
- **Evidence:** `ai_service/evaluation/master_eval_2026_12/results/`.

| # | Suite | Command | Result | Exit |
|---|---|---|---|---|
| 1 | **Backend, full** (unit, integration, agent, API, SSE, auth, E2E-in-process, RAG eval tests, reliability) | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider ai_service/test --junitxml=…/junit_backend_full.xml` | **3341 passed, 16 skipped, 0 failed** (440.7 s) | 0 |
| 2 | Agent and system scenarios + security | `PYTHON_DOTENV_DISABLED=1 FINAL_EVAL_RESULTS_DIR=…/results pytest test_final_eval_v1_scenarios.py test_final_eval_v1_security.py --junitxml=…/junit_agent_system.xml` | 30 passed | 0 |
| 3 | Reliability evidence set (runtime fallback 19, closure 20, sprint 33, observability 16, OD-4 44, WS-F E2E 10, IC-2 32, independent v2 10, perf 1) | `PYTHON_DOTENV_DISABLED=1 MASTER_EVAL_RESULTS_DIR=… pytest <9 files> --junitxml=…/junit_reliability.xml` | 185 passed | 0 |
| 4 | **Frontend unit** | `cd frontend && node --import ./test/support/register.mjs --test "test/*.test.mjs"` (the CI command) | **340 passed, 0 failed, 0 skipped** | 0 |
| 5 | Frontend type check | `npx tsc --noEmit -p tsconfig.json --strict` | 0 errors | 0 |
| 6 | **Frontend production build** | `npm run build` | Compiled; 11/11 static pages | 0 |
| 7 | Backend ↔ frontend contract (generated types) | `python scripts/gen_frontend_types.py --check` | No drift | 0 |
| 8 | RAG comparison | `python -m …rag_method_comparison.run_comparison --date 2026-12-03` | Complete; k=3 reproduces the frozen 1 Dec results | 0 |
| 9 | Independent evaluation v1 / v2 | `python -m …independent_eval_v1.run …`; `python -m …independent_eval_v2.run_v2 --date 2026-12-03 --out …` | 36/36; 14/14 (reference judge) | 0 / 0 |
| 10 | Live judge guard | `python -m …independent_eval_v2.run_v2 --date 2026-12-03 --live` | Refused (4 guard failures), as intended | 3 |

## Skipped tests

There are 16 skips, the same count as the baseline (3295/16 earlier today; 3158/16 on 2 Dec). **No new skip was added.**

| Count | File | Reason |
|---|---|---|
| 15 | `test_db01_postgres_process_restart` (2), `test_r2b_persistence_and_api` (3), `test_r3_s1_redo_session` (6), `test_wave0_1c_retry_ledger_migration` (4) | Need `GOCARE_TEST_POSTGRES_URI` (a throwaway Postgres database) |
| 1 | `test_live_bounded_v1_harness` | Real Gemini calls not authorised |

**Relevant to this sprint:**
- `RetryRecord` gained an optional `fallback` field (default `None`). It round-trips through the in-memory checkpointer in every graph test.
- The Postgres retry-ledger migration tests are among the environment-dependent skips. Re-run them against a throwaway database before production use.

## SSE contract

**Event types and payloads are unchanged.**

| Evidence | Result |
|---|---|
| Frontend tests (340) | Pass against the unchanged contract |
| Generated-types check | No drift |
| `test_department_agent_tokens_never_reach_sse` | Department tokens dropped |
| `test_tokens_outside_departments_are_still_streamed` | Chat text kept |
| `test_at54_tracing_stays_off` | Pass |
| Existing SSE and disconnect suites | Pass in run 1 |

## Assertions changed this sprint (none weakened)

- `test_reliability_sprint_20261203.py::test_12`:
  - **Before:** `fp.RUNTIME_FALLBACK_ENABLED is False`.
  - **After:** `fp.RUNTIME_FALLBACK_WIRED is True`.
  - **Why:** the feature is now implemented. The same test still asserts that visible partial output blocks switching and that the only blocker is `no_verified_fallback_candidate`.

No other existing assertion was edited.

## Safety invariants preserved

doc 08 maps all 12 invariants to passing evidence (`coverage_gaps: []`).
