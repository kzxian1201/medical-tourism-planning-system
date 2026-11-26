# WS-01D U3: launch configuration investigation

Date: 2026-11-22. Mode: read-only investigation. HEAD `045948d`, with uncommitted changes in the working tree (182 status entries).

**Status: `CONFIGURATION_RESOLVED_FOR_PREFLIGHT`**

- **Cause confirmed.** In PowerShell 5.1 and cmd, setting a variable to empty removes it, and dotenv then fills it from `.env`.
- **Fix available without changing the project.** Use non-empty switches, which work in any shell, and block the PostgreSQL driver.
- **Not proven.** The proposed configuration has **not** been run against the project. MemorySaver isolation is **not** claimed. The §5 checks must pass in preflight first.
- U3 was not executed.

Labels: **VERIFIED** (read in source or observed in a probe), **INFERRED** (follows from verified facts, not observed), **PROPOSED** (design, not run), **UNKNOWN**.

## 1. Configuration-loading sequence

| Step | What happens | Source | Label |
|---|---|---|---|
| 1 | `uvicorn` reads a dotenv file only if given `env_file` | `uvicorn/config.py:327-331` | VERIFIED |
| 2 | Importing the package runs `load_environment()` | `agentic/__init__.py:1-3` | VERIFIED |
| 3 | `load_dotenv(PROJECT_ROOT/".env", override=False)`: absolute path, so the working directory does not matter | `env.py:15, 31` | VERIFIED |
| 4 | Tracing: `LANGCHAIN_TRACING_V2` and `LANGSMITH_TRACING` forced to `false` unless `GOCARE_TRACING` is truthy | `env.py:35-37` | VERIFIED |
| 5 | `server.py` imports the PostgreSQL saver and pool; `ImportError` sets `HAS_POSTGRES=False` | `server.py:29-34` | VERIFIED |
| 6 | Importing the logger creates a file in `log/` | `logger/__init__.py:11-28` | VERIFIED |
| 7 | At startup, `AppConfig.from_env()` sets `postgres_uri = os.getenv("POSTGRES_URI","")` (the only read of that name in non-test backend code) | `main.py:63`; `config.py:342` | VERIFIED |
| 8 | **Second `.env` reader:** `APIKeysConfig` (pydantic-settings) uses `env_file=".env"`, **relative to the working directory**. It loads five API-key fields, not `POSTGRES_URI`, and does not write to `os.environ` | `config.py:194`; `pydantic_settings/.../dotenv.py:74` | VERIFIED |
| 9 | `assert_demo_ready()` if demo mode is on | `main.py:65-68` | VERIFIED |
| 10 | Checkpointer: `HAS_POSTGRES and uri` opens the pool and runs `saver.setup()`; otherwise `memory_checkpointer()` (`MemorySaver`) | `server.py:60-74`; `checkpointing.py:49` | VERIFIED |

**Fallback hides failure (VERIFIED).** In dev, any `Exception` while opening PostgreSQL is logged and replaced by memory (`server.py:68`). "Using in-memory checkpointer" therefore does not show that no connection was attempted.

**Installed versions (VERIFIED):** Python 3.11.9, python-dotenv 1.2.1, psycopg 3.3.2, psycopg-pool 3.3.0, langgraph-checkpoint-postgres 3.0.4, pydantic-settings 2.10.1.

**The driver loads here (VERIFIED by import-only probe).** `HAS_POSTGRES` would be **True** (`impl=python`, using a system libpq). The only remaining condition is a non-empty `POSTGRES_URI`, so the risk is real and depends on `.env`.

## 2. Windows environment-variable behaviour

Probes used the synthetic name `U3PROBE_URI` and a synthetic dotenv file, run with the `.venv` Python (`-I -B`). `load_dotenv(..., override=False)` matches `env.py:31`. All results VERIFIED:

| How the variable was set | In Python at start | After `load_dotenv` | Safe? |
|---|---|---|---|
| Nothing set (control) | absent | value from file | No |
| PowerShell 5.1 `$env:X=''` | absent | **value from file** | **No** |
| PowerShell `[Environment]::SetEnvironmentVariable(X,'','Process')` | absent | **value from file** | **No** |
| cmd `set X=` | absent | **value from file** | **No** |
| Git Bash `X="" python` | `''` | `''` | Yes |
| .NET `ProcessStartInfo.EnvironmentVariables[X]=''` | `''` | `''` | Yes |
| Python `os.environ[X]=''`, same process | n/a | `''` | Yes |
| ...then a child started with inherited environment | absent | **value from file** | **No** |
| ...then a child started with `env=dict(os.environ)` | `''` | `''` | Yes |
| `PYTHON_DOTENV_DISABLED=1` (from PowerShell, and from Python) | absent | absent | Yes |

