# WS-01 Authentication and session test matrix

Assessment date: 2026-11-21. **No test was written or run for this assessment.**
- **EXISTING** = present in the repository now (behaviour as recorded; not re-run today).
- **PROPOSED** = to be written only after an owner-approved implementation.

Proposed tests are offline: a fake verifier injected through a FastAPI dependency override, locally generated RSA keys, `MemorySaver`, synthetic sessions. Optional: one PostgreSQL opt-in test and one Firebase Auth emulator test.

## 1. Existing tests relevant to the boundary (none tests identity)
| Test | File | What it proves | What it does not prove |
|---|---|---|---|
| `test_S1_1..S1_5` | `ai_service/test/agentic/test_r3_s1_redo_session.py:56-118` | Redo for an unknown session is rejected before any write; a known session is not treated as unknown | Anything about *who* sends the request |
| `test_S1_PG1..PG4` (PostgreSQL opt-in; skipped without `GOCARE_TEST_POSTGRES_URI`) | same file `:151-217` | The same behaviour on PostgreSQL across restart | Identity |
| `test_R12_separate_threads_have_separate_budgets` | `test_od4_retry_budget.py:256` | Distinct thread ids do not share retry budgets | That a user cannot address another thread |
| `test_profile_from_request_uses_firebase_uid_and_page_fields` | `test_api_contract.py:50-58` | Body `user_id` is copied into the profile. This **documents current trust behaviour** | That the uid is verified |
| R3 suite (`test_r3_hitl_input.py`, e.g. SN2) | — | Choices must fit the paused step; a sequential duplicate is rejected | Ownership |
| B3 Playwright (`e2e/test_b3_demo_journey.py:345-354`) | browser | The request body carries `session_id`; the Origin header is checked | Has **no** `Authorization` assertion |
| Firestore rules (`frontend/test/rules/firestore-rules.test.mjs`, 11 tests, emulator) | frontend | Firestore owner-only access, including cross-user denial | Backend or checkpoints |
| AE-17 | `agent_scenarios_v1_1.json` (`known_fail`) | — | No executable test; KNOWN_FAIL from code evidence |

## 2. Proposed tests
Expected results describe the target behaviour under any option in `AUTH_SESSION_REMEDIATION_OPTIONS.md`. Option-specific notes are given where they differ.

