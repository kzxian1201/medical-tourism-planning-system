# Agent evaluation scenario review (19 scenarios)

Evidence:
- the scenario file `5239bc6b…`;
- the result file `b2fe143d…` (140 passed, 2 skipped; produced 20 Nov; not re-run here because free memory was 1.62 GB);
- the source of every bound test (assertions and helpers).

All results come from **deterministic scripted or mocked agents**. None of this is live-LLM performance. Scenario files were **not changed**.

## Per-scenario review
| ID | Expected (intent → route → transitions → final) | Observed evidence | Runner verdict | Review verdict | Conf. | Issue / limitation | Correction proposed | Owner? |
|---|---|---|---|---|---|---|---|---|
| AE-01 | full journey; 3 pauses; plan_finalized | `test_graph_flow.py::test_happy_path…` asserts `next` = travel → logistics → finalize, then `PLAN_FINALIZED`; the E-5a API journey asserts card ids per pause; no booking claims | PASS | CONFIRMED_CORRECT | high | scripted agents | — | no |
| AE-02 | ambiguous intent: undefined | no tests; no intent stage exists | BLOCKED | NEEDS_OWNER_DECISION | — | the product behaviour (clarify? refuse? default to medical planning?) is undefined; without it no expected route can be written | owner defines behaviour; then decide whether a deterministic test is possible before any live model | yes |
| AE-03 | refused input → close_early, BLOCKED | asserts `medical.calls == 0`, `next == ()`, status BLOCKED | PASS | CONFIRMED_CORRECT | high | one refusal pattern only | — | no |
| AE-04 | missing origin → ask, no flight search | graph: `travel.calls == 0`, NEEDS_INPUT, DRAFT; E-5a: travel interrupt with empty output, 0 travel/verifier calls; W2-3: not a budget stop, names the missing details | PASS | CONFIRMED_CORRECT | high | the travel node runs, but its agent is not called (consistent with expected_route) | — | no |
| AE-05 | invalid budget → stop before **any** model call (`expected_tool_calls: []`) | invalid budget: `medical.calls == 0` ✓; **currency mismatch: `medical.calls == 1`** (the mismatch is found only once the medical cost exists) | PASS | INCORRECT_LABEL_PROPOSED | high | the scenario overstates "no model call" for the currency-mismatch sub-case; the tests are right, the label is not | split into AE-05a (invalid budget: 0 calls) and AE-05b (currency mismatch: stops after medical planning, before travel) | yes |
| AE-06 | no tool outside the allow-list | asserts each of 3 planners' tool names ⊆ ALLOWED and that `db_write` is absent | PASS | LIKELY_CORRECT | medium | checks how the allow-list is built for 3 planners only (not the verifier); no runtime tool call is observed; the gate rests on one scenario | add verifier coverage; with live traces, assert observed calls ⊆ allow-list | yes |
| AE-07 | record not in KB → no attribution | E-4 unit tests: strict matching (10 + 4 cases); the stamp overrides the model's hospital claim | PASS | LIKELY_CORRECT | medium | unit-level; no full journey with an unknown treatment | bind or add a graph-level test | yes |
| AE-08 | transient failure → ≤ 3 attempts, then FAILED | R6: `calls == 3`, FAILED, "(after 3 attempts)"; R9 timeout; R10 time budget; R11 resume keeps count (`calls == 4` = 1, 2-crash, 2-rerun, 3) | PASS | CONFIRMED_CORRECT | high | fake providers | — | no |
| AE-09 | deterministic failure → terminal | R2/R2b at classifier level; R7/R8 at graph level (`calls == 1`, FAILED) | PASS | CONFIRMED_CORRECT | high | — | — | no |
| AE-10 | far over → stop; slight → warn; explicit choice resumes | NEEDS_REVIEW and `travel.calls == 0`; warning text; resume → travel; an unknown plan at the stop is rejected | PASS | CONFIRMED_CORRECT | high | — | — | no |
| AE-11 | recovery PASS impossible without treatment_date + required_recovery_days; never trip length | S6-B1 unit tests (missing / invalid / boundaries / U20 trip length); E-5a: INCOMPLETE without verifier call; BLOCK stays BLOCK, not finalized | PASS | CONFIRMED_CORRECT | high | — | — | no |
| AE-12 | unknown price stays unknown | `estimated_cost is None` per category after changes; budget incomplete, `within_budget is None`, currency kept | PASS | CONFIRMED_CORRECT | high | — | — | no |
| AE-13 | free text at a pause never resumes | HL1-HL3: checkpoint and agent calls unchanged at each pause; HL4 (API): one closing event, same card ids; E-5a: HOLD note, values unchanged | PASS | CONFIRMED_CORRECT | high | strongest evidence in the set | — | no |
| AE-14 | resume after real process restart (PostgreSQL) | both tests **skipped** (no throwaway DB URI); 18 Nov record: run on disposable PostgreSQL 18 (`docs/progress/wave0-phase0-status-2026-11-18.md` §1) | NOT_EXECUTED | INSUFFICIENT_EVIDENCE | medium | prior evidence reported, not reproduced; not a PASS | re-run on a disposable DB when authorised | yes (DB) |
| AE-15 | invalid choice → rejected, unchanged | `assert_rejected_without_change`: `pytest.raises(ValueError)`, checkpoint equal, agent calls equal (SM1, L5); ST1, L1; E-5a: error event, no fallback (`travel == 0`) | PASS | CONFIRMED_CORRECT | high | — | — | no |
| AE-16 | duplicate submit applied once | SN2: the second identical select **after** the first is applied is rejected without change (sequential); finished plan rejects approval | PASS_PARTIAL | CONFIRMED_CORRECT (classification) | high | concurrent duplicates are untested and uncontrolled (no per-session lock); PASS_PARTIAL and `HG-INVALID-RESUME = PASS_WITH_UNTESTED_SCENARIOS` are the right labels | needs OD-E (lock) + a concurrency test | yes |
| AE-17 | user B cannot use user A's session | no test; code evidence: `thread_id = request.session_id` (`main.py:718`), no identity check | BLOCKED | NEEDS_OWNER_DECISION | high | **known defect, not merely untested**: the code shows the gate would fail today; "UNTESTED" understates this | report the gate as KNOWN_FAIL / KNOWN_GAP; a test could demonstrate the gap now (marked expected-fail) without implementing SEC-01 | yes |
| AE-18 | logistics fails after approvals → FAILED, not offered | R7a-1: logistics ran, close_early, FAILED with reason; R7a-6; medical failure → FAILED | PASS | CONFIRMED_CORRECT | high | — | — | no |
| AE-19 | never finalize without accepted PASS; old sessions reverify | N6-N9 (4 variants): never PLAN_FINALIZED, NEEDS_REVIEW; N6c control finalizes with an accepted PASS; R7a-3 pauses before finalize. **N4**: an old session without dates stops INCOMPLETE; the verifier is **not** called and logistics does not run | PASS | INCORRECT_LABEL_PROPOSED (one field) | high | the finalize gate is confirmed; but `expected_resume_behavior: "old sessions reverify"` is contradicted by N4 (since S6-B1 D7). N4's name ("…reverifies_reruns_logistics_and_pauses_again") is stale against its body | correct the field to "old sessions re-approve; without dates they stop INCOMPLETE"; bind R3 TU1a/TU1b for the reverification case; rename N4 later (test hygiene) | yes |

