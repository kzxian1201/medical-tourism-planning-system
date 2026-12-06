# GoWell MY — technical overview

> **Current behaviour (checked against the code on 7 December 2026):** two points below describe an earlier state.
> - **Retrieval:** the knowledge-base lookup now ranks with BM25 by default (`GOWELL_KB_RETRIEVAL`; `keyword` is an option and the rollback). There are still no embeddings in the runtime.
> - **Sessions:** with `POSTGRES_URI` set, sessions and checkpoints are stored together in PostgreSQL through a durable session registry. This is tested only on a local throwaway database. With it empty, both stay in memory and are lost on restart.
> See the README, sections 3 and 5.

**Status:** Portfolio v1.0, 28 November 2026 (`main` = `02c6f3e`). The project is not production-ready. The readiness decisions are in `docs/assessment/09_GAP_REGISTER_AND_READINESS.md`.

**Names:** the internal name GoCare remains in environment variables, the demo scenario id and some log text.

**Earlier versions:** the version of this page dated 18 Nov 2026 is in the git history. It predates backend authentication, the deterministic intent check and the per-session run lock.

## 1. Problem and intended users

**Users:** people planning healthcare-related travel with Malaysia as the destination. There are two primary groups, plus family members or caregivers who help organise a trip:
- Malaysians travelling between states for a healthcare service;
- international travellers coming to Malaysia (the demo scenario is Jakarta to Kuala Lumpur).

The user chooses the healthcare service or procedure category. The system does not recommend one. Product positioning: `docs/product/product-positioning.md`.

**What they need to plan:**
- which facility, for the service they chose;
- when to travel;
- where to stay;
- how long to stay for recovery;
- what the trip may cost;
- local logistics.

The system suggests options, and every step needs the user's explicit approval. It does not book, pay, diagnose or give medical clearance.

## 2. Architecture and agent workflow

**Frontend:** a Next.js app (pages router) with Firebase Authentication and Firestore.

**Backend:** FastAPI, with two authenticated routes and one public route:
- `POST /sessions`;
- `POST /chat/stream`, which streams Server-Sent Events;
- `GET /health` (public).

**Workflow:** a LangGraph `StateGraph` with a fixed order:
1. input guard;
2. medical;
3. travel;
4. logistics;
5. finalize.

Each department contains one LLM planner: LangChain `create_agent` with structured output and an allow-listed set of read-only tools. The order, routing and stop conditions are code.

Further reading:
- `docs/architecture/architecture-overview.md` has the component diagram.
- `docs/assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md` traces each requirement to code and tests.
- `docs/adr/ADR-001-agentic-workflow.md` gives the reasoning.

## 3. Deterministic versus LLM responsibilities

LLMs propose options and write text. Deterministic code decides everything that must be right.

**Intent check.** Before any model call, banned requests and unrecognised requests are refused. When neither the message nor the profile names a treatment, the user is asked a clarifying question.

**Budget.**
- Each medical option is checked against the profile budget with a 20% tolerance.
- Zero, negative, unreadable or non-finite budgets stop the plan and ask for a fix.
- A budget in a different currency from the cost stops the plan too. There is no conversion.
- Totals never treat an unknown cost as zero, and `within_budget` is true, false or unknown.

**Recovery.** The check uses the user's explicit treatment and return dates and a reviewed recovery-evidence record for the selected treatment. Missing evidence gives INCOMPLETE. The planner's own estimate is never used to pass the check.

**Provenance.** Whether a hospital or treatment matches the knowledge base is decided by code, never by the model's own claim. Verification statuses are read as stored and never upgraded.

**Finalize guard.** A plan is finalized only when the verifier has accepted a PASS for exactly the selected flight and hotel.

## 4. Human-in-the-loop design

**Pauses.** LangGraph `interrupt_before` pauses the run before travel, logistics and finalize. Each session has its own checkpoints.

**Structured choices.** The user answers with `select` (an offered option id) or `redo` (repeat the step). Each choice is checked against the step that is actually paused. These are rejected, and nothing changes:
- unknown ids;
- ids from another step;
- duplicated ids;
- names used instead of ids.

**Free text.** Free text sent while a step is paused never approves or resumes anything.

**Re-verification.** If the user changes the flight or hotel, the new pair is verified again before logistics runs.

## 5. Identity and session ownership

