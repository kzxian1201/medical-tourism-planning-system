# 02 — Offline Regression and Integration Results (run of record 2026-11-28)

**Environment:** Windows 11, Python 3.11 `.venv` (backend), Node.js (frontend), local only. The RAM gate (≥ 3.0 GB free) was checked before every execution: 3.36–4.31 GB free, so no run was BLOCKED. `GOCARE_RUN_REPORTS=0` and `-p no:cacheprovider` were used for the backend suites. No test, assertion or expected value was edited.

**Code under test:** HEAD `9adb8605` plus the uncommitted Phase 3–5 working tree (57 entries, `00` §1). The test code is unchanged by this assessment.

## 1. Suite results

| # | Suite | Command | Baseline (Phase 5 report, same tree) | Current result | PASS | FAIL | SKIP | Duration | Notes |
|---|---|---|---|---|---:|---:|---:|---|---|
| 1 | Backend agentic (CI suite) | `.venv/Scripts/python.exe -m pytest ai_service/test/agentic -q -p no:cacheprovider` | 2903 / 0 / 16 | **PASS** | 2903 | 0 | 16 | 218.4 s | 2,919 collected in 114 files. 490 warnings (resource and deprecation; not failures). Log: `artifacts/assessment-20261128/logs/be_agentic.txt` |
| 2 | Frontend unit (`node --test`) | `cd frontend && node --import ./test/support/register.mjs --test "test/*.test.mjs"` | 340 / 0 | **PASS** | 340 | 0 | 0 | 9.7 s | 27 test files |
| 3 | TypeScript (`tsconfig.json`) | `npx tsc --noEmit -p tsconfig.json` | 0 errors | **PASS** | — | 0 errors | — | 11 s | |
| 4 | TypeScript (CI variant, `jsconfig.json`) | `npx tsc --noEmit --jsx preserve -p jsconfig.json` (run on the file, not by copying over `tsconfig.json` as CI does) | 7 errors | **PASS (= baseline)** | — | 7 errors | — | 15 s | All 7 are in `components/ui/LiquidGlassModal.tsx` (pre-existing, untouched). CI reports these and does not enforce them. |
| 5 | Contract schema current | `python scripts/gen_frontend_types.py --check` | clean | **PASS** | — | — | — | <5 s | exit 0 |
| 6 | Generated TS types match the schema | `npx json2ts … -o <scratch>/contract.ts` then a diff with `types/generated/contract.ts` | match | **PASS** | — | — | — | <5 s | Written to scratch, so the tracked file was not touched |
| 7 | Lint | `npm run lint` | clean | **PASS** | — | 0 | — | 7 s | "No ESLint warnings or errors" (`next lint` deprecation notice only) |
| 8 | Production build | `npm run build` | OK | **PASS** | — | — | — | 28 s | 10 static routes; `/plan` 18.4 kB, 288 kB first load |
| 9 | Demo-mode capture through the real FastAPI app (graph, gates, pauses, resume) | `GOWELL_DEMO_REPLAY_OUT=artifacts/demo/replay-20261128/capture pytest ai_service/test/agentic/test_ws_f_demo_replay_capture.py` | 3 / 0 | **PASS** | 3 | 0 | 0 | 1.3 s | 6 scenarios, 15 steps captured. Also part of suite 1. |
| 10 | Agent DRY pass L01–L10 + zero-cap + cost-guard | `GOWELL_LIVE_EVAL_OUT=… pytest ai_service/test/agentic/test_live_bounded_v1_harness.py` | 4 / 0 / 1 | **PASS** | 4 | 0 | 1 | 8.4 s | The skip is the live pass (not authorised). Part of suite 1. See `04`. |
| 11 | Agent eval v2.0.1 runner (offline L1/L2) | `python ai_service/evaluation/agent_eval/run_agent_eval_v2_0_1.py --out …` | 23 Nov result | **PASS (identical to 23 Nov)** | 369 | 0 | 2 | 89 s | 40 rows, **0 rows changed**. Its pytest selection overlaps suite 1 (not additive). |
| 12 | Firestore rules (emulator) | `frontend/test/rules/firestore-rules.test.mjs` | owner-reported | **NOT TESTED** | — | — | — | — | Needs the Firebase emulator (not available or authorised here) |
| 13 | Browser E2E B3 (real Firebase) | `e2e/test_b3_demo_journey.py` | not run | **BLOCKED** | — | — | — | — | Real Firebase sign-in is a protected operation (`03`) |
| 14 | Legacy pre-overhaul tests | `ai_service/test/legacy_v0` | unmaintained | **NOT APPLICABLE** | — | — | — | — | Excluded by CI (`ci.yml:37`) |
| 15 | Phase 5 browser checks (253) | `phase5…/tools/validate_ui_p5.py` against a stub harness page | 253/253 | **NOT RE-RUN** | — | — | — | — | Needs a temporary harness route in `frontend/pages`. The UI was instead exercised in today's recording (`artifacts/demo/`). |

**Not additive:** suites 9–11 overlap suite 1. No combined total is given.

## 2. The 16 backend skips (all accounted for)

