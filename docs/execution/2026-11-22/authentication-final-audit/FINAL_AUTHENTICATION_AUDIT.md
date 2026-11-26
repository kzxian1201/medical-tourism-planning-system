# Final authentication and session security audit

2026-11-22, from 16:11. Branch `overhaul/2026-11`, HEAD `045948d58f3f1e7f8ed00691c3f33bd38402a20e` plus uncommitted work. **Audit only. No source, test, dependency, `.venv`, `.env`, service or data was changed. No test or probe was run** (RAM below the gate).

Labels: VERIFIED (read in current source or observed), SOURCE (read in the installed or published library source), DOCUMENTED (public metadata or documentation), INFERRED, UNKNOWN, NOT_EXECUTED, BLOCKED.

Package: `FINAL_OWNER_DECISION_REGISTER.md` (authoritative for decisions), `FINAL_SECURITY_ACCEPTANCE_MATRIX.md`, `FINAL_IMPLEMENTATION_MASTER_PLAN.md`, `FINAL_TEST_AND_ISOLATION_PLAN.md`, `FINAL_FILE_CHANGE_MANIFEST.md`, `FINAL_BACKUP_AND_ROLLBACK_PLAN.md`, `FINAL_KNOWN_GAPS_AND_RISKS.md`, `FINAL_EXECUTION_AUTHORIZATION.md`.

## 1. Verdict

| Question | Answer |
|---|---|
| Is the current system secure? | **No.** The backend identifies nobody; a client-chosen id opens, changes and finalizes a plan. Suitable only for one trusted local machine with synthetic data |
| Is the design ready? | **Yes, with four corrections made by this audit** (section 2) |
| Can implementation begin safely? | **Not at this moment.** It can begin after the authorization text, a new backup, and at least 3 GB free RAM for any install or test |
| Audit status | `AUDIT_COMPLETE_WITH_OWNER_DECISIONS_AND_RESOURCE_BLOCKERS` |

## 2. What this audit changed

| # | Earlier position | Evidence now | Result |
|---|---|---|---|
| 1 | AUTH-OD-26 recommended `firebase-admin` 7.8.0 and "stop if any installed package changes" | 7.8.0 requires `google-api-core>=2.44.0`, which requires `requests>=2.33.0`. The project pins `requests==2.32.5`. **The two parts of that recommendation contradict each other** (DOCUMENTED, PyPI metadata) | **Withdrawn. 7.4.0 recommended** (section 4.2) |
| 2 | NF-15: the risk is a disconnect during `send` | Too narrow. uvicorn resumes writers on connection loss, so that window is small. The larger problem is repeated cancellation that interrupts LangGraph's own cleanup (section 4.5) | **Corrected.** New design: the run owns the lock |
| 3 | "Interrupted run follows existing semantics" | A run interrupted during `medical_dept` leaves the session answering every free text with an error (NF-25) | **New finding and decision AUTH-OD-30** |
| 4 | Deletion is verified with `aget_tuple` | That read itself creates an empty entry for the thread in MemorySaver (NF-26) | **Verification method changed** |

Recommendation 1 was mine; I did not check the transitive requirement before giving it.

## 3. Baseline

| Item | Value |
|---|---|
| Git | 0 staged, 61 modified, 272 untracked before this folder; `git diff` hash `e27652431d83b0f4` (unchanged since the architecture review) |
| RAM | **1.568 GB at 16:11, 1.581 GB at 16:17. Gate failed.** Largest: a SonarLint Java process from the VS Code extension (1.3 GB), VS Code (about 1.9 GB over three processes), Chrome, this tool |
| Python | 3.11.9; 96 distributions in `.venv`; `firebase-admin` absent |
| Running | PostgreSQL service on 5432 (all interfaces), an unidentified Java listener on 8080, Ollama idle. No backend, frontend, Studio, emulator or disposable database. The machine was restarted at 09:59 today |
| Backups | Seven manifests pass in full: auth-impl 335, preserve-20261121 517, preserve-20261118 195, preserve-20261117 163, exec-20261120 31, ws01 15, eval 4. The P1 manifest uses section paths relative to the repository, so a plain check from its folder shows 113 "cannot open"; it is **not evidence of damage**, and was not otherwise re-verified |
| Backup coverage | **Incomplete.** The newest lacks the five Wave 0.1 appendices, the consolidated programme, this package, the knowledge base, and byte-exact copies of unmodified files (NF-13). **A new complete recovery backup is required before implementation** |

## 4. Findings by area

### 4.1 Authentication (current)
- No verifier, no `Authorization`, no `Depends` in non-test backend code; no `getIdToken` in the frontend (re-searched: VERIFIED).
- Body identity decides the profile: `main.py:635`. After Wave 2 no body value can override the verified UID (AT-09 to AT-11). Today every one can.

