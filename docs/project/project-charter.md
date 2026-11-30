# GoWell MY: Project Charter, Scope and Project Management

**Status of this document:** current, written 2026-11-30 for Portfolio v1.0 (`main` = `0cee964`).
**Sources:**
- the original final-year project (FYP) report, dated September 2025 (held by the owner; filename withheld because it contains personal student information);
- the repository and its git history;
- the validation of record in `docs/assessment/` (2026-11-28).

When this page and an assessment record disagree, the assessment record wins. Please report the mismatch.

**Contents:**
1. Project overview
2. Objectives: original and evolved
3. Boundaries
4. Assumptions and constraints
5. Scope and prioritisation
6. Project management methodology
7. Project evolution
8. Stakeholders and readers

---

## 1. Project overview

| Item | Definition |
|---|---|
| Project name | GoWell MY (internal and earlier name: GoCare) |
| Product | An AI-assisted, evidence-aware medical travel planning workspace. It helps people organise healthcare-related journeys within Malaysia or to Malaysia. |
| Kind of system | A planning and coordination application, **not** a medical decision-making system |
| Background | It began as an undergraduate final-year project (report dated September 2025). From October 2025 to November 2026 it was re-engineered into a portfolio-grade Agentic AI engineering project. |
| Current release | Portfolio v1.0 (28 November 2026). It is ready for a portfolio demonstration, with documented limitations. It is **not** ready for a pilot or for production. |

### 1.1 Problem statement

Some people travel for healthcare: to a hospital in another Malaysian state, or to Malaysia from abroad. By the time they plan the trip, they usually already know which service or procedure they want. What remains is a set of decisions that depend on each other:
- **Healthcare information.** Which facilities offer the service, and what an indicative cost might be.
- **Dates.** When to travel, the treatment date, and how long to stay before returning.
- **Getting there.** Flights between the origin city and the destination.
- **A place to stay.** Accommodation near the facility, sometimes with accessibility or dietary needs.
- **Money.** Whether the trip as a whole fits a budget.
- **Local logistics.** Getting around once there.

This information sits in different places: hospital sites, travel sites, government pages and word of mouth. Each source has different reliability and different freshness, and some are not allowed to be reused. The traveller has to search, compare, check and line everything up by hand. One wrong assumption, such as a guessed price or a recovery period that is too short, can affect every later decision.

### 1.2 Purpose

GoWell MY puts these activities into one structured workflow:
- **One stage at a time.** Healthcare, then travel and accommodation, then local logistics.
- **Rules held by code.** Important constraints, such as budget, currency, dates, recovery evidence and valid choices, are enforced by application code, not left to the model.
- **Honest about what it knows.** Every piece of information is shown as known, unknown, unverified or synthetic.
- **The user decides.** The user confirms each stage before the next one starts.

### 1.3 Target users

| Group | Who | Status in v1.0 |
|---|---|---|
| **Primary 1.** Domestic medical travellers | Malaysians travelling between Malaysian states for a healthcare service | In scope. **Partly supported:** budgets are USD-only, so a ringgit (MYR) budget is refused rather than converted (gap G-P1-03). |
| **Primary 2.** Inbound international travellers | People travelling to Malaysia for a healthcare service | In scope and supported. The demo scenario is Jakarta → Kuala Lumpur. |
| **Supporting.** Family members and caregivers | People who help organise someone else's trip | Intended audience. There is **no** separate caregiver role, shared account or delegation feature. A caregiver uses the same workspace. |

- **Destination market:** Malaysia.
- **Out of primary scope:** outbound medical travel from Malaysia to other countries.

**How the target users changed:**
- The FYP report (§1.7.1) defined the target user broadly as "the medical tourist", meaning people travelling *outside their own* place for care.
- Its questionnaire had 30 respondents. Most lived in Malaysia (Kuala Lumpur, Melaka, Selangor, Johor and others), and two lived abroad (§4.1).
- The narrower market definition was adopted on 28 November 2026: Malaysia as the destination, for domestic cross-state and inbound international travel.
- This is a later product decision. It does not rewrite the FYP's objectives.

### 1.4 What "treatment" means in this project

The user chooses the healthcare service or procedure category, for example "knee replacement". GoWell MY then organises the travel planning around that choice. This is enforced:
- **No guessing.** The medical planner's prompt tells it not to guess a treatment when the request names none.
- **A question instead of a plan.** A deterministic intent check runs before any model call. If neither the request nor the profile names a medical purpose, it asks a clarifying question.

