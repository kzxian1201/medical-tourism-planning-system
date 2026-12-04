# 13 — Final change inventory (2026-12-04, production-readiness sprint)

**Git state:**

| Item | Value |
|---|---|
| Branch / HEAD | `overhaul/2026-11` @ `1aea18b`, unchanged |
| Staged | nothing |
| Commit / push / merge / tag | none |

**Working tree:**

| Point | Modified | Untracked entries |
|---|---|---|
| Start of this sprint | 41 | 45 |
| End | 45 | 51 (`git status --porcelain`, directories collapsed) |

**Backups of every pre-existing file this sprint edited:** kept in the session scratchpad (`sprint3/`, and `sprint4/backup/` for the release sprint); not part of the repository.

## Changed files (this sprint)

**Production code**

| File | Change |
|---|---|
| `ai_service/src/agentic/session_registry.py` | + `PostgresSessionRegistry` (durable; ping, soft delete, optional TTL), `SessionSchemaMissing`, `session_ttl_from_env` |
| `ai_service/src/agentic/graph/server.py` | Pairs Postgres checkpoints with the durable registry; other pairings still refused; registry closed on shutdown |
| `ai_service/src/agentic/graph/checkpointing.py` | + `require_cost_guard` (production refuses unbounded model spend) |
| `ai_service/main.py` | Unified SSE output boundary (`guard_output`, fail closed); `guarded_token_event` + stream guard in the run loop; `/health` `session_store` component; production cost-guard gate in the lifespan |
| `ai_service/src/agentic/policies/data_governance.py` | + unified matcher (`provider_mentions`, normalisation, empty alias table), `guard_output`, `ProviderStreamGuard`; `exclusion_reason`, `names_excluded_provider`, `names_prohibited_provider` and `names_restricted_provider` now use the matcher |
| `ai_service/src/agentic/graph/subgraphs/medical_subgraph.py` | + `no_options_cause` and four cause codes in the workflow error details (user text unchanged) |
| `ai_service/src/agentic/tools/external_contract.py` | + `relevance_status`, `trace_correlation`, `assess_relevance`, `query_terms` |

**Migrations (new; DRAFT AWAITING OWNER SQL REVIEW):**
- `ai_service/migrations/session_registry/0001_create_session_registry.sql`
- `0001_rollback.sql`

**Tests (new)**

| File | Tests |
|---|---|
| `test_db02_durable_session_registry.py` | 24 (9 need Postgres) |
| `test_output_safety_boundary_20261204.py` | 40 |
| `test_empty_kb_abstention_20261204.py` | 10 |
| `test_production_cost_guard_gate_20261204.py` | 6 |

**Tests (changed)**

| File | Change | Reason |
|---|---|---|
| `test_staged_live_lifecycle_20261204.py` | One assertion that recorded the "Glen Eagles not caught" gap now asserts the variant is caught; a misspelling is still not guessed and the alias table is empty | The requirement changed; the gap was closed |
| `test_e5b_b1_demo_disclosure.py` | Pinned health component set extended with `session_store`; its value is constrained to a fixed vocabulary | A deliberate interface addition; the check is stricter |
| `test_external_contract_20261204.py` | + 4 relevance tests | — |
| `test_redaction_boundary_20261204.py` | Flake fixed: random UUIDs and ISO timestamps are removed before the fragment scan; + a negative control proving user data is never removed | A real test defect ("345" matched inside a random run id) |

**Evidence (new):**
- `ai_service/evaluation/production_readiness_2026_12/regression/`: all raw logs, including the failing intermediate runs;
- `docs/engineering/production-readiness/00–13`;
- `readiness_summary.json`, `gap_register.json`, `MANIFEST.sha256`.

## Intentionally untouched

**Product and frontend:**
- README, portfolio positioning, frontend sources and UI strings. The `NO_OPTIONS` user text is kept because of the B3 coupling.

**Historical evidence:**
- `docs/engineering/research/**`, including the 2026-12 final-closure package (119/119 hashes verified at the start);
- all earlier evaluation folders and results;
- the frozen RAG v1/v2 scripts.

**Data:**
- seed data `ai_service/src/data/*`, the KB file (sha `0784932f…`) and register v1.1 (no promotion).

**Model and cost behaviour:**
- model registry and statuses (no upgrade), fallback policy, retry classification;
- the CostGuard algorithm (only the production gate was added).

**Security and tooling:**
- auth and token verification, the AT-47 route inventory (no new route);
- CI workflows (a Postgres service would expose the 4 stale tests; owner action OA-07);
- the retry-ledger migration;
- MCP `fetch` (not wired).

## Environment outside the repository

**Throwaway PostgreSQL 18:**

| Item | Value |
|---|---|
| Data directory | session scratchpad (`pgdata`) |
| Address | 127.0.0.1:55432 only, trust auth |
| Database | `gowell_test` |

It is stopped and deleted after the final run. No other service was created, purchased or connected.

## Previous manifest re-check (end of sprint)

`sha256sum -c docs/engineering/research/2026-12-final-closure/MANIFEST.sha256`, run from the repository root: **114 OK, 5 differ**.

The 5 that differ are exactly the code and test files this sprint edited on purpose. The previous manifest hashed them as the state of that sprint's code; they are not evidence files:
- `data_governance.py`
- `external_contract.py`
- `medical_subgraph.py`
- `test_staged_live_lifecycle_20261204.py`
- `test_external_contract_20261204.py`

Every historical evidence file (reports, logs, live results, docs 15–20) is unchanged. The previous manifest itself was not modified.


## Release sprint changes (2026-12-04)

| File | Change |
|---|---|
| `ai_service/test/agentic/postgres_support.py` | New: migrated per-test schema, server-issued sessions, thread lookup through the real registry, guard-compatible opt-in |
| `ai_service/test/agentic/test_db01_postgres_process_restart.py` | Ported to the authenticated contract; all checkpoint assertions kept; 404 for a never-issued id added |
| `ai_service/test/agentic/test_r2b_persistence_and_api.py` | PG HTTP test ported; assertions kept; registry-survives-restart check added |
| `ai_service/test/agentic/test_r3_s1_redo_session.py` | S1-PG3 ported; original assertions kept for an issued, checkpoint-less session; 404 for a never-issued id added |
| `ai_service/test/agentic/test_output_safety_boundary_20261204.py` | + 8 tests |
| `.github/workflows/ci.yml` | + `backend-postgres` job (postgres:18 service, 5 PostgreSQL modules) |
| `README.md` | Targeted edits: positioning, retrieval and governance, persistence, latest results, readiness, configuration table |
| `docs/engineering/production-readiness/*` | Final closure updates; manifest regenerated |

No production code changed in the release sprint.
