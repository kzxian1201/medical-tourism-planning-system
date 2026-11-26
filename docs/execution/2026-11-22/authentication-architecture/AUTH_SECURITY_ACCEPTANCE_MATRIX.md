# Authentication security acceptance matrix

Date: 2026-11-22. **All AT tests are PROPOSED: none is written, run or passed.** Extends `security-assessment/AUTH_SESSION_TEST_MATRIX.md` (T-nn, AC-n), which is unchanged. Findings AF-nn: `AUTH_THREAT_MODEL_AND_ROOT_CAUSE.md`. Decisions AD-n: `AUTH_TARGET_ARCHITECTURE.md`.

## 1. Definitions
- **Identities:** synthetic `uid-A`, `uid-B`. Tokens are made with locally generated RSA keys and a stub key source. No real token, user or project.
- **Sessions:** `SA` (owned by A) and `SB` (owned by B), created through the registry. `SU` is a random unknown UUID. Pauses use the demo scenario with scripted agents.
- **Env O:** offline, `TestClient`, `MemorySaver`, memory registry, network blocked. **Env P:** disposable PostgreSQL, opt-in, reported as skipped when not configured. **Env F:** frontend unit tests. **Env B:** browser E2E with the synthetic account, owner-run.
- **Spies:** on `aget_state`, `aupdate_state`, `astream`, `astream_events`, and on saver `aget_tuple`, `aput`, `aput_writes`, `adelete_thread`.
- **CP=0:** every spy records zero calls. **Graph No:** no node runs, agent call count zero.
- **U (unchanged):** latest checkpoint id and checkpoint count of the victim thread are the same before and after, read through the saver (D2).
- **404U:** status, body and headers (except date and request id) identical to those for `SU` (D1). No timing claim.
- **Existing coverage** is what the repository holds now; it was not re-run.

## 2. Authentication

| ID | Preconditions and fixture | Action | Expected | State | CP | Graph | Env | Existing | New |
|---|---|---|---|---|---|---|---|---|---|
| AT-01 | `SB` paused | Chat without `Authorization` | 401, `WWW-Authenticate: Bearer`, fixed body | U | 0 | No | O | None | Yes (T-01, AC-2) |
| AT-02 | `SB` paused | Malformed; bad signature; `alg` none, HS256, ES256; unknown `kid`; no `kid` | 401 each | U | 0 | No | O | None | Yes (T-02, AC-3) |
| AT-03 | - | `exp` in the past | 401 | U | 0 | No | O | None | Yes (T-03, AC-4) |
| AT-04 | - | Wrong or missing `aud`; wrong `iss`; empty, missing, non-string or over-long `sub`; future `auth_time` | 401 each | U | 0 | No | O | None | Yes (T-04, AC-5; AF-20) |
| AT-05 | - | Future `iat`; non-numeric `iat` or `exp` | 401; no exception escapes | U | 0 | No | O | None | Yes |
| AT-06 | Only if AUTH-OD-03 adopts checking | Revoked token; disabled user (stub) | 401 in the documented window; lookup failure fails closed | U | 0 | No | O | None | Conditional (AC-7 **not decided**) |
| AT-07 | `SA` new | Valid A token | 200; workflow as today | Normal | >0, only A's thread | Yes | O | R3, S1, E-5A suites (no identity) | Yes (T-05) |
| AT-08 | - | Basic scheme; two headers; token in the query string | 401 | U | 0 | No | O | None | Yes |
| AT-21 | Key source down, times out, malformed; with and without cached valid keys | Valid A token | No usable key: 503. Cached valid key: 200. Never processed unverified | U on 503 | 0 on 503 | No on 503 | O | None | Yes (AC-6) |

## 3. Identity consistency

| ID | Preconditions | Action | Expected | State | CP | Graph | Env | Existing | New |
|---|---|---|---|---|---|---|---|---|---|
| AT-09 | `SA` | A token, body `user_id` = uid-B | 403 | U | 0 | No | O | `test_profile_from_request_uses_firebase_uid_and_page_fields` documents the opposite (trust) | Yes (T-14, AC-16) |
| AT-10 | `SA` | `user_id` absent; null; equal | 200; stored profile uid is uid-A | Normal | >0 | Yes | O | As above | Yes |
| AT-11 | `SA` | Nested profile `user_id` and `session_id` of B; empty-string body `user_id` | Nested ignored; empty string 403 | Profile uid-A | >0 / 0 | Yes / No | O | None | Yes (AUTH-OD-10) |

