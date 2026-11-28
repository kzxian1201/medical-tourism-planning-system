# Gap register

> **Historical register (last updated 2026-11-21).** For Portfolio v1.0, the current gaps and readiness decisions are in [`assessment/09_GAP_REGISTER_AND_READINESS.md`](assessment/09_GAP_REGISTER_AND_READINESS.md) (2026-11-28). This page is kept as it was written. These rows have since changed:
> - **GAP-AUTH:** backend authentication and session ownership are now implemented and tested offline. See `assessment/06_SECURITY_PRIVACY_PERSISTENCE.md` §1.
> - **CONC-01:** a per-session run lock is now in place for a single process.
> - **GAP-PG:** PostgreSQL durability is not re-verified on the current code. It continues as G-P1-12.

Single register of known gaps, reconciled 2026-11-17, updated 2026-11-18 (owner decisions and Phase 0) and 2026-11-21 (GAP-DEL-1, OD-R7) (branch `overhaul/2026-11`, base `045948d`,
uncommitted). Severity: **P0** blocks any real-user deployment; **P1** must be fixed before a pilot;
**P2** a quality or evidence gap; **P3** minor. Owner: who decides; "Dev" means the developer once
authorised. Nothing in this repository is production-ready.

## Production readiness gaps

| ID | Description | Severity | Evidence | Impact | Owner | Status | Planned | Acceptance criteria |
|---|---|---|---|---|---|---|---|---|
| GAP-AUTH | No backend authentication or session ownership: `/chat/stream` takes no token, trusts the client's `user_id` and profile, and uses the client's `session_id` as the LangGraph thread | P0 | `docs/security/backend-auth-session-ownership-design.md` §1; registry SEC-04; audit SEC-01/SEC-02 | Anyone with a session id can read, resume, change or finalize that plan | Owner | **PLAN — not implemented** (`docs/security/sec-01-implementation-plan.md`, 2026-11-18) | After owner authorisation | Plan §3 A-1 to A-6 implemented; A-6 tests pass |
| GAP-PG | PostgreSQL persistence and concurrency: in-memory checkpoints in development and demo; no per-session lock | P0 | `graph/server.py`; `wave0-phase0-status-2026-11-18.md` | Plans lost on restart (in-memory); concurrent requests can interleave | Owner | **Partly validated 2026-11-18**: checkpoint write, process restart and resume pass on a disposable PostgreSQL 18 (13 tests); concurrency, multi-worker and production not validated | Dec 2026 | Concurrent-request tests (A-5/A-6) pass against PostgreSQL; production configuration validated |
| GAP-LIVE | No live-model evaluation (E-1 prepared, never run); all quality evidence is deterministic, mocked or scripted | P1 | Registry PERF-01; acceptance register row E-1 (prepared, owner-deferred) | Real model behaviour, latency and cost unknown | Owner | Deferred | Dec 2026 | E-1 run with owner authorisation; registry live-model cases measured separately |
| GAP-OBS | Logs contain user text and session ids; no redaction or retention policy | P1 | `log/` (1,063 files at 2026-11-17) | Privacy exposure in logs | Owner | Not started | Dec 2026 | Redaction of user text and ids; retention limit |
| GAP-DEL-1 | Account deletion does not invoke backend checkpoint cleanup: `deleteAccount` deletes Firestore data and the Firebase user only; LangGraph checkpoints (in memory until restart, in PostgreSQL indefinitely) remain; no retention policy | P1 (proposed) | `frontend/contexts/SessionContext.tsx:578-602`; full analysis (7 sub-concerns) in `docs/execution/2026-11-22/security-assessment/SECURITY_DATA_LIFECYCLE_GAP_REGISTER.md` | A deleted user's plan state stays stored and, without GAP-AUTH, reachable by session id | Owner | **Open: documented, not implemented** (OD-R7, 2026-11-21); no deletion implementation authorised | After GAP-AUTH and a retention-policy decision | Per the linked register: threads deleted or unreachable after account deletion; owner-approved retention policy; idempotent, retried cleanup |

## Functional and evidence gaps

