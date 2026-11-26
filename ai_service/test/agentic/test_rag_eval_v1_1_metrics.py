# ai_service/test/agentic/test_rag_eval_v1_1_metrics.py
"""RAG evaluation v1.1: metric definitions and dataset integrity (evaluation tooling only; no production code).

Hand-computed expectations for each formula, so a wrong denominator cannot pass silently.
"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "ai_service" / "evaluation" / "rag_v1_1"
_spec = importlib.util.spec_from_file_location("rag_v1_1_runner", HERE / "run_rag_eval_v1_1.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

REL1 = {"a"}
REL2 = {"a", "b"}


def test_strict_precision_divides_by_k_not_by_results_returned():
    assert m.precision_at_k(["a"], REL1) == pytest.approx(1 / 3)
    assert m.result_set_precision_at_k(["a"], REL1) == 1.0          # the v1 figure, now named explicitly
    assert m.precision_at_k(["x", "a", "b"], REL2) == pytest.approx(2 / 3)
    assert m.result_set_precision_at_k([], REL1) is None           # undefined, never 0 or 1


def test_recall_hit_rprecision_rr():
    assert m.recall_at_k(["b", "x", "a"], REL2) == 1.0
    assert m.recall_at_k(["b", "x", "a"], REL2, 1) == 0.5           # capped for multi-relevant cases
    assert m.hit_at_k(["x", "a"], REL1, 1) is False and m.hit_at_k(["x", "a"], REL1) is True
    assert m.r_precision(["a", "x", "b"], REL2) == 0.5              # top-R with R = 2
    assert m.reciprocal_rank(["x", "x", "a"], REL1) == pytest.approx(1 / 3)
    assert m.reciprocal_rank(["x"], REL1) == 0.0


def test_date_validity_and_provenance_completeness():
    assert m.date_valid({"_date_status": "unknown", "_last_updated": None})
    assert not m.date_valid({"_date_status": "unknown", "_last_updated": "2025-01-01"})   # inconsistent
    assert m.date_valid({"_date_status": "recorded_unverified", "_last_updated": "2025-03-10"})
    assert not m.date_valid({"_date_status": "recorded_unverified", "_last_updated": "soon"})
    assert not m.date_valid({"_date_status": "current"})                                  # not in vocabulary
    ok = {"_verification_status": "recorded_unverified", "_date_status": "unknown", "provenance": {"source": "x"}}
    assert m.provenance_complete(ok)
    assert not m.provenance_complete(dict(ok, provenance={"source": None}))
    assert not m.provenance_complete(dict(ok, _verification_status="trusted"))


def test_unknown_cost_is_never_a_number():
    assert m.unknown_handled({"kind": "unknown"})
    assert not m.unknown_handled({"kind": "unknown", "low": 0})
    assert not m.unknown_handled({"kind": "seed_range", "low": 1, "high": 2})
    assert m.cost_evidence_complete({"kind": "seed_range", "currency": "USD", "low": 1, "high": 2, "unit": "per knee"})
    assert not m.cost_evidence_complete({"kind": "seed_range", "currency": "USD", "low": 1, "high": 2, "unit": None})


def test_aggregates_state_numerator_denominator_and_unit():
    assert m.ratio([True, False, True], "records") == {"numerator": 2, "denominator": 3, "unit": "records",
                                                        "value": 0.667}
    assert m.ratio([], "cases")["value"] is None
    assert m.mean([1.0, None, 0.5], "cases") == {"value": 0.75, "sum": 1.5, "denominator": 2, "unit": "cases"}


def test_dataset_v1_1_keeps_v1_cases_and_flags_duplicates():
    spec = json.loads((HERE / "rag_eval_dataset_v1_1.json").read_text(encoding="utf-8"))
    v1 = json.loads((ROOT / "ai_service/evaluation/rag_v1/rag_eval_dataset_v1.json").read_text(encoding="utf-8"))
    by_id = {c["case_id"]: c for c in spec["cases"]}
    for c in v1["cases"]:                                         # v1 content unchanged inside v1.1
        assert {k: by_id[c["case_id"]][k] for k in c} == c
    keys = [(c["category"], c["query"].casefold()) for c in spec["cases"] if c["retrieval_aggregate"]]
    assert len(keys) == len(set(keys))                             # no duplicate counted twice
    assert by_id["R-C01"]["retrieval_aggregate"] is False and by_id["R-C01"]["duplicate_of"] == "R-T01"
    imported = [c for c in spec["cases"] if c["origin"].startswith("kb_lookup_cases.json")]
    assert imported and all(not c["expected_verification_status"] and c["expected_cost_behaviour"] is None
                            for c in imported)                     # no expectations invented for imports
    assert all(c["difficulty"] != "unclassified" for c in spec["cases"])
