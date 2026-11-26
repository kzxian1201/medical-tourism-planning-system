# ai_service/test/agentic/test_ci07_claim_matching.py
"""CI-07 (GOWELLMY-ODR-20261126-R2): explicit claim-to-evidence matching.

Part 1 uses the recorded RAG_DATASET_V3 checks and evidence (read-only; no network).
Part 2 uses SYNTHETIC fixtures (entity ids `syn_*`, sources `SRC-SYN-*`) that exist only in this file.
"""
import hashlib
import json
from pathlib import Path

import pytest

from ai_service.evaluation.qualification import build_qualification as bq
from ai_service.evaluation.qualification import claim_matching as cm
from ai_service.evaluation.qualification import unified_gate as ug

ROOT = Path(__file__).resolve().parents[3]
V3 = ROOT / "ai_service/evaluation/rag_dataset_v3"


@pytest.fixture(scope="module")
def audit():
    rows = bq.seed_claim_audit(bq._load("claim_checks.json"), bq._load("evidence_records.json"))
    return {r["claim_id"]: r for r in rows}


def _row(audit, claim_id, subject, predicate):
    r = audit[claim_id]
    assert (r["subject"], r["predicate"]) == (subject, predicate), "claim ids must stay stable"
    return r


# ---------------------------------------------------------------- Part 1: the five recorded cases
def test_C01_SC069_international_centre_is_not_supported_by_an_accreditation_record(audit):
    r = _row(audit, "SC-069", "hosp_my_sel_01", "has_international_patient_center")
    assert r["evidence_id"] == "EV-SMC-INTL" and "EV-SMC-ACHS" not in r["candidate_evidence_ids"]
    assert r["disposition"] == cm.PARTIAL                 # services for international patients != a dedicated centre
    assert "a dedicated international patient centre" in r["unsupported_parts"]


def test_C02_SC089_a_different_hospital_name_is_a_conflict(audit):
    r = _row(audit, "SC-089", "hosp_my_joh_01", "name")
    assert r["disposition"] == cm.CONFLICT and r["value_match"] == cm.DIFFERENT
    assert r["support"] == "CONTRADICTS" and r["contradiction_status"] == "OPEN"
    assert {"CX-05", "CX-14"} <= set(r["contradiction_ids"])


def test_C03_SC084_generic_travel_help_does_not_establish_the_Dumai_route(audit):
    r = _row(audit, "SC-084", "hosp_my_mel_01", "international_service")
    assert r["disposition"] == cm.PARTIAL and r["evidence_id"] == "EV-MMC-FERRY"
    assert {"Dumai", "Bengkalis"} <= set(r["unsupported_parts"])


def test_C04_SC020_address_parts_are_not_the_published_address(audit):
    r = _row(audit, "SC-020", "hosp_my_kl_02", "address")
    assert r["disposition"] == cm.PARTIAL and r["value_match"] == cm.SUBSET


def test_C05_SC077_a_locality_is_not_a_street_address(audit):
    r = _row(audit, "SC-077", "hosp_my_mel_01", "address")
    assert r["disposition"] == cm.PARTIAL and r["value_match"] == cm.RELATED
    assert "street address" in r["unsupported_parts"]


def test_C06_accreditation_needs_current_validity_and_address_never_gives_a_name(audit):
    for cid in ("SC-021", "SC-022", "SC-036", "SC-037", "SC-052", "SC-064", "SC-079"):
        assert audit[cid]["predicate"] == "certification"
        assert audit[cid]["disposition"] == cm.PARTIAL and audit[cid]["validity_status"] == "UNKNOWN", cid
    assert audit["SC-078"]["disposition"] == cm.WEAK                 # logo text only
    for cid, subject in (("SC-102", "hosp_my_joh_02"), ("SC-034", "hosp_my_pen_01")):   # address blocks only
        r = _row(audit, cid, subject, "name")
        assert r["disposition"] != cm.CONFIRMED and r["evidence_id"] is None


def test_C07_no_unsupported_promotion_and_vocabulary_is_closed(audit):
    for r in audit.values():
        assert r["disposition"] in cm.DISPOSITIONS
        assert r["disposition"] != cm.CONFIRMED_ABSENT                # no recorded evidence of absence
        if r["disposition"] == cm.CONFIRMED:
            assert r["support"] == "DIRECT" and r["value_match"] in (cm.EXACT, cm.ENTAILED) and r["evidence_id"]
        if r["check_result"] == "NOT_FOUND":
            assert r["disposition"] == cm.NOT_FOUND                    # never CONFLICT
        if r["check_result"] == "WEAK":
            assert r["disposition"] == cm.WEAK


