# GoWell MY

**An AI-assisted, evidence-aware medical travel planning workspace for healthcare journeys within Malaysia or to Malaysia.**

| | |
|---|---|
| **What it is** | A planning and coordination workspace. You bring a healthcare service or procedure you have already chosen. GoWell MY helps you organise the trip around it: facility options, flights and accommodation, local logistics and an estimated budget. You confirm each stage before the next one starts. |
| **Who it serves** | Malaysians travelling between states for healthcare, and international travellers coming to Malaysia for healthcare. Family members or caregivers can also use it to organise a trip for someone else. |
| **The problem** | The details of a healthcare trip depend on each other and are spread across many sources of differing reliability. Travellers end up searching, comparing, checking and coordinating everything by hand. |
| **Its value** | One staged workflow, with constraints checked by code and every detail labelled as known, unknown, unverified or synthetic. Nothing moves forward without the user's choice. |
| **What it is not** | It does not diagnose, recommend clinical treatment, assess fitness to travel, book or take payment. |
| **Status** | **Portfolio v1.0** (28 Nov 2026). Ready for a portfolio demonstration, with the documented limitations. **Not ready** for a pilot or for production. It has not been used with real patients, and it holds **no verified real provider data**. |

> *AI is the engine. The system is the solution.* GoWell MY does not claim to be smarter than a general-purpose AI assistant. Its intended value comes from the workflow, the rules, the evidence labels and the user checkpoints built around the model. See [§7](#7-why-gowell-my-instead-of-a-general-purpose-ai-assistant).

---

## Contents

1. [Project introduction](#1-project-introduction)
2. [Project charter](#2-project-charter)
3. [Project scope and prioritisation](#3-project-scope-and-prioritisation)
4. [Project management methodology](#4-project-management-methodology)
5. [How GoWell MY works](#5-how-gowell-my-works)
6. [What GoWell MY does and does not do](#6-what-gowell-my-does-and-does-not-do)
7. [Why GoWell MY instead of a general-purpose AI assistant?](#7-why-gowell-my-instead-of-a-general-purpose-ai-assistant)
8. [Key features](#8-key-features)
9. [System architecture and engineering design](#9-system-architecture-and-engineering-design)
10. [Technology stack](#10-technology-stack)
11. [Data governance and operating environments](#11-data-governance-and-operating-environments)
12. [Evaluation and testing](#12-evaluation-and-testing)
13. [Demo and getting started](#13-demo-and-getting-started)
14. [Known limitations and production readiness](#14-known-limitations-and-production-readiness)
15. [Project evolution](#15-project-evolution)
16. [References and supporting documentation](#16-references-and-supporting-documentation)

---

## 1. Project introduction

**Example.** A traveller from Penang has chosen to have a procedure at a hospital in Kuala Lumpur. Before going, she has to work out:
- her travel dates and procedure date, and when it is reasonable to return;
- which facilities offer the procedure, and roughly what it might cost;
- how to get there, and where to stay nearby, with step-free access because her mobility is limited;
- whether the whole trip fits her budget;
- how she will get around locally.

**Why this is hard:**
- **Spread out.** The answers sit on hospital pages, travel sites and government pages, and in word of mouth.
- **Dependent.** A later return date changes the hotel cost, and the hospital changes where she should stay.

**What GoWell MY does:**
- **One flow.** It turns these questions into one guided process with three stages.
- **Rules in code.** Her budget, dates and recovery evidence are checked by code at each stage.
- **Honest labels.** It says plainly when something is unknown or unverified.
- **She decides.** It waits for her decision before moving on.

**History.** GoWell MY began as an undergraduate final-year project (FYP) under the internal name **GoCare**. Some environment variables, the demo scenario id and some log text still use that name. From late 2025 through 2026 it was re-engineered into an Agentic AI engineering portfolio project. See [§15](#15-project-evolution).

## 2. Project charter

The full charter is [`docs/project/project-charter.md`](docs/project/project-charter.md).

### Purpose

Organise healthcare-related travel planning into a structured, evidence-aware workflow, with user confirmation at every stage.

### Target users

| Group | Status in v1.0 |
|---|---|
| **Primary.** Domestic travellers going between Malaysian states for healthcare | In scope. **Partly supported:** budgets are USD-only, and a ringgit (MYR) budget is refused, not converted. |
| **Primary.** International travellers coming to Malaysia for healthcare | In scope and supported (demo: Jakarta → Kuala Lumpur) |
| **Supporting.** Family members or caregivers | Intended audience. They use the same workspace; there is no separate caregiver feature. |

- **Destination market:** Malaysia.
- **Not a primary use case:** outbound medical travel from Malaysia.
- **Earlier definition:** the original FYP targeted "the medical tourist" in general. The narrower market was a product decision of 28 Nov 2026, and the FYP objectives are not rewritten.

### "Treatment" means the user's choice

The user selects the healthcare service or procedure category. GoWell MY does not choose it:
- the planner is told not to guess one;
- a deterministic intent check asks a clarifying question when none is named.

A "treatment option" in the app is an offer at a facility for the service the user chose. It is not a clinical recommendation.

### Objectives

**Original FYP objectives (unchanged):**
1. Provide reliable and verifiable medical tourism information.
2. Integrate fragmented medical travel data into a unified platform.
3. Deliver personalised, context-aware recommendations using agentic AI.

**Evolved engineering objectives (2026):**
- a structured workflow;
- evidence-aware information;
- deterministic constraints;
- human-in-the-loop control;
- authentication and session ownership;
- reproducible evaluation.

These are offline-verified. **Objective 1 is not met for real data**, because there is no permissioned, verified provider data. Status per objective: charter §2.

### Boundaries

| In scope | Out of scope |
|---|---|
| Healthcare-related travel planning for Malaysia (domestic and inbound) | Diagnosis, consultation, clinical recommendations |
| User-selected healthcare services or procedure categories | Medical necessity or fitness-to-travel decisions |
| Facility options, flights, accommodation, local logistics | Booking and payment (not implemented) |
| Budget, currency and recovery-date checks | Guaranteed availability, prices or medical suitability |
| Evidence labels and synthetic-data labelling; user confirmation | A verified provider directory; hospital ranking; outbound travel as a primary use case |

### Main constraints

- **Data.** No permissioned, verified Malaysian provider data is available. The knowledge base is small, and was rewritten by an LLM step. The recovery-evidence registry is empty.
- **Evaluation.** No paid live-model evaluation has been authorised.
- **Team.** A single developer, with no clinical or legal reviewer.

All constraints: charter §4.

## 3. Project scope and prioritisation

Priority says how important an area is. Status says how complete it is. They are recorded separately.

| Priority | Area | Status | Main remaining gap |
|---|---|---|---|
| P0 | Product foundation (identity, scope, users, boundaries) | Completed | MYR budgets for domestic users |
| P0 | Core planning workflow | Completed (offline, demo) | Signed-in browser journey not verified |
| P0 | Evidence and uncertainty | Partially completed | Decision-authority lifecycle designed, not implemented; refusals shown as an itinerary |
| P0 | Reproducible demonstration | Completed | No signed-in, live-model demo |
| P1 | Real-world data coverage | **Blocked** (data availability) | 0 rights-cleared passages; empty recovery registry |
| P1 | Planning quality | Partially completed | Answer-level quality not evaluated |
| P2 | Live AI evaluation | Not started (harness built) | Needs authorisation, model ids and prices |
| P2 | Reliability and persistence | Partially completed | Plans not saved; durability not verified |
| P3 | Production readiness | Not started | Privacy, operations, multi-instance support |

Evidence, dependencies and gaps for each row: charter §5.

## 4. Project management methodology

**The documented method.** The FYP report selected **Agile development, integrating Scrum-based sprint planning with DevOps practices**. The reasons it gave:
- AI components need iterative tuning;
- requirements change with healthcare policy, travel rules and AI capabilities;
- incremental delivery lets the highest-priority modules be tested first;
- DevOps adds automated testing and integration.

**What is not claimed.** This was a single-developer project. There is no evidence of formal Scrum ceremonies (stand-ups, reviews, retrospectives) or separate Scrum roles, so none are claimed.

**FYP sprint allocation (from the report's Work Breakdown Structure, WBS):**

| Increment | Modules |
|---|---|
| Sprint 1 | User Authentication and Profile Management; User Preference Input |
| Sprint 2 | Intelligent Plan Generation; Plan Summary |
| Sprint 3 | Plan Detail View; User Dashboard |
| Final enhancements | Bug fixing |
| Closing | Final testing (unit and integration), quality assurance, lessons learnt |

The Gantt chart's sprint dates are an image in the report and are not reproduced here.

**The 2026 work.** It kept the increment-and-verify approach, organised as weeks, waves and phases:
1. failing tests or an audit first;
2. implementation;
3. the full offline regression;
4. a recorded acceptance (`docs/progress/acceptance-register.md`).

DevOps practice in place: GitHub Actions CI, Dependabot, a CI-checked generated API contract, and hash-pinned evaluation specs. Continuous deployment and monitoring are **not** in place.

Details: charter §6.

## 5. How GoWell MY works

**Profile.** The user signs in and fills in a travel profile:
- the healthcare service they have chosen;
- origin and dates, including the treatment date and the return date;
- a budget;
- accessibility and dietary needs.

**Before any model is called.** A deterministic intent check:
- refuses banned and unrecognised requests;
- asks a clarifying question when no medical purpose is named.

The plan is then built in three stages:

| Stage | What happens | What the user does |
|---|---|---|
| **1. Healthcare planning** | A planning model proposes facility options for the chosen service, using a keyword lookup over a small seed knowledge base. Code labels each detail's source (seed record, assistant-reported, estimate, unknown, synthetic) and checks each option against the budget. | Picks an option or asks for the step to be redone. An over-budget option needs an explicit review. |
| **2. Travel and accommodation** | A planning model proposes flights and hotels. Code checks that the treatment date falls inside the trip, and that the recovery period is backed by a reviewed recovery-evidence record (otherwise INCOMPLETE). An LLM verifier reviews the flight and hotel; code binds its verdict to that exact pair. | Picks a flight and a hotel. A changed pair is verified again. |
| **3. Local logistics** | A planning model proposes local logistics, with the accessibility and dietary needs in its prompt. A failed or empty result is never offered for approval. | Approves the logistics. |
| **Final plan** | Finalized only if the verifier passed exactly the selected flight and hotel. It includes a budget summary that states which costs are known and which are missing. | Reviews or prints it. It is **not saved** after the tab closes. |

**Who decides what:**
- **The AI** reads the request inside each stage, proposes options and writes descriptions.
- **The application code** fixes the stage order, enforces the rules, decides the labels and accepts only a structured choice from the user.

This is a **code-orchestrated workflow with LLM planning steps**. It is not an autonomous agent or an autonomous multi-agent system.

**Accessibility.** Accessibility needs are given to the models, but **not enforced by code**. A deterministic accessibility rule exists in the codebase, but the runtime does not call it.

The full walkthrough is in [`docs/product/product-positioning.md`](docs/product/product-positioning.md) §4.

## 6. What GoWell MY does and does not do

| GoWell MY helps users | GoWell MY does not |
|---|---|
| Organise healthcare-related travel information in one workspace | Diagnose conditions or choose clinical treatments |
| Work through a staged plan: healthcare → travel → logistics → final plan | Decide medical necessity or fitness to travel |
| See where each detail came from, and what is unknown | Guarantee medical suitability or provider availability |
| Keep budget, currency and recovery dates in check | Guarantee prices or travel availability |
| Stay in control: nothing proceeds without their choice | Book, reserve or take payment |
| | Replace healthcare professionals, or act as a verified provider directory |

## 7. Why GoWell MY instead of a general-purpose AI assistant?

**What is not claimed.** General-purpose assistants (ChatGPT, Gemini, Claude) can already search, read documents, use tools and follow structured prompts. GoWell MY does **not** claim to be more accurate or more intelligent than they are, and **no controlled comparison has been run**. Using an LLM, or retrieval, is not on its own an advantage.

**The difference is at the system level:**

| Differentiator | Implemented in v1.0 | Not yet |
|---|---|---|
| **A. Domain-specific workflow.** Connected stages, not separate chats. | Fixed stage order, three pauses, a typed planning state, honest early stops | Plans are not saved |
| **B. Evidence-aware information.** Every detail has a source and a status. | Code-owned source labels; budget value classes with no "verified" class; unknown never counted as 0 | No system-verified real data exists |
| **C. Deterministic business rules.** Code enforces what must be right. | Intent check; 20% budget gate; currency refusal; date and recovery-evidence check; choice validation; verified-pair finalization; retry and tool-call limits | Accessibility, freshness, provenance and visa rule classes are not called at runtime |
| **D. Human-in-the-loop control.** The user decides. | Structured `select` / `redo` only; free text never resumes; explicit over-budget review; re-verification after a change | The four-state decision lifecycle (USER_SELECTED, AGENT_SUGGESTED, SYSTEM_VERIFIED, USER_CONFIRMED) is designed, not implemented |
| **E. Reproducible evaluation.** Behaviour can be re-run and checked. | Demo mode with a fixed synthetic scenario; DRY scenarios L01–L10; frozen evaluation specs; decision traces; CI | Live-model and comparative evaluation |

**The proposed comparison (not run).** A general assistant with direct prompts, the same assistant with the same reference documents, and GoWell MY would be compared on:
- evidence traceability;
- constraint compliance;
- handling of unknowns;
- requirement consistency;
- user control;
- reproducibility.

The design is in [`docs/evaluation/evaluation-plan-v1.md`](docs/evaluation/evaluation-plan-v1.md) §3. No scores exist.

## 8. Key features

- **Planning workspace.** A Next.js app with:
  - sign-in and a travel profile;
  - a `/plan` workspace with a planning brief, an AI concierge panel and a journey timeline;
  - option cards at each stage;
  - a printable final itinerary.
- **Three stages with human approval.** Each stage ends in a pause. Only a structured choice resumes the run. Free text never approves anything.
- **Budget gate.** A 20% tolerance per medical option. An unknown cost is never counted as zero. Different currencies are never added up or converted.
- **Recovery-evidence check.** It uses the user's explicit dates and a reviewed evidence record. The model's own estimate never passes the check.
- **Verified-pair finalization.** The plan is finalized only for the exact flight and hotel that the verifier passed. The verifier fails closed.
- **Intent check before any model call.** Banned or unrecognised requests are refused, and unclear ones get a clarifying question, with no model call.
- **Honest labels.** Knowledge-base matches, verification statuses and synthetic amounts are labelled by code. A label is never upgraded.
- **Authenticated sessions.**
  - Firebase sign-in, with the ID token verified on the server.
  - Each session belongs to the verified user, and another user's session id is treated as unknown.
  - This is tested offline and over local HTTP. The signed-in browser journey is not verified.
- **Demo mode.** `GOCARE_DEMO_MODE=on` runs scripted agents on a synthetic scenario. A banner discloses it, and production refuses to start in demo mode.
- **Run reports.** Each run writes a metadata-only report: timings, token counts and a decision trace, with no health details.

## 9. System architecture and engineering design

```mermaid
flowchart LR
    UI["Next.js workspace<br/>(Firebase sign-in)"] -- "ID token, SSE" --> API["FastAPI<br/>POST /chat/stream"]
    API --> IG["input_guard<br/>deterministic intent check"]
    IG --> MED["medical<br/>planner + KB lookup<br/>budget gate"]
    MED -- "pause: choose treatment option" --> TR["travel<br/>planner + tools<br/>recovery check, verifier"]
    TR -- "pause: choose flight + hotel" --> LOG["logistics<br/>planner"]
    LOG -- "pause: approve logistics" --> FIN["finalize<br/>budget summary<br/>verified-pair guard"]
    IG -. "refused / unclear" .-> CE["close_early<br/>honest status"]
    MED -. "budget stop, no options" .-> CE
    TR -. "no PASS for the pair" .-> CE
    LOG -. "failed" .-> CE
```

**Components:**
- **Frontend.** Next.js, with Firebase Authentication. The profile is stored in Firestore under per-user rules.
- **Backend API.** FastAPI, with these routes:
  - `POST /sessions` and `POST /chat/stream` (Server-Sent Events) both require a verified Firebase ID token;
  - `GET /health` is public.
- **Session and state.** LangGraph checkpoints, one session per (verified uid, session id), and one run per session at a time. They are kept in memory, in one process.
- **Workflow.** A LangGraph `StateGraph` with a fixed order: input guard → medical → travel → logistics → finalize.
  - `interrupt_before` pauses the run before travel, logistics and finalize.
  - Each stage has one LLM planner, with structured output and allow-listed tools.
  - Code decides every route.

### Deterministic code versus the LLM

| Decided by deterministic code | Done by the LLM |
|---|---|
| Stage order, routing, pause points, early stops | Proposing facility, travel and logistics options |
| Intent check, before any model call | Writing descriptions and notes |
| Budget validation, totals and currency handling | Judging the flight and hotel (the verifier; its verdict is bound to the pair by code) |
| Date consistency and the recovery-evidence check | |
| Knowledge-base match and source labels | |
| Which choices are valid; when a plan may be finalized | |
| Retry limits and tool-call limits | |

### Failure handling

- **Verifier.** An error, a timeout or unusable verifier output counts as INCOMPLETE, never as a pass.
- **Retries.** Only transient failures are retried, at most three attempts per operation. The count is kept in checkpointed state.
- **Logistics.** A failed or empty logistics step is never offered for approval.
- **No model.** With no model available, the run fails and produces no plan.

### Retrieval

The knowledge base is a small SQLite store built from seed files: 8 hospitals, 5 treatments, 7 doctors, 5 visa rules, 8 accommodations, plus airport data.
- **The planner's lookup.** A **keyword** lookup tool, with a reviewed alias table and deterministic tie-breaking.
- **Labels.** A separate strict matcher decides the provenance labels.

There are no embeddings in the runtime. This is **keyword retrieval, not vector search or semantic RAG**.

**Three separate things:**
- *retrieval performance*: whether the right record is returned;
- *source quality*: whether that record is true and permitted;
- *answer accuracy*: whether the generated plan is correct.

The retrieval metrics in [§12](#12-evaluation-and-testing) measure only the first.

Further reading:
- [`docs/adr/ADR-001-agentic-workflow.md`](docs/adr/ADR-001-agentic-workflow.md): why this design;
- [`docs/architecture/architecture-overview.md`](docs/architecture/architecture-overview.md): components and their status;
- [`docs/technical-overview.md`](docs/technical-overview.md): technical overview;
- [`docs/assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md`](docs/assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md): requirement → code → test.

## 10. Technology stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (pages router), React 19, TypeScript, Tailwind CSS, Framer Motion |
| Identity and user data | Firebase Authentication, Cloud Firestore (per-user security rules) |
| Backend API | Python 3.11, FastAPI, Server-Sent Events |
| Agent workflow | LangGraph (`StateGraph`, interrupts, checkpoints); LangChain agents with structured output |
| Models | Google Gemini via `langchain-google-genai`; Groq optional |
| Knowledge base | SQLite (read-only keyword lookup) |
| Contract | Pydantic models exported to a JSON Schema, which generates the TypeScript types |
| Testing and CI | pytest; Node's built-in test runner; `tsc --strict`; ESLint; Playwright (browser E2E harness); GitHub Actions |

## 11. Data governance and operating environments

A working AI workflow **cannot make up for** missing, unreliable or unauthorised data. Data availability is the project's main constraint.

| Concern | Current state |
|---|---|
| Verification | **No verified real provider data.** The Active Knowledge Base was rewritten by an LLM step, and 0 of 416 fields have evidence. A seed-faithful rebuild is staged but not activated. |
| Permission | A source's existence is not permission to use it. One provider's data is **prohibited**. The MOH hospital-beds slice is **attribution required** (CC BY) and not integrated. 0 rights-cleared text passages. |
| Freshness | Seed records are dated 2024. A seed date is shown as a seed date, never as a verification date. |
| Missing or conflicting | Missing values are shown as Unknown. Conflicting values are **not assessed** at runtime. |

**Two operating profiles:**

| | Profile A: real-world planning | Profile B: synthetic evaluation |
|---|---|---|
| Runs as | Live mode (real model classes; tools stubbed unless `EXTERNAL_TOOLS=live`) | Demo mode (`GOCARE_DEMO_MODE=on`), plus the offline harnesses |
| Data | No permissioned, verified real data, so it shows labels and gaps, not verified facts | Fictional names marked "(synthetic)", `is_mock_data = True`, labelled "Synthetic demo data" |
| Status | **Blocked by data availability**; live quality not evaluated | Implemented; used for the demo and the offline evaluation |

**How the profiles are separated:**
- Both profiles use the same graph and the same rules.
- The switch is **process-wide**, set at start-up. A demo server never falls back to live models, and production refuses demo mode.
- Data is not partitioned per request.

Details: [`docs/product/product-positioning.md`](docs/product/product-positioning.md) §7–§8.

## 12. Evaluation and testing

Each row has its own scope and mode. Don't add them together.

| Evidence | Scope | Result |
|---|---|---|
| GitHub Actions run `46143506716` on `02c6f3e` | CI: backend tests and contract check; frontend tests, generated types and strict type check | Backend and frontend jobs succeeded |
| Backend suite, `ai_service/test/agentic` | Offline: unit, graph and API tests with fake or scripted agents. A local, Linux-equivalent **projection** of CI, not the count GitHub Actions reported. | 2,908 passed, 0 failed, 25 skipped |
| Frontend unit tests | Offline (`node --test`) | 340 passed |
| TypeScript | `tsc --noEmit -p tsconfig.json --strict` | 0 errors |
| Agent behaviour, DRY pass L01–L10 | Offline: real app and graph; scripted agents; stub tools; external HTTP blocked | 10/10 scenarios reached their expected end state. Checks: 18 pass, 0 fail, 2 live-only. |
| Runtime retrieval metrics | Offline, **retrieval only**. A 38-case developer-written set over the git-ignored Active Knowledge Base. | Recall@3 1.000, Precision@3 0.421, abstention 10/10 |
| Retrieval-method comparison | Offline, **synthetic** corpus: 52 fictional records, 98 queries | No overall winner |

**What the results show, and what they don't:**
- **Workflow, not model.** The offline results test the workflow, gates and contracts *around* the LLM, not the LLM's own behaviour.
- **Retrieval only.** Recall@3 and Precision@3 are retrieval metrics, not answer-level factual accuracy. Precision@3 is low by construction: the tool returns up to three records, and most queries have one relevant record.
- **Not readiness.** Passing tests does not mean production readiness. The scripted demo does not measure live-model performance.

**The 25 skipped backend tests:**
- 15 need a disposable PostgreSQL database;
- 3 need the git-ignored Active Knowledge Base;
- 5 need a local knowledge-base file;
- 1 is an unauthorised live-model test;
- 1 is Windows-only.

**Not yet evaluated:**
- live-model quality, latency, token use and cost;
- answer-level factual accuracy;
- validation against real provider data;
- the signed-in browser end-to-end journey;
- durable persistence and restart recovery;
- multi-worker sessions;
- Firestore rules on the current code;
- privacy and log redaction;
- accessibility handling in plans.

The evidence layers and the six synthetic scenario categories are in [`docs/evaluation/evaluation-plan-v1.md`](docs/evaluation/evaluation-plan-v1.md). Five categories pass offline. *Accessibility requirement* is **not evaluated**.

The index of all results is [`docs/assessment/TEST_RESULT_INDEX.md`](docs/assessment/TEST_RESULT_INDEX.md).

## 13. Demo and getting started

### Demo

**The walkthrough.** A 5-minute portfolio walkthrough was recorded on 28 November 2026. It has two parts:
1. **The real frontend, signed out.** A production build, with the live demo-mode banner.
2. **A replay of real backend runs.** These used scripted models and fictional data:
   - a full journey;
   - a stop for missing recovery evidence;
   - an over-budget review;
   - a currency refusal;
   - a clarifying question;
   - free text at a pause.

It is an **offline demonstration with scripted models and synthetic data**. It is **not** a signed-in or live-model demo. The video isn't published in this repository yet.

**Other demo materials:**
- **Replay page.** It opens directly in a browser, with no backend: [`artifacts/demo/replay-20261128/site/index.html`](artifacts/demo/replay-20261128/site/index.html).
- **Notes and script.** [`artifacts/demo/GoWell_MY_Demo_Recording_Notes.md`](artifacts/demo/GoWell_MY_Demo_Recording_Notes.md) explains how the recording was made. [`artifacts/demo/GoWell_MY_Demo_Script.md`](artifacts/demo/GoWell_MY_Demo_Script.md) is the script for a signed-in demo.

### Prerequisites

- Python 3.11;
- Node.js 22;
- a Firebase project with email/password sign-in, because the planning API needs a verified ID token in every mode.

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

**Knowledge base.** The Active Knowledge Base (`ai_service/src/db/medical_knowledge.db`) is git-ignored and not included. Demo mode and the offline tests run without it.

**Sessions.** Sessions and checkpoints are kept in memory, in one process. Configuring `POSTGRES_URI` does **not** give working PostgreSQL persistence. The session registry is memory-only, and `create_session_registry` rejects any non-memory checkpointer, so start-up fails when the database is reachable. Production requires PostgreSQL, so a production start currently fails too. Leave `POSTGRES_URI` empty.

### Frontend

Run these from `frontend/`:

```bash
npm ci
npm run dev        # http://localhost:3000
```

Set `NEXT_PUBLIC_BACKEND_BASE_URL` and the `NEXT_PUBLIC_FIREBASE_*` settings in `frontend/.env.local`, which isn't committed.

### Running tests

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

- **PostgreSQL tests.** They run only when `GOCARE_TEST_POSTGRES_URI` points to a throwaway database.
- **Browser test.** The Playwright journey in `e2e/` needs a real Firebase sign-in, so it isn't run in CI.

## 14. Known limitations and production readiness

- **No MYR budgets.** The profile accepts USD budgets only, and there is no conversion. This matters most for domestic travellers.
- **No verified real provider data.**
  - The knowledge base was rewritten by an LLM step, and the seed-faithful rebuild is not activated.
  - The recovery-evidence registry is empty, so outside demo mode the recovery check always reports INCOMPLETE.
- **Accessibility isn't enforced by code.** Needs are passed to the models only, and accessibility handling in plans hasn't been evaluated.
- **Plans aren't saved.** A finished plan lives only in the browser tab. Sessions are in memory and are lost on restart. PostgreSQL persistence can't be enabled: a reachable `POSTGRES_URI` stops start-up, and a production start fails.
- **Not verified end to end.**
  - Live-model quality, latency and cost are unmeasured.
  - The signed-in browser journey and the Firestore rules haven't been re-verified on the current code.
- **Refusals look like plans.** A refused or unclear request is shown in the itinerary layout.
- **Privacy work is unfinished.**
  - The privacy and terms pages are drafts.
  - Consent isn't recorded.
  - Account deletion leaves the profile photo and the backend data behind.
  - Logs are not redacted.
- **No prompt-level injection guidance.** The deterministic gates still apply whatever the model outputs.
- **Incomplete budget estimate.** The flight search is one-way, so the estimate is never marked complete.

| Stage | Readiness |
|---|---|
| Portfolio demonstration | **Ready**, with the documented limitations |
| Controlled pilot | **Not ready.** It needs permissioned data, live evaluation, a signed-in E2E run, durable persistence, consent and legal review, the deletion fix, and monitoring. |
| Production | **Not ready.** It also needs multi-instance support, operations (deployment, rollback, observability, incident response) and medical and legal governance. |

The full register is [`docs/assessment/09_GAP_REGISTER_AND_READINESS.md`](docs/assessment/09_GAP_REGISTER_AND_READINESS.md), and the readiness decisions are in [`docs/assessment/EXECUTIVE_SUMMARY.md`](docs/assessment/EXECUTIVE_SUMMARY.md).

## 15. Project evolution

| Period | What happened |
|---|---|
| **2025: academic FYP** (report dated September 2025) | Problem research and literature review; a 30-respondent questionnaire; requirements; methodology, WBS and Gantt planning; an LLM single-agent system (a Planning Agent with medical, travel and logistics tools); backend unit and integration tests. Frontend–agent end-to-end testing was out of its scope. |
| **Oct–Nov 2025** | Repository created; LangChain v1.0 and LangGraph adopted |
| **April 2026** | Architecture reassessment: the ChromaDB vector store and single-agent tools were removed; SQLite keyword knowledge base; LangGraph stage subgraphs; FastAPI with SSE |
| **November 2026** | Engineering evolution: deterministic rules; typed contract; CI; validated human-in-the-loop; verifier binding; backend authentication; recovery-evidence rule; demo mode; offline evaluation; UI redesign; Portfolio v1.0 |

The 2026 work evolves the original project. It does not claim that these capabilities existed in the FYP.

The objective-by-objective comparison is in [`docs/assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md`](docs/assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md).

## 16. References and supporting documentation

| Document | Content |
|---|---|
| [`docs/project/project-charter.md`](docs/project/project-charter.md) | Charter, objectives, boundaries, constraints, scope and priorities, methodology, evolution |
| [`docs/product/product-positioning.md`](docs/product/product-positioning.md) | Product definition, user journey, general-AI comparison, operating profiles, data governance |
| [`docs/evaluation/evaluation-plan-v1.md`](docs/evaluation/evaluation-plan-v1.md) | Evidence layers, synthetic scenario categories, the proposed comparative evaluation |
| [`docs/technical-overview.md`](docs/technical-overview.md) | Technical overview |
| [`docs/assessment/EXECUTIVE_SUMMARY.md`](docs/assessment/EXECUTIVE_SUMMARY.md) | Validation summary and readiness decisions (2026-11-28) |
| [`docs/assessment/TEST_RESULT_INDEX.md`](docs/assessment/TEST_RESULT_INDEX.md) | Every test and evaluation result, by mode |
| [`docs/assessment/FINAL_PROJECT_CLOSURE_EVALUATION.md`](docs/assessment/FINAL_PROJECT_CLOSURE_EVALUATION.md) | Final project closure evaluation and decision (2026-12-01) |
| [`docs/README.md`](docs/README.md) | Full documentation index |

## License

Released under the MIT License. See [`LICENSE`](LICENSE).
