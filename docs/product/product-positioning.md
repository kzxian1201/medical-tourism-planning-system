# GoWell MY: Product Positioning, Workflow and Data Governance

**Status of this document:** current, written 2026-11-30 for Portfolio v1.0. Every capability claim below is checked against the code. Where the code and an earlier description differ, this page follows the code and says so.

**Related documents:**
- `docs/project/project-charter.md`: charter, scope, methodology;
- `docs/evaluation/evaluation-plan-v1.md`: scenarios and the comparison plan;
- `docs/assessment/09_GAP_REGISTER_AND_READINESS.md`: gaps.

---

## 1. Product definition

> **GoWell MY is an AI-assisted, evidence-aware medical travel planning workspace that helps people organise healthcare-related journeys within Malaysia or when travelling to Malaysia.**

**How it works, briefly:**
- **Input.** The user brings a healthcare service or procedure category they have already chosen, plus their dates, budget and needs.
- **Planning.** GoWell MY organises the trip around that choice in three stages, and the user confirms each stage.
- **Scope.** It is a planning and coordination application. It is **not** a medical decision-making system.

**Positioning principle:** *AI is the engine. The system is the solution.*

The value of GoWell MY does not come from using an LLM or retrieval on their own; general-purpose assistants can do both. It comes from combining LLM planning steps with:
- a domain workflow;
- rules enforced by application code;
- evidence labels;
- user checkpoints;
- an evaluation that can be repeated.

## 2. The problem, from the traveller's side

**Example.** Aisyah lives in Penang. She has chosen to have a procedure at a hospital in Kuala Lumpur. Before she can go, she needs to settle:
- **when** to travel, her procedure date, and when it is reasonable to return;
- **which facilities** in Kuala Lumpur offer the procedure, and what an indicative cost might be;
- **how** to get there, and **where** to stay nearby, preferably with step-free access because her mobility is limited;
- **whether** all of this together fits her budget;
- **how** she will get around locally.

Each answer comes from a different place: hospital pages, airline and hotel sites, friends, forums. Each source is current or out of date, reliable or not, to a different degree. The decisions also depend on each other. A later return date changes the accommodation cost, and the hospital choice changes where she should stay. She ends up keeping track of it all by hand.

**What GoWell MY does for her:**
1. **One staged process.** It turns these questions into one process.
2. **Constraints checked by code.** Her budget, her dates and the recovery evidence are checked by code at each stage.
3. **Clear labels.** It shows what it knows, what it doesn't know, and where each detail came from.
4. **She decides.** Nothing moves on until she chooses.

**What v1.0 cannot yet do for her:**
- **Ringgit budgets.** Budgets are USD-only, so Aisyah would have to enter her budget in USD (gap G-P1-03).
- **Flights only.** Travel options cover flights and hotels. There is no rail or bus search.

## 3. Target users

| Group | Status in v1.0 |
|---|---|
| **Primary.** Domestic travellers going between Malaysian states for healthcare | In scope. Partly supported (no MYR budgets). |
| **Primary.** International travellers coming to Malaysia for healthcare | In scope and supported (demo: Jakarta → Kuala Lumpur) |
| **Supporting.** Family members or caregivers organising the trip | Intended. There is no separate caregiver feature; they use the same workspace. |

- **Market:** Malaysia as the destination.
- **Not a primary use case:** outbound travel from Malaysia.
- **Earlier definition:** the original FYP's broader "medical tourist" definition is kept as history in `docs/project/project-charter.md` §1.3.

**What "treatment" means here:**
- The user selects the healthcare service or procedure category.
- The system does not choose it. The planner is told not to guess, and a deterministic intent check asks a clarifying question when no medical purpose is named.
- A "treatment option" in the interface is an offer at a facility for the service the user chose.

## 4. How GoWell MY works

### 4.1 Before planning: understanding the request

A deterministic intent check runs **before any model is called**:
- banned requests are refused;
- unrecognised requests are refused;
- requests that name no medical purpose get a clarifying question.

None of these cases calls a model.

### 4.2 Stage 1: Healthcare planning

