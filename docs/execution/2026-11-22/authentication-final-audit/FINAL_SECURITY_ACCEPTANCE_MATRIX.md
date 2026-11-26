# Final security acceptance matrix

2026-11-22. Definitions of AT-01 to AT-51 and NC-1 to NC-9: `../authentication-architecture/AUTH_SECURITY_ACCEPTANCE_MATRIX.md` (unchanged). This file adds, assigns and states current status. **Every test below is NOT_EXECUTED (not written).**

Status values: COMPLETED, IMPLEMENTED_UNVERIFIED, VERIFIED_OFFLINE, VERIFIED_EMULATOR, VERIFIED_DISPOSABLE_DB, VERIFIED_BROWSER, NOT_EXECUTED, BLOCKED, KNOWN_FAILURE. A status changes only with recorded output: command, date, result.

## 1. Programme criteria (22, from the Wave 0 matrix)

| # | Criterion | Status now | Wave | Tests |
|---|---|---|---|---|
| 1 | Backend verifies ID tokens | KNOWN_FAILURE (no verifier) | 1, 2 | AT-01, 04, 07, 21 |
| 2 | Invalid and expired tokens rejected | KNOWN_FAILURE | 1, 2 | AT-01 to 06, 08 |
| 3 | Identity only from the verified UID | KNOWN_FAILURE | 2 | AT-10, 11 |
| 4 | Mismatch rejected before checkpoint access | KNOWN_FAILURE | 2 | AT-09 |
| 5 | Every operation checks ownership | KNOWN_FAILURE | 2 | AT-12 to 20, 47 |
| 6, 7 | Internal thread ids; public ids unusable | KNOWN_FAILURE | 2 | AT-19, 48 |
| 8 | Cross-user checkpoint access prevented | KNOWN_FAILURE (AE-17) | 2 | AT-12 to 20, 45 |
| 9 | HITL resume enforces ownership | KNOWN_FAILURE | 2 | AT-14 to 16 |
| 10 | Finalization enforces ownership | KNOWN_FAILURE | 2 | AT-17 |
| 11 | Checks before StreamingResponse | KNOWN_FAILURE | 2 | AT-24, 25 |
| 12 | Busy session 409 | KNOWN_FAILURE | 3 | AT-28 to 30 |
| 13 | Lock released on all paths, and only after the run ends | NOT_EXECUTED | 3 | AT-51, **52** |
| 14 | Deletion prevents new operations; honest partial failure | KNOWN_FAILURE | 4 | AT-31, 36 to 43 |
| 15 | Checkpoint deletion verified | NOT_EXECUTED (memory); BLOCKED (PostgreSQL) | 4 | AT-36, 37, **55** |
| 16 | No token or identifier leakage | KNOWN_FAILURE (identifiers) | 2, 5 | AT-32, 33, 35 |
| 17 | Production cannot use synthetic authentication | NOT_EXECUTED | 1 | AT-22 |
| 18 | Unknown environments fail closed | KNOWN_FAILURE | 5 | AT-23 |
| 19 | Existing workflow intact | NOT_EXECUTED (historical results only) | 2 to 6 | AT-50 |
| 20 | Evaluation reproducible | NOT_EXECUTED | 6 | v1.2 |
| 21 | Historical artefacts unchanged | COMPLETED for today (nine hashes) | all | Recheck per Wave |
| 22 | Independent review | BLOCKED (no reviewer) | - | AUTH-OD-18 |

## 2. Assignment of AT-01 to AT-51

| Wave | Exit tests |
|---|---|
| 1 | AT-01 to 05, 08, 21, 22 and the authentication part of 23 (component level); 06 asserts the documented window |
| 2 | AT-07, 09 to 20, 24, 25, 26, 32, 33 (ids), 34 (fields, body size), 44, 45, 47, 48, 49 (part), 56 (session cap) |
| 3 | AT-28 to 30, 51, 52, 53, 56 (run cap); lock and 409 parts of 24, 25, 44 |
| 4 | AT-31, 36 to 43, 55 |
| 5 | AT-23, 33, 34 (rest), 35, 47 and 49 (rest), 54 |
| 6 | AT-50 |
| Deferred or not applicable | AT-27 BLOCKED (disposable PostgreSQL); AT-46 not applicable unless a read endpoint is added |

## 3. New tests

