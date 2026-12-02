# Signed-in E2E readiness

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Preparation |


| Test (`e2e/test_b3_demo_journey.py`) | Status without credentials |
|---|---|
| `test_wrong_password_is_rejected_and_stays_on_login` | skipped (needs account) |
| `test_signed_in_user_reaches_the_profile_and_plan_pages` | skipped |
| `test_synthetic_hotel_selection_resumes_the_session_on_the_real_backend` | skipped |
| `test_an_unreachable_backend_shows_a_connection_error` | skipped |

Ready: test code, demo backend (smoke-verified), frontend build (green), allow-listed network, credential hygiene in
the test file. Missing: the synthetic account (see `FIREBASE_SYNTHETIC_ACCOUNT_SETUP.md`).

Commands (after the owner sets the two variables in their own shell):

```
# terminal 1 (backend, demo mode)
PYTHON_DOTENV_DISABLED=1 GOCARE_DEMO_MODE=1 POSTGRES_URI= GOCARE_FIREBASE_PROJECT_ID=gowell-my-demo \
  .venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
# terminal 2 (frontend)
cd frontend && npx next dev -H 127.0.0.1 -p 3000
# terminal 3 (each file in its own pytest process)
python -m pytest e2e/test_b3_demo_journey.py -v -p no:cacheprovider
python -m pytest e2e/test_final_closure_signed_out.py -v -p no:cacheprovider
```

Note: the IC-2 hotel notes change visible hotel-card text in the demo journey; the B3 assertions should be re-read
against the regenerated fixture when the run happens (not verifiable without the account).