### 4.2 Firebase Admin SDK feasibility
Public PyPI metadata and SDK source text were read. Nothing was installed or executed; the resolver was not run.

| Release | Requirement that matters | Against the project | Result |
|---|---|---|---|
| 7.8.0 (2026-11-12) | `google-api-core>=2.44.0` -> `requests>=2.33.0`, `opentelemetry-api>=1.44.0` | `requests==2.32.5` pinned | **Conflict** |
| 7.5.0 to 7.7.0 | `cryptography<44.0.0` | 50.0.2 installed | **Would downgrade** |
| **7.4.0** (2026-04-09) | `google-api-core>=2.25.1`, no cryptography cap | 2.30.3 accepts `requests>=2.20`, protobuf `<8` | **No conflict found** |
| 7.0.0 to 7.3.0 | As 7.4.0 | - | No conflict found; older |

With 7.4.0 the expected additions (15) are: cachecontrol, msgpack, google-api-core 2.30.3, googleapis-common-protos, grpcio, grpcio-status, google-cloud-core, google-cloud-firestore, google-cloud-storage, google-resumable-media, google-crc32c, pyjwt, h2, hpack, hyperframe. Their lower bounds (`protobuf>=6.33.5`, `proto-plus>=1.26.1`, `google-auth<3`, `httpx==0.28.1`) match the installed versions. **The resolver must still confirm this (V-13).**

**Is 7.4.0 weaker?** The verification code is the same: `_token_gen.py`, `credentials.py` and `_http_client.py` are identical in 7.4.0 and 7.8.0 (SOURCE, zero differing lines). The other differences in the compared files are tenant-id validation (tenants are not used) and a Python version warning. No advisory is listed for either.

| Property | Finding | Label |
|---|---|---|
| Signature, `kid`, RS256, `aud`, `iss`, `sub` (string, 1 to 128) | Checked by the SDK | SOURCE |
| `exp`, `iat` | Checked through `google-auth` | SOURCE (installed) |
| `auth_time` | **Not checked**: wrapper | SOURCE |
| Emulator variable | **Skips signature, `kid` and algorithm checks**, read at every call: refuse at start and at every call | SOURCE |
| Unexpected types (`iat` text, payload not an object) | Can escape as `TypeError` or `AttributeError`: wrapper denies on any exception | SOURCE / INFERRED |
| Error text | One error includes the raw value passed as token: never log exception text | SOURCE |
| Caching | `cachecontrol` session for certificates; behaviour at expiry NOT_EXECUTED | SOURCE |
| Timeout | Default 120 s: set `httpTimeout` | SOURCE |
| Client-certificate lookup (NF-10, V-18) | Only for mTLS endpoint hosts, and the certificate URL host is an ordinary Google API host. **Answered from source** for the verification request | SOURCE |
| Revoked, disabled, deleted accounts | Need `check_revoked` and a real credential. Without it: valid until expiry | SOURCE |
| K1 (project id + anonymous credentials) | Accepted by type (`__init__.py:214`); undocumented; NOT_EXECUTED (V-14) | SOURCE |

### 4.3 Routes and entry points

| Entry | Protected by the plan? | Evidence |
|---|---|---|
| `POST /chat/stream` and every branch (new, HOLD, select, redo, resume, reapproval, finalize, closing read) | Yes, Wave 2 | All graph calls are behind it: `main.py:454, 480, 489, 507, 530, 552, 571, 586, 663, 683, 727` |
| `POST /sessions`, deletion routes | Yes | New |
| `/health` | Public by design, five pinned keys | `test_e5b_b1_demo_disclosure.py:27` |
| `/docs`, `/redoc`, `/openapi.json` | Off (AUTH-OD-16) | `main.py:86` |
| LangGraph Studio | **No**: another server | 4.8 |
| `run_demo()`, direct Python import, database credentials | No: local or privileged access | Documented limits |
| Emulator variable, `.env`-supplied Google variables | Refused | NF-02, NF-03 |
| Dependency override | Code only, test tree only | AT-47 asserts none in the application |
| `request.url` or path-based checks | **Must not be used**: Starlette 0.49.3 has Host and path advisories (NF-27). The application uses none today (searched) | VERIFIED / DOCUMENTED |

### 4.4 Session ownership
No change to model H. Ordering is provable from FastAPI source: router dependencies run before body-model validation and the endpoint; body bytes are read first (resource issue only). One rule is added: **the lock must depend on the resolved session** because FastAPI continues to later dependencies after a validation error in an earlier one (V-21).

### 4.5 Concurrency and streaming: NF-15 and AT-52

**Question: does closing the stream stop the graph, or only the connection?**
**Answer (SOURCE; NOT_EXECUTED): it requests cancellation of the graph, but completion of that cancellation before the response ends is not guaranteed.** It is neither "connection only" nor "stopped".