**What happens:**
- **Facility options.** A planning model proposes facility options for the service the user chose. It looks records up in the small seed knowledge base, ranked with BM25 by default (keyword lookup is an option; updated 2026-12-07).
- **Labels.** Code labels where each detail came from. The possible labels are:
  - "Name listed in the GoWell MY knowledge base · seed data, not a live record; other details are not from this record";
  - "Name reported by the planning assistant · not verified";
  - "Indicative estimate … not a quote";
  - Unknown;
  - "Synthetic demo data".
  - **Nothing is ever labelled verified.**
- **Budget gate.** Code checks each option against the user's budget, with a 20% tolerance:
  - an unknown cost is never counted as zero;
  - a budget in a different currency from the cost is refused, never converted;
  - zero, negative or unreadable budgets stop the plan.
- **Pause.** The workflow pauses. The user selects one option or asks for the step to be redone. An over-budget option needs explicit review.

### 4.3 Stage 2: Travel and accommodation

**What happens:**
- **Options.** A planning model proposes flights and accommodation. The tools are stubbed unless live tools are enabled, and the flight search is one-way.
- **Recovery check.** Code checks the trip dates:
  - the treatment date must fall between departure and return;
  - the time between treatment and return must meet the recovery period in a **reviewed recovery-evidence record**.
  - If there is no such record, the result is INCOMPLETE. The model's own estimate is never used to pass the check.
- **Verifier.** An LLM verifier reviews a flight-and-hotel pair, and code binds its verdict to that exact pair. An error, a timeout or unusable output counts as INCOMPLETE, never as a pass.
- **Pause.** The user selects a flight and a hotel. If they change either one, the new pair is verified again.

**Accessibility needs:**
- The user's accessibility needs are passed to the planners and the verifier.
- A deterministic accessibility rule class exists in `policies/accessibility.py` and has unit tests, but **the runtime graph does not call it**. Accessibility is therefore considered by the models, **not enforced by code**.

### 4.4 Stage 3: Local logistics

**What happens:**
- **Options.** A planning model proposes local logistics, with the accessibility and dietary needs in its prompt.
- **Failures.** A failed or empty logistics step is never offered for approval.
- **Pause.** The user approves the logistics.

### 4.5 Final plan

**What happens:**
- **Finalization guard.** The plan is finalized only if the verifier passed **exactly** the flight and hotel the user selected.
- **Budget summary.** The plan includes a budget summary that states which costs are known and which are missing. Because the flight search is one-way, the estimate is never marked complete.
- **Not saved.** The final plan is **not saved** and lives only in the browser tab (G-P1-01).
- **Honest status.** When a stage cannot continue, the run stops early with an honest status: DRAFT, NEEDS_REVIEW, FAILED or BLOCKED.

### 4.6 The role of AI, in plain terms

| The AI (LLM) does | The application code does |
|---|---|
| Interpret the request inside each stage | Fix the order of the stages and the pause points |
| Propose facility, travel and logistics options | Check the budget, the currency, the dates and the recovery evidence |
| Write descriptions and notes | Decide the source labels; never upgrade one |
| Review the selected flight and hotel (verifier) | Accept only a structured choice from the user, checked against the paused step |
| | Allow finalization only for the verified pair |
| | Limit retries and tool calls; stop honestly when information is missing |

The system is **code-orchestrated with LLM-powered planning steps**. It is not an unrestricted autonomous agent, and not an autonomous multi-agent system.

**Where the LLM still has authority:** the travel verifier's PASS is an LLM judgement. Code binds that judgement to the exact pair and fails closed, but code does not do the judging.

## 5. What GoWell MY does and does not do

| GoWell MY helps users | GoWell MY does not |
|---|---|
| Organise healthcare-related travel information in one workspace | Diagnose conditions or recommend clinical treatment |
| Work through healthcare → travel → logistics → final plan | Decide whether a procedure is necessary, or assess fitness to travel |
| See where each piece of information came from, and what is unknown | Guarantee medical suitability or provider availability |
| Keep budget, currency and recovery dates in check | Guarantee prices or travel availability |
| Stay in control: nothing proceeds without their choice | Book, reserve or take payment (not implemented) |
| | Replace a doctor or the hospital |
| | Provide a verified directory of Malaysian providers |

