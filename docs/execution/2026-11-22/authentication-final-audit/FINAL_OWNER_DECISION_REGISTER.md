# Final owner decision register

2026-11-22. **Authoritative current status of every decision.** Earlier registers stay as history. A recommendation is not an approval. Status values: APPROVED, OPEN, DONE, DEFERRED, SUPERSEDED, DUPLICATE.

## 1. Counts

| Group | Count |
|---|---|
| AUTH-OD approved by the owner | **10** |
| AUTH-OD open, owner must decide | **21** (19 carried forward, 2 new: AUTH-OD-30, 31) |
| Of these, needed to start Wave 1 | 4: AUTH-OD-03 (provisional), 24, 25, 26 |

## 2. Approved (10; preserved, not reopened)

Evidence: owner's master briefing of 2026-11-22, section 2; reconciliation section 1. Owner action: none.

| ID | Approved value | Alternatives not taken | Security effect | Implementation | Blocking now |
|---|---|---|---|---|---|
| AUTH-OD-01 | Backend verification, server registry, internal thread ids | Localhost only | Closes the identity gap | Waves 1 to 3 | No |
| AUTH-OD-02 | Firebase Admin SDK preferred, subject to dependency and credential feasibility | `google-auth`; other library | Maintained verifier | Wave 1 | Condition open: AUTH-OD-26 |
| AUTH-OD-04 | Model H: `(verified_uid, public_session_id)` | Derived key; global key | Foreign records cannot match | Wave 2 | No |
| AUTH-OD-05 | Explicit `POST /sessions` | Implicit | Uniform 404 possible | Wave 2 | No |
| AUTH-OD-07 | Uniform 404 | Per-path messages | No existence leak; changes S1 at the API (CT-16) | Wave 2 | No |
| AUTH-OD-08 | No authentication-off mode in production; synthetic provider only under explicit local test configuration | Switch | No fail-open path | Waves 1, 5 | No |
| AUTH-OD-10 | Empty `user_id` 403; nested identity ignored | Ignore empty | Unambiguous identity | Wave 2 | No |
| AUTH-OD-14 | Old sessions not migrated or claimed | Claim by first use | No ownership takeover | None | No |
| AUTH-OD-17 | v1 and v1.1 preserved; new evaluation version | Edit labels | Comparable evidence | Wave 6 | No |
| AUTH-OD-21 | Each Wave needs explicit authorization | One blanket approval | Owner control | All | Form: AUTH-OD-25 |

## 3. Open (21): the owner must decide each

### 3.1 Needed for Wave 1

| ID | Recommended | Alternatives | Evidence | Security | Implementation | Blocks |
|---|---|---|---|---|---|---|
| AUTH-OD-03 Revocation | **Provisional:** no Firebase check in the local demo; our own tombstone from Wave 4. Before exposure: check on sensitive operations, failing closed | Every request; cached; never | Wave 0.1 section 3; SDK source | Revoked or disabled accounts work until expiry, about one hour | None in Wave 1 | Wave 1 (provisional); exposure (final) |
| AUTH-OD-24 Test isolation, RAM | **Approve boundary OEB-1** (test plan section 2): unit, component and application tests may run offline; network isolation is reported "not proven"; tests that claim isolation stay BLOCKED; 3 GB gate kept | All BLOCKED; unit and component only; owner runs a script with the adapter off and PostgreSQL stopped | CT-18; audit instruction section 6; AppContainer reports | Native code could in principle use the network | Runner in scratch | Every test |
| AUTH-OD-25 Authorization form | **One text naming Waves 1 to 3 now**, 4 to 6 by a later text; fixed stops; a complete backup first and one per Wave | Waves 1 to 6 in one text; one text per Wave | AUTH-OD-21; eight days to the demo | Fewer checkpoints if broader | Process | Wave 1 |
| AUTH-OD-26 SDK and credential | **`firebase-admin==7.4.0`**; resolver first (PyPI access); install only if no installed package changes; strategy K1. *Changes the earlier value 7.8.0* | (B) 7.8.0 with `requests` raised to 2.33 or later, a pinned-package change that also clears CVE-2026-25645; (C) `google-auth` 2.62.0 pinned with a project wrapper, no new packages, which changes AUTH-OD-02; K2 credential | Audit 4.2 | Verification code identical in 7.4.0 and 7.8.0. K1 undocumented (V-14). 15 new packages | `requirements.txt`, one line | Wave 1 |

