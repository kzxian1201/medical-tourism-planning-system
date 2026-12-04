# 12 — Owner actions and blockers (2026-12-04)

Only items that genuinely need the owner, an external party or infrastructure are listed. They are in dependency order.

## Owner actions (external or infrastructure)

| ID | Action | Unblocks | Priority |
|---|---|---|---|
| OA-01 | ~~Authorise the commit and CI run~~ **Done:** authorised and executed in the release sprint (push to `overhaul/2026-11` only) | — | Closed |
| OA-02 | Approve the SQL `ai_service/migrations/session_registry/0001_create_session_registry.sql` (and the rollback) | Durable deployment | P0 |
| OA-07 | ~~Retire or port the 4 stale Postgres tests~~ **Done:** ported by engineering, assertions kept; the `backend-postgres` CI job was added | — | Closed |
| OA-03 | Restore Gemini **test**-project capacity or quota (outside this sprint's authority), then re-run live A/B | Primary/secondary qualification, fallback | P0 |
| OA-09 | Choose hosting, managed PostgreSQL (backups, PITR), a staging environment and a monitoring stack | STAGING, ops, SLO measurement | P0 |
| OA-10 | Production Firebase project and its configuration | Production authentication | P0 |
| OA-05 | Choose an authorised flight provider; provide test-mode credentials and terms (no purchase was made here) | Flight search | P1 |
| OA-04 | Independent human review of the judge labels (K-1) | Judge validity | P1 |
| OA-08 | Independent security and privacy (PDPA) review; independent clinical review of the medical-information boundary | Pilot | P0 |
| OA-06 | Provide rights evidence and approve any records for promotion (method `owner_approval` / `human_review`) | A non-empty live KB | P0 for a useful pilot |

## Owner decisions (policy)

| ID | Decision | Default until decided |
|---|---|---|
| OD-PR-01 | Production model spend cap (`GOWELL_MAX_COST`) and confirmed prices | Production start refused (new gate) |
| OD-PR-02 | Freshness window per field or category (prices vs facilities) | 365 days for all (unchanged) |
| OD-PR-03 | Approved provider aliases, e.g. corporate full names, with evidence | None (empty table) |
| OD-PR-04 | Whether a diagnosed abstention under an empty live KB is an acceptable pilot outcome | Not accepted as planning quality |
| OD-PR-05 | Session and checkpoint retention period (TTL) and the erasure procedure | No expiry (unchanged) |
| OD-PR-06 | Data-processing basis for sending prompts to Gemini and Groq | As before (demo / test only) |
| OD-PR-07 | LangSmith project, retention, access and deletion | Tracing off by default |
| OD-PR-08 | Separate readiness route (changes the audited route inventory) | `/health` only |
| OD-PR-09 | Restricted providers (Gleneagles): label (current) or withhold (former O-3) | Label |
| OD-PR-10 | Rate-limiting approach (edge or gateway) and limits | None |

## Commands for blocked validations

```bash
# 1. Live models, after OA-03 (NEW authorisation files modelled on authorisation_A/B.json; USD 3.0 cap each; isolated test key)
D=ai_service/evaluation/final_architecture_closure_2026_12/live
GOWELL_KB_TRACE=terms GOWELL_ISOLATED_TEST_ENV=1 GOWELL_LIVE_EVAL=1 GOWELL_LIVE_EVAL_AUTH=$D/authorisation_A.json \
  GOWELL_LIVE_EVAL_OUT=<new dated dir>/A .venv/Scripts/python.exe scripts/ram_gated_run.py --log <dir>/A/ram_gate.log -- \
  .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -o addopts= -rs \
  ai_service/test/agentic/test_live_bounded_v1_harness.py::test_H3_live_pass
# (repeat with authorisation_B.json -> <dir>/B). Note: both authorisation files expired on 2026-12-04 (expires_on); a re-run needs a NEW authorisation file with a fresh owner decision, the same caps, and re-checked prices.

# 2. PostgreSQL integration, on a throwaway database
GOCARE_TEST_POSTGRES_URI="postgresql://USER@HOST:PORT/DB" POSTGRES_URI= .venv/Scripts/python.exe -m pytest -q -rs \
  -p no:cacheprovider ai_service/test/agentic/test_db02_durable_session_registry.py

# 3. Full backend with PostgreSQL
GOCARE_TEST_POSTGRES_URI=... POSTGRES_URI= .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -rs ai_service/test

# 4. Judge (Groq; paced; USD 0.10 cap)
.venv/Scripts/python.exe -m ai_service.evaluation.final_architecture_closure_2026_12.live.run_judge_live
```
