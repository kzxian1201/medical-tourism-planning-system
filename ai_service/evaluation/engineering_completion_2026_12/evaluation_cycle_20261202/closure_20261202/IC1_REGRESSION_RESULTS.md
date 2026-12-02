# IC-1 regression results

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (`CHANGE_MANIFEST.json`) |
| Evidence class | DETERMINISTIC_TEST + OFFLINE_BENCHMARK |
| IC-1 tests | 33 passed / 0 failed / 0 skipped (2.0 s) |
| Targeted KB / planner / workflow files | 334 passed / 0 failed / 0 skipped (21.0 s) |
| Full backend | 3109 passed / 0 failed / 16 skipped (221.2 s); min free RAM during run 3.677 GB |


## Required cases -> tests (`ai_service/test/agentic/test_ic1_treatment_identity.py`)

| # | Case | Tests |
|---|---|---|
| 1 | hip request -> hip record | `test_rule[hip replacement-Hip...]`, `test_ranked_hip_query_returns_hip_not_knee[*]` |
| 2 | knee request -> knee record | `test_rule[knee...-Knee...]`, `test_knee_request_knee_plan_unchanged` |
| 3 | hip request -> knee record | `test_rule[hip...-Knee...]`, `test_ranked_hip_query_with_only_a_knee_record_returns_nothing[*]`, `test_hip_request_knee_plan_is_removed_and_the_step_stops` |
| 4 | knee request -> hip record | `test_rule[knee...-Hip...]`, `test_ranked_knee_query_with_only_a_hip_record_returns_nothing` |
| 5 | ambiguous wording | `test_rule[joint replacement...]`, `test_rule[knee or hip...]`, `test_query_without_a_procedure_keeps_undetermined_records` |
| 6 | unknown procedure | `test_rule[I need medical treatment...]`, `test_unknown_procedure_rejects_every_different_procedure`, `test_request_without_a_named_procedure_keeps_the_option` |
| 7 | no matching KB record | `test_ranked_hip_query_with_only_a_knee_record_returns_nothing[*]` |
| 8 | BM25 result filtering (and dense/hybrid code paths) | `test_ranked_hip_query_returns_hip_not_knee[bm25/dense/hybrid]` |
| 9 | keyword fallback | `test_keyword_rollback_unchanged` |
| 10 | planner when KB returns no valid match | `test_no_valid_kb_match_and_no_option_invents_nothing`, `test_hip_request_knee_plan_is_removed_and_the_step_stops` |
| - | selected purpose wins | `test_selected_medical_purpose_wins_over_vague_request_text` |
| - | mixed options | `test_mixed_options_keep_only_the_requested_procedure` |

All IC-1 test outcomes:

| Test | Outcome |
|---|---|
| test_rule[hip replacement-Hip Replacement Surgery-compatible] | passed |
| test_rule[knee replacement-Knee Replacement Surgery-compatible] | passed |
| test_rule[hip replacement-Knee Replacement Surgery-incompatible] | passed |
| test_rule[knee replacement-Hip Replacement Surgery-incompatible] | passed |
| test_rule[joint replacement-Knee Replacement Surgery-undetermined] | passed |
| test_rule[knee or hip replacement-Knee Replacement Surgery-compatible] | passed |
| test_rule[I need medical treatment in Malaysia-Knee Replacement Surgery-undetermined] | passed |
| test_rule[hip resurfacing-Knee Replacement Surgery-incompatible] | passed |
| test_rule[total knee arthroplasty-Knee Replacement Surgery-compatible] | passed |
| test_rule[CABG-Heart Bypass Surgery (CABG)-compatible] | passed |
| test_rule[knee arthroscopy-Knee Replacement Surgery-incompatible] | passed |
| test_rule[heart surgery-Heart Bypass Surgery (CABG)-compatible] | passed |
| test_rule[knee replacement-Orthopaedic Surgery-undetermined] | passed |
| test_rule[liver transplant-Heart Bypass Surgery (CABG)-incompatible] | passed |
| test_rule[-Knee Replacement Surgery-undetermined] | passed |
| test_rule_is_symmetric_on_conflict_and_never_compatible_across_sites | passed |
| test_ranked_hip_query_returns_hip_not_knee[bm25] | passed |
| test_ranked_hip_query_returns_hip_not_knee[dense] | passed |
| test_ranked_hip_query_returns_hip_not_knee[hybrid] | passed |
| test_ranked_hip_query_with_only_a_knee_record_returns_nothing[bm25] | passed |
| test_ranked_hip_query_with_only_a_knee_record_returns_nothing[dense] | passed |
| test_ranked_hip_query_with_only_a_knee_record_returns_nothing[hybrid] | passed |
| test_ranked_knee_query_with_only_a_hip_record_returns_nothing | passed |
| test_unknown_procedure_rejects_every_different_procedure | passed |
| test_query_without_a_procedure_keeps_undetermined_records | passed |
| test_keyword_rollback_unchanged | passed |
| test_other_categories_are_not_filtered | passed |
| test_hip_request_knee_plan_is_removed_and_the_step_stops | passed |
| test_knee_request_knee_plan_unchanged | passed |
| test_mixed_options_keep_only_the_requested_procedure | passed |
| test_selected_medical_purpose_wins_over_vague_request_text | passed |
| test_request_without_a_named_procedure_keeps_the_option | passed |
| test_no_valid_kb_match_and_no_option_invents_nothing | passed |

## Changed existing test (disclosed)

`test_eval_cycle_20261202_transitions.py::test_W12_*` was written on 2 Dec to DEMONSTRATE the gap (it asserted the
knee record reached the pause). It now asserts the fix (no knee record, no "matching" claim, no option, code
`treatment_intent_mismatch`). This makes the 2 Dec SHA-256 manifest report that one file as changed; the 2 Dec
manifest is left as the historical record. No other existing test was modified.

## Invariant check on the runtime KB (OFFLINE_BENCHMARK, real tool)

Treatment records returned for treatment-category queries that the rule classifies as a different procedure:

| Method | Before IC-1 | After IC-1 |
|---|---|---|
| keyword | 0 | 0 |
| bm25 | 11 | 0 |
| dense | 30 | 0 |
| hybrid | 32 | 0 |
