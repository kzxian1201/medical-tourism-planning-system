# Consolidated owner decision register

2026-11-22. Branch `overhaul/2026-11`, HEAD `045948d` plus uncommitted work. **No decision below is adopted.** "Recommended" is advice. Earlier registers are unchanged: `../authentication-architecture/AUTH_OWNER_DECISION_REGISTER.md`, `../authentication-master-execution/OWNER_DECISION_RECONCILIATION.md`.

Labels: VERIFIED (read in current source or observed), INFERRED, UNKNOWN, PROPOSED. Findings NF-nn and contradictions CT-nn: `KNOWN_GAPS_AND_RISKS.md`.

## 1. Approved P0 decisions, preserved (10)

AUTH-OD-01, 02, 04, 05, 07, 08, 10, 14, 17, 21, as recorded in the reconciliation section 1. Nothing here reopens them. Two need a reading, not a change:
- **AUTH-OD-21** (explicit authorization per Wave) against the programme's "continue automatically": AUTH-OD-25.
- **AUTH-OD-17** covers evaluation versions; changing existing tests was not assumed: AUTH-OD-27.

Also in force: OD-R3, R6, R7, R8, R9, R11; RD-11 (AE-17 KNOWN_FAIL in v1.1); D-6 (no commits before the 30 November demo).

## 2. Summary of open decisions (19)

| ID | Subject | Recommended value | Blocks implementation of |
|---|---|---|---|
| AUTH-OD-03 | Token revocation | No check in the local demo, plus our own tombstone in Wave 4; check on sensitive operations before exposure | Wave 1 (provisional answer), exposure (final) |
| AUTH-OD-06 | Registry storage | Memory, paired with MemorySaver | Wave 2 |
| AUTH-OD-09 | Profile content | Accept content, overwrite identity | Wave 2 |
| AUTH-OD-11 | Lock | Before the response, 409, released only after the run has ended | Wave 3 |
| AUTH-OD-12 | Deletion, recent sign-in | D1 client-coordinated; 5 minutes; no cancel after removal starts | Wave 4 |
| AUTH-OD-13 | Retention | Interim engineering values in section 3 | Wave 4 (tombstone only) |
| AUTH-OD-15 | Hosting | Stay on loopback, one worker, no hosting | Exposure |
| AUTH-OD-16 | Limits, CORS, docs | Values in section 3 | Wave 5 (body limit and session cap: Wave 2) |
| AUTH-OD-18 | Independent review | Defer; exposure stays blocked | Exposure |
| AUTH-OD-19 | Identifiers and text in prompts and logs | Remove identifiers from both; remove user and health text from logs | Wave 5 |
| AUTH-OD-20 | Strict environment values | Reject unknown names; force off every tracing switch | Wave 5 |
| AUTH-OD-22 | Account deletion page | Correct the wording now, fix in Wave 4 | Wave 4 |
| AUTH-OD-23 | LangGraph Studio | Remove (S-a) | Wave 2 exit claim |
| AUTH-OD-24 (new) | Meaning of "isolated", and the RAM gate | Three test tiers; 3 GB kept | **Every test, from Wave 1** |
| AUTH-OD-25 (new) | Form of programme authorization | One approval naming the Waves, with fixed stops | Wave 1 |
| AUTH-OD-26 (new) | SDK resolver, version, installation, credential | Resolver first; 7.8.0; K1; stop on any pinned change | Wave 1 |
| AUTH-OD-27 (new) | Changing existing tests | Fixtures and identified expectations only | Wave 2 |
| AUTH-OD-28 (new) | Sequential duplicate submission | Lock plus existing R3; no idempotency key yet | Wave 3 |
| AUTH-OD-29 (new) | Studio data already on disk (348 MB) | Keep, do not open, decide deletion separately | Nothing |

## 3. Decisions named in the instruction

### AUTH-OD-03 Token revocation