## 4. Session ownership and HITL

Each is run for a foreign session and compared with `SU`.

| ID | Preconditions | Action by A | Expected | State of B | CP | Graph | Env | Existing | New |
|---|---|---|---|---|---|---|---|---|---|
| AT-12 | `SB` paused (medical, travel, logistics) | Free text with `SB` | 404U, no payload of B | U | 0 | No | O | HL1-HL4 (same user only) | Yes (T-06) |
| AT-13 | `SB` finished | Any request with `SB` | 404U, no proposal | U | 0 | No | O | None | Yes |
| AT-14 | `SB` paused | Redo, each target | 404U | U; B can still redo | 0 | No | O | S1_1-S1_5 (unknown only) | Yes (T-08) |
| AT-15 | `SB` paused | Select a valid B option | 404U | U; B can still select | 0 | No | O | R3 SM, ST, L tests | Yes (T-07) |
| AT-16 | `SB` paused | Resume-shaped requests, including `status: resume` | 404U | U | 0 | No | O | None | Yes |
| AT-17 | `SB` at logistics pause | Approve | 404U | No `final_proposal`; B can finalize | 0 | No | O | L1-L6, N4-N9 | Yes (T-09) |
| AT-18 | `SB` finished | New run with `SB` | 404U | U; B's profile unchanged | 0 | No | O | None | Yes (T-10; AF-07) |
| AT-19 | - | `session_id`: not a UUID, too long, path characters, `uid-B:` prefix, B's internal thread id | 422 or 404U | U | 0 | No | O | None | Yes (T-13) |
| AT-20 | - | 100 random UUIDs per path | One distinct response, equal to foreign | No saver entry created | 0 | No | O | None | Yes (T-12, AC-10) |
| AT-45 | A registry record for B that uses the same `session_id` as A's (test-only insert) | A and B each chat | Two separate threads; no shared content | Independent | Own thread only | Yes | O | R12 (separate budgets) | Yes (AC-14) |
| AT-46 | If a read endpoint is added | A reads `SB` | 404U | U | 0 | No | O | None | Conditional |
| AT-48 | Spy on every `thread_id` argument | Full A workflow | Every id equals A's internal id; none equals a client value; the id is in no response | - | Only A's | Yes | O | None | Yes (AC-9) |

## 5. Streaming, limits, configuration

| ID | Preconditions | Action | Expected | CP | Graph | Env | Existing | New |
|---|---|---|---|---|---|---|---|---|
| AT-24 | Order spy | Requests failing at each gate | Verifier, mismatch, registry, lock, then any checkpoint call | 0 before the gate | No | O | None | Yes |
| AT-25 | - | Each rejection (401, 403, 404, 409, 503) | JSON error, not `text/event-stream`, no SSE bytes | 0 | No | O | None | Yes |
| AT-34 | - | Oversize body, long `user_input`, unknown fields | 413 or 422; values not echoed | 0 | No | O | None | Yes |
| AT-22 | `GOCARE_AUTH_MODE=off`, similar variables, missing project id | Start; request | Variables have no effect; missing project id stops startup | 0 | No | O | Demo-mode refusal tests | Yes (AC-19) |
| AT-23 | `GOCARE_ENV` unset, `dev`, `prod`, `Prodution` | Request without token | 401 in every case | 0 | No | O | `test_env.py` | Yes (AF-19) |
| AT-47 | - | Enumerate routes | All but the allow-list require identity; docs routes per AUTH-OD-16 | 0 | No | O | None | Yes |
| AT-49 | Allowed and other origin | Preflight with `Authorization`; 401 response | CORS headers right; preflight needs no token | 0 | No | O | B3 checks origin only | Yes |

## 6. Restart and concurrency