## 6. Why GoWell MY instead of a general-purpose AI assistant?

GoWell MY does **not** claim to be more intelligent or more accurate than ChatGPT, Gemini or Claude. Those assistants can already search, read uploaded documents, use tools and follow structured prompts. Having a knowledge base, or using retrieval, is not on its own an advantage. No controlled comparison has been run (see §6.3).

### 6.1 The difference is at the system level

| General-purpose assistant | GoWell MY |
|---|---|
| Built to answer a broad range of questions | Built for one problem: healthcare-related travel planning |
| The user supplies the context and keeps the plan together across turns | A typed planning state carries the selections from stage to stage |
| Constraints are honoured if the model follows the instructions | Key constraints are checked by code, whatever the model outputs |
| The user must check which statements are sourced | Code labels each detail's source; nothing is labelled verified without evidence |
| "Approval" is whatever the next message says | Only a structured choice, checked against the paused step, moves the plan on |
| Hard to re-run the same case and compare | Fixed scenarios, scripted runs and decision traces are reproducible |

### 6.2 Five system-level differentiators, and their actual status

| Differentiator | What it means | Implemented in v1.0 | Not yet |
|---|---|---|---|
| **A. Domain-specific workflow** | Planning in connected stages, not in separate conversations | Fixed LangGraph order; three pauses; typed state; early stops with an honest status | Plans are not saved; sessions are lost on restart |
| **B. Evidence-aware information** | Each detail has a source and a status | Catalogue labels (KB name match, assistant-reported, estimate, unknown, synthetic); budget value classes (`ai_reported_unverified`, `seed_range`, `system_estimate`, `unknown`, `invalid`, with no "verified" class); recovery INCOMPLETE | **No system-verified real data exists.** Labels can only say "seed", "reported" or "unknown". |
| **C. Deterministic business rules** | Code enforces what must be right | Intent check; budget gate (20%), currency refusal, invalid budget stop; date consistency and recovery evidence; choice validation; finalization bound to the verified pair; retry and tool-call limits | The accessibility rule and other policy classes (freshness, provenance, visa) exist but are not called at runtime (architecture overview, AG-01) |
| **D. Human-in-the-loop control** | The user keeps decision authority | Pauses before travel, logistics and finalize; `select` or `redo` only; free text never resumes; over-budget needs explicit review; a changed flight or hotel is re-verified | The four-state decision lifecycle (below) is **designed, not implemented** |
| **E. Reproducible evaluation** | The behaviour can be re-run and checked | Demo mode with a fixed synthetic scenario; DRY scenarios L01–L10; frozen, hash-pinned evaluation specs; metadata-only decision traces; CI | Live-model evaluation; the comparative evaluation |

**The decision-authority labels:**
- The terms USER_SELECTED, AGENT_SUGGESTED, SYSTEM_VERIFIED and USER_CONFIRMED come from a design record, `docs/progress/w2-destination-trust-contract.md` §2. The prompt for this refinement called the last one USER_RECONFIRMED.
- The record's own status is "Trust gate, confirmation flow and fixture migration: **BLOCKED**". These four labels **do not exist in the code**.

How v1.0 covers each label today:

| Design label | Nearest v1.0 behaviour |
|---|---|
| USER_SELECTED | Profile fields entered by the user, and the user's validated `select` choice at a pause. The agent cannot set, change or clear the destination fields (the destination lock). |
| AGENT_SUGGESTED | Every planner option; amounts labelled `ai_reported_unverified`; names labelled "reported by the planning assistant · not verified" |
| SYSTEM_VERIFIED | **Not available.** No value is verified against a reference source. A KB *name match* is labelled as seed data, not as verified. |
| USER_CONFIRMED / RECONFIRMED | The explicit over-budget review; the re-verification after a flight or hotel change; the approval of each stage |

### 6.3 A proposed comparison (not run)

