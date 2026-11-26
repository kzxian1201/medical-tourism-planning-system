# ai_service/test/agentic/test_c8_control_basis_v4_3.py
"""C8 (2026-11-26): persisted A4 control-basis vocabulary and mapping (V4.3 candidate, additive).

Synthetic fixtures for the rules; one integration check against the V4.2 candidate in the evidence
folder (skipped, and reported as skipped, when that folder is not present, e.g. in CI).
"""
import hashlib
import json
from pathlib import Path

import pytest

from ai_service.evaluation.rag_dataset_v4 import control_basis_v4_3 as cb
from ai_service.evaluation.rag_dataset_v4 import schema

V4_2 = Path("E:/Utar/Degree/Y3/FYP/FYP 2/v1.0-evidence-20261123/r2.1-consolidated-remediation-20261126/"
            "candidates/rag_dataset_v4.2/queries.json")


def fixture_queries():
    rows = [{"query_id": qid, "control_type": "CANNOT_VERIFY", "negative_control_basis": "NOT_RECORDED",
             "basis_accepted_by_owner": False} for qid in cb.MAPPING]
    rows.append({"query_id": "V3-A01", "control_type": "NONE", "negative_control_basis": None,
                 "basis_accepted_by_owner": False})
    rows.append({"query_id": "V3-H09", "control_type": "ABSTAIN_NOT_IN_KB", "negative_control_basis": "KB_ABSENCE",
                 "basis_accepted_by_owner": False})
    return rows


def test_C8_1_mapping_reproduces_the_A4_approved_counts_and_has_no_confirmed_absent():
    cb.check_mapping()
    assert cb.mapping_counts() == {"NOT_FOUND": 2, "NOT_CHECKED": 4, "POLICY_EXCLUSION": 2, "MIXED": 5, "LAPSED": 1}
    assert all(b != "CONFIRMED_ABSENT" for b, _, _ in cb.MAPPING.values())


def test_C8_2_v4_2_schema_is_untouched_and_v4_3_is_a_superset():
    assert schema.CONTROL_BASIS == ("KB_ABSENCE", "NOT_FOUND_ON_SOURCES_READ", "NOT_CHECKED", "CONFIRMED_ABSENT",
                                    "AMBIGUITY", "NOT_RECORDED")
    assert cb.CONTROL_BASIS_V4_3[:len(schema.CONTROL_BASIS)] == schema.CONTROL_BASIS
    assert set(cb.NEW_VALUES) == {"POLICY_EXCLUSION", "MIXED", "EVIDENCE_OF_LAPSE"}


def test_C8_3_apply_changes_only_mapped_not_recorded_controls_and_never_mutates_input():
    rows = fixture_queries()
    before = json.dumps(rows, sort_keys=True)
    out, log = cb.apply_to_queries(rows)
    assert json.dumps(rows, sort_keys=True) == before
    assert len(log) == 14 and {r["query_id"] for r in log} == set(cb.MAPPING)
    by_id = {q["query_id"]: q for q in out}
    assert by_id["V3-A01"]["negative_control_basis"] is None and by_id["V3-H09"]["negative_control_basis"] == "KB_ABSENCE"
    assert by_id["V3-R04"]["negative_control_basis_components"] == ["POLICY_EXCLUSION", "NOT_CHECKED"]
    assert all(q["basis_accepted_by_owner"] is False for q in out)
    assert cb.validate_v4_3_controls(out) == []


@pytest.mark.parametrize("mutate,match", [
    (lambda rows: rows.pop(0), "missing"),
    (lambda rows: rows.append({"query_id": "V3-X99", "control_type": "CANNOT_VERIFY",
                               "negative_control_basis": "NOT_RECORDED"}), "no accepted classification"),
    (lambda rows: rows[0].update(negative_control_basis="NOT_CHECKED"), "expected NOT_RECORDED"),
    (lambda rows: rows[0].update(control_type="NONE"), "not a negative control"),
    (lambda rows: rows.append(dict(rows[0])), "duplicate"),
])
def test_C8_4_unexpected_input_is_an_error_not_a_silent_skip(mutate, match):
    rows = fixture_queries()
    mutate(rows)
    with pytest.raises(cb.ControlBasisError, match=match):
        cb.apply_to_queries(rows)


@pytest.mark.parametrize("row,fragment", [
    ({"query_id": "q", "control_type": "CANNOT_VERIFY", "negative_control_basis": "NOT_RECORDED"}, "NOT_RECORDED"),
    ({"query_id": "q", "control_type": "CANNOT_VERIFY", "negative_control_basis": "CONFIRMED_ABSENT"}, "CONFIRMED_ABSENT"),
    ({"query_id": "q", "control_type": "CANNOT_VERIFY", "negative_control_basis": "MIXED",
      "negative_control_basis_components": ["NOT_CHECKED"]}, "MIXED"),
    ({"query_id": "q", "control_type": "CANNOT_VERIFY", "negative_control_basis": "MADE_UP"}, "unknown"),
    ({"query_id": "q", "control_type": "NONE", "negative_control_basis": "NOT_CHECKED"}, "non-control"),
    ({"query_id": "q", "control_type": "CANNOT_VERIFY", "negative_control_basis": "EVIDENCE_OF_LAPSE",
      "basis_accepted_by_owner": True}, "owner-accepted"),
])
def test_C8_5_v4_3_validator_rejects_invalid_bases(row, fragment):
    assert any(fragment in e for e in cb.validate_v4_3_controls([row]))


@pytest.mark.skipif(not V4_2.is_file(), reason="V4.2 candidate not present (evidence folder outside the repo)")
def test_C8_6_integration_with_the_real_v4_2_candidate_leaves_it_unchanged():
    digest = hashlib.sha256(V4_2.read_bytes()).hexdigest()
    rows = json.loads(V4_2.read_text(encoding="utf-8"))
    out, log = cb.apply_to_queries(rows)
    assert len(log) == 14 and cb.validate_v4_3_controls(out) == []
    assert hashlib.sha256(V4_2.read_bytes()).hexdigest() == digest