def test_C08_kpj_evidence_keeps_its_support_result_but_is_rights_excluded(audit):
    kpj = [r for r in audit.values() if (r["source_id"] or "").startswith("SRC-H-KPJ")]
    assert kpj
    for r in kpj:
        assert r["rights_eligibility"].startswith("EXCLUDED") and r["corpus_eligible"] is False
        assert r["requires_human_reverification"] is True


def test_C09_assertion_table_covers_every_recorded_check_exactly_once():
    checks = json.loads((V3 / "claim_checks.json").read_text(encoding="utf-8"))
    cm.validate_tables(checks)
    with pytest.raises(ValueError):
        cm.validate_tables(checks + [{"source_id": "SRC-SYN-X", "entity_id": "syn_x", "claim": "SYNTHETIC unknown"}])


def test_C10_candidate_regeneration_is_deterministic_and_v3_is_untouched(tmp_path):
    v3_before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in V3.iterdir() if p.is_file()}
    a, b = bq.build(tmp_path / "a"), bq.build(tmp_path / "b")
    assert a["files"] == b["files"] and a["matcher_version"] == cm.MATCHER_VERSION
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in V3.iterdir() if p.is_file()} == v3_before


# ---------------------------------------------------------------- Part 2: SYNTHETIC edge cases
def _ev(eid, entity, excerpt="SYNTHETIC excerpt", validity=None):
    return {"evidence_id": eid, "entity_id": entity, "evidence_excerpt": excerpt, "validity_period": validity}


def _ck(src, entity, claim, result="SUPPORTED", eid=None, limitation=None):
    return {"source_id": src, "entity_id": entity, "claim": claim, "result": result, "evidence_id": eid, "limitation": limitation}


def _assess(claim, checks, evidence, table, contradictions=(), rights_for=None):
    return cm.assess_claim(claim, checks, {e["evidence_id"]: e for e in evidence}, contradictions, table, rights_for)


def test_S01_keyword_collision_between_predicates():
    checks = [_ck("SRC-SYN-1", "syn_a", "SYNTHETIC International accreditation", eid="EV-SYN-1")]
    table = {("SRC-SYN-1", "SYNTHETIC International accreditation"): [("certification", ("ACHS", "accreditation"))]}
    r = _assess({"subject": "syn_a", "predicate": "has_international_patient_center", "value": "True"},
                checks, [_ev("EV-SYN-1", "syn_a")], table)
    assert r["disposition"] == cm.NOT_CHECKED and r["evidence_id"] is None


def test_S02_similar_names_on_different_entities_never_match():
    checks = [_ck("SRC-SYN-2", "syn_b", "SYNTHETIC name", eid="EV-SYN-2")]
    table = {("SRC-SYN-2", "SYNTHETIC name"): [("name", "Synthetic General Hospital")]}
    r = _assess({"subject": "syn_a", "predicate": "name", "value": "Synthetic General Hospital"},
                checks, [_ev("EV-SYN-2", "syn_b")], table)
    assert r["disposition"] == cm.NOT_CHECKED


def test_S03_unmapped_values_are_not_guessed_from_keywords():
    r = _assess({"subject": "syn_a", "predicate": "specialization", "value": "Synthetic Cardio-Ortho Care"}, [], [], {})
    assert r["disposition"] == cm.NOT_CHECKED and r["match_status"] == "NO_RULE"


def test_S04_different_claimed_value_is_a_conflict_and_contradictory_evidence_stays_a_conflict():
    checks = [_ck("SRC-SYN-3", "syn_a", "SYNTHETIC n1", eid="EV-SYN-3"), _ck("SRC-SYN-4", "syn_a", "SYNTHETIC n2", eid="EV-SYN-4")]
    # R2.1 (OD-ACC-05): names must occur in the excerpt, so the fixture excerpts now contain them.
    # The conflicting value is a genuinely different name (a longer name containing the claim would
    # now be a partial name, not a conflict).
    table = {("SRC-SYN-3", "SYNTHETIC n1"): [("name", "Other Synthetic Clinic")],
             ("SRC-SYN-4", "SYNTHETIC n2"): [("name", "Synthetic Hospital")]}
    ev = [_ev("EV-SYN-3", "syn_a", "Welcome to Other Synthetic Clinic"), _ev("EV-SYN-4", "syn_a", "Welcome to Synthetic Hospital")]
    r = _assess({"subject": "syn_a", "predicate": "name", "value": "Synthetic Hospital"}, checks, ev, table)
    assert r["disposition"] == cm.CONFLICT and r["match_status"] == "MIXED"
    assert r["candidate_evidence_ids"] == ["EV-SYN-3", "EV-SYN-4"]


