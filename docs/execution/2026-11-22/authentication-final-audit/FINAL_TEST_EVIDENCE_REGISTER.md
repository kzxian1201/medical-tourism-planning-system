# Final test evidence register

2026-11-22. **No test was run.** Read-only checks only.

## 1. Pre-flight evidence

| ID | Check | Command | Time | Result |
|---|---|---|---|---|
| PF-01 | Branch and HEAD | `git rev-parse` | 21:07 | `overhaul/2026-11`, `045948d58f3f1e7f8ed00691c3f33bd38402a20e`: PASS |
| PF-02 | Staged files | `git diff --cached --name-only` | 21:07 | None: PASS |
| PF-03 | Working tree unchanged since the audit | `git diff \| sha256sum` | 21:08, 21:12 | `e27652431d83b0f4...`, equal to the audit baseline: PASS |
| PF-04 | Tree | `git ls-files`, `git ls-files -o --exclude-standard` | 21:08 | 261 tracked, 281 untracked, 0 missing; 542 hashes recorded in session scratch only |
| PF-05 | Backup manifests | `sha256sum -c` | 21:12 | 7 of 7: PASS |
| PF-06 | Frozen Agent Evaluation files | `sha256sum` | 21:12 | 8 of 8 hashed files equal the recorded prefixes: PASS. The `.pytest.log` was not hashed |
| PF-07 | Knowledge base | `sha256sum` | 21:12 | `0784932f...1534`: PASS |
| PF-08 | Python, packages (metadata) | directory names | 21:11 | 3.11.9; 96 distributions; `firebase-admin`, `grpcio`, `google-api-core`, `pyjwt` absent |
| PF-09 | Services | process and listener list | 21:07 | PostgreSQL 18 running on 5432 (not contacted); a Java listener on 8080 (PID 9032, command line not readable, not investigated); no backend, Studio or frontend port listening |
| PF-10 | **RAM gate** | `FreePhysicalMemory` | 21:07 to 21:15 | 4.36 (first reading only), then 1.55 to 2.51 GB: **FAIL** |

## 2. Tests

| Group | Status | Reason |
|---|---|---|
| Wave 1, 2, 3 unit, component, integration | NOT_EXECUTED | Not implemented |
| AT-52, NC-6, NC-6b | NOT_EXECUTED | Not implemented |
| AT-53 (NF-25) | NOT_EXECUTED | Not implemented |
| Existing backend and frontend suites | NOT_EXECUTED in this session | RAM gate |
| Scratch dependency resolver; K1 | NOT_EXECUTED | RAM gate |
| B3 browser | NOT_EXECUTED | Owner-run |
| PostgreSQL, network isolation, independent review | BLOCKED | Not authorised or not available |

Network isolation: NOT proven.

## 3. Execution evidence, 2026-11-22 21:53 to 22:22

Every result: offline by configuration (OEB-1); **network isolation not proven**. Commands, logs, JUnit files and hashes: `evidence/` in the W1 and W2-partial backups. Sections 1 and 2 above are history.

| ID | Environment | Time | RAM GB | Result | Log SHA-256 |
|---|---|---|---|---|---|
| Baseline, untouched tree | offline, 6 batches | 21:58 | 3.60 to 3.97 | 1839: 1822 pass, 2 fail, 15 skip | `summary.json` in evidence |
| Resolver, dry run, all 96 installed packages constrained | PyPI metadata | 21:55 | 3.71 | 16 new, 0 changed: PASS | `report_full.json` |
| K1 probe | offline, scratch copy of the SDK | 21:56 | 3.8 | PASS; 0 socket attempts, 0 credential files. Two earlier runs failed on a wrong stub signature, corrected | `k1.py` |
| Installation, hash-pinned | PyPI | 22:02 | 3.77 | 16 added, 0 changed or removed; `pip check` clean: PASS | package lists |
| Wave 1 tests, first run | offline | 22:03 | 3.26 | 201 pass, 1 fail: the new test computed times twice across a second boundary. Test corrected, assertion not weakened | `2f2a58d9a6eda049` |
| Wave 1 tests | offline | 22:04 | 3.23 | **202 pass** | `270a208db2bf04c2` |
| Full backend after Wave 1 | offline, 6 batches | 22:07 | 3.12 to 3.15 | 2041: 2024 pass, 2 fail, 15 skip. Against baseline: 0 changed, 0 missing | `summary.json` |
| Registry tests | offline | 22:17 | 3.40 | **31 pass** | `a3d0240cbb4990ee` |
| Full backend after registry and Studio removal | offline, 6 batches | 22:17 | 3.14 to 3.32 | 2072: 2055 pass, 2 fail, 15 skip; 0 changed, 0 missing | `summary.json` |
| Frontend suite, unchanged code | Node 22.14 | 22:21 | 3.20 | **281 pass.** A first run without the documented loader is kept as invalid | `frontend.log` |

