# GoCare Master Progress & Execution Report — 2026-11-14 (v3)

Follows v2 (`w2-master-execution-2026-11-14-v2.md`) and v1 (`w2-master-execution-2026-11-14.md`), both
kept as history. Execution: "Consolidated Stabilisation, Completion & Week 2 Execution Prompt".
Branch `overhaul/2026-11`, HEAD `045948d`. **Nothing staged, committed or pushed.** No live Gemini,
Groq, Firebase or database call. Nothing is ACCEPTED on the owner's behalf.

## A. Executive summary
- **Implemented and tested offline:**
  - **OD-3 / R7a-6:** required logistics with no usable result now ends FAILED and never reaches
    approval.
  - **OD-4:** a global retry budget of at most 3 attempts per operation. The SDK makes one HTTP
    attempt per call, the count is kept in checkpointed state, only transient errors retry, and the
    budget applies to both medical and logistics.
- **Re-confirmed:** the destination lock and C7 (prompt integrity).
- **Blocked, with concrete proposals:**
  - the destination trust gate and its fixture migration (no user input or confirmation path; no
    approved city reference or IATA source);
  - R4, R5 and R6 (field contract, exchange-rate source, policy contract);
  - L1, L2, L4 and L5 (definitions not recovered);
  - R8 (depends on L3);
  - auth (C8), which stays design-only.
- **Tests:**
  - full backend: **1186 passed, 9 skipped (Postgres), 7 xfailed, 0 XPASS, 0 failed**;
  - contract check in sync; `git diff --check` clean;
  - 5 retry/OD-3 mutants and the C7 mutant were all caught.
- **Week 2 is not complete:** DoD 2, 3, 5 and 6 are FAIL (§H).

## B. Workstream status
| Workstream | Status | Record |
|---|---|---|
| R7a (exception + OD-3 empty result) | IMPLEMENTED — OWNER REVIEW REQUIRED | `r7a-logistics-failure-routing.md` |
| Global bounded retry (OD-4; label "R7a Retry Extension") | IMPLEMENTED — OWNER REVIEW REQUIRED | `w2-retry-budget-od4.md` |
| Destination agent lock | IMPLEMENTED — OWNER REVIEW REQUIRED | `w2-destination-trust-contract.md` |
| Destination trust gate, confirmation and migration | BLOCKED | same |
| C7 prompt integrity | IMPLEMENTED — OFFLINE VERIFIED — LIVE MODEL NOT VERIFIED | v2 §8; §C7 below |
| R4 / R5 / R6 | BLOCKED (definitions only; contracts missing) | §F |
| R7 finalize conditions (beyond R7a) | BLOCKED (depends on R6) | §F |
| R8 | BLOCKED (depends on L3) | §F |
| R9 | NOT STARTED (depends on R6–R8) | §F |
| L3 | NOT STARTED (definition recovered) | §F |
| L1, L2, L4, L5 | BLOCKED (definitions not recovered) | §F |
| Session S2 / Auth C8 | BLOCKED, design only; **deployment-blocking** | §G |

## C. V1–V9 evidence mapping
The definitions come from the 2026-11-14 execution prompt only; no repository record defines V1–V9.
V1–V7 acceptance: "All S1–S5, P01 and S6-B0 acceptance decisions stand" (`s6-b1-medical-recovery.md`),
and `s6-b2a-verifier-prompt.md` for V3. Counts are from the full run of 2026-11-14.

