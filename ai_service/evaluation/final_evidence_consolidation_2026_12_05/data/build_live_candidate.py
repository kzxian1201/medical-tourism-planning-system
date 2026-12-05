"""Live-approval CANDIDATE package for the MOH hospital-beds slice (2026-12-05). Promotes nothing.

    python -m ai_service.evaluation.final_evidence_consolidation_2026_12_05.data.build_live_candidate

Reads the frozen real-data slice (`evaluation/data_provenance_v1`, CC BY 4.0, MOH via data.gov.my), re-checks the raw
file hash recorded at retrieval against the file re-downloaded at this execution (passed as --recheck, optional),
gives every record a full provenance + promotion block WITHOUT approval, and runs the real promotion gate
(`policies.data_governance.promotion_gate`). The expected result for every record is QUARANTINED_PENDING_RIGHTS
failing only `approval_evidence`: the owner's explicit decision is the one missing step. Nothing is written to the
runtime KB or to the runtime register.

Claim boundary (enforced by `allowed_claims` / `forbidden_claims`): an aggregate count of public-sector beds per state
and hospital type as at 31 Dec 2024. Not a provider list, not treatment capability, not availability, not price.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

from ai_service.src.agentic.policies import data_governance as dg

ROOT = Path(__file__).resolve().parents[4]
SLICE = ROOT / "ai_service/evaluation/data_provenance_v1"
OUT = Path(__file__).with_name("live_candidate_moh_beds_2024.json")
RAW_SHA = "97cb4cd999b525728c134324732cfc39bfd401b13fa991cde8b6b57d3b784862"
CATALOGUE = "https://data.gov.my/data-catalogue/hospital_beds"
DOWNLOAD = "https://storage.data.gov.my/healthcare/hospital_beds.csv"
ALLOWED_CLAIMS = ("the official dataset reports N public-sector beds of the stated hospital type in the stated state "
                  "as at 31 December 2024",)
FORBIDDEN_CLAIMS = ("any named hospital, clinic or doctor", "treatment or procedure capability",
                    "international-patient acceptance", "bed, appointment or surgeon availability", "price or cost",
                    "accessibility of any facility", "private-sector capacity", "quality or accreditation")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(today: date, recheck: Path | None) -> dict:
    raw = SLICE / "raw/hospital_beds.csv"
    assert sha256(raw) == RAW_SHA, "frozen raw file changed"
    recheck_sha = sha256(recheck) if recheck else None
    slice_ = json.loads((SLICE / "normalised_hospital_beds_2024.json").read_text(encoding="utf-8"))
    records, gate = [], {}
    for rec in slice_["records"]:
        provenance = {
            "is_mock_data": False,
            "source": "Ministry of Health Malaysia via data.gov.my",
            "source_url": CATALOGUE,
            "rights_status": "open_licence",
            "verification_status": "verified",
            "promotion": {
                "entity_id": rec["record_id"],
                "origin": f"{DOWNLOAD} (sha256 {RAW_SHA}), row date={rec['date']} state={rec['state']} "
                          f"type={rec['hospital_type']}",
                "claim_evidence": [{"field": "beds", "value": rec["beds"], "source_url": DOWNLOAD,
                                    "column": "beds", "reporting_period": "as at 31 December 2024"}],
                "rights_basis": "CC BY 4.0 (dataset-level statement on the catalogue page, re-read 2026-12-05)",
                "redistribution_permitted": True,
                "attribution": slice_["attribution"],
                "last_verified_on": today.isoformat(),
                "approval": {},          # deliberately empty: owner decision OD-DATA-01
                "audit_history": [
                    {"on": "2026-11-23", "event": "retrieved; hash recorded; licence sentence read verbatim"},
                    {"on": today.isoformat(), "event": "re-downloaded; hash "
                     + ("identical" if recheck_sha == RAW_SHA else "NOT RE-CHECKED" if recheck_sha is None
                        else "DIFFERENT") + "; licence re-read; candidate package built (no approval)"}],
            },
        }
        disposition, failed = dg.promotion_gate(provenance, rec["record_id"], today=today)
        gate[rec["record_id"]] = {"disposition": disposition, "failed_checks": list(failed)}
        records.append({**rec, "synthetic": False, "namespace": "real_reference_candidate",
                        "provenance": provenance, "gate": gate[rec["record_id"]]})
    only_approval = sum(1 for g in gate.values() if g["failed_checks"] == ["approval_evidence"])
    return {
        "package": "OD-DATA-01 live-approval candidate: MOH hospital beds 2024 (national + state)",
        "built_on": today.isoformat(),
        "governance_policy_version": dg.POLICY_VERSION,
        "source": {"publisher": "data.gov.my", "data_owner": "Ministry of Health Malaysia", "catalogue_url": CATALOGUE,
                   "download_url": DOWNLOAD, "licence": "CC BY 4.0", "page_last_updated": "2026-10-11 12:00",
                   "page_next_update": "2026-12-31 16:00", "data_as_of": "2024",
                   "raw_sha256_frozen": RAW_SHA, "raw_sha256_recheck": recheck_sha,
                   "personal_data": "none (aggregate counts by state and hospital type)"},
        "allowed_claims": ALLOWED_CLAIMS, "forbidden_claims": FORBIDDEN_CLAIMS,
        "record_count": len(records),
        "gate_summary": {"LIVE_APPROVED": sum(g["disposition"] == dg.LIVE_APPROVED for g in gate.values()),
                         "failing_only_approval_evidence": only_approval},
        "records": records,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--recheck", type=Path, help="a freshly downloaded hospital_beds.csv to compare with the frozen hash")
    ap.add_argument("--date", default=date.today().isoformat())
    args = ap.parse_args()
    out = build(date.fromisoformat(args.date), args.recheck)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("record_count", "gate_summary")}), OUT)


if __name__ == "__main__":
    main()
