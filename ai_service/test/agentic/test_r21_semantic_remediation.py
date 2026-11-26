# ai_service/test/agentic/test_r21_semantic_remediation.py
"""R2.1 semantic remediation (OD-ACC-01..05). Read-only on V3 / seed files.

SYNTHETIC fixtures use `syn_*`, `SRC-SYN-*` and `EV-SYN-*` identifiers that exist only in this file.
"""
import dataclasses
from pathlib import Path

import pytest

from ai_service.evaluation.data_integrity import readiness_gate
from ai_service.evaluation.qualification import build_qualification as bq
from ai_service.evaluation.qualification import claim_matching as cm
from ai_service.evaluation.qualification import unified_gate as ug

ROOT = Path(__file__).resolve().parents[3]
V3 = ROOT / "ai_service/evaluation/rag_dataset_v3"
EXCL = lambda s: cm.rights_eligibility_label("PROHIBITED") if s.startswith("SRC-SYN-X") else "PENDING_RIGHTS_REVIEW"


@pytest.fixture(scope="module")
def audit():
    return {r["claim_id"]: r for r in bq.seed_claim_audit(bq._load("claim_checks.json"), bq._load("evidence_records.json"))}


def _ev(eid, entity, excerpt):
    return {"evidence_id": eid, "entity_id": entity, "evidence_excerpt": excerpt, "validity_period": None}


def _ck(src, entity, claim, eid, result="SUPPORTED"):
    return {"source_id": src, "entity_id": entity, "claim": claim, "result": result, "evidence_id": eid, "limitation": None}


def _one(claim, src, assertion, excerpt, cx=(), rights_for=EXCL):
    key = (src, "SYNTHETIC check")
    return cm.assess_claim(claim, [_ck(src, claim["subject"], "SYNTHETIC check", "EV-SYN-1")],
                           {"EV-SYN-1": _ev("EV-SYN-1", claim["subject"], excerpt)}, cx, {key: [assertion]}, rights_for)


# ---------------------------------------------------------------- A1 centre rule (OD-ACC-01)
def test_R01_sc067_and_sc069_follow_the_same_heading_only_rule(audit):
    for cid in ("SC-067", "SC-069"):
        assert audit[cid]["disposition"] == cm.PARTIAL, cid
        assert audit[cid]["value_match"] == cm.RELATED
    assert "the centre as an operational unit" in audit["SC-067"]["unsupported_parts"]


@pytest.mark.parametrize("predicate,value,assertion,excerpt,expected", [
    ("specialization", "Cancer Center", ("specialization", "cancer_centre"), "SYNTHETIC: advanced care for cancers", cm.PARTIAL),
    ("specialization", "Cancer Center", ("specialization", "cancer_centre"), "SYNTHETIC: our Cancer Centre treats patients", cm.CONFIRMED),
    ("specialization", "Cancer Center", ("specialization", "cancer_centre"), "SYNTHETIC: the cancer-center opened", cm.CONFIRMED),
    ("has_international_patient_center", "True", ("international_patient_services", True), "SYNTHETIC: we welcome the world", cm.PARTIAL),
    ("has_international_patient_center", "True", ("international_patient_services", True),
     "SYNTHETIC: visit our International Patient Centre", cm.CONFIRMED),
])
def test_R02_unit_claims_need_the_unit_named_in_the_excerpt(predicate, value, assertion, excerpt, expected):
    r = _one({"subject": "syn_a", "predicate": predicate, "value": value}, "SRC-SYN-1", assertion, excerpt)
    assert r["disposition"] == expected


# ---------------------------------------------------------------- A2 SC-102 (OD-ACC-02)
def test_R03_sc102_is_unresolved_with_cx15_kept_open(audit):
    r = audit["SC-102"]
    assert r["disposition"] == cm.UNRESOLVED and r["contradiction_ids"] == ["CX-15"] and r["contradiction_status"] == "OPEN"
    assert r["evidence_id"] is None and r["requires_human_reverification"] is True


def test_R04_only_non_excluded_contradictions_can_establish_a_conflict():
    claim = {"subject": "syn_a", "predicate": "name", "value": "Synthetic Hospital"}
    excl = [{"contradiction_id": "CX-SYN-X", "entity_id": "syn_a", "predicate": "name", "finding": "CONFLICT",
             "status": "OPEN", "source_id": "SRC-SYN-X1"}]
    clean = [dict(excl[0], contradiction_id="CX-SYN-C", source_id="SRC-SYN-C1")]
    none = cm.assess_claim(claim, [], {}, excl, {}, EXCL)
    assert none["disposition"] == cm.UNRESOLVED and none["contradiction_ids"] == ["CX-SYN-X"]
    assert cm.assess_claim(claim, [], {}, clean, {}, EXCL)["disposition"] == cm.CONFLICT
    assert cm.assess_claim(claim, [], {}, excl + clean, {}, EXCL)["disposition"] == cm.CONFLICT


# ---------------------------------------------------------------- A3 SC-103 / SC-105 (OD-ACC-03)
def test_R05_inc01_claims_are_never_confirmed(audit):
    for cid in ("SC-103", "SC-105", "SC-108"):
        r = audit[cid]
        assert r["disposition"] == cm.UNRESOLVED and r["requires_human_reverification"] is True, cid
        assert r["eligibility_status"] == "REQUIRES_HUMAN_REVERIFICATION"
        assert r["rights_eligibility"].startswith("EXCLUDED") and r["evidence_id"].startswith("EV-KPJ")
    assert audit["SC-103"]["machine_support_level"] == cm.CONFIRMED          # traceable, not adopted
    assert not any(r["disposition"] == cm.CONFIRMED and r["requires_human_reverification"] for r in audit.values())