| V | Definition (prompt) | Implementation | Tests (exact names, examples) | Status | Gap |
|---|---|---|---|---|---|
| V1 | Travel PASS/END inspects violations and gaps | `accept_verdict` rules 0–6 (`models/verification.py`) | `test_p01_multi_violation.py::test_N10a_a_valid_looking_model_pass_is_not_an_accepted_pass`, `::test_M2_insufficient_critical_evidence_is_neither_block_nor_pass`, `test_p01_verdict_acceptance.py::test_A2_accepted_decision_drives_the_route_after_travel` | ACCEPTED (S3) | The destination is not seen by acceptance (§E) |
| V2 | Confidence never defaults to 1.0 | `ModelVerdict.confidence: Optional[float] = None` | `test_s6b2a_verifier_prompt.py::test_B3_confidence_never_makes_a_plan_pass`, `test_models_domain.py::test_verification_confidence_bounds` | ACCEPTED (S2) | — |
| V3 | Prompt/schema match; no unsupported PASS | `verification_prompt.txt` | `test_s6b2a_verifier_prompt.py::test_A2_every_output_name_the_prompt_uses_exists_in_the_schema`, `::test_A4_all_five_decisions_and_all_four_severities_are_described` | ACCEPTED (S6-B2-A) | Live model behaviour not verified |
| V4 | Timeout/retry wiring | `verifier_timeout_seconds`, `_llm_verdict` | `test_p01_s4_timeout.py::test_S4_outer_deadline_expiry_is_verifier_timeout`, `::test_S4_internal_timeout_error_is_verifier_exception` | ACCEPTED (S4) | SDK retries are now 1 attempt (OD-4); `test_S4_retries_that_finish_inside_the_deadline_are_allowed` still passes but describes a case that no longer happens in production |
| V5 | Model ids never override system ids | `VerificationVerdict.from_model_verdict`; pair stamped in `_run_verify_travel` | `test_p01_verdict_acceptance.py::test_A3_control_flight_and_hotel_ids_are_set_by_code`, `::test_A3_acceptance_fields_sent_by_the_model_are_ignored` | ACCEPTED (S2/S3) | — |
| V6 | Structured INCOMPLETE reasons | `system_incomplete(ReasonCategory, …)` | `test_p01_s3_acceptance.py::test_S3_system_incomplete_records_the_rule_named_after_its_reason`, `::test_S3_the_model_cannot_claim_not_verified` | ACCEPTED (S3) | — |
| V7 | No PLAN_FINALIZED without a valid PASS | finalize guard and `is_pass_for` | `test_p01_reapproval_and_finalize.py::test_N6_to_N9_finalize_never_finalizes_without_an_accepted_pass`, `test_p01_s5_reapproval.py::test_S5_old_session_whose_recheck_errors_stops_and_is_not_finalized` | ACCEPTED (S5) | — |
| V8 | PolicyRunner wired into the graph | `graph/policy_routing.py` is imported by nothing | `test_policies.py::test_error_is_blocking` and others (unit only, 29) | **OPEN** | R6 |
| V9 | not recovered | — | — | **NOT VERIFIED** | Definition missing |

## D. R7a and retry evidence
- **R7a-6:**
  - Before: needed logistics with no structured result was stored as ACTIVE and approval was offered.
  - Now: `unusable_logistics_result` covers None, malformed, a non-success status, an error and an
    empty plan. Any of these becomes a terminal error, so `close_early` gives FAILED with 1 call and
    no retry.
  - A skipped step and a valid plan are unchanged.
  - The recovery PASS is independent: OD3-6.
- **Retry-layer map, bounds, resume, classification and tests:** `w2-retry-budget-od4.md`.
  - Logical attempts ≤ 3.
  - Physical model HTTP calls ≤ 60 per operation (3 × (10 agent calls + ≤ 10 summarization calls)),
    each one SDK attempt.
  - Known limit: a crash during an attempt re-executes it once on resume, under the same count.

