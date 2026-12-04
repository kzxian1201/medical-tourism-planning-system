# 10 — Deployment and operations readiness (2026-12-04)

**Status:** NOT_READY. There is no deployment configuration in the repository and no authorised staging environment, so **STAGING is BLOCKED**. Nothing was deployed.

## Inventory (STATIC)

| Item | State |
|---|---|
| Container / platform config (Dockerfile, compose, platform manifest) | **None** |
| CI | `.github/workflows/ci.yml` runs the backend suite (no Postgres service, so the Postgres tests skip), frontend tests, types check and build. `dependency-gate.yml` also exists. |
| Environment separation | `GOCARE_ENV` (`prod` / `dev`); demo mode refuses production |
| Configuration validation | `AppConfig.validate()`; auth project id required; production requires Postgres and its driver; **new:** production requires the cost guard |
| Secret management | Environment variables / `.env` only; no secret manager |
| Health | `/health`: graph engine and **new** `session_store` (`memory` / `ready` / `unavailable` / `not_ready`); `status` is `degraded` when the store is down. No secrets, paths or URIs (tested). |
| Readiness vs liveness | One endpoint. `initializing` means not ready, `ok` / `degraded` means live. A separate readiness route would change the audited route inventory (AT-47), so it was not added: **owner decision OD-PR-08**. |
| Graceful shutdown | Lifespan stops runs before the checkpoint store, closes the verifier, then closes the registry and pool. The run, verifier and pool ordering is covered by existing lifespan tests; the new registry close is exercised by every DB-02 process exit, but not asserted. |
| Worker lifecycle | **Single worker only** (doc 06, GAP-PERS-1) |
| Database migrations | Operator-applied SQL: `ai_service/migrations/session_registry/0001_*` (new) and `retry_ledger/0001_*`. Both are DRAFT AWAITING OWNER SQL REVIEW. The LangGraph checkpoint tables are created by `AsyncPostgresSaver.setup()` at startup. |

## Runbook (prepared; untested in any real environment)

1. **Pre-deploy**
   - The owner approves the SQL.
   - An operator applies `session_registry/0001_create_session_registry.sql` to the target database.
   - Set `GOCARE_ENV=prod`, `POSTGRES_URI`, `GOCARE_FIREBASE_PROJECT_ID`, `GOWELL_MAX_COST`, `GOWELL_PRICING_JSON` and `GOWELL_OUTPUT_LIMIT_INCLUDES_THINKING`.
   - Optionally set `GOCARE_SESSION_TTL_HOURS`.
   - Keep `EXTERNAL_TOOLS` at stub unless an allow-list is approved; if it is, include `open.er-api.com`.
2. **Start** a single worker. Check that `/health` returns `status: ok` with `session_store: ready`.
3. **Smoke:** demo mode in a separate non-production instance, using the DB-02 journey commands (doc 06).
4. **Rollback (application):** redeploy the previous build. Leave the database untouched; the registry and checkpoint tables are backward-compatible.
5. **Rollback (schema):** first switch the application to memory mode (`POSTGRES_URI` empty), then run `0001_rollback.sql`. **This makes all stored sessions unreachable.**
6. **Backup and restore:** managed PostgreSQL point-in-time recovery (provider choice: OA-09). Restore to a new instance, point `POSTGRES_URI` at it, check `/health`. **Not tested.**
7. **Credential rotation:**
   - Rotate model and search keys at the provider.
   - Update the environment and restart.
   - Database credentials: create a new role, deploy, then drop the old role.
   - No secret manager is integrated.
8. **Error monitoring and alerting (requirements):**
   - alert on `/health` not `ok` for 3 minutes;
   - alert when the internal-error stop rate exceeds 5 %/hour;
   - alert on any CostGuard refusal storm;
   - alert on any "Data governance withheld a whole outgoing event" log line.

   No monitoring stack exists (**GAP-OPS-1**).
9. **Incident response:**
   - Sev-1 (data exposure or safety violation): disable the service (scale to 0), preserve logs, notify the owner.
   - Sev-2 (provider outage): planning stops with explicit errors; fallback stays inactive.

## Blocked

| Item | Owner action |
|---|---|
| Staging environment | OA-09 |
| Hosting choice | OA-09 |
| Managed database and backups | OA-09 |
| Monitoring stack | OA-09 |
| Firebase production project | OA-10 |
| Final commit and CI run | OA-01 |
