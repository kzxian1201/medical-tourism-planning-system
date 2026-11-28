# ai_service/test/agentic/test_qualification_and_unified_gate.py
"""Pre-evaluation qualification registers and the 15-category unified gate (offline)."""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from ai_service.evaluation.data_integrity import readiness_gate
from ai_service.evaluation.qualification import build_qualification as bq
from ai_service.evaluation.qualification import unified_gate as ug

ROOT = Path(__file__).resolve().parents[3]
V3 = ROOT / "ai_service/evaluation/rag_dataset_v3"
KB = ROOT / "ai_service/src/db/medical_knowledge.db"


@pytest.fixture(scope="module")
def registers(tmp_path_factory):
    out = tmp_path_factory.mktemp("qual")
    bq.build(out)
    return out


@pytest.fixture(scope="module")
def integrity():
    return readiness_gate.run_gate(V3)


def _facts(registers, integrity, **kw):
    base = dict(governance_policy_documented=True, credential_tests_passed=True,
                credential_isolated_mode_available=True, backend_failed=0,
                rag_blockers_open=["dense retrieval and reranker not implemented"],
                agent_blockers_open=["live model id, pricing and max_cost not supplied"],
                whole_system_blockers_open=["B3 BLOCKED", "external tools STUBBED"])
    base.update(kw)
    return ug.facts_from_folder(registers, integrity, **base)


# The Active KB is git-ignored and not reproducible from tracked data; skip only when it is absent.
@pytest.mark.skipif(not KB.is_file(),
                    reason="Active KB fixture absent: ai_service/src/db/medical_knowledge.db (git-ignored, not reproducible from tracked data)")
def test_Q1_build_is_deterministic_and_reads_only(registers, tmp_path):
    assert KB.exists()
    kb_before = hashlib.sha256(KB.read_bytes()).hexdigest()
    v3_before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in V3.glob("*.json")}
    second = bq.build(tmp_path / "again")
    first = json.loads((registers / "QUALIFICATION_MANIFEST.json").read_text(encoding="utf-8"))
    assert first["files"] == second["files"]
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in V3.glob("*.json")} == v3_before
    assert hashlib.sha256(KB.read_bytes()).hexdigest() == kb_before


def test_Q2_no_query_is_eligible_or_authorised_and_review_is_never_claimed(registers):
    overlay = json.loads((registers / "DATASET_QUALIFICATION_OVERLAY.json").read_text(encoding="utf-8"))
    assert len(overlay) == 45
    assert not any(q["dataset_eligible"] or q["experiment_authorized"] or q["ground_truth_independently_reviewed"]
                   for q in overlay)
    # source_verified is derived from evidence status, never assumed
    ev = {e["evidence_id"]: e for e in json.loads((V3 / "evidence_records.json").read_text(encoding="utf-8"))}
    for q in overlay:
        expect = bool(q["evidence_ids"]) and all(ev[e]["evidence_verification_status"] == "Verified" for e in q["evidence_ids"])
        assert q["source_verified"] is expect
    # every rights label is a screening label from the allowed set
    allowed = {"OPEN_LICENSE_APPROVED", "GOVERNMENT_OPEN_DATA_APPROVED", "FACTUAL_REFERENCE_ONLY", "ATTRIBUTION_REQUIRED",
               "PERMISSION_REQUIRED", "RIGHTS_UNCLEAR", "RESTRICTED", "PROHIBITED", "N/A (no evidence)"}
    assert all(set(q["rights_status"]) <= allowed for q in overlay)