| # | Case | Setup | Expected (PROPOSED) | Assertions | Status |
|---|---|---|---|---|---|
| T-01 | Missing token | No `Authorization` header | 401 before any graph access | `aget_state` / `aupdate_state` never called (spy); no checkpoint for the id; generic body | PROPOSED |
| T-02 | Invalid token: malformed, wrong signature, `alg=none` | Fake verifier rejects | 401 | As T-01; the token never appears in logs (log capture) | PROPOSED |
| T-03 | Expired token | `exp` in the past (local keys) | 401 "sign in again" | As T-01 | PROPOSED |
| T-04 | Wrong audience or issuer | Token for another project | 401 | As T-01 | PROPOSED |
| T-05 | Valid authenticated request | uid A, new session | Unchanged workflow; all existing workflow suites pass with an auth fixture | Regression: R3, S1, P0-1, OD-4, E-5a and B1 suites green | PROPOSED |
| T-06 | User A accesses User B's session (read via free text / HOLD) | B has a paused plan; A sends B's `session_id` | Not-found, identical to an unknown session | No pause payload or proposal of B in the response; B's checkpoint unchanged (checkpoint id equal before and after) | PROPOSED |
| T-07 | Cross-session resume (select) | B paused at medical or travel; A selects a valid B option id | Not-found; nothing written | B's state unchanged; B can still resume | PROPOSED |
| T-08 | Cross-session redo | As T-07 with redo | Not-found; nothing written | As T-07 | PROPOSED |
| T-09 | Cross-session finalize | B paused at logistics; A approves | Not-found; B not finalized | `final_proposal` of B absent; B can still finalize | PROPOSED |
| T-10 | Cross-session new run on B's finished thread | B finished; A sends free text with B's id | Not-found (B), or a separate thread (A) under Option A | B's thread has no new messages | PROPOSED |
| T-11 | Cross-session history | A lists or opens plans | Backend: no history endpoint exists (N/A). Firestore: existing rules tests cover the cross-user read | — | EXISTING (Firestore rules) / N/A (backend) |
| T-12 | Unauthorized checkpoint access via id enumeration | A sends random UUIDs | Not-found parity: same status, body and timing class as a foreign id | Response equality | PROPOSED |
| T-13 | Session identifier tampering | Non-UUID, oversize, path characters, `uidA:` prefix injection (Option A) | 422 for a malformed id; an injected prefix cannot reach another uid's key | Key-construction unit test; validator test | PROPOSED |
| T-14 | Identity mismatch: body `user_id` ≠ token uid | uid A token, body `user_id` = B | Rejected (403) or ignored; never used for access | Profile and key use uid A only | PROPOSED |
| T-15 | Identity mismatch with stored ownership | Ownership record (Option B) or key (A) says B; token A | Not-found | No write | PROPOSED |
| T-16 | First-creation race (Option B) | Two concurrent first requests for one id, different uids | Exactly one owner | One owner row; the other request gets not-found | PROPOSED |
| T-17 | Durable ownership across restart (PostgreSQL opt-in) | Disposable database only | Ownership preserved; isolation holds after restart | — | PROPOSED (requires owner approval of a disposable database) |
| T-18 | AE-17 executable conversion | — | AE-17 rebound to T-06..T-10; first as `xfail(strict=True)` before the fix, flipping to PASS after it | Runner verdict changes only through test evidence | PROPOSED (AE-17 status unchanged now) |

## 3. Evidence required to close AE-17
1. An owner-approved implementation of one remediation option.
2. T-06 to T-10 and T-12 to T-15 passing offline; T-17 on a disposable PostgreSQL database, if durable ownership is in scope.
3. AE-17 changed from `known_fail` to `offline_scripted`, bound to those tests, in a **new** dataset version; historical results untouched.
4. A full agent-evaluation run showing HG-CROSS-SESSION = PASS.

---

## 4. Addendum (WS-01A, 2026-11-21, OD-R3 approved): measurable acceptance conditions
Appended; §1-§3 above are unchanged. Corrections to §1-§3 are in `WS01_ASSESSMENT_CORRECTIONS.md`.

**Status:** these are **PROPOSED** acceptance conditions for a future, owner-approved SEC-01 implementation.
- No test listed here has been written or executed.
- No condition is met.
- None of them selects an architecture: wherever Options A and B differ, both variants are stated.

**Common definitions (used by every condition):**
- **D1 "Uniform not-found":** identical HTTP status code and identical response body, byte for byte, for an unknown session id and for another user's session id. This holds on **each** path: new run, free text while paused (HOLD), select, redo, resume, finalize and the closing read. The not-found response carries no timing guarantee. A timing condition is added only if the owner defines a measurable bound; until then "timing class" in T-12 is not an acceptance criterion.
- **D2 "State unchanged":** for the victim thread, the latest `checkpoint_id` and the total checkpoint count are identical before and after the rejected request, read through the checkpointer API (`aget_state` / `alist`) in the test, not through SQL.
- **D3 "No graph access":** spies on `aget_state`, `aupdate_state`, `astream_events` and `astream` record zero calls for the rejected request.
- **D4 "Token sentinel":** every test token contains a unique sentinel string. "Not logged" means the sentinel is absent from captured application logs **and** from any run-report file written during the test.

