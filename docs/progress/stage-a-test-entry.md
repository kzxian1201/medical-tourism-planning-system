# Stage A — Backend test entry and isolation

Part of the C2–R5 phase (branch `overhaul/2026-11`). Base: `7bb965f` (R3 + S1). Committed as `045948d`
("test: establish isolated agentic pytest entry point", 2026-11-08); this record is part of that commit.
(Corrected 2026-11-14: it previously said "Not committed yet".)

## Problem
`python -m pytest ai_service/test -q`, and plain `python -m pytest` from the repository root, stopped
with 17 collection errors. CI was not affected: it runs `ai_service/test/agentic` only. The repository
had no pytest configuration file, and `ai_service/test/agentic/` and `ai_service/test/legacy_v0/` have
no `__init__.py`, so pytest imports their test files by file name.

A read-only audit (2026-11-07) found no business defect among the 17 errors:

| Cause | Files | Errors |
|---|---|---|
| A `legacy_v0` test file has the same name as an `agentic` one ("import file mismatch") | `test_calculate_budget_tool.py`, `test_city_to_iata_code_tool.py`, `test_search_flights_tool.py`, `test_web_research_tool.py` | 4 |
| A `legacy_v0` test imports a module that was removed (`4ee826c`, 2025-11-15; `52cac0f`, 2026-04-27) or renamed (`GetWeatherDataTool`, `MedicalPlanningTool`) | 12 files in `legacy_v0/` | 12 |
| `test_rag_retrieval.py` is an evaluation script with no test functions; it imports `medical_knowledge_base`, renamed to `create_medical_knowledge_base_tool` in `8c39020` | `ai_service/test/test_rag_retrieval.py` | 1 |

`legacy_v0` holds 17 test files (two of them empty). They test the code before the November 2026
overhaul and were archived in `5a98492`.

## Change (test configuration only)
- `pytest.ini` (new): `testpaths = ai_service/test/agentic`. The default entry is now the suite CI runs.
- `ai_service/test/conftest.py` (was empty):
  - `legacy_v0/` is not collected unless `GOCARE_LEGACY_TESTS=1`. All 17 files are kept.
  - `test_rag_retrieval.py` and `test_pipeline.py` (an LLM-judged evaluation script) are never
    collected. Both files keep their names and content.
  - Pytest never ignores a path named on the command line, so an excluded file named there is shown
    as skipped with the reason (how to opt in, or that it is an evaluation script); it is not imported.
  - Duplicate test file names: a second test file with a name already collected becomes a collection
    error that names both paths. This also catches a pair where one file is inside a package, which
    pytest otherwise accepts without a warning.
- Not changed: the pytest import mode (the `agentic` tests import each other by file name, e.g.
  `from test_graph_flow import ...`), `__init__.py` files, the CI workflow, application code, existing
  tests and their assertions, the RAG tool and the evaluation scripts.

## Tests
`ai_service/test/agentic/test_pytest_collection_config.py`, 8 tests. Each runs
`pytest --collect-only` in a subprocess, so it sees the real `pytest.ini` and conftest rules: the default
entry equals the CI entry; `ai_service/test` collects only the CI suite with no errors; `legacy_v0` is
skipped by default (even when named) and collected with the opt-in; the evaluation scripts are kept and
never collected; duplicate names are reported with both paths (two cases), and unique names are not.

Written before the change: 6 failed and the 2 control tests passed. After the change: 8 passed.
The CI suite grows from 428 to 436 collected tests; the 428 existing test ids are unchanged (compared
one by one in the sandbox).

## Verification
The two environments are reported separately; neither result stands in for the other.

**Sandbox** (Linux replica of the Windows tree at `7bb965f`, identical tree id; Python 3.11,
pytest 8.4.1), 2026-11-07:
- `python -m pytest -q` and `python -m pytest ai_service/test/agentic -q`: 419 passed, 9 skipped,
  8 xfailed, exit 0.
- With a throwaway PostgreSQL 16 database (`GOCARE_TEST_POSTGRES_URI`): 428 passed, 8 xfailed, exit 0.
- `tsc --noEmit`: exit 0. `next build`: exit 0. Frontend tests: 169/169. The frontend is unchanged.
- `git diff --check`: clean.

**Windows acceptance** (project owner's machine, working tree = `7bb965f` + this change), 2026-11-07
23:44, script `.venv/_xfer/stageA/stageA_windows.cmd verify`, result `RESULT: PASS - mode verify`.
pytest ran with `POSTGRES_URI` set to empty inside Python, `GOOGLE_API_KEY=dummy`, `GOCARE_RUN_REPORTS=0`.
Each step's exit code and key output line were checked against the expected values:

| Check | Exit code | Result |
|---|---|---|
| HEAD and Git blobs of the 3 changed files | — | equal to the reviewed versions |
| Default entry, collect only (`python -m pytest`) | 0 | 436 tests collected |
| `ai_service/test`, collect only | 0 | 436 tests collected |
| CI entry `ai_service/test/agentic`, collect only | 0 | 436 tests collected |
| `legacy_v0` named, no opt-in | 5 (expected: nothing collected) | 17 skipped with the opt-in hint |
| `legacy_v0` with `GOCARE_LEGACY_TESTS=1` | 2 (expected: collection errors) | 436 collected, 16 legacy errors, 5 of them duplicate-name reports |
| Both evaluation scripts named | 5 (expected) | 2 skipped as evaluation scripts |
| New config tests | 0 | 8 passed |
| Full regression, default entry | 0 | 419 passed, 9 skipped, 8 xfailed |
| Full regression, CI entry | 0 | 419 passed, 9 skipped, 8 xfailed |
| `npx tsc --noEmit` | 0 | — |
| `npm run build` (Next.js) | 0 | compiled successfully |
| Repository state before and after the checks | 0 | `git status` exactly the 5 expected entries; SHA-256 of `c` and of the 3 files in `Claude outputs/` unchanged |

- **9 skipped**: the PostgreSQL-only tests (R2-b: 3, S1: 6). They need `GOCARE_TEST_POSTGRES_URI` to
  point at a dedicated, throwaway test database; none was configured on Windows, and the script clears
  the variable. They were not run on Windows.
- **8 xfailed**: existing strict expected failures for known gaps (W2-3: 5, R5: 2, R7: 1). Stage A does
  not change or fix them.
- The first Windows run (`apply`, 23:19) showed the same test results, but its script logged blank exit
  codes (a cmd redirection bug: the digit before `>>` was read as a stream number). The corrected
  script's `verify` run above recorded every exit code.

## Limits
- Legacy tests still do not run: they test removed code, and 16 legacy collection errors occur when opted in.
  They are kept as an archive, not repaired.
- RAG retrieval is checked only by the 4 tool tests in `agentic/test_medical_knowledge_base_tool.py`.
  A meaningful retrieval test (F4) is a separate, later stage. `test_pipeline.py` needs a real LLM and
  was not run.
- The duplicate-name guard covers test files under `ai_service/test`; the file collected first keeps
  its name, the later one is reported.
- The PostgreSQL tests were run in the sandbox only.
