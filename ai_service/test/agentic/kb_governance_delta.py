# ai_service/test/agentic/kb_governance_delta.py
"""The complete change of the runtime data-governance exclusion (2026-12-02) on the fixed 30-case KB lookup set.

Like kb_h2_delta.py: the dated baselines stay as recorded (historical evidence); tests that pin them apply exactly this
delta, so any other change in matching still fails. Only rows whose baseline result was a withheld record change, and
they change only by losing that record (policies/data_governance.py: R-2 prohibited provider, R-3 doctor names).
Measured with the full backend run of 2026-12-02 (evaluation/final_governance_closure_2026_12/regression): these 3 rows
are the only differences.
"""

GOVERNANCE_DELTA = {
    ("KB-05", "kb_tool"): ["hosp_my_joh_02"],     # KPJ Puteri: PROHIBITED source (R-2)
    ("KB-05", "catalogue"): ["hosp_my_joh_02"],
    ("KB-16", "kb_tool"): ["doc_kl_01"],          # doctor category withheld (R-3)
}


def expected_after_governance(case: str, system: str, returned: list) -> list:
    """What a row must return once withheld records are excluded: the listed ids removed, nothing else changed."""
    removed = GOVERNANCE_DELTA.get((case, system))
    if removed is None:
        return returned
    assert all(i in returned for i in removed), f"{case}/{system}: the baseline was expected to hold {removed}"
    return [i for i in returned if i not in removed]
