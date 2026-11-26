# Authentication master execution plan

Started 2026-11-22. Branch `overhaul/2026-11`. **Wave 0 only. No application source, test, dependency, configuration or data was changed.**

**Labels:** VERIFIED, NOT_FOUND, INFERRED, UNKNOWN, PROPOSED, IMPLEMENTED, TESTED, BLOCKED, OWNER_APPROVED.
**Inputs:** the owner's master briefing of 2026-11-22 ("the briefing"); `../authentication-architecture/` (findings AF, decisions AD and AUTH-OD, work packages WP, tests AT, verification items V); `../security-assessment/`.
**Companions:** `OWNER_DECISION_RECONCILIATION.md`, `IMPLEMENTATION_PROGRESS.md`, `FILE_CHANGE_REGISTER.md`, `TEST_EVIDENCE_REGISTER.md`, `ACCEPTANCE_MATRIX.md`, `KNOWN_GAPS_AND_RISKS.md`, `FINAL_SECURITY_SUMMARY.md`.

Decisions, gates and progress entries are append-only.

## 1. Repository state (VERIFIED 2026-11-22 11:47 +08:00)

| Item | Value |
|---|---|
| HEAD | `045948d58f3f1e7f8ed00691c3f33bd38402a20e`, as briefed |
| Staged / modified / untracked | 0 / 61 / 259 |
| `git diff` sha256 | `e2765243…`, the same as before the architecture review: source has not changed since |
| Commits not on the remote branch | 10 |
| Free RAM | 3.35 GB at 11:47:46 |
| Free disk | C: 173.8 GB, E: 182.2 GB |
| Ports 8000, 8001, 3000 | Idle; no Python or Node process |
| `.env`, `frontend/.env.local` | Present, not opened |

**Backups**

| Backup | Manifest check |
|---|---|
| `gowellmy-preserve-20261121` | 517/517 OK |
| `gowellmy-ws01-addendum-20261121` | 15/15 OK |
| `gowellmy-eval-addendum-20261121` | 4/4 OK |

Of 320 modified or untracked files, 12 had content in no 21 Nov backup: the eight architecture documents, the two AppContainer reports and two WS-01D U3 reports. No source or test file was among them. They go into the new backup (§8).

## 2. Evidence read

| Material | State |
|---|---|
| Briefing §1.1 and §1.2 documents | All present and read (the Phase 0 report partly earlier, §1-§2 now) |
| `WS01_ASSESSMENT_INTEGRITY_REVIEW.md` | Now read to the end |
| Eight architecture documents | Present; hashes in `IMPLEMENTATION_PROGRESS.md` |
| `docs/gap-register.md` | `8d1688bd…`, unchanged |
| Agent Evaluation v1, v1.1, runners, results | Present; hashes in `TEST_EVIDENCE_REGISTER.md` |
| RAG artefacts | Not opened: no interaction with this programme was found |
| Current auth, session, streaming, checkpoint and deletion code | Re-read during the architecture review; `git diff` hash unchanged since |

## 3. Contradictions found and how they are handled