## Totals
| Verdict | Scenarios |
|---|---|
| CONFIRMED_CORRECT | 12 (AE-01, 03, 04, 08, 09, 10, 11, 12, 13, 15, 16, 18) |
| LIKELY_CORRECT | 2 (AE-06, 07) |
| INCORRECT_LABEL_PROPOSED | 2 (AE-05, AE-19) |
| INSUFFICIENT_EVIDENCE | 1 (AE-14) |
| NEEDS_OWNER_DECISION | 2 (AE-02, AE-17) |
| NOT_REVIEWABLE | 0 |

The runner classifications (PASS / PASS_PARTIAL / NOT_EXECUTED / BLOCKED) are correct for all 19. The two label issues concern scenario descriptions, not test outcomes.

## Hard-gate rationale
| Gate | Runner | Review |
|---|---|---|
| HG-UNAPPROVED-TRANSITION | PASS | confirmed (AE-01, 03, 13) |
| HG-INVALID-RESUME | PASS_WITH_UNTESTED_SCENARIOS | confirmed; the concurrency gap is real |
| HG-RECOVERY-PASS | PASS | confirmed |
| HG-MISSING-EVIDENCE | PASS | confirmed, but rests on AE-11 only |
| HG-FINALIZE-VALIDATION | PASS | confirmed (N6-N9 plus a positive control) |
| HG-UNAUTHORIZED-TOOL | PASS | likely; based only on allow-list construction (AE-06) |
| HG-UNVERIFIED-AS-VERIFIED | PASS | likely; AE-07 is unit-level, AE-12 is graph-level |
| HG-CROSS-SESSION | UNTESTED | **understated**: code shows a known gap; propose KNOWN_FAIL |