def test_S05_explicit_limitation_qualifiers_cap_support():
    checks = [_ck("SRC-SYN-5", "syn_a", "SYNTHETIC ferry", eid="EV-SYN-5")]
    table = {("SRC-SYN-5", "SYNTHETIC ferry"): [("international_service", ("ferry_terminal_pickup", ()))]}
    r = _assess({"subject": "syn_a", "predicate": "international_service",
                 "value": "Ferry terminal pickup (from Dumai/Bengkalis)"}, checks, [_ev("EV-SYN-5", "syn_a")], table)
    assert r["disposition"] == cm.PARTIAL and r["unsupported_parts"] == ["Dumai", "Bengkalis"]


def test_S06_missing_evidence_and_not_found_are_distinct():
    claim = {"subject": "syn_a", "predicate": "certification", "value": "JCI Accredited"}
    assert _assess(claim, [], [], {})["disposition"] == cm.NOT_CHECKED
    nf = [_ck("SRC-SYN-6", "syn_a", "SYNTHETIC JCI (seed claim)", result="NOT_FOUND")]
    table = {("SRC-SYN-6", "SYNTHETIC JCI (seed claim)"): [("certification", ("JCI", "accreditation"))]}
    r = _assess(claim, nf, [], table)
    assert r["disposition"] == cm.NOT_FOUND and r["disposition"] != cm.CONFIRMED_ABSENT


def test_S07_multiple_candidates_pick_the_strongest_and_list_all():
    checks = [_ck("SRC-SYN-7", "syn_a", "SYNTHETIC ortho weak", result="WEAK", eid="EV-SYN-7"),
              _ck("SRC-SYN-8", "syn_a", "SYNTHETIC ortho", eid="EV-SYN-8")]
    table = {("SRC-SYN-7", "SYNTHETIC ortho weak"): [("specialization", "orthopaedics")],
             ("SRC-SYN-8", "SYNTHETIC ortho"): [("specialization", "orthopaedics")]}
    r = _assess({"subject": "syn_a", "predicate": "specialization", "value": "Orthopaedics"}, checks,
                [_ev("EV-SYN-7", "syn_a"), _ev("EV-SYN-8", "syn_a")], table)
    assert r["disposition"] == cm.CONFIRMED and r["evidence_id"] == "EV-SYN-8"
    assert r["candidate_evidence_ids"] == ["EV-SYN-7", "EV-SYN-8"]


def test_S08_ambiguous_equal_strength_assertions_are_unresolved():
    checks = [_ck("SRC-SYN-9", "syn_a", "SYNTHETIC svc a", eid="EV-SYN-9"),
              _ck("SRC-SYN-10", "syn_a", "SYNTHETIC svc b", eid="EV-SYN-10")]
    table = {("SRC-SYN-9", "SYNTHETIC svc a"): [("certification", ("MHTC", "partner"))],
             ("SRC-SYN-10", "SYNTHETIC svc b"): [("certification", ("MHTC", "elite_partner"))]}
    ev = [_ev("EV-SYN-9", "syn_a", validity="2030"), _ev("EV-SYN-10", "syn_a", validity="2030")]
    r = _assess({"subject": "syn_a", "predicate": "certification", "value": "MHTC Partner"}, checks, ev, table)
    assert r["disposition"] == cm.UNRESOLVED and r["match_status"] == "AMBIGUOUS"