| ID | Contradiction | Resolution |
|---|---|---|
| CT-01 | The review recommended `google-auth`; the owner approved Firebase Admin SDK as preferred | OWNER_APPROVED direction wins. AD-2 wrapper rules still apply, because the SDK leaves gaps (CT-03) |
| CT-02 | Firebase documentation says a service account is needed to verify tokens; the SDK source needs *a* credential object when the client is built (`app.credential.get_credential()`), and defaults to Application Default Credentials | Credential strategy is a separate approval (§6). INFERRED from source; not run |
| CT-03 | "Verify all applicable properties using the SDK": the source does not check `auth_time`; it **skips signature, `kid` and `alg` checks when `FIREBASE_AUTH_EMULATOR_HOST` is set** | Wrapper adds `auth_time`; startup and every verification refuse when that variable is present |
| CT-04 | AD-1 proposed no bypass in application code; AUTH-OD-08 permits an isolated synthetic provider | The provider lives **only in the test tree** and is injected by tests. The application has an injection point and no runtime switch. Satisfies both |
| CT-05 | Briefing §7 and criterion 18 require unknown environment names to fail; §3 lists AUTH-OD-20 as not approved | The authentication settings enforce strict values from Wave 1 (covered by the approved AUTH-OD-08 qualification). The global `agentic/env.py` change waits for AUTH-OD-20 |
| CT-06 | Briefing §3, §4.7 and criterion 12 fix the lock position and 409; AUTH-OD-11 is listed as remaining; RD-14 preferred the generator | Treated as a required direction; formal approval is requested with Wave 3. RD-14 stays as history |
| CT-07 | Required order "authentication, then request validation"; FastAPI reads and parses the body before dependencies (`fastapi/routing.py:326-380`) | A custom route class overriding `get_route_handler` (`routing.py:650`, VERIFIED) authenticates before the body is read. Supersedes AD-4's "422 may precede 401" |
| CT-08 | Wave contents differ between the file-level plan and the briefing | Briefing numbering wins; mapping in §5 |
| CT-09 | Wave 1 asks for the enforcement dependency; the directive forbids token checks while old paths stay open | Wave 1 components are built and tested but **not wired** to live routes. Wiring happens once, in Wave 2 |
| CT-10 | AUTH-OD-17 as approved covers evaluation versions; the register entry also covered changing existing tests | Changing existing tests is **not** assumed approved. Requested with Wave 2 |
| CT-11 | Proposed AE-20 to AE-26 do not cover all ten areas of briefing §9 | Extended to AE-20 to AE-29 (`TEST_EVIDENCE_REGISTER.md` §4) |
| CT-12 | PostgreSQL packages WP-11, WP-15, WP-17 have no Wave in the briefing | Kept as a deferred group needing AUTH-OD-06, 13, 15 |
| CT-13 | The eight documents list two application routes; `langgraph.json` also exposes the graph through LangGraph Studio (`graph/server.py:124-130`), unauthenticated, in its own process with its own memory saver | New finding NF-01 (`KNOWN_GAPS_AND_RISKS.md`). The route audit includes it |
| CT-14 | "Authentication time where required by policy": no policy exists | Sanity check only (not in the future). A recency rule applies to deletion, within AUTH-OD-12 |

No contradiction was found between historical evidence and the current source beyond those already recorded (AF-07, AF-13, AF-15, AF-20).

## 4. Frozen architecture

OWNER_APPROVED by the briefing: AUTH-OD-01, 02, 04, 05, 07, 08, 10, 14, 17, 21. Design freeze for the parts they cover:

1. **Order:** authenticate, validate, ownership, lock, create `StreamingResponse`, run.
2. **Identity:** immutable, from the verified token only.
3. **Verifier:** Firebase Admin SDK behind `TokenVerifier`; any failure denies; *unavailable* is 503.
4. **Registry H:** key `(verified_uid, public_session_id)`; random internal thread id; no lookup without a UID.
5. **Creation:** `POST /sessions`, server-generated public id.
6. **404U:** identical for unknown, foreign, deleted, on every operation that names a session. `POST /sessions` and account operations name none.
7. **Body identity:** null or absent uses the verified UID; equal accepted; different or empty 403; nested ignored.
8. **Legacy sessions:** inaccessible through the new API; not claimed to be deleted.
9. **Existing R3, S1, R7a, finalization, recovery and budget code is not modified.**

Pending approvals change only the parts named in `OWNER_DECISION_RECONCILIATION.md` §3.

### 4.1 Complete graph and checkpointer access audit (VERIFIED, non-test code)

