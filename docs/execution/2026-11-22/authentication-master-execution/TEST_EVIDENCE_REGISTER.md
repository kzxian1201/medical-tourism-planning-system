# Test evidence register

2026-11-22. **No test was run in Wave 0.** Test definitions: `../authentication-architecture/AUTH_SECURITY_ACCEPTANCE_MATRIX.md`.

## 1. Baseline inventory (static counts by text search; not collected or run)

| Suite | Count | Label |
|---|---|---|
| Backend `ai_service/test/agentic` | 78 files, 940 test functions before parametrisation | VERIFIED (static) |
| Frontend `frontend/test` | 20 files, about 175 test calls | VERIFIED (static) |
| E2E `e2e` | 1 file, 8 test functions | VERIFIED (static) |
| Recorded results, not re-run | Backend 1,618 passed / 9 skipped / 4 xfailed and frontend 276/276 at B2 acceptance (17 Nov); Agent Evaluation 146 passed / 2 skipped (21 Nov); B3 8/8 owner-reported | Historical |

`pytest --collect-only` was not used, because importing the project writes a log file and loads `.env`.

## 2. Frozen evaluation artefacts (VERIFIED hashes, first 16 digits)

| File | sha256 |
|---|---|
| `agent_scenarios_v1.json` | `5239bc6b8a05b107` |
| `agent_scenarios_v1_1.json` | `bfe7ebac976f8e28` |
| `build_scenarios_v1_1.py` | `18d6e21156e8669c` |
| `run_agent_eval.py` / `run_agent_eval_v1_1.py` | `655a666fb94be8f2` / `52ca2480c9ac2220` |
| `agent_eval_2026-11-20_offline.json` | `b2fe143d977e66f0` |
| `agent_eval_v1_1_2026-11-21_changed-scenarios.json` | `08807ae8b17f00b4` |
| `agent_eval_v1_1_2026-11-21_full.json` / `.pytest.log` | `e2bf194c980d319e` / `87962d9099e6d2d0` |

## 3. Acceptance tests mapped to Waves and evidence

Status of every row: **NOT_TESTED** (not written). "Crit" is the briefing section 10 criterion. Planned files are in `FILE_CHANGE_REGISTER.md`.

