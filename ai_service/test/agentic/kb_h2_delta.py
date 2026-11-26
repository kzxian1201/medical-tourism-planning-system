# ai_service/test/agentic/kb_h2_delta.py
"""The complete, owner-approved change of H-2 (2026-11-25) on the fixed 30-case KB lookup set.

The dated baselines (kb_lookup_baseline_2026-11-17.json, kb_lookup_results_2026-11-18.json)
are historical evidence and stay as recorded. Tests that pin them compare against the
baseline with exactly this delta applied, so any other change in matching still fails.
Measured with run_kb_lookup_eval.py before and after the change (evidence folder
h2-h3-20261125, 04_regression_diff.txt): these 4 rows are the only differences.
"""

H2_DELTA = {
    # A. query-side alias: "Total Knee Arthroplasty" -> knee replacement
    ("KB-27", "kb_tool"): ["treatment_ortho_01"],
    # B. ties now by name relevance, then name ascending (was reverse-alphabetical); same sets
    ("KB-18", "kb_tool"): ["hosp_my_kl_02", "hosp_my_joh_01", "hosp_my_pen_02"],
    ("KB-19", "kb_tool"): ["hosp_my_kl_02", "hosp_my_joh_01", "hosp_my_pen_02"],
    ("KB-20", "kb_tool"): ["hosp_my_mel_01", "hosp_my_kl_01", "hosp_my_sel_01"],
}
NEW_RESULTS = {("KB-27", "kb_tool")}     # rows whose baseline result was empty


def expected_after_h2(case: str, system: str, baseline_returned: list) -> list:
    """What a baseline row must return after H-2. A reorder must be a permutation of
    the baseline; only KB-27 may gain a result."""
    key = (case, system)
    if key not in H2_DELTA:
        return baseline_returned
    after = H2_DELTA[key]
    if key in NEW_RESULTS:
        assert baseline_returned == [], f"{case}: the baseline was expected to be empty"
    else:
        assert sorted(after) == sorted(baseline_returned), f"{case}: H-2 only reorders, never changes the set"
    return after