| Access | Location | Disposition |
|---|---|---|
| Config from `request.session_id` | `main.py:718` | Wave 2: resolved handle |
| `aget_state` | `main.py:454, 489, 663, 683` | Wave 2: same handle |
| `aupdate_state` | `main.py:480, 507, 530, 552, 571` | Wave 2 |
| `astream` / `astream_events` | `main.py:586` / `:727` | Wave 2 |
| Saver creation | `graph/server.py:46-83` | Wave 2: registry pairing |
| Run report id | `main.py:719`; `callbacks.py:80, 105-108, 222` | Wave 2 |
| `run_demo()` fixed thread | `graph/server.py:87-121` | Developer command, live models; not an API. Documented |
| `get_studio_graph()` | `graph/server.py:124-130`; `langgraph.json` | NF-01 |
| `run_server.py` (reload, port 8000) | Same app | Covered by the app |
| `reproduce_findings.py` | Local script | Not an API |
| Deletion, listing, history calls | - | NOT_FOUND |

Application routes: `/health` (`main.py:103`), `/chat/stream` (`:711`), and FastAPI's default documentation routes. No router, mount or second application exists (VERIFIED search).

## 5. Work packages mapped to Waves

| WP | Wave | WP | Wave | WP | Wave |
|---|---|---|---|---|---|
| WP-01 | 1 | WP-10 | 2 | WP-19 | 4 |
| WP-02 | 1 (auth settings), 5 (global env) | WP-11 | Deferred | WP-20 | 5 |
| WP-03 | 2 (gate), 5 (CORS, docs, limits) | WP-12 | 4 | WP-21 | 2 |
| WP-04 | 2 | WP-13 | 4 | WP-22 | 1-5, with each Wave |
| WP-05 | 2 | WP-14 | 4 | WP-23 | 6 |
| WP-06 | 2 | WP-15 | Deferred | WP-24 | 6 (external reviewer) |
| WP-07 | 2 | WP-16 | 3 | WP-25 | 6 |
| WP-08 | 2 | WP-17 | Deferred | | |
| WP-09 | 2 | WP-18 | 2 (ids in `main.py`, `callbacks.py`), 5 (rest) | | |

All 25 are placed. Difference from the file-level plan: WP-07 moves from its Wave 1 to the briefing's Wave 2; deferred PostgreSQL items leave the sequence; privacy items move to Wave 5.

## 6. Firebase Admin SDK feasibility (AUTH-OD-02)

Facts from PyPI and the SDK's GitHub source (`master`), read through a fetch agent; not installed, not run. The installed version's source must be re-read in Wave 1.

| Question | Finding | Label |
|---|---|---|
| Version | 7.8.0; Python >= 3.10; not yanked; upload date about 2026-11-12 (summary only) | DOCUMENTED |
| Installed now | No | VERIFIED |
| Python 3.11.9 | Satisfied | VERIFIED |
| `cryptography>=50.0.2` | 50.0.2 installed | VERIFIED |
| `httpx[http2]==0.28.1` | 0.28.1 installed and pinned; `h2` would be new | VERIFIED |
| `cachecontrol>=0.14.4`, `pyjwt[crypto]>=2.15.1` | Not installed | VERIFIED |
| `google-api-core[grpc]`, `google-cloud-firestore`, `google-cloud-storage` | Not installed; bring gRPC and more | VERIFIED |
| Fit with `protobuf` 6.33.6, `proto-plus==1.26.1`, `google-genai==1.59.0`, `langchain-google-genai==4.2.0` | Needs a resolver run | UNKNOWN |
| Memory and start-up cost | Not measured | UNKNOWN |
| Claims | `aud`, `iss`, `sub` (non-empty, <= 128), RS256, `kid` present; signature, `iat`, `exp` through `google-auth` | Source |
| `auth_time` | Not checked | Source |
| Emulator variable | Signature verification skipped, read on each call | Source |
| Key caching | `cachecontrol` session; max-age handling not read | Source / UNKNOWN |
| Key-fetch failure | `CertificateFetchError`; a malformed key response would surface as an invalid token | Source / INFERRED: both deny |
| Revocation | Extra `get_user` call; needs a real credential | Source |
| Blocking | Uses `requests`; must run off the event loop | Source |
| Credential | Client construction calls `get_credential()`; default ADC may look for local or metadata credentials (`google/auth/_default.py:593, 712`) | Source / VERIFIED |
| Verification without a service account | `initialize_app(AnonymousCredentials(), {"projectId": ...})` appears accepted, because the app wraps google-auth credentials; `AnonymousCredentials` exists in 2.62.0 | INFERRED; not a documented pattern |
| `FIREBASE_CONFIG` | Ignored when an options dict is passed | Source |
| Testability | Key fetch can be stubbed and local RSA keys used, without network | INFERRED |