In the interface and the code, "treatment option" means an offer at a facility for the service the user chose. It does not mean a clinical recommendation.

**GoWell MY does not:**
- diagnose conditions;
- recommend a clinical treatment;
- decide whether a procedure is medically necessary;
- assess fitness to travel;
- replace professional medical advice;
- guarantee clinical suitability or provider availability.

---

## 2. Objectives: original and evolved

### 2.1 Original FYP objectives (quoted from the report, §1.4; unchanged)

1. To provide reliable and verifiable medical tourism information.
2. To integrate fragmented medical travel data into a unified platform.
3. To deliver personalised, context-aware recommendations using agentic AI.

The report stated that all three were achieved (§8.1). Current evidence does **not** support Objective 1 for real data: the runtime has no permissioned, verified provider data. See `docs/assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md` §2 for the full traceability.

### 2.2 Evolved engineering objectives (2026)

| # | Objective | Status | Evidence |
|---|---|---|---|
| E1 | A structured, staged planning workflow (healthcare → travel → logistics → final plan) | **Completed** (offline and demo) | `docs/assessment/01` §2; DRY L01 |
| E2 | Evidence-aware information handling: provenance labels, unknown never shown as 0, synthetic data labelled | **Completed for labelling.** Blocked for real data. | `05B`; E-4 catalogue labels; gap G-P1-10 |
| E3 | Deterministic enforcement of the key constraints: budget, currency, recovery dates and evidence, valid choices, finalization | **Completed** for the rules listed in the product positioning document (§4.6 and §6.2, row C). Accessibility is not enforced by code (G-P2-11). | `01` §2.4–2.6; `02` |
| E4 | Human-in-the-loop control: pauses, validated choices, free text never resumes a step | **Completed** (offline; local HTTP) | DRY L01, L06, L09; `test_r3_*` |
| E5 | Authentication and per-user session ownership | **Completed** at the backend (offline and local HTTP). The signed-in browser journey is **not verified**. | `06` §1; gap G-P1-02 |
| E6 | Reproducible testing and evaluation | **Completed offline.** Live evaluation **not evaluated**. | `TEST_RESULT_INDEX.md`; CI run `46143506716` |
| E7 | Demonstrate practical Agentic AI engineering concepts | **Completed** for a portfolio demonstration | Recorded walkthrough and replay site |

---

## 3. Boundaries

| In scope | Out of scope |
|---|---|
| Healthcare-related travel planning | Medical diagnosis, consultation and clinical treatment recommendations |
| Malaysia as the destination: domestic cross-state and inbound international travel | Outbound medical travel from Malaysia, as a primary use case |
| User-selected healthcare services or procedure categories | Deciding whether a procedure is needed, or fitness-to-travel decisions |
| Facility options, flights, accommodation and local logistics | Booking, reservations and payment (not implemented) |
| Budget, currency and recovery-date checks; accessibility needs passed to the planners | Guaranteed provider availability, prices or medical suitability |
| Structured AI-assisted planning with user confirmation | Hospital ranking |
| Evidence-aware information handling and synthetic-data labelling | A verified healthcare provider directory |
| | Production operation: multi-instance deployment, monitoring, medical and legal review |

---

## 4. Assumptions and constraints

| Area | Assumption or constraint | Effect on readiness |
|---|---|---|
| **Data availability** | No permissioned, verified Malaysian provider dataset is available to the project. The Active Knowledge Base (KB) is small (8 hospitals, 5 treatments, 7 doctors, 5 visa rules, 8 accommodations) and was rewritten by an LLM step. 0 of 416 fields have evidence. | Real-world planning (Profile A) cannot present verified facts. This is the main blocker for a pilot. |
| **Source reliability** | Public sources differ in authority and freshness. Thirty were catalogued, but none is integrated as verified runtime data. | Labels never claim "verified". |
| **Usage rights** | A source's existence is not permission to use it. One provider's data was classed as prohibited after incident INC-01. The Ministry of Health (MOH) hospital-beds slice is CC BY, but it is not integrated. | Rights-qualification tooling exists. The rights-cleared text corpus is empty (0 passages). |
| **Recovery evidence** | The recovery-evidence registry is empty. | Outside demo mode, the recovery check always reports INCOMPLETE. |
| **External APIs** | Flight, hotel and web tools are stubbed unless `EXTERNAL_TOOLS=live`. Flight search is one-way. | The budget estimate is never marked complete (G-P2-05). |
| **Cost** | No paid live-model evaluation has been authorised. Live runs are capped and need an authorisation file. | Model quality, latency, tokens and cost are unmeasured (G-P1-09). |
| **Development resources** | A single developer, with AI-assisted engineering. No dedicated QA, clinical or legal reviewer. | Medical and legal review is missing (G-P2-03). |
| **Evaluation datasets** | The retrieval and agent datasets were written by the developer. The retrieval-method corpus is synthetic. | The metrics are internal evidence, not independent benchmarks. |
| **Operations** | Sessions and checkpoints are kept in memory, in one process. Configuring `POSTGRES_URI` does not give working persistence: a reachable database makes start-up fail, and a production start fails. | Restarts lose sessions. Multi-instance operation is unsupported. |