If the resolver shows any change to an installed package, Wave 1 stops and returns with B and C; nothing is substituted.

### 3.2 Needed for Wave 2

| ID | Recommended | Alternatives | Evidence | Security | Implementation | Blocks |
|---|---|---|---|---|---|---|
| AUTH-OD-06 Registry storage | Memory, paired with MemorySaver; refuse a durable saver with a memory registry | PostgreSQL; Firestore server-only | Design section 6 | Single process | `session_registry.py`, `server.py` | Wave 2 |
| AUTH-OD-09 Profile content | Accept content; overwrite `user_id` and `session_id` | Server read (credential) | `main.py:629-637` | Forged content affects only the sender | `main.py` | Wave 2 |
| AUTH-OD-23 Studio | **S-a:** remove `langgraph.json` and `get_studio_graph()` | S-b developer-only refusal rules; S-c authenticate | Audit 4.8; no state after 2026-04-10 | Absence does not rely on a label | One deletion, one function | Only the claim "no unauthenticated path" |
| AUTH-OD-27 Existing tests | Fixtures in `conftest.py`, plus expectation changes that follow from AUTH-OD-07 or OD-R9, each listed first; hashes reported | New suites only | Manifest section 3: 27 files by search, 16 run start-up | A permissive fixture could hide a defect: NC-1 to NC-5 must fail | Tests | Wave 2 |
| AUTH-OD-31 (new) Framework advisories | **Accept for the loopback demo** with two rules: no decision uses `request.url`; no static files, forms or class endpoints are added. Upgrade is a separate programme | Upgrade Starlette and FastAPI now | NF-27: advisories for Starlette 0.49.3 fixed in 1.x; affected features not used (searched) | Residual until upgraded; must be closed before exposure | AT-47 asserts the rules | Exposure only |

### 3.3 Needed for Wave 3