**Assessment: FEASIBLE SUBJECT TO** (a) a clean resolver result, (b) an approved credential strategy, (c) the wrapper controls in CT-03. If (a) or (b) fails, Wave 1 stops and returns to the owner; `google-auth` is **not** substituted silently.

**Credential strategies**

| Strategy | Secrets | Revocation | Comment |
|---|---|---|---|
| K1 Verification-only: project id + anonymous credentials | None | Not possible | Fits the local demo; undocumented pattern, must be proven by tests |
| K2 ADC or service account supplied by the owner at launch | Yes | Possible | Deployment decision (AUTH-OD-15); no key is created or downloaded by this programme |

## 7. Wave definitions

Each Wave starts only on explicit owner authorization (AUTH-OD-21) and ends with evidence and a stop.

| Wave | Scope | Extra approvals needed | Exit |
|---|---|---|---|
| 0 | This record | - | Complete |
| 1 | Verifier, identity, auth settings, unwired route class, test-tree provider, unit tests | Dependency, credential strategy, provisional AUTH-OD-03, test execution | AT-01 to AT-06 and AT-08, AT-21, AT-22 at component level; NC-1, NC-2 |
| 2 | Single cutover: routes, identity contract, registry, sessions endpoint, thread ids, frontend, test fixtures | Existing-test changes (CT-10), AUTH-OD-06 memory registry, AUTH-OD-09 interim | Wave 2 tests; NC-3, 4, 5, 8, 9; route audit; existing suites |
| 3 | Lock, 409, release paths | AUTH-OD-11 | AT-28 to AT-30, AT-51; NC-6 |
| 4 | Lifecycle | AUTH-OD-12, 13, 22 | AT-31, AT-36 to AT-43; NC-7 |
| 5 | Prompts, logs, CORS, docs, env | AUTH-OD-16, 19, 20 | AT-23, AT-33 to AT-35, AT-47, AT-49 |
| 6 | Full regression, evaluation v1.2, review | Evaluation run, AUTH-OD-18 | `ACCEPTANCE_MATRIX.md` |

**Between Waves 1 and 2** the API stays unprotected and must remain local with synthetic data. **No Wave is deployed separately.**

### 7.1 Wave 1 detail (PROPOSED)
1. Re-verify backup; addendum for anything new.
2. Resolver check in a scratch virtual environment (network to PyPI); record the full plan; stop on any change to a pinned package.
3. Read the resolved SDK source and repeat the §6 facts.
4. Install the pinned version into the project `.venv`; add one pinned line to `requirements.txt`.
5. Implement the files in `FILE_CHANGE_REGISTER.md` §2.
6. Run targeted offline tests with the network blocked; then the existing suite only if RAM allows (at least 3 GB, as in earlier gates).
7. Negative controls. Evidence. Stop.

## 8. Backup for implementation
Briefing §12.5 requires a separate backup before the first implementation Wave. It is created at the end of Wave 0 as `backup/gowellmy-auth-impl-20261122-*`; the record is in `IMPLEMENTATION_PROGRESS.md`. Wave 1 re-verifies it first. Existing backups are not touched.

## 9. Standing limits
No real credentials, users or Firebase project; no PostgreSQL 5432; no live models; no U3, AppContainer or guard experiments; no commit, push or staging; no unrelated upgrades.

---

# Wave 0.1 addendum (appended 2026-11-22)

