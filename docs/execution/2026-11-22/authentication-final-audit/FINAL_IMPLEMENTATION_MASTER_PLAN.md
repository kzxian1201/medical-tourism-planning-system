# Final implementation master plan

2026-11-22. **PROPOSED; not authorized.** Files: `FINAL_FILE_CHANGE_MANIFEST.md`. Tests: `FINAL_SECURITY_ACCEPTANCE_MATRIX.md`. Durations are INFERRED working estimates with the gate open; they exclude owner waiting time and rework.

## 1. Can it be finished today? **No.**

| Reason | Detail |
|---|---|
| RAM | 1.58 GB against 3 GB: no install, no test |
| Effort | About 25 to 34 hours for all Waves |
| Owner steps | Decisions, B3, `.env` check, stops |
| Not available at all | Independent review, PostgreSQL tests, network-isolation proof |

**Today, without compromising safety:** decisions; backup B0 (light, file copying); the resolver and Wave 1 code **if** RAM passes the gate; otherwise Wave 1 source may be drafted unverified (IMPLEMENTED_UNVERIFIED), never accepted.

## 2. Architecture (final)

1. Size limit. 2. Verify token (401, 503). 3. Body identity (403). 4. Registry `(verified UID, session id)` (404). 5. Lock (409). 6. Start the **server-owned run**; return the stream that reads it. 7. R3, S1 and graph on the internal thread id. 8. **Lock released when the run ends.**

The registry, lock, runs and tombstone are in one process. Multi-worker safety is not claimed.

## 3. Waves

### Wave 1 Authentication foundation (not connected)

| Item | Content |
|---|---|
| Scope | Immutable identity; strict settings; emulator and Google-variable refusal; SDK verifier with wrapper (`auth_time`, catch-all, short timeout, no exception text); dependency; tests on a throwaway app |
| Dependencies | `firebase-admin==7.4.0` after the resolver |
| Order | B1 -> resolver in scratch -> scratch install, K1 and import checks -> re-read installed source -> project install -> code -> tests |
| Tests | AT-01 to 06, 08, 21, 22, 23 (part); NC-1, 2, 10 |
| Accept | All pass; negative controls fail; no `.env` opened; no installed package changed |
| RAM / external | 3 GB; PyPI during the resolver and install only |
| Duration | 4 to 5 h |
| Depends on | AUTH-OD-03 (provisional), 24, 25, 26; B0 |
| Stop | Any package change; K1 fails; certificate stub not possible without patching SDK internals; any failed test |
| Rollback | Manifest reverse; package list |

### Wave 2 Ownership and isolation (one cutover)

| Item | Content |
|---|---|
| Scope | Registry; saver pairing; protected router; contract; `POST /sessions`; internal thread ids; hashed references; body, text and session limits; frontend client, session creation, 404 and failed-start handling, sign-out abort; deletion wording; Studio decision; fixtures |
| Tests | Matrix section 2; NC-3, 4, 5, 8, 9, 12; existing suites |
| Accept | Cross-user denied on every operation with zero checkpointer calls; every difference in existing suites explained; B3 by the owner |
| RAM / external | 3 GB per batch; B3 (owner) uses the demo Firebase project |
| Duration | 7 to 9 h plus B3 |
| Depends on | Wave 1 accepted; AUTH-OD-06, 09, 27; 23 for the claim; 16 (part); 31 |
| Stop | **Before connecting live routes**; a test change outside AUTH-OD-27; B3 failure |
| Rollback | Whole cutover from B2 |

### Wave 3 Concurrency and streaming

| Item | Content |
|---|---|
| Scope | `session_runs.py`: per-session lock, server-owned run task, reader queue bounded and dropped on detach, hard time limit, single cancel with awaited cleanup, shutdown drain, 2 runs per user; interrupted-session message; 409 in the frontend |
| Tests | AT-28 to 30, 51, 52 (a to f), 53, 56; NC-6, NC-6b |
| Accept | All pass; **NC-6b fails as intended**; R3, P0-1, OD-4, E-5A green |
| RAM / external | 3 GB; none |
| Duration | 4 to 6 h |
| Depends on | Wave 2; AUTH-OD-11, 28, 30 |
| Stop | AT-52 fails or NC-6b does not fail; any workflow regression |
| Rollback | B3 |
| Not claimed | Safety across workers or against direct database writes |

### Wave 4 Account lifecycle

