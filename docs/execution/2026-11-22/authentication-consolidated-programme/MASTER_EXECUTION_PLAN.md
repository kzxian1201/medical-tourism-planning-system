# Consolidated master execution plan

2026-11-22. Branch `overhaul/2026-11`, HEAD `045948d58f3f1e7f8ed00691c3f33bd38402a20e` plus uncommitted work. **Approval package. Nothing is implemented; no Wave is authorized.**

`../authentication-master-execution/MASTER_EXECUTION_PLAN.md` and its Wave 0.1 addendum stay as history and detail. Where this plan differs, the difference is named here. Decisions: `CONSOLIDATED_OWNER_DECISION_REGISTER.md`. Findings: `KNOWN_GAPS_AND_RISKS.md`.

## 1. State at review

| Item | Value |
|---|---|
| Git | 0 staged, 61 modified, 267 untracked, 10 commits not on the remote branch |
| Source against the architecture review | Unchanged (`git diff` hash `e27652431d83b0f4`) |
| RAM | **1.976 GB free: below the 3 GB gate** |
| Disk | C: 176 GB, E: 182 GB |
| Ports | 8000, 8001, 3000, 2024, 8123, 55432 idle. 5432 and 8080 belong to others; not contacted |

**Read:** all Wave 0 and 0.1 records; the eight architecture documents; WS-01 and WS-01A to WS-01D records; the AppContainer loopback review in full and the first AppContainer assessment in outline only; RD-14; the current authentication, session, streaming, checkpoint, prompt, logging, environment, CI and frontend session code; installed FastAPI, Starlette, uvicorn, LangChain and LangGraph sources where the plan depends on them. `.env` files, the knowledge base, `log/` contents and `.langgraph_api/` contents were not opened.

## 2. Consolidated architecture

### 2.1 Request path (FastAPI)

```mermaid
flowchart LR
  R[Request] --> S[Size limit] --> A[Verify Firebase token]
  A -->|401 / 503| X[JSON error, no stream]
  A --> M[Body user_id check]
  M -->|403| X
  M --> O["Registry: (verified UID, session id)"]
  O -->|404, uniform| X
  O --> L[Session lock]
  L -->|409| X
  L --> ST[StreamingResponse] --> G[R3 / S1 / graph on internal thread id]
  G --> C[Close run, bounded wait] --> U[Release lock]
```

| Part | Design | Decision |
|---|---|---|
| Identity | `ai_service/src/auth/`, imports nothing from `agentic`. Immutable `VerifiedIdentity`. Plain (thread-pool) dependency. Any failure denies; keys unavailable is 503 | OD-01, 02, 08 approved |
| Emulator variable | Refused at start, after `.env` is loaded, and on every verification | OD-08 approved |
| Contract | Absent or null `user_id` uses the verified UID; equal accepted; different or empty 403; nested ignored | OD-10, OD-R9 approved |
| Ownership | Registry H; random internal thread id, never accepted, returned or logged; `POST /sessions`; uniform 404 before any checkpointer call | OD-04, 05, 07 approved; OD-06 open |
| Dependency chain | The lock depends on the resolved session, which depends on identity; no independent dependency may run first (V-21) | PROPOSED |
| Lock | In process; before the response; 409; run closed before release (NF-15). **Not distributed.** A PostgreSQL advisory lock is a deployment dependency, outside this programme | OD-11 open |
| Lifecycle | Tombstone, checkpoints, registry, Firestore, Auth user | OD-12, 13 open |
| Unchanged | R3, S1, R7a, finalization, recovery, budget and evidence code | - |

### 2.2 Coverage of operations

Create, new run, free text, HOLD, select, redo, resume, reapproval, finalize, closing read, delete session, delete account. All current API graph access is in functions reached only from `/chat/stream` (`main.py:454, 480, 489, 507, 530, 552, 571, 586, 663, 683, 727`). No read or list endpoint exists, and none is added. No Next.js API route exists.

### 2.3 Boundaries outside FastAPI

| Entry | State | Plan |
|---|---|---|
| LangGraph Studio | Separate server, no authentication, own state on disk (NF-16) | AUTH-OD-23 |
| `run_demo()` | Local command, fixed thread, live models | Documented; not an API |
| `run_server.py` | Same app, loopback, `reload=True` | Covered by the app |
| PostgreSQL direct access | Database credentials bypass the API | Out of scope (SEC-02, AUTH-OD-15) |
| Firestore | Owner-only rules; documents are client-writable and are **not** ownership evidence | Unchanged |

## 3. Waves

A Wave exits only with recorded evidence. "Stop" means wait for the owner.

### Wave 1 Authentication foundation (not connected to live routes)

- **Steps:** start backup; resolver (section 5), **stop if anything differs**; re-read installed SDK source (V-8, V-18); install if approved; implement; tests; negative controls.
- **Needs:** OD-24, 25, 26, provisional 03.
- **Exit:** AT-01 to AT-06, AT-08, AT-21, AT-22 and the authentication part of AT-23, at component level; NC-1, NC-2, NC-10.
- **After it the API is still unprotected,** and every record says so.