Read-only clarification. Text above is unchanged. Where this addendum and the text above differ, this addendum is current. No source, test, dependency, `.venv`, configuration or data was changed; Wave 1 was not started.

## A. Corrections

| Earlier text | Correction |
|---|---|
| CT-07: custom route class | **Withdrawn.** No technical necessity was found (section C). A router-level dependency is proposed |
| CT-13 and NF-01 "new finding" | Not new. `docs/progress/s6-b1-medical-recovery.md:86` (F6) and `w2-master-execution-2026-11-14-v2.md:334` and `-v3.md:113` recorded it. Wave 0 missed them |
| Section 6, "SDK facts from `master`" | Re-read at tag **v7.8.0** (`_token_gen.py`, `_auth_client.py`, `_auth_utils.py`, `credentials.py`, `__init__.py`, `_http_client.py`, `auth.py`, `setup.py`). Same findings, with the additions in section D. `_utils.py`, `_user_mgt.py` and others were not read |
| Section 7.1 and `FILE_CHANGE_REGISTER.md` section 2: `agentic/auth/` | Location changed to **`ai_service/src/auth/`** (section E). `route.py` becomes `dependency.py`. Still nine new files |
| AD-7: no `yield` dependency for the lock | Reconsidered for Wave 3 (section C.4). Not adopted |
| Section 4 item 1 wording | "Validate" means model and identity validation. Raw JSON parsing happens earlier (section C) |

## B. Studio entry-point map

