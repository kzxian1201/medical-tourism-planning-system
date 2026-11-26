# SEC-02: PostgreSQL dependency, read-only assessment

Date: 2026-11-20 (local; folder dated as instructed).

Method: repository text search, source reading, OS read-only queries (`netstat`, service metadata, firewall rule listing) and reading the PostgreSQL configuration files.

Not done:
- no database connection, no service start/stop/reconfiguration, no tests, no installs, no file changes other than this report;
- `.env` was **not read** (standing owner rule), so the configured `POSTGRES_URI` value, if any, is unknown.

Clarified 2026-11-20 (owner follow-up, read-only): §1, E17, E21, new E22, new §3a, §4 (service row), §6 and §7 were reworded. No new system inspection was performed for the clarification.

## 1. Executive summary
- GoWell MY uses PostgreSQL for **one optional purpose: the LangGraph checkpoint store** (`AsyncPostgresSaver`). It is enabled only when `POSTGRES_URI` is set. Development and the demo run on the in-memory checkpointer, and production refuses to start without PostgreSQL.
- A second, not-deployed use exists: the Wave-0 **retry-ledger migration** (`ai_service/migrations/retry_ledger/*.sql`), tested only on disposable databases.
- The repository contains **no real host**. The only URIs are test placeholders on `.invalid` hosts. The connection target comes solely from `POSTGRES_URI` at runtime.
- **Ordinary tests and the evaluation runners do not need PostgreSQL.** PostgreSQL tests are opt-in via `GOCARE_TEST_POSTGRES_URI` and skip otherwise. A two-layer guard blocks accidental use of a developer database.
- **No dependency on PostgreSQL 18 specifically.** The 18 Nov validation used a throwaway 18.1 cluster built from the installed binaries on `127.0.0.1:55432`, and an earlier run used PostgreSQL 16. No version pin exists.
- The installed **`postgresql-x64-18` Windows service** (auto-start, port 5432) is **not required for ordinary development or deterministic offline evaluation**.
  - PostgreSQL itself remains an **optional development capability** (via `POSTGRES_URI`) and, under the current configuration, a **required production checkpoint backend**. The production requirement is for *a* PostgreSQL server, not this installed service in particular.
- **No active GoWell MY connection** to the installed service was observed during the assessment:
  - no TCP connection to 5432 existed at inspection time (E17);
  - the documented disposable recipe uses a separate cluster on port 55432 (E13).
  - This does **not** establish that no other local application uses the service; that is unknown (§6).
- The 16 log files that report "Using Postgres checkpointer" (E16) do not show which server was used:
  - the 18 Nov entries coincide with the documented disposable-cluster runs;
  - the target of the 11-12 Nov entries is **unknown**, so they neither prove nor exclude use of the installed service.
- Network exposure is assessed as four separate layers (§3a):
  - **listener:** all interfaces;
  - **pg_hba:** loopback-only authentication;
  - **Windows Firewall:** NOT FULLY VERIFIED;
  - **external reachability:** not tested.
  - No conclusion about external reachability is drawn.
- Separate observation: the backend previously listening on `127.0.0.1:8000` had exited before this assessment checked it (E22). Its cause is unknown, and no evidence links it to PostgreSQL.