---

## 5. Scope and prioritisation

Priority says **how important** an area is. Status says **how complete** it is. They are recorded separately: a P0 item can be partly complete.

| Priority | Area | Purpose | Status | Evidence | Dependencies | Remaining gaps |
|---|---|---|---|---|---|---|
| P0 | Product foundation | Identity, scope, target users, boundaries | **Completed** | This document; `docs/product/product-positioning.md`; README | — | MYR budgets for domestic users (G-P1-03) |
| P0 | Core planning workflow | Stages, pauses, state transitions, early stops | **Completed** (offline, demo) | `01`; DRY L01–L10; CI | — | Signed-in browser journey not verified (G-P1-02) |
| P0 | Evidence and uncertainty | Source labels, unknown handling, user decision control | **Partially completed** | E-4 labels; budget value classes; recovery INCOMPLETE; `05B` | Real data (P1) | The four-state decision lifecycle is designed but not implemented. Refusals are shown in an itinerary layout (G-P1-05). |
| P0 | Reproducible demonstration | Show the workflow on controlled scenarios | **Completed** | Demo mode; replay site; recorded walkthrough; DRY pass | — | The signed-in, live-model demo has not been recorded |
| P1 | Real-world data coverage | Accessible, permissioned, reliable data | **Blocked** (data availability) | Rights tooling; pre-evaluation qualification records | Source permissions; owner decisions | 0 rights-cleared passages; empty recovery registry (G-P1-10) |
| P1 | Planning quality | Retrieval and planning consistency | **Partially completed** | Retrieval R@3 1.000 and P@3 0.421 (developer set); method comparison with no winner | Real data; live evaluation | Answer-level quality not evaluated (G-P1-11) |
| P2 | Live AI evaluation | Model quality, latency, tokens, cost | **Not started** (harness built; runs not authorised) | `live_bounded_v1` harness; cost guard; DRY pass | Model ids, prices, budget authorisation | G-P1-09 |
| P2 | Reliability and persistence | Session durability, auth E2E, recovery | **Partially completed** | Auth and session ownership tests; Postgres tests exist but are skipped | Disposable Postgres; Firebase test project | Plans not saved (G-P1-01); durability (G-P1-12); Firestore rules (G-P1-15) |
| P3 | Production readiness | Security, privacy, operations, monitoring, deployment | **Not started** | — | All of the above | Consent and legal pages (G-P1-06); deletion (G-P1-07, G-P1-14); redaction; multi-instance; operations (G-P2-01..03) |

The full gap register is `docs/assessment/09_GAP_REGISTER_AND_READINESS.md`.

---

## 6. Project management methodology

### 6.1 Documented methodology

The FYP report (§1.6, §3.1.8) selected **Agile development, integrating Scrum-based sprint planning with DevOps practices**. It compared this with Waterfall, Agile, Scrum and DevOps on their own.

The report's reasons, summarised:
- **Iteration.** Agentic AI components need repeated tuning from feedback and performance data, which iterative sprints allow.
- **Changing requirements.** Requirements change with healthcare policy, travel rules and AI capabilities, so the method has to adapt.
- **Early value.** Incremental delivery lets the highest-priority components be built and tested first.
- **Quality.** DevOps adds automated testing and integration, for repeatable and reliable delivery.

**What the evidence does and does not show:**
- The report describes Scrum ceremonies in general terms (§3.1.5): sprint planning, daily stand-ups, reviews and retrospectives.
- There is **no evidence** that the project ran these ceremonies, or that it had separate Scrum roles. It was a single-developer project.
- This document therefore claims **sprint-based planning**, not a full Scrum implementation.

### 6.2 Work Breakdown Structure (WBS) and sprint allocation (FYP report, §3.3)