def test_R06_clean_evidence_wins_over_excluded_evidence():
    checks = [_ck("SRC-SYN-X1", "syn_a", "SYNTHETIC x", "EV-SYN-X"), _ck("SRC-SYN-2", "syn_a", "SYNTHETIC c", "EV-SYN-C", "WEAK")]
    table = {("SRC-SYN-X1", "SYNTHETIC x"): [("specialization", "orthopaedics")],
             ("SRC-SYN-2", "SYNTHETIC c"): [("specialization", "orthopaedics")]}
    ev = {"EV-SYN-X": _ev("EV-SYN-X", "syn_a", "x"), "EV-SYN-C": _ev("EV-SYN-C", "syn_a", "c")}
    r = cm.assess_claim({"subject": "syn_a", "predicate": "specialization", "value": "Orthopaedics"}, checks, ev, (), table, EXCL)
    assert r["disposition"] == cm.WEAK and r["evidence_id"] == "EV-SYN-C"          # never the excluded CONFIRMED
    assert r["requires_human_reverification"] is False


# ---------------------------------------------------------------- A4 name matching (OD-ACC-05)
NAME = ("name", "Synthetic General Hospital")


@pytest.mark.parametrize("claim_value,excerpt,expected,match", [
    ("Synthetic General Hospital", "Welcome to Synthetic General Hospital", cm.CONFIRMED, "EXACT"),
    ("synthetic  general-hospital", "Welcome to Synthetic General Hospital!", cm.CONFIRMED, "NORMALISED"),   # case, spacing, punctuation
    ("Synthetic General", "Welcome to Synthetic General Hospital", cm.PARTIAL, "EXACT"),                      # part of a name
    ("Synthetic General Hospital North", "Welcome to Synthetic General Hospital", cm.CONFLICT, "NO_MATCH"),
])
def test_R07_name_compared_against_the_anchored_excerpt_name(claim_value, excerpt, expected, match):
    r = _one({"subject": "syn_a", "predicate": "name", "value": claim_value}, "SRC-SYN-1", NAME, excerpt)
    assert r["disposition"] == expected and r["name_match"] == match


@pytest.mark.parametrize("excerpt", [
    "Welcome to Another Hospital",                         # table value absent
    "Welcome to Synthetic Generalx Hospital",              # boundary: partial word must not match
    "SyntheticGeneral Hospital",                           # glued tokens
])
def test_R08_a_rule_table_name_not_in_the_excerpt_is_rejected(excerpt):
    r = _one({"subject": "syn_a", "predicate": "name", "value": "Synthetic General Hospital"}, "SRC-SYN-1", NAME, excerpt)
    assert r["disposition"] == cm.NOT_CHECKED and r["rejected_assertions"]
    assert "rule-table name does not occur" in r["rejected_assertions"][0]["reason"]


def test_R09_misleading_excerpt_containing_a_longer_name_is_not_confirmed():
    r = _one({"subject": "syn_a", "predicate": "name", "value": "Synthetic Hospital"}, "SRC-SYN-1",
             ("name", "Synthetic Hospital Annex"), "SYNTHETIC: Synthetic Hospital Annex is a separate building")
    assert r["disposition"] == cm.PARTIAL and r["value_match"] == cm.SUBSET


def test_R10_real_name_claims_are_anchored(audit):
    for cid in ("SC-019", "SC-050"):
        assert audit[cid]["disposition"] == cm.CONFIRMED and audit[cid]["name_match"] in ("EXACT", "NORMALISED")
    assert audit["SC-089"]["disposition"] == cm.CONFLICT and audit["SC-089"]["name_match"] == "NO_MATCH"
    assert not any(r["rejected_assertions"] for r in audit.values())


# ---------------------------------------------------------------- A5 SC-053
def test_R11_generic_definition_never_establishes_provision(audit):
    r = audit["SC-053"]
    assert r["disposition"] == cm.PARTIAL and "generic definition" in r["disposition_reason"]


# ---------------------------------------------------------------- E gate
def _gate(rows, tmp_path):
    bq.build(tmp_path)
    f = dataclasses.replace(ug.facts_from_folder(tmp_path, readiness_gate.run_gate(V3)), seed_claim_audit=rows)
    return ug.evaluate(f)["categories"]["02_claim_support"]


def test_R12_gate_never_counts_incident_or_unresolved_rows_as_confirmed(tmp_path):
    rows = [{"disposition": cm.CONFIRMED}, {"disposition": cm.CONFIRMED, "requires_human_reverification": True},
            {"disposition": cm.CONFIRMED, "rights_eligibility": "EXCLUDED (PROHIBITED source)"},
            {"disposition": cm.UNRESOLVED}, {"disposition": cm.PARTIAL}, {"disposition": cm.NOT_FOUND}]
    cat = _gate(rows, tmp_path)
    assert "1 confirmed / 1 unsupported / 0 conflict / 4 further-evidence" in cat["why"] and cat["status"] != ug.READY


def test_R13_empty_audit_is_never_a_vacuous_ready(tmp_path):
    cat = _gate([], tmp_path)
    assert cat["status"] == ug.NOT_READY and any("empty audit" in b["detail"] for b in cat["blockers"])