## 2. Evidence
| # | Evidence | Location |
|---|---|---|
| E1 | `postgres_uri: str = ""`; set from env `POSTGRES_URI`; `validate(require_postgres=…)` reports a missing `POSTGRES_URI` | `ai_service/src/agentic/config.py:158`, `:342`, `:348-366` |
| E2 | Production fails fast without the driver or `POSTGRES_URI`; no-op outside production | `ai_service/src/agentic/graph/checkpointing.py:57-66` (docstring `:9-11`) |
| E3 | Optional import of `AsyncPostgresSaver` and `psycopg_pool`; `HAS_POSTGRES` flag | `ai_service/src/agentic/graph/server.py:28-34` |
| E4 | Pool `conninfo=uri`, `min_size=1`, `max_size=5`, `autocommit`; **`saver.setup()` creates/migrates checkpoint tables on startup** | `server.py:46-57` |
| E5 | URI set → PostgreSQL; on failure: production raises, dev falls back to in-memory with a logged exception; no URI → in-memory | `server.py:59-75` |
| E6 | Environment selection: `GOCARE_ENV`, legacy `ENV`, default `dev` | `ai_service/src/agentic/env.py:45-53` |
| E7 | Drivers pinned: `langgraph-checkpoint-postgres==3.0.4`, `psycopg==3.3.2`, `psycopg-pool==3.3.0` | `requirements.txt:21,25-26` |
| E8 | Test isolation layer 1: `POSTGRES_URI` forced to `""` before the package loads; opt-in name `GOCARE_TEST_POSTGRES_URI` | `ai_service/test/conftest.py:20-32` |
| E9 | Layer 2: `GraphServer.initialize` wrapped; a PostgreSQL URI without opt-in raises `UnisolatedDatabaseAccess` | `ai_service/test/conftest.py:34-` ; `ai_service/test/agentic/test_test_db_isolation.py:1-12` |
| E10 | Placeholder URIs only (hosts `sentinel.invalid`, `other.invalid`) | `test_test_db_isolation.py:33-34`; `test_pytest_collection_config.py:200` |
| E11 | Opt-in PostgreSQL tests (skip without `GOCARE_TEST_POSTGRES_URI`) | `test_db01_postgres_process_restart.py` (`:24`), `test_r2b_persistence_and_api.py`, `test_r3_s1_redo_session.py`, `test_wave0_1c_retry_ledger_migration.py` (`:20-21`) |
| E12 | Retry-ledger migration + rollback (not executed in this assessment) | `ai_service/migrations/retry_ledger/0001_create_retry_ledger.sql`, `0001_rollback.sql` |
| E13 | Disposable recipe: throwaway 18.1 cluster via installed `initdb`, trust auth, `listen_addresses=127.0.0.1`, port **55432**, DB `gocare_disposable_test`, "no existing cluster, service or application data touched" | `docs/progress/wave0-phase0-status-2026-11-18.md:7-12` |
| E14 | Earlier opt-in run on a throwaway **PostgreSQL 16**: 428 passed, 8 xfailed | `docs/progress/stage-a-test-entry.md:57` |
| E15 | Architecture: checkpoints "MemorySaver (dev, demo) / AsyncPostgresSaver (if POSTGRES_URI)", "PostgreSQL … required in production" | `docs/architecture/architecture-overview.md:33`, `:80` |
| E16 | Runtime logs: 60 log files report "Using in-memory checkpointer", 16 report "Using Postgres checkpointer" (11 Nov ×5, 12 Nov ×1, 18 Nov 14:16-14:23 ×10) | `log/*.log` (grep of checkpointer lines only) |
| E17 | No TCP connection to `:5432` from any process at inspection time (a point-in-time observation, not a history of use) | `netstat -ano` |
| E18 | Service `postgresql-x64-18`: Running, StartMode Auto, binary `C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe`, data dir `C:\Program Files\PostgreSQL\18\data`, listener PID 11708 on `0.0.0.0:5432` and `[::]:5432` | Win32_Service, `netstat` |
| E19 | `postgresql.conf:60` `listen_addresses = '*'`, `:64` `port = 5432` | service data dir |
| E20 | `pg_hba.conf` rules: `local` + `host` for `127.0.0.1/32` and `::1/128` only, all `scram-sha-256` (incl. replication); no non-loopback rule | service data dir |
| E21 | Windows Firewall: all profiles enabled; DefaultInboundAction reported as `NotConfigured`; no rule found whose port filter matches local TCP 5432 or whose application filter matches the PostgreSQL program. Status: **NOT FULLY VERIFIED** | `Get-NetFirewallProfile`, `Get-NetFirewallPortFilter`, `Get-NetFirewallApplicationFilter` |
| E22 | Separate observation: the backend that listened on `127.0.0.1:8000` (PID 24100 in earlier checks the same evening) was no longer running when this assessment checked (`Get-Process` found no such PID; no `:8000` listener). It was not stopped or restarted by this assessment. **Cause unknown**; there is no evidence linking it to PostgreSQL (the backend used no PostgreSQL connection at inspection time, and its startup log was not identified) | `netstat -ano`, `Get-Process` |

## 3. Connection architecture
```
backend (FastAPI lifespan) → GraphServer.initialize()
   POSTGRES_URI set & driver present → AsyncConnectionPool(conninfo=POSTGRES_URI, 1..5)
                                      → AsyncPostgresSaver.setup()  (creates checkpoint tables)
   otherwise / dev failure            → MemorySaver (in-memory, lost on restart)
tests → POSTGRES_URI="" (conftest) ; opt-in: GOCARE_TEST_POSTGRES_URI → tests set POSTGRES_URI themselves
evaluation runners (rag_v1*, agent_arch, agent_eval) → no PostgreSQL (SQLite KB copy; pytest under conftest isolation)
```

| Host class | Referenced in repo? | Notes |
|---|---|---|
| `localhost` / `127.0.0.1` | only in documentation of the disposable cluster (`127.0.0.1:55432`, E13) | no code default |
| `::1` | no | — |
| other hosts | only `.invalid` test placeholders (E10) | real target = runtime `POSTGRES_URI` (not inspected) |

