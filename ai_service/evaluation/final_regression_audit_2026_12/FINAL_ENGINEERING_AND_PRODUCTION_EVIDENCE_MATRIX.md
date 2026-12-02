# GoWell MY — Final Engineering and Production Evidence Matrix (2026-12-02)

Baseline: `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree. No test was re-run for this document. Figures
come from `FINAL_REGRESSION_RECONCILIATION_AUDIT.md` (same folder) and the packages it cites.

Evidence levels are kept separate. One level never stands in for another:
- **IMPL**: code exists;
- **UNIT**: unit-tested;
- **INT**: integration-tested through the real FastAPI app and LangGraph graph, with scripted models;
- **E2E**: real browser against the real local stack;
- **LIVE**: run against an external service;
- **PROD**: operated in production. This level is never reached.

## 1. Matrix

| # | Area | Capability | Implementation | Evidence | Status | Limitation | Production implication | Next required action |
|---|---|---|---|---|---|---|---|---|
| 1 | Backend architecture | Typed API around a staged planning workflow | Python 3.11 FastAPI (`ai_service/main.py`); Pydantic contract exported to JSON Schema, then TypeScript (`scripts/gen_frontend_types.py --check`) | backend 3158/0/16 (INT); contract check in CI (historical run on `02c6f3e`) | Implemented (INT) | Single process; CI not run on the current tree | Fine for a demo; needs a CI run on the commit that ships | Run CI after the owner commits |
| 2 | Frontend architecture | Signed-in planning workspace | Next.js 15 pages router, React 19, TypeScript, Tailwind | FE unit 340/340, `tsc` / lint / build exit 0 (2026-12-02) (UNIT); signed-out browser 12/12 (2026-12-01) (E2E) | Implemented; signed-in path Not Validated | 4 signed-in E2E tests never run | A real user journey in a browser is unproven | Owner: synthetic account, run the 4 tests |
| 3 | Agent orchestration | Code-orchestrated stages with LLM planners inside | LangGraph `StateGraph`: input_guard → medical → travel → logistics → finalize, `close_early`; LangChain `create_agent` with `ProviderStrategy` and a tool-call limit of 6 | journey tests `test_ws_f_e2e_acceptance.py`; final_eval_v1 SYS/AG scenarios (INT); live L-A 2026-12-01: 3 PASS / 6 FAIL / 3 UNCERTAIN (LIVE, failed) | Implemented (INT); Not Validated live | No live journey has completed; "structured output + tools" combination not established for any listed Gemini model | Live behaviour is unknown | Owner: Gate 0 smoke (≤ 10 calls) |
| 4 | RAG and retrieval | Return relevant KB records for planner queries | `medical_knowledge_base_tool` over SQLite; top 3; category filter; IC-1 filter; PARTIAL on no full match | RKB-PQ held-out nDCG@3 bm25 0.943 vs keyword 0.668 (offline); lookup cases 21/21; focused RAG/KB 305/0 (UNIT/INT) | Implemented (offline-evaluated) | AI-authored queries; dense/hybrid not runtime-ready; retrieval ≠ answer accuracy | Ranked candidates reach the planner; safety relies on IC-1/IC-2 | None for the demo |
| 5 | BM25 runtime configuration | Selectable strategy with transparent default | `kb_retrieval.DEFAULT_STRATEGY = BM25`; `GOWELL_KB_RETRIEVAL` override; failures reported under the configured strategy | `test_bm25_runtime_default.py` 16 tests; BM25 focused 46/0 (UNIT/INT) | Implemented | Invalid values are only logged; trace shows the substituted default (P2) | Misconfiguration could go unnoticed | — |
| 6 | KB ingestion and provenance | Source-traceable knowledge | `rag_setup.py` (LLM curator lane); deterministic `kb_rebuild.py` staged, not active; provenance fields present but `source_url = internal://seed_file` | `FINAL_DATA_PROVENANCE_MATRIX.md`; integrity checker 0/416 fields evidenced | Partially Implemented | No record has a recorded source or permission; KPJ record retrievable; doctor names of unknown origin | **Blocks any pilot** | Owner: data decision (provenance matrix §4) |
| 7 | User intent and constraints | Never silently replace treatment, city or accessibility needs | IC-1 `treatment_identity.py`; IC-2 `intent_sovereignty.py` (clinic city NEEDS_INPUT, hotel accessibility INCOMPLETE/REVISE); AG-11 `clinical_boundary.py` | IC-1/IC-2 65/0; AG-11 51 tests (2026-12-01) (UNIT/INT) | Implemented (INT) | Same-city provider substitution not deterministically blocked; place table is small and reviewed | Residual risk of a different hospital in the same city | — (disclosed) |
| 8 | HITL and approval | User confirms each stage; only structured choices accepted | `interrupt_before` travel / logistics / finalize; reply validated against the paused step; over-budget review; verifier bound to the exact pair | INT suites (pauses, free-text rejection, wrong-step ids, over-budget) | Implemented (INT) | Not exercised in a signed-in browser | — | Covered by item 2 |
| 9 | Authentication and authorization | Only the token owner can use a session | Firebase ID-token verification at router level (`current_identity`); body `user_id` replaced; session ownership | auth suites 107/0 (2026-12-02) (INT); `/sessions` 401 smoke; Firestore rules confined to the user's uid | Implemented (INT); Not Validated E2E | No signed-in browser run; rules not re-verified on the current code; no admin roles | Unverified in a real browser | Item 2 |
| 10 | Session persistence | Durable sessions and checkpoints | Memory checkpointer and registry only; Postgres start refused by design (P1-N1) | 15 Postgres tests skipped (need a throwaway DB) | Not Implemented (durable) | Restart loses sessions; no multi-worker; finished plans not saved | **Blocks a pilot** | Design + implement durable registry (future) |
| 11 | API reliability | Bounded external calls | Per-call timeouts (90 s, verifier 60 s); retry budget 3 per operation (checkpointed); call cap; pre-dispatch cost guard | retry/cost-guard tests (UNIT/INT); live 503 rate 7.8% observed (LIVE, 2026-12-01) | Implemented (INT) | No inbound rate limiting; no circuit breaker | Abuse and cost exposure | Pilot item |
| 12 | Error handling and recovery | Fail closed with a status | `close_early` statuses (draft / needs review / failed / blocked); verifier error = incomplete; no plan on missing evidence | failure-injection 6/6 (final_eval_v1) (INT) | Implemented (INT) | Recovery after process restart impossible (item 10) | — | — |
| 13 | Evaluation methodology | Evidence-classed, reproducible evaluation | Frozen datasets with hashes, offline benchmarks, a bounded live harness, deterministic tests | evaluation packages under `ai_service/evaluation/` | Implemented (offline) | All labels developer- or AI-authored; no independent review; no comparison with general assistants; no paid-tier cost or latency for planning | Claims limited to offline behaviour | Independent label review (pilot) |
| 14 | Logging and evidence trace | Explain each decision | `decision_trace.py`; run reports in `log/runs/` (on by default outside production); KB trace with configured and effective strategy | trace tests (UNIT) | Implemented | Trace not in the UI; logs not redacted; no central log store | Privacy and observability gaps | Pilot item |
| 15 | Privacy and secrets | No secret or personal data leaks | `.env` git-ignored; isolated test key (`GOWELL_TEST_GOOGLE_API_KEY`, no fallback); `PYTHON_DOTENV_DISABLED` in demo and E2E; network allow-list in E2E | credential-isolation tests (UNIT) | Partially Implemented | Logs not redacted; consent not recorded; account deletion leaves photo and backend data; privacy and terms pages unreviewed; KB doctor names | **Blocks a pilot** | Legal and privacy review (external) |
| 16 | Data rights and governance | Only permitted data used | Rights screening and exclusion records; provenance matrix | `FINAL_DATA_PROVENANCE_MATRIX.md` | Partially Implemented (process); Not Implemented (runtime filter) | No runtime rights filter; INC-01 primary record missing; MIT `LICENSE` names a third party (OD-13) | **Blocks a pilot** | Owner decisions R-1..R-3, R-7 |
| 17 | Deployment and scalability | Run as a service | None: local uvicorn and `next dev` / build only | — | Not Implemented | No deployment pipeline, container, multi-instance or production start | Not deployable | Out of scope now |
| 18 | Monitoring and operations | Detect and respond to failures | None beyond local logs | — | Not Implemented | No metrics, alerting, rollback or incident process | Not operable | Out of scope now |