def test_Q3_rights_and_seed_audit_are_conservative(registers):
    rights = json.loads((registers / "DATA_RIGHTS_REGISTER.json").read_text(encoding="utf-8"))
    by_domain = {r["domain"]: r for r in rights}
    assert by_domain["kpjhealth.com.my"]["classification"] == "PROHIBITED"
    assert by_domain["gleneagles.com.my"]["classification"] == "RESTRICTED"
    assert not any(r["classification"] in ("OPEN_LICENSE_APPROVED", "GOVERNMENT_OPEN_DATA_APPROVED") for r in rights)
    assert all(r["reviewer"] is None and r["review_date"] is None for r in rights)          # no fake review
    audit = json.loads((registers / "SEED_CLAIM_AUDIT.json").read_text(encoding="utf-8"))
    for c in audit:
        if c["disposition"] == "CONFIRMED":
            assert c["check_result"] == "SUPPORTED" and c["evidence_id"]
        # CI-07 vocabulary (was: REQUIRES_FURTHER_EVIDENCE for both). Same intent, stricter:
        # weak evidence stays WEAK, an unchecked claim is never supported, NOT_FOUND stays NOT_FOUND.
        if c["check_result"] == "WEAK":
            assert c["disposition"] == "WEAK"                                # weak never becomes confirmed
        if c["check_result"] == "NOT_CHECKED":
            assert c["disposition"] in ("NOT_CHECKED", "CONFLICT", "EXCLUDED", "UNRESOLVED")   # R2.1: SC-102
        if c["check_result"] == "NOT_FOUND":
            assert c["disposition"] == "NOT_FOUND"                           # never CONFLICT / CONFIRMED_ABSENT
        assert c["disposition"] != "CONFIRMED_ABSENT"
        assert c["review_status"] != "Reviewed"
    assert all(c["value"] == "(personal data not reproduced)" for c in audit if c["predicate"] == "doctor_record")


def test_U1_current_state_is_not_ready_and_never_triggers_anything(registers, integrity):
    r = ug.evaluate(_facts(registers, integrity))
    assert r["overall"] == ug.NOT_READY
    assert set(r["categories"]) == set(ug.CATEGORIES)
    assert r["experiments_triggered"] is False and r["active_kb_modified"] is False and r["data02_activated"] is False
    assert all(v == ug.NOT_READY for v in r["evaluation_statuses"].values())
    assert r["structural_findings"] == 0
    assert r["blockers_by_kind"]["INDEPENDENT_REVIEW"] > 0 and r["blockers_by_kind"]["OWNER_AUTHORIZATION"] > 0
    assert r["categories"]["12_credential_isolation"]["status"] == ug.READY


def test_U2_authorisation_alone_cannot_make_an_evaluation_ready(registers, integrity):
    r = ug.evaluate(_facts(registers, integrity, owner_authorizations={k: True for k in ug.EVALUATIONS}))
    assert r["categories"]["15_owner_authorization"]["status"] == ug.READY
    assert r["evaluation_statuses"]["rag_method"] == ug.NOT_READY             # review and rights still block
    assert r["overall"] != ug.READY


def test_U3_zero_structural_findings_do_not_hide_review_blockers(registers, integrity):
    r = ug.evaluate(_facts(registers, integrity))
    assert r["structural_findings"] == 0 and r["overall"] != ug.READY
    assert r["categories"]["06_ground_truth_review"]["status"] == ug.NOT_READY


def test_U4_a_structural_defect_blocks(registers, integrity):
    broken = copy.deepcopy(integrity)
    broken["blocking_findings"] = [{"code": "INJECTED"}]
    r = ug.evaluate(_facts(registers, broken))
    assert r["overall"] == ug.BLOCKED
    assert r["categories"]["05_dataset_quality"]["status"] == ug.BLOCKED


def test_U5_missing_inputs_default_to_not_ready(registers, integrity):
    r = ug.evaluate(ug.facts_from_folder(registers, integrity))           # nothing asserted by the caller
    assert r["categories"]["14_test_baseline"]["status"] == ug.NOT_READY
    assert r["categories"]["12_credential_isolation"]["status"] == ug.NOT_READY
    assert r["categories"]["04_privacy_and_data_governance"]["status"] == ug.NOT_READY
    r2 = ug.evaluate(_facts(registers, integrity, backend_failed=3))
    assert r2["categories"]["14_test_baseline"]["status"] == ug.BLOCKED and r2["overall"] == ug.BLOCKED
