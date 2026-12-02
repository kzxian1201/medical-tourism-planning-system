# GoWell MY — Final Demo Readiness and Runbook (2026-12-02)

Read-only inspection. Nothing was changed, started, called or committed while preparing this.

This file supersedes, for recording purposes, `engineering_completion_2026_12/final_engineering_closure/FINAL_DEMO_RUNBOOK.md`.
That runbook is a hashed historical snapshot and was left unchanged. Its step 1 ("`GOWELL_KB_RETRIEVAL` unset
(keyword default)") is out of date, because the default became BM25 on 2026-12-02. Nothing else in it conflicts with
this runbook.

## 1. Verified engineering baseline

| Item | Value | Source |
|---|---|---|
| Code | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (not committed) | git |
| Backend full | 3158 passed / 0 failed / 16 skipped (reproduced by the audit) | `regression/backend_audit_run2_junit.xml` |
| Focused | BM25 46/0 · RAG/KB 305/0 · IC-1/IC-2 65/0 | `regression/junit_focused_*.xml` |
| Frontend | 340/340 (recorded run 12:42 +08; no frontend change since) | `final_engineering_closure/regression/frontend_unit.log` |
| Evidence | controlled-execution manifest 66/66; audit manifest 16/16 | `SHA256SUMS.txt` |
| Runtime retrieval default | BM25 (`GOWELL_KB_RETRIEVAL=keyword` is the rollback) | `kb_retrieval.DEFAULT_STRATEGY` |

## 2. What the demo is, and what it is not

| Class | In this demo | How to describe it |
|---|---|---|
| **Replay-based** | `final_engineering_closure/demo/site/index.html`: 6 scenarios, 15 steps, recorded from demo-mode runs at 12:41 +08 (sha256 `ed95f66c…`, manifest-verified, self-contained: no external links) | "A recorded walkthrough of the system running in demo mode." |
| **Demo-mode execution (scripted agents)** | The interactive UI journey (§4). The real graph, gates, validation, IC-1/IC-2 checks, budget gate, pauses and UI run; the four model calls are replaced by scripted outputs | "The real workflow running with scripted agents and synthetic data." **Never** call it live or AI planning. |
| **Actual live agent execution** | **None.** No live LLM has completed a journey. Live evaluation is NOT READY (see `FINAL_REGRESSION_RECONCILIATION_AUDIT.md` §7) | "Not shown; pending a compatibility check." |
| **Static / seeded KB evidence** | **Not exercised by the demo.** Scripted agents never call tools, so no KB search (keyword or BM25), flight, hotel, weather, web or currency service is reached. Clinic and hotel cards come from `ai_service/src/agentic/demo/scenario.py` | If retrieval is discussed, show the offline benchmark results (`rag_bm25_runtime_switch_2026_12/results/lookup_dataset_keyword_vs_bm25.json`), labelled as an offline benchmark |
| **Independently verified external evidence** | **None in the demo.** All providers, prices, flights and hotels are fictional ("(synthetic)"). Hotel accessibility is planner-stated only, and the UI says so | "Nothing here is a real hospital, price, booking or availability." |

The BM25 switch has no effect on the demo path, because no tool is called. Because of that, the 12:41 replay
(captured before the switch) still represents current demo-mode behaviour. This is an inference from the code and
from the passing e5a / demo-journey tests in the current 3158/0 run; the replay was not recaptured.

## 3. Startup

### 3.1 Environment

| Requirement | Detail |
|---|---|
| RAM | ≥ 3 GB free |
| Must be unset | `FIREBASE_AUTH_EMULATOR_HOST` and other emulator variables (startup refuses them) |
| Backend variables (set inline, §3.2) | `PYTHON_DOTENV_DISABLED=1` (the root `.env`, including any real API keys, is not loaded); `GOCARE_DEMO_MODE=1`; `POSTGRES_URI=` (empty: memory checkpointer); `GOCARE_FIREBASE_PROJECT_ID=gowell-my-demo` |
| Leave unset | `GOWELL_KB_RETRIEVAL` (irrelevant to the demo); `CORS_ORIGINS` (default allows `http://127.0.0.1:3000` and `http://localhost:3000`) |
| Frontend | `frontend/.env.local` already has `NEXT_PUBLIC_BACKEND_BASE_URL=http://127.0.0.1:8000` and the Firebase web config for `gowell-my-demo` (verified by name and local URL only) |
| Account (interactive journey only) | the owner's synthetic account in `gowell-my-demo` (see `firebase_signed_in_e2e_preparation_2026_12/SYNTHETIC_ACCOUNT_SETUP_GUIDE.md`) |

### 3.2 Backend — terminal 1 (Git Bash)

```bash
cd "E:/Utar/Degree/Y3/FYP/FYP 2/test/medical-tourism-planning-system"
PYTHON_DOTENV_DISABLED=1 GOCARE_DEMO_MODE=1 POSTGRES_URI= GOCARE_FIREBASE_PROJECT_ID=gowell-my-demo \
  .venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```

PowerShell equivalent: set each variable with `$env:NAME = "value"` (`$env:POSTGRES_URI = ""`) in that window, then
run the same `uvicorn` command. The startup log should show the banner `DEMO MODE: scripted agents and synthetic data
(scenario gocare-demo-jakarta-kl-knee-v1)`.

### 3.3 Demo-mode verification — terminal 3 (Git Bash)

```bash
curl -s http://127.0.0.1:8000/health
#  -> "demo_mode":true,"scenario_id":"gocare-demo-jakarta-kl-knee-v1"
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8000/sessions
#  -> 401  (auth is enforced in demo mode too)
```

If `demo_mode` is not `true`, **stop**. Do not record, because a non-demo backend would try real models.

### 3.4 Frontend — terminal 2 (either shell)

```bash
cd frontend && npx next dev -H 127.0.0.1 -p 3000
```

Open `http://127.0.0.1:3000`. The header banner must read
`DEMO MODE · synthetic data · nothing here is a real hospital, price, booking or availability`.

## 4. Demonstration sequence and expected results

Path A (interactive) needs the synthetic account. Path B (replay) needs nothing and can be recorded today.

| # | Action | Expected UI / agent state | Record? |
|---|---|---|---|
| A0 | Home page | demo banner; signed-out view | screenshot |
| A1 | `/profile` while signed out | redirected to `/login` (auth gate) | optional |
| A2 | Sign in (synthetic account) → `/profile` | Set: Indonesian, origin Jakarta, departure 2026-12-01, treatment 2026-12-03, return 2026-12-22, budget 15000 (USD), pill **Wheelchair accessible** on → **Sync Profile Data** → confirm → "Profile updated successfully" | screenshot (no credentials on screen) |
| A3 | `/plan/history` → **Create New Plan** → send "I need a knee replacement in Kuala Lumpur. I use a wheelchair." | Medical step "Choose a treatment option": two cards, **Demo Orthopaedic Centre (synthetic)** and **Demo Joint Care Clinic (synthetic)**, Knee Replacement, Kuala Lumpur, USD ranges, tag "Synthetic demo data"; each card shows its "Recovery days:" line (system-stamped). Which card, if any, the recovery gate blocks: confirm in the rehearsal, because the replay site is the reference | screenshot: gate / evidence labels |
| A4 | Choose Demo Orthopaedic Centre | Travel step: flights **Demo Air** / **Demo Connect**; hotels **Demo Accessible Residence** / **Demo Garden Suites**. Accessibility notes: "…is stated only by the planning assistant… not confirmed" and "No evidence that this hotel offers: Wheelchair access" (IC-2) | screenshot: IC-2 notes |
| A5 | Choose Demo Accessible Residence | "I have selected: Demo Accessible Residence (synthetic)". The choice stands as the user's choice while the note still says accessibility is not treated as confirmed. Logistics cards follow (wheelchair taxi, wheelchair rental, food court) | screenshot |
| A6 | Approve logistics | Final itinerary "GoWell MY Itinerary": prices with currency, unknown values shown as unknown (never 0), "Suggestion only · not booked.", demo-plan disclaimer | screenshot + recording end frame |
| A7 | New plan → at a pause, type free text instead of choosing | the workflow holds and asks for a choice (no silent advance) | optional |
| A8 | Evidence trace | Not shown in the product UI. In dev, each run writes a run report with the decision trace to `log/runs/<date>/…` (run reports are on by default outside production). Show that JSON file, or the replay site's "Decision trace" panels | screenshot |
| B1 | Open `final_engineering_closure/demo/site/index.html` in a browser (file://) | Title "GoWell MY — recorded demo walkthrough"; scenarios 1 normal journey · 2 live-mode rule (no reviewed recovery evidence) · 3 over budget → human approval → resume · 4 budget in another currency · 5 unrecognised request · 6 free text at a pause; 15 "Decision trace" panels | full recording |

Narration rule: say "scripted agents" and "synthetic data" on camera at A3 or B1. Never say "the AI found",
"retrieved from the knowledge base" or "live" about anything in A or B.

## 5. Recording checklist

- [ ] `/health` shows `demo_mode: true` (keep it in the first frame or the description)
- [ ] Demo banner visible in every UI shot
- [ ] No credentials, tokens, `.env` contents or browser autofill on screen; use a clean browser profile
- [ ] Disclosure on screen or in the voice-over: scripted agents, synthetic data, no live model, no booking
- [ ] Capture IC-1 (knee kept throughout), IC-2 notes (A4) and "not booked" (A6)
- [ ] Trace shown from the run report or the replay, labelled as such
- [ ] If retrieval is mentioned, use the offline benchmark numbers, labelled "offline benchmark"
- [ ] Recording date stated (the demo dates 2026-12-01 to 12-22 are synthetic; the departure date is already in the past)

## 6. Shutdown and cleanup

1. Stop the frontend (Ctrl+C), then the backend (Ctrl+C). Sessions are in memory only and are discarded.
2. Close the windows or clear the variables set for the run (`GOCARE_DEMO_MODE`, `PYTHON_DOTENV_DISABLED`, and the
   E2E credential variables if set).
3. Optional: the run reports in `log/runs/<date>/` are local, git-ignored dev logs. Keep the one used for the trace.
4. The synthetic account and its Firestore data: keep for re-takes, or clean up per the setup guide when finished.

## 7. Known limitations to disclose

- Scripted agents and fictional data; the demo shows the workflow, gates and UI, not model quality.
- No KB retrieval in the demo; BM25 vs keyword is an offline benchmark only.
- No live LLM journey has been completed; live evaluation is NOT READY.
- Hotel accessibility is planner-stated only, with no verified source; the UI says so.
- Sessions are in memory only, single process; a backend restart loses them.
- The four signed-in browser tests have never been executed. B3 selectors were statically checked as unaffected by
  the IC-2 notes, but not run.
- The evidence trace is not in the product UI (run report file or replay only).

## 8. Final blocker classification (demo recording only)

| Priority | Blocker | Effect | Resolution |
|---|---|---|---|
| **P0** | Interactive path A needs the synthetic Firebase account, which does not exist yet | Path A cannot run (`/sessions` returns 401 without a valid token) | Owner creates the account (setup guide). Path B (replay) is **not** blocked, so a complete demonstration can be recorded today with B alone |
| **P1** | Misdescribing the demo as live AI planning or KB retrieval | Material contradiction with the evidence | Follow the §2 wording and §4 narration rule; no code change needed |
| **P1** | Path A has never been run end-to-end in a browser with the account | A first-take failure is possible | One unrecorded rehearsal of A2–A6 (equivalent to the four B3 signed-in tests) before recording |
| P2 | The superseded runbook says the default is keyword | Documentation only; the demo is unaffected | Use this runbook |
| P2 | Trace is not visible in the product UI | Needs a file or replay cut-in | A8 / B1 |
| P2 | Synthetic dates are partly in the past; the scenario evidence timestamp is 2026-11-16 | The journey passes today (current regression). Behaviour on later dates is not verified, because freshness limits exist for 30-day evidence types | Record soon; rehearse on the recording day |

## 9. Owner decisions (stop point)

1. Record Path B now (no account, no external service), **or**
2. Create the synthetic account, rehearse Path A once, then record A + B.

No fix or further implementation has been made; none is needed to record Path B.