## 2. Production maturity

| Level | Verdict | Basis |
|---|---|---|
| **A. Engineering / portfolio demonstration** | **Defensible now** | 3158/0/16 backend, 340/340 frontend; demo mode and replay; disclosed limits (`FINAL_DEMO_READINESS_AND_RUNBOOK.md`) |
| B. Controlled pilot | Not ready | Needs items 6, 10, 15 and 16 plus a completed live journey (3), the signed-in E2E run (2) and independent label review (13) |
| C. Production | Not ready | Everything in B plus items 17 and 18, a production start mode, and medical and legal governance |

## 3. Gaps by priority

The intended use is a portfolio demonstration.

| Priority | Gap | Needs |
|---|---|---|
| **P0** | None for the portfolio demonstration (demo mode calls no tool and uses synthetic data only) | — |
| P1-1 | Real-named KB records without provenance or permission; KPJ record retrievable; doctor names (items 6, 16) | Owner data decision, possibly provider agreements |
| P1-2 | No completed live planning journey; model compatibility not established (item 3) | Owner authorisation (Gate 0) |
| P1-3 | Durable sessions and multi-worker support (item 10) | Implementation (future cycle) |
| P1-4 | Privacy: redaction, consent, deletion, legal review (item 15) | External legal review |
| P1-5 | Signed-in browser E2E (items 2, 9) | Owner account action |
| P1-6 | Independent review of evaluation labels (item 13) | Independent reviewer |
| P2 | Inbound rate limiting; trace in the UI; invalid-strategy trace detail; airport and image licences; same-city provider substitution; dense/hybrid encoder; deployment and monitoring (17, 18) | Future hardening |
