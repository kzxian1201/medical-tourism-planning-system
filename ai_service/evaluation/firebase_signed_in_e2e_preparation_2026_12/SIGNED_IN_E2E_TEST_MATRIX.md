# Signed-in E2E test matrix

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Static inspection of `e2e/test_b3_demo_journey.py` - NOT EXECUTED |

| Test | Proves | Prerequisites |
|---|---|---|
| `test_wrong_password_is_rejected_and_stays_on_login` | Firebase rejects a wrong password for the synthetic email; stays on /login | account email (a real user in the project) |
| `test_signed_in_user_reaches_the_profile_and_plan_pages` | sign-in; /profile and /plan load for the signed-in user | email + password |
| `test_synthetic_hotel_selection_resumes_the_session_on_the_real_backend` | signed-in chat over SSE to the demo backend, medical pause, select, hotel select, resume to the logistics pause | email + password + demo backend |
| `test_an_unreachable_backend_shows_a_connection_error` | signed-in user sees a connection error when the backend request is aborted in the browser | email + password + demo backend |

All four carry `@needs_account` (skip unless `GOWELL_E2E_EMAIL` and `GOWELL_E2E_PASSWORD` are set). Common prerequisites:
local frontend on :3000 and demo-mode backend on :8000 (journey tests skip unless `/health` reports demo mode with
`gocare-demo-jakarta-kl-knee-v1`), Playwright Chromium (playwright 1.55.0 present in the global Python).
Static compatibility with IC-2: the hotel/medical cards are selected by their `h3` title, which IC-2 did not change;
the new notes are in the card body. Not verified by execution.
