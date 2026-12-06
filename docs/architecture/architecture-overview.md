# Architecture overview

GoWell MY plans medical travel in Malaysia, for domestic travellers and for international patients. It plans treatment options, then flights and a hotel, then local logistics. The result is a budget summary, and the user approves each step explicitly. Some identifiers still use the internal name GoCare.

> **Current behaviour (checked against the code on 7 December 2026):** two points below describe an earlier state.
> - **Retrieval:** the knowledge-base lookup now ranks with BM25 by default (`GOWELL_KB_RETRIEVAL`; `keyword` is an option and the rollback). There are still no embeddings in the runtime.
> - **Sessions:** with `POSTGRES_URI` set, sessions and checkpoints are stored together in PostgreSQL through a durable session registry. This is tested only on a local throwaway database. With it empty, both stay in memory and are lost on restart.
> See the README, sections 3 and 5.

**Written:** 2026-11-17 and updated 2026-11-18 (Phase 0). **Updated for Portfolio v1.0** on 2026-11-28 (`main` = `02c6f3e`): backend authentication, the deterministic intent check, the session registry and the run lock.

**Design decision:** `docs/adr/ADR-001-agentic-workflow.md`. The workflow's order is fixed in code, with LLM steps inside it; it is not an autonomous multi-agent system.

**Code-level trace:** `docs/assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md` traces each rule from requirement to code to test on the current code.

## Diagram

```mermaid
flowchart TD
    subgraph Browser["Next.js frontend (frontend/)"]
        UI["Pages: /login, /profile, /plan<br/>PlanSummaryDisplay (option cards)<br/>FinalizedPlanDisplay (final plan)<br/>ServiceModeBanner (demo / live / unknown)"]
        FB["Firebase Auth (email/password)<br/>Firestore: profile, plan sessions<br/>rules: owner uid + pinned app id"]
    end

    subgraph API["FastAPI (ai_service/main.py)"]
        H["GET /health (public)<br/>ready, demo_mode, scenario_id"]
        AU["Firebase ID token verified<br/>session owner = verified uid<br/>one run per session"]
        S["POST /sessions, POST /chat/stream (SSE)<br/>new run | resume | select | redo<br/>R3: free text never resumes"]
    end

    subgraph Graph["LangGraph StateGraph (graph/graph.py)"]
        IG["input_guard<br/>deterministic intent check (refuse / clarify);<br/>resets verdict and retry ledger"]
        MED["medical_dept<br/>W2-3 budget validation (deterministic)<br/>medical planner (LLM, ≤3 attempts)<br/>E-4 catalogue stamp, currency evidence"]
        TR["travel_dept<br/>travel planner (LLM + flight / weather tools)<br/>S6-B1 recovery check (deterministic)<br/>verifier (LLM) - fail closed"]
        LOG["logistics_dept<br/>check travel PASS, logistics planner (LLM)"]
        FIN["finalize<br/>E-2 budget tool (deterministic)<br/>PASS-for-exact-pair guard"]
        CE["close_early<br/>DRAFT / NEEDS_REVIEW / FAILED / BLOCKED proposal"]
        OG["output_guard<br/>serialise, mask passport-like numbers"]
    end

    CP[("Checkpoints<br/>MemorySaver (dev, demo)<br/>AsyncPostgresSaver (if POSTGRES_URI)")]
    KB[("SQLite knowledge base<br/>read-only; active copy LLM-registrar built,<br/>deterministic rebuild staged")]
    EXT["External APIs (live mode only)<br/>Gemini, flights, weather, research"]

    UI -- "fetch, SSE + ID token" --> AU
    AU --> S
    UI --> H
    UI <--> FB
    S --> IG
    IG -->|refused| CE
    IG --> MED
    MED -->|"pause: choose treatment"| TR
    MED -->|"budget stop, over budget, no options, error"| CE
    TR -->|"pause: choose flight + hotel"| LOG
    TR -->|"no PASS for the pair, no options, error"| CE
    LOG -->|"pause: approve logistics"| FIN
    LOG -->|"failed (R7a)"| CE
    FIN --> OG
    CE --> OG
    Graph <--> CP
    MED --> KB
    TR -.-> EXT
    MED -.-> EXT
    LOG -.-> EXT
```

Pauses are LangGraph `interrupt_before` on `travel_dept`, `logistics_dept` and `finalize`; the API turns
each pause, and each early stop the user can act on, into an `interrupt` event with option cards.

