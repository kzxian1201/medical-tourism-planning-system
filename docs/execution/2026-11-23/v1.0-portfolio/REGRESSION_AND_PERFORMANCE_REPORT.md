# Regression and performance report — GoWell MY v1.0

2026-11-23. Every result: **offline by configuration (OEB-1); network isolation not proven.** Evidence root: `E:/Utar/Degree/Y3/FYP/FYP 2/v1.0-evidence-20261123/runner/out/` (logs, JUnit XML, guard records, summaries).

Executor-prepared; not independently reviewed.

## 1. Environment

Windows 11 (10.0.26200); Python 3.11.9 (`.venv`); pytest 8.4.1; FastAPI 0.120.4; LangGraph 1.2.10; langchain-core 1.5.3; Pydantic 2.12.4; firebase-admin 7.4.0; numpy 2.4.6; SQLite 3.45.1; Node 22.14.0; Next 15.5.29; TypeScript 6.0.3. Runner `run.py` and guard `oeb_guard.py` are byte-identical to the Wave 1 evidence copies (sha256 prefixes `afec6ae1…`, `cf1ee66f…`). OEB-1 environment: allow-listed variables, `PYTHON_DOTENV_DISABLED=1`, `POSTGRES_URI=""`, `GOOGLE_API_KEY=dummy`, plugin autoload off, working directory without `.env`, Python socket guard (refuses non-loopback and port 5432).

## 2. Pre-change baseline (before any file was added)

| Run | Batches (free RAM at start) | Tests | Pass | Fail | Skip | Guard |
|---|---|---|---|---|---|---|
| `baseline_pre`, 10:24–10:41 | 6 (3.10–3.30 GB; batch 5 waited ≈ 8 min for the gate) | **2219** | 2202 | **2** | 15 | 0 refused; only a test's own temporary `.env` opened |

Identical totals to the 23 Nov 00:21 record (2219 / 2 / 15).

## 3. Post-change regression (after all additions)

| Run | Batches | Tests | Pass | Fail | Skip | Guard |
|---|---|---|---|---|---|---|
| `post`, 10:44–10:47 | 6 (3.10–3.30 GB) | **2245** | 2228 | **2** | 15 | 0 refused; only a test's own temporary `.env` opened |

**Test-by-test comparison (JUnit, baseline vs post): 0 changed outcomes, 0 missing tests, 26 new tests** (all in the 3 new files, all passing).

Known failures (both in baseline, caused by the OEB-1 boundary, unchanged):
- `test_env.py::test_dotenv_values_do_not_override_process_env`: needs dotenv, which OEB-1 disables.
- `test_test_db_isolation.py::test_a_uri_equal_to_the_opt_in_reaches_the_unchanged_original`: needs the PostgreSQL path (INFERRED, as recorded on 23 Nov).

Skipped (15): PostgreSQL opt-in tests (`GOCARE_TEST_POSTGRES_URI` not set; no disposable database authorised).

After the Agent v2 runner fix (made after `post`), the new and related evaluation tests were run again: `newtests_final`, 6 files, **46 passed, 0 failed** (`test_rag_method_eval_v2`, `test_agent_eval_v2`, `test_data_provenance_v1`, `test_agent_eval_v1_1`, `test_agent_eval_runner`, `test_rag_eval_v1_2`).

Warnings: pytest reported warnings in every batch (e.g. 190 in baseline batch 0). They were not triaged in this programme, so their content, and any change compared with earlier runs, is not characterised here.

## 4. Frontend, type check, contract

| Check | Command (from `frontend/` unless noted) | Result |
|---|---|---|
| Frontend tests | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` | **313 / 313 pass**, 0 fail, 0 skipped, 7.3 s (same count as 23 Nov) |
| Type check | `tsc --noEmit -p tsconfig.json` | exit 0, no output (0 errors) |
| Contract schema | `python scripts/gen_frontend_types.py --check` (repository root) | exit 0 (in sync; the script prints only when stale) |
| `next build` | — | NOT EXECUTED (would overwrite `.next`; not needed for offline checks) |

## 5. Diff review

| Check | Result |
|---|---|
| Production source (`ai_service/src`, `ai_service/main.py`) | byte-identical to backup `gowellmy-auth-complete-20261123-0045` |
| Frontend (`pages`, `lib`, `contexts`, `hooks`) | byte-identical |
| Existing tests (`ai_service/test`) | identical; 3 new files only |
| Historical evaluation files (RAG v1/v1.1/v1.2, Agent v1/v1.1, registry) | identical; new files only |
| Active KB | `0784932f…` unchanged |
| Git status | 205 → 208 entries (3 new test files; other additions are inside already-untracked folders) |

## 6. Performance (measured, small scale)

| Item | Value |
|---|---|
| Backend suite, sum of pytest durations | baseline 168.9 s; post 152.0 s (batch membership differs; not comparable per batch) |
| Backend SIT batch (11 files, 333 tests) | 80.2 s |
| Agent v2 bound tests (371) | 63.7 s |
| RAG v2, 98 queries × 6 methods × 3 repeats | 7.2 s total; median per query: R0 5.68 ms, S1 0.10 ms, S2 0.07 ms, V1 0.37 ms, H1 0.50 ms, H2 0.19 ms; Python heap peak 28.9 MB |
| Frontend tests | 7.3 s |
| Free RAM during runs | 3.10–3.47 GB at batch starts; observed lows 2.82 GB between batches (gate waited, never bypassed) |

No agent latency, token or cost figures exist: live evaluation was not executed (OD-19).

## 7. Reproducibility

RAG v2: three repeats, non-latency output identical. Agent v2: attempts 2 and 4 gave identical verdicts. Backend: baseline and post outcomes identical on all 2219 shared tests.