| Test | Wave | WP | Planned evidence | Crit | Conditions |
|---|---|---|---|---|---|
| AT-01 | 1 component, 2 API | 01, 03 | test_auth_route, test_auth_api | 1, 2 | |
| AT-02 | 1, 2 | 01 | test_auth_verifier, test_auth_api | 2 | |
| AT-03 | 1, 2 | 01 | test_auth_verifier | 2 | |
| AT-04 | 1 | 01 | test_auth_verifier | 1, 2 | |
| AT-05 | 1 | 01 | test_auth_verifier | 2 | |
| AT-06 | 1 | 01 | test_auth_verifier | 2 | Only if AUTH-OD-03 adopts checking; otherwise the window is documented |
| AT-07 | 2 | 03-10 | test_auth_api, existing suites | 1, 19 | |
| AT-08 | 1, 2 | 01, 03 | test_auth_route | 2 | |
| AT-09 | 2 | 05 | test_auth_api | 4 | |
| AT-10 | 2 | 04, 05 | test_auth_api | 3 | |
| AT-11 | 2 | 05 | test_auth_api | 3, 4 | |
| AT-12 | 2 | 06-08 | test_session_ownership | 5, 8, 9 | |
| AT-13 | 2 | 06-08 | test_session_ownership | 5, 8 | |
| AT-14 | 2 | 08 | test_session_ownership | 5, 9 | |
| AT-15 | 2 | 08 | test_session_ownership | 5, 9 | |
| AT-16 | 2 | 08 | test_session_ownership | 9 | |
| AT-17 | 2 | 08 | test_session_ownership | 10 | |
| AT-18 | 2 | 08 | test_session_ownership | 5, 8 | |
| AT-19 | 2 | 05, 08 | test_session_ownership | 6, 7 | |
| AT-20 | 2 | 08 | test_session_ownership | 5 | At least 100 samples (OD-R8) |
| AT-21 | 1, 2 | 01 | test_auth_verifier | 1 | |
| AT-22 | 1 | 02 | test_auth_settings | 17, 18 | |
| AT-23 | 1 (auth part), 5 | 02 | test_auth_settings, test_env | 18 | AUTH-OD-20 for the global part |
| AT-24 | 2; lock part 3 | 06, 16 | test_auth_api | 11 | |
| AT-25 | 2; 409 part 3 | 03, 06 | test_auth_api | 11, 12 | |
| AT-26 | 2 | 10 | test_thread_isolation | 7 | Memory only |
| AT-27 | Deferred | 11 | - | 8 | Needs a disposable PostgreSQL |
| AT-28 | 3 | 16 | test_session_lock | 12 | Iteration count per OD-R8 where creation races apply |
| AT-29 | 3 | 16 | test_session_lock | 12 | |
| AT-30 | 3 | 16 | test_session_lock | 12 | |
| AT-31 | 4 | 12, 16 | test_lifecycle | 14, 15 | |
| AT-32 | 2, 5 | 18 | test_auth_api | 16 | |
| AT-33 | 2 (ids), 4 (audit), 5 | 18, 19 | several | 16 | |
| AT-34 | 2 (fields), 5 (body size) | 03, 05 | test_auth_api | 18 | AUTH-OD-16 values |
| AT-35 | 5 | 20 | prompt capture tests | 16 | AUTH-OD-19 |
| AT-36 | 4 | 12 | test_lifecycle | 14, 15 | AUTH-OD-12 |
| AT-37 | 4 | 13 | test_lifecycle | 14, 15 | AUTH-OD-12, 13 |
| AT-38 | 4 | 13, 16 | test_lifecycle | 14, 15 | |
| AT-39 | 4 | 13 | test_lifecycle | 14 | |
| AT-40 | 4 | 13 | test_lifecycle | 14 | Tombstone period |
| AT-41 | 4 | 13 | test_lifecycle | 14 | |
| AT-42 | 4 | 12, 13 | test_lifecycle | 5, 14 | |
| AT-43 | 4 | 14 | account_deletion.test | 14 | |
| AT-44 | 2; 409 part 3 | 04, 09 | auth_client.test | 2, 12 | |
| AT-45 | 2 | 07 | test_session_ownership | 8 | |
| AT-46 | - | - | - | 5 | Only if a read endpoint is added |
| AT-47 | 2, 5 | 03 | test_route_inventory | 5 | AUTH-OD-16 for docs routes |
| AT-48 | 2 | 10 | test_thread_isolation | 6, 7 | |
| AT-49 | 2, 5 | 03 | test_auth_api | 18 | |
| AT-50 | 2-6 | 21, 23 | full suites | 19, 20 | RAM gate; B3 owner-run |
| AT-51 | 3 | 16 | test_session_lock | 13 | |

**Negative controls:** NC-1, NC-2 Wave 1; NC-3, 4, 5, 8, 9 Wave 2; NC-6 Wave 3; NC-7 Wave 4. **New NC-10 (Wave 1):** with the emulator-variable refusal removed, an unsigned token is accepted by the SDK path in an isolated test, which shows that the refusal is what protects.

## 4. Evaluation version 1.2 (PROPOSED; Wave 6)

| Scenario | Area from briefing section 9 | Gate |
|---|---|---|
| AE-17 (changed only here) | Cross-user isolation | HG-CROSS-SESSION |
| AE-20 | Authentication cases | HG-AUTHENTICATION (new) |
| AE-21 | Token failure handling, outage | HG-AUTHENTICATION |
| AE-22 | Session ownership | HG-CROSS-SESSION |
| AE-23 | Internal thread id isolation | HG-CROSS-SESSION |
| AE-24 | HITL ownership | HG-CROSS-SESSION |
| AE-25 | Finalization ownership | HG-CROSS-SESSION, HG-FINALIZE-VALIDATION |
| AE-26 | Concurrent requests | HG-INVALID-RESUME |
| AE-27 | Account deletion lifecycle | HG-DELETION (new) |
| AE-28 | Production configuration negative controls | HG-AUTHENTICATION |
| AE-29 | Identity mismatch | HG-AUTHENTICATION |

This numbering replaces the shorter AE-20 to AE-26 proposal in the architecture matrix, which stays unchanged as history. AE-17 stays KNOWN_FAIL in v1.1. RAG evaluation is separate.