| AC | Condition | Measurable pass criterion | Tests (§2) |
|---|---|---|---|
| AC-1 | **Negative control** | With the ownership check deliberately disabled (test-only monkeypatch or fixture), T-06..T-10 **fail**. With the token check disabled, T-01..T-04 **fail**. Recorded once per suite version, like the B2 rules negative control | T-01..T-10 |
| AC-2 | Missing token | 401, the fixed generic body, D3 holds, D2 holds for any pre-existing thread | T-01 |
| AC-3 | Invalid token (malformed, bad signature, `alg=none`, unknown `kid`) | 401 for every variant, D3, D4 | T-02 |
| AC-4 | Expired token (`exp` in the past; also `iat` in the future) | 401 "sign in again", D3 | T-03 |
| AC-5 | Wrong audience or issuer | 401, D3 | T-04 |
| AC-6 | **Fail closed** | When the certificate source is unreachable, times out, or returns malformed keys: 401 or 503, **never** a processed request. D3 holds. No condition makes the verifier return success without a validated signature | new T-19 |
| AC-7 | **Revoked token / disabled user** (only if revocation checking is adopted; owner decision) | After revocation or disabling: 401 within the documented window (immediately with `check_revoked`; otherwise up to token expiry, about 1 hour, stated as an accepted limitation) | new T-20 |
| AC-8 | **Cross-user access** | For user A against user B's existing session, on every path in D1: D1, D2 and D3 hold (D3 for B's thread under Option B; under Option A the key never reaches B's thread). B can afterwards resume or finalize normally | T-06..T-10 |
| AC-9 | **Ownership before access or mutation** | Option B: the ownership check is the first state access of every request (call-order spy: ownership lookup before any checkpointer call). Option A: the `thread_id` passed to every checkpointer call is derived from the verified uid; a test asserts that no call receives a bare client `session_id` | T-06..T-10, T-13 |
| AC-10 | **Uniform not-found** | D1 for each path; T-12 with 100 random UUIDs gives a single distinct (status, body) pair, equal to the foreign-session pair | T-06..T-12 |
| AC-11 | **State unchanged after rejection** | D2 for every rejected request in AC-2..AC-8 and AC-14 | all rejection tests |
| AC-12 | **Token redaction** | D4 across the whole suite, including failure paths and exception logging (`main.py:735` pattern); also no session id in clear text if OBS-01 redaction is adopted | all |
| AC-13 | **Ownership across restart** (PostgreSQL opt-in, disposable database only) | After a process restart, owner A resumes their own session; user B still gets D1; ownership records (Option B) or keys (Option A) survive. Runs only with `GOCARE_TEST_POSTGRES_URI`; otherwise reported as SKIPPED, never as passed | T-17 |
| AC-14 | **Concurrent creation / registration** | Two concurrent first requests with the same `session_id` and different uids. Option B: exactly one ownership record, the other request gets D1, D2 holds for the winner. Option A: two independent threads, no cross-contamination. Run 50 iterations without a failure | T-16 |
| AC-15 | **Account deletion and checkpoint lifecycle** (GAP-DEL-1) | After deleting user A: every thread of A is deleted or unreachable (D1 for each), per the owner-approved retention policy. Cleanup is idempotent (a second run is a no-op). An injected failure at each step leaves a recorded, retryable state; the user-facing result reflects it | new T-21 (design depends on DEL-1c/1d/1g) |
| AC-16 | **Identity mismatch** | Body `user_id` ≠ token uid: rejected (403) or ignored, per an owner decision recorded before implementation. In both cases the profile, key and ownership use the token uid only | T-14, T-15 |
| AC-17 | **Regression vs the 21 Nov baseline** | Full Agent Evaluation v1.1 on the same runner and dataset (`bfe7ebac…`). Baseline 2026-11-21: 148 collected, **146 passed, 2 skipped** (AE-14 PostgreSQL), 0 failed; 16 PASS, 1 PASS_PARTIAL, 1 KNOWN_FAIL, 1 BLOCKED, 1 NOT_EXECUTED. After SEC-01: 0 failed; no scenario verdict worsens; every gate other than HG-CROSS-SESSION is unchanged; HG-CROSS-SESSION becomes PASS only through executable tests bound to AE-17 in a **new** dataset version. Skips are reported as skipped | full run |
| AC-18 | Frontend | 401 → exactly one forced token refresh, then a sign-in prompt; 404 → "plan not found"; B3 asserts that an `Authorization` header is present without logging its value | frontend + B3 |
| AC-19 | Production refusal | If an auth-off switch (e.g. `GOCARE_AUTH_MODE=off`) is adopted, startup with it in production fails (startup test) | new T-22 |