| Item | Content |
|---|---|
| Scope | `adelete_thread` on synthetic threads first (V-6, AT-55); session deletion; account deletion; tombstone; audit; frontend credentials, order, true status |
| Tests | AT-31, 36 to 43, 55; NC-7 |
| Accept | All pass in memory; partial failure reported truthfully; B unaffected; no resurrection |
| Duration | 4 to 6 h |
| Depends on | Wave 3; AUTH-OD-12, 13 (tombstone), 22 |
| Stop | **Before deletion code**; any real account or data |
| BLOCKED | PostgreSQL variants; real Firebase deletion |
| Rollback | B4; deletions not reversible |

### Wave 5 Privacy and environment

| Item | Content |
|---|---|
| Scope | Prompts; logs (NF-18); four tracing variables and `configure(enabled=False)`; `PlanEvaluator` guard; strict environment; CORS; docs off; remaining limits; README; `main.py:746` comment |
| Tests | AT-23, 33 to 35, 47, 49, 54; NC-11 |
| Accept | All pass; prompt content otherwise identical |
| Duration | 3 to 4 h |
| Depends on | AUTH-OD-16, 19, 20 and your `.env` value check; after Wave 2 for `main.py` |
| Stop | A strict value would stop your launch |
| Rollback | B5 |

### Wave 6 Regression and evaluation

| Item | Content |
|---|---|
| Scope | v1.1 unmodified re-run; v1.2; all suites in batches; five reports |
| Tests | AT-50; v1.2; hard gates |
| Accept | Criteria matrix filled from evidence; historical hashes unchanged |
| Duration | 3 to 4 h |
| Depends on | Waves it reports on; AUTH-OD-17 |
| Stop | **Before starting**; any label change outside v1.2 |
| Rollback | Remove the new version |

Each Wave: backup at start, evidence file at exit, status entry.

## 4. Safe parallel work

| May overlap | Why |
|---|---|
| Wave 1 code and the Wave 5 items in `env.py`, `plan_evaluator.py` and the seven tool files | No shared files |
| Wave 2 frontend and backend drafting, against the agreed contract | Different files; joined in one cutover |
| Drafting the v1.2 dataset | New files; final only after evidence |

**Never parallel:** anything touching `main.py`, `SessionContext.tsx`, `callbacks.py` or `session_runs.py`; two test batches; tests and B3. All tests are serial (RAM).

## 5. Order and dates (PROPOSED)

| Date | Work |
|---|---|
| 22 Nov | Decisions, B0; Wave 1 if RAM allows |
| 23 to 24 Nov | Wave 1 exit; Wave 2 to the stop, then cutover and B3 |
| 25 to 26 Nov | Wave 3 |
| **27 Nov** | **Keep or roll back the cutover for the demo** |
| 28 to 29 Nov | Demo rehearsal only |
| After 30 Nov | Waves 4, 5, 6, unless authorized earlier. The tracing fix (NF-17) is small and may be taken earlier with Wave 1 |

## 6. Resource stop rule
Below 3 GB: no install, no test, no service. Documentation and source drafting may continue, labelled IMPLEMENTED_UNVERIFIED.

## 7. Execution status (2026-11-22 evening)
Waves 1 to 3 authorised. Pre-flight passed except RAM. **No Wave has started.** Changes to the plan: NF-25 tests move to Wave 2; limits (AUTH-OD-16) and the deletion wording (AUTH-OD-22) leave Wave 2 because they are open; the former stop before connecting live routes is replaced by the briefing's fixed stop conditions; B3 stays owner-run and NOT_EXECUTED. Wave 2 needs manifest additions MG-1 to MG-3 first; Wave 3 needs the value in MG-8.

## 8. Changes from the second owner message (2026-11-22)
- **Wave 1:** no revocation check (AUTH-OD-03, provisional).
- **Wave 2:** in-memory registry (06); profile rule (09); the three frontend test files of manifest section 7; FT-1 to FT-3, AT-11a, NC-14 added to exit.
- **Wave 3:** 15-minute limit per run with one cancel and confirmed termination (MG-8); AT-57 to AT-59, NC-13 added to exit. The termination check covers the run task **and** checkpoint writes, because writes can outlive the task (audit 4.5).
- All prerequisites named for Waves 1 to 3 are now decided. Only the RAM gate and B0 stand before Wave 1.

## 9. Status (2026-11-22, after execution)
B0 and Wave 1 done. Wave 2 partly done and BLOCKED by WB-1. Wave 3 not started. The plan is otherwise unchanged.

## 10. Status (2026-11-23)
Waves 1 to 3 implemented and verified offline. B3 is the remaining demo gate. Waves 4 to 6 not started, except the AUTH-OD-19 edits named in register section 11.
