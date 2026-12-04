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

# 2026-12-04 owner-directed disposition: the three Gleneagles records are EXCLUDED_PENDING_RIGHTS_CLEARANCE (by id and
# by provider name). Every baseline row that returned one loses exactly those ids; a hospital query naming Gleneagles
# returns nothing (no substitution). Applies to both systems (lookup tool and catalogue).
GLENEAGLES_IDS = ("hosp_my_kl_02", "hosp_my_pen_02", "hosp_my_joh_01")
GLENEAGLES_DELTA_CASES = {("KB-06", "kb_tool"), ("KB-06", "catalogue"), ("KB-07", "kb_tool"), ("KB-07", "catalogue"),
                          ("KB-08", "kb_tool"), ("KB-08", "catalogue"), ("KB-18", "kb_tool"), ("KB-19", "kb_tool"),
                          ("KB-29", "kb_tool"), ("KB-29", "catalogue")}


def expected_after_governance(case: str, system: str, returned: list) -> list:
    """What a row must return once withheld records are excluded: the listed ids removed, nothing else changed."""
    removed = list(GOVERNANCE_DELTA.get((case, system), []))
    if (case, system) in GLENEAGLES_DELTA_CASES:
        held = [i for i in GLENEAGLES_IDS if i in returned]
        assert held, f"{case}/{system}: the baseline was expected to hold a Gleneagles record"
        removed += held
    if not removed:
        return returned
    assert all(i in returned for i in removed), f"{case}/{system}: the baseline was expected to hold {removed}"
    return [i for i in returned if i not in removed]