The WBS has five phases:
1. Project initiation: background, problem, objectives, scope, literature review, a requirements questionnaire, requirements elicitation, and scheduling with the WBS and Gantt chart.
2. Analysis: use cases, a traceability matrix, low-fidelity prototypes.
3. Planning and design: architecture, and assigning modules to increments by priority.
4. Development and testing: three sprints plus final enhancements.
5. Closing.

| Increment | Modules (each developed, tested and deployed in its sprint) |
|---|---|
| Sprint 1 | User Authentication and Profile Management; User Preference Input |
| Sprint 2 | Intelligent Plan Generation; Plan Summary |
| Sprint 3 | Plan Detail View; User Dashboard |
| Final enhancements | Fix module bugs |
| Closing | Final testing (unit and integration) and quality assurance; finalise deliverables; document lessons learnt; project closure |

**What this record does not contain:**
- **Dates and durations.** The Gantt chart (§3.4) is an image. Its sprint dates and durations are not reproduced here and are **not verified**.
- **Testing scope.** The FYP's testing was backend unit and integration testing (§7). It explicitly excluded frontend–agent end-to-end testing and user acceptance testing (Table 7.3).
- **Non-functional testing.** Non-functional requirements were defined (§4.2.2: maintainability, usability, security, scalability to 10,000 concurrent users), but there is no record of testing them. The scalability requirement in particular has **not been evaluated**.

### 6.3 How the 2026 engineering work was managed

The 2026 work kept the iterative, increment-and-verify approach, but the records name the increments **weeks, waves and phases**, not Scrum sprints. Each increment followed the same steps:
1. Write failing tests or an audit of the known gaps (for example `5123e4b` "W2-0: failing tests for the known week 2 gaps").
2. Implement the change.
3. Run the full offline regression.
4. Record the acceptance in `docs/progress/acceptance-register.md` and the per-milestone records.
5. Keep open owner decisions in a numbered decision register.

**DevOps practices that are actually in place:**
- GitHub Actions CI on pushes to `main` and `overhaul/**`, and on pull requests (backend tests and contract check; frontend tests, generated types and strict TypeScript);
- Dependabot dependency updates;
- a generated JSON-schema contract between backend and frontend, checked in CI;
- frozen, hash-pinned evaluation specifications;
- metadata-only run reports.

**Not in place:** continuous deployment to an environment, monitoring and rollback (G-P2-02).

---

## 7. Project evolution

The two periods are separate. Capabilities of 2026 are not claimed for the original FYP.

| Period | Activities (all have evidence) | Evidence |
|---|---|---|
| **2025: academic FYP foundation** (to September 2025) | Problem discovery and literature review; a 30-respondent Google Form questionnaire; functional and non-functional requirements; methodology selection; WBS and Gantt planning; an LLM single-agent system (Planning Agent → Medical, Travel and Logistics tools); Firebase and a Next.js frontend; backend unit and integration tests | FYP report §1–§8 |
| **October–November 2025: post-report rework** | Repository created; LangChain v1.0 adopted and LangGraph added; the main tool moved to an agent with a graph server | Commits `32d0b4d` → `4ee826c` |
| **April 2026: architecture reassessment** | The legacy ChromaDB vector store and single-agent tools removed; SQLite keyword knowledge base; a LangGraph workflow with isolated stage subgraphs; FastAPI with SSE; an LLM-as-judge plan evaluator | Commits `fa6e99f` → `58180d2` |
| **November 2026: engineering evolution** | Baseline audit (the backend did not start); deterministic budget gate; typed SSE contract; CI; graph tests with scripted agents; verifier verdicts bound to the selected pair; validated HITL choices; backend authentication and session ownership; recovery-evidence rule; demo mode; offline agent and retrieval evaluation; a human-centred UI redesign; portfolio v1.0 validation and documentation | Commits `8c39020` → `0cee964`; `docs/progress/`; `docs/assessment/` |

One commit message from April 2026 (`df1f7ba`) says "multi-agent workflow". The architecture decision of November 2026 (`docs/adr/ADR-001-agentic-workflow.md`) describes the system more precisely: a **code-orchestrated workflow with LLM steps**, not an autonomous multi-agent system.

---

## 8. Stakeholders and readers

| Reader | What to read first |
|---|---|
| Non-technical readers and potential users | README §1–§6 |
| Product and project reviewers | This document; `docs/product/product-positioning.md` |
| Software and AI engineering interviewers | README §8–§12; `docs/technical-overview.md`; `docs/adr/ADR-001-agentic-workflow.md`; `docs/assessment/01` |
| Evaluation reviewers | `docs/evaluation/evaluation-plan-v1.md`; `docs/assessment/TEST_RESULT_INDEX.md` |
