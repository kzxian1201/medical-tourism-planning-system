# Signed-in E2E execution commands

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Commands only - NOT EXECUTED |


```
# terminal 1 - backend (demo mode; scripted agents, no model call)
PYTHON_DOTENV_DISABLED=1 GOCARE_DEMO_MODE=1 POSTGRES_URI= GOCARE_FIREBASE_PROJECT_ID=gowell-my-demo \
  .venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
curl http://127.0.0.1:8000/health        # expect demo_mode true, scenario gocare-demo-jakarta-kl-knee-v1

# terminal 2 - frontend
cd frontend && npx next dev -H 127.0.0.1 -p 3000

# terminal 3 - only the four signed-in tests (credentials set in this shell only)
python -m pytest e2e/test_b3_demo_journey.py -v -p no:cacheprovider -k "wrong_password or signed_in_user_reaches or synthetic_hotel_selection or unreachable_backend" --junitxml=<out>/junit_signed_in.xml
# authentication regression (no account needed; separate process)
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider ai_service/test/agentic/test_auth_api.py ai_service/test/agentic/test_thread_isolation.py ai_service/test/agentic/test_final_eval_v1_security.py
```

Reports/screenshots: pytest junit at `<out>`; the B3 file's screenshot/trace artefacts follow its own artefact
folder logic (credentials are never screenshotted per the test's safety rules). Cleanup: stop both servers (backend
sessions are memory-only), then the Firestore/Auth cleanup in the setup guide.
Isolation: the browser network allow-list blocks anything except the local app, Firebase Auth/Firestore and Google
Fonts; Firestore rules confine writes to the synthetic uid, so no other user's data can be touched.