| Field | Content |
|---|---|
| Existing decision | Not decided (OD-R10) |
| Recommended | **P0 + P4 for the local demo:** no Firebase revocation call; from Wave 4 the backend refuses any UID it has tombstoned. **Before exposure:** P3 (check on session creation, finalization, deletion), failing closed |
| Alternatives | P1 every request; P2 cached; P0 alone |
| Security | A stolen token, or a disabled account, works until expiry (about one hour, DOCUMENTED). P4 covers only accounts this system deleted, and a memory tombstone is lost on restart |
| Compatibility | P0 works with K1 (no secret). P1 to P3 need a real credential (K2) and a network call |
| Implementation | Wave 1: none. Wave 4: tombstone check in the gate |
| Tests | AT-06 asserts the documented window; AT-40 |
| Dependencies | AUTH-OD-26, 15 |
| Blocks | Wave 1 needs only the provisional answer |

### AUTH-OD-12 Account deletion and recent sign-in

| Field | Content |
|---|---|
| Existing decision | Not decided |
| Recommended | **D1** (browser coordinates; backend deletes registry and checkpoints; Auth user last). **Recent sign-in: `auth_time` within 300 seconds**, for account deletion only. Cancel is possible only until the first checkpoint is removed |
| Alternatives | D2 server-run with Admin credentials; 10 or 15 minutes; re-authentication only in the browser |
| Security | D1 can be left unfinished by a closed browser: the state stays DELETING and is resumed at the next sign-in. D2 needs a powerful secret |
| Compatibility | The page must ask for the password (AF-15: `profile/index.tsx:410` passes none, VERIFIED) |
| Implementation | Wave 4: `POST` and `GET /account/deletion`, `DELETE /sessions/{id}`, tombstone, frontend order |
| Tests | AT-31, AT-36 to AT-43; NC-7 |
| Dependencies | Wave 3 lock; AUTH-OD-13 tombstone period; AUTH-OD-22 |
| Blocks | Wave 4 |
| Storage facts | `adelete_thread` exists in both installed savers (VERIFIED: memory `:608`, PostgreSQL `aio.py:329-350`); the PostgreSQL version deletes from three tables by `thread_id`. Behaviour is NOT_TESTED: memory in Wave 4; PostgreSQL atomicity (V-1) BLOCKED without a disposable database |

### AUTH-OD-13 Data retention

Not legal advice; PDPA applicability was not assessed. **Interim engineering values for synthetic data only:**

| Store | Recommended | Note |
|---|---|---|
| Checkpoints and registry (memory) | Process lifetime | Lost on restart |
| Checkpoints (PostgreSQL) | No value proposed | Needs the owner, legal input and AUTH-OD-15 |
| Unused session (no checkpoint) | 24 hours | The app auto-creates sessions (GAP-SESS-1) |
| Deletion tombstone | 24 hours | Must exceed token life (1 hour) plus skew |
| Audit events | 90 days | Hashed UID only |
| `log/`, `log/runs/` | Keep until the owner deletes; target 30 days | 1,396 top-level entries, 17 MB, files from 2025-11-04 (VERIFIED; contents not read) |
| Backups | Owner policy | |
| `.langgraph_api/` | AUTH-OD-29 | |

| Field | Content |
|---|---|
| Existing decision | Not decided; the earlier register proposed no default beyond "tombstone outlives the token" |
| Alternatives | Shorter or longer; legal review first |
| Security | Too long: residual health data. Too short: a deleted account's live token could create a session |
| Compatibility | Expiry of unused sessions gives 404 on a stale page |
| Implementation | Expiry in the registry. **No automatic deletion of logs or backups** |
| Tests | AT-37, AT-40; an expiry test (new) |
| Dependencies | AUTH-OD-12, 15; legal input for any real data |
| Blocks | Wave 4, tombstone value only |

### AUTH-OD-15 Hosting and deployment

| Field | Content |
|---|---|
| Existing decision | Undecided |
| Recommended | Stay on `127.0.0.1`, one process, no hosting, synthetic data. Refuse startup when a worker count above 1 is configured. Correct the `--host 0.0.0.0` comment (`main.py:746`) |
| Alternatives | Choose hosting now |
| Security | This is a **single-process** design: registry, lock and tombstone are in memory. With several workers the result is wrong 404s and **no exclusion** |
| Compatibility | None for the demo. Production already requires PostgreSQL (`checkpointing.py`); a durable saver with a memory registry will also be refused |
| Implementation | Small startup check; documentation |
| Tests | Startup refusal test (new); AT-26. AT-27 stays deferred |
| Dependencies | None |
| Blocks | Exposure only, and any "production-ready" claim |

