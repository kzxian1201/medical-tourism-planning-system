"""OD-DATA-01 live-approval candidate (MOH hospital beds 2024): every promotion check passes except the owner's
approval, nothing is promoted, and the candidate is not in the runtime KB or register (2026-12-05). No network."""
import json
from datetime import date
from pathlib import Path

from ai_service.evaluation.final_evidence_consolidation_2026_12_05.data import build_live_candidate as cand
from ai_service.src.agentic.policies import data_governance as dg

TODAY = date(2026, 12, 5)


def test_every_record_fails_only_the_missing_owner_approval():
    out = cand.build(TODAY, None)
    assert out["record_count"] == 68
    # Policy 2.2 (2026-12-05): this first package has no aggregate data contract, so it now also fails
    # aggregate_data_contract. The contract is added by the readiness package
    # (moh_beds_restricted_readiness_2026_12_05), where approval is again the only failing check.
    assert out["gate_summary"] == {"LIVE_APPROVED": 0, "failing_only_approval_evidence": 0}
    assert all(r["gate"]["failed_checks"] == ["approval_evidence", dg.AGGREGATE_CONTRACT_CHECK]
               for r in out["records"])
    assert all(r["synthetic"] is False and r["namespace"] == "real_reference_candidate" for r in out["records"])


def test_the_stored_package_matches_a_rebuild_and_claims_are_bounded():
    stored = json.loads(cand.OUT.read_text(encoding="utf-8"))
    rebuilt = cand.build(date.fromisoformat(stored["built_on"]), None)
    assert [r["record_id"] for r in stored["records"]] == [r["record_id"] for r in rebuilt["records"]]
    assert [r["beds"] for r in stored["records"]] == [r["beds"] for r in rebuilt["records"]]
    assert stored["source"]["raw_sha256_recheck"] == cand.RAW_SHA          # re-downloaded file was identical
    for forbidden in ("treatment or procedure capability", "bed, appointment or surgeon availability", "price or cost"):
        assert forbidden in stored["forbidden_claims"]


def test_the_gate_would_only_admit_it_with_human_approval_evidence():
    rec = cand.build(TODAY, None)["records"][0]
    prov = json.loads(json.dumps(rec["provenance"]))
    prov["promotion"]["approval"] = {"approved_by": "owner", "approved_on": "2026-12-05", "evidence_ref": "test-only",
                                     "method": "llm_review"}
    assert "approval_evidence" in dg.promotion_gate(prov, rec["record_id"], today=TODAY)[1]   # never an LLM
    prov["promotion"]["approval"]["method"] = "owner_approval"
    # Policy 2.2: without the aggregate data contract even owner approval does not promote it.
    assert dg.promotion_gate(prov, rec["record_id"], today=TODAY) == (dg.QUARANTINED_PENDING_RIGHTS,
                                                                      (dg.AGGREGATE_CONTRACT_CHECK,))


def test_the_candidate_is_not_in_the_runtime_register_or_kb():
    ids = {r["record_id"] for r in cand.build(TODAY, None)["records"]}
    register = json.loads(dg.REGISTER_PATH.read_text(encoding="utf-8"))
    assert not ids & {r.get("entity_id") for r in register["records"]}
    assert register["lifecycle"]["live_approved_records"] == 0
    kb = Path(dg.__file__).resolve().parents[2] / "db" / "medical_knowledge.db"
    if kb.exists():
        import sqlite3
        with sqlite3.connect(f"file:{kb}?mode=ro", uri=True) as conn:
            found = conn.execute("SELECT count(*) FROM knowledge_entities WHERE entity_id LIKE 'moh-beds-%'").fetchone()
        assert found == (0,)
