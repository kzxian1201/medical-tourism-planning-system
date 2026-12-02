# Browser E2E (2026-12-01)

## Environment

**Execution level.** Browser E2E. A real headless Chromium ran against the local stack:

| Component | Detail |
|---|---|
| Browser | Playwright 1.55.0 on the global Python 3.11.9, Chromium 1187 |
| Frontend | `next dev` on 127.0.0.1:3000 |
| Backend | uvicorn on 127.0.0.1:8000 with `GOCARE_DEMO_MODE=1`, scripted agents and memory checkpoints. It was started with `PYTHON_DOTENV_DISABLED=1`, so no production key was ever in the process |
| Network control | The B3 network allow-list was enforced: only the local app, Firebase Auth/Firestore and Google Fonts hosts were allowed, and any other request fails the test |
| Health check | `/health` reported `demo_mode: true` and scenario `gocare-demo-jakarta-kl-knee-v1` before any test ran |

Both servers were stopped after the runs.

## Results

| Suite | Passed | Failed | Skipped |
|---|---|---|---|
| `e2e/test_b3_demo_journey.py` (existing B3) | 4 | 0 | 4 (need the synthetic account) |
| `e2e/test_final_closure_signed_out.py` (new) | 8 | 0 | 0 |
| **Total** | **12** | **0** | **4** |

**Scenarios that passed:**

| ID | Scenario | Source |
|---|---|---|
| B3 | Backend reports demo mode | existing |
| B3 | Home page with demo banner | existing |
| B3 | Login form renders | existing |
| B3 | Profile page redirects a signed-out visitor to login | existing |
| FC01 | `/plan` shows the "Log in to start planning" gate with no chat input | new |
| FC02 | `/plan/history` shows its sign-in gate | new |
| FC03 | An unauthenticated `/chat/stream` from the browser (an AG-11 question) is refused 401 JSON, with no stream | new |
| FC04 | An unauthenticated `/sessions` call is refused 401 | new |
| FC05 | Register and forgot-password pages render | new |
| FC06 | Privacy and terms pages render | new |
| FC07 | Home page has no uncaught page errors | new |
| FC08 | An unknown route returns 404 | new |

**First-run correction.** FC01 and FC02 first expected a redirect to `/login`, which is what `/profile` does. The screenshots showed that the plan pages instead render an in-page sign-in gate by design. The test expectation was corrected; the app was not changed. Both screenshots are kept.

**Evidence.**
- `browser_e2e/artifacts/*.png`: one screenshot per new scenario.
- `browser_e2e/artifacts/*.console.json`: console errors per new scenario.
- `browser_e2e/junit_b3.xml` and `browser_e2e/junit_signed_out.xml`.
- `browser_e2e_results.json`.
- Backend and frontend logs: `final-eval-evidence-20261201/logs/e2e_*.log`, outside the repository.

## BLOCKED: Stage 1 signed-in journeys

The following require signing in with the synthetic Firebase demo account. Its credentials (`GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD`) are not available in this environment. No auth bypass, token forgery or Firebase mock was introduced to get around this.

- start a planning session;
- submit a valid request;
- agent progress and SSE updates in the UI;
- results rendering;
- changing a preference;
- confirming or rejecting an option;
- HITL pause and resume in the UI;
- the AG-11 block in the UI;
- the backend-outage message while signed in.

At the API level these behaviours are covered by in-process tests (AG-01 to AG-12 and SYS-01 to SYS-14 re-run 30/30; AG-11 R1–R10). Those tests are not browser evidence.

**Stage 2 (expansion to 30–50) and Stage 3 (reliability repeats): NOT RUN.** The directive makes expansion conditional on a stable Stage 1, and the core signed-in journeys are blocked. Adding more signed-out variants would only inflate the count.

**Unblock.** Provide the synthetic demo account credentials as environment variables, then run:

`python -m pytest e2e/test_b3_demo_journey.py -v -p no:cacheprovider`

The signed-in AG-11 browser scenario would still need to be written.