### AUTH-OD-16 API limits and CORS

| Field | Content |
|---|---|
| Existing decision | Not decided |
| Recommended | Body 64 KB (413); `user_input` 4,000 characters (422); `session_id` UUID (422); **50 active sessions per user (429)**; one active stream per session (lock). CORS: explicit origins, `GET, POST, DELETE`, `Authorization, Content-Type`, `allow_credentials=False`. `/docs`, `/redoc`, `/openapi.json` off in every environment. Fixed 422 text that echoes no input. `/health` public and unchanged (its five keys are pinned by an accepted test). Rate limiting deferred to hosting |
| Alternatives | Docs on in development; other sizes; rate limits in process |
| Security | Without a session cap an authenticated user can grow memory without limit (NF-20) |
| Compatibility | Bearer tokens need no CORS credentials, and the frontend sets no `credentials` option (VERIFIED search of hooks, lib, contexts). Profile photos are URLs (VERIFIED `SessionContext.tsx:557-560`), so 64 KB should fit; **real payload size NOT_MEASURED** (V-20) |
| Implementation | ASGI size check, model limits, CORS list, app constructor, error handler |
| Tests | AT-34, AT-47, AT-49; cap test (new) |
| Dependencies | AUTH-OD-13 (unused expiry keeps the cap usable) |
| Blocks | Wave 5. Body limit and session cap are wanted in Wave 2 |

### AUTH-OD-18 Independent security review

| Field | Content |
|---|---|
| Existing decision | Deferred (OD-R5) |
| Recommended | Keep deferred for the portfolio; state "not independently reviewed" in every report; **exposure stays blocked** |
| Alternatives | A named human reviewer after Wave 3; an automated second review, labelled as automated |
| Security | Design, code and tests share one author (R-15) |
| Compatibility, implementation | None |
| Tests | None; reported separately from tests |
| Dependencies | Waves 1 to 5 for a complete review |
| Blocks | Exposure. Not the local demo |

### AUTH-OD-23 LangGraph Studio

| Field | Content |
|---|---|
| Existing decision | Open since Wave 0.1 (options S-a, S-b, S-c) |
| Recommended | **S-a: remove `langgraph.json` and `get_studio_graph()`.** The newest Studio state file is dated 2026-04-10, so no later use is recorded. Absence is the only boundary that does not rely on an environment label (AF-19) |
| Alternatives | **S-b** developer-only, if you use Studio: the factory refuses unless an explicit switch **and** demo mode **and** a strict development environment are all set; loopback; no tunnel; synthetic data. **S-c** authenticate it |
| Security | A separate server with authentication `noop`, CORS `*`, every state field writable (Wave 0.1). **Protecting FastAPI does not protect it.** It also keeps state as pickle files in the repository folder and loads them at start (NF-16); a changed file could run code: INFERRED |
| Compatibility | S-a loses Studio; nothing else calls the factory (Wave 0.1, VERIFIED). The travel-verified guard in `logistics_subgraph.py` stays |
| Implementation | S-a: delete one file and one function. S-b: guard and its tests |
| Tests | S-a: file and factory absent, in AT-47. S-b: refusal matrix |
| Dependencies | S-b is trustworthy only after AUTH-OD-20 |
| Blocks | The Wave 2 claim "no unauthenticated path in this repository". If undecided, Wave 2 proceeds and the claim is withheld |
| Note | The instruction places Studio in Wave 5. It is asked earlier because Wave 2 makes the claim (CT-15) |

## 4. Other open decisions carried forward