| Entry | Started by | HTTP surface | Identity check | State store | Label |
|---|---|---|---|---|---|
| FastAPI app | `uvicorn ai_service.main:app` (README, loopback) or `run_server.py` | `/health`, `/chat/stream`, documentation routes | None today; Wave 2 | `MemorySaver` or PostgreSQL in that process | VERIFIED |
| LangGraph Studio server | `langgraph dev` reading `langgraph.json`; comment at `server.py:136` | Separate server: `/threads`, `/threads/{id}/state` (GET, POST), `/threads/{id}/history`, DELETE, streams, `/docs` | **`noop`**: `LANGGRAPH_AUTH_TYPE` defaults to `noop` and `langgraph.json` has no `auth` | Server's own in-memory runtime, with files under `.langgraph_api/` | VERIFIED in installed source; not run |
| `get_studio_graph()` | Called by that server only; **no other caller** | - | - | Passes its own `MemorySaver`; the server also supplies its own checkpointer through the run configuration | VERIFIED source; which one wins at runtime: INFERRED (server's) |
| `run_demo()` | `python server.py` | None | - | In process; needs live models | VERIFIED |

| Question | Finding | Label |
|---|---|---|
| Installed? | Not in `.venv`. **Yes in the global Python:** `langgraph_cli` 0.4.12, `langgraph_api` 0.7.99, `langgraph_runtime_inmem` 0.27.1, `langgraph.exe` | VERIFIED |
| Running now? | No listener on 2024, 8123 or 8124; no such process | VERIFIED (12:11) |
| Ever run? | `.langgraph_api/store*.pckl` dated 2026-04-10, 6 bytes each (an empty value) | VERIFIED files; a past run INFERRED |
| Bypasses the FastAPI authentication layer? | Yes: a different server process | VERIFIED by structure |
| Reaches FastAPI's checkpoints? | No shared store found: `get_studio_graph` uses memory, not `POSTGRES_URI`. The server reads `DATABASE_URI`, not `POSTGRES_URI` | VERIFIED source; runtime NOT_TESTED |
| Default binding | `127.0.0.1:2024` | VERIFIED |
| Remote access | Only with options such as `--host 0.0.0.0` or `--tunnel` (public Cloudflare tunnel), or a hosted deployment | VERIFIED options. **Current exposure UNKNOWN; no evidence of any** |
| CORS | `CORS_ALLOW_ORIGINS` default `*`, with credentials | VERIFIED. A web page open in the same browser might call it while it runs: INFERRED |
| Other effects | Loads `.env` (`"env": ".env"`), so live keys would be used unless demo mode is on | VERIFIED configuration |

**Conclusion:** Studio is a separate, unauthenticated developer server. It is outside the FastAPI boundary and does not weaken it directly, but any plan data put into it is unprotected, and every state field is writable there (`POST /threads/{id}/state`).

**Options (PROPOSED; owner choice at Wave 2, see decisions)**
- **S-a Remove** `langgraph.json` and `get_studio_graph()`. Simplest boundary; loses Studio.
- **S-b Developer-only:** keep, move `langgraph.json` out of the repository root, refuse to build in production and outside demo mode, document "loopback, no tunnel, synthetic data", delete `.langgraph_api/` after use.
- **S-c Authenticate it** with LangGraph's `auth` handler. Largest change; a second authentication implementation to maintain.

Recommended: S-a for the portfolio boundary, or S-b if Studio is needed. A route test cannot cover another server, so a test that the file is absent (S-a) or refuses (S-b) is needed.

## C. FastAPI ordering

### C.1 What happens before dependencies (VERIFIED, FastAPI 0.120.4)
1. The raw body is read and, for JSON, parsed (`routing.py:326-372`).
2. Dependencies run in order; router-level ones come first (`routing.py:634-638`; `dependencies/utils.py:598-649`). An exception raised there ends the request.
3. Path, query, header and **body model validation** run after the sub-dependencies (`utils.py:650` onward).
4. The endpoint runs only if there are no errors.

### C.2 Security effect of step 1

| Effect | Severity | Control |
|---|---|---|
| Unauthenticated memory and CPU for a large body | Resource issue, not an access issue | Body-size limit in a small ASGI middleware (AUTH-OD-16 values) |
| Malformed JSON gets 422 before 401 | Minor; reveals nothing about users or sessions | Accept, or fixed 422 text |
| Model validation errors echo input (`exception_handlers.py:25`) | Only after authentication | Custom handler without values (Wave 5) |

**No graph or checkpointer code can run in steps 1-3.** All such calls are in functions reached only from the endpoint's generator (`main.py:717-731`); `/health` reads only whether the graph exists (`:105`); startup builds the graph and opens the saver without using a thread (`server.py:59-83`). VERIFIED by source. Runtime proof is AT-24.

### C.3 Recommendation (PROPOSED)
- One `APIRouter(dependencies=[Depends(current_identity)])`; `/health` outside it; a route-inventory test.
- `current_identity` as a plain (non-async) function: FastAPI runs it in a thread pool (`utils.py:645`), so the SDK's blocking call stays off the event loop.
- A chain `current_identity` -> `resolved_session` -> endpoint. `resolved_session` takes the same body model; FastAPI counts same-named body fields once (`utils.py:843-851`). NOT_TESTED.
- **No custom route class and no authentication middleware.** Tests replace the dependency by override.

### C.4 Lock (Wave 3, for AUTH-OD-11)
In this version the response is awaited **inside** the dependency exit stack (`routing.py:107-113`), so a `yield` dependency would hold the lock for the whole stream and release it on completion, error or cancellation, including when the generator never starts. This is simpler than a custom response class. It depends on the framework version, so it needs a pinned version and AT-51. PROPOSED; NOT_TESTED.

## D. Firebase Admin SDK 7.8.0: credentials and verification

**Project ID is not a credential.** The project ID is a public identifier used to check `aud` and `iss`. A credential object is needed to build the client, and a real one only for calls to Firebase.

| Step | Needs project ID | Needs credential object | Needs a **real** credential | Contacts an external service |
|---|---|---|---|---|
| `initialize_app` | Option | Yes (defaults to ADC, loaded lazily) | No | No |
| First client construction | Yes (`ValueError` if absent) | `get_credential()` is called | No with K1; ADC must resolve with K2 | K1: no (session object only; installed `google-auth` `requests.py:501-541`). ADC: may probe |
| `verify_id_token` | Yes | - | No | Public certificate URL, when not cached |
| `check_revoked=True` | Yes | Yes | **Yes** | `get_user` call |
| User deletion and management | Yes | Yes | **Yes** | Yes |

| Strategy | Detail | Offline? | Label |
|---|---|---|---|
| K1 anonymous credentials + explicit `projectId` | Accepted type (`google.auth.credentials.Credentials`), wrapped by `_ExternalCredentials`; `AnonymousCredentials` is valid and adds nothing to requests | Yes | Source; NOT_TESTED. Official guide says a service account is required (DOCUMENTED), so this is outside the documented path |
| K2a ADC | Order: explicit environment file, gcloud files, App Engine, **metadata server** (`google/auth/_default.py:704-714`) | No | VERIFIED source |
| K2b Service-account file | Documented; secret handling | No | DOCUMENTED |
| K2c Refresh token | Documented | No | DOCUMENTED |
| K2d Other `google-auth` credentials (for example workload identity) | Accepted type; `projectId` must be explicit | No | Source |

**Failure behaviour**

| Condition | SDK result | Required mapping |
|---|---|---|
| No project ID | `ValueError` at client construction | Startup refusal |
| ADC not found (K2a) | `DefaultCredentialsError` | Startup refusal |
| Certificate endpoint down, timeout or non-200 | `CertificateFetchError` | 503 |
| Malformed certificate JSON | A `ValueError`, reported as an invalid token | Denied (401); logged as an infrastructure fault |
| Expired | `ExpiredIdTokenError` | 401 |
| Other claim or signature failure | `InvalidIdTokenError` | 401 |
| Non-numeric `iat` or `exp` | `TypeError` escapes (`google/auth/jwt.py:217, 228`; not caught by the SDK) | Wrapper catch-all: 401 |
| Other unexpected exception | Escapes | Wrapper catch-all: deny, never pass |
| User deleted, with `check_revoked` | `UserNotFoundError`, not an invalid-token type (inferred from source) | 401 |
| Default HTTP timeout | **120 seconds** | Set `httpTimeout` to a few seconds |

`auth_time` is not checked. `iat` and `exp` are checked by `google-auth`. `kid` must be present and known.

**Emulator bypass:** confirmed at v7.8.0 and documented ("Firebase Admin SDKs will accept unsigned ID Tokens"; "make sure *not* to set the environment variable in production"). `is_emulated()` is read on **every** verification; the client's endpoints are fixed at construction, so a later change splits the two.

**Required negative controls (PROPOSED)**
1. Startup fails if the variable exists in any environment, after `.env` has been loaded.
2. Every verification re-checks and denies if it appears later.
3. A test sets the variable and shows an unsigned token is refused by our verifier (AT-22) and that, with control 2 removed, the SDK accepts it (NC-10).

**Offline tests:** local RSA keys and a self-made certificate; stub at the public `requests` adapter level so that no private SDK attribute is patched; sockets blocked; K1 credentials. Feasible by source; NOT_TESTED.

**Feasibility: FEASIBLE for verification-only, subject to** the resolver (R-01, UNKNOWN) and proof that K1 works (V-14, NOT_TESTED).

## E. Wave 1 file location
`ai_service/__init__.py` and `ai_service/src/__init__.py` are empty (0 bytes, VERIFIED). A package at `ai_service/src/auth/` can be imported **without** importing `agentic`, so without loading `.env`, the logger, LangGraph or a database driver. `agentic/auth/` would load `.env` through `agentic/__init__.py`. PROPOSED.

New Wave 1 list: `ai_service/src/auth/{__init__,identity,settings,firebase_verifier,dependency}.py`; `ai_service/test/agentic/{auth_support,test_auth_settings,test_auth_verifier,test_auth_dependency}.py`; one line in `requirements.txt`.

## F. Technical readiness
**Wave 1 is technically ready to begin its first step (the resolver), not to be declared feasible end to end.** Two facts can only be settled by authorized work: R-01 (dependency fit) and V-14 (K1). Both have stop conditions.
