# E-5B B1 — Demo Disclosure: acceptance record

Part of the E phase (branch `overhaul/2026-11`). Base: `045948d`. Not committed (owner decision D-6:
no commits before the 30 November 2026 Concept Demo): the changes are in the working tree on top of
`045948d`, together with the earlier uncommitted work.

**Status: ACCEPTED** by the project owner on 2026-11-17, for the Concept Demo milestone, including the
test database isolation fix (DB-INC-2). This is not a statement of production readiness.

## What B1 does
Demo mode (E-5.0, `GOCARE_DEMO_MODE`) is disclosed globally and per item:

- `/health` reports the running service's actual `demo_mode` (true / false, null while not ready) and
  `scenario_id` (demo mode only). No configuration value, key or path is exposed (`ai_service/main.py`).
- Demo mode needs no `GOOGLE_API_KEY` (no model is built); live mode still requires it
  (`AppConfig.validate`). Invalid `GOCARE_DEMO_MODE` values and production still fail closed.
- Frontend service-mode banner on every page (`components/layouts/ServiceModeBanner.tsx`,
  `lib/serviceMode.ts`, mounted in `pages/_app.tsx`), driven only by `/health`: demo shows a persistent
  banner; an unreachable, failing or not-ready service is shown as "Service mode unknown", never as live;
  live shows none. It does not depend on item metadata.
- Item-level labels (`lib/planView.ts`, both display components): flight, hotel and logistics items with
  `is_mock_data: true` show "Synthetic demo data"; amounts are "Synthetic demo data · not a real price",
  "Unknown · not provided" or "Reported by the planning assistant · not verified". A missing value is
  never labelled synthetic, and items without `is_mock_data: true` are never labelled synthetic.
- Budget lines relabel only assistant-reported amounts of synthetic items; E-2 amounts, value classes,
  counting, totals and completeness are shown unchanged.
- The final plan shows a demo-specific disclaimer when any part of it is synthetic.

Unchanged: E-2 calculations and value classes, the E-3 recovery engine, the E-4 matcher, the
subgraphs, the generated contracts.

## Test database isolation (DB-INC-2)
`ai_service/test/conftest.py`: ordinary tests set `POSTGRES_URI=""` before the package loads `.env`,
and a `pytest_configure` wrapper around `GraphServer.initialize` raises `UnisolatedDatabaseAccess`
(a `RuntimeError`) for any PostgreSQL URI that is not the explicit `GOCARE_TEST_POSTGRES_URI` opt-in,
outside the development fallback. Verified by `ai_service/test/agentic/test_test_db_isolation.py`
(placeholder URIs, a fake pool, network blocked; no database connection).

DB-INC-2 is closed from a preventive engineering perspective. Confirmed: a historical test-isolation
defect (`test_api_contract`'s fixed `contract-blocked` thread, 225 rows, in the local `medijourney_db`;
the W2 modules had the same exposure). Not established: whether the interrupted B1 test attempt changed
the database (evidence indicates not), and which runs wrote the historical rows. Historical checkpoint
records are untouched; no cleanup was done.

## Evidence (executed 2026-11-17)
- Backend: 1618 passed / 9 skipped / 4 xfailed (B1 12 tests, isolation 12 tests). The 9 skips need
  `GOCARE_TEST_POSTGRES_URI`; the 4 xfails are unchanged.
- Frontend: 276/276 (B1 13 tests; 54 strict C1 gap tests still open); `tsc --noEmit` 0 errors;
  `next build` 11/11 pages.
- The three previously exposed modules (`test_api_contract`, `test_w2_audit_gaps`,
  `test_w2_known_gaps`) pass unmodified. No PostgreSQL WAL was written during the 2026-11-17 runs.
- No real PostgreSQL connection, database mutation, provider call or Firebase operation.
- Snapshots: `E:\Utar\Degree\Y3\FYP\FYP 2\backup\gocare-e5b-20261116\` (B1) and
  `E:\Utar\Degree\Y3\FYP\FYP 2\backup\gocare-e5b-20261117-isolation\` (isolation).

## Accepted limitations and deferred items
1. Real PostgreSQL integration coverage (9 opt-in tests skipped).
2. Firebase demo project and persistence validation (B2), Playwright browser E2E (B3).
3. Real provider integration (E-1 not executed).
4. M-1 (E-2 SQLite connection lifecycle), `verification_passed`, and the final-page hotel cost when only
   a nightly rate exists.
5. Production deployment and multi-user concurrency.
6. Code run outside pytest (manual scripts, `server.py` `run_demo`) is not covered by the test isolation
   and must set `POSTGRES_URI=""` itself.