## E. Destination evidence
See `w2-destination-trust-contract.md`. It covers:
- the user ownership contract;
- the four-state lifecycle;
- the confirmation flow;
- reference-source options (recommended: `country_metadata.json` once its city list is normalised);
- matching rules (the flight country is an evidence gap until an IATA→country table is approved);
- the gate (BLOCKED, with reasons and options);
- the migration plan (only fixtures representing a user's own request get a stamp).

## F. R4–R9 and L1–L5 requirement recovery
Searched:
- `GoCare — Week 2 Project Status.odt` (2026-11-10, §"还没有开始的任务");
- `docs/progress/*`;
- `.venv/_xfer/review/checkpoint_r3_*`;
- `git log --all`;
- test names and fixtures.

| Task | Original definition (source) | Current implementation | Tests | Depends on | Status / next |
|---|---|---|---|---|---|
| R4 | "建立结构化 Requirements，处理缺失或无效的用户需求" (build structured requirements; handle missing or invalid user requirements), from the ODT | `models/requirements.py` `PlanningRequirements` (no priority, no provenance); `state.requirements` never written | none | none ("暂无明确代码依赖", no clear code dependency yet) | BLOCKED: no field contract. Proposal in v2 §9. Needs the owner's MUST_HAVE field list |
| R5 | "建立统一预算计算，正确处理医疗、航班、住宿、交通及汇率" (build one unified budget calculation that correctly handles medical, flight, accommodation, transport and exchange rates), from the ODT | `calculate_budget_tool.py`: treats unknown currency as USD, missing costs as 0, never converts; `check_budget` compares medical cost only | 7 strict xfails are already acceptance criteria: `test_w2_known_gaps.py::test_missing_budget_is_reported_not_skipped`, `::test_invalid_budget_stops_and_asks_for_a_fix[0,-500,about a lot]`, `::test_currency_mismatch_is_not_treated_as_within_budget`, `test_w2_audit_gaps.py::test_trip_total_over_budget_is_reported`, `::test_unconvertible_currency_does_not_zero_the_total` | R4 | BLOCKED: no FX source approved, and the USD/zero defaults need the R5 contract (v2 §9 proposal). Not patched piecemeal |
| R6 | "把 Policy Gates 接入实际 Agent 流程" (wire the policy gates into the actual agent flow), from the ODT | `policies/*` with PolicyRunner and decision; `graph/policy_routing.py` unused | `test_policies.py` (29, unit) | R4, R5 | BLOCKED: mandatory/advisory split and evidence inputs not defined. Do not mark integrated |
| R7 | "明确最终方案的状态和定稿条件；处理 Logistics 失败" (define the final plan's status and finalize conditions; handle logistics failure), from the ODT | R7a + OD-3 + OD-4 (this run); finalize guard (P01 S5) | R7a, OD-3 and OD-4 suites | R2, R6 | Logistics failure: OWNER REVIEW REQUIRED. Finalize conditions tied to policy: BLOCKED by R6 |
| R8 | "迁移到 interrupt()，并验证中断、恢复和版本升级" (migrate to interrupt(); verify interruption, resume and version upgrade), from the ODT; FI-4 "Concurrent requests on one session; idempotent resume with interrupt()" (`checkpoint_r3_decisions_final.txt`) | `interrupt_before` static pauses | R3 suites | R3, L3 | BLOCKED by L3 |
| R9 | "完成后续需求、医院匹配评分、时间线、供应商 POC、报价资料、timeout 和 ADR" (complete the follow-up requirements, hospital match scoring, timeline, supplier POC, quote data, timeouts and ADRs), from the ODT | — | — | R6–R8 | NOT STARTED |
| L1–L5 (group) | "完善 Logistics 数据、来源、用户适用性和执行流程" (complete the logistics data, sources, user suitability and execution flow), after R1–R7, from the ODT | Logistics agent; TODO(W2-9): logistics runs only for special needs | OD-3 suite | R1–R7 | — |
| L3 | FI-3 (U2): "replace logistics card approval with one confirmation form…" (`checkpoint_r3_decisions_final.txt`; `checkpoint_r3_clarifications.txt`) | `_logistics_offer_ids` (temporary) | R3 L-cases | — | NOT STARTED; independent; owner to approve the form design |
| L1, L2, L4, L5 | **NOT RECOVERED**. The `L1`…`L5` labels in `checkpoint_r3_test_matrix.txt` are R3 test-case ids, and those in `frontend_planView_review.txt` are review findings; neither is a roadmap item | — | — | — | BLOCKED: owner to supply |

## G. Session / Auth (C8): deployment-blocking, design only
Findings, re-confirmed against the source:
- no token verification in `main.py` (CORS only);
- `thread_id = request.session_id`;
- `user_id` is supplied by the client (`main.py:617`);
- `_prepare_stream_input` starts a new plan whenever no step is pending, so an unknown or expired
  session silently becomes a new plan (Session S2);
- `langgraph.json` has no `auth`.

Design (unchanged from v2 §10):
1. **Identity:** a Firebase ID token verified on every request; `user_id` comes only from the token.
2. **Ownership:** `owner_uid` is stored in thread metadata at creation.
3. **Authorisation:** read, update, resume and redo require the token uid to equal `owner_uid`,
   else 403.
4. **Missing or expired checkpoint:** explicit 404/410 with "session expired, start a new plan";
   never rebuilt.
5. **Isolation:** cross-user tests (user B cannot read, resume or redo A's session).
6. **Client identity:** a client-sent `user_id` is ignored and logged.
7. **LangGraph Server:** not exposed, or protected with an `auth` handler.
8. **Logging:** no tokens or session ids in logs; auth failures logged with the uid only.

No partial mechanism was implemented, so no false sense of security was created. **Blocker:**
Firebase Admin credentials and approval of this design (C8, Week 4).

## C7: re-confirmed
- Placeholders now 0 (before: medical 8, travel 3, logistics 8 = 19).
- The 4 `{{` in the medical prompt are literal JSON examples. The regex excludes them, and they are
  not placeholders.
- `test_c7_prompt_integrity.py`: 19 passed. Restoring only the pre-C7 prompts fails 7, and
  pre-C7 prompts plus code failed 17 (v2).
- No duplicated context: each prompt points to one request section.

## H. Week 2 Definition of Done
| # | Criterion | Status | Evidence | Remaining |
|---|---|---|---|---|
| 1 | Verifier never treats an exception, insufficient evidence or invalid output as PASS | PARTIAL | P01 suites (§C); OD-4 terminal classification | A missing destination is enforced by the prompt only (gate BLOCKED) |
| 2 | Requirements and budget deterministic and testable | FAIL | 7 strict xfails (R5/W2-3) | R4, R5 |
| 3 | Policy gates and final status follow approved rules | FAIL | Logistics final status now deterministic (R7a + OD-3 + OD-4, owner review); V8 open | R6 and its finalize conditions |
| 4 | HITL validation and recovery independently tested | PARTIAL | R3 accepted; retry recovery tested (OD-4) | FI-2/U3, R8 |
| 5 | Session never silently rebuilt | FAIL | §G | Session S2 + C8 |
| 6 | Logistics data and source rules verified | FAIL | OD-3 result-shape rule only | L1–L5 |
| 7 | Tests and limits truly recorded | PARTIAL | §I; Postgres (9 skipped) and live runs never executed | Postgres test DB; live smoke tests |
| 8 | Docs consistent with Git | PARTIAL | Records updated in this run; all S6/R7a/OD/C7 work uncommitted | Hunk-level commits |

**Week 2 is not complete.**

## I. Test summary (offline, 2026-11-14)
Environment:
- Windows, `.venv` Python 3.11;
- provider keys `dummy`, tracing off;
- `POSTGRES_URI`, `GOCARE_TEST_POSTGRES_URI` and `REDIS_URL` empty;
- `GOCARE_RUN_REPORTS=0`, `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`.

| Command (repository root) | Result | Exit |
|---|---|---|
| `python -m pytest -q -rsxX` (Wave 0 baseline) | 1120 passed, 9 skipped, 8 xfailed, 0 XPASS | 0 |
| Full suite after the OD-3/OD-4 code, before the fixture updates | 9 failed: R7a-6 XPASS(strict) as expected, and 8 tests using the empty `TravelLogisticsOutput()` as "success" or listing node names | 1 |
| `pytest test_od3_logistics_result.py test_od4_retry_budget.py` | 65 passed | 0 |
| `python -m pytest -q -rxX` (final) | **1186 passed, 9 skipped, 7 xfailed, 0 XPASS** | 0 |
| `pytest test_c7_prompt_integrity.py` | 19 passed; prompt mutant 7 failed | 0 / 1 |
| Mutants (OD-3, OD-4 and R7a files, 73 tests) | OD-3 off: 17 failed; SDK attempts 6: 4; count reset: 8; unknown errors transient: 9; cap removed: 1 | 1 each |
| `python scripts/gen_frontend_types.py --check` | in sync | 0 |
| `git diff --check` | clean (LF→CRLF warnings only) | 0 |

- **XFAIL (7):** W2-3 ×5 and R5 ×2, unchanged. R7a-6 was closed by its fix.
- **Skipped (9):** Postgres only.
- **Not run:** frontend tests and `tsc` (no frontend or contract change); Postgres; any live call.

## J. Git record
- **Branch / HEAD:** `overhaul/2026-11` / `045948d`.
- **Staged:** none.
- **Status:** 77 entries. At the start of this run there were 71; the 6 new ones are
  `models_factory.py`, `test_run_report.py`, `retry_budget.py`, `models/retry.py` and the two new
  test files. Three new docs (this report, the retry record and the destination record) add 3 more
  untracked entries.
- **Backups:** `backup/c2-before-r3` `35d9ce8`, `backup/r2-7009104` `7009104`,
  `backup/r3-s1-before-integration` `35d9ce8`, all unchanged. No stash.

| File | Before this run | This run's hunks (diff against the scratch copy) |
|---|---|---|
| `src/agentic/graph/graph.py` | M (P01, S6, R7a) | 1 hunk, +3/−1 (`input_guard` clears `retry_ledger`) |
| `src/agentic/graph/state.py` | M (S6, destination lock) | 2 hunks, +5 (import, `retry_ledger`) |
| `src/agentic/graph/subgraphs/medical_subgraph.py` | M (S6-B1) | 4 hunks, +56/−34 (OD-4) |
| `src/agentic/graph/subgraphs/logistics_subgraph.py` | M (P01, C7) | 4 hunks, +73/−14 (OD-3 + OD-4) |
| `src/agentic/utils/models_factory.py` | clean | all (OD-4 SDK bound) |
| `src/agentic/graph/retry_budget.py`, `src/agentic/models/retry.py` | new | all |
| `test/agentic/test_graph_flow.py` | M (P01/S6) | 1 hunk, +5/−1 (`usable_logistics()` fixture) |
| `test/agentic/test_r3_hitl_input.py` | M (P01) | 1 hunk, +3/−1 (O1 fixture) |
| `test/agentic/test_run_report.py` | clean | 1 hunk (node list) |
| `test/agentic/test_r7a_logistics_routing.py` | ?? (earlier run) | 1 hunk (R7a-6 marker removed) |
| `test/agentic/test_c7_prompt_integrity.py` | ?? (earlier run) | 1 hunk (C7-6 node calls) |
| `test/agentic/test_od3_logistics_result.py`, `test/agentic/test_od4_retry_budget.py` | new | all |
| `docs/progress/r7a-logistics-failure-routing.md` | ?? | status and OD-3 section |
| `docs/progress/w2-retry-budget-od4.md`, `docs/progress/w2-destination-trust-contract.md`, this report | new | all |

**Suggested commit grouping**, never one combined commit, each with `git add -p`:
1. S6;
2. R7a;
3. destination lock;
4. C7;
5. OD-3 + OD-4 (retry module, model, factory, medical and logistics hunks, state/graph hunks, tests);
6. docs.

## K. Next execution plan
1. **Owner review:**
   - R7a + OD-3;
   - OD-4: the timing constants, and the behaviour change that medical no longer retries an empty
     result;
   - the destination lock.
2. **Destination:**
   - the owner approves the UI/API/stamp design and the city normalisation of
     `country_metadata.json`;
   - then implement the input, stamp, gate and fixture migration in one milestone.
3. **R4:** the owner lists the MUST_HAVE fields. Then R5: approve the FX source, or "no conversion →
   INCOMPLETE", then turn the 7 xfails green. Then R6/V8.
4. **L3** (independent): the single confirmation form. Then R8.
5. **C8 / Session S2** security track, before any deployment.