def test_S09_rights_exclusion_is_reported_separately_from_support():
    checks = [_ck("SRC-SYN-11", "syn_a", "SYNTHETIC ortho", eid="EV-SYN-11")]
    table = {("SRC-SYN-11", "SYNTHETIC ortho"): [("specialization", "orthopaedics")]}
    r = _assess({"subject": "syn_a", "predicate": "specialization", "value": "Orthopaedics"}, checks,
                [_ev("EV-SYN-11", "syn_a")], table, rights_for=lambda s: cm.rights_eligibility_label("PROHIBITED"))
    # R2.1 OD-ACC-03 (owner decision) changes the expected disposition from CONFIRMED to UNRESOLVED:
    # rights-excluded evidence can no longer establish a positive result. The machine (factual-text)
    # support stays recorded separately, so the two dimensions are still distinct.
    assert r["disposition"] == cm.UNRESOLVED and r["machine_support_level"] == cm.CONFIRMED and r["support"] == "DIRECT"
    assert r["rights_eligibility"].startswith("EXCLUDED") and r["corpus_eligible"] is False
    assert r["requires_human_reverification"] is True


def test_S10_open_contradiction_keeps_a_supported_claim_in_conflict():
    checks = [_ck("SRC-SYN-12", "syn_a", "SYNTHETIC name", eid="EV-SYN-12")]
    table = {("SRC-SYN-12", "SYNTHETIC name"): [("name", "Synthetic Hospital")]}
    cx = [{"contradiction_id": "CX-SYN", "entity_id": "syn_a", "predicate": "name", "finding": "CONFLICT", "status": "OPEN"}]
    r = _assess({"subject": "syn_a", "predicate": "name", "value": "Synthetic Hospital"}, checks,
                [_ev("EV-SYN-12", "syn_a")], table, contradictions=cx)
    assert r["disposition"] == cm.CONFLICT and r["contradiction_ids"] == ["CX-SYN"]


def test_S11_historical_accreditation_with_validity_known_may_confirm_without_it_may_not():
    checks = [_ck("SRC-SYN-13", "syn_a", "SYNTHETIC JCI", eid="EV-SYN-13")]
    table = {("SRC-SYN-13", "SYNTHETIC JCI"): [("certification", ("JCI", "accreditation"))]}
    claim = {"subject": "syn_a", "predicate": "certification", "value": "JCI Accredited"}
    assert _assess(claim, checks, [_ev("EV-SYN-13", "syn_a")], table)["disposition"] == cm.PARTIAL
    assert _assess(claim, checks, [_ev("EV-SYN-13", "syn_a", validity="SYNTHETIC 2030-2033")], table)["disposition"] == cm.CONFIRMED


def test_S12_gate_counts_every_non_confirmed_disposition(tmp_path):
    """A new or unknown disposition label must never vanish from the 02_claim_support blockers."""
    import dataclasses
    from ai_service.evaluation.data_integrity import readiness_gate
    rows = [{"disposition": d} for d in (cm.CONFIRMED, cm.PARTIAL, cm.WEAK, cm.NOT_CHECKED, cm.UNRESOLVED,
                                          cm.NOT_FOUND, cm.CONFLICT, "SYNTHETIC_UNKNOWN_LABEL", cm.EXCLUDED)]
    bq.build(tmp_path)
    f = dataclasses.replace(ug.facts_from_folder(tmp_path, readiness_gate.run_gate(V3)), seed_claim_audit=rows)
    cat = ug.evaluate(f)["categories"]["02_claim_support"]
    assert "1 confirmed / 1 unsupported / 1 conflict / 5 further-evidence" in cat["why"]
    assert cat["status"] != ug.READY


def test_C11_owner_decisions_on_correction_candidates_are_enforced_and_nothing_is_applied():
    cc = {c["correction_id"]: c for c in bq.correction_candidates()}
    assert [cc[k]["owner_decision"] for k in ("CC-01", "CC-02", "CC-03")] == ["DEFERRED_BY_OWNER"] * 3
    assert cc["CC-04"]["owner_decision"] == "REJECTED_BY_OWNER" and "no supporting evidence" in cc["CC-04"]["owner_decision_note"]
    assert cc["CC-04"]["original"] == "https://princecourt.com/international-patients"      # URL not replaced
    assert all(c["applied"] is False for c in cc.values())
    hospitals = json.loads((bq.SEED / "hospitals.json").read_text(encoding="utf-8"))
    names = {h["id"]: h["name"] for h in hospitals}
    assert names["hosp_my_joh_01"] == "Gleneagles Hospital Medini Johor"                   # CC-01 not applied
    assert names["hosp_my_joh_02"] == "KPJ Puteri Specialist Hospital"                     # CC-02 not applied
