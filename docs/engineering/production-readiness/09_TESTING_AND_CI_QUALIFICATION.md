# 09 — Testing and CI qualification (2026-12-04)

**Raw logs:** `ai_service/evaluation/production_readiness_2026_12/regression/`. Every run was sequential. Free RAM was checked before each heavy run (4.07–4.98 GB; gate ≥ 3 GB).

## Results at the end of the production-readiness sprint (superseded; see the final closure update below)

| Suite | Command | Result | Class |
|---|---|---|---|
| Backend, offline (CI-equivalent) | `POSTGRES_URI= .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -rs ai_service/test` | **3,607 passed, 0 failed, 25 skipped** | UNIT/INTEGRATION/MOCK |
| Backend **with PostgreSQL 18** (local throwaway) | same, plus `GOCARE_TEST_POSTGRES_URI` | **3,627 passed, 4 failed, 1 skipped** | INTEGRATION (real DB) |
| Frontend unit | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` | **344 / 344** | UNIT |
| TypeScript strict | `npx tsc --noEmit -p tsconfig.json --strict` | exit 0, 0 errors | STATIC |
| Production build | `npm run build` | exit 0 | STATIC |
| API type drift | `python scripts/gen_frontend_types.py --check` | exit 0 | STATIC |

**Offline skips (25):**
- 24 PostgreSQL tests: 15 earlier ones and 9 new DB-02 tests. In this sprint they **were run** against real PostgreSQL in the second row.
- 1 live-gated harness test, which needs an owner authorisation.

**No skip was counted as a pass.**

**The 4 PostgreSQL failures** are the stale pre-auth tests described in doc 06:
- DB-01 ×2;
- `test_r2b_persistence_and_api::test_postgres_http_select_after_restart_reverifies`;
- `test_r3_s1_redo_session::test_S1_PG3_postgres_api_redo_for_an_unknown_session_after_restart`.

Their first blocker is now the correct fail-closed `SessionSchemaMissing` at startup; behind it lies the pre-auth contract they assume. They are reported as **FAIL**, not hidden or rewritten (owner action OA-07).

**Postgres qualification:** 15 earlier tests, of which 11 pass and 4 fail as stale; DB-02 9/9.

## Reconciliation with the previous baseline

| Run | Result |
|---|---|
| Previous (final architecture sprint) | 3,531 / 0 / 16 |
| This sprint, new tests | +85: DB-02 24, output boundary 40, abstention 10, cost gate 6, external-contract relevance 4, redaction negative control 1 = 85 |
| Offline total | 3,607 passed + 25 skipped = 3,632 = 3,531 + 16 + 85 |

## Intermediate runs (kept as evidence)

| Log | Result | Note |
|---|---|---|
| `backend_full_offline_intermediate_2026-12-04.log` | 3,600 / 0 / 25 | Before the cost gate and the flake fix |
| `backend_full_offline_run2_1flake_2026-12-04.log` | 3,605 / **1 failed** / 25 | `test_redaction_boundary_20261204::test_streamed_chain_with_sensitive_text_exports_only_shapes`: the fragment "345" matched inside a random run UUID. Re-ran 3×: pass. **Fixed** (ids and timestamps scrubbed before the scan; negative control added). |
| `postgres_targeted_2026-12-04.log` / `_after_` | 27 passed, 4 failed (both runs) | Before the durable registry: start refused. After: schema check (stale tests). |

**Assertions changed** (doc 13): one known-gap assertion, now closed; one pinned health inventory, extended and stricter; one flaky scan, fixed with a negative control. None was weakened to pass.

## CI

- `.github/workflows/ci.yml` runs the offline backend, frontend, types check and build.
- **It has not been run on this tree,** because nothing is committed (OA-01).
- Local results are **not** GitHub Actions evidence.
- CI has no PostgreSQL service. Adding one before OA-07 would make CI fail on the 4 stale tests.

The suggested CI addition, at the time **not applied** (applied in the release sprint as the `backend-postgres` job):

```yaml
    services:
      postgres:
        image: postgres:18
        env: { POSTGRES_USER: gowell_test, POSTGRES_HOST_AUTH_METHOD: trust, POSTGRES_DB: gowell_test }
        ports: ["5432:5432"]
        options: --health-cmd pg_isready --health-interval 5s --health-retries 10
    env:
      GOCARE_TEST_POSTGRES_URI: postgresql://gowell_test@localhost:5432/gowell_test
```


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