| Step | Evidence |
|---|---|
| 1. uvicorn (h11) reports ASGI 2.3, so Starlette listens for the disconnect and cancels its task group | `h11_impl.py:203`; `starlette/responses.py` |
| 2. The stream task is normally waiting **inside** the generator. A wait inside `send` is short-lived, because connection loss resumes writers | `h11_impl.py:103-124`; `flow_control.py:36` |
| 3. The cancellation reaches `astream_events`, which cancels the graph task and awaits it | `event_stream.py:1096-1105`; `base.py` uses `aclosing` |
| 4. **anyio repeats the cancellation on every loop cycle** while the task waits. Waiting on a task passes each cancel to it | `anyio/_backends/_asyncio.py:601-649` |
| 5. LangGraph's exit awaits a cleanup task directly, so a repeated cancel reaches that cleanup. LangGraph says so: it attaches the unfinished exit task to the error "to permit the API consumer to await it" | `langgraph/pregel/_loop.py`, `__aexit__` |
| 6. Cleanup waits for background tasks with `asyncio.wait`, which abandons them when cancelled. **Checkpoint writes are submitted without `__cancel_on_exit__`**, so they continue | `_executor.py`, `_loop.py:466-490, 1202, 1271` |
| 7. **Cancelling a node queues another write**: `commit()` records an ERROR write on `CancelledError` | `_runner.py`, `commit` |
| 8. Work in threads (`asyncio.to_thread`: airport cache, review-queue write) cannot be interrupted. It does not write checkpoints | `city_to_iata_code_tool.py:96, 217`; `db_write_tool.py:144` |
| 9. Disconnect before the generator starts: nothing runs, so anything released "in the generator" would leak | Starlette |

**Consequence.** Releasing a lock when the response ends (response subclass, `yield` dependency, or `finally` in the generator) can free the session while its checkpoint writes are still in flight. With MemorySaver each such write is short; with PostgreSQL it is real I/O. The earlier mitigation (`aclosing` plus a bounded wait) is weaker than it looked, because it runs inside the repeated cancellation.

**Corrected design (AUTH-OD-11, AUTH-OD-30).**
1. The gate takes the lock, then starts the run as a **server-owned task**; the response only reads its output.
2. **The lock is released by the run's completion**, never by the response.
3. A disconnect detaches the reader. Under the recommended AUTH-OD-30 the run continues to its next pause, within a hard time limit. A cancel (deletion, time limit, shutdown) is sent **once**, from outside the anyio scope, so cleanup is not interrupted.
4. If the run has not ended, the session stays busy (409). It fails closed.

AT-52 is therefore testable by construction. **Status: design resolved; NOT_EXECUTED.** One process only: an in-process lock proves nothing across workers.

**State after an interruption (NF-25: error path VERIFIED, resulting next node INFERRED, NOT_EXECUTED).** If a run is interrupted during `medical_dept` (for example a page refresh today), the checkpoint's next node is `medical_dept`. Free text then returns HOLD and `_paused_payload` raises `ValueError` (`main.py:176-192`), which the user sees as a generic error every time; a select says nothing is waiting; the page has no card, so no Regenerate button. The session cannot recover from the page. Interruption in `travel_dept`, `logistics_dept` or `finalize` shows the earlier pause again, which is safe: **approval is not bypassed.**

### 4.6 Account lifecycle: what can actually be deleted

| Data | Can be deleted with installed APIs? | Evidence |
|---|---|---|
| MemorySaver thread, all namespaces, writes and blobs | **Yes**: `adelete_thread` removes all three by thread id | `memory/__init__.py:511-530` SOURCE; NOT_EXECUTED |
| PostgreSQL thread | API exists, three tables; atomicity V-1 | `aio.py:329-350`; BLOCKED (no disposable database) |
| Registry, tombstone (memory) | Yes; lost on restart | PROPOSED |
| Firestore profile and sessions | Client only (owner rules); not atomic | `SessionContext.tsx:578-602` |
| Firebase Auth user | Client, after re-authentication | Same; the button passes no credentials (AF-15) |
| Storage photos | Not deleted; Storage disabled | WS-01A |
| `log/`, run reports | No API; contain ids and text | NF-18 |
| Backups, `.langgraph_api/`, model provider | Outside the application | - |

- A write after deletion recreates a thread (`defaultdict`): AF-17 confirmed in source. Deletion must hold the lock or have ended the run.
- **NF-26:** checking absence with `aget_tuple` recreates an empty entry (`memory/__init__.py`, read path). Check membership in the saver's storage in tests, or delete again after the check.
- Application code calls no deletion API today (re-searched).