## 3a. Installed service: network exposure layers (kept separate)
| Layer | Observed | Status | What it does **not** show |
|---|---|---|---|
| Listener configuration | `listen_addresses = '*'`, port 5432 (E19); listening on `0.0.0.0:5432` and `[::]:5432` (E18) | VERIFIED (file + netstat) | whether any remote host can connect |
| pg_hba authentication | `host` rules only for `127.0.0.1/32` and `::1/128`, scram-sha-256; no non-loopback rule (E20) | VERIFIED for the main file (include files / `postgresql.auto.conf` not checked) | whether a TCP connection can reach the server; it only limits who can authenticate once connected |
| Windows Firewall policy | no matching inbound rule for TCP 5432 or the PostgreSQL program; DefaultInboundAction `NotConfigured` (E21) | **NOT FULLY VERIFIED** (rule listing only; effective policy, group policy and third-party firewalls not inspected) | that inbound traffic is blocked; `NotConfigured` alone is not proof of external inaccessibility |
| Actual external reachability | not tested (no scan, no connection attempt) | **UNKNOWN** | — this assessment claims neither that the port is reachable nor that it is unreachable |

## 4. Development and test dependencies
| Context | Requires PostgreSQL? | Basis |
|---|---|---|
| Backend development / demo | **No** (in-memory default; optional via `POSTGRES_URI`) | E1, E5, E15 |
| Production | **Yes** (fail-fast) | E2, E5 |
| Ordinary automated tests | **No**; actively isolated | E8, E9 |
| Opt-in persistence/restart/retry-ledger tests | Yes, a **disposable** database via `GOCARE_TEST_POSTGRES_URI` | E11, E13 |
| Evaluation runners | **No** | runner sources; AE-14 is the only scenario that needs PostgreSQL (skips) |
| Local service `postgresql-x64-18` | **Not required** for ordinary development, ordinary tests or deterministic offline evaluation. Its installed binaries were used to create a separate disposable cluster (E13); the running service itself is not part of any documented GoWell MY flow. No active GoWell MY connection to it was observed (E17); use by other local applications is unknown | E13, E16, E17 |
| Python drivers | required at install (pinned in `requirements.txt`) but imported optionally | E3, E7 |

## 5. Is PostgreSQL 18 specifically required?
**No evidence that it is.** No server version is pinned or checked in code, requirements or docs. Validation runs used 16 (E14) and 18.1 (E13). The client libraries' minimum supported server versions were **not verified** in this assessment.

## 6. Unknowns and limitations
- Whether `.env` sets `POSTGRES_URI`, and to which host, is unknown (not read by rule). The running backend had exited before its own startup log could be matched; recent log lines are mostly test runs.
- Whether any non-GoWell application uses the 5432 service is unknown; its databases and roles were not listed, because that would need a connection.
- Windows Firewall status is **NOT FULLY VERIFIED**: only rule listings were read. The effective inbound policy, group-policy and third-party firewalls were not inspected, and no port scan was performed. `DefaultInboundAction NotConfigured` is not, on its own, treated as proof of external inaccessibility; equally, nothing here shows that the port is externally reachable.
- The PostgreSQL server targeted by the 11-12 Nov "Using Postgres checkpointer" log entries is unknown.
- The cause of the backend exit (E22) is unknown.
- `pg_hba.conf` and `postgresql.conf` were read as files; include files and runtime overrides (`ALTER SYSTEM`, `postgresql.auto.conf`) were not checked.

## 7. Recommendations
**Safe to consider (no system change):**
- Treat PostgreSQL as optional for the 30 Nov demo; the demo path is in-memory (E15).
- When an AE-14 re-run is authorised, reuse the documented disposable-cluster recipe on `127.0.0.1:55432` (E13) rather than the 5432 service.
- Document in the README that `POSTGRES_URI` triggers `setup()` table creation on startup (E4), so developers don't point it at a shared database.
- The owner can check, without exposing a value, whether `.env` defines `POSTGRES_URI` (key presence only).

**Requires owner approval:**
- Change the 5432 service to `listen_addresses = 'localhost'`. It currently listens on all interfaces; `pg_hba` limits authentication to loopback, but that is a separate layer from the listener and firewall (§3a). This is a service reconfiguration and restart.
- Verify the effective Windows Firewall inbound policy for TCP 5432 (owner-run, read-only, e.g. `Get-NetFirewallProfile -PolicyStore ActiveStore`), before relying on it.
- Change the service StartMode from Auto to Manual, if nothing else depends on it.
- A disposable-cluster run for AE-14 / DB-01 (resources ≥ 2 GB free).
- Any production deployment decision (managed PostgreSQL, TLS, credentials).

**Not recommended without further investigation:**
- Stopping, uninstalling or reconfiguring the 5432 service before confirming no other application uses it (unknown above).
- Pointing `POSTGRES_URI` at the 5432 service for development: `setup()` writes tables, and the database's other contents are unknown.
- Adding firewall rules or exposing the port.
- Assuming the PostgreSQL 18 features matter: compatibility with older servers is plausible (16 was tested) but was not verified against the libraries' requirements.
