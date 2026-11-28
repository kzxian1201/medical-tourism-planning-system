# 03 — Real HTTP / Browser E2E Readiness

**Verdict:** a real signed-in browser E2E run is **BLOCKED**. It needs a real Firebase sign-in in the owner's project (test B3), which is a protected operation. Everything that could be run without that was run over real local HTTP today, and is reported separately below. Nothing mocked is labelled as real E2E.

## 1. Why the full journey can't be run here

| Prerequisite | State | Effect |
|---|---|---|
| Firebase sign-in (frontend) | Needs a real account in the owner's Firebase project. **Not authorised** for this task. | Every planning request needs an ID token |
| Backend token verification | `FirebaseTokenVerifier` checks real tokens against Google's public certificates. There is **no auth-off setting**, and the emulator variable is **refused** at start-up (`auth/settings.py`). | A fake token can't be used, and none was attempted |
| Firestore (profile, session metadata) | Real project only. The emulator rules tests weren't run. | Profile load and save can't be exercised |
| Durable checkpoints | Memory only (a Postgres test DB is not authorised) | Restart behaviour can only be checked as "state is lost" |

No auth bypass, test route or emulator wiring was added (it would weaken a protected boundary).

## 2. What was run over real local HTTP today (2026-11-28)

Setup:
- The backend ran with `uvicorn ai_service.main:app` on 127.0.0.1:8000, in demo mode (`GOCARE_DEMO_MODE=on`). `.env` loading was disabled (`PYTHON_DOTENV_DISABLED=1`), there was no database (`POSTGRES_URI=` empty), tools were stubbed (`EXTERNAL_TOOLS` empty), and the project id was a placeholder (`gowell-demo-local`).
- The frontend ran as a production build (`next start`) on 127.0.0.1:3100.

| # | Check | Result | Status |
|---|---|---|---|
| H1 | `GET /health` | `{"status":"ok","environment":"dev","components":{"graph_engine":"ready"},"demo_mode":true,"scenario_id":"gocare-demo-jakarta-kl-knee-v1"}` | **PASS** |
| H2 | `POST /sessions` without a token | 401 | **PASS** |
| H3 | `POST /chat/stream` without a token | 401 | **PASS** |
| H4 | `POST /sessions` with a malformed bearer token | 401 (a malformed token is not a JWT, so no certificate fetch should be needed; backend outbound traffic was not separately monitored) | **PASS** |
| H5 | The frontend shows the real service mode from `/health` | The banner reads "DEMO MODE · synthetic data · nothing here is a real hospital, price, booking or availability (gocare-demo-jakarta-kl-knee-v1)" | **PASS** |
| H6 | Signed-out `/plan` | "Log in to start planning", with no planning UI exposed | **PASS** |
| H7 | Signed-out `/profile` | Redirects to `/login` | **PASS** |
| H8 | The browser makes no external network calls on signed-out pages | 0 requests outside 127.0.0.1 (Playwright route log, `artifacts/demo/recording-20261128/output/recording_log.json`) | **PASS** |
| H9 | CORS | The default allow-list is `http://localhost:3000` and `http://127.0.0.1:3000`. Another origin needs `CORS_ORIGINS` (with port 3100 and no `CORS_ORIGINS`, the banner correctly showed "Service mode unknown") | **PASS** (fails closed). Recorded as an operator note. |

The workflow itself (graph, pauses, gates, resume) was driven through the **real FastAPI app in process** (ASGI, with a test identity at the dependency layer) by `test_ws_f_demo_replay_capture.py` and `test_ws_f_e2e_acceptance.py`. That is **offline integration evidence, not browser E2E**.

## 3. Journey readiness matrix

| # | Step | Real HTTP + browser today | Offline integration evidence | Status for real E2E |
|---|---|---|---|---|
| 1 | Open the application | Yes (H5, H8) | — | **PASS** |
| 2 | Authenticate | No | `test_auth_*` (dependency layer) | **BLOCKED** (B3) |
| 3 | Profile loads | No | FE `s6b0_profile_sync`, `s6b1_profile_dates_sync` | **BLOCKED** |
| 4 | Start a new plan | No | `test_auth_api.py` (`/sessions`) | **BLOCKED** |
| 5–8 | Submit → backend → LangGraph → nodes | No | replay capture (real app, ASGI) | **BLOCKED** |
| 9–11 | HITL pause → user responds → resume | No | `test_r3_hitl_input.py`, replay scenarios 1, 3, 6 | **BLOCKED** |
| 12–14 | Verification → finalization → final plan shown | No | replay scenario 1; `test_p01_*` | **BLOCKED** |
| 15 | History | No | FE history page reads Firestore session metadata; the finished plan is **not saved** | **BLOCKED** (and the finished plan isn't persisted: `G-P1-01`) |
| 16 | Refresh | No | The plan is lost on reload, by design (`PLAN_NOT_SAVED_NOTE`) | **BLOCKED** (expected: lost) |
| 17 | Ownership boundaries | Partly (H2–H4) | `test_session_ownership.py`, `test_thread_isolation.py` | **PARTIAL** |

### Failure scenarios

| Scenario | Offline evidence | Real E2E |
|---|---|---|
| Network interruption mid-stream | `test_disconnect_integrity.py` | BLOCKED |
| Timeout | `test_p01_s4_timeout.py`, `test_gemini_transport_bound.py` | BLOCKED |
| Duplicate submission / repeated clicks | `test_session_runs.py` ("session busy"); FE `c1_ids_clicks` | BLOCKED |
| Mid-workflow refresh | The plan is not saved (by design); the session pause stays on the server until restart | BLOCKED |
| Expired session (token) | `test_auth_dependency.py` (401 → "Sign in again to continue.") | BLOCKED |
| Duplicate resume | `test_r3_hitl_input.py`, `test_session_runs.py` | BLOCKED |
| Backend restart | Memory registry and checkpoints are lost; the session then returns 404 (`test_r3_s1_redo_session.py`, memory variant) | BLOCKED (Postgres variant also skipped) |
| Cross-user access | `test_session_ownership.py` (foreign = unknown → 404; mismatched `user_id` → 403) | BLOCKED |

## 4. Reproducible plan for the owner-run real E2E (B3)

1. Use an **isolated Firebase test project** or a dedicated test account. Never a personal account with real health data.
2. Backend: `GOCARE_DEMO_MODE=on`, `GOCARE_FIREBASE_PROJECT_ID=<test project>`, `EXTERNAL_TOOLS` unset, `POSTGRES_URI` unset, `uvicorn ai_service.main:app --host 127.0.0.1 --port 8000`.
3. Frontend: `frontend/.env.local` pointing at the test project; `npm run dev` on port 3000 (matches the default CORS list).
4. Run `e2e/test_b3_demo_journey.py`, which is frozen and covers the journey up to the logistics pause. Then continue by hand to the final plan, history, refresh and sign-out.
5. Record: the commit hash, the B3 output, screenshots, and the Firestore documents written (paths only).
6. Clean up: delete the test account's Firestore data and the test user.

Until this is done, the portfolio must say: "the signed-in browser journey has not been verified end to end. The workflow was verified through the real API in process, and the frontend over real local HTTP for signed-out pages."