- **INFERRED:** `os.environ[X]=''` may be lost in uvicorn reload or worker child processes. U3 must use one process with no reload. `run_server.py:11` uses `reload=True` and port 8000, so it must not be used.
- **VERIFIED (existence only, no values):** `POSTGRES_URI`, `PYTHON_DOTENV_DISABLED`, `GOCARE_TRACING`, `LANGSMITH_TRACING_V2`, `PGHOST`, `PGSERVICE`, `PSYCOPG_IMPL`, `WEB_CONCURRENCY`, `UVICORN_ENV_FILE`, `UVICORN_RELOAD` and `UVICORN_WORKERS` are not set at User, Machine or this session's Process level.

## 3. Precedence

1. A variable **present** in the process, even if empty, wins over `.env` (`dotenv/main.py:107-111`). VERIFIED.
2. A variable **absent** from the process is filled from `.env`. VERIFIED.
3. `PYTHON_DOTENV_DISABLED` set to `1/true/t/yes/y` makes `load_dotenv` return before opening the file (`dotenv/main.py:25-32, 367-371`). VERIFIED.
4. That switch does **not** affect `dotenv_values` (`dotenv/main.py:387`), which pydantic-settings uses (step 8). Launching from a folder with no `.env` avoids that read. VERIFIED in source; effect on this project INFERRED.
5. LangSmith checks `LANGSMITH_TRACING_V2` before `LANGCHAIN_TRACING_V2`, and both before `*_TRACING` (`langsmith/utils.py:120, 416-421`). `env.py` does not set the first. VERIFIED.

## 4. Recommended isolated launch (PROPOSED)

A launcher script in the scratch folder, run by the `.venv` Python, with a new empty scratch folder as working directory. No project file or `.env` changes. It sets everything **before** importing the project.

| Layer | Setting | Effect |
|---|---|---|
| A. No `.env` | `PYTHON_DOTENV_DISABLED=1`; working directory without `.env` | Neither `.env` reader finds the file |
| B. Empty URI | `os.environ["POSTGRES_URI"]=""` in the same process | Holds even if layer A fails |
| C. No driver | `sys.modules["psycopg"]=None` | `HAS_POSTGRES=False`, so `server.py:64` cannot take the PostgreSQL branch |
| D. App settings | `GOCARE_DEMO_MODE=1`, `GOCARE_ENV=dev`, `GOCARE_RUN_REPORTS=0` | As approved |
| E. No tracing | `GOCARE_TRACING=0`, `LANGSMITH_TRACING_V2=false` | Closes the gap in §3 item 5 |
| F. Outbound guard | Audit hook refusing and recording non-loopback Python sockets | Evidence on outbound calls. **Does not cover libpq (§6)** |
| G. Server | `uvicorn.run(app, host="127.0.0.1", port=8001, reload=False, workers=1)`, no `env_file` | One process, loopback only |

- **Layer C evidence (VERIFIED by import-only probe):** with `sys.modules["psycopg"]=None` the imports at `server.py:30-31` raise `ModuleNotFoundError`, an `ImportError`. `PSYCOPG_IMPL=binary` also gives `ImportError`, because `psycopg_binary` is not installed.
- **Other drivers (VERIFIED by name search of `.venv`):** `asyncpg`, `pg8000`, `psycopg2` and `aiopg` are not installed. SQLAlchemy is, but it needs a driver to reach PostgreSQL. No non-test backend module other than `server.py` imports a PostgreSQL client.
- **Consequence:** the run uses project defaults, not the developer's `.env` values (for example `PROMPT_VERSION`, `CORS_ORIGINS`, log level). Record this with any U3 result.
- **Approval:** layers A, C, E, F and the launcher go beyond the approved configuration, so they need owner approval.

## 5. Safe verification (PROPOSED, not run)

None of these starts uvicorn, opens a port, sends HTTP or connects to a database. Each runs in its own process with layers A-F. Print only EMPTY / NOT_EMPTY and type names, never values.