## Components and their evidence

Legend: **I** implemented · **T** tested offline · **B** tested in a browser (B3) · **O** owner-reported ·
**N** not implemented · **U** implemented but not verified.

| Component | What it does | Status |
|---|---|---|
| Fixed routing | Conditional edges in code (`route_after_*`); no LLM decides the next step. It is not an intent classifier. | I, T, B (to the logistics pause) |
| Medical step | LLM planner with structured output; deterministic budget validation before the call (W2-3); over-budget stop beyond a tolerance; E-4 catalogue match stamped by code | I, T |
| Travel step | LLM planner with tools; deterministic Strict A recovery check before the verifier; LLM verifier whose failure is never a pass | I, T |
| Logistics step | Runs only with a PASS for the selected pair; a failed or empty result is not offered for approval (R7a/OD-3, under owner review) | I, T |
| Finalize | E-2 budget tool (unknown never zero, currencies kept apart, tri-state within-budget); finalizes only with a PASS for exactly the selected flight and hotel | I, T |
| HITL | Three approvals; structured `select` / `redo` choices validated against the paused step; free text holds (R3); redo of an unknown session rejected (S1) | I, T, B (two approvals) |
| Retries | ≤3 attempts per operation, transient failures only, counted in checkpointed state (OD-4, under owner review) | I, T |
| Wave-0 retry ledger | PostgreSQL ledger: migration (1C) written and tested on a disposable database, awaiting SQL review; service (1D) and integration (1E) not built | 1C: T (disposable PostgreSQL); 1D/1E **N** |
| Knowledge base | Read-only SQLite keyword lookup (tool) and strict name matcher (catalogue). The active copy was rewritten by an LLM registrar (DATA-02); a deterministic seed-faithful rebuild is implemented and staged, not activated. Each result reports date and verification status (never upgraded) | I, T; see the KB baseline |
| Demo mode | `GOCARE_DEMO_MODE=on`: all four model call sites scripted, synthetic scenario, refused in production, fails closed | I, T, B |
| Demo disclosure | Service-mode banner from `/health`; synthetic amounts labelled; unknown never synthetic | I, T, B |
| Firebase | Email/password sign-in; Firestore profile and a session document per plan (greeting only: the conversation and the final plan are **not** saved, FE-01); ownership rules | I, T (emulator), B (sign-in), O (rules deployed, Playground) |
| Checkpoints | In-memory in development and demo; PostgreSQL when configured, required in production | I; PostgreSQL T on a disposable database 2026-11-18 (write, process restart, resume); not re-verified on the current code (tests skipped without a disposable database); concurrency and production **U** |
| Backend authentication / session ownership | Firebase ID token verified server-side; sessions keyed by (verified uid, session id), and another user's session is unknown (404); identity in the body can't override the token (403); one run per session. Design history: `docs/security/` | I, T (`test_auth_*`, `test_session_ownership.py`, `test_thread_isolation.py`); signed-in browser run not re-verified on the current code |
| Intent check | Deterministic, before any model call: refuses banned and unrecognised requests, and asks a clarifying question when no treatment is named | I, T |
| Policy layer (`policies/`) | The freshness, provenance, visa and other policy classes are unit-tested but **not called by the runtime graph** (AG-01). The exception is the budget gate (`policies/budget.py`, `policies/budget_gate.py`), which the medical step and the API use. | Budget gate: I, T. Other policy classes: T (unit only), runtime **N** |
| Live model quality, latency, cost | — | **U** (no live run has been authorised) |

## Deterministic code versus LLM

| Deterministic (unit-tested, fail closed) | LLM |
|---|---|
| Step order and routing; pause points | Proposing treatment options, flights/hotels, logistics |
| Budget validation, budget totals, currency handling | Writing descriptions and notes |
| Recovery check (dates, required days) | Estimating recovery days (labelled not clinically verified) |
| Catalogue match and provenance labels | Verifier judgement of the travel pair (a failure is never a pass) |
| Option-id validation, finalize guard, retry limits | |

## Not part of the architecture today
- Retrieval-augmented generation with embeddings or vector search: the runtime uses keyword retrieval.
- Autonomous agent hand-offs.
- Bookings or payments: GoWell MY only suggests.
- Multi-instance operation or a durable session registry: the session registry is in memory, in one process. PostgreSQL checkpoints can be configured, but their durability is not verified on the current code.