| ID | Test | Pass condition | Env |
|---|---|---|---|
| AT-52 | Disconnect and checkpoint integrity. (a) while a node waits; (b) while `send` is paused; (c) before the first chunk; (d) during the write of a select; (e) during logistics reapproval; (f) server shutdown | In every part: the lock is busy until the run task is done; no checkpoint or write appears for the thread after release (count and latest id stable, sampled after several loop cycles and after 2 s); the next request sees a valid pause or the defined interrupted message; no session stays busy after the run ended | O |
| AT-53 | Interrupted session (NF-25): thread whose next node is not an approval step | Free text gives the defined message, runs nothing and writes nothing; redo works; select is rejected; approval is never skipped | O |
| AT-54 | Tracing: each of the four variables set to `true`, `GOCARE_TRACING` unset | `tracing_is_enabled()` is false; no LangSmith client is created by the application path or by `PlanEvaluator` | O |
| AT-55 | Deletion check (NF-26) | After deletion and the absence check, the thread id is in none of the saver's three stores | O |
| AT-56 | Limits: 51st session, third active run | 429, nothing allocated in saver or registry | O |

AT-05 gains: payload that is not an object; non-string token; exception text never logged. AT-22 gains: emulator variable set after start. AT-47 gains: no `request.url` use in the gate; documentation routes absent; Studio rule (AUTH-OD-23).

## 4. Negative controls

NC-1 to NC-9 as defined. **NC-10** (emulator refusal removed) kept. New:

| ID | Weakening (test only) | Must fail |
|---|---|---|
| NC-6b | Release the lock when the response ends instead of when the run ends | AT-52 |
| NC-11 | Force off only the two variables `env.py` sets today | AT-54 |
| NC-12 | Lock made independent of the resolved session | AT-24 (V-21) |

**A suite whose negative control does not fail is not accepted.** If NC-6b does not fail, AT-52 does not detect the defect and must be redesigned, not waived.

## 5. Behaviour that must not change

| Requirement | Guarded by (existing) |
|---|---|
| R3: free text while paused does not resume | `test_r3_hitl_input.py` |
| No unknown-option fallback | R3 SM, ST, L |
| No invented suppliers or prices; unknown cost is not zero | E-2, E-4, RAG and catalogue suites |
| Recovery uses the actual treatment date and days; missing evidence INCOMPLETE | S6-B1 suites |
| Finalization cannot bypass validation | L1 to L6, N4 to N9, P0-1 |
| Old sessions need reapproval | P0-1 S5, R3 TU1a and TU1b |
| S1 for a registered session with no checkpoint | `test_r3_s1_redo_session.py` (API expectation for unknown ids changes to 404: AUTH-OD-07) |

## 6. Agent Evaluation

| Version | Rule |
|---|---|
| v1, v1.1 | Files, labels and results unchanged. Re-run v1.1 unmodified; **AE-17 reads KNOWN_FAIL by construction**; changed test-file hashes are reported |
| v1.2 (new) | AE-17 rebound; AE-16 from AT-28 to 30, 52; AE-20 to AE-29; new gates HG-AUTHENTICATION, HG-DELETION. AE-02, AE-14 unchanged |
| Baseline | 148 collected, 146 passed, 2 skipped (21 Nov); overall KNOWN_HARD_GATE_FAILURE |

## 7. Reporting
Five separate reports: unit, integration, security acceptance, Agent Evaluation, manual or independent review. Skips stay skips. BLOCKED and NOT_EXECUTED never become PASS.

## 8. Status update (2026-11-22 evening)

| Item | Status |
|---|---|
| AT-01 to AT-56, NC-1 to NC-12 | NOT_EXECUTED (not written). RAM gate below 3 GB, no implementation |
| AT-53 (NF-25) | Moves to the Wave 2 exit list |
| AT-34 size limits, AT-56 | Out of Waves 2 and 3: AUTH-OD-16 open |
| AT-27, PostgreSQL variants; category 5 isolation; independent review | BLOCKED |
| B3 | NOT_EXECUTED, owner-run |
| Programme criteria 1 to 22 | Unchanged from section 1; criterion 21 re-verified today (hashes in `FINAL_TEST_EVIDENCE_REGISTER.md`) |

## 9. Additions from the second owner message (2026-11-22)