| Count | Files | Reason (verbatim) | Classification |
|---:|---|---|---|
| 15 | `test_db01_postgres_process_restart.py` (2), `test_r2b_persistence_and_api.py` (3), `test_wave0_1c_retry_ledger_migration.py` (4), `test_r3_s1_redo_session.py` (6) | "set GOCARE_TEST_POSTGRES_URI to a throwaway database" | **BLOCKED**: needs a disposable PostgreSQL (database mutation not authorised) |
| 1 | `test_live_bounded_v1_harness.py:283` | "REAL GEMINI API CALLS NOT AUTHORISED (needs GOWELL_LIVE_EVAL=1 and a valid owner authorisation file)" | **BLOCKED**: live model not authorised |

SKIP is never counted as PASS.

## 3. Coverage by business-rule area (collected tests; **the groups overlap, do not add them**)

| Area | Collected tests | Files | Representative files |
|---|---:|---:|---|
| Authentication, ownership, isolation | 405 | 11 | `test_auth_*`, `test_session_ownership.py`, `test_thread_isolation.py`, `test_route_inventory.py` |
| HITL, selection, resume, concurrency | 474 | 14 | `test_r3_*`, `test_r2b_verified_selection.py`, `test_p01_*`, `test_session_runs.py`, `test_disconnect_integrity.py` |
| Budget and currency | 315 | 9 | `test_ws_c_budget_gate.py`, `test_e2[0-2]_*`, `test_w2_3_budget_validation.py`, `test_c6_positive_prices.py` |
| Medical recovery | 390 | 8 | `test_s6b*`, `test_e3_recovery_disclosure.py` |
| Finalization and verification | 222 | 8 | `test_p01_reapproval_and_finalize.py`, `test_p01_verdict_acceptance.py`, `test_r7a_*`, `test_od3_*` |
| Graph, workflow, retry, tool limits | 305 | 11 | `test_graph_flow.py`, `test_retry_classification.py`, `test_tool_call_limits.py` |
| Offline end-to-end API, whole system, demo mode | 93 | 6 | `test_ws_f_e2e_acceptance.py`, `test_whole_system_offline.py`, `test_e5*` |
| Evaluation tooling | 498 | 22 | `test_rag_*`, `test_agent_eval_*`, `test_live_*`, `test_qualification_*` |
| Tools | 374 | 18 | `test_*_tool.py`, `test_async_http_tools.py`, `test_external_tools_switch.py` |

## 4. Failures and classification

**No failures in any executed suite.** No pre-existing failure, no regression, and no environment or infrastructure failure.

## 5. Reconciliation with history

| Historical figure | Today | Same scope? |
|---|---|---|
| Phase 5: backend 2903/16, frontend 340, tsc 0/7, lint clean, build OK | Identical | Yes (same tree) |
| 26 Nov final closure: backend 2903/0/16, frontend 331 | The backend is identical; the frontend has +9 tests (Phase 3–5 added `p4_composer_route`, `p5_listed_time`, and others) | The frontend scope grew |
| 23 Nov run of record: 2,245 tests, 2 failed | Superseded (different code; the two boundary failures were since resolved) | No |

## 6. Remediation performed in this gate

None. No defect was found in the executed suites. See `REMEDIATION_CHANGE_LOG.md`.

## 7. Raw evidence

`artifacts/assessment-20261128/logs/` holds the backend, frontend, tsc, lint and build logs (saved as `.txt`, because `*.log` is git-ignored) and the per-file collection counts (`per_file.txt`). Evaluation outputs are in `artifacts/assessment-20261128/eval/`.

## 8. Addendum (2026-11-28, CI baseline closure; the run of record above is unchanged)

**Active KB tests in clean CI.** Three tests need the Active KB, `ai_service/src/db/medical_knowledge.db`. That file is git-ignored (`.gitignore:169`) and can't be reproduced from tracked data: `kb_rebuild.py` produces the seed-faithful KB, which is a different dataset.

The affected tests:
- `test_data_integrity_checks.py::test_A1_the_existing_assets_are_assessed_honestly_and_the_kb_is_untouched`
- `test_qualification_and_unified_gate.py::test_Q1_build_is_deterministic_and_reads_only`
- `test_rag_dataset_v4.py::test_V09_v3_and_active_kb_are_unchanged_and_rollback_is_removing_the_candidate`

**How they behave now:**
- Each one is skipped **only** when that exact file is absent, with the reason "Active KB fixture absent: …".
- Their assertions are unchanged. No substitute or synthetic database is created.
- Where the file exists (the developer machine), all three run; they passed on 2026-11-28.
- **In clean CI they are skipped, not passed.** What they guard is therefore not verified by CI until an approved Active KB fixture exists.

**Line endings of frozen evidence.** These pins are hashes of CRLF bytes:
- `agent_eval_v2*`
- `rag_method_eval_v2`
- `data_provenance_v1`

`.gitattributes` keeps those 7 files `eol=crlf` on every checkout, and `test_evidence_line_endings.py` guards that. No pinned hash was changed.

**Frontend type check in CI.** CI now runs `npx tsc --noEmit -p tsconfig.json --strict` as a blocking step. The former step copied `jsconfig.json` over `tsconfig.json`, which type-checked Next's bundled `.d.ts` files and reported 15 upstream errors, none in application code.