| ID | Recommended | Alternatives | Security | Compatibility | Implementation | Tests | Depends on | Blocks |
|---|---|---|---|---|---|---|---|---|
| AUTH-OD-06 | Memory registry; refuse durable saver plus memory registry | PostgreSQL; Firestore server-only | Single process | All sessions, including those in history, give 404 after a restart | `session_registry.py`, `server.py` | AT-26, AT-45 | 15 for durable | Wave 2 |
| AUTH-OD-09 | Accept content, overwrite `user_id` and `session_id` | Server reads Firestore (credential) | Forged content affects only the sender's plan | None | `main.py` | AT-10, AT-11 | - | Wave 2 |
| AUTH-OD-11 | In-process lock taken before the response; 409; **run closed, then lock released**; if the run does not stop in a bounded time, the session stays busy. Supersedes RD-14 placement | RD-14: in the generator, SSE busy | Without the closing rule, a disconnected run may keep writing after release (NF-15) | Double clicks get 409 | `session_lock.py`, `main.py:717-744` | AT-28 to AT-30, AT-51, new AT-52; NC-6 | Wave 2 | Wave 3 |
| AUTH-OD-19 | Identifiers out of the medical and travel planner prompts; identifiers and user or health text out of logs | Identifiers only; keep | AF-12, AF-13; log scope is wider than recorded (NF-18) | Prompt text changes; no live evaluation exists | 2 subgraphs, up to 9 logging files | AT-33, AT-35 | - | Wave 5 |
| AUTH-OD-20 | Allow `dev`, `prod`, `production`; unset means `dev`; anything else stops startup; same for legacy `ENV`. Also force off `LANGSMITH_TRACING_V2` (NF-17) | Keep fallback | AF-19; possible tracing of prompts to a third party | **Your `.env` value is unknown to me; check `GOCARE_ENV` and `ENV` first** | `env.py` | AT-23; tracing test (new) | Your check | Wave 5 |
| AUTH-OD-22 | Change the page text now to say deletion is not available; complete in Wave 4 | Fix the button alone (would delete the account and leave checkpoints); hide it | False promise today (VERIFIED `profile/index.tsx:419`) | Visible wording | 1 file now, 2 in Wave 4 | AT-43 | 12 | Wave 4 |

## 5. New decisions required by the six-Wave programme

### AUTH-OD-24 Test isolation and resources

**Problem.** Instruction section 10 says the Python guard is not a security boundary, and that a relevant test is BLOCKED if OS-level isolation cannot be established. No approved OS-level method exists: AppContainer is INSUFFICIENT_EVIDENCE, Windows Sandbox is not on this edition, and firewall, AppContainer, Docker and WSL changes are prohibited. Read strictly, **every test is BLOCKED and no Wave can exit.**

| Tier | Content | Recommended rule |
|---|---|---|
| T1 Component | `ai_service/src/auth` tests, registry, lock. No `agentic` import | May run with process controls. The result claims component behaviour only |
| T2 Application, offline | API tests, existing suites, evaluation; database guard active, scripted agents or fakes | May run as the accepted historical runs did. The result claims application behaviour; **network isolation is reported "not proven"** |
| T3 Isolation claims | Any test whose pass condition is that no network or database was reached | **BLOCKED** |

- **Existing decision:** 3 GB gate and the guard limit, from the U3 work and this instruction. No tier rule exists.
- **Alternatives:** (b) strict, all BLOCKED; (c) T1 only; (d) you run a prepared script with the network adapter off and the PostgreSQL service stopped. Option (d) gives OS-level evidence for T3 without a prohibited mechanism, but only you can do it.
- **RAM:** keep 3 GB. Reading at 15:49: **1.976 GB free, so the gate fails now.** Closing applications is your choice; no batch starts below the threshold.
- **Security:** T1 and T2 could in principle reach the network through native code (INFERRED). Mitigation: synthetic keys, no credentials, no `.env` where possible. T2 imports the application, which writes a file to `log/`.
- **Compatibility, implementation:** none in the application; a runner in scratch.
- **Tests:** all. **Depends on:** nothing. **Blocks:** every test.

### AUTH-OD-25 Programme authorization

- **Existing decision:** AUTH-OD-21, each Wave needs explicit authorization.
- **Recommended:** one written approval that **names each Wave**, which satisfies AUTH-OD-21. I continue automatically across a verified Wave exit, except at these stops: (1) the resolver result differs from expectation; (2) **before the Wave 2 wiring of live routes**; (3) any failed acceptance criterion or negative control; (4) any test change outside AUTH-OD-27; (5) before Wave 4 deletion code; (6) before Wave 6.
- It includes a new backup folder outside the repository at each Wave start. No existing backup is touched.
- **Alternatives:** approval per Wave; or **Waves 1 to 3 now and 4 to 6 after the demo**, which I prefer if 30 November is the priority (eight days remain).
- **Security:** fewer stops mean less owner inspection. **Compatibility, tests:** none. **Depends on:** 24, 26. **Blocks:** Wave 1.

