# 19 — Second sprint regression (2026-12-04)

**Logs:** `ai_service/evaluation/final_architecture_closure_2026_12/regression/`. Suites were run one at a time, with free RAM checked first (4.7–4.9 GB).

| Suite | Command | Result |
|---|---|---|
| Backend, full, run 1 | `POSTGRES_URI= .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -rs ai_service/test` | 3,529 passed, **2 failed**, 16 skipped (`backend_full_2026-12-04_run1_2failed.log`) |
| Backend, full, run 2 (after fixes) | same | **3,531 passed, 0 failed, 16 skipped** (`backend_full_2026-12-04_run2.log`) |
| Frontend unit | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` | **344 / 344** (was 340; +4 `f1_profile_vocabulary`) |
| TypeScript | `npx tsc --noEmit -p tsconfig.json --strict` | exit 0, 0 errors |
| Build | `npm run build` | exit 0 |
| Generated API types | `python scripts/gen_frontend_types.py --check` | exit 0 (no drift) |

**Backend baseline:** the first sprint ended at 3,477/0/16. This sprint adds 54 tests (31 lifecycle, 20 contract, 3 cost guard): 3,477 + 54 = 3,531.

## The two run-1 failures and how they were fixed

Both were caused by this sprint. No assertion was weakened.

| Test | Cause | Fix |
|---|---|---|
| `test_rag_method_eval_v2::test_the_production_tool_reads_only_a_temporary_copy` | The frozen v2 runner's production path ranks **synthetic** records, which are now STAGED (never live) | That one test was designated as a mechanics test (`kb_rights_gate_neutral`) and added to the audited designated set. The frozen runner was not edited. |
| `test_route_inventory::test_at47_the_application_overrides_no_dependency…` | The new LangSmith smoke script, under `ai_service/evaluation`, installed the suite's synthetic identity (`dependency_overrides`, `auth_support`) | **The guard was right.** The script moved into the test tree (`ai_service/test/agentic/langsmith_external_smoke_20261204.py`, not collected). The guard is unchanged. |

## Targeted runs during the sprint

| Area | Result |
|---|---|
| Governance, KB, catalogue, budget, IC-1 and IC-2, retrieval, cost guard, live-harness library, external contract, currency | 1,138 passed, 2 skipped |
| Cost guard (new and C-6) plus live-harness library | 120 / 120 |

## Skipped tests (16): none counted as PASS

| Count | Reason |
|---|---|
| 15 | `set GOCARE_TEST_POSTGRES_URI to a throwaway database` (Postgres persistence; no throwaway database provided) |
| 1 | `test_H3_live_pass`: real API calls are not authorised in a normal run. It **was** run live separately in this sprint (doc 18, runs A and B). |

## Not run

| Item | Reason |
|---|---|
| CI | Nothing is committed or pushed (sprint rule) |
| Playwright / browser E2E | Not part of this sprint's changes |
| RAG v1 / v2 evaluations | Frozen; reconciliation only |