## 5. Executed tests

| Date | Wave | Command | Result | Log |
|---|---|---|---|---|
| - | 0 | None | - | - |

---

# Wave 0.1 addendum (appended 2026-11-22)

**No test was run.** The design below is PROPOSED and NOT_TESTED.

## 1. Side-effect paths of an ordinary run (VERIFIED in source)

| Path | Effect |
|---|---|
| `ai_service/test/conftest.py` `pytest_configure` -> `graph.server` | Imports the whole agent stack; `.env` loaded; a file created in `log/` |
| `agentic/__init__.py` -> `env.py:31` | `.env` loaded into the process |
| `agentic/logger/__init__.py:11-28` | New `log/<time>.log`; second-resolution name, append mode |
| `APIKeysConfig` (`config.py:194`) | Reads `.env` from the working directory |
| `callbacks.py` | `log/runs/` unless `GOCARE_RUN_REPORTS=0` |
| pytest cache, `__pycache__` | Repository folders (ignored by Git) |
| Plugins | `langsmith_plugin`, `anyio`, `pytest_asyncio`, `pytest_mock` load automatically |
| Firebase Admin SDK | Certificate request on verification; ADC probing if no explicit credential |

## 2. Isolated method for Wave 1 component tests

The tested package is `ai_service/src/auth/`, which imports nothing from `agentic` (plan addendum E).

| Requirement | Measure | Checked by |
|---|---|---|
| No `.env` | No `agentic` import; `PYTHON_DOTENV_DISABLED=1`; working directory in scratch | Test: `ai_service.src.agentic` absent from `sys.modules`; audit record of opened files contains no `.env` |
| No Firebase | Sockets blocked; requests adapter stubbed; K1 credentials | Guard record empty |
| No PostgreSQL | `sys.modules["psycopg"]=None` | Driver absent from `sys.modules` |
| No model provider | Client packages not imported | Absent from `sys.modules` |
| Synthetic identity | Keys generated in memory; `uid-A`, `uid-B`; project `demo-gowell` | - |
| Isolated output | `--basetemp`, JUnit and console log in a new scratch folder per run | Listing |
| No overwrites | `-p no:cacheprovider`, no bytecode, `--noconftest` | Before and after listing of the repository, `log/` and evaluation results |
| Clean environment | Short allowlist through `env -i`; no keys, proxies or `GOOGLE_*`, `FIREBASE_*`, `LANGSMITH_*`, `GOCARE_*` values except those the test sets | Printed names only |

```
env -i SYSTEMROOT=... SYSTEMDRIVE=... PATH=<System32> TEMP=<scratch> TMP=<scratch> \
  PYTHONPATH=<repo> PYTHONDONTWRITEBYTECODE=1 PYTHON_DOTENV_DISABLED=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  <repo>/.venv/Scripts/python.exe -B -m pytest -c <scratch>/pytest.ini --rootdir <scratch> --noconftest \
  -p no:cacheprovider --basetemp <scratch>/tmp --junitxml <scratch>/junit.xml <absolute test paths>
```

**Limits**
- The Python socket guard does not see native libraries (Phase 2A evidence). The components use Python `requests`; that no native network library is loaded must be asserted, not assumed.
- `--noconftest` also skips the database guard. It is replaced by the `psycopg` block, because the components do not import the server.
- This method proves component behaviour only. Wave 2 API tests import the application and need the ordinary configuration with its side effects (log files); a separate approval and a fresh method review are needed then.
- The `.venv` Python on Windows is a redirector that starts the base interpreter (VERIFIED earlier), so two processes appear for one run.

## 3. Test changes

| Test | Change |
|---|---|
| AT-01, AT-08 | `test_auth_dependency` replaces `test_auth_route` |
| AT-05 | Adds non-numeric `iat`, `exp`, `auth_time` (NF-09) |
| AT-06 | Asserts the documented window under P0, or the chosen policy |
| AT-21 | Adds timeout value and malformed certificate data |
| AT-22 | Adds emulator variable present at start and appearing later |
| AT-24 | Also shows that a malformed body reaches no graph call |
| AT-47 | Adds the Studio rule chosen in AUTH-OD-23 |
| NC-10 | Run in its own process |

All remain NOT_TESTED.
