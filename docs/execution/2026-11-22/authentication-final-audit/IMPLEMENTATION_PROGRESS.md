# Implementation progress: Waves 1 to 3

Append-only.

## Entry 1: 2026-11-22, pre-flight

| Field | Record |
|---|---|
| Authorization | Owner briefing, Waves 1 to 3 |
| Result | **Stopped at fixed stop condition 1 (RAM)** |
| Source, test, dependency, `.venv` changes | None |
| Documents changed | Seven of the nine files in this folder, by appending; two new files: this one and `FINAL_TEST_EVIDENCE_REGISTER.md`. `FINAL_AUTHENTICATION_AUDIT.md` and `FINAL_TEST_AND_ISOLATION_PLAN.md` unchanged |
| B0, resolver, K1, Waves 1 to 3 | Not started |
| Evaluation v1.2 | Not created: no results to evaluate, and MG-4 |

**To start:** 3 GB free at the moment of each gated step.
**Needed before Wave 2:** MG-1 to MG-3. **Before Wave 3:** MG-8. **Useful:** one sentence on AUTH-OD-03, 06, 09, 11.
Last readings 21:15 to 21:17: 2.38 to 2.50 GB. Gate still closed; session stopped.

## Entry 2: 2026-11-22 21:21, additional approvals recorded

| Field | Record |
|---|---|
| Done | Register section 9; manifest section 7; matrix section 9; plan section 8; gaps status |
| Working tree | `git diff` hash unchanged (`e27652431d83b0f4`); branch and HEAD unchanged; 0 staged |
| RAM | 1.98 to 2.04 GB at 21:20 to 21:21. **Gate closed** |
| Not started | B0, resolver, K1, Waves 1 to 3 |
| Next | B0, when the gate opens |

## Entry 3: 2026-11-22 21:53 to 22:30, B0, Wave 1, part of Wave 2

| Item | Status |
|---|---|
| B0 | **PASS** |
| Wave 1 | **Criteria met, VERIFIED_OFFLINE at component level.** Not connected to any live route |
| Wave 2 | **BLOCKED before the cutover (WB-1).** Independent parts done: unwired registry; Studio entry point removed |
| Wave 3 | NOT STARTED (requires Wave 2 acceptance) |
| Live API | **Unchanged: still unauthenticated** |

**WB-1.** The one-session instruction, section 8, limits frontend changes to the files of MG-1 to MG-3 (test files). Manifest section 1 lists frontend source for Wave 2 (`lib/backendClient.ts`, `hooks/useMedicalAgent.ts`, `contexts/SessionContext.tsx`, `pages/plan/*.tsx`, generated contract). Today that source sends no token, calls no `/sessions` and makes its own session id (searched; `useMedicalAgent.ts:182`, `SessionContext.tsx:426`). Wiring only the backend would refuse every request of the application; changing the source would exceed the latest written limit. Neither was done. FT-1 to FT-3 cannot pass without that source, so the three MG files were not edited (hashes equal to baseline).

**Files created:** `ai_service/src/auth/` (`__init__`, `identity`, `settings`, `firebase_verifier`, `dependency`); `ai_service/src/agentic/session_registry.py`; in `ai_service/test/agentic/`: `auth_support`, `test_auth_settings`, `test_auth_verifier`, `test_auth_dependency`, `test_session_ownership`.
**Files modified:** `requirements.txt` (one line); `ai_service/src/agentic/graph/server.py` (`get_studio_graph` removed, one comment removed, one comment reworded).
**Files removed:** `langgraph.json` (AUTH-OD-23; in Git and in backup W1). `.langgraph_api/` untouched: all entries and the folder itself dated 2026-04-10.
**Not changed:** `main.py`, frontend, existing tests, evaluation, knowledge base. Nothing staged. `log/` gained files from test runs.

**Launch note (not active yet).** After the cutover the service needs `GOCARE_FIREBASE_PROJECT_ID`, accepts only `dev`, `prod`, `production` or unset for `GOCARE_ENV` and `ENV`, and refuses `FIREBASE_AUTH_EMULATOR_HOST`, `FIREBASE_CONFIG` and `GOOGLE_APPLICATION_CREDENTIALS`.

**Next action:** owner decision on WB-1. Then: backup, Wave 2 cutover, Wave 3.

## Entry 4: 2026-11-22 22:39 to 2026-11-23 00:40, Waves 2 and 3, evaluation readiness

| Item | Status |
|---|---|
| WB-1 | Resolved by the owner: the enumerated Wave 2 frontend files are approved, without `pages/profile/index.tsx` |
| Baseline hashes | All approved files equal B0 before editing |
| Wave 2 | **Criteria met offline** |
| Wave 3 | **Criteria met offline** (AT-57 to 59 and controls included) |
| Gate A5 | **Met offline; B3 NOT_EXECUTED (owner-run)** |
| Phases B, C, D | Readiness packages written in `../../2026-11-23/evaluation-readiness/`; nothing implemented or compared |

Details, files, tests, controls, backups, limits: `../../2026-11-23/AUTHENTICATION_COMPLETION_REPORT.md`.