### 4.7 Privacy and environment
- **NF-17 confirmed, and resolvable without reading any secret.** LangSmith order is `LANGSMITH_TRACING_V2`, then `LANGCHAIN_TRACING_V2`, then the `TRACING` pair. Only the first escapes `env.py:35-37`. Values are cached on first read. **Fix (Wave 5):** after `.env` loads, set all four to `false` unconditionally unless `GOCARE_TRACING` is on, and also call `langsmith.configure(enabled=False)`, which outranks the environment (`langsmith/utils.py`, `run_trees.py:163`; contextual overrides still outrank it). Whether your `.env` sets the variable: UNKNOWN.
- **NF-24 (new to this programme; PR-12, OD-I of 20 Nov):** `PlanEvaluator` creates a LangSmith client and publishes plan data independently of the tracing switch. No caller (re-searched).
- **NF-18 confirmed**: list in `FINAL_KNOWN_GAPS_AND_RISKS.md`.
- Prompts: medical and travel planner only (AF-13 confirmed). Streaming output sends stage names, tool names and chat tokens; no identifiers found in those events.
- Callbacks: `repr(error)` and the raw thread id in reports (AF-12 confirmed).
- `GOCARE_ENV` fallback confirmed (AF-19). Demo-mode parsing is already strict and is the pattern to copy (`config.py`).

### 4.8 LangGraph Studio

| Question | Answer | Label |
|---|---|---|
| Installed? | Global Python only (`langgraph-api` 0.7.99, CLI, in-memory runtime); not in `.venv` | VERIFIED |
| Running? | No listener on 2024 or 8123 | VERIFIED |
| HTTP exposure path? | Only when someone starts it; loopback by default; `--host` and `--tunnel` exist | SOURCE (Wave 0.1) |
| Bypasses FastAPI authentication? | **Yes**, it is a separate server with no authentication | SOURCE |
| Reads or mutates thread state? | Yes, its own threads | SOURCE |
| Shares storage with the API? | No shared store found | SOURCE; NOT_EXECUTED |
| `.langgraph_api/` historical? | Yes: 348.5 MB, all files dated 2026-04-10 | VERIFIED names, sizes, dates |
| Is removing the entry point necessary? | **Not for FastAPI's security. Necessary for the claim that the repository contains no unauthenticated path**, unless S-b is chosen | Conclusion |
| Can the files be preserved safely? | **Yes, if never loaded.** Starting Studio from this folder loads them (pickle). Removing `langgraph.json` also removes the ordinary way to load them | SOURCE |

### 4.9 Regression protection
R3, option matching, unknown cost, recovery rules, finalize guards and old-session reapproval live in code the plan does not edit, except that `main.py` step functions receive a resolved handle, and `_closing_event` gains one branch for NF-25 if approved. All are covered by existing suites listed in the acceptance matrix. Evaluation v1 and v1.1 files: nine hashes unchanged (checked earlier today; the tree is unchanged since).

## 5. Closure of the required items

| Item | Classification | Where |
|---|---|---|
| NF-15 | **Root cause determined from source; design corrected; NOT_EXECUTED** | 4.5 |
| AT-52 | **Specified in six parts with a negative control; NOT_EXECUTED** | Matrix |
| NF-16 | **Classified: historical, preserved, not opened.** Open only for a later deletion decision | 4.8, AUTH-OD-29 |
| NF-17 | **Confirmed; fix defined; owner can check the name in `.env`** | 4.7 |
| NF-18 | **Confirmed; scope needs AUTH-OD-19** | Gaps |
| CT-18 | **Resolved in principle by the audit instruction, section 6** (tests without external services may proceed under a documented offline boundary). The boundary is written (OEB-1); **it still needs your approval** | Test plan |
| AUTH-OD-24 | Open; recommended value now has a concrete boundary | Register |
| AUTH-OD-25 | Open; text supplied | Authorization |
| AUTH-OD-26 | Open; **recommended value changed** | Register |
| AUTH-OD-27 | Open; exact files listed | Manifest |
| AUTH-OD-28 | Open; recommendation unchanged | Register |
| AUTH-OD-29 | Open; recommendation unchanged | Register |

## 6. Limits of this audit
- Static. Every statement about runtime behaviour of disconnects, deletion, the SDK and K1 is SOURCE or INFERRED.
- Public PyPI and GitHub pages were read with ordinary requests carrying no project or personal data. Packages were not downloaded; seven SDK source files per version were saved as reference text in the session scratch folder and not executed.
- `.env` files, `log/` contents, the knowledge base and Studio files were not opened. Firebase and PostgreSQL were not contacted.
- A dedicated project handoff document was not found (as in earlier records). Firestore's deployed rules remain owner-reported.
- **Same author** as the design and the earlier reviews. Not an independent security review.