**The 2 failures are KNOWN_FAILURE of the test environment and are in the baseline.** `test_dotenv_values_do_not_override_process_env` needs dotenv, which is disabled so that the project `.env` is never opened. `test_a_uri_equal_to_the_opt_in_reaches_the_unchanged_original` needs the PostgreSQL driver, hidden by the minimal `PATH` (INFERRED from `HAS_POSTGRES` being false). The 15 skips are PostgreSQL opt-in tests.

Guard records, all backend runs: 0 refused connections; project `.env` never opened; Studio state never opened. The guard watches Python only.
RAM gate: blocked two runs (2.97 and 2.92 GB); both were run later, after RAM recovered.

## 4. Negative controls

| ID | Result |
|---|---|
| NC-1 fixed identity | 111 tests fail: as intended |
| NC-1b dependency open | 32 fail, AT-01 included: as intended |
| NC-2 issuer check removed | 4 fail, all four issuer cases: as intended |
| NC-8 token logged (Wave 1 part) | 7 fail: as intended |
| NC-10, NC-10b emulator refusals removed | 2 and 6 fail: as intended |
| NC-W1a, W1b, W1c (wrapper checks, catch-all, environment) | 91, 90, 10 fail: as intended |
| NC-3, 3b, 3c, 4u (registry, unit level) | 10, 2, 5, 2 fail: as intended |
| NC-4, 5, 6, 6b, 9, 12, 13, 14 | NOT_EXECUTED (need the cutover or Wave 3) |

## 5. Waves 2 and 3 (2026-11-22 22:54 to 2026-11-23 00:30)

| ID | Time | RAM GB | Result |
|---|---|---|---|
| API suites, first run | 22:55 | 3.13 | 138 of 141; three wrong expectations in new tests, corrected |
| API suites | 22:56 | 3.17 | **141 PASS** (`d82cc0c7e75fca9d`) |
| Full backend, first cutover version | 22:57 | 3.02 to 3.22 | 1 regression (fixture), design changed |
| Full backend, Wave 2 | 23:14 | 3.3 | 2182: 2165 PASS, 2 KNOWN_FAILURE, 15 SKIPPED; 0 changed |
| Frontend, Wave 2 and final | 23:13, 00:20 | 3.2, 4.3 | **313 PASS** |
| Wave 3 suites, first run | 23:19 | 3.1 | 35 of 37; one unreachable setup, one fingerprint that counted empty entries allocated by reads (traced: no write happened) |
| Wave 3 suites | 23:21, 00:10 | 3.30, 4.31 | **37 PASS** |
| Full backend, final tree | 00:21 | 4.2 to 4.4 | 2219: **2202 PASS, 2 KNOWN_FAILURE, 15 SKIPPED**; against the baseline 0 changed, 0 missing, 380 new PASS |
| RAG v1.2 reproduction | 00:32 | 4.4 | Rows and summary identical (latency excluded); output in scratch |
| Agent Evaluation v1.1, unmodified | 00:32 | 4.4 | 146 PASS, 2 SKIPPED; output in scratch |
| Negative controls | - | - | 40, all failed as intended; list in the completion report |

Guard records: 0 refused connections, project `.env` never opened, Studio state never opened (Python only).
The RAG and Agent re-runs used the same environment settings but not the guard plugin.
Logs, JUnit files and hashes: `evidence/` in backups W2 and W3.