### Wave 2 Ownership and isolation (single cutover)

- **Stop before wiring live routes.**
- **Steps:** registry and startup pairing; protected router; contract; `POST /sessions`; internal thread ids; hashed references in `main.py` and `callbacks.py`; body limit and session cap; frontend client and session creation; test fixtures; Studio decision.
- **Needs:** OD-06, 09, 27; 16 (two limits); 23 for the claim.
- **Exit:** AT-07, AT-09 to AT-20, AT-24 to AT-26, AT-32 and AT-33 (part), AT-34 (fields), AT-44, AT-45, AT-47 to AT-49 (part); NC-3, 4, 5, 8, 9; route inventory; existing suites with every difference explained; B3 run by the owner.
- AT-20 uses at least 100 identifiers, and any creation race at least 50 iterations (OD-R8).

### Wave 3 Concurrency and streaming

- **Steps:** lock; 409; explicit closing of the run and the body; bounded wait; fail busy; frontend 409 message.
- **Needs:** OD-11, 28.
- **Exit:** AT-28 to AT-30, AT-51; the lock and 409 parts of AT-24, AT-25, AT-44; **AT-52 (new): a disconnect during a node and during `send` leaves no checkpoint write after release**; NC-6, also with the closing step removed.
- **Not claimed:** safety across workers.

### Wave 4 Account lifecycle and deletion

- **Stop before deletion code.**
- **Steps:** test `adelete_thread` on synthetic MemorySaver threads, including subgraph namespaces (V-6); session deletion; account deletion; tombstone; audit; frontend order and true status.
- **Needs:** OD-12, 13 (tombstone), 22; Wave 3.
- **Exit:** AT-31, AT-36 to AT-43; NC-7. Synthetic identities; fake Firebase and Firestore in frontend tests.
- **BLOCKED now:** PostgreSQL variants (V-1), real Firebase deletion.

### Wave 5 Privacy and environment

