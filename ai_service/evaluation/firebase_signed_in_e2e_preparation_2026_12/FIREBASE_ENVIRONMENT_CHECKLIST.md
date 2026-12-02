# Firebase environment checklist

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Variable names only - no values |


No `.env.example` convention exists in the repository, so none was created; existing `.env` / `.env.local` were not
modified or printed.

| Where | Variable | Purpose | Secret? |
|---|---|---|---|
| frontend `frontend/.env.local` | `NEXT_PUBLIC_FIREBASE_API_KEY`, `_AUTH_DOMAIN`, `_PROJECT_ID`, `_STORAGE_BUCKET`, `_MESSAGING_SENDER_ID`, `_APP_ID`, `_MEASUREMENT_ID` | Firebase web SDK config (already present) | public web config, but do not paste into reports |
| frontend | `NEXT_PUBLIC_BACKEND_BASE_URL` | backend URL (http://127.0.0.1:8000 for local) | no |
| backend (shell) | `GOCARE_FIREBASE_PROJECT_ID` | audience/issuer for ID-token verification | no |
| backend (shell) | `GOCARE_DEMO_MODE=1`, `PYTHON_DOTENV_DISABLED=1`, `POSTGRES_URI=` | demo backend, no .env parsing, memory checkpoints | no |
| backend - must NOT be set | `FIREBASE_AUTH_EMULATOR_HOST`, `FIREBASE_CONFIG`, `GOOGLE_APPLICATION_CREDENTIALS` | startup refuses them (`src/auth/settings.REFUSED_VARS`) | - |
| E2E shell | `GOWELL_E2E_EMAIL`, `GOWELL_E2E_PASSWORD` | the synthetic account (owner sets, run only) | **yes - never written anywhere** |
| E2E shell (optional) | `GOWELL_E2E_FRONTEND`, `GOWELL_E2E_BACKEND` | override default URLs | no |

Same-project check (no value printed): the value of `NEXT_PUBLIC_FIREBASE_PROJECT_ID` in `frontend/.env.local` must equal
`GOCARE_FIREBASE_PROJECT_ID` in the backend shell. Verified on 2026-12-02 that the frontend value equals
`gowell-my-demo` (the project named in `firestore.rules`), comparison only.