| ID | Preconditions | Action | Expected | State | CP | Graph | Env | Existing | New |
|---|---|---|---|---|---|---|---|---|---|
| AT-26 | `SA` paused, memory | New process; free text, select, redo | 404U on all three | No new thread | 0 | No | O | None (U3 not executed) | Yes (AF-18) |
| AT-27 | `SA` paused, PostgreSQL | Restart; A resumes; B tries | A continues; B 404U | Kept | A only | A only | P | DB-01, S1_PG | Yes (AC-13) |
| AT-28 | `SA` paused | Two identical selects together | One 200, one 409 | One resume | One set | Once | O | SN2 sequential | Yes (CC-1) |
| AT-29 | `SA` paused | Two different selects; select and redo | One applied | Consistent | One set | Once | O | None | Yes (CC-2, CC-3) |
| AT-30 | A run active | Resume or free text | 409 | U | 0 for the second | No | O | None | Yes (CC-4) |
| AT-31 | A run active | Delete session | Run ends or is cancelled, then deleted; stays absent | Absent | Delete last | Stopped | O, P | None | Yes (V-3) |
| AT-51 | Lock held | Disconnect before and after the first chunk; provider failure | Lock released; next request proceeds | Consistent | - | - | O | None | Yes (CC-6, CC-7, V-4) |

## 7. Leakage

| ID | Action | Expected | Env | Existing | New |
|---|---|---|---|---|---|
| AT-32 | Whole suite with sentinel tokens | Sentinel in no log, report or response | O | `test_report_never_contains_prompt_text` | Yes (AC-12) |
| AT-33 | Success, denial, error paths | No clear UID, session id, internal thread id or user text in logs and reports; denials produce an audit event | O | None | Yes |
| AT-35 | Capture agent inputs with spy agents | No `user_id` or `session_id` in any prompt; other content unchanged | O | Prompt integrity tests | Yes (AUTH-OD-19) |

## 8. Deletion

| ID | Preconditions | Action | Expected | Residual check | Env | Existing | New |
|---|---|---|---|---|---|---|---|
| AT-36 | `SA` paused | A deletes `SA` | 204 or complete; later use 404U | Thread absent | O, P | None | Yes |
| AT-37 | A has several sessions | Account deletion | Complete; sessions absent; B unaffected | Registry, saver | O, P | None | Yes (T-21, AC-15) |
| AT-38 | Run active | Account deletion | No resurrection | Absent after a delay | O, P | None | Yes (AF-17) |
| AT-39 | Saver fails on the second thread | Delete; retry | First reports incomplete; retry completes | Absent | O, P | None | Yes |
| AT-40 | Account deleted, token still valid | Create; chat | Refused | None created | O | None | Yes |
| AT-41 | Already deleted | Delete again | Same success, no error | - | O | None | Yes |
| AT-42 | - | A deletes `SB`; old `auth_time` | 404U; 401/403 for old sign-in | B unchanged | O | None | Yes |
| AT-43 | Frontend | Deletion form: wrong password, backend incomplete, Firestore failure, success | Credentials are passed; message matches the true state; Auth user deleted last | - | F, B | None | Yes (AF-15) |

## 9. Frontend and regression

| ID | Action | Expected | Env | Existing | New |
|---|---|---|---|---|---|
| AT-44 | 401 once, 401 twice, 404, 409, 503; sign-out mid-stream | One forced refresh and retry; sign-in prompt; clear messages; stream aborted; token never stored or logged | F | None | Yes (AC-18) |
| AT-50 | Existing suites, B3, Agent Evaluation v1.1 | No regression against recorded baselines | O, B | All | Re-run only |

## 10. Negative controls

| ID | Deliberate weakening (test-only) | Must fail |
|---|---|---|
| NC-1 | Verifier returns a fixed identity | AT-01 to AT-05 |
| NC-2 | Issuer check removed | AT-04 |
| NC-3 | Registry ignores UID | AT-12 to AT-18, AT-45 |
| NC-4 | Thread id taken from the request | AT-19, AT-48 |
| NC-5 | Gate moved inside the generator | AT-24, AT-25 |
| NC-6 | Lock disabled | AT-28 to AT-30 |
| NC-7 | Deletion without lock or re-check | AT-31, AT-38 |
| NC-8 | Token added to a log line | AT-32 |
| NC-9 | Mismatch check removed | AT-09 |

A suite whose negative control does not fail is **not** accepted.