- **Steps:** prompts; logs (NF-18 scope per decision); strict environment values and `LANGSMITH_TRACING_V2` (NF-17); CORS; documentation routes; remaining limits; Studio guard if S-b; README and the `main.py:746` comment.
- **Needs:** OD-16, 19, 20 (and the owner's `.env` value check).
- **Exit:** AT-23, AT-32 to AT-35, AT-47, AT-49; new tracing test. Prompt behaviour with live models stays NOT_TESTED.

### Wave 6 Regression and evaluation

- **Stop before starting.**
- **Steps:** re-run v1.1 unchanged (**AE-17 will still read KNOWN_FAIL there by construction**); build v1.2 with AE-17 rebound and AE-20 to AE-29; full suites in batches; criterion matrix.
- **Five separate reports:** unit; integration; security acceptance; Agent Evaluation; manual or independent review.
- **Exit:** AT-50; hard gates of acceptance matrix section 13.3; historical hashes unchanged.
- AE-16 becomes PASS only in v1.2, and only from AT-28 to AT-30. AT-27 stays deferred, AT-46 not applicable, AT-06 conditional.

## 4. File-change estimate

`agentic/` is `ai_service/src/agentic/`. Line counts are INFERRED estimates of changed or added lines, not limits.

| Wave | New source | Changed source | New tests | Existing tests | Lines (source / tests) |
|---|---|---|---|---|---|
| 1 | 5: `ai_service/src/auth/{__init__,identity,settings,firebase_verifier,dependency}.py` | 1: `requirements.txt` (one line) | 4: `auth_support`, `test_auth_settings`, `test_auth_verifier`, `test_auth_dependency` | 0 | 350 / 600 |
| 2 | 2: `agentic/session_registry.py`, `frontend/lib/backendClient.ts` | 10: `main.py`, `graph/server.py`, `callbacks.py`, `models/api.py`, `contract.schema.json` and `contract.ts` (generated), `useMedicalAgent.ts`, `SessionContext.tsx`, `plan/index.tsx`, `plan/history.tsx`; plus 1 deletion (`langgraph.json`) if S-a | 5: `test_auth_api`, `test_session_ownership`, `test_thread_isolation`, `test_route_inventory`, `auth_client.test.mjs` | `conftest.py`, B3, and up to the 27 files found by search | 550 / 1,200 |
| 3 | 1: `agentic/session_lock.py` | 2: `main.py`, `backendClient.ts` | 1: `test_session_lock` | 0 expected | 200 / 450 |
| 4 | 1: `agentic/audit.py` | 4: `main.py`, `session_registry.py`, `SessionContext.tsx`, `profile/index.tsx` | 2: `test_lifecycle`, `account_deletion.test.mjs` | 0 expected | 350 / 650 |
| 5 | 0 | up to 15: `medical_subgraph`, `travel_subgraph`, `graph.py`, `env.py`, `main.py`, `callbacks.py`, `models/api.py`, 7 tool files of NF-18, `README.md` | 3 | Prompt, environment and run-report tests | 250 / 400 |
| 6 | 0 | `docs/gap-register.md`, after acceptance | v1.2 dataset, builder, runner, results, `test_agent_eval_v1_2` | 0 | - / 700 |

**Differences from the earlier register:** 16 test files run start-up and need a project id; CI is not edited, because a fixture supplies it (NF-19); `langgraph.json` may be deleted; AT-52 and the tracing test are new; the tool-file scope in Wave 5 is larger.

**Never changed:** `.env*`, knowledge base, retry-ledger migrations, frozen evaluation files, `security-assessment/`, `authentication-architecture/`, `authentication-master-execution/`, backups, Firestore rules.

## 5. Dependency resolution plan (after AUTH-OD-26; not run)

1. Record the installed set of the project `.venv` (read only) as the baseline.
2. New scratch folder and virtual environment from the same Python 3.11.9.
3. Resolve with wheels only, so that no package build script runs, with the baseline as constraints:

```
<scratch venv python> -m pip install --dry-run --report <scratch>/resolve.json --only-binary=:all: \
  -r requirements.txt firebase-admin==7.8.0 -c <scratch>/baseline.txt
```

4. If that fails, repeat **without** constraints only to list which packages would change, then **stop and report**.
5. Record every added package, version, hash, licence and size; check each new name against PyPI project data.
6. Install into the **scratch** environment; `pip check`; check that K1 initialises offline with no credential (V-14), memory and import time (V-15), and that K1 reads no client-certificate setting (V-18). These are tests: the RAM gate and T1 rules apply.
7. Re-read the installed SDK for the facts in Wave 0.1 section D.
8. Project `.venv`: install only after step 6 passes, and only the recorded set with hashes. Any change to an installed package stops the Wave.

Expected additions (INFERRED from the SDK's declared requirements): CacheControl, PyJWT, gRPC, google-api-core, google-cloud-core, -firestore, -storage, h2 and their dependencies. Versions UNKNOWN.

## 6. Test isolation plan

Depends on AUTH-OD-24. No approved OS-level isolation is available.

| Control | T1 component | T2 application |
|---|---|---|
| Scratch working folder, `--basetemp`, JUnit outside the repository | Yes | Yes |
| Clean environment (allow-list) | Yes | Yes, plus the project's test variables |
| `.env` not loaded | No `agentic` import; `PYTHON_DOTENV_DISABLED=1` | `PYTHON_DOTENV_DISABLED=1` and a working folder without `.env` (covers both readers; effect INFERRED, checked first) |
| `psycopg` blocked | Yes | Yes; tests that need the import are listed and reported |
| Plugin autoload off | Yes | Off, with only the needed plugins loaded by name |
| `conftest.py` | `--noconftest` | Used: its database guard stays active |
| Socket guard | Detects Python sockets only; **evidence, not a boundary** | Same |
| Models | None | Scripted agents or existing fakes; dummy key |
| Repository check before and after | Status, diff hash, listing of `log/` and evaluation results | Same; the known new `log/` file is reported |

- Firebase: keys generated in memory; the certificate request is stubbed at the `requests` adapter; project `demo-gowell`; identities `uid-A`, `uid-B`.
- T3 claims, AT-27 and other PostgreSQL variants: **BLOCKED**, unless the owner chooses AUTH-OD-24 (d) or approves a disposable database.
- NC-10 runs in its own process.
- No skipped, blocked or unknown result is counted as passed.

## 7. Resources

| Item | Requirement |
|---|---|
| RAM | 3 GB free at the start of each batch; **1.976 GB now**. Full backend suite in file batches; no frontend build or B3 at the same time |
| Disk | Under 1 GB in scratch (INFERRED); about 8 MB per backup, as for the last one |
| Network | PyPI during section 5 only |
| Owner time | Decisions; `.env` value check; B3 run after Wave 2; stops in AUTH-OD-25 |
| Schedule | Eight days to 30 November. Suggested: Waves 1 to 3 before the demo, 4 to 6 after it, unless the owner prefers the whole programme |

## 8. Risks and rollback

Top five: isolation reading (CT-18); RAM (R-13); cutover close to the demo (R-14); dependency fit unknown (R-01); disconnect handling (NF-15). Full list: `KNOWN_GAPS_AND_RISKS.md`. Undo per Wave: `ROLLBACK_AND_RECOVERY_GUIDE.md`.

## 9. Standing limits

All prohibitions of instruction section 11 apply to every Wave: no real credentials, accounts or deletion; no PostgreSQL 5432; no live models; no staging, commit or push; no firewall, AppContainer, Docker or WSL change; no U3.

## 10. Authorization requested

The 19 decisions. AUTH-OD-24, 25, 26 and a provisional 03 are enough to start Wave 1. **Wave 1 has not been started.**
