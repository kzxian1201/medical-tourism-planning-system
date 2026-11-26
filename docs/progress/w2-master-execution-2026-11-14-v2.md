# GoCare Master Progress & Execution Report — 2026-11-14 (v2)

> Superseded by `w2-master-execution-2026-11-14-v3.md` (same day). This version is kept as history.

Follows `w2-master-execution-2026-11-14.md` (v1, kept unchanged as the historical baseline of this
date). Execution: "Owner-Approved Priority Stabilisation & Execution Plan" (2026-11-14).
Branch `overhaul/2026-11`, HEAD `045948d`. **Nothing staged, committed or pushed.** No live model,
Firebase or database call. Nothing here is ACCEPTED on the owner's behalf.

## 1. Executive summary
- **Done in this execution:**
  - destination lock against agents (Wave 2, D-2 part);
  - C7 prompt integrity (Wave 3);
  - R7a review, which found one new gap, now recorded as a strict xfail;
  - corrections to two stale records.
- **Blocked with a design proposal:**
  - **bounded retry** (Wave 1.2): SDK retries are not bounded today, and bounding them changes
    every planner agent;
  - **destination trust gate and fixture migration** (Wave 2): there is no user-side path to select
    or confirm a destination, so every plan would stop.
- **Tests:**
  - final backend run: 1120 passed, 9 skipped, 8 xfailed (7 known + 1 new R7a-review gap), 0 XPASS, 0 failed;
  - contract check in sync; `git diff --check` clean.
- **Week 2 is not complete:** criteria 2, 3, 5 and 6 FAIL (§11).
- **C8 (no authentication) is deployment-blocking** (§10).

## 2. Verified repository state
| Item | Before this execution | After |
|---|---|---|
| Branch / HEAD | `overhaul/2026-11` / `045948d` | unchanged |
| `git status --porcelain` | 64 entries, nothing staged | 71 entries, nothing staged (§13) |
| Backups `backup/c2-before-r3`, `backup/r2-7009104`, `backup/r3-s1-before-integration` | `35d9ce8`, `7009104`, `35d9ce8` | unchanged |

Scratch copies of every file before it was edited are in the session scratchpad (`wave_pre/`),
to support the per-hunk attribution in §13.

## 3. Historical baseline vs current results
| Run | Passed | Skipped | XFAIL | XPASS | Failed |
|---|---|---|---|---|---|
| v1 baseline [historical, 2026-11-14 run 1] | 1082 | 9 | 8 | 0 | 0 |
| v1 after R7a [historical, 2026-11-14 run 1] | 1090 | 9 | 7 | 0 | 0 |
| Destination lock, before test updates [run 2026-11-14] | 1084 | 9 | 7 | 0 | **6**: the accepted tests that pinned the old "agents may write the destination" behaviour; updated in Wave 2 |
| After destination lock and C7 [run 2026-11-14] | 1120 | 9 | 7 | 0 | 0 |
| Final, after the R7a-6 gap test [run 2026-11-14] | 1120 | 9 | 8 | 0 | 0 |

## 4. Owner Decision Register
| # | Decision | Status | Source |
|---|---|---|---|
| OD-1 | Bounded retry, fail-closed: 3 total attempts; retry only transient failures | **Confirmed** | Owner plan §0.A |
| OD-2 | User Intent Sovereignty: agents suggest, never replace hard requirements | **Confirmed** | §0.B |
| OD-3 | Destination change: requires explicit acceptance; invalidates downstream evidence; no stale PASS | **Confirmed** | §0.C |
| OD-4 | D-2: agents locked out of the destination fields | **Applied** under OD-2 (Wave 2) | §0.B, §3.4 |
| OD-5 | D-4 (C7): point the prompts at request sections; send the context they need per request | **Applied** under the preferred approach of plan §4 | §4 |
| TD-1 | Retry layer and SDK bounding: planner SDK attempts (Gemini default 6) need `max_retries=1` for every planner agent | **Pending owner** | §6 |
| TD-2 | What an empty logistics result means (failure, or skipped) | **Pending owner** (R7a-6 gap) | §6 |
| PD-1 | D-1: country/city reference source. None exists in the project | **Pending owner** | §7 |
| PD-2 | Destination input and confirmation contract (UI field + API + confirmation event) | **Pending owner** | §7 |
| PD-3 | D-3: hotel/flight matching rules. Not recovered. Flights carry IATA codes only, and nothing resolves them | **Pending owner** | §7 |
| PD-4 | D-5: fixture migration of the 281 affected tests. Unblocked once PD-2 fixes the data contract | **Pending owner** (after PD-2) | §7 |
| PD-5 | R4 field contract; R5 exchange-rate source; R6 policy contract | **Pending owner** | §9 |
| PD-6 | Session ownership and auth design, and when to do it (C8) | **Pending owner** | §10 |
| PD-7 | Accept R7a (exception path) | **Pending owner**; recommendation in §6 | §6 |

