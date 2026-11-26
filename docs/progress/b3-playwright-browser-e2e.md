# E-5B B3 — Playwright browser tests up to the logistics pause: acceptance record

Part of the E phase (branch `overhaul/2026-11`). Base: `045948d`. Not committed (owner decision D-6).

**Status: ACCEPTED (bounded scope)** by the project owner in the 18–30 Nov execution brief (written
2026-11-17): "B3 verifies the browser workflow up to the Logistics Pause." This record states that scope
and its evidence limits; it adds no further acceptance.

## What B3 is
`e2e/test_b3_demo_journey.py` (Python Playwright 1.55, cached Chromium; no new dependency): 8 tests
against the locally running frontend (`127.0.0.1:3000`) and demo-mode backend (`127.0.0.1:8000`).
Real: frontend, demo backend (scripted agents, synthetic scenario), Firebase Auth and Firestore of
`gowell-my-demo` with the synthetic account. Simulated: one backend outage, inside the browser only.

Safety: `/health` must report demo mode and the synthetic scenario before any chat request; a network
allow-list (local app, Firebase Auth/Firestore, Google Fonts) fails the test on any other request;
credentials only from `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD`, never logged.

## Accepted scope (covered)
Signed-out pages and the demo banner; login form; a signed-out visit to `/profile` redirects to `/login`; wrong password
stays on `/login`; signed-in access to `/profile` and `/plan`; the synthetic journey through medical
option and hotel selection, with the session-resume request checked by decoding its payload
(`selected_id` `demo-htl-1`, `status: "resume"`, origin `http://127.0.0.1:3000`, matching CORS) and the
UI reaching the **logistics pause**; a simulated backend outage shows the connection error.

## Not covered (explicitly)
Approving logistics; the finalized-plan browser journey; persistence across a page reload; persistence
across a backend restart. (The finalized plan is covered offline by E-5A only.)

## Evidence and its limits
- **Owner-reported:** 8/8 passed in 27.44 s.
- **Test file:** sha256 `f860151a02ab58ee…` after the D1.3 harness corrections (session-acknowledgement
  wait after sign-in; Firestore probe matched by host and path, still blocked).
- **Corroborating, inferred:** backend run reports in `log/runs/2026-11-17/` show a journey reaching
  the logistics pause at 16:14:35–36 local time, after the D1.3 change (16:09:58). The pass/fail output
  of that run is not stored in the repository.
- **Diagnostics behind the harness corrections (D1–D1.3):** a Firestore WebChannel connectivity probe
  was traced to the test's own full-page navigation aborting the app's automatic post-login session
  write (run 5 of 5 in the D1.1 diagnostic). Test-only fix; no application change.

## Known findings recorded, not fixed
- The app starts an automatic session after login and starts another on each full page load that
  happens before the first write is acknowledged (`frontend/contexts/SessionContext.tsx`), which can
  leave orphan sessions.
- Run-report filenames (`HHMMSS-<thread>`) can collide within one second.