| ID | Description | Severity | Evidence | Impact | Owner | Status | Planned | Acceptance criteria |
|---|---|---|---|---|---|---|---|---|
| GAP-KB-1 | The `medical_knowledge_base` tool returned the lookup time as each record's `_last_updated` and `provenance.timestamp` | P1 | `gap-kb-1-gap-test-1-defect-closure.md`; KB lookup 29/29 | — | Owner | **ACCEPTED — CLOSED 2026-11-18** | — | Met |
| GAP-KB-3 | Stored record dates are not traceable to a source (registrar-written); the visa row contradicted its seed file | P2 | `data-02-deterministic-kb-rebuild.md` | Dates cannot be relied on | Owner | **Resolved in the staged deterministic rebuild** (dates only from the seed; visa follows the seed); the active database is unchanged until activation is decided | 2026-11 (activation decision) | Rebuilt database activated; fidelity tests pass |
| DATA-02 | The active knowledge base is the LLM registrar's rewrite of the seed files (dropped `source_url` and `medical_professionalism`, renamed fields, model freshness claims) | P1 | Audit 2026-11-18; `data-02-deterministic-kb-rebuild.md` | Planners read invented claims; provenance broken | Owner | **Deterministic rebuild implemented and staged; not activated** (two owner decisions: GAP-KB-1 test assumption, E-2 seed fields) | 2026-11 | Activated with full suite green and no unexplained evaluation regression |
| DATA-05 | Named doctors, ratings, reviews, prices and accommodation claims have no source | P2 | `data-02-deterministic-kb-rebuild.md` §2.4 | Unverifiable real-world claims | Owner | Classified in the rebuilt data (`unknown`, `claims.unsupported_fields`); still shown by the planner | Post-demo | Sourced, or labelled/omitted in the UI |
| DATA-06 | Verification status did not reach the plan | P3 | `data-02-deterministic-kb-rebuild.md` §5 | — | Owner | **Implemented** (tool, `catalogue_match`); planner free text and the model's own `provenance` not checked | — | Status in the final plan (tests pass) |
| FE-01 | The frontend never writes the conversation or the final plan to Firestore (`handleAgentResponse` has no caller); history holds greetings only | P1 | Audit 2026-11-18 (`frontend/contexts/SessionContext.tsx`) | Plans lost on reload; history empty | Owner | Open (source-of-truth decision) | — | Reload and history tests |
| CONC-01 | No per-session serialisation; the frontend allows overlapping requests | P1 | Audit 2026-11-18 (`main.py`, `useMedicalAgent.ts`) | Double-applied or lost choices | Owner | Open (SEC-01 plan A-5; Wave-0 1D BUSY) | — | Concurrent-request tests |
| AG-01 | The `policies/` layer (freshness, provenance, visa) is not called by the runtime graph; ADR-001 states it enforces them | P1 | Audit 2026-11-18 | No runtime protection; documentation overstated | Owner | Open (wire or retire; ADR-001 not rewritten) | — | Graph test or amended ADR |
| GAP-KB-2 | Lookup misses synonyms and spelling variants ("Total Knee Arthroplasty"; the catalogue also misses "Sunway Medical Center", "Prince Court Hospital") | P2 | KB baseline KB-27/28/30 | Correct options labelled "reported", not matched | Owner | Open | Post-demo | Measured improvement on the KB dataset without new false matches |
| GAP-TEST-1 | `test_pytest_collection_config.py` failed under plain `python -m pytest` (throwaway trees could not import `ai_service`) | P2 | `gap-kb-1-gap-test-1-defect-closure.md` | — | Owner | **ACCEPTED — CLOSED 2026-11-18** | — | Met (plain command 0 failed) |
| GAP-SESS-1 | Orphan sessions: the app auto-starts a session after login and again on a full reload before the first write is acknowledged | P2 | `b3-playwright-browser-e2e.md` | Empty sessions in history | Owner | Open | Post-demo | One session per login; B3-style test |
| GAP-B3-1 | Browser tests stop at the logistics pause; the finalized plan, reload and backend restart are not covered in a browser | P2 | `b3-playwright-browser-e2e.md` | Final page only verified offline (E-5A) | Owner | Open | Post-demo | B3 extended and accepted |
| GAP-VP-1 | `verification_passed` is a pre-existing, unresolved field | P3 | E-5 record, limitation 4 | Possible misleading field | Owner | Deferred | Post-demo | Field removed or defined |
| GAP-RR-1 | Run-report filenames (`HHMMSS-<thread>`) can collide within one second | P3 | `b3-playwright-browser-e2e.md` | A report can be overwritten | Owner | Open | Post-demo | Unique names |
| GAP-HOTEL-1 | Hotel nightly cost display (deferred from E-2) | P3 | `e2-budget-lite.md` | Display detail | Owner | Deferred | Post-demo | — |
| GAP-M1 | Knowledge-base connection lifecycle in E-2 `_treatment_seed` (M-1) | P3 | `e5b-b1-demo-disclosure.md` | Resource hygiene | Owner | Deferred | Post-demo | — |
| GAP-FX | No exchange rates: a budget in another currency than the cost stops the plan (W2-3, owner decision) | P3 | `w2-3-budget-validation.md` | Non-USD budgets must be re-entered | Owner | Accepted limitation | Frankfurter or similar, post-demo | Reviewed rate source with provenance |
| GAP-FIT | Need-fit scoring of medical options not implemented | P3 | — | Options are not ranked by fit | Owner | Not started | Post-demo | — |
| GAP-PROVIDERS | Kiwi and Ignav flight providers not integrated | P3 | — | Flight data limited | Owner | Not started | Post-demo | — |
| GAP-APPCHECK | Firebase App Check and Storage not enabled (photo upload disabled in the demo) | P3 | `b2-firebase-ownership-rules.md` | Abuse protection, uploads | Owner | Deferred | Post-demo | — |

## Pending owner reviews (not gaps in behaviour)
R7a/OD-3 and OD-4 (REVIEW; evidence records 2026-11-18), Wave-0 1C SQL review, DATA-02 activation, E-5C scope:
see `docs/progress/acceptance-register.md`.
