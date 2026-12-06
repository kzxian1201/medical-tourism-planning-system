# GoWell MY

GoWell MY is a Malaysia-focused agentic AI system for planning medical-tourism trips: healthcare-related travel within Malaysia, or to Malaysia from abroad. The user has already chosen the service or procedure they are travelling for. GoWell MY helps them organise the trip around that choice: facility options, flights and accommodation, local logistics, and an estimate of what the trip may cost. The user confirms each stage before the next one begins.

**Production-oriented agentic AI engineering project and reproducible concept demo: Engineering Demo Ready (status of 6 December 2026).** The label describes the state of the engineering and its evidence, not approval to deploy. The workflow, its rules and its fail-closed controls are tested end to end with scripted models, and sessions survive a restart on a local PostgreSQL database. It is not ready for a pilot or for production: no provider record is approved for live use, no model (hosted or local) is approved, no live planning run has completed, and there is no deployment environment. It has not been used with real patients.

## Contents

1. [Project Overview](#1-project-overview)
2. [How GoWell MY Works](#2-how-gowell-my-works)
3. [System Architecture and Technical Design](#3-system-architecture-and-technical-design)
4. [Data, Evidence and System Boundaries](#4-data-evidence-and-system-boundaries)
5. [Testing and Evaluation](#5-testing-and-evaluation)
6. [Current Limitations and Readiness](#6-current-limitations-and-readiness)
7. [Demo and Getting Started](#7-demo-and-getting-started)
8. [Project Evolution and Documentation](#8-project-evolution-and-documentation)

---

## 1. Project Overview

### The problem

Consider someone in Penang who has decided to have a knee procedure at a hospital in Kuala Lumpur. Before they travel, they have to work out:
- which facilities offer the procedure, and roughly what it costs;
- when to travel, when the procedure is, and when it is reasonable to return;
- how to get there, and where to stay nearby, preferably with step-free access;
- whether all of it fits their budget;
- how they will get around once they arrive.

The answers come from hospital websites, airline and hotel sites, government pages and word of mouth. Each source has its own reliability and freshness, and the decisions depend on each other: a later return date changes the accommodation cost, and the choice of hospital changes where it makes sense to stay. In practice the traveller keeps all of this together by hand. One wrong assumption, such as a guessed price or a recovery period that is too short, then affects every later decision.

### What GoWell MY does

GoWell MY turns this into one guided process. It plans in a fixed order, checks the user's budget, dates and recovery evidence in code at each step, shows where each piece of information came from (and when it doesn't know), and waits for the user's decision before moving on.

It is a planning and coordination tool, not a medical one:
- **The user chooses the healthcare service.** The application never chooses or recommends clinical treatment. If a request names no medical purpose, it asks the user for one instead of guessing.
- **It does not** diagnose, judge medical necessity, assess fitness to travel, guarantee provider availability or prices, or make bookings and payments.

### Why not use a general-purpose AI assistant?

Assistants such as ChatGPT or Gemini can already suggest hospitals, compare travel options and draft an itinerary. GoWell MY doesn't use a smarter model or claim better accuracy. The difference is who carries the coordination work. In a chat, the user has to:
- track their own requirements;
- carry decisions between conversations;
- notice when a later suggestion contradicts an earlier choice;
- judge when enough is known.

GoWell MY moves that work into the application:
- planning happens in fixed stages;
- budgets, currencies, dates and recovery evidence are checked in code;
- planners look up a local healthcare-travel knowledge base, and code labels which plan details match it;
- the requested treatment and medical city are kept: an option for a different procedure or city is removed, never substituted;
- the user confirms each stage;
- details carry source and uncertainty labels;
- the run stops when a required condition can't be established;
- verification is tied to the exact flight and hotel selected.

The aim is a more structured, traceable process with less left to the user. This is a design difference, not proven gains in accuracy, plan quality, cost or speed. A comparison is proposed in [`docs/evaluation/evaluation-plan-v1.md`](docs/evaluation/evaluation-plan-v1.md) but hasn't been run.

### Who it is for

| Group | Status in v1.0 |
|---|---|
| Malaysians travelling between states for healthcare | Intended, partly supported: budgets are USD-only, so a ringgit budget is refused rather than converted |
| International travellers coming to Malaysia for healthcare | Intended and supported. The demo scenario is Jakarta → Kuala Lumpur. |
| Family members or caregivers organising a trip for someone else | Intended. They use the same workspace; there is no separate caregiver role. |

Malaysia is the destination market. Outbound travel from Malaysia is not a primary use case. The project charter ([`docs/project/project-charter.md`](docs/project/project-charter.md)) has the full scope, objectives and constraints.

## 2. How GoWell MY Works

### What the user provides

After signing in, the user fills in a travel profile:
- the healthcare service they have chosen;
- their origin city and travel dates, including the treatment date and the return date;
- a budget;
- any accessibility and dietary needs.

They then start a plan from the `/plan` workspace.

### Before planning starts

Before any model is called, a rule-based intent check reads the request. Banned and unrecognised requests are refused, and so are requests that ask the application to decide whether someone is fit to travel. A request that names no medical purpose, where the profile doesn't name one either, gets a clarifying question. None of these cases reaches a model, so nothing is planned on a guess.

### Stage 1: Healthcare planning

A planning model proposes facility options for the chosen service. It looks them up in a small local knowledge base.

Application code then does two things to each option:
- **It labels each detail's source.** The label says whether the name is listed in the knowledge base (seed data, not a live record), only reported by the planning model, an indicative estimate, unknown, or synthetic. Nothing is ever labelled as verified. The planning model's own claims about its sources are kept only for audit and never shown as a source.
- **It checks the option against the user's budget, with a 20% tolerance.** An unknown cost is not counted as zero. A budget in a different currency from the cost is refused, never converted. A zero, negative or unreadable budget stops the plan and asks for a fix.

The workflow then pauses. The user either selects one of the offered options or asks for the step to be redone. An option above the budget is not accepted silently: the user has to review it explicitly. If no proposed facility is in the city the user asked for, planning stops at this step: travel isn't offered, and the user starts a new plan.

### Stage 2: Travel and accommodation

A planning model proposes flights and hotels. Two checks follow.

The first is the recovery check, which is pure code. The treatment date must fall between departure and return, and the time from treatment to return must meet the recovery period in a reviewed evidence record for that treatment. If no such record exists, the result is "incomplete". The model's own estimate of recovery time is never used to pass the check.

The second is the verification step. A separate model reviews a flight-and-hotel pair, and the code ties its verdict to that exact pair. An error, a timeout or unusable output counts as incomplete, never as a pass.

The user then selects a flight and a hotel. If they later change either one, the new pair is verified again before the plan continues.

### Stage 3: Local logistics

A planning model proposes local logistics, with the user's accessibility and dietary needs included in its instructions. A failed or empty result is never offered for approval. The user approves the logistics to continue.

### The final plan

The plan is finalized only if the verifier passed exactly the flight and hotel the user selected. It includes a budget summary that lists which costs are known and which are missing. Because the flight search is one-way, the estimate is never marked complete. The plan can be printed, but it is not saved: it is lost when the browser tab closes.

When a stage can't continue, the run stops with a status that says so (draft, needs review, failed or blocked) rather than producing a plan anyway.

## 3. System Architecture and Technical Design

The workflow above maps directly onto the system's structure. A Next.js frontend talks to a FastAPI backend over one streaming endpoint. The backend runs a LangGraph workflow whose stages and pauses are the ones described in section 2.

```mermaid
flowchart LR
    UI["Next.js workspace<br/>(Firebase sign-in)"] -- "ID token, SSE" --> API["FastAPI<br/>POST /chat/stream"]
    API --> IG["input_guard<br/>intent check"]
    IG --> MED["medical<br/>planner + KB lookup<br/>budget gate"]
    MED -- "pause: choose option" --> TR["travel<br/>planner + tools<br/>recovery check, verifier"]
    TR -- "pause: choose flight + hotel" --> LOG["logistics<br/>planner"]
    LOG -- "pause: approve logistics" --> FIN["finalize<br/>budget summary<br/>verified-pair guard"]
    IG -. "refused / unclear" .-> CE["close_early<br/>status"]
    MED -. "budget stop, no options" .-> CE
    TR -. "no PASS for the pair" .-> CE
    LOG -. "failed" .-> CE
```

### Frontend and API

**Frontend.** A Next.js 15 app (pages router, React 19, TypeScript, Tailwind CSS). Users sign in with Firebase Authentication. The profile is stored in Cloud Firestore under per-user security rules.

**Backend.** A Python 3.11 FastAPI service exposes these routes:
- `POST /sessions` and `POST /chat/stream` both require a Firebase ID token, which the backend verifies itself. `POST /chat/stream` streams progress and results as Server-Sent Events.
- `GET /health` is public.

**Identity and sessions.** The backend replaces any user id sent in the request body with the one from the verified token. Each planning session belongs to one verified user, and another user's session id is treated as unknown. A session handles one run at a time.

**The contract.** Requests and events are defined as Pydantic models. These are exported to a JSON Schema, which generates the frontend's TypeScript types, and CI checks that the two match.

### The workflow and who decides what

The workflow is a LangGraph `StateGraph` with a fixed order: input guard, medical, travel, logistics, finalize. LangGraph `interrupt_before` pauses the run before travel, logistics and finalize, and the state is checkpointed at each pause. When the user replies, the backend checks the reply against the step that is actually paused. Only a structured choice is accepted: an option id offered at that step, or a request to redo the step. Free text, unknown ids, ids from another step and option names in place of ids are all rejected, and nothing changes. The same holds at a pause shown after a run has stopped early (an over-budget review, a budget or city stop): free text there starts nothing.

Each stage contains one LLM planner, built with LangChain and given structured output and an allow-listed set of read-only tools. The travel and logistics planners can also be given a web-page fetch tool served by an MCP server; it is off by default (see the lifecycle table below). The design keeps a clear split between the models and the application:

| Application code decides | The LLMs do |
|---|---|
| Stage order, routing, pause points and early stops | Propose facility, travel and logistics options |
| The intent check, before any model call | Write descriptions and notes |
| Budget validation, totals and currency handling | Review the flight and hotel (the verifier); the code binds the verdict to the exact pair |
| Date consistency and the recovery-evidence check | |
| Knowledge-base matching and source labels | |
| Whether an option is the requested treatment, in the requested city, and how well a hotel's accessibility is evidenced | |
| Which user choices are valid, and when a plan may be finalized | |
| Retry limits and tool-call limits | |

The reason for this split is that the things that must be right (money, dates, what the user actually approved) shouldn't depend on a model following instructions. So GoWell MY is a code-orchestrated workflow with LLM steps inside it, not an autonomous multi-agent system. The decision is recorded in [`docs/adr/ADR-001-agentic-workflow.md`](docs/adr/ADR-001-agentic-workflow.md).

Four rules in `ai_service/src/agentic/policies/` run in the workflow:
- the budget gate;
- the clinical-boundary check in the intent check;
- a treatment-identity check, so that a knee record can't stand in for a hip request;
- an intent check that compares each clinic's city with the requested city and grades the selected hotel's accessibility evidence.

Older rule classes (accessibility, freshness, provenance, visa) have unit tests but aren't called at runtime.

### Failure handling

| Failure | What happens |
|---|---|
| A transient failure | Retried, up to three attempts per operation. The count is kept in checkpointed state, so it survives a pause. |
| An external call | Each one has an explicit timeout. |
| A model call | A call cap and a pre-dispatch cost guard limit them. |
| No model available | The run fails, and no plan is produced. |
| Too many requests | Per-user and per-IP limits answer 429 with `Retry-After` (`ai_service/src/rate_limit.py`). The counters are per process, so they hold only for a single worker. |
| A provider HTTP error | A typed result with a plain message, for example an authentication failure for an invalid search key or no forecast for an out-of-range date. Expected HTTP errors are logged in one line, without a traceback or the request URL. |
| An external tool unavailable | The tool returns a typed "unavailable" result. No adapter turns a failure into invented data; the insurance figure is an internal estimate labelled `ESTIMATE_ONLY`. |

### Retrieval

The knowledge base is a small, read-only SQLite store built from seed files: 8 hospitals, 5 treatments, 7 doctors, 5 visa rules and 8 accommodations, plus airport data. The planner reaches it through a lookup tool that returns at most three records from one category. By default the tool ranks records with BM25, using SQLite's built-in full-text index. `GOWELL_KB_RETRIEVAL=keyword` switches back to the earlier keyword lookup, which requires every query word to match. A record for a different treatment is removed before the top three are chosen. Every record also carries a data-governance disposition (section 4), checked per record on every read. Only records marked `LIVE_APPROVED` can be returned at runtime, and today there are none, so a live lookup returns nothing and the planner is expected to say so rather than invent an option. Text that names the prohibited provider, in a returned record or in a model's answer, is replaced with a visible notice before it reaches the user, and a treatment option at that provider is withheld without a substitute. A provider whose data rights are pending is labelled as unverified wherever it is named, and links to it are removed. If no returned record contains every query word, the result is marked partial, and the planner is told not to present any record as the one requested. A separate strict name matcher decides the source labels.

There are no embeddings and no vector store in the runtime. An earlier ChromaDB vector store was removed in April 2026. BM25 replaced keyword lookup as the default on 2 December 2026, after an offline benchmark of planner-style queries over the knowledge base. On that benchmark keyword lookup missed most natural phrasings (section 5). Dense and hybrid retrieval scored slightly higher offline but aren't used, because the runtime has no embedding model.

Three things are easy to conflate here:
- *retrieval performance*: whether the right record comes back;
- *source quality*: whether that record is true, current and permitted;
- *answer accuracy*: whether the generated plan is correct.

The retrieval metrics in section 5 measure only the first.

### State and persistence

With `POSTGRES_URI` empty, sessions and LangGraph checkpoints live in memory and are lost on restart.

With `POSTGRES_URI` set, both are stored in PostgreSQL: the LangGraph checkpointer and a durable session registry that maps each verified user to their sessions. The two are always paired, so session ownership and plans are kept or lost together; any other combination is refused at start-up. The registry's table is created by an operator from [`ai_service/migrations/session_registry/`](ai_service/migrations/session_registry/) (a draft awaiting SQL review, with a rollback script); the application only checks that it exists and refuses to start without it. It stores only ids, timestamps and a status. Tests against a real PostgreSQL 18 database show a paused plan resuming after a process restart, another user getting a 404, and deleted or expired sessions becoming unreachable. That evidence comes from a local throwaway database, not a staging environment.

The service is still single-worker: the one-run-per-session lock and the cost ledger are held in process memory.

### Environments, lifecycles and runtime profiles

Three lifecycles decide what a run may use. Each has one source of truth in the code:

| Lifecycle | States | Source of truth |
|---|---|---|
| Data | `LIVE_APPROVED` (served at runtime); `STAGED_EVALUATION_ONLY` (evaluation runners only); quarantined, prohibited or withheld (never served) | `policies/data_governance.py` and `runtime_record_register.json` |
| Model | scripted (demo mode); local staging (Ollama); hosted, evaluation only; `QUALIFIED_FOR_PRODUCTION` (set only by the owner, none today) | `model_registry.py`, checked per environment when models are built |
| External tools | mock (default: every outbound request refused); live (`EXTERNAL_TOOLS=live` plus an exact host allow-list). The MCP fetch tool also needs `GOWELL_MCP_FETCH_PYTHON`; it refuses IP addresses and hosts outside the allow-list, runs the server with a minimal environment, and returns page text fenced and labelled as untrusted | `tools/async_http.py`, `tools/mcp_fetch_tool.py` |

`GOCARE_ENV` selects `dev`, `staging` or `production`. `GOWELL_RUNTIME_PROFILE` optionally names what a run is for ([`ai_service/src/agentic/runtime_profile.py`](ai_service/src/agentic/runtime_profile.py)). A profile grants nothing: it only refuses configurations that don't match, and start-up stops if the configuration violates it. Unset, behaviour is unchanged. No profile runs in production.

| Profile | Requires | Today |
|---|---|---|
| `OFFLINE_EVALUATION` | Scripted or local models only; mock tools | Used for the 5 December evaluation |
| `LIVE_MODEL_EVALUATION` | A hosted model for every role, the authorised evaluation lane (`GOWELL_LIVE_EVAL=1`, `GOWELL_CLOUD_EVAL=1`), a cost cap (`GOWELL_MAX_COST`); mock tools | Valid configuration; a run needs the owner's authorisation and test-project quota |
| `LIVE_TOOL_EVALUATION` | A production-like full journey: live tools with an allow-list, at least one `LIVE_APPROVED` record, every model `QUALIFIED_FOR_PRODUCTION`, a cost cap | Refused: no live-approved data and no qualified model |
| `WHOLE_SYSTEM_EVALUATION` | An isolated test database (`POSTGRES_URI`); a cost cap with a hosted model; live tools only under the conditions above | Valid with a throwaway database |

`LIVE_TOOL_EVALUATION` is not a test of a single tool adapter. Such a test needs no profile: it runs with `EXTERNAL_TOOLS=live` and an explicit allow-list, under the owner's authorisation. `/health` reports the profile, whether the agents are scripted, local or hosted, and whether tools are mocked; it shows no keys, hosts or paths.

### Technology stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (pages router), React 19, TypeScript, Tailwind CSS, Framer Motion |
| Identity and user data | Firebase Authentication, Cloud Firestore |
| Backend | Python 3.11, FastAPI, Server-Sent Events |
| Workflow | LangGraph (`StateGraph`, interrupts, checkpoints); LangChain agents with structured output |
| Models | Google Gemini via `langchain-google-genai`; Groq optional; Ollama optional for local staging |
| Knowledge base | SQLite; BM25 ranking (FTS5) by default, keyword lookup as an option |
| External tools | Serper, ExchangeRate-API, Open-Meteo through one guarded HTTP client (mocked unless enabled); MCP over stdio JSON-RPC (official `mcp-server-fetch`, opt-in) |
| Contract | Pydantic → JSON Schema → generated TypeScript types |
| Testing and CI | pytest, Node's test runner, `tsc --strict`, ESLint, Playwright (browser harness), GitHub Actions |

[`docs/technical-overview.md`](docs/technical-overview.md) and [`docs/architecture/architecture-overview.md`](docs/architecture/architecture-overview.md) go further. [`docs/assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md`](docs/assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md) traces each rule from requirement to code to test.

## 4. Data, Evidence and System Boundaries

A planning tool for healthcare travel is only as useful as the information behind it. A working workflow can't make up for data that is missing, unreliable or not licensed for use. For this project, data is the main constraint.

### What the data actually is

The knowledge base is seed data from 2024. Its hospitals and hotels carry the names of real businesses, and its doctor entries carry personal names, but the seed files don't record where any of these details came from. Nothing in the knowledge base is synthetic, and none of it is verified. The active copy was rewritten by an LLM step at some point in its history, and none of its 416 fields has supporting evidence attached. A deterministic rebuild that reproduces the seed files faithfully has been written and staged, but not activated.

Having a source is not the same as having permission to use it:
- **Prohibited.** One provider's website is classed as prohibited for automated collection after a rights incident. That provider's seed record is still stored in the knowledge base, but code withholds it from every runtime lookup. The doctor entries are withheld the same way, because their personal names are of unknown origin.
- **Evaluation only.** A 43-document corpus of openly licensed public data was collected for evaluation: data.gov.my and World Bank under CC BY 4.0, and Wikipedia under CC BY-SA 4.0. It includes the Ministry of Health hospital-beds dataset. None of it is in the runtime.
- **Restricted candidate, review only.** The Ministry of Health Hospital Beds 2024 data (68 aggregate records, built from 6,828 source rows) is prepared as a restricted candidate. It passes the technical promotion checks, but the current decision is `PARTIALLY_VERIFIED — REVIEW_ONLY — EXCLUDED_FROM_LIVE_KB`, and it is not in the knowledge base or the runtime register. It covers public-sector hospitals only, the meaning of its zero values is unclear, and it can't establish whether a private hospital is available or suitable. If ever approved, it may only answer explicit bed-statistics questions, through an allowlist query check; it can never stand as evidence for a provider, treatment, price or availability. The CC BY 4.0 statement is on the dataset page, but the portal's terms page returned 404 and there has been no legal review. Evidence: [`ai_service/evaluation/moh_beds_restricted_readiness_2026_12_05/`](ai_service/evaluation/moh_beds_restricted_readiness_2026_12_05/) and the 6 December review ([`moh_beds_governance_review.md`](ai_service/evaluation/final_completion_2026_12_06/moh_beds_governance_review.md)).
- **No permissioned provider data.** About thirty provider and government pages were checked against the seed claims, but none is cleared for runtime use. No right to redistribute the seed data has been established either, and the licence of the public airport list in the knowledge base isn't recorded.
- **Limits of the filter.** Provider names are matched after normalising case, spacing, punctuation and accents, so "K.P.J." or "Glen Eagles" are caught. Misspellings, other brand names and descriptions that never name the provider are not.

Each source's licence, counts, hashes and limits are in [`ai_service/evaluation/final_regression_audit_2026_12/FINAL_DATA_PROVENANCE_MATRIX.md`](ai_service/evaluation/final_regression_audit_2026_12/FINAL_DATA_PROVENANCE_MATRIX.md).

Every runtime record has one disposition in a register ([`ai_service/src/agentic/policies/runtime_record_register.json`](ai_service/src/agentic/policies/runtime_record_register.json)):

| Disposition | Meaning | Records |
|---|---|---|
| `LIVE_APPROVED` | Traceable source, field evidence, usage rights, freshness and an explicit owner approval | 0 |
| `QUARANTINED_PENDING_RIGHTS` | Seed and airport records whose origin or rights aren't established | 6,659 |
| `EXCLUDED_PROHIBITED` | The prohibited provider | 1 |
| `WITHHELD_PERSONAL_DATA` | The doctor entries | 7 |
| `STAGED_EVALUATION_ONLY` | Synthetic or openly licensed evaluation data; never served at runtime | (outside the runtime register) |

Only `LIVE_APPROVED` records reach users. Promotion needs every technical check and an explicit owner approval; the gate rejects approvals recorded by automation. Passing technical validation, or being stored in this repository, does not make a dataset live-approved. Being publicly visible on a website is not the same as being permitted for redistribution or operational medical use, so no record has been promoted.

The recovery-evidence registry is empty, so outside demo mode every recovery check reports "incomplete". Travel tools are stubbed unless `EXTERNAL_TOOLS=live` is set. In live probes on 4 December 2026, web search (Serper) and currency conversion worked, and search results are now scored for relevance so that a provider "success" with irrelevant results isn't treated as useful. On 6 December, real calls to web search, currency conversion, weather (Open-Meteo) and an MCP fetch server worked through the project's tools, and their error paths were checked with an invalid key and an out-of-range date. Estimated external spend across these probes is at most USD 0.01; actual billing hasn't been checked. Flight search is blocked: the only supported provider (RapidAPI) needs a plan whose permission and price couldn't be established, and no other flight credential exists.

### How the application presents uncertainty

Because nothing is verified, the code is built to avoid ever implying that something is:
- **Labels are code-owned.** Source labels are set by the application, never by the model's claims, and a stored verification status is shown as stored and never upgraded. A planner's own provenance and evidence ids are moved to audit-only fields; only ids of knowledge-base records the option actually matched are kept.
- **Amounts are classified.** Every amount has a class: model-reported (unverified), knowledge-base seed range, system estimate, unknown or invalid. There is no "verified" class.
- **Unknowns are shown as unknown.** They are not counted as zero, and a missing recovery record produces "incomplete" rather than an estimate.
- **Seed dates are shown as seed dates,** not as verification dates.
- **Conflicts are not resolved.** If two sources disagree, nothing at runtime detects or resolves it.

The product positioning document ([`docs/product/product-positioning.md`](docs/product/product-positioning.md)) also describes a four-state decision lifecycle: user-selected, agent-suggested, system-verified and user-confirmed. That lifecycle is designed but not implemented. Today the nearest equivalents are the validated user choices, the labels above, the explicit over-budget review and the re-verification after a changed flight or hotel.

### Demo data and real data

| | Live mode | Demo mode (`GOCARE_DEMO_MODE=on`) |
|---|---|---|
| Models | Real model classes | Scripted agents; no model is called |
| Data | The seed-derived knowledge base described above | One fictional scenario: every hospital, airline, hotel and price is invented, marked "(synthetic)" and labelled "Synthetic demo data" on screen |
| Purpose | Real-world planning, once permissioned data exists | Reproducible demonstration and testing of the workflow and its rules |

Both modes use the same graph and the same rules. Demo mode is a process-wide switch set at start-up:
- a demo server never falls back to a live model;
- production refuses to start in demo mode;
- `/health` and an on-screen banner report the mode.

The separation is by mode and by labelling. There is no separate data store.

### Where models can still be wrong

The application limits what a model's output can change, but it doesn't make the output correct. The planners can still describe options inaccurately. The verifier's pass is a model judgement, even though the code binds it to the exact pair and fails closed. Code checks the selected hotel's accessibility evidence. Because no hotel's accessibility is verified, the check can stop or flag a plan but never confirm access. Web pages fetched through the MCP tool are fenced, labelled as untrusted and flagged when they contain instruction-like text, and nothing from them can enter a verified field; that boundary is tested with scripted models. Otherwise the prompts contain no specific guidance on untrusted content. The code-level gates hold whatever the model outputs, but how susceptible a live model is to injected instructions hasn't been tested.

## 5. Testing and Evaluation

### What was run, and where the figures come from

**Latest runs (6 December 2026, developer machine, Windows; evidence in [`ai_service/evaluation/final_completion_2026_12_06/`](ai_service/evaluation/final_completion_2026_12_06/), report [`FINAL_COMPLETION_REPORT.md`](ai_service/evaluation/final_completion_2026_12_06/FINAL_COMPLETION_REPORT.md), release record [`release_closure/`](ai_service/evaluation/final_completion_2026_12_06/release_closure/)).** Each row is a separate run; don't add them together.

| Check | Environment | Result |
|---|---|---|
| Backend suite (`ai_service/test`), release run | Local throwaway PostgreSQL 18, deleted afterwards; the official MCP fetch server in a separate local environment (real requests to example.com); no hosted model | 3,947 passed, 0 failed, 2 skipped (the hosted-model test isn't authorised; the local-model test needs its own flags and was run separately) |
| Frontend tests; `tsc --strict`; lint; contract check | Offline | 350 passed; 0 errors; clean; contract current. After the UI release commit `e43fd45` (4 ripple-feedback tests added), a separate run gave 354 passed with the same tsc, lint and contract results |
| Signed-out browser tests (Playwright) against the demo backend | Local; no Firebase account | 12 passed, 3 skipped (need an account), 1 deselected (the wrong-password test would hit a live sign-in service); `/sessions` and `/chat/stream` answer 401 without a valid token |
| MCP fetch through the real logistics agent | Official `mcp-server-fetch`; scripted model | A page fetch and a real 404 were both handled as designed. With the local 1B model, 0 of 2 prompts produced a tool call, so model-driven tool selection isn't demonstrated |
| Local model: Ollama `llama3.2:1b`, 12 scenario runs in each of 2 data modes | Local CPU; no cloud fallback | 5 pass, 1 fail, 6 uncertain in each mode. The failure: the model gave a cost without a currency, and the plan stopped safely. Evaluated, not approved. Loading it briefly took free memory below 3 GB, so larger local models aren't feasible on this machine |
| Real external tools | Serper, ExchangeRate-API, Open-Meteo; synthetic inputs | Working; an invalid key and an out-of-range date returned typed, plain errors. Estimated spend at most USD 0.01; actual billing not checked |

The backend, frontend and browser rows are fresh runs on the released code. An earlier backend run the same day, without PostgreSQL or the MCP server, gave 3,921 passed and 28 skipped. Evaluation with the local model and real errors found three defects, each fixed with regression tests: typed text was accepted after a city stop, free text at an over-budget review started a new run, and local-model timeouts were never retried. Previously pushed evidence files had the developer's machine name, user name and one search-session id redacted (erratum `ER-REDACT-2026-12-06`, [`security_redaction/`](ai_service/evaluation/final_completion_2026_12_06/security_redaction/)); Git history was not rewritten, so the originals remain in earlier commits.

**Previous offline runs (5 December 2026, developer machine, Windows, offline; evidence in [`ai_service/evaluation/unified_evaluation_2026_12_05/`](ai_service/evaluation/unified_evaluation_2026_12_05/), report [`UNIFIED_EVALUATION_REPORT.md`](ai_service/evaluation/unified_evaluation_2026_12_05/UNIFIED_EVALUATION_REPORT.md)).** Each row is a separate run; don't add them together.

| Check | Kind | Result |
|---|---|---|
| Backend suite (`ai_service/test`) | Offline; no network, no credential | 3,860 passed, 0 failed, 26 skipped (24 need PostgreSQL, 1 hosted-model test not authorised, 1 local-model test not configured) |
| PostgreSQL-dependent modules, separate run | Local throwaway PostgreSQL 18, deleted afterwards | 76 passed, 0 skipped (the 24 tests skipped above plus the rest of those modules and the monitoring tests) |
| Runtime-profile tests; demo-mode tests | Offline (also inside the backend suite) | 40 passed; 73 passed |
| Frontend tests; `tsc --strict`; contract check | Offline | 347 passed; 0 errors; contract current |
| Retrieval ablation: 6 methods, 41 queries over the open corpus | Offline retrieval only. Dense vectors were precomputed on 1 December 2026 with a local MiniLM (ONNX) model; no embedding or generative model ran on 5 December | Hybrid (BM25 + dense, reciprocal rank fusion) led every top-3 and top-5 metric (nDCG@3 0.918, MRR@3 0.931); BM25 led candidate recall@10 (0.985 against 0.971); the strict keyword lookup found nothing for natural-language questions. Identical to the 4 December run |
| Agent and system scenarios | Real FastAPI app and LangGraph graph; **scripted agents, mocked tools**, network blocked | 30 of 30 scenarios, 137 of 137 checks: pauses, free text held, unknown cost not zero, missing recovery evidence, provider failures, all five tools failing closed, sign-in and session ownership. Not evidence of live model reasoning or live API calls |

No hosted model, live external API, MCP server or real Firebase sign-in was used in these runs.

**Earlier runs with real services (4–5 December):**

| Check | Result |
|---|---|
| Live models, bounded (USD 3 cap per run) | Gemini 3.8 Flash: 0 of 27 calls succeeded (provider 503, 504 and 429 errors). Gemini 3.6 Flash: 22 of 27 calls succeeded with tool calls and structured output, but no run produced plan options, and quota ran out. With no live-approved records an empty plan is the expected outcome, but these runs predate the diagnostic codes that now tell an abstention apart from a planner defect. Neither model is qualified as a planner, and runtime fallback stays off. |
| LLM judge (Groq `openai/gpt-oss-120b`) | 14 calls; agreed with the reference label in 13 of 14 cases (one false rejection, no false acceptance); estimated cost about USD 0.015 from provider-reported tokens. A small sample, and the labels have not been reviewed by a person. |
| Live models, bounded re-run (5 December) | 98 calls across Gemini 3.8 Flash, 3.6 Flash and 3.5 Flash-Lite; most failures were the test project's quota (HTTP 429). Under the real data policy the planner abstained, as expected with no live-approved records. In an evaluation-only mode that lifts just the rights rule (the prohibited, restricted and doctor rules stay on), Gemini 3.5 Flash-Lite produced one grounded option from the knowledge base and reached the travel pause; its recovery days and accessibility wording were not supported by the record. No model is qualified as a planner. Evidence: [`ai_service/evaluation/master_completion_2026_12_05/`](ai_service/evaluation/master_completion_2026_12_05/). |
| LangSmith tracing | One demo-mode journey (no model calls) traced to LangSmith with synthetic sensitive markers absent from what was sent and stored. This shows the redaction boundary, not observability of a live workflow. |

**History.** The figures below come from the evidence packages in [`ai_service/evaluation/`](ai_service/evaluation/), on the code of 2 December 2026. The latest package is `final_governance_closure_2026_12/`, which records the data-governance changes and the final runs. Each row is a separate run with its own scope, so the rows shouldn't be added together. Earlier results, including those in [`docs/assessment/FINAL_PROJECT_CLOSURE_EVALUATION.md`](docs/assessment/FINAL_PROJECT_CLOSURE_EVALUATION.md), are kept as history.

| Check | Run | Result |
|---|---|---|
| Backend suite (`ai_service/test/agentic`) | 2026-12-02, developer machine (Windows), offline | 3,242 passed, 0 failed, 16 skipped (15 need a disposable PostgreSQL database; 1 is the live-model test, which isn't authorised) |
| Frontend unit and component tests | 2026-12-02 | 340 passed |
| TypeScript, lint, production build | 2026-12-02 | `tsc` and lint passed; the build succeeded, 10 routes |
| Retrieval on planner-style queries over the active knowledge base | 2026-12-02, offline; 47 held-out queries written by an AI evaluator | nDCG@3: keyword 0.668, BM25 0.943 |
| Knowledge-base lookup cases | 2026-12-02, offline; 30 developer-written cases | Expected record first in 21 of 21 for both keyword and BM25; all 6 names not in the knowledge base left unresolved. Measured before the data-governance exclusion: two of the 21 expected records (the prohibited provider and a doctor) are now withheld by design |
| Retrieval-method comparison on an openly licensed corpus | 2026-12-01, offline; 43 documents, 41 AI-written questions, not yet human-reviewed | nDCG@3: hybrid 0.918, dense 0.850, BM25 0.784; the keyword lookup found nothing for natural-language questions |
| Agent behaviour, scenarios L01–L10, scripted models | 2026-11-28 | 10 of 10 reached the expected end state |
| Bounded live run, Gemini free tier | 2026-12-01 | Grounded answers over the open corpus: 59 of 64 requests succeeded (5 provider errors). By automated checks, the 18 answerable questions that completed were all correct, 3 of 3 unanswerable questions were declined, and 1 of 3 conflicting-evidence questions was labelled correctly. Live agent workflow: 3 pass, 6 fail, 3 uncertain; no journey completed, because every live knowledge-base lookup returned nothing. The cause was fixed offline afterwards but not re-run live. |

**How the core journey is tested.** The full journey (intent check, healthcare, travel, logistics, final plan) is exercised by the backend suite through the real FastAPI application and LangGraph graph. Only the model calls are scripted, and network access is blocked. The same suite covers the pauses, the rejection of free text and wrong-step choices, the over-budget review, the currency refusal, the missing-recovery-evidence stop and a failing agent. These tests are listed in [`ai_service/test/agentic/test_ws_f_e2e_acceptance.py`](ai_service/test/agentic/test_ws_f_e2e_acceptance.py).

**Continuous integration.** GitHub Actions run `46143506716` passed the backend and frontend jobs on commit `02c6f3e`. That is historical evidence; the result for later commits is on the repository's Actions page. Since 4 December 2026 a `backend-postgres` job also runs the PostgreSQL tests against a `postgres:18` service on every push. In clean CI, some tests that need the git-ignored knowledge base or Windows are skipped, so the CI counts differ from the local run above (a CI-equivalent run of `02c6f3e` gave 2,908 passed and 25 skipped).

### What these results do and don't establish

| These results do establish | They do not establish |
|---|---|
| The workflow, rules, pauses, runtime profiles and contracts around the models behave as designed when the model calls are scripted | Live planning quality. The one bounded live run measured latency and tokens for grounded answers, but no live planning journey completed, and paid-tier cost hasn't been measured. |
| BM25 retrieves the intended knowledge-base record far more often than keyword lookup on planner-style queries. The question sets were written by the developer or an AI evaluator and haven't been independently reviewed. | The factual accuracy of generated plans. The live answer checks covered only the open evaluation corpus. Retrieval metrics say nothing about whether a provider record is true. |
| The journey works on synthetic data | Whether real provider data is reliable |
| The offline API and graph tests pass, and 12 signed-out browser tests passed on 1 and 6 December | That a signed-in user can complete the journey in a real browser: the four signed-in Playwright tests in `e2e/` need a Firebase test account and haven't been run |
| Sessions and paused plans survive a process restart on a local PostgreSQL database, with per-user isolation | Persistence in a deployed environment, backups, or multi-worker operation |
| A real MCP server is called through the real agent, and its output stays outside verified fields | That a model chooses the tool on its own: the local model made no tool calls |

The evidence layers, the synthetic scenario categories and a proposed (not yet run) comparison against general-purpose AI assistants are in [`docs/evaluation/evaluation-plan-v1.md`](docs/evaluation/evaluation-plan-v1.md). Of the six scenario categories, five pass offline. Accessibility handling is covered by code-level tests (section 3), not by an evaluated scenario. [`docs/assessment/TEST_RESULT_INDEX.md`](docs/assessment/TEST_RESULT_INDEX.md) indexes every result by mode.

## 6. Current Limitations and Readiness

The open gaps, grouped by area:

| Area | Gaps |
|---|---|
| Data | No verified or permissioned provider data; real-named seed records of unknown origin (the prohibited provider's record and the doctor entries are withheld at runtime, not removed); an empty recovery-evidence registry (section 4) |
| Product | USD budgets only, which matters most for domestic travellers; one-way flight search, so the budget is never complete; accessibility checked only against unverified evidence; refused or unclear requests shown in the itinerary layout instead of a dedicated notice |
| Persistence | PostgreSQL persistence works but is tested only on a local throwaway database; the migration is a draft awaiting review; saved checkpoints are never purged (no retention policy yet); single worker only (section 3) |
| Verification | No hosted-model evaluation on the current code and no qualified model (the local `llama3.2:1b` was evaluated and not approved); no completed live planning run; real tools and the MCP server have been called only outside a full journey, and model-driven tool selection isn't shown; flight search blocked (no provider); no signed-in browser test with a real Firebase account; Firestore security rules not re-verified on the current code |
| Privacy | The privacy and terms pages are drafts without legal review; consent isn't recorded; account deletion now also tries to delete the profile photo (not verified against a live Firebase project) but leaves backend planning data behind; logs aren't redacted |
| Operations | No deployment pipeline, production monitoring, rollback or incident process; rate limits are per process and suit a single worker only; scheduled daily and weekly workflows run deterministic checks only and haven't run on GitHub yet; no medical or legal review |

| Readiness level | Decision |
|---|---|
| Engineering demonstration | Ready, with the documented limitations (verdict `ENGINEERING_DEMO_READY`) |
| Controlled pilot | Not ready. It would need permissioned data, a live-model evaluation, a signed-in end-to-end test, persistence in a deployed environment, consent and legal review, the deletion fixes, and monitoring. |
| Production | Not ready. It would need everything a pilot needs, plus a deployment environment, multi-instance support, rate limiting, operations, and medical and legal governance. |

The owner authorisations that remain (hosted-model evaluation, live tools, the hospital-beds decision, a Firebase test account) are listed in section H of the [unified evaluation report](ai_service/evaluation/unified_evaluation_2026_12_05/UNIFIED_EVALUATION_REPORT.md). The 4 December verdict and gap register are in [`docs/engineering/production-readiness/`](docs/engineering/production-readiness/); the 6 December register is [`production_gap_register.md`](ai_service/evaluation/final_completion_2026_12_06/production_gap_register.md).

The full register, with severities, is [`docs/assessment/09_GAP_REGISTER_AND_READINESS.md`](docs/assessment/09_GAP_REGISTER_AND_READINESS.md).

## 7. Demo and Getting Started

### The demo

The demo runs offline with scripted models and synthetic data. It is not a live-model demonstration, and not a signed-in browser session. The scenario (`gocare-demo-jakarta-kl-knee-v1`) is a traveller from Jakarta having a knee replacement in Kuala Lumpur, with these details:
- a wheelchair user;
- a USD budget;
- departure on 1 December 2026, treatment on 3 December, return on 22 December.

A 5-minute walkthrough was recorded on 28 November 2026. It shows:
- **the real frontend**, signed out, as a production build with the demo-mode banner;
- **a replay of real backend runs** with scripted models: a full journey, a stop for missing recovery evidence, an over-budget review, a currency refusal, a clarifying question and free text sent at a pause.

In demo mode `/health` reports `"runtime": {"execution": "scripted_replay", "tools": "mock", ...}`, so a recording can't be mistaken for a live model. The video isn't published in this repository. The replay page opens directly in a browser with no backend: [`artifacts/demo/replay-20261128/site/index.html`](artifacts/demo/replay-20261128/site/index.html). [`artifacts/demo/GoWell_MY_Demo_Recording_Notes.md`](artifacts/demo/GoWell_MY_Demo_Recording_Notes.md) explains how the recording was made. [`artifacts/demo/GoWell_MY_Demo_Script.md`](artifacts/demo/GoWell_MY_Demo_Script.md) is the script for a signed-in demo.

### Prerequisites

You need:
- Python 3.11;
- Node.js 22;
- a Firebase project with email/password sign-in, because the planning API requires a verified ID token in every mode, including demo mode.

### Backend

From the repository root:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # Windows; use .venv/bin/python elsewhere
.venv/Scripts/python -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```

Configuration comes from environment variables or a local `.env` file, which must never be committed.

| Variable | Purpose |
|---|---|
| `GOCARE_FIREBASE_PROJECT_ID` | Firebase project whose ID tokens the backend accepts |
| `GOCARE_ENV` | `dev` (default), `staging` or `production`; any other value stops start-up. Production needs PostgreSQL with the session migration applied, plus `GOWELL_MAX_COST` and owner-confirmed model prices (`GOWELL_PRICING_JSON`); without them it refuses to start. It also builds only models marked `QUALIFIED_FOR_PRODUCTION` in `ai_service/src/agentic/model_registry.py`, and none is, so a production start is refused. Staging builds local models; a cloud model only with `GOWELL_CLOUD_EVAL=1`. |
| `PLANNER_PROVIDER`, `VERIFIER_PROVIDER`, `CURATOR_PROVIDER` | `google` (default), `groq` or `ollama`. `ollama` uses a local Ollama server (`OLLAMA_BASE_URL`, loopback only) for staging; it is optional and never needed for the tests. |
| `GOCARE_DEMO_MODE` | `on` runs the scripted agents and the synthetic scenario. It needs no model keys and is refused in production. |
| `GOOGLE_API_KEY` | Gemini key for live mode. A placeholder is enough in demo mode. |
| `GROQ_API_KEY`, `SERPER_API_KEY`, `RAPID_API_KEY` | Optional live-mode model and tool keys |
| `EXTERNAL_TOOLS` | `live` enables external tool calls. Anything else keeps them stubbed. |
| `EXTERNAL_TOOLS_ALLOW` | Comma-separated exact host names that live calls may reach; any other host is refused |
| `GOWELL_MCP_FETCH_PYTHON` | Python interpreter of an environment with `mcp-server-fetch`. With `EXTERNAL_TOOLS=live`, this registers the MCP fetch tool on the travel and logistics planners, which can then reach only hosts in `EXTERNAL_TOOLS_ALLOW`; unset, the tool doesn't exist |
| `CORS_ORIGINS` | Allowed frontend origins (default: `http://localhost:3000` and `http://127.0.0.1:3000`) |
| `GOWELL_RATE_LIMIT`, `GOWELL_RATE_SESSIONS`, `GOWELL_RATE_CHAT`, `GOWELL_RATE_AUTH_FAILURES`, `GOWELL_RATE_IP`, `GOWELL_MAX_ACTIVE_RUNS_PER_USER`, `GOWELL_MAX_BODY_BYTES`, `GOWELL_TRUSTED_PROXIES`, `GOWELL_RUN_LIMIT_SECONDS` | Request limits (`ai_service/src/rate_limit.py`). Defaults: 3 new sessions and 10 planner runs a minute per signed-in user, 1 active run per user, 10 refused sign-ins a minute per IP, 120 requests a minute per IP, 1 MiB request bodies, a 900-second run limit. Over a limit the API answers 429 with `Retry-After`. Counters are per process and reset on restart, so they suit the single-worker demo only. |
| `POSTGRES_URI` | Empty keeps sessions in memory. Set, it stores sessions and checkpoints in PostgreSQL; apply the session migration first (section 3). |

The active knowledge base (`ai_service/src/db/medical_knowledge.db`) is git-ignored and not included. Demo mode and the offline tests run without it.

### Frontend

From `frontend/`:

```bash
npm ci
npm run dev        # http://localhost:3000
```

Set `NEXT_PUBLIC_BACKEND_BASE_URL` and the `NEXT_PUBLIC_FIREBASE_*` settings in `frontend/.env.local`, which is not committed.

### Running the tests

These are the commands CI runs ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)), plus lint, which CI doesn't run. CI also runs the PostgreSQL tests in a separate job:

```bash
# Backend (repository root)
GOCARE_RUN_REPORTS=0 python -m pytest ai_service/test/agentic -q
python scripts/gen_frontend_types.py --check                  # the generated contract is current

# Frontend (frontend/)
node --import ./test/support/register.mjs --test "test/*.test.mjs"
npx tsc --noEmit -p tsconfig.json --strict
npm run lint
```

The PostgreSQL tests run only when `GOCARE_TEST_POSTGRES_URI` points to a throwaway database. The Playwright browser journey in `e2e/` needs a real Firebase sign-in and isn't run in CI. Two scheduled workflows (`daily-monitoring.yml`, `weekly-evaluation.yml`) run deterministic checks with no secrets and no model or tool calls.

To reproduce the 5 December offline evaluation (no network or keys needed):

```bash
# Retrieval ablation (uses the committed precomputed vectors)
python -m ai_service.evaluation.final_engineering_completion_2026_12.rag_ablation.run_ablation --date 2026-12-05 --out <output folder>
# Agent and system scenarios (scripted agents, network blocked)
python -m pytest ai_service/test/agentic/test_final_eval_v1_scenarios.py ai_service/test/agentic/test_final_eval_v1_security.py
```

## 8. Project Evolution and Documentation

### From final-year project to v1.0

GoWell MY began as an undergraduate final-year project (FYP) under the name GoCare. Some environment variables, the demo scenario id and some log text still use that name.

**The original project (report dated September 2025).** It set three objectives:
1. reliable and verifiable medical tourism information;
2. a unified platform for fragmented travel data;
3. personalised recommendations using agentic AI.

Its target user was the international medical tourist in general. It was built as a single LLM planning agent that called medical, travel and logistics tools. It was tested with backend unit and integration tests; frontend-to-agent end-to-end testing was explicitly out of scope.

The report selected an Agile approach that combined Scrum-based sprint planning with DevOps practices. Its work breakdown structure planned three sprints:
1. authentication, profile management and preference input;
2. plan generation and the plan summary;
3. the plan detail view and the dashboard.

Final bug fixing, testing and closure followed. As a single-developer project, it has no record of formal Scrum ceremonies or roles, and none is claimed.

**The re-engineering (October 2025 to November 2026).** It happened in three steps:
- **October–November 2025.** LangChain v1.0 and LangGraph were adopted.
- **April 2026.** A restructuring removed the vector store and the single-agent tools, moved to a SQLite knowledge base, and split the workflow into LangGraph stage subgraphs behind FastAPI.
- **November 2026.** A series of weekly, test-first increments added most of what this README describes: the code-enforced rules, the typed contract, CI, the validated user choices, the verifier binding, backend authentication, the recovery-evidence rule, demo mode, the offline evaluation and the redesigned interface. The target market was also narrowed to Malaysia, covering domestic and inbound travel.

None of these later capabilities is claimed for the original project. Against the original objectives, the re-engineered system advances the second and third offline. It doesn't meet the first for real data, because it has no verified provider data. [`docs/assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md`](docs/assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md) traces each objective.

### Documentation

| Document | Content |
|---|---|
| [`docs/project/project-charter.md`](docs/project/project-charter.md) | Charter: purpose, users, objectives, boundaries, constraints, priorities, methodology, evolution |
| [`docs/product/product-positioning.md`](docs/product/product-positioning.md) | Product definition, user journey, comparison with general-purpose assistants, data governance |
| [`docs/evaluation/evaluation-plan-v1.md`](docs/evaluation/evaluation-plan-v1.md) | Evidence layers, scenario categories, the proposed comparative evaluation |
| [`docs/technical-overview.md`](docs/technical-overview.md) | Technical overview |
| [`docs/assessment/FINAL_PROJECT_CLOSURE_EVALUATION.md`](docs/assessment/FINAL_PROJECT_CLOSURE_EVALUATION.md) | Final closure evaluation and readiness decisions (2026-12-01) |
| [`docs/assessment/EXECUTIVE_SUMMARY.md`](docs/assessment/EXECUTIVE_SUMMARY.md) | Validation summary of 2026-11-28 |
| [`docs/assessment/TEST_RESULT_INDEX.md`](docs/assessment/TEST_RESULT_INDEX.md) | Every test and evaluation result, by mode |
| [`docs/assessment/09_GAP_REGISTER_AND_READINESS.md`](docs/assessment/09_GAP_REGISTER_AND_READINESS.md) | Gap register and readiness |
| [`ai_service/evaluation/final_completion_2026_12_06/FINAL_COMPLETION_REPORT.md`](ai_service/evaluation/final_completion_2026_12_06/FINAL_COMPLETION_REPORT.md) | Latest evaluation (6 December 2026): MCP integration, local model, real tools, safety fixes, redaction erratum, release record |
| [`ai_service/evaluation/unified_evaluation_2026_12_05/UNIFIED_EVALUATION_REPORT.md`](ai_service/evaluation/unified_evaluation_2026_12_05/UNIFIED_EVALUATION_REPORT.md) | Evaluation of 5 December 2026: runtime profiles, results by category, authorisations still needed |
| [`ai_service/evaluation/moh_beds_restricted_readiness_2026_12_05/EVIDENCE_PACKAGE.md`](ai_service/evaluation/moh_beds_restricted_readiness_2026_12_05/EVIDENCE_PACKAGE.md) | Hospital-beds restricted candidate and the owner decision it awaits |
| [`ai_service/evaluation/README.md`](ai_service/evaluation/README.md) | Evaluation packages, newest first |
| [`docs/README.md`](docs/README.md) | Full documentation index |

## License

Released under the MIT License. See [`LICENSE`](LICENSE).