A fair comparison would run the same user requirements and the same reference documents through three configurations:
1. a general-purpose assistant with direct prompts;
2. the same assistant with the same reference documents provided;
3. GoWell MY with its workflow, retrieval and rules.

It would compare evidence traceability, constraint compliance, handling of unknowns, consistency of requirements, user control and reproducibility.

The design is in `docs/evaluation/evaluation-plan-v1.md` §3. **No comparative results exist**, and none are claimed.

## 7. Two operating profiles

| | Profile A: real-world planning | Profile B: synthetic evaluation |
|---|---|---|
| Purpose | Plan with accessible, permissioned real information, and show its actual gaps | Exercise the full workflow, the rules and the failure paths on known scenarios |
| How it runs today | Live mode: real model classes, with the Active KB (seed-derived, LLM-rewritten) and tools stubbed unless `EXTERNAL_TOOLS=live` | Demo mode (`GOCARE_DEMO_MODE=on`): scripted agents and one synthetic scenario (`gocare-demo-jakarta-kl-knee-v1`); DRY and replay harnesses |
| Data | **No permissioned, verified real provider data is available** (G-P1-10), so Profile A can show labels and gaps but not verified facts | Every facility, airline, hotel and price is fictional, carries "(synthetic)" in its name and `is_mock_data = True`, and is labelled "Synthetic demo data" |
| Rules | Same graph, same deterministic rules | Same graph, same deterministic rules. The recovery registry has demo evidence for the synthetic treatment only. |
| Status | **Blocked by data availability.** Live quality **not evaluated**. | Implemented and used for the recorded demo and the offline evaluation |

**How the two profiles are kept apart:**
- **One switch for the whole process.** Demo mode is a process-wide setting, chosen at start-up.
- **No live-model fallback.** A demo-mode server runs only scripted agents and refuses to start if any of them fails to build.
- **Not in production.** Demo mode is refused when `GOCARE_ENV=production`.
- **Visible.** The `/health` route reports demo mode, and the UI shows a banner.

**What is not separated:**
- Data is not partitioned **per request**.
- One server cannot serve both profiles at once.
- Synthetic records are kept apart by their labels and by the scripted agents, not by a separate store.

**Recommended future work:** store real and synthetic data separately, with a store-level profile tag. Today, this separation would only matter once Profile A has real data.

## 8. Data governance and information reliability

A healthcare-related planning application is only as good as its information. A working AI workflow **cannot make up for** missing, unreliable or unauthorised source data. This is the project's main constraint.

| Concern | Current state |
|---|---|
| **Source credibility** | Thirty public sources were catalogued. None is integrated as verified runtime data. |
| **Provenance** | Each KB record carries a stored provenance and verification status. The status is read as stored and never upgraded. Model-reported provenance is never used to raise a label. |
| **Permission and usage rights** | A source's existence is not permission to use it. Rights qualification is fail-closed. One provider's data is **prohibited** after incident INC-01. The MOH hospital-beds slice (68 rows) is **attribution required** (CC BY) and **not integrated**. The rights-cleared text corpus has 0 passages. |
| **Freshness** | Seed records are dated (2024 seed data). A seed date is shown as a seed date, never as a verification date. A freshness rule class exists but is not called at runtime. |
| **Verification status** | **Verified: none.** The Active KB was rewritten by an LLM step, and 0 of 416 fields have evidence. A deterministic, seed-faithful rebuild is staged but **not activated**. |
| **Missing information** | Shown as Unknown. Never counted as zero. A missing recovery record gives INCOMPLETE. |
| **Conflicting information** | **Not assessed** at runtime. There is no conflict-resolution step. Conflicts found during the offline evidence reviews are recorded in the owner's evidence packages, which are kept outside this repository. |
| **Synthetic vs real** | Synthetic data is named, flagged and labelled (§7). Synthetic evaluation results are never presented as real-world evidence. |

**Status words used in this project:** Verified · Partially verified · Unverified · Restricted · Prohibited · Attribution required · Not assessed.

The words "verified", "official" and "trusted" are not used for any v1.0 data.
