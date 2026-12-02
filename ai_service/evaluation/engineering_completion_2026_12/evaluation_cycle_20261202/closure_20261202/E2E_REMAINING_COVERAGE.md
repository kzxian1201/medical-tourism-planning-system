# Signed-in E2E: remaining coverage and prerequisites

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (`CHANGE_MANIFEST.json`) |
| Evidence class | Preparation only - no browser run, no Firebase interaction |


## Missing scenarios (skipped without credentials)

| Test | What it proves |
|---|---|
| `e2e/test_b3_demo_journey.py::test_wrong_password_is_rejected_and_stays_on_login` | Firebase rejects a wrong password; no session |
| `::test_signed_in_user_reaches_the_profile_and_plan_pages` | sign-in, profile and plan pages for a real (synthetic) user |
| `::test_synthetic_hotel_selection_resumes_the_session_on_the_real_backend` | signed-in chat, SSE, approval pause, selection, resume on the backend (demo mode) |
| `::test_an_unreachable_backend_shows_a_connection_error` | signed-in error handling |

Not covered even with credentials: live model output, persistence across reload / restart, backend authentication of
LangGraph sessions (separate production gap), signed-in journey with a live model (needs the live authorisation too).

## Isolated synthetic account: minimum requirements

- Firebase project **`gowell-my-demo`** (the demo project the tests and `firestore.rules` name) - never a production project.
- One Email/Password user created by the owner in the Firebase console; synthetic email (e.g. a dedicated test
  address), strong random password; no admin role, no custom claims, no service-account key.
- Permissions needed: only what `firestore.rules` already grants every signed-in user - read/write under
  `artifacts/<web app id>/users/<own uid>/...`. Nothing else.
- Data written: the account's profile and plan sessions (synthetic). Nothing is booked.
- Delivery: the owner sets `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD` in the shell for the run only; never committed,
  printed, traced or screenshotted (the test file enforces this); delete or rotate the password afterwards.
- Run: backend in demo mode (`PYTHON_DOTENV_DISABLED=1 GOCARE_DEMO_MODE=1 POSTGRES_URI=` + `GOCARE_FIREBASE_PROJECT_ID`
  from `frontend/.env.local`), frontend on :3000, each e2e file in its own pytest process.

No credential was requested or used; authentication was not bypassed.