## 5. User Intent Sovereignty
The user owns their planning intent. Agents may search, verify, warn and suggest. They may not
replace, downgrade or assume acceptance of a hard requirement.

Enforced in deterministic code today:
- `origin_city` (2026-11-13), and now `destination_country` and `medical_destination_city`: agents
  cannot set, change or clear them;
- trip dates and `treatment_date` (S6-B1).

Not yet enforced:
- treatment, hospital and budget ceiling. These need R4's MUST_HAVE/PREFERRED/OPTIONAL contract. No
  such classification exists in the code (`models/requirements.py` has no priority field, and
  `state.requirements` is never written), and none was invented here.

## 6. R7a review and the R7a Retry Extension
### 6.1 R7a review (record: `r7a-logistics-failure-routing.md`, still IMPLEMENTED — NOT YET ACCEPTED)
| Check | Finding |
|---|---|
| Failed logistics (exception) can reach approval or finalize | **No.** `route_after_logistics` sends ERROR/BLOCKED to `close_early` before `is_pass_for` (R7a-1, R7a-5, E7). The S5 finalize guard is unchanged behind it |
| Medical Recovery PASS kept independent | Yes. A logistics failure does not touch `travel_verification`. Its recovery check is not read as a logistics result, and the FAILED proposal carries no recovery message (R7a-2) |
| Successful or skipped logistics | Still pauses before finalize (R7a-3, R7a-4) |
| Tests prove the contract | Yes for the exception path. Mutation without the fix: 5 of 8 fail, the 3 controls pass |
| **New gap** | Logistics that **was needed** but returned **no structured result** and raised nothing. Example: `ModelCallLimitMiddleware(exit_behavior="end")` stops the run with no output. The node records ACTIVE with `logistics_plan=None`, the same as a skipped run, and the user is asked to approve. Recorded as strict xfail **R7a-6** (`test_r7a_logistics_routing.py`); confirmed with `--runxfail` (`'close_early' in ['logistics_dept']` fails) |
| Separable from earlier work | `graph.py`: only the `route_after_logistics` body is R7a. `test_w2_audit_gaps.py`: only the removed E7 marker. All other hunks are P01/S6 (§13) |

**Recommendation:**
- Accept R7a for the exception path.
- Treat R7a-6 as a separate item that needs TD-2. Accepting R7a does not close R7a-6.

### 6.2 Bounded retry: BLOCKED (design proposal; no code changed)
Traced:
- **SDK layer.**
  - `get_model()` builds `ChatGoogleGenerativeAI` without `max_retries`, so langchain-google-genai
    4.2.0 defaults to **6 attempts per model call**. They go through google-genai `HttpRetryOptions`,
    which retries 408/429/5xx.
  - `config.max_retries_per_model` (=1) and `request_timeout_seconds` (=90) exist but are **never
    passed** to any model.
  - Groq (auditor only) uses its SDK default.
- **Agent layer.** One logistics run is a `create_agent` loop of up to `planner_run_limit` = 10 model
  calls plus tool calls (web research, which costs Serper credits, and an insurance quote). It has
  no per-run timeout.
