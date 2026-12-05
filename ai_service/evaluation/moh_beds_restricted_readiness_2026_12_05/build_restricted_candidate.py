"""MOH Hospital Beds 2024: restricted-promotion READINESS package (2026-12-05). Promotes nothing; approves nothing.

    python -m ai_service.evaluation.moh_beds_restricted_readiness_2026_12_05.build_restricted_candidate

Input: the OD-DATA-01 candidate package built earlier on 2026-12-05
(`final_evidence_consolidation_2026_12_05/data/live_candidate_moh_beds_2024.json`). It is read, never rewritten: its
file hash is checked against SOURCE_PACKAGE_SHA256 so that historical evidence stays exactly as recorded.

For each of the 68 records this adds the aggregate data contract (`provenance.data_contract`, policy 2.2) and re-runs
the real promotion gate. Record ids, bed counts (including source-reported zeros), source references, the raw-file
hash, attribution and audit history are copied unchanged. `provenance.promotion.approval` stays EMPTY: the owner's
decision (OD-DATA-01) is the one missing step. Expected gate result: every record QUARANTINED_PENDING_RIGHTS failing
only `approval_evidence`.

Nothing is written to the runtime KB or the runtime register. `kb_payload` shows the shape an approved record would
take in the KB (category `aggregate_statistics`); only tests use it, against temporary databases.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any, Dict

from ai_service.src.agentic.policies import data_governance as dg

ROOT = Path(__file__).resolve().parents[3]
SOURCE_PACKAGE = ROOT / "ai_service/evaluation/final_evidence_consolidation_2026_12_05/data/live_candidate_moh_beds_2024.json"
SOURCE_PACKAGE_SHA256 = "7026fd0cd9c768b4ac4f93977769c19e75d74365dba850784da214dd61fbe498"
RAW_SHA256 = "97cb4cd999b525728c134324732cfc39bfd401b13fa991cde8b6b57d3b784862"
OUT = Path(__file__).with_name("restricted_candidate_moh_beds_2024.json")
RECORD_COUNT = 68
DATA_AS_OF = "2024"
REPORTING_BASIS = "as_at_2024-12-31"
FORBIDDEN_USES = tuple(sorted(dg.REQUIRED_FORBIDDEN_USES | {
    "international_patient_acceptance", "facility_accessibility", "private_sector_capacity",
    "quality_or_accreditation"}))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_source() -> Dict[str, Any]:
    assert sha256(SOURCE_PACKAGE) == SOURCE_PACKAGE_SHA256, "the 2026-12-05 candidate package changed"
    return json.loads(SOURCE_PACKAGE.read_text(encoding="utf-8"))


def data_contract(source: Dict[str, Any], record: Dict[str, Any]) -> Dict[str, Any]:
    """The contract, from the package's own recorded metadata only (nothing inferred about any provider)."""
    return {
        "record_kind": dg.AGGREGATE_RECORD_KIND,
        "granularity": "aggregate_jurisdiction",
        "jurisdiction_level": record["level"],             # national | state, as recorded
        "is_provider_level": False,
        "data_as_of": source["source"]["data_as_of"],
        "reporting_basis": REPORTING_BASIS,                 # the source row is dated 2024-01-01; basis is year-end
        "source_row_date": record["date"],
        "licence": source["source"]["licence"],
        "source_url": source["source"]["download_url"],
        "catalogue_url": source["source"]["catalogue_url"],
        "attribution": record["provenance"]["promotion"]["attribution"],
        "raw_sha256": source["source"]["raw_sha256_frozen"],
        "allowed_claims": list(source["allowed_claims"]),
        "forbidden_claims": list(source["forbidden_claims"]),
        "forbidden_uses": list(FORBIDDEN_USES),
    }


def build(today: date) -> Dict[str, Any]:
    source = load_source()
    assert source["source"]["raw_sha256_frozen"] == RAW_SHA256 == source["source"]["raw_sha256_recheck"]
    assert source["source"]["data_as_of"] == DATA_AS_OF and len(source["records"]) == RECORD_COUNT
    records, gate = [], {}
    for original in source["records"]:
        rec = copy.deepcopy(original)
        rec.pop("gate", None)                                # recomputed below under policy 2.2
        prov = rec["provenance"]
        assert prov["promotion"]["approval"] == {}, "the source package must carry no approval"
        prov[dg.DATA_CONTRACT_KEY] = data_contract(source, rec)
        prov["promotion"]["audit_history"] = list(prov["promotion"]["audit_history"]) + [
            {"on": today.isoformat(), "event": "aggregate data contract added (policy 2.2); values unchanged; "
                                               "no approval"}]
        disposition, failed = dg.promotion_gate(prov, rec["record_id"], today=today)
        gate[rec["record_id"]] = {"disposition": disposition, "failed_checks": list(failed),
                                  "contract_violations": list(dg.aggregate_contract_violations(
                                      prov[dg.DATA_CONTRACT_KEY]))}
        rec["gate"] = gate[rec["record_id"]]
        records.append(rec)
    only_approval = sum(1 for g in gate.values() if g["failed_checks"] == ["approval_evidence"])
    return {
        "package": "OD-DATA-01 restricted-promotion readiness: MOH hospital beds 2024 (aggregate, national + state)",
        "built_on": today.isoformat(),
        "governance_policy_version": dg.POLICY_VERSION,
        "derived_from": {"path": str(SOURCE_PACKAGE.relative_to(ROOT)).replace("\\", "/"),
                         "sha256": SOURCE_PACKAGE_SHA256, "built_on": source["built_on"]},
        "source": source["source"],
        "allowed_claims": source["allowed_claims"],
        "forbidden_claims": source["forbidden_claims"],
        "runtime_restriction": {"category": dg.AGGREGATE_CATEGORY, "default_purpose": dg.PROVIDER_EVIDENCE,
                                "permitted_purpose": dg.MACRO_STATISTICS,
                                "provider_evidence": "never (removed by data_governance.use_restriction_reason)"},
        "record_count": len(records),
        "gate_summary": {"LIVE_APPROVED": sum(g["disposition"] == dg.LIVE_APPROVED for g in gate.values()),
                         "failing_only_approval_evidence": only_approval,
                         "contract_violations": sum(bool(g["contract_violations"]) for g in gate.values())},
        "approval": "NONE - owner decision OD-DATA-01 required; this package contains no approval evidence",
        "records": records,
    }


def kb_payload(record: Dict[str, Any]) -> Dict[str, Any]:
    """The KB row an approved record would become. TEST USE ONLY against temporary databases; never written here."""
    contract = record["provenance"][dg.DATA_CONTRACT_KEY]
    return {"entity_id": record["record_id"], "category": dg.AGGREGATE_CATEGORY,
            "name": f"{record['state']} public-sector hospital beds {contract['data_as_of']} ({record['hospital_type']})",
            "data": {"state": record["state"], "level": record["level"], "hospital_type": record["hospital_type"],
                     "beds": record["beds"], "data_as_of": contract["data_as_of"],
                     "reporting_basis": contract["reporting_basis"]},
            "provenance": record["provenance"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=date.today().isoformat())
    out = build(date.fromisoformat(ap.parse_args().date))
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("record_count", "gate_summary")}), OUT)


if __name__ == "__main__":
    main()
