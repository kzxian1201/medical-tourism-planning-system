# ai_service/test/agentic/test_rag_eval_v1_2.py
"""RAG evaluation v1.2 (RD-1, RD-2, RD-3, RD-6): small deterministic fixtures; evaluation tooling only."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "ai_service" / "evaluation" / "rag_v1_2"
_spec = importlib.util.spec_from_file_location("rag_v1_2_runner", HERE / "run_rag_eval_v1_2.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

V11 = json.loads((ROOT / "ai_service/evaluation/rag_v1_1/rag_eval_dataset_v1_1.json").read_text(encoding="utf-8"))
V12 = json.loads((HERE / "rag_eval_dataset_v1_2.json").read_text(encoding="utf-8"))


def _rows():
    # T01 and C01 query the same record; C01 is the duplicate. X is a second record seen twice.
    return [{"case_id": "T01", "retrieval_aggregate": True, "evidence_coverage": [("ortho", True)]},
            {"case_id": "C01", "retrieval_aggregate": False, "evidence_coverage": [("ortho", False)]},
            {"case_id": "H01", "retrieval_aggregate": True, "evidence_coverage": [("x", True)]},
            {"case_id": "Q01", "retrieval_aggregate": True, "evidence_coverage": [("x", False), ("y", True)]}]


def test_duplicates_are_excluded_from_evidence_and_listed():
    agg = m.evidence_aggregate(_rows(), "evidence_coverage")
    assert agg["case_record_pairs"] == {"numerator": 3, "denominator": 4, "unit": "case-record pairs", "value": 0.75}
    assert agg["excluded_duplicate_pairs"] == ["C01:ortho"]


def test_unique_records_are_counted_separately_from_pairs():
    agg = m.evidence_aggregate(_rows(), "evidence_coverage")
    # ortho ok, x has one failing pair, y ok -> 2 of 3 unique records fully satisfied
    assert (agg["unique_records"]["numerator"], agg["unique_records"]["denominator"]) == (2, 3)


def test_same_rule_for_both_kbs_gives_the_same_denominators():
    a, s = _rows(), _rows()
    for r in s:                                    # a different KB: every pair satisfied
        r["evidence_coverage"] = [(e, True) for e, _ in r["evidence_coverage"]]
    ea, es = m.evidence_aggregate(a, "evidence_coverage"), m.evidence_aggregate(s, "evidence_coverage")
    assert ea["case_record_pairs"]["denominator"] == es["case_record_pairs"]["denominator"] == 4
    assert ea["unique_records"]["denominator"] == es["unique_records"]["denominator"] == 3


def _cost_row(cid, observed, unit="per knee", kind="seed_range"):
    return {"case_id": cid, "cost_expected_kind": kind, "cost_expected_unit": unit, "cost_observed": observed}


def test_unit_match_counts_only_observed_ranges():
    rows = [_cost_row("a", {"kind": "seed_range", "low": 1, "high": 2, "unit": "per knee"}),
            _cost_row("b", {"kind": "seed_range", "low": 1, "high": 2, "unit": "per cycle"}),
            _cost_row("c", {"kind": "unknown"}),
            _cost_row("d", {"kind": "unknown"}, unit=None, kind="unknown")]
    s = m.unit_match_summary(rows)
    assert (s["numerator"], s["denominator"]) == (1, 2)
    assert s["unit_mismatch_cases"] == ["b"] and s["range_not_observed_cases"] == ["c"]
    none = m.unit_match_summary([_cost_row("c", {"kind": "unknown"})])
    assert none["denominator"] == 0 and none["value"] is None          # n/a, never 0 %


def test_missing_cost_and_unit_evidence_is_never_invented():
    bare = m.cost_evidence({"cost_estimate": "$3,000 - $6,000"})                 # no USD field, no unit
    assert bare["usd_labelled"] is False and bare["unit"] is None and bare["unlabelled_numbers"] is True
    assert m.cost_conformance({"kind": "unknown"}, bare) == (True, "unknown: only unlabelled amounts (no USD field)")
    assert m.cost_conformance({"kind": "seed_range", "low": 3000.0, "high": 6000.0, "unit": None}, bare)[0] is False
    assert m.cost_conformance({"kind": "unknown", "low": 0}, bare)[0] is False                # unknown is not zero
    assert m.cost_conformance({"kind": "unknown"}, m.cost_evidence(None)) == (True, "unknown: no cost evidence")


def test_ranges_must_come_from_usd_evidence_with_the_records_unit():
    ev = m.cost_evidence({"cost_estimate_usd": "$10,000 - $16,000", "cost_unit": "per knee"})
    ok = {"kind": "seed_range", "low": 10000.0, "high": 16000.0, "unit": "per knee"}
    assert m.cost_conformance(ok, ev)[0] is True
    assert m.cost_conformance(dict(ok, unit="per procedure"), ev)[0] is False          # unit not in the record
    assert m.cost_conformance(dict(ok, high=20000.0), ev)[0] is False                  # bound not in evidence
    numeric = m.cost_evidence({"estimated_market_cost_range_usd_min": 300, "estimated_market_cost_range_usd_max": 1000,
                               "cost_unit": "per package"})
    assert numeric["usd_labelled"] and m.cost_conformance({"kind": "unknown"}, numeric)[1].startswith("conservative")


def test_v1_2_changes_only_the_ten_approved_annotations():
    old = {c["case_id"]: c for c in V11["cases"]}
    changed = {}
    for c in V12["cases"]:
        o = old[c["case_id"]]
        diff = {k for k in set(c) | set(o) if c.get(k) != o.get(k)}
        if diff:
            changed[c["case_id"]] = diff
        assert diff <= {"difficulty", "difficulty_note"}, (c["case_id"], diff)
    assert set(changed) == {"R-H03", "R-H04", "R-T02", "R-T03", "R-T04", "R-D02", "R-D03",
                            "V11-KB-12", "V11-KB-28", "V11-KB-30"}
    assert sum("difficulty" in d for d in changed.values()) == 7
    assert sum("difficulty_note" in d for d in changed.values()) == 3
    assert [c["case_id"] for c in V12["cases"]] == [c["case_id"] for c in V11["cases"]]


def test_medical_centre_clarification_and_specialty_labels_are_preserved():
    by = {c["case_id"]: c for c in V12["cases"]}
    assert by["V11-KB-20"]["expected_behaviour"] == "clarify"                          # RD-5
    assert by["R-Q03"]["expected_relevant_ids"] == ["doc_joh_01"]                       # RD-4 deferred