- **Node layer.**
  - Logistics: one attempt; any `Exception` becomes `Logistics planning failed: …` with
    `recoverable=True`, but nothing retries.
  - Medical (`_run_agent_with_retry`): `max_retries` comes from configurable, default 3, and
    `graph/server.py` sets 5 for the Studio run. That makes **up to 5 × 6 = 30 SDK attempts per
    model call** today, which already breaks OD-1.
- **Graph layer.** No LangGraph `RetryPolicy` anywhere.
- **Checkpoint.** A retry loop inside a node keeps its counter in memory only. Resuming after a crash
  re-runs the node from the last checkpoint and silently resets the counter.
- **Error classification.** google-genai raises `ClientError` (4xx) or `ServerError` (5xx) with a
  `.code`. A 429 from a per-day free-tier quota (RESOURCE_EXHAUSTED) is not transient, and telling
  it apart needs the error body.
- **Side effects.** A repeated run repeats paid web-search calls. The profile tool only returns a
  patch, which is applied only on success.

Why it is blocked:
- One logical attempt counter is impossible while every model call silently makes up to 6 SDK
  attempts.
- Bounding the SDK means `max_retries=1` on the `planner` role, which the medical and travel agents
  share. That changes their live behaviour too (TD-1).
- A counter that survives checkpoints needs new state fields and graph routing, in files that
  already hold unseparated P01/S6 hunks.

Proposed design, for approval:
1. **Pass bounds to every model.** Set `max_retries=1` and `timeout=request_timeout_seconds` in
   `_load_gemini`/`_load_groq`, so that the SDK layer never retries.
2. **Classify each failure** with a pure function `classify_failure(exc) → TRANSIENT | TERMINAL`:
   - TRANSIENT: our own `asyncio.timeout`, `ServerError` 5xx/503, `ClientError` 408, and a 429
     whose body names a per-minute quota;
   - TERMINAL: everything else, including schema/validation errors, empty output, policy,
     destination and evidence gaps.
3. **Persist the attempts.** A state field `logistics_attempts: {count, first_started_at,
   last_error, category}`, written by the logistics node on every attempt and therefore checkpointed.
4. **Route on it.** `route_after_logistics`: TRANSIENT with `count < 3` and elapsed time under the
   total budget (proposed 180 s) loops back to `logistics_dept`, with backoff 2 s, then 4 s, applied
   at the start of the node. Anything else goes to `close_early`. `is_stopped` stays the guard, so
   no path skips the fail-closed route.
