# Authentication E2E (2026-12-06)

**Status: signed-out PASS (NEWLY_EXECUTED); signed-in BLOCKED.**

**Why signed-in is blocked:** no test-account credentials were available to this session.
- The brief says an account was supplied in the conversation, but no credential appears in it.
- `GOWELL_E2E_EMAIL` and `GOWELL_E2E_PASSWORD` are unset in the process environment and in `.env`.
- No account was created, guessed or modified.

**Architecture (inspected):**
- The frontend uses the Firebase JS SDK.
- The backend verifies Firebase ID tokens (`ai_service/src/auth`), with `GOCARE_FIREBASE_PROJECT_ID` required. Start-up fails closed without it, as observed today: `AuthConfigurationError: GOCARE_FIREBASE_PROJECT_ID is required`.
- `/sessions` and `/chat/stream` require a token. Another user's session is answered like an unknown one (404).
- The auth emulator is refused by the backend by design.

## Signed-out: real browser (`e2e/signed_out_e2e_2026-12-06.json`)

**Environment:**
- Chromium 140.0.7339.16 via Playwright 1.55.0.
- `next dev` on 127.0.0.1:3000.
- Uvicorn on 127.0.0.1:8000, demo mode. `/health` showed `demo_mode true`, `execution scripted_replay`, `tools mock`.
- The backend project id was the placeholder `demo-gowell-e2e`, so no real token is ever verified.
- RAM: 4.28 GB free before launch.

| ID | Test | Result |
|---|---|---|
| B3-1 | backend reports demo mode with the synthetic scenario | PASS |
| B3-2 | home page loads with the demo banner | PASS |
| B3-3 | login page renders its form | PASS |
| B3-4 | `/profile` sends a signed-out visitor to login | PASS |
| FC01 | plan page shows a sign-in gate and no chat | PASS |
| FC02 | plan history shows a sign-in gate | PASS |
| FC03 | unauthenticated chat request from the browser is refused | PASS |
| FC04 | unauthenticated session creation from the browser is refused | PASS |
| FC05 | register and forgot-password pages render | PASS |
| FC06 | policy pages render | PASS |
| FC07 | home page has no uncaught page errors | PASS |
| FC08 | unknown route returns not found | PASS |
| B3 signed-in ×3 | profile/plan pages, synthetic hotel resume, unreachable-backend error | SKIPPED (no account) |
| B3 wrong password | — | DESELECTED: it would send a sign-in attempt to the Firebase project in `frontend/.env.local`, which may be production |

**Total: 12 passed, 3 skipped, 1 deselected.**

**Harness note:** running both files in one pytest process gave 8 setup errors ("Playwright Sync API inside the asyncio loop"), because the session-scoped `browser` fixture is re-created in the second module. Run them in separate processes; this is how the 8 FC tests passed. P3 harness issue; the test files were not changed.

**Console errors:** FC03, FC04 and FC08 each log one console error. These are the expected 401 and 404 responses; the tests assert them. All other tests logged 0.

## Signed-out: real HTTP against the running backend

| Request | Status | Body |
|---|---|---|
| `POST /sessions`, no token | 401 | "Sign in again to continue." |
| `POST /sessions`, `Bearer malformed` | 401 | same |
| `POST /chat/stream`, no token | 401 | same |
| `POST /chat/stream`, `Bearer not-a-jwt` | 401 | same |
| `GET /health` | 200 | fixed vocabulary; no secrets or paths |

Token strings in the backend log: **0 hits**. The 401 response is uniform and leaks no detail.

## Unit and emulator level

| Layer | Status |
|---|---|
| Expired token, invalid token, missing token, cross-user 404, ownership | VERIFIED offline in the full suite (auth group 460/0 in pass 1's daily monitor; SYS-12/13), HISTORICAL_REUSED today plus the full re-run in `regression_test_summary.md` |
| Firebase emulator account deletion | 6/6 in pass 1 today (HISTORICAL_REUSED; `demo-gowell-e2e`, emulators only) |

## Blocked
- **Signed-in journey:** login, session create/retrieve/continue, chat SSE, restore, logout, post-logout refusal. **BLOCKED:** needs test credentials.
- **Cross-user isolation with two real identities:** **BLOCKED.** Only one account was mentioned, and none was usable. Server-side ownership is still covered by SYS-13 and the auth unit tests.
- **Logout:** UI-level only after sign-in; BLOCKED.

**To unblock:** the owner sets `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD` in the shell (never in a file or the chat), confirms that the Firebase project in `frontend/.env.local` is a non-production test project, and starts the backend with that project id. Then run `python -m pytest e2e/test_b3_demo_journey.py -v`.

## Pass 3 (2026-12-06)

**Firebase project identity:** `frontend/.env.local` names the project `gowell-my-demo`. The owner confirmed it is a test project. The name is consistent with that; no independent proof was sought, and no Firebase setting was read or changed.

| Item | Status | Evidence |
|---|---|---|
| Signed-out browser E2E (frontend changed in pass 3) | **PASS**: `test_b3_demo_journey.py` 4 passed, 3 skipped (need an account), 1 deselected (wrong-password test against a live auth service, not run by rule); `test_final_closure_signed_out.py` 8 passed | `pass3/e2e/*.log` (04:41:35–04:41:59Z) |
| Real HTTP against the running backend | **PASS**: `/sessions` and `/chat/stream`, no token → 401, malformed token → 401 | this pass |
| Signed-in E2E | **BLOCKED**: `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD` absent from the environment | — |
| Cross-user isolation with real identities | **BLOCKED**: no second identity; none was created | unit and emulator coverage only (full suite) |

The browser run used the code before the backend-only ended-run HOLD change (§2a of `agent_safety_closure.md`); that change touches no frontend file or contract.