| Check | Method | Pass condition |
|---|---|---|
| V1 config | Import `ai_service.src.agentic.config`, build `AppConfig.from_env()` | URI EMPTY; `demo_mode` True; environment `dev`; run reports off; tracing off; no `.env` opened (audit hook on `open`) |
| V2 driver | Import `graph.server` | `HAS_POSTGRES` False; `psycopg_pool` not bound |
| V3 selection | Replace `create_main_graph` with a stub and set a recording pool that raises a `BaseException` subclass; call `GraphServer(config).initialize()` | Checkpointer type is `MemorySaver`; recorder not called; no `getaddrinfo` or `connect` recorded, except asyncio's own loopback pair |
| V4 positive control | As V3, with `HAS_POSTGRES=True` and a placeholder URI on a `.invalid` host | Recorder **is** called, and nothing else. Shows V3 can fail |
| V5 app import | Import `ai_service.main` without starting it | Imports cleanly with the driver blocked |

- The recorder must raise `BaseException`: the dev fallback would swallow an `Exception` (`server.py:68`).
- V2-V5 import the logger, so each creates one git-ignored file in `log/`. V1 does not import it.
- Use `-B` so no `__pycache__` files are written.
- Precedent: `test_test_db_isolation.py` uses a recording pool and placeholder `.invalid` URIs. That suite was not run here.

## 6. Residual risks and limitations

1. **Configuration inspection alone cannot prove no database connection occurs.** It shows what will be selected. Layer C removes the known driver from that process, which is stronger, but a live run is still unobserved.
2. **A Python socket guard cannot see libpq.** psycopg connects inside the C library (`psycopg/generators.py:75`; `pq_ctypes.py:122`). My earlier proposal to block port 5432 with a socket guard was therefore insufficient. E-5A's `no_network` guard has the same limit. Layer C is the essential control.
3. **Sampling TCP connections** by process ID during U3 is useful supporting evidence but can miss short connections.
4. **Blocking the driver** departs from a normal launch. It does not change which checkpointer an empty URI selects (INFERRED from `server.py:64-74`); V3 and V5 are needed to confirm.
5. **The logger** still writes to `log/`. `config.validate()` may create the data and database folders if missing (`config.py:383`, `ensure_directories`).
6. **RAM** is volatile (1.224 to 4.676 GB in my readings this morning). The 3 GB gate must be rechecked immediately before launch.

**UNKNOWN**
- Whether `.env` contains `POSTGRES_URI`, `GOCARE_TRACING` or `LANGSMITH_TRACING_V2` (not opened).
- Whether any earlier launch on this machine connected to the local PostgreSQL service.
- Live outbound behaviour of a demo-mode process.
- All U3 restart and recovery behaviour.

## 7. Corrections to earlier records (not edited)

| Record | Statement | Correction |
|---|---|---|
| Phase 0 report §3.3 | `POSTGRES_URI=""` in the launch environment prevents any `.env` value being used | True only if the empty value reaches Python (§2) |
| U3 report §2 row 4 | Launch environment "Prepared"; process variables override `.env` | Same gap |
| Preflight of 22 Nov (chat) | Git Bash behaviour untested; socket guard on 5432 proposed | Git Bash keeps the empty value (§2); the guard is insufficient (§6 item 2) |

## 8. What was done
- Source and installed-package reading.
- Short Python probes in the scratch folder, started from PowerShell, cmd and Git Bash. They used synthetic names, imported no project module, and opened no connection. The driver probe imported psycopg only; it recorded 0 Python socket events (a limit: see §6 item 2).
- Existence-only checks of environment variable names, and a port 8001 check (0 connections).
- **Not done:** no Backend or Frontend start, HTTP request, PostgreSQL or Firebase connection, or model call. The project `.env` and `frontend/.env.local` were not opened. No source, test, configuration or existing report was changed. U2, U3, U4 and U5 were not run.

Probe hashes (sha256, first 8): `child.py` `beafcb93`, `inproc.py` `e0bfea5d`, `driver.py` `c4fd6b78`, `synthetic.env` `38ece0dc`. The scratch folder is temporary and not backed up. This report is not in any backup.

## 9. Next decision (owner)
Approve or change the §4 launcher, and approve running V1-V5 as part of a new six-condition preflight. U3 execution needs separate approval after that.
