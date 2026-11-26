# Acceptance register (branch `overhaul/2026-11`)

Single overview of owner decisions, reconciled 2026-11-17, updated 2026-11-18 (owner decisions of
18 Nov and Phase 0). Each row points to the detailed record.
Implementation, tests and owner acceptance are separate facts: passing tests are not acceptance, and
nothing here is accepted on the owner's behalf. "Accepted in conversation" means the owner's explicit
decision was given in a working session; the record cited was written afterwards from that decision.

Base for all rows: `045948d`, not committed (owner decision D-6: no commits before the 30 Nov demo).
Nothing on this branch is production-ready.

| Stage | Implemented | Tests | Owner decision | Record | Status |
|---|---|---|---|---|---|
| P0-1, S1–S5, S6-B0 (with R1) | Yes | Yes | Accepted; restated in the S6-B1 record ("All S1–S5, P01 and S6-B0 (with R1) acceptance decisions stand") | Referenced in `s6-b1-medical-recovery.md`; original records not all in the repository | ACCEPTED (by reference) |
| R3 HITL input validation | Yes (commit `389ec69`) | Yes | Accepted | Referenced in `w2-master-execution-2026-11-14-v3.md` | ACCEPTED (by reference) |
| S6-B1 medical recovery check | Yes | Yes | Accepted 2026-11-12 | `s6-b1-medical-recovery.md` | ACCEPTED |
| S6-B2-A verifier prompt | Yes | Yes | Accepted 2026-11-12 | `s6-b2a-verifier-prompt.md` | ACCEPTED |
| S6-B2-B/C verifier input | Yes | Yes | Accepted 2026-11-13 | `s6-b2-verifier-integration.md` | ACCEPTED |
| E-2 Budget Lite (E-2.0–2.4, F-1) | Yes | Yes | Accepted 2026-11-16 | `e2-budget-lite.md` | ACCEPTED |
| Stage 0 (DB-1, DB-2) | Yes | Yes | Accepted in conversation 2026-11-16 | `stage0-demo-blockers-db1-db2.md` | ACCEPTED |
| E-3 recovery disclosure | Yes | Yes | Accepted in conversation 2026-11-16 | `e3-recovery-disclosure.md` | ACCEPTED |
| E-4 catalogue provenance | Yes | Yes | Accepted (closed) in conversation 2026-11-16 | `e4-catalogue-provenance.md` | ACCEPTED |
| E-5.0 demo mode + E-5A offline workflow | Yes | Yes | Accepted in conversation 2026-11-16 | `e5-demo-mode-offline-workflow.md` | ACCEPTED |
| E-5B B1 demo disclosure (+ test database isolation) | Yes | Yes | Accepted 2026-11-17 | `e5b-b1-demo-disclosure.md` | ACCEPTED |
| E-5B B2 local (rules file, emulator tests, photo message) | Yes | Yes (emulator 11/11, negative control) | Accepted in conversation 2026-11-17 | `b2-firebase-ownership-rules.md` | ACCEPTED |
| E-5B B2 cloud (rules deployed, Rules Playground 4/4, live sign-in) | Owner console work | Owner-reported; artefacts not in the repository | Owner-approved (B2 Firebase) | `b2-firebase-ownership-rules.md` | ACCEPTED (evidence owner-reported) |
| E-5B B3 Playwright | Yes (`f860151a…`) | Owner-reported 8/8 in 27.44 s | Accepted, bounded to "up to the logistics pause" | `b3-playwright-browser-e2e.md` | ACCEPTED (bounded scope) |
| R7a logistics failure routing (+ OD-3) | Yes | Yes (8 + 21 offline, scripted agents) | Owner decision 18 Nov: REVIEW; review evidence written | `r7a-logistics-failure-routing.md`; `r7a-od3-review-2026-11-18.md` | UNDER OWNER REVIEW |
| W2 OD-4 retry budget | Yes | Yes (44 + 88 offline) | Owner decision 18 Nov: REVIEW; review evidence written | `w2-retry-budget-od4.md`; `od4-review-2026-11-18.md` | UNDER OWNER REVIEW |
| Wave-0 unified retry contract | Owner decision 18 Nov: NOW (bounded). 1A present; 1B present; **1C** migration written verbatim from §16 and tested on a disposable PostgreSQL database, awaiting owner SQL review; 1D not started (needs 1C approval); 1E and 1F blocked (OD-4 under review; Decision C needs an R3 amendment) | 1A 88 + 11; 1B 17 + 44; 1C 2 offline + 4 PostgreSQL | 1C SQL review pending | `w2-wave0-retry-architecture-contract.md`; `wave0-phase0-status-2026-11-18.md` | IN PROGRESS (1C awaiting SQL review); OD-4 stays the interim behaviour |
| W2-3 budget validation (invalid budget, currency mismatch) | Yes | Yes (52 backend + 5 frontend; strict xfails converted) | Accepted 2026-11-18, offline regression scope | `w2-3-budget-validation.md` | ACCEPTED — CLOSED (offline scope) |
| GAP-KB-1 knowledge-base record dates | Yes | Yes (26) | Accepted 2026-11-18 | `gap-kb-1-gap-test-1-defect-closure.md` | ACCEPTED — CLOSED |
| GAP-TEST-1 collection-config tests | Yes (test harness only) | Yes (9) | Accepted 2026-11-18 | `gap-kb-1-gap-test-1-defect-closure.md` | ACCEPTED — CLOSED |
| DATA-02 / GAP-KB-3 deterministic KB rebuild (+ DATA-05 classification) | Yes (`ai_service/kb_rebuild.py`); rebuilt database **staged, not activated** | Yes (18) | Owner decision 18 Nov: IMPLEMENT; activation needs two decisions (GAP-KB-1 test data assumption; E-2 seed fields) | `data-02-deterministic-kb-rebuild.md` | IMPLEMENTED, NOT ACTIVATED, not accepted |
| DATA-06 provenance status to the final plan | Yes (KB types only) | Yes (14, scripted agents) | Within the DATA-02 authorisation | `data-02-deterministic-kb-rebuild.md` §5 | IMPLEMENTED, not accepted |
| DB-01 PostgreSQL checkpoint validation | Tests only (no app change) | 9 existing opt-in tests + 2 new process-restart tests, all run on a disposable local PostgreSQL 18 | Part of Wave-0 NOW | `wave0-phase0-status-2026-11-18.md` | VALIDATED ON A DISPOSABLE DATABASE (not production) |
| SEC-01 backend authentication / session ownership | **No** | — | Owner decision 18 Nov: PLAN | `docs/security/sec-01-implementation-plan.md` | PLAN — NOT IMPLEMENTED |
| E-5C | — | — | Direction approved; scope not defined | None | SCOPE PENDING DEFINITION |
| E-1 live-model smoke test | Prepared, never run | — | Deferred | — | DEFERRED |
| E-2b | — | — | Excluded (owner decision D-9) | — | EXCLUDED |
| M-1 knowledge-base connection lifecycle (E-2 `_treatment_seed`) | — | — | Deferred to after the demo (2026-11-16) | Listed in `e5b-b1-demo-disclosure.md` | DEFERRED |

## Separately tracked production readiness gaps
Backend authentication and session ownership, PostgreSQL persistence and concurrency, live-model
evaluation and observability: see `docs/gap-register.md`. No row above implies production readiness.