| ID | Recommended | Alternatives | Evidence | Security | Implementation | Blocks |
|---|---|---|---|---|---|---|
| AUTH-OD-11 Lock | In-process; taken before the response; 409; **owned and released by the run, not by the response** | Response-scoped release; RD-14 (in generator, SSE busy) | Audit 4.5 | Response-scoped release can free a session too early | `session_runs.py`, `main.py` | Wave 3 |
| AUTH-OD-28 Sequential duplicates | Lock plus R3; no idempotency key | RD-14 option D | R3 SN2 | Own session only; a repeated free text after completion starts another run | None | Wave 3 |
| AUTH-OD-30 (new) Disconnected run | **The run continues to its next pause**, within a hard limit, keeping the session busy; and an interrupted session gets a clear message plus the existing redo | Cancel on disconnect (today's intent) plus the same recovery; leave as is | NF-15, NF-25 | Avoids half-finished state; a run the user left may still call models: bounded by the limit and at most 2 runs per user | `session_runs.py`; one branch in `_closing_event`; frontend Regenerate for that case | Wave 3 |

### 3.4 Needed for Wave 4

| ID | Recommended | Alternatives | Evidence | Security | Implementation | Blocks |
|---|---|---|---|---|---|---|
| AUTH-OD-12 Deletion | D1 client-coordinated; `auth_time` within 300 s for account deletion; cancel only before the first removal | D2 server-run with Admin credentials; 10 or 15 minutes | Lifecycle document; audit 4.6 | A closed browser leaves it unfinished, resumed at sign-in | Routes, registry, frontend | Wave 4 |
| AUTH-OD-13 Retention | Interim, synthetic data only: tombstone 24 h; unused session 24 h; audit 90 days; logs 30-day target, no automatic deletion; PostgreSQL none proposed | Other periods; legal review first | Consolidated register section 3 | Over- or under-retention. Not legal advice | Registry expiry | Wave 4 (tombstone only) |
| AUTH-OD-22 Deletion page | Correct the wording now (in Wave 2's frontend change); fix in Wave 4 | Fix the button alone; hide it | `profile/index.tsx:410, 419` | False promise today | 1 file, then 2 | Wave 4 |

### 3.5 Needed for Wave 5

| ID | Recommended | Alternatives | Evidence | Security | Implementation | Blocks |
|---|---|---|---|---|---|---|
| AUTH-OD-16 Limits, CORS, docs | Body 64 KB; text 4,000; UUID ids; 50 sessions and **2 active runs per user**; explicit CORS, no credentials; docs off; `/health` unchanged; rate limits later | Other values | NF-20; V-20 (size not measured) | Abuse and disclosure | `main.py`, `api.py` | Wave 5; body, session and run limits in Waves 2 and 3 |
| AUTH-OD-19 Identifiers and text | Identifiers out of prompts and logs; user and health text out of logs | Identifiers only; keep | AF-12, 13; NF-18 | Third-party and log exposure | Manifest Wave 5 | Wave 5 |
| AUTH-OD-20 Environment and tracing | Allow `dev`, `prod`, `production`, unset = `dev`; anything else stops start-up, also for `ENV`; force all four tracing variables off and call `configure(enabled=False)`; guard `PlanEvaluator` (OD-I) | Keep fallback | AF-19, NF-17, NF-24 | Mislabelled production; prompts to a third party | `env.py`, `plan_evaluator.py` | Wave 5; **you must check your `.env` values first** |

### 3.6 Exposure and data

| ID | Recommended | Alternatives | Evidence | Security | Implementation | Blocks |
|---|---|---|---|---|---|---|
| AUTH-OD-15 Hosting | Loopback, one worker, no hosting; refuse a worker count above 1 | Choose hosting | Design limits | In-memory parts are per process | Start-up check | Exposure |
| AUTH-OD-18 Independent review | Deferred; exposure blocked; every report says "not independently reviewed" | Named reviewer after Wave 3 | OD-R5 | Same author | None | Exposure |
| AUTH-OD-29 Studio data | Keep both copies, never load, decide deletion separately | Delete one or both | NF-16 | Unprotected local files of unknown content | None | Nothing |

## 4. OD-R1 to OD-R11

| ID | Status | Note |
|---|---|---|
| OD-R1 | APPROVED, DONE | Corrections C-1 to C-12 |
| OD-R2 | APPROVED, DONE | GAP-DEL-1 tracked |
| OD-R3 | APPROVED | Acceptance conditions, in the matrix |
| OD-R4 | SUPERSEDED by AUTH-OD-01 and 04 | Historical files keep UNDECIDED |
| OD-R5 | DEFERRED; DUPLICATE of AUTH-OD-18 | Decide there |
| OD-R6 | APPROVED, DONE | C-13, C-14 |
| OD-R7 | APPROVED, DONE | Gap register entry |
| OD-R8 | APPROVED | 100 samples, 50 iterations |
| OD-R9 | APPROVED | 403 on mismatch; Wave 2 |
| OD-R10 | DUPLICATE of AUTH-OD-03 | Not decided |
| OD-R11 | APPROVED with limits, DONE | C-15 |

None needs a new owner decision.

## 5. RD-1 to RD-14

| ID | Status | Relevance |
|---|---|---|
| RD-1, 2, 3, 5, 6, 7 | DONE (RAG v1.2) | Regression boundary only: not touched |
| RD-4 | DEFERRED | None |
| RD-8, 9 | DONE (agent v1.1) | Labels frozen |
| RD-10 | DONE as specification; AE-02 BLOCKED | Unrelated |
| RD-11 | APPROVED, DONE; expected-fail test not added | AE-17 changes only in v1.2 |
| RD-12 | DEFERRED until the demo | None |
| RD-13 | Not executed, BLOCKED (RAM, no disposable database) | AE-14, AT-27 |
| RD-14 | DONE as design; placement and response-scoped release would be SUPERSEDED by AUTH-OD-11 and 30 **if approved** | Wave 3 |

## 6. Other decisions found

| ID | Status | Effect |
|---|---|---|
| D-6 No commits before 30 Nov | In force | Backups, not commits |
| OD-E (20 Nov) per-session lock | DUPLICATE of RD-14 and AUTH-OD-11 | - |
| OD-H (20 Nov) SEC-01 before or after the demo | SUPERSEDED by AUTH-OD-25 | Its recommendation was "after the demo unless the demo leaves localhost"; weigh this |
| OD-I (20 Nov) `PlanEvaluator` | OPEN; folded into AUTH-OD-20 | - |
| OD-K (20 Nov) Wave-0 1C keying | OPEN, outside; keys will be the internal thread id | Not changed |
| R7a/OD-3, OD-4 | UNDER OWNER REVIEW | AUTH-OD-30's bound relies on OD-4's attempt limits; a separate hard limit is added so it does not depend on the review |
| `GOCARE_AUTH_MODE=off` (SEC-01 section 7); emulator switch (17 Nov A-1) | SUPERSEDED by AUTH-OD-08 | No switch |
| SEC-01 section 6 items 1 to 4 | SUPERSEDED by AUTH-OD-02/26, 09, 14, 08 | - |
| W1-A to W1-G | SUPERSEDED by AUTH-OD-25 (A), 26 (B to E), 03 (F), 24 (G) | - |
| A-0 to A-6 (WS-01D) | A-0 done; A-6 for U3 only; U3 prohibited here | Not used |

## 7. Change log

| Date | Entry |
|---|---|
| 2026-11-22 | Created. 10 APPROVED preserved. 21 OPEN. AUTH-OD-26 value changed; AUTH-OD-11 value corrected; AUTH-OD-30 and 31 added. Nothing adopted |

## 8. Owner approval of 2026-11-22 (evening) - authoritative from here

Source: owner briefing "Final owner approval and authentication Waves 1-3 execution". Where this section and sections 1 or 3 differ, **this section is current**; they are kept as history. The ten earlier approvals stand unchanged.

### 8.1 OWNER_APPROVED (named in the briefing)

| ID | Approved value | Limits set by the owner | Implementation |
|---|---|---|---|
| AUTH-OD-19 | Privacy boundary: no unnecessary identifiers, user or health text in ordinary logs; unnecessary identifiers out of prompts; no credentials, tokens or authorization headers in logs | Keep functionality and evaluation evidence; record unavoidable diagnostics | Wave 2 for the parts in `main.py` and `callbacks.py`; the rest is in Wave 5 files: **approved, not authorised for implementation now** |
| AUTH-OD-20 | Unknown environment names rejected; tracing forced off for local demo; no accidental activation | `.env` never opened or printed | Authentication part in Wave 1 `settings.py`. `env.py` and `plan_evaluator.py` are Wave 5 files: **approved, not authorised now** |
| AUTH-OD-23 | Project Studio entry point isolated or removed | No global package change; `.langgraph_api/` not touched or loaded | Wave 2 (`langgraph.json`, `get_studio_graph`) |
| AUTH-OD-24 | OEB-1; 3 GB gate | Network isolation NOT proven and never claimed | All tests |
| AUTH-OD-26 | `firebase-admin==7.4.0` first candidate, conditional | Scratch resolver first; no change to any installed package; K1 validated before project installation; no real credentials | Wave 1 |
| AUTH-OD-27 | Existing-test changes, **exact recorded scope only** | Any further test change is reported before it is made | Wave 2 |
| AUTH-OD-28 | Per-session lock, 409, R3 kept, no idempotency key | No multi-worker claim | Wave 3 |
| AUTH-OD-29 | Historical Studio data preserved | Never load, delete, overwrite, modify | None |
| AUTH-OD-30 | **Continue-to-safe-pause**; the run owns the lock until it has really ended or paused | Single process; closing a stream is not proof of cancellation | Wave 3 |
| NF-25 | Interrupted-session recovery in **Wave 2** acceptance (was Wave 3) | No HITL or approval bypass | Wave 2 |
| NF-26 | Deleted-thread behaviour: Wave 4 planning and relevant safe tests | No deletion functionality in Waves 1-3; no destructive lookup as proof | Planning |

### 8.2 OPEN (kept open by the owner)
AUTH-OD-12; AUTH-OD-13; AUTH-OD-16 (no part is approved by the briefing); AUTH-OD-22 (no part is approved by the briefing); hosting, deployment, TLS, production workers, exposure (AUTH-OD-15 included); real account deletion; PostgreSQL deployment or migration; independent review (AUTH-OD-18).

### 8.3 Not named in the briefing

| ID | What the briefing says | Status |
|---|---|---|
| AUTH-OD-25 | The briefing itself is the authorization for Waves 1-3 | SATISFIED BY THE BRIEFING |
| AUTH-OD-11 | Section 7 states the same rules (lock before streaming, 409, run-owned release) | REQUIRED BY SCOPE; not approved by name |
| AUTH-OD-06 | Section 6 requires a server-side registry; PostgreSQL is prohibited, so memory is the only permitted option | REQUIRED BY SCOPE; not approved by name |
| AUTH-OD-09 | Section 5: client identity cannot override verified identity. Whether other client profile content is accepted is not stated | PARTLY REQUIRED BY SCOPE; **confirmation requested** |
| AUTH-OD-03 | Real Firebase and real credentials are prohibited, so no revocation check is possible | Provisional value FORCED BY SCOPE; final policy OPEN |
| AUTH-OD-31 | Not mentioned | OPEN; blocks exposure only |

REQUIRED BY SCOPE is not OWNER_APPROVED. One sentence from the owner would settle 03, 06, 09 and 11.

### 8.4 Change log
| Date | Entry |
|---|---|
| 2026-11-22 21:14 | Section 8 added. 9 decisions and 2 findings recorded as approved. Nothing implemented: RAM gate not met |

## 9. Additional owner approval of 2026-11-22 (second message, recorded 21:21) - current

Supplements section 8. Replaces the statuses in 8.3 for AUTH-OD-03, 06, 09 and 11.

| ID | Status and approved value | Limits set by the owner |
|---|---|---|
| AUTH-OD-03 | **OWNER_APPROVED, provisional, local synthetic demo.** No Firebase revocation check; signature and claims always verified | Residual window documented; immediate rejection of disabled or deleted accounts not claimed; reassess before exposure; no real Firebase |
| AUTH-OD-06 | **OWNER_APPROVED.** In-memory registry, single process | No PostgreSQL; no multi-worker or restart claim; loss on restart documented |
| AUTH-OD-09 | **OWNER_APPROVED.** Permitted profile content accepted; identity fields always overwritten with the verified UID | Existing contract validation kept; no unrelated field silently dropped; profile, date and account-switch behaviour kept where compatible |
| AUTH-OD-11 | **OWNER_APPROVED.** Lock before `StreamingResponse`; 409; owned by the run; released only after the run has really ended or safely paused | Disconnect is not proof of termination |
| MG-1 to MG-3 | **OWNER_APPROVED**, three frontend test files, exact changes in manifest section 7 | Existing profile, date and account-switch assertions kept |
| MG-8 | **OWNER_APPROVED.** 15 minutes per graph run, then one cooperative cancel, wait for termination, verify no writes remain, then release | If termination is not confirmed: lock kept, session marked as requiring recovery, failure recorded. Limit is per run, not per session. Not claimed safe until tests pass |

**Still OPEN:** AUTH-OD-12, 13, 15, 16, 18, 22, 31, and the exposure items in 8.2.

| Date | Entry |
|---|---|
| 2026-11-22 21:21 | Section 9 added |

## 10. One-session execution message (2026-11-22) and one open question

Names AUTH-OD-25 as approved. Limits frontend changes to the files of MG-1 to MG-3. **Open: WB-1** - may Wave 2 change the frontend source files listed in manifest section 1 (without `pages/profile/index.tsx`, because AUTH-OD-22 is open)? Without it the cutover cannot be coherent. No answer was assumed.

## 11. Fourth owner message (2026-11-22, "Authentication completion and evaluation readiness")

| Item | Status |
|---|---|
| WB-1 | **OWNER_APPROVED**: frontend source files already enumerated in manifest section 1, without `pages/profile/index.tsx` |
| Phases B, C, D | Preparation authorised; no live model, no KB change, no DATA-02, no change to v1, v1.1 |
| AUTH-OD-19 in Wave 2 | Applied to two prompts and to user text in logs, in five files that the manifest lists under Wave 5 (one-session message section 8, gate A5.8). **Reported for confirmation** |
| Still OPEN | AUTH-OD-12, 13, 15, 16, 18, 22, 31 |
| New, for the owner | RM-1 to RM-4, AG-1 to AG-4, SI-D1 to SI-D3 (readiness packages) |
