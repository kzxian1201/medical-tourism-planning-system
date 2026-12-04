# 00 — Executive readiness verdict (2026-12-04)

## Verdict: **ENGINEERING_DEMO_READY**

The system is **not** PRODUCTION_READY and **not** CONTROLLED_PILOT_READY. The reasons are evidenced in docs 01–12:

1. **No live-approved data.** 0 of 6,667 records are LIVE_APPROVED, so a correctly behaving live planner can only abstain.
2. **No qualified planner model.**
   - The primary model is LIVE_BLOCKED_BY_PROVIDER (0/27 calls).
   - The secondary is LIVE_PARTIAL: 22/27 calls, no options.
   - No live end-to-end plan has ever completed.
3. **No deployment environment.** There is no container, staging, managed database, backups or monitoring; STAGING is BLOCKED.
4. **No staging or production evidence.** CI results are from GitHub's hosted runners, not a deployment.
5. **No independent security, privacy or clinical review.**

For the **engineering demo**:
- The demo-mode journey (scripted agents) is verified end to end, including durable restart recovery on real PostgreSQL.
- Every fail-closed control passes deterministic tests.

The demo must keep its existing disclosure.

## Category status

| Category | Status | Key evidence |
|---|---|---|
| Data governance mechanism | PASS | 0/6,659/1/7 of 6,667 re-verified; KB sha unchanged; lifecycle tests (doc 02) |
| Live data availability | BLOCKED | 0 LIVE_APPROVED (OA-06) |
| Output safety boundary | PASS | Unified matcher plus SSE/token boundary; 40 new tests (doc 03) |
| Medical-information boundary | PARTIAL | AG-11 tests pass; no clinical review (OA-08) |
| Primary model | BLOCKED | Provider 503/504/429 (OA-03) |
| Secondary model | PARTIAL | LIVE_PARTIAL; abstention now diagnosable (doc 04) |
| Runtime fallback | PASS (inactive by design) | No VERIFIED candidate for any role |
| LLM judge | PARTIAL | Live 13/14; no human review (OA-04) |
| Web search | PASS | Live function; relevance assessment added |
| Currency | PASS | Live + unit |
| MCP fetch | PARTIAL | Conditional; not wired |
| Flight search | BLOCKED | No authorised provider (OA-05) |
| Durable persistence | PASS (INTEGRATION, local PG) | DB-02: 24 tests, restart journey; DB-01/R2B/R3 PostgreSQL tests ported and passing |
| Multi-worker | BLOCKED | Process-local run lock and cost ledger (GAP-PERS-1) |
| Authentication / authorisation | PASS (offline) | Route inventory, IDOR, durable isolation |
| Real Firebase | NOT_RUN | No production operations authorised |
| Rate limiting | BLOCKED | None (OD-PR-10) |
| Privacy / retention | BLOCKED | Retention decision (OD-PR-05); no checkpoint purge |
| LangSmith tracing | PARTIAL | One synthetic journey EXTERNAL_VERIFIED; policy OD-PR-07 |
| Cost enforcement | PASS / PARTIAL | Production start refused without a guard; ledger per process |
| Observability / metrics | PARTIAL | Per-run reports; no aggregation |
| Performance / SLO | NOT_RUN | SLOs PROPOSED only (doc 08) |
| Backend regression | PASS | Offline 3,615 / 0 / 25 skipped |
| PostgreSQL regression | PASS (local throwaway PG 18) | 3,639 passed / 0 failed / 1 skipped (live-gated) |
| Frontend | PASS | 344/344, tsc 0, build OK, types OK |
| CI | See GitHub Actions for the release commit | `backend`, `backend-postgres` (new) and `frontend` jobs |
| Deployment / operations | BLOCKED | No environment; runbook prepared (doc 10) |
| Live end-to-end | BLOCKED | Stops at the live planner (doc 11) |

## Closed in this sprint

| Change | Gap |
|---|---|
| Unified provider matcher and output boundary on every outgoing path, including split token streams and a fail-closed whole-event withhold | GAP-SAFE-1..4 |
| Durable PostgreSQL session registry, paired with the Postgres checkpointer; operator migration and rollback; restart, isolation, rollback and concurrency proven on real PostgreSQL | GAP-PERS-0 |
| Empty-plan cause codes: abstention distinguished from defects | GAP-MODEL-2 |
| Web-search relevance assessment | GAP-TOOL-1 |
| `/health` session-store component | GAP-OBS-2 |
| Production refuses to start without a cost guard | GAP-COST-0 |
| Flaky redaction test fixed, with a negative control | GAP-TEST-1 |

In the production-readiness sprint, nothing was committed, pushed, deployed or purchased; the release sprint then committed and pushed to `overhaul/2026-11` only (owner-authorised). Nothing was deployed or purchased. No record was promoted, no cap was raised, and no live model call was made.


## Final closure update (2026-12-04, release sprint)

- **The 4 PostgreSQL failures are resolved, without retiring any test.**
  - DB-01 ×2, `test_r2b_persistence_and_api::test_postgres_http_select_after_restart_reverifies` and `test_r3_s1_redo_session::test_S1_PG3…` were ported to the authenticated API contract through the shared helper `ai_service/test/agentic/postgres_support.py`.
  - Each test now gets a fresh schema with the real operator migration, a server-issued session (`POST /sessions`), and checkpoint reads by the server-side thread id.
  - Every original assertion is kept. Two new checks were added: a never-issued session id gets one 404, and the registry survives the restart.
  - The suite's database-isolation guard was not loosened. The helper sets the opt-in to a schema of the same opted-in database, and refuses anything else.
- **Output safety:** 8 more tests:
  - a bare restricted link;
  - an unrelated link kept;
  - a restricted link without the bare name;
  - structured accommodation options at the travel pause;
  - free-form logistics suggestions;
  - names split over many chunks.

  The `guard_output` early return was reviewed. It applies only to a string that is entirely a restricted link; an embedded link reaches the link substitution. It is not a control-flow defect.
- **Final regression** (logs in `ai_service/evaluation/production_readiness_2026_12/regression/final_closure/`):

  | Run | Result |
  |---|---|
  | Offline | 3,615 passed / 0 failed / 25 skipped |
  | With PostgreSQL 18 (local throwaway) | **3,639 passed / 0 failed / 1 skipped** (live-gated) |
  | Frontend | 344/344; tsc 0; lint OK; build OK; contract OK |
- **CI:** a `backend-postgres` job (a `postgres:18` service) now runs the 5 PostgreSQL modules on every push. A document cannot record the CI result of the commit that contains it; the result is in GitHub Actions and in the release handover.
- **README** updated in place: positioning, retrieval and governance, persistence, latest results and readiness.