**Reporting rule:** a condition is met only by recorded test output from an executed run, with command, date, commit and result. Prepared, skipped, xfailed or not-executed tests are reported as such and never counted as passed.

---

## 5. WS-01B decision status of the acceptance conditions (appended 2026-11-21)
Appended; §1-§4 above are unchanged. This section states which §4 conditions are approved, approved with a decided value, or still undecided. Everything remains **PROPOSED for a future implementation**: nothing was written, executed or met.

| AC | Status after WS-01B | Detail |
|---|---|---|
| AC-1..AC-6, AC-8, AC-11, AC-12, AC-15, AC-17..AC-19 | **APPROVED** as acceptance requirements (OD-R3) | As written in §4 |
| AC-9, AC-13, AC-14 (Option-specific variants) | **APPROVED**; variant **UNDECIDED** | The Option A or Option B wording applies once OD-R4 is decided; both variants are retained |
| AC-10 | **APPROVED**; threshold decided (OD-R8) | At least **100** random UUID samples |
| AC-14 | **APPROVED**; threshold decided (OD-R8) | At least **50** concurrent-creation iterations |
| AC-16 | **APPROVED; resolved** (OD-R9) | See AC-16 below |
| AC-7 | **NOT DECIDED** (OD-R10) | See AC-7 below |

**Threshold statement (OD-R8):** the 100-sample and 50-iteration values are **initial minimum regression thresholds**. Meeting them shows that the tested behaviour held on those samples and iterations. It is **not** proof of exhaustive security, of the absence of timing side channels, or of concurrency correctness under all interleavings.

**AC-16 (revised by OD-R9; supersedes "rejected (403) or ignored" in §4):**
1. The request has a successfully verified Firebase token, and the body `user_id` is **present and differs** from the token uid → **HTTP 403**. No graph or checkpoint access (D3), state unchanged (D2).
2. `user_id` **absent** (or null) → the verified token uid is used.
3. `user_id` **equal** to the token uid → processed normally.
4. In every case the profile, thread key and ownership use the **verified uid only**. A client value never overrides it.
5. **Order (proposed):** token verification (401 on failure) → identity mismatch (403) → ownership (uniform not-found, D1). The 403 is decided from the request alone, without reading any checkpoint, so it reveals nothing about whether a session exists.

Tests: T-14 (mismatch → 403), plus PROPOSED cases for absent `user_id` and equal `user_id`. Not implemented.

**AC-7 (OD-R10: NOT DECIDED).** The policy is not selected. The decision must compare:

| Criterion | Without revocation checking | With revocation checking |
|---|---|---|
| Security benefit | A revoked or disabled user keeps access until token expiry (Firebase ID tokens are short-lived, about 1 hour) | Access ends at the next request after revocation or disabling |
| Firebase dependency and availability | Signature check against cached Google public keys only | Adds a lookup to Firebase on each request or cache miss; Firebase availability becomes part of request availability |
| Request latency | No extra network call when keys are cached | An extra call per request unless cached; the caching window reintroduces a delay |
| Failure behaviour | Only key fetching can fail (fail closed, AC-6) | The revocation lookup can also fail; it must fail closed or follow an explicitly accepted degraded mode |
| Limitations | Expiry window; disabled accounts not detected until expiry | Depends on the verification library: per WS-01 C-11 (M-3), library choice and revocation support are part of the same open decision |

Until OD-R10 is decided, AC-7 is **not** an acceptance requirement. Whichever policy is chosen, its window must be documented as an accepted limitation or tested.
