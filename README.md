# GoWell MY

**Human-Centred Agentic Medical Travel Planning Workspace**

GoWell MY helps people plan medical travel in Malaysia. It serves both Malaysians travelling within the country for treatment and international patients travelling to Malaysia. A signed-in user describes their treatment need, dates, budget and accessibility needs. GoWell MY then plans in three stages, and the user approves each stage before the next one starts:

1. Treatment and hospital options.
2. Flights and accommodation.
3. Local logistics.

The finished plan includes a budget summary.

It is an Agentic AI portfolio engineering project. LLM planners run inside a LangGraph workflow, and application code controls that workflow's order, human checkpoints and business rules.

## Project status

**Portfolio v1.0, 28 November 2026.** This milestone covers the planning workflow, the frontend workspace, the offline evaluation and a recorded walkthrough. On `main` (`02c6f3e`), the backend and frontend CI jobs pass (GitHub Actions run `46143506716`).

GoWell MY is a portfolio project and is **not production-ready**. It is not a medical service, and it has not been used with real patients. See [Known Limitations](#known-limitations).

The project began as a final-year undergraduate project under the internal name **GoCare**. Some environment variables, the demo scenario id and some log text still use that name. The story from the original project to v1.0 is in [`docs/assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md`](docs/assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md).

## Overview

Planning medical travel means fitting together decisions that depend on each other:
- which treatment and hospital to choose;
- when to travel and how long to stay for recovery;
- where to stay, given mobility or dietary needs;
- whether the whole trip fits the budget.

The information is spread across many sources, and some of it is unreliable or out of date.

GoWell MY handles this as a guided workspace, not an open-ended chatbot. Each stage proposes options. Deterministic code checks those options against the user's budget, dates and evidence, and the user chooses before anything moves on. When the system doesn't know something, such as a price, a recovery period or a source's verification status, it says so. It never fills the gap with a guess.

**GoWell MY does not:**
- diagnose or give clinical advice;
- give medical fitness-to-travel clearance;
- make bookings or take payments;
- guarantee that a provider is available or clinically suitable;
- claim to hold a comprehensive, verified database of Malaysian healthcare providers.

## Key Features

- **Planning workspace.** A Next.js app with:
  - sign-in and a profile (medical purpose, dates, budget, accessibility and dietary needs);
  - a `/plan` workspace with a planning brief, an AI concierge panel and a journey timeline;
  - option cards at each stage;
  - a printable final itinerary.
- **Three-stage planning with human approval.** The medical, travel and logistics stages each end in a pause. The user replies with a structured choice: select an offered option, or ask to redo the step. Free text never approves or resumes a step.
- **Budget gate.** Each medical option is checked against the user's budget with a 20% tolerance. An unknown cost is never counted as zero. Costs in different currencies are never added up or converted.
- **Recovery-evidence check.** Whether the trip leaves enough recovery time is decided from the user's explicit treatment and return dates and a reviewed recovery-evidence record. The model's own estimate is never used to pass this check.
- **Verified finalization.** The plan is finalized only after an LLM verifier passes exactly the flight and hotel the user selected. If the verifier fails, the plan is not finalized.
- **Intent check before any model call.** Banned or unrecognised requests are refused, and requests that name no treatment get a clarifying question. No model is called for these.
- **Honest labels.** Knowledge-base matches, verification statuses and synthetic amounts are labelled by code. A label is never upgraded.
- **Authenticated sessions.** Firebase sign-in, with the ID token verified server-side. Each planning session belongs to the verified user; another user's session id is treated as unknown. This is tested offline and over local HTTP. A signed-in browser journey on the current code has not been verified.
- **Demo mode.** `GOCARE_DEMO_MODE=on` replaces every model call with scripted agents and a synthetic scenario. An on-screen banner discloses it, and production refuses to start in demo mode.
- **Run reports.** Each run writes a metadata-only report: timings, token counts and a decision trace, with no health details.

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (pages router), React 19, TypeScript, Tailwind CSS, Framer Motion |
| Identity and user data | Firebase Authentication, Cloud Firestore (per-user security rules) |
| Backend API | Python 3.11, FastAPI, Server-Sent Events |
| Agent workflow | LangGraph (`StateGraph`, interrupts, checkpoints), LangChain agents with structured output |
| Models | Google Gemini via `langchain-google-genai`; Groq optional |
| Knowledge base | SQLite (read-only keyword lookup) |
| Contract | Pydantic models exported to a JSON Schema, which generates the TypeScript types |
| Testing and CI | pytest, Node's built-in test runner, `tsc --strict`, ESLint, Playwright (browser E2E harness), GitHub Actions |

## Architecture

```mermaid
flowchart LR
    UI["Next.js workspace<br/>(Firebase sign-in)"] -- "ID token, SSE" --> API["FastAPI<br/>POST /chat/stream"]
    API --> IG["input_guard<br/>deterministic intent check"]
    IG --> MED["medical<br/>planner + KB lookup<br/>budget gate"]
    MED -- "pause: choose treatment" --> TR["travel<br/>planner + tools<br/>recovery check, verifier"]
    TR -- "pause: choose flight + hotel" --> LOG["logistics<br/>planner"]
    LOG -- "pause: approve logistics" --> FIN["finalize<br/>budget summary<br/>verified-pair guard"]
    IG -. "refused / unclear" .-> CE["close_early<br/>honest status"]
    MED -. "budget stop, no options" .-> CE
    TR -. "no PASS for the pair" .-> CE
    LOG -. "failed" .-> CE
```

- **Frontend and API.** The frontend talks to one streaming endpoint (`POST /chat/stream`). Every planning request carries a Firebase ID token. The only public route is `/health`.
- **Workflow.** The backend runs a LangGraph workflow whose order is fixed in code: input guard, then medical, travel and logistics, then finalize. LangGraph `interrupt_before` pauses the run before travel, logistics and finalize. Each stage contains one LLM planner with structured output and an allow-listed set of tools.
- **Routing.** Code decides the next step at each point; no model does. When a stage can't continue, the run closes early with an honest status: `DRAFT`, `NEEDS_REVIEW`, `FAILED` or `BLOCKED`.

This is a code-orchestrated workflow with LLM steps inside it, not an autonomous multi-agent system. The reasoning is in [`docs/adr/ADR-001-agentic-workflow.md`](docs/adr/ADR-001-agentic-workflow.md).

More detail:
- [`docs/architecture/architecture-overview.md`](docs/architecture/architecture-overview.md) has the component diagram.
- [`docs/technical-overview.md`](docs/technical-overview.md) has the technical overview.
- [`docs/assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md`](docs/assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md) traces each business rule from requirement to code to test.

## Engineering Design

### Deterministic code versus LLM

| Decided by deterministic code | Done by the LLM |
|---|---|
| Stage order, routing and pause points | Proposing treatment, travel and logistics options |
| Budget validation and totals, currency handling | Writing descriptions and notes |
| Recovery check (dates and evidence) | Judging the selected flight and hotel (verifier) |
| Knowledge-base match and verification labels | |
| Which choices are valid; when a plan may be finalized | |
| Retry limits and tool-call limits | |

### Human-in-the-loop

- **Checkpoints.** The workflow saves a checkpoint for each session.
- **Validated choices.** A choice is checked against the step that is actually paused. An unknown id, an id from another step, or an option's name used instead of its id is rejected, and nothing changes.
- **Re-verification.** If the user changes the flight or hotel, the new pair is verified again before logistics runs.
- **One run per session.** Each session handles one request at a time.

### Failure handling

- **Verifier fails closed.** An error, a timeout or unusable verifier output counts as incomplete, never as a pass.
- **Retries.** Only transient failures are retried, at most three attempts per operation. The count is kept in the checkpointed state.
- **Logistics.** A failed or empty logistics step is never offered for approval.
- **No model.** With no model available, a run ends as failed and never produces a plan.

### Retrieval

The knowledge base is a small SQLite store: 8 hospitals, 5 treatments, 7 doctors, 5 visa rules and 8 accommodations from seed files, plus airport data. The planner reaches it through a keyword lookup tool with a reviewed alias table and deterministic tie-breaking. A separate strict matcher decides provenance labels. There are no embeddings in the runtime, so this is **keyword retrieval, not semantic RAG**.

Retrieval methods (BM25, trigram, TF-IDF vectors and hybrids) were compared offline. That comparison did not find one method that is better overall, so the runtime lookup was kept.

## Evaluation & Testing

Each line below has its own scope. Don't add them together.

| Evidence | Scope | Result |
|---|---|---|
| GitHub Actions run `46143506716` on `02c6f3e` | CI: backend tests and contract check; frontend tests, generated types and strict type check | Backend and frontend jobs succeeded |
| Backend suite, `ai_service/test/agentic` | Offline: unit, graph and API tests with fake or scripted agents. Run locally on a clean, Linux-equivalent export of the commit, as a projection of CI. **Not** the count reported by GitHub Actions. | 2,908 passed, 0 failed, 25 skipped |
| Frontend unit tests | Offline (`node --test`) | 340 passed |
| TypeScript | `tsc --noEmit -p tsconfig.json --strict` | 0 errors |
| Agent behaviour, DRY pass L01–L10 | Offline. Real app and graph; scripted agents; stub tools; external HTTP blocked | 10/10 scenarios reached their expected end state. Checks: 18 pass, 0 fail, 2 live-only. |
| Agent evaluation v2.0.1 | Offline: unit and graph scenarios, plus API scenarios | No hard-gate failure. Some gates are untested. |
| Runtime retrieval metrics | Offline, retrieval only. A 38-case developer-written dataset over the git-ignored Active Knowledge Base, run locally. | Recall@3 1.000, Precision@3 0.421, abstention 10/10 |
| Retrieval-method comparison | Offline, **synthetic** corpus of 52 fictional records, 98 queries | No overall winner. Hybrid methods find more of the expected records, but none of them abstains on the no-answer controls. |

**What the offline results show.** They test the workflow, gates and contracts around the LLM, not the LLM's own behaviour.

**The 25 skipped backend tests:**

| Count | Reason |
|---:|---|
| 15 | Need a disposable PostgreSQL database. They aren't run in ordinary CI. |
| 3 | Need the Active Knowledge Base. It is git-ignored and can't be rebuilt faithfully from tracked data. |
| 5 | Need a local knowledge-base file that a clean checkout doesn't have. |
| 1 | Is a live-model test that hasn't been authorised. |
| 1 | Is Windows-only. |

**Not yet evaluated:**
- live-model quality, latency and cost;
- answer-level RAG quality (faithfulness, answer relevance);
- a complete signed-in browser journey;
- PostgreSQL persistence and restart durability on the current code.

Reports:
- [`docs/assessment/TEST_RESULT_INDEX.md`](docs/assessment/TEST_RESULT_INDEX.md) (index of all results)
- [`docs/assessment/02_OFFLINE_REGRESSION_RESULTS.md`](docs/assessment/02_OFFLINE_REGRESSION_RESULTS.md) (offline regression)
- [`docs/assessment/04_AGENT_EVALUATION.md`](docs/assessment/04_AGENT_EVALUATION.md) (agent evaluation)
- [`docs/assessment/05A_RAG_METHOD_EVALUATION.md`](docs/assessment/05A_RAG_METHOD_EVALUATION.md) (retrieval-method comparison)
- [`docs/assessment/05B_RAG_METRICS_EVALUATION.md`](docs/assessment/05B_RAG_METRICS_EVALUATION.md) (runtime retrieval metrics)

## Demo

A 5-minute portfolio walkthrough was recorded on 28 November 2026. It has two parts:
1. **The real frontend, signed out.** A production build served locally, with the live demo-mode banner from the backend.
2. **A replay of real backend runs.** The FastAPI app and LangGraph graph ran with scripted models and fictional data. The replay covers:
   - a full journey to the final plan;
   - a stop for missing recovery evidence;
   - an over-budget review;
   - a currency refusal;
   - a clarifying question;
   - free text at a pause.

It is not a signed-in, live-model demo.

The video file isn't published in this repository yet. You can open the replay page directly in a browser, with no backend: [`artifacts/demo/replay-20261128/site/index.html`](artifacts/demo/replay-20261128/site/index.html). How it was made is in [`artifacts/demo/GoWell_MY_Demo_Recording_Notes.md`](artifacts/demo/GoWell_MY_Demo_Recording_Notes.md). The script for a signed-in demo is in [`artifacts/demo/GoWell_MY_Demo_Script.md`](artifacts/demo/GoWell_MY_Demo_Script.md).

## Getting Started

You need:
- Python 3.11;
- Node.js 22;
- a Firebase project with email/password sign-in, because the planning API needs a verified Firebase ID token in every mode.

### Backend

Run these from the repository root:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # Windows; use .venv/bin/python elsewhere
.venv/Scripts/python -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```

The backend reads its configuration from environment variables or a local `.env` file. Never commit `.env`.

| Variable | Purpose |
|---|---|
| `GOCARE_FIREBASE_PROJECT_ID` | Firebase project whose ID tokens the backend accepts |
| `GOCARE_ENV` | `dev` or `production` |
| `GOCARE_DEMO_MODE` | `on` runs scripted agents and the synthetic scenario. It needs no model keys and is refused in production. |
| `GOOGLE_API_KEY` | Gemini key for live mode. A placeholder is enough in demo mode. |
| `GROQ_API_KEY`, `SERPER_API_KEY`, `RAPID_API_KEY` | Optional live-mode model and tool keys |
| `EXTERNAL_TOOLS` | `live` enables external tool calls. Anything else keeps them stubbed. |
| `CORS_ORIGINS` | Allowed frontend origins. The default is `localhost:3000` only. |

**Knowledge base.** The Active Knowledge Base (`ai_service/src/db/medical_knowledge.db`) is git-ignored and isn't included in the repository. Demo mode and the offline test suite run without it.

**Sessions.** Sessions and checkpoints are kept in memory. `POSTGRES_URI` turns on a PostgreSQL checkpointer, but its durability hasn't been verified on the current code.

### Frontend

Run these from `frontend/`:

```bash
npm ci
npm run dev        # http://localhost:3000
```

Set `NEXT_PUBLIC_BACKEND_BASE_URL` and the `NEXT_PUBLIC_FIREBASE_*` web-app settings in `frontend/.env.local`, which isn't committed.

## Running Tests

These are the commands CI runs ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)), plus lint, which CI doesn't run.

```bash
# Backend (repository root)
GOCARE_RUN_REPORTS=0 python -m pytest ai_service/test/agentic -q
python scripts/gen_frontend_types.py --check                  # contract schema is current

# Frontend (frontend/)
node --import ./test/support/register.mjs --test "test/*.test.mjs"
npx tsc --noEmit -p tsconfig.json --strict
npm run lint                                                  # not part of CI
```

- **PostgreSQL tests** run only when `GOCARE_TEST_POSTGRES_URI` points to a throwaway database. Ordinary test runs never touch a developer database.
- **Browser test.** The Playwright journey in `e2e/` needs a real Firebase sign-in, so it isn't run in CI.

## Known Limitations

- **Budgets in Malaysian ringgit aren't supported yet.** The profile accepts USD budgets only, and there is no currency conversion. This matters most for domestic travellers.
- **No verified real provider data.** The Active Knowledge Base was rewritten by an LLM step. A deterministic, seed-faithful rebuild is staged but not activated. The recovery-evidence registry is empty, so outside demo mode the recovery check always reports incomplete.
- **Plans aren't saved.** A finished plan lives only in the browser tab. Sessions are in memory in a single process and are lost on restart.
- **Not verified end to end.** Live-model quality, latency and cost haven't been measured. The signed-in browser journey and the Firestore rules haven't been re-verified on the current code.
- **Refusals look like plans.** A refused or unclear request is shown in the itinerary layout instead of a dedicated notice.
- **Privacy work is unfinished.** The privacy and terms pages are drafts that haven't had legal review. Consent isn't recorded. Deleting an account leaves the profile photo and the backend planning data. Logs are not redacted.
- **No prompt-level injection guidance.** The prompts have no explicit guidance on untrusted content. The deterministic gates still apply whatever the model outputs.
- **Incomplete budget estimate.** The flight search is one-way, so the budget estimate is never marked complete.

The full register, with severity and the readiness decision for each stage, is [`docs/assessment/09_GAP_REGISTER_AND_READINESS.md`](docs/assessment/09_GAP_REGISTER_AND_READINESS.md).

## Project Scope

**In scope:**
- treatment and hospital options;
- travel and accommodation options;
- local logistics;
- budget and recovery checks;
- human approval at each stage;
- clear labelling of uncertainty and of synthetic data.

**Out of scope:**
- diagnosis and clinical decisions;
- fitness-to-travel clearance;
- hospital ranking;
- bookings and payments;
- a verified provider directory;
- production operation (multi-instance deployment, monitoring, medical and legal review).

**Readiness:**

| Stage | Status |
|---|---|
| Portfolio demonstration | Ready, with the documented limitations |
| Controlled pilot | Not ready |
| Production | Not ready |

The readiness decisions are in [`docs/assessment/EXECUTIVE_SUMMARY.md`](docs/assessment/EXECUTIVE_SUMMARY.md). The documentation index is [`docs/README.md`](docs/README.md).

## License

Released under the MIT License. See [`LICENSE`](LICENSE).