### AUTH-OD-26 Dependency and credential (consolidates W1-B to W1-E)

- **Existing decision:** AUTH-OD-02 prefers the Firebase Admin SDK, subject to feasibility. W1-B to W1-E were requested, not granted.
- **Recommended:** approve the resolver run with network access to PyPI, in scratch; `firebase-admin` 7.8.0; install only if **no installed package changes**; strategy K1 (project id plus anonymous credentials, no secret).
- **Alternatives:** an older release (its source must be re-read); K2; `google-auth` only if you change AUTH-OD-02.
- **Security:** the release was about 10 days old at Wave 0 (R-02). K1 is outside Firebase's documented path and must be proven offline (V-14).
- **Compatibility:** gRPC, Firestore and Storage packages come with it; fit with `protobuf` 6.33.6 and `google-genai` 1.59.0 is UNKNOWN. CI installs the same file.
- **Implementation:** plan section 5. **Tests:** V-13 to V-15, V-18; AT-01 to AT-05, AT-21, AT-22. **Depends on:** 03 (provisional). **Blocks:** Wave 1.

### AUTH-OD-27 Existing tests

- **Existing decision:** none (CT-10).
- **Recommended:** allow (a) an identity fixture and a test registry in the test `conftest.py`; (b) expectation changes that follow directly from AUTH-OD-07 and OD-R9, each listed before it is made. **27 of 78** test files touch the affected surface (text search, union; indirect use could add some), and **16** run the application start-up, so they need a project id. No assertion is weakened otherwise; hashes before and after are reported.
- **Alternatives:** new suites only, with existing API suites reported FAIL or BLOCKED.
- **Security:** a permissive fixture could hide a defect. Security tests must use the real verifier and registry, and NC-1 to NC-5 must fail as intended.
- **Compatibility:** `test_file_sha256` values in new evaluation results will differ; v1 and v1.1 results stay untouched.
- **Depends on:** nothing. **Blocks:** Wave 2.

### AUTH-OD-28 Sequential duplicates

- **Existing decision:** RD-14 recommended a lock plus an idempotency key (design only).
- **Recommended:** rely on the lock (concurrent) and R3 (a second sequential choice is rejected). Document that repeating free text after a run has **finished** starts another run.
- **Alternatives:** the idempotency key (RD-14 option D), which changes the contract and stored state.
- **Security:** cost and duplicate work only, inside the caller's own session. **Compatibility:** none. **Implementation:** none. **Tests:** AT-28, AT-29, SN2. **Depends on:** 11. **Blocks:** Wave 3.

### AUTH-OD-29 Existing Studio data

- **Fact:** `.langgraph_api/` holds about **348.5 MB** of Studio state dated 2026-04-10, with files of identical size in `backup/gocare_2026-11-01/` (VERIFIED names and sizes; **not opened**). Contents UNKNOWN; they may include profile or health text. Earlier records saw only two 6-byte files (NF-16 corrects NF-05).
- **Recommended:** leave both copies, never load them (pickle loading can run code), and decide deletion separately with exact paths. Backups are not to be changed.
- **Alternatives:** delete the working copy; delete both.
- **Security:** plain files, no protection beyond the Windows account. **Compatibility:** only Studio reads them. **Implementation, tests:** none now. **Depends on:** 13, 23. **Blocks:** nothing.

## 6. How to answer

Any of these is enough: "Approve all recommended", or the exceptions only, for example "Approve all recommended except AUTH-OD-23 = S-b and AUTH-OD-25 = Waves 1 to 3 only".

## 7. Change log

| Date | Entry |
|---|---|
| 2026-11-22 | Created. 10 approved decisions preserved; 13 carried forward; 6 new; none adopted |
| 2026-11-22 | Append-only: superseded as current status by `../authentication-final-audit/FINAL_OWNER_DECISION_REGISTER.md`. AUTH-OD-26 value 7.8.0 WITHDRAWN (conflicts with pinned requests); AUTH-OD-11 corrected; AUTH-OD-30, 31 added. Text above unchanged |