## 11. Rejected-request rule
A rejected request must not read another user's checkpoint, modify another user's state, resume a graph, trigger finalization, or send any stream bytes before authorization completes. CP=0, U and AT-25 measure this.

## 12. Coverage summary

| Area | Existing | Missing |
|---|---|---|
| Token verification | None | All |
| Identity consistency | Documents present trust behaviour | All |
| Cross-user isolation | None (AE-17 has no bound test) | All |
| HITL validity (same user) | Strong: R3, S1, P0-1, S5, E-5A | Cross-user variants |
| Finalization gates | Strong: L1-L6, N4-N9, R7a | Cross-user variants |
| Concurrency | Sequential duplicate only | All concurrent |
| PostgreSQL restart | Opt-in; skipped by default | With ownership |
| Deletion | None | All |
| Leakage | Report prompt text only | Tokens, ids |
| Firestore rules | 11 emulator tests (recorded 17 Nov) | Unchanged |

## 13. Agent Evaluation integration

**Baseline (recorded 2026-11-21, not re-run):** dataset `bfe7ebac…`, 148 collected, 146 passed, 2 skipped; 16 PASS, 1 PASS_PARTIAL, 1 KNOWN_FAIL, 1 BLOCKED, 1 NOT_EXECUTED; HG-CROSS-SESSION KNOWN_FAIL; HG-INVALID-RESUME PASS_WITH_UNTESTED_SCENARIOS; overall KNOWN_HARD_GATE_FAILURE. VERIFIED from the result file.

### 13.1 Existing scenarios

| Scenario | Change |
|---|---|
| AE-17 | Only in a **new dataset version**: `known_fail` to `offline_scripted`, bound to AT-12 to AT-20, AT-45, AT-48, after they pass |
| AE-16 | Stays PASS_PARTIAL until AT-28 to AT-30 pass (P1). Authentication does not resolve it |
| AE-14 | Still `offline_postgres`; skipped tests stay NOT_EXECUTED. AT-27 may be added later |
| AE-02 | Unchanged, BLOCKED: no intent stage; unrelated to authentication |
| All others | Labels unchanged. Their tests may need fixtures, which changes `test_file_sha256` in results and must be reported |

### 13.2 New scenarios (PROPOSED, new version only)

| ID | Title | Gate |
|---|---|---|
| AE-20 | Request without a valid identity | HG-AUTHENTICATION (new) |
| AE-21 | Body identity differs from token | HG-AUTHENTICATION |
| AE-22 | Foreign resume, redo, select, free text | HG-CROSS-SESSION |
| AE-23 | Foreign finalization | HG-CROSS-SESSION, HG-FINALIZE-VALIDATION |
| AE-24 | Verifier outage | HG-AUTHENTICATION |
| AE-25 | Concurrent duplicate | HG-INVALID-RESUME |
| AE-26 | Deleted account leaves no reachable plan | HG-DELETION (new) |

New gates and scenarios need AUTH-OD-17. v1 and v1.1 files and results stay untouched; `test_agent_eval_v1_1.py` pins AE-17 as known_fail in v1.1 (VERIFIED `:53-57`).

### 13.3 Hard gates before authentication is accepted
1. HG-CROSS-SESSION PASS through executable tests. 2. HG-AUTHENTICATION PASS. 3. No other gate worsens. 4. HG-FINALIZE-VALIDATION, HG-UNAPPROVED-TRANSITION, HG-INVALID-RESUME, HG-RECOVERY-PASS unchanged. 5. Negative controls recorded. 6. R3, S1, P0-1, OD-4, R7a, E-5A suites green.

AE-16 full PASS is required before exposure, not for P0 acceptance alone (AUTH-OD-11).

### 13.4 Comparison method
1. Re-run v1.1 unchanged: same dataset hash and runner hash; report every changed test-file hash. **AE-17 will still read KNOWN_FAIL in v1.1 by construction**, because its verdict comes from the dataset; that is expected and must not be edited.
2. Run the new version; compare per scenario; explain every difference.
3. Skips are reported as skips. No verdict changes without test evidence.
4. No label outside AE-17 and the new scenarios changes without authorization.

The full Agent Evaluation was not executed for this review.