5. **Reset** the counter only on a new plan, never on resume.
6. **Apply the same pattern to medical,** with the cap fixed at 3 (`server.py`'s 5 removed). That is
   a separate change, with owner sign-off for each.

Tests to write first:
- 1st attempt OK;
- transient then OK;
- 3 transient failures leading to FAILED;
- schema, missing-evidence and terminal errors not retried;
- recovery PASS ≠ logistics PASS;
- failed logistics never reaches finalize;
- a counter restored from a checkpoint is not reset;
- the model gets `max_retries=1` (no multiplication);
- the total budget stops the loop.

## 7. Destination Trust Contract (Wave 2)
### 7.1 Authority model (design)
| State | Meaning | Set by | Exists today |
|---|---|---|---|
| USER_SELECTED | Entered or chosen by the user | New-plan request from the user's profile form | **No.** The profile UI has no destination input, and `SessionContext.destinationCountry` is never sent. Only legacy stored keys reach `from_legacy` |
| AGENT_SUGGESTED | Proposed by an agent | Agent answer text only | Agent patches can no longer write it into the profile (7.2) |
| SYSTEM_VERIFIED | Facts about the destination checked | Deterministic checks and sources | No (D-1, D-3) |
| USER_CONFIRMED | User authorised this exact value for this plan | A system-controlled confirmation event: the request carries the exact value the user accepted, with a timestamp and plan id, and is never derived from model output | No (PD-2) |

The contract has six rules:
1. Finalize requires USER_CONFIRMED, plus a verifier PASS whose evidence was produced for that
   confirmed value. A missing value, or one that is only suggested or verified, gives INCOMPLETE.
2. Agents can never write these fields; this part is implemented.
3. Legacy or restored state without the provenance stamp is untrusted and fails closed. It is
   system-owned and hidden from schemas, like `recovery_days_attested`.
4. A user-accepted change records the new value, its provenance and the previous value. It clears
   `travel_verification`, the selected flight and hotel, and any approvals, and re-runs the gates.
5. A rejected suggestion leaves the original value in place.
6. A verifier PASS is bound to the destination it checked, the way `is_pass_for` binds the
   flight/hotel pair, so a stale PASS cannot be reused.

### 7.2 Implemented: agents cannot replace the destination (D-2)
| File | Change |
|---|---|
| `models/profile.py` | `TripPatch` no longer has `destination_country` or `medical_destination_city`. Extra fields are ignored, so an agent patch carrying them drops them |
| `graph/state.py` | Both fields are added to `_PROTECTED_USER_TRIP_FIELDS`, so a legacy dict merged onto an existing profile cannot change, clear or fill them |
| unchanged | The user's own new-plan request (a full `UserProfile`) still sets them. `_VERIFIER_TRIP_FIELDS` is unchanged: the destination is still **not trusted** |

Tests:
- **New: `test_w2_destination_intent_lock.py`, 11 tests (DI1–DI6).** They cover the TripPatch
  schema; TripPatch, structured-dict and profile-tool patches with a control field; legacy
  change/clear/snake_case; no fill-in of a missing destination; the user's new-plan path; a restored
  patch versus a restored profile; and the verifier allowlist unchanged.
- **Updated, all pinned the old behaviour; each now asserts the stronger rule, with a comment:**
  - `test_s6b2b_verifier_input.py::test_D2_…`, 4 cases: they asserted the patch path *writes*
    Penang/Thailand and now assert `(None, None)`. The verifier-input assertion is unchanged.
  - `test_state.py::test_merge_trip_updates_only_explicit_fields`: Thailand → stays Malaysia.
  - `test_state.py::test_merge_legacy_dict_preserves_and_updates_all_supported_fields`: Penang →
    stays Kuala Lumpur.
- **Mutation checks (scratch only, restored and hash-verified):**
  - removing the legacy-merge lock: 7 of 101 focused tests fail;
  - restoring the TripPatch fields: 9 of 101 fail.

### 7.3 Not implemented: the gate and fixture migration (BLOCKED)
**Exact blocker:**
- No code path produces USER_SELECTED or USER_CONFIRMED.
- A deterministic "no confirmed destination → INCOMPLETE" gate is correct under the contract, but
  today it would stop **every** real plan, because no user can supply a destination. In the v1
  scratch measurement it failed 281 tests in 17 files.
- The plan says to migrate fixtures only "after the new data contract is established", and the
  contract needs PD-2 (field names, UI, API, confirmation event).

Options:
- **(a) Recommended:** approve PD-2, add the profile destination input and the confirmation stamp,
  then the gate, then migrate the fixtures in one milestone (as S6-B1 D8 did for dates).
- **(b)** Gate now and accept that all plans stop until (a). Fail-closed, but the product is
  unusable.
- **(c)** Keep the current state, where the gap is enforced only by the prompt. This does not meet
  DoD 1.

| Decision | Finding |
|---|---|
| D-1 | No country list or dependency exists in the project; adding one requires approval. Proposal: ISO 3166-1 country names, embedded as a reviewed static list. For cities, the owner supplies a short list of supported treatment cities |
| D-3 | The original rules were not recovered. Flights hold airport IATA codes (`arrival_airport`), with no resolver; hotels have a city field. Proposal: city match on the hotel's structured city or country only, and the flight is an evidence gap until an approved IATA→country table exists. Never inferred from a code or from text |

### 7.4 Required destination tests
| Test | Status |
|---|---|
| Agent overwrite rejected; rejected suggestion keeps the original | **Covered** (DI2, DI3, DI3b, DI5) |
| Missing destination → INCOMPLETE | **Not written** (gate blocked) |
| Suggested or verified alternative without authorisation not accepted | **Not written** (gate blocked) |
| Confirmed destination proceeds | **Not written** (gate blocked) |
| Explicit acceptance invalidates evidence | **Not written** (gate blocked) |
| Stale PASS not reusable | **Not written** (gate blocked) |
| Legacy session without provenance fails closed | **Not written** (gate blocked) |

## 8. C7 prompt integrity (Wave 3)
Counts from the source before the change:
| Prompt | Placeholders |
|---|---|
| `medical_planning_prompt.txt` | 8 |
| `travel_arrangement_prompt.txt` | 3 |
| `travel_logistics_prompt.txt` | 8 |
| **Total** | **19**, which settles the earlier "17" |

The regex also matches one `{}` inside a `{{}}` JSON example in the medical prompt; it is not a
placeholder. After the change the count is 0. The data curator, registrar, validator and evaluator
prompts use `ChatPromptTemplate` and are filled, so they were not changed.

| Placeholder | Where the data really is | Change |
|---|---|---|
| medical `{destination_country}` ×4, `{medical_purpose}`, `{patient_nationality}`, `{estimated_budget_usd}` | `[USER PROFILE CONTEXT]` JSON in the request (`current_trip.*`, `nationality`); the field is `estimated_budget`, not `_usd` | Point to those fields. The TARGET DESTINATION rule now says it is the user's choice: never replace it, and if it is missing, do not choose one |
| `{all_results}` ×3 | Tool messages in the agent loop | "the results returned by your tool calls" |
| travel `{medical_destination_city}`, `{user_preferences}` | `[MEDICAL PLAN TO SUPPORT]` `clinic_location`; `[USER PROFILE]` `preferences` | Pointers |
| logistics `{medical_destination_city}` ×2, `{medical_purpose}` | **Not sent before C7** | `_build_logistics_prompt` now sends `Hospital location` (from the plan's `clinic_location`) and `Medical purpose` (the selected treatment, else the user's `medical_purpose`) |
| logistics `{patient_accessibility_needs}` ×2, `{weather_info}` ×2 | `[SINGLE SOURCE OF TRUTH: SPECIAL NEEDS]`, `[CRITICAL WEATHER FORECAST]` | Pointers. **Found:** the "Accessibility & Dietary" line carried only accessibility, so the dietary need that triggers logistics was never sent. Both are now sent |

Missing values show as "not provided", never filled in. The hotel's city is never used as the
hospital's location.

Tests:
- `test_c7_prompt_integrity.py`, 19 tests: no placeholder in the 4 runtime prompts; every request
  section each prompt names is present in its real request; location, purpose and both needs are
  sent; fallbacks and "not provided"; a node-level check that dietary needs reach the agent; the
  medical profile JSON has the named fields; the destination-sovereignty wording.
- Mutation (pre-C7 prompts and code): 17 of 19 fail.

Limits:
- Live model behaviour with the new wording is **NOT VERIFIED** (no Gemini call).
- Doubled `{{ }}` braces in the medical prompt's JSON examples are shown literally to the model.
  Left as is and noted.

## 9. R4–R9 and L1–L5
Source: `GoCare — Week 2 Project Status` (2026-11-10). V1–V9, D-a–D-i and Q8–Q10 are **NOT
RECOVERED** (repository, sibling folders, Notion and Drive were searched in v1).

| Task | Recorded definition | Depends on | Status | Next |
|---|---|---|---|---|
| R4 | Structured requirements; handle missing or invalid requirements | R1 | OPEN: no field contract | Design pack below → owner |
| R5 | Budget and currency; trip total | R4 | BLOCKED | Needs an FX source (PD-5); W2-3 ×5 and R5 ×2 xfails stay |
| R6 | Policy gates | R4, R5 | BLOCKED | V8: `policy_routing.py` not imported |
| R7 (R7a here) | Final status, finalize conditions, logistics failure | R2, R6 | R7a IMPLEMENTED — NOT YET ACCEPTED; R7a-6 gap open; the finalize conditions need R6 | §6 |
| R8 | interrupt() HITL | R3, L3 | BLOCKED | — |
| R9 | — | R6–R8 | DEFERRED | — |
| L1–L3 | Logistics data, sources, suitability, flow (after R1–R7) | R1–R7 | NOT STARTED; detail NOT RECOVERED | Owner to supply or move to Week 3 |
| L4, L5 | — | — | DEFERRED | — |

**R4 design pack.** Each requirement is `{field, value, priority: MUST_HAVE | PREFERRED | OPTIONAL,
source: USER_SELECTED | AGENT_SUGGESTED | SYSTEM_DEFAULT, confirmed_at, history[]}`.

Candidate MUST_HAVE fields, to be confirmed by the owner rather than invented:
- treatment / medical purpose;
- destination country and city;
- a user-specified hospital;
- budget ceiling;
- departure, return and treatment dates.

Rules:
- Agents get read-only access. Their changes become suggestions.
- A missing MUST_HAVE gives INCOMPLETE with a question to the user.
- Contradictory values (return before departure, budget ≤ 0) give INCOMPLETE and are never repaired.
- A priority is never lowered by the system.

Tests: one per rule, plus the agent-patch paths, as in DI1–DI5.

**R5 design pack.** Each price carries its currency; there is no USD default for unknown prices.

Comparison:
- Same currency: compare directly.
- Different currency: comparing needs an approved source with a rate timestamp and a freshness
  limit. Without one the result is INCOMPLETE ("could not compare"), never zero and never "within
  budget".
- Rounding happens only at display time.

**R6 design pack.**
- Deterministic `PolicyRunner` outcomes BLOCK / INCOMPLETE / PASS / HUMAN_REVIEW, combined with the
  verifier so that the most severe outcome wins.
- An LLM PASS never overrides a BLOCK.
- Routing comes only through the existing `is_stopped` and `is_pass_for` guards.

**Order:**
1. PD-2 and the destination gate;
2. R4;
3. R5 (with the FX decision);
4. R6/V8;
5. the R7 finalize conditions;
6. L1–L3 and R8.

The retry extension (TD-1) is independent and can run in parallel.

## 10. Session ownership and authentication risk (C8: deployment-blocking)
| Exposure | Evidence |
|---|---|
| No token verification on the FastAPI backend | `main.py`: no auth dependency or middleware; only CORS |
| Session UUID treated as identity | `config = {"configurable": {"thread_id": request.session_id}}` (`main.py:700`) |
| Client-supplied user id | `"user_id": request.user_id or raw.get("user_id") or request.session_id` (`main.py:617`) |
| Unknown session silently becomes a new plan | `_prepare_stream_input`: with no pending pause, a new plan is started (Session S2, DoD 5) |
| LangGraph Server | `langgraph.json` has no `auth` entry, so if served, the threads API (state read and `update_state` write) is open to anyone who can reach it |

**Minimum before any deployment:**
- verify a Firebase ID token on every request;
- derive `user_id` from the token only;
- store `owner_uid` with each thread and reject a mismatch with 403;
- reject an unknown or expired `session_id` with an explicit error;
- do not expose LangGraph Server, or set its `auth` handler.

**Options:**
- (a) Recommended: FastAPI dependency plus an owner record in thread metadata.
- (b) Server-issued session tokens.
- (c) Network-only isolation (not sufficient).

**Tests required:**
- user B cannot read, resume or redo user A's session;
- a forged `user_id` is ignored;
- an unknown session is rejected;
- an expired session is rejected and not rebuilt;
- a missing token gives 401.

Priority: before any external deployment; it depends on Firebase Admin credentials (C8, Week 4).
**Not implemented. No isolation is claimed.**

## 11. Week 2 Definition of Done
| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Verifier never treats an exception, insufficient evidence or invalid output as PASS | **PARTIAL** | Exceptions, timeouts and invalid output fail closed: P01 S3 (23), S4 (29), verdict acceptance (57), multi-violation (106). A missing destination is enforced by the prompt only (§7.3) |
| 2 | Requirements and budget deterministic and testable | **FAIL** | R4/R5 not started; 7 strict xfails |
| 3 | Policy gates and final status follow approved rules | **FAIL** | V8 open; R6 not started; R7a not accepted; R7a-6 gap |
| 4 | HITL validation and recovery independently tested | **PARTIAL** | R3 accepted; FI-2/U3 and R8 open |
| 5 | Session never silently rebuilt | **FAIL** | §10 |
| 6 | Logistics data and source rules verified | **FAIL** | L1–L3 not started; C7 improved the context sent, but nothing was verified live |
| 7 | Tests and limits truly recorded | **PARTIAL** | §12; Postgres and live runs never executed |
| 8 | Docs consistent with Git | **PARTIAL** | Stage A and B2-B/C corrected (§13); the S6, R7a, C7 and destination work is all uncommitted |

**Week 2 is not complete.**

**V1–V7 evidence.** Each row's acceptance is recorded in `s6-b1-medical-recovery.md` ("All S1–S5,
P01 and S6-B0 acceptance decisions stand"), unless noted. No standalone S1–S5 record was found.
| V | Fix | Tests [run 2026-11-14] | Status |
|---|---|---|---|
| V1 | `accept_verdict` rules 0–6 | `test_p01_verdict_acceptance.py` 57, `test_p01_multi_violation.py` 106 | ACCEPTED (S3) |
| V2 | `confidence: Optional[float] = None` | `test_p01_model_verdict.py` 16 | ACCEPTED (S2) |
| V3 | Verifier prompt rewrite | `test_s6b2a_verifier_prompt.py` 49. Record: `s6-b2a-verifier-prompt.md` | ACCEPTED (S6-B2-A) |
| V4 | Verifier timeout wiring | `test_p01_s4_timeout.py` 29 | ACCEPTED (S4). The planner SDK retry is not bounded (§6.2) |
| V5 | System ids win over model ids | `test_p01_model_verdict.py` 16, R2-b suites | ACCEPTED (S2/S3) |
| V6 | `system_incomplete(ReasonCategory, …)` | `test_p01_s3_acceptance.py` 23 | ACCEPTED (S3) |
| V7 | Finalize guard + `is_pass_for` | `test_p01_reapproval_and_finalize.py` 9, `test_p01_s5_reapproval.py` 11 | ACCEPTED (S5) |
| V8 | PolicyRunner wired | `test_policies.py` 29 (unit only) | **OPEN** |
| V9 | NOT RECOVERED | — | **NOT VERIFIED** |

## 12. Tests and environment
Environment:
- Windows, `.venv` Python 3.11;
- all provider keys `dummy`, tracing off;
- `POSTGRES_URI`, `GOCARE_TEST_POSTGRES_URI` and `REDIS_URL` empty;
- `GOCARE_RUN_REPORTS=0`, `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`.

| Command (repository root) | Result | Exit |
|---|---|---|
| `python -m pytest -q` after the destination lock, before the test updates | 6 failed (listed in §3) | 1 |
| Destination + state + S6-B2-B focused (4 files) | 101 passed; mutants 7 and 9 failed | 0 / 1 |
| `python -m pytest -q test_c7_prompt_integrity.py` | 19 passed; pre-C7 mutant 17 failed | 0 / 1 |
| `python -m pytest -q test_r7a_logistics_routing.py` | 7 passed, 1 xfailed; R7a-6 with `--runxfail` fails as expected | 0 |
| V-evidence files, one at a time | counts in §11 | 0 |
| `python -m pytest -q -rxX`, full run after the destination lock and C7 | 1120 passed, 9 skipped, 7 xfailed, 0 XPASS | 0 |
| `python -m pytest -q -rxX`, final full run after the R7a-6 gap test | 1120 passed, 9 skipped, 8 xfailed, 0 XPASS | 0 |
| `python scripts/gen_frontend_types.py --check` | in sync (TripPatch is not in the frontend contract) | 0 |
| `git diff --check` | clean; LF→CRLF warnings only | 0 |

Not run:
- frontend tests and `tsc`: no frontend or contract file changed;
- Postgres tests: no test database;
- any live Gemini, Groq or Firebase call.

Skips: 9, environment (Postgres). The XFAIL breakdown is: W2-3 ×5, R5 ×2, R7a-6 ×1.

## 13. Changed files in this execution, with attribution
| File | Tracked? | This execution's hunks | Earlier uncommitted hunks in the same file |
|---|---|---|---|
| `ai_service/src/agentic/models/profile.py` | M | TripPatch: 2 fields removed, docstring | S6-B0/B1/B2-B (treatment_date, origin_city) |
| `ai_service/src/agentic/graph/state.py` | M | `_PROTECTED_USER_TRIP_FIELDS` + comment | S6-B1/B2-B |
| `ai_service/src/agentic/graph/subgraphs/logistics_subgraph.py` | M | `_known`, `_plan_value`, `_medical_purpose`; `_build_logistics_prompt`; call site | P01 (`check_travel_verified`) |
| `ai_service/src/agentic/prompt/medical_planning_prompt.txt` | M (new) | C7 | none |
| `ai_service/src/agentic/prompt/travel_arrangement_prompt.txt` | M (new) | C7 | none |
| `ai_service/src/agentic/prompt/travel_logistics_prompt.txt` | M (new) | C7 | none |
| `ai_service/test/agentic/test_state.py` | M | 2 assertions + comments | S6-B1 date assertions |
| `ai_service/test/agentic/test_s6b2b_verifier_input.py` | ?? | D2 assertion + comment | the whole file is S6-B2-B |
| `ai_service/test/agentic/test_w2_destination_intent_lock.py` | ?? (new) | all | — |
| `ai_service/test/agentic/test_c7_prompt_integrity.py` | ?? (new) | all | — |
| `ai_service/test/agentic/test_r7a_logistics_routing.py` | ?? (v1 run) | R7a-6 strict xfail appended | R7a-1..5 (v1 run) |
| `docs/progress/stage-a-test-entry.md` | M (new) | header corrected to "Committed as `045948d`" | none |
| `docs/progress/s6-b2-verifier-integration.md` | ?? | 3 P0-1 rows → "accepted 2026-11-13"; D2 note | the whole file is S6-B2-B |
| `docs/progress/w2-master-execution-2026-11-14-v2.md` | ?? (new) | this report | — |

**Suggested commits, each with hunk-level `git add -p`:**
1. S6 milestones, as previously planned.
2. R7a: the `graph.py` `route_after_logistics` hunk, the E7 marker, `test_r7a_logistics_routing.py`
   and the R7a record.
3. Destination lock: `profile.py` and `state.py` hunks, `test_state.py` 2 hunks, the D2 hunk,
   `test_w2_destination_intent_lock.py`.
4. C7: the 3 prompts, the `logistics_subgraph.py` C7 hunks, `test_c7_prompt_integrity.py`.
5. Docs corrections.

Never one combined commit.

## 14. Remaining blockers and next wave
| Blocker | Needs |
|---|---|
| Destination gate and migration | PD-2 (input and confirmation contract), D-1 (list), D-3 (matching) |
| Bounded retry | TD-1 (SDK `max_retries=1` for all planner agents, and medical cap 3); TD-2 (meaning of an empty logistics result) |
| R4/R5/R6 | PD-5 |
| C8 / Session S2 | PD-6 and Firebase Admin credentials |
| R7a | Owner acceptance (PD-7) |

**Recommended next wave:**
- **Wave A (parallel):**
  - TD-1/TD-2, then the retry extension (logistics);
  - PD-2, then the destination input, confirmation stamp, gate and fixture migration.
- **Wave B:** R4, then R5, then R6/V8.
- **Separate security track:** C8.