**Token verification.** The backend verifies the Firebase ID token on every request to the planning routes. It accepts a single `Authorization: Bearer` header and returns 401 or 503 with fixed messages. There is no setting that turns authentication off, and the emulator and credential variables are refused at start-up.

**Session ownership.** Sessions are registered under (verified uid, session id). Another user's session id is treated as unknown and returns 404.

**Identity in the body.** A `user_id` in the request body that differs from the verified uid returns 403. Identity fields are rewritten from the token.

**One run at a time.** Each session handles one run at a time.

Evidence: `docs/assessment/06_SECURITY_PRIVACY_PERSISTENCE.md` §1.

## 6. Validation and failure handling

- **Verifier.** The LLM verifier fails closed. An error, a timeout, unusable output or input that can't be serialised counts as INCOMPLETE, never as a pass.
- **Retries.** At most three attempts per operation, for transient failures only. The count is kept in checkpointed state.
- **Logistics.** A failed or empty logistics step is not offered for approval.
- **Early stops.** An early stop produces an honest proposal status: DRAFT, NEEDS_REVIEW, FAILED or BLOCKED.
- **Policy modules.** Some modules in `policies/` have no runtime consumer, for example the non-strict `policies/recovery.py`. The guarantees above come from the code paths named, not from that layer.

## 7. Knowledge-base retrieval

**The store.** A small SQLite knowledge base built from seed files: 8 hospitals, 5 treatments, 7 doctors, 5 visa rules, 8 accommodations, plus airports. The Active copy is git-ignored and was rewritten by an LLM registrar. A deterministic, seed-faithful rebuild (`ai_service/kb_rebuild.py`) is implemented and staged, but **not activated**.

**The lookups:**
- `medical_knowledge_base`: the agent tool. It uses keywords, a reviewed alias table and a deterministic tie-break, and returns up to three results.
- A strict catalogue matcher, used for provenance labels.

There are no embeddings in the runtime, so this is keyword retrieval, not semantic RAG.

**Results** (offline):
- `docs/assessment/05B_RAG_METRICS_EVALUATION.md`: retrieval metrics on a developer-written dataset.
- `docs/assessment/05A_RAG_METHOD_EVALUATION.md`: a method comparison on a synthetic corpus, with no overall winner.

## 8. Evaluation methodology

**Execution modes.** Results are kept separate by mode and never pooled into one score:
- deterministic;
- mocked;
- scripted (demo-mode agents);
- live model.

`docs/evaluation/evaluation-registry-v1.md` describes the modes. The current results are indexed in `docs/assessment/TEST_RESULT_INDEX.md`.

**Portfolio v1.0:**
- **CI.** GitHub Actions run `46143506716` on `02c6f3e`: the backend and frontend jobs succeeded.
- **Backend.** Locally, on a clean, Linux-equivalent export of the commit, as a projection of CI rather than the count reported by Actions: 2,908 passed, 0 failed, 25 skipped. The skips cover PostgreSQL, the Active Knowledge Base, the live model and a Windows-only test.
- **Frontend.** 340 passed. Strict TypeScript has 0 errors.
- **Agent behaviour.** Offline only, with scripted agents (`docs/assessment/04_AGENT_EVALUATION.md`).
- **Live model.** Quality, latency and cost have **not** been measured.

## 9. Security and privacy boundaries

- **Firestore.** The rules limit each user to their own documents. They were last verified with the emulator before the current tree.
- **Agent tools.** Agents get only allow-listed tools, and there is no database write tool.
- **Demo mode** is refused in production.
- **`/health`** exposes no secrets or configuration values.
- **Tests** are isolated from any developer database.
- **Not in place:**
  - recorded, health-specific consent;
  - legal review of the privacy and terms pages;
  - deletion of the profile photo and backend data on account deletion;
  - log redaction;
  - prompt-level guidance on untrusted content.

## 10. Current limitations

The main limitations:
- **Budgets:** no MYR budgets.
- **Data:** no verified real provider data, and an empty recovery-evidence registry.
- **Saving:** finished plans aren't saved.
- **Sessions:** in memory in one process. A reachable `POSTGRES_URI` makes start-up fail, because `create_session_registry` rejects non-memory checkpointers. Production requires PostgreSQL, so a production start currently fails.
- **Not verified:** the live model and the signed-in browser journey.

Full register: `docs/assessment/09_GAP_REGISTER_AND_READINESS.md`.
