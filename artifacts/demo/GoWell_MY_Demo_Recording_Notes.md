# GoWell MY: Demo Recording Notes (2026-11-28)

## 1. What was recorded

| Item | Value |
|---|---|
| File | `artifacts/demo/recording-20261128/output/GoWell_MY_Portfolio_Walkthrough_20261128.webm` |
| Format | WebM, VP8, 1440 × 900, 25 fps, about 842 kb/s, 32.6 MB. There's no MP4: no system ffmpeg or H.264 encoder is installed, and Playwright's bundled ffmpeg is VP8/WebM only. |
| Duration | **5:09.72** (container); the recorder measured 310.4 s |
| Recorded | 2026-11-28, 17:47–17:52 (UTC+8) |
| sha256 | `d59cd13ee23785a662f3ef1e8741c8803fdfcb888f1acab0118c15b705defcf3` |
| Scenario id | `gocare-demo-jakarta-kl-knee-v1` (unchanged) |
| Branding | GoWell MY |
| Recorder | `artifacts/demo/recording-20261128/record_walkthrough.py` (Playwright 1.55, Chromium headless) |
| Log | `artifacts/demo/recording-20261128/output/recording_log.json`: scene timestamps, the banner text read from the page, **0 blocked external requests** |

## 2. What kind of recording it is

**A portfolio walkthrough. It is NOT the final signed-in end-to-end product demo.**

| Part | Content | Real? |
|---|---|---|
| Part 1 (0:14–1:46) | The real GoWell MY frontend, production build (`next start`, 127.0.0.1:3100), **signed out**: homepage, register (consent checkbox ticked; nothing submitted), `/plan` signed out, Privacy Policy (Draft) | Real product, real HTTP. The service banner comes from the real demo-mode backend's `/health`. |
| Part 2 (1:46–4:53) | A replay of **real backend runs** captured today from the current source (`test_ws_f_demo_replay_capture.py`): FastAPI app, LangGraph graph, budget and recovery gates, pauses and resume. The real frontend components (`PlanSummaryDisplay`, `FinalizedPlanDisplay`) render each step, next to the run's decision trace. | Real backend logic. **Scripted** models, **fictional** data. A replay, not live interaction. |
| Cards (0:00–0:14, 4:53–5:09) | Title and closing cards stating what the recording is and isn't | Presentation |

Captions are drawn in an overlay. They are not part of the product.

## 3. Why the signed-in run is not recorded

The workspace (`/plan` signed in, Planning Brief, Concierge, live pauses) needs a **real Firebase sign-in**. The backend verifies real Firebase ID tokens, has no auth-off switch, and refuses the emulator. Signing in to the owner's Firebase project is a protected operation that was not authorised for this task, so no auth bypass was added. **Missing prerequisite:** an owner-run session in an isolated Firebase test project (see `GoWell_MY_Demo_Script.md` §3 and `docs/assessment/03_REAL_HTTP_E2E_READINESS.md` §4).

## 4. Environment

- **Backend:**
  - command: `PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= GOCARE_DEMO_MODE=on GOCARE_ENV=dev GOCARE_FIREBASE_PROJECT_ID=gowell-demo-local EXTERNAL_TOOLS= GOCARE_RUN_REPORTS=0 LANGSMITH_TRACING=false CORS_ORIGINS=http://127.0.0.1:3100 .venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000`;
  - `.env` was **not loaded**;
  - no database;
  - stub tools;
  - the project id is a placeholder, so no token can ever verify.
- **Frontend:** `cd frontend && npm run build && npx next start -H 127.0.0.1 -p 3100`. Next.js reads `frontend/.env.local` itself (public Firebase web config); it was not opened by the assessor. No Firebase network request happened on the signed-out pages (route log).
- **Replay:**
  1. `GOWELL_DEMO_REPLAY_OUT=artifacts/demo/replay-20261128/capture pytest ai_service/test/agentic/test_ws_f_demo_replay_capture.py`
  2. `npx tailwindcss -c tailwind.config.js -i styles/globals.css -o ../artifacts/demo/replay-20261128/replay.css --content "./components/**/*.tsx,./pages/**/*.tsx,./scripts/build_demo_replay.mjs" --minify`
  3. `node --import ./test/support/register.mjs scripts/build_demo_replay.mjs <capture> <site> <css>`
- **Network:** every browser request outside 127.0.0.1:3100, 127.0.0.1:8000/health and file:// was aborted and logged. 0 were attempted.

## 5. Takes

| Take | Result | Reason |
|---|---|---|
| 1 | **Rejected** (moved out of the repository) | The banner showed "Service mode unknown" because the 3100 origin wasn't in the backend CORS list, while the caption said "demo mode". The replay's dark template also reduced heading contrast. |
| 2 | **Accepted** | The banner reads "DEMO MODE · synthetic data · …" (the recorder now aborts otherwise), and the replay column has a light canvas (presentation style only). |

## 6. Known limitations visible in the video

- The replay page uses fallback serif fonts: the product's self-hosted fonts load through `next/font` and aren't in the static replay.
- The replay template is dark around the light components.
- The unrecognised-request result is drawn as an "Itinerary" card (G-P1-05).
- A MYR budget is refused (G-P1-03). That's a real limitation, shown deliberately.
- The budget is "incomplete" because the return flight is never priced (D-14).
- No credentials, personal data or real patient data appear: the browser profile was fresh and signed out, and the data is fictional.
