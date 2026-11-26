# GoWell MY — technical overview

Status as of 2026-11-18 (branch `overhaul/2026-11`, base `045948d`, uncommitted). A final-year-project
system preparing for a Concept Demo on 30 Nov 2026. **Not production-ready**: see the gap register.
The code and repository still use the earlier name GoCare.

## 1. Problem and intended users
International patients (the demo scenario: Indonesia to Kuala Lumpur) who want a treatment in Malaysia
and need to plan the trip around it: which hospital and treatment, when to fly, where to stay, how long
to stay for recovery, what it may cost, and local logistics. The system suggests; it does not book, pay,
diagnose or give medical clearance. Every step needs the user's explicit approval.

## 2. Architecture and agent workflow
Next.js frontend, FastAPI backend with a single streaming endpoint (`POST /chat/stream`, Server-Sent
Events), and a LangGraph `StateGraph` with three departments in a fixed order: medical, travel,
logistics, then finalize. Each department contains one LLM planner (LangChain `create_agent` with
structured output and an allow-listed set of read-only tools); the order, routing and stop conditions are
code. Details and a diagram: `docs/architecture/architecture-overview.md`; the reasoning:
`docs/adr/ADR-001-agentic-workflow.md`.

## 3. Deterministic versus LLM responsibilities
LLMs propose options and write text. Deterministic code decides everything that must be right:
- **Budget** (E-2): totals never treat an unknown cost as zero; currencies are never summed or converted;
  `within_budget` is true, false or unknown. The medical step validates the profile budget first
  (W2-3): zero, negative, unreadable, non-finite or Boolean budgets and unsupported currencies stop the
  plan and ask for a fix; a budget in another currency than the cost stops it too.
- **Recovery dates** (S6-B1, "Strict A"): available days = return date − the user's explicit treatment
  date, compared with the planner's attested recovery days. Missing evidence is INCOMPLETE; no trip-length
  or default substitute.
- **Provenance** (E-4): whether a hospital or treatment name matches the seed knowledge base is decided by
  code, never by the model's own claim.
- **Finalize guard**: a plan is finalized only with a verifier PASS accepted for exactly the selected
  flight and hotel.

## 4. Human-in-the-loop design
LangGraph `interrupt_before` pauses before travel, logistics and finalize, with checkpoints per session.
The user answers with structured choices only (`select` an offered option id, or `redo` a step). Each
choice is validated against the step that is actually paused (R3): unknown ids, ids from another step,
duplicated ids and names as selectors are rejected and nothing changes. Free text while a step is paused
never approves or resumes anything. A changed flight or hotel is verified again before logistics.

## 5. Validation and failure handling
- The LLM verifier fails closed: an error, timeout, unusable output or unserialisable input is
  INCOMPLETE, never a pass (S6-B2, P01-S4).
- Retries: at most three attempts per operation (medical and logistics planning), only for transient
  failures, counted in checkpointed state so a crash and resume do not reset the count (OD-4, under owner
  review). The PostgreSQL-backed Wave-0 ledger is in progress: its migration is written and tested on a
  disposable database and awaits SQL review; it is not used at runtime.
- A failed or empty logistics step is not offered for approval (R7a/OD-3, under owner review).
- The `policies/` modules (freshness, provenance, visa and others) are unit-tested but **not called by
  the runtime graph**; the guarantees above come from the code paths named, not from that layer.
- Early stops produce an honest proposal status: DRAFT (needs input), NEEDS_REVIEW, FAILED or BLOCKED.

## 6. Knowledge-base lookup
A small SQLite knowledge base (8 hospitals, 5 treatments, 7 doctors, 5 visa rules, 8 accommodations,
airports). The active database was built by an LLM registrar from the seed files, which rewrote fields
and added model-written freshness claims (DATA-02). A deterministic, seed-faithful rebuild
(`ai_service/kb_rebuild.py`) is implemented and staged but **not yet activated**; it keeps the seed
records exactly, real source URLs, and dates only where the seed states one. Two deterministic lookups: the agent tool `medical_knowledge_base` (every query
word must occur in the record; up to three results) and the strict catalogue matcher used for provenance
labels. There are no embeddings or vector search; this is keyword lookup, not RAG. Baseline on a 30-case
dataset: tool top-1 20/21, abstention 6/6; matcher top-1 16/19, abstention 6/6. Record dates: the tool
returns the date stored with each record as `_last_updated` with `_date_status: recorded_unverified` and a
note that it is a seed record date, not a verification date; a missing date, and the database load time
stored for airports and metadata, are `unknown`. Until 2026-11-18 it returned the lookup time instead
(GAP-KB-1, accepted and closed). The active database's dates are not traceable to a source (GAP-KB-3;
resolved in the staged rebuild). Each result also carries `_verification_status`
(verified / recorded_unverified / unknown / synthetic, read as stored and never upgraded), which code
also stamps on each medical option's catalogue match and which reaches the final plan (DATA-06).

## 7. Evaluation methodology
`docs/evaluation/evaluation-registry-v1.md`: 26 cases in seven categories (24 before 2026-11-18; an earlier
version of this page said 25 in error), each citing existing tests,
with execution modes kept separate (deterministic, mocked, scripted, live model). A consistency test checks
that every cited test exists. Results on 2026-11-18 after Phase 0: backend `python -m pytest -q` (no
`PYTHONPATH`, offline) 1,786 passed, 15 skipped (the PostgreSQL opt-in tests), 0 failed; with a
disposable local PostgreSQL (`GOCARE_TEST_POSTGRES_URI`) 1,801 passed, 0 skipped, 0 failed. Frontend
281/281, TypeScript clean and build passing were last run on 2026-11-17/18 (no frontend file changed in
Phase 0).
Performance and cost are **blocked**: no live-model run has been made.

## 8. Security boundaries
- Firestore rules: a user can read and write only their own documents under the pinned app id (emulator
  tests 11/11; deployed and checked in the Rules Playground by the owner).
- Agents get only allow-listed tools; no database write tool.
- Demo mode is refused in production; `/health` exposes no secrets.
- Tests are isolated from the developer database.
- **Not in place:** backend authentication and session ownership. The backend trusts the client's
  `user_id` and profile and uses the client's session id as the checkpoint key (GAP-AUTH; design in
  `docs/security/backend-auth-session-ownership-design.md`; implementation plan, not implemented,
  in `docs/security/sec-01-implementation-plan.md`).
- The frontend does not save the conversation or the final plan to Firestore; session documents hold the
  greeting only (FE-01).

## 9. Current limitations
No live-model evaluation; in-memory checkpoints in development and demo (PostgreSQL validated only on a
disposable database); no backend authentication; no per-session lock; plans not saved in Firestore; a
small knowledge base whose active copy is registrar-written (rebuild staged); no currency conversion; browser tests stop at the
logistics pause; logs not redacted. Full list: `docs/gap-register.md`.

## 10. Next engineering priorities
1. Backend authentication and session ownership (A-1 to A-6), with PostgreSQL ownership records and
   per-session locking.
2. PostgreSQL persistence: restarts validated on a disposable database (2026-11-18); concurrency,
   multi-worker and production still to validate; Wave-0 1C SQL review, then 1D.
3. E-1 live smoke test, then live-model cases in the registry (quality, latency, cost) reported apart
   from offline results.
4. Activate the deterministic knowledge base (DATA-02, two owner decisions), then synonym coverage
   (GAP-KB-2) measured on the lookup dataset.
5. Log redaction and retention.