| ID | Wave | Test | Pass condition | Status |
|---|---|---|---|---|
| AT-06 (AUTH-OD-03) | 1 | Token of a disabled or deleted account | Accepted until `exp`; the window is documented as a limit, not a protection | NOT_EXECUTED |
| AT-11a (AUTH-OD-09) | 2 | Profile with several permitted fields plus foreign identity fields | Identity replaced by the verified UID; every other permitted field kept; contract validation still rejects invalid values | NOT_EXECUTED |
| AT-57 (MG-8) | 3 | Run exceeds the limit (short limit injected by the test) and stops on cancel | Exactly one cancel; lock busy until the task is done; no checkpoint or write after release; next request proceeds | NOT_EXECUTED |
| AT-58 (MG-8) | 3 | Run exceeds the limit and ignores the cancel | Lock **not** released; further requests 409; session marked as requiring recovery; failure recorded without user text or identifiers | NOT_EXECUTED |
| AT-59 (MG-8) | 3 | Two runs in one session, each under the limit, together over it | Neither is cancelled | NOT_EXECUTED |
| FT-1 to FT-3 (MG-1 to MG-3) | 2 | The two sync suites and the stub | All earlier profile, date and account-switch assertions still present and passing; every stream request carries the signed-in user's token | NOT_EXECUTED |
| NC-13 | 3 | Release the lock right after requesting the cancel | AT-57 or AT-58 must fail | NOT_EXECUTED |
| NC-14 | 2 | Send the stream request without `Authorization` | FT-1 and FT-2 must fail | NOT_EXECUTED |

## 10. Status after execution (2026-11-22)

| Item | Status |
|---|---|
| AT-01 to 05, 08, 21; AT-22; authentication part of AT-23 | **VERIFIED_OFFLINE, component level** (throwaway app, synthetic keys). Not verified on the real API |
| AT-06 | VERIFIED_OFFLINE as a documented limit: revocation is not checked |
| AT-12, 19, 20, 45, 48 | Registry rules VERIFIED_OFFLINE (unit); API part NOT_EXECUTED |
| AT-32 | Verifier and dependency VERIFIED_OFFLINE; API part NOT_EXECUTED |
| Programme criteria 1 to 10 | Still **KNOWN_FAILURE for the running service**: nothing is wired |
| AT-07, 09 to 18, 24 to 26, 44, 47, 49, 53 (NF-25); FT-1 to 3; NC-4, 5, 9, 12, 14 | BLOCKED by WB-1 |
| AT-28 to 30, 51, 52, 57 to 59; NC-6, 6b, 13 | NOT_EXECUTED (Wave 3) |
| Agent Evaluation v1, v1.1 | Files unchanged (hash check); not re-run as an evaluation |

## 11. Status after Waves 2 and 3 (2026-11-23 00:35)

| Item | Status |
|---|---|
| AT-01 to 05, 07 to 22, 24 to 26, 32, 33, 35, 44, 45, 48, 49, 53 | **VERIFIED_OFFLINE** on the real application (frontend parts with replaced fetch) |
| AT-06 | VERIFIED_OFFLINE as a documented limit |
| AT-23 | VERIFIED_OFFLINE at start-up of the API; `env.py` unchanged (Wave 5) |
| AT-28 to 30, 51, 52 a to f, 57 to 59 | **VERIFIED_OFFLINE**, one process |
| AT-34 | Field part only; size limits NOT_EXECUTED (AUTH-OD-16 open) |
| AT-47 | VERIFIED_OFFLINE; documentation pages still public (AUTH-OD-16 open) |
| AT-54 | API part VERIFIED_OFFLINE; `PlanEvaluator` NOT_EXECUTED (Wave 5) |
| AT-11a, FT-1 to FT-3, NC-12 to NC-14 | VERIFIED_OFFLINE; controls failed as intended |
| AT-27, 31, 36 to 43, 46, 55, 56 | BLOCKED or NOT_EXECUTED (PostgreSQL, Wave 4, AUTH-OD-16) |
| AT-50 | Backend, frontend and Agent v1.1 re-run green; B3 NOT_EXECUTED |
| Programme criteria 1 to 13 | VERIFIED_OFFLINE for the local synthetic demo |
| 14, 15 | NOT_EXECUTED (Wave 4) |
| 16 | VERIFIED_OFFLINE for the listed scope |
| 17 | VERIFIED_OFFLINE |
| 18 | VERIFIED_OFFLINE at API start-up only |
| 19 | VERIFIED_OFFLINE; B3 NOT_EXECUTED |
| 20 | v1.2 NOT_EXECUTED |
| 21 | COMPLETED (hashes) |
| 22 | BLOCKED |
