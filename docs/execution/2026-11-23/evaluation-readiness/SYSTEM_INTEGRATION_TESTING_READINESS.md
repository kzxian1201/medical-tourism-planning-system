# System integration and usage testing: readiness package

2026-11-23. **Preparation only; no browser test was run.** Separate from RAG and agent evaluation.

## 1. Categories. One never proves another.

| Category | What runs | Status |
|---|---|---|
| Unit | One module | Executed offline (registry, run owner, settings) |
| Component | Verifier and dependency; frontend hook and context with replaced fetch | Executed offline |
| API integration | Real FastAPI app, verifier, registry, graph, saver; scripted agents | Executed offline, in process |
| Browser E2E (B3) | Real browser, frontend, backend in demo mode, demo Firebase project | **NOT_EXECUTED: owner-run** |
| Live model | Real providers | BLOCKED: approval and budget |
| External service | Firebase, flights, weather, PostgreSQL | BLOCKED: not authorised |

**Not covered by anything executed so far:** the frontend and backend halves have not talked to each other over HTTP after the cutover. Each was tested against the same contract. B3 is the first test of the join.

## 2. Journey coverage

| Step | API integration (offline) | Browser |
|---|---|---|
| 1 Sign in | Token forms, AT-01 to 08 | B3 |
| 2 Create session | AT-07, `POST /sessions` | B3 |
| 3 Enter requirements | AT-10, 11a; date and budget suites | B3 |
| 4 Retrieve knowledge | Catalogue and RAG suites. Demo mode does not search the KB | - |
| 5 Generate plan | Scripted agents | B3 (demo) |
| 6 HITL pauses | R3, E-5A, thread isolation | B3 up to logistics |
| 7 Clarify or correct | Redo tests, S1 | Not in B3 |
| 8 Resume | R3, AT-28 | B3 (hotel choice) |
| 9 Recovery rules | S6-B1, E-3, E-5A | Not in B3 |
| 10 Budget and policy | W2-3, E-2, unknown-cost tests | Not in B3 |
| 11 Logistics | R7a, E-5A | B3 reaches the pause |
| 12 Finalize | P0-1, AT-17 | **Not in B3** |
| 13 Final result | E-2, E-3 view tests | **Not in B3** |
| Refresh and reconnect | AT-52, AT-53 | Not in B3 |
| Account switch | `auth_client` AC-11 to 13, 17, 18; S6B0 RS1 to RS3 | Not in B3 |
| Concurrent requests | AT-28 to 30 | Not in B3 |

## 3. Proposed browser cases (synthetic account only)

| ID | Case | Expected |
|---|---|---|
| SI-01 | Full journey to the final plan | Finalized; no booking claim; unknown prices shown as unknown |
| SI-02 | Every stream request carries the header; body has no user id | Already asserted in B3 (edited, not run) |
| SI-03 | Refresh in the middle of a run, then a message | 409 message, later the same pause; no second run |
| SI-04 | Backend restart, then a message | Clear "no longer available" message and a working new-plan button |
| SI-05 | Sign out during an answer; sign in as account B | Nothing of A is shown or sent |
| SI-06 | Old plan from history after a restart | As SI-04 |
| SI-07 | Two tabs, same plan, both choose | One applies; the other shows the busy message |
| SI-08 | Missing treatment date; recovery conflict | INCOMPLETE or BLOCK shown; no approval possible |
| SI-09 | Invalid budget; currency mismatch | Stops with its reason |
| SI-10 | Backend down at start | Start error with "Try again", which works once the backend is up |
| SI-11 | Token expired (revoked refresh) | One refresh, then the sign-in message |
| SI-12 | Interrupted step | "Run this step again" returns the options; nothing approved |

## 4. How to run B3 (owner)

> **Historical status (notice added 23 Nov 2026):** The B3 run instructions in this section predate owner decision OD-07 (B3 ON HOLD; `docs/execution/2026-11-23/v1.0-portfolio/OWNER_DECISION_REGISTER.md`) and are superseded by it. They must not be used to authorise or launch B3. Current prerequisites: `docs/execution/2026-11-23/v1.0-portfolio/REPRODUCIBLE_SETUP_AND_DEMO_GUIDE.md` §5.

1. Backend environment: `GOCARE_DEMO_MODE=1`, `GOCARE_FIREBASE_PROJECT_ID=<the demo project id>`, `GOCARE_ENV=dev` (or unset), **`POSTGRES_URI` empty**. `FIREBASE_AUTH_EMULATOR_HOST`, `FIREBASE_CONFIG` and `GOOGLE_APPLICATION_CREDENTIALS` must not be set.
2. The backend fetches Google's public certificates, so it needs internet access; it sends no credential.
3. Start it with `python run_server.py` (one worker), start the frontend, then run the command in the header of `e2e/test_b3_demo_journey.py`.
4. Record: date, HEAD, output, RAM. A skip is a skip.

If start-up stops, the message names the variable, never its value.

## 5. Evidence rules
PASS, FAIL, BLOCKED, SKIPPED, NOT_EXECUTED per case and per category. No real patient data. No case is upgraded from another category's result. A failed B3 after the cutover means: stop, keep the evidence, and restore backup B2 for the demo if needed.

## 6. Decisions needed

> **Historical status (notice added 23 Nov 2026):** The B3 recommendations SI-D1 to SI-D3 below predate owner decision OD-07 (B3 ON HOLD; `docs/execution/2026-11-23/v1.0-portfolio/OWNER_DECISION_REGISTER.md`) and are superseded by it. They must not be used to authorise or launch B3. Current prerequisites: `docs/execution/2026-11-23/v1.0-portfolio/REPRODUCIBLE_SETUP_AND_DEMO_GUIDE.md` §5.

| # | Decision | Recommended |
|---|---|---|
| SI-D1 | Owner runs B3 before 27 November | **Yes. This is the demo gate** |
| SI-D2 | Extend B3 with SI-01, 03, 04, 05, 07, 12 | Yes, after a first green B3 |
| SI-D3 | A second synthetic account for SI-05 | Yes |
