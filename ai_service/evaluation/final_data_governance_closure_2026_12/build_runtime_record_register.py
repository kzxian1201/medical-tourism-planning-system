# ai_service/evaluation/final_data_governance_closure_2026_12/build_runtime_record_register.py
"""Build the record-level runtime disposition register (owner decision 2026-12-04).

Reads the runtime KB read-only (``mode=ro``) and the seed files, applies ``data_governance.exclusion_reason`` to every
record with its own stored provenance, and writes:
  * ``ai_service/src/agentic/policies/runtime_record_register.json`` - one entry per non-airport record, plus a
    category rule for the 6,632 airport rows (identical provenance; listed by count, not one by one);
  * ``results/disposition_matrix.json`` - totals by category and disposition.

Metadata only: no record content and no page excerpt is copied. Doctor entries are listed by id only (names are
personal data of unknown origin). Deterministic; no network; the KB and seed files are not modified.

Usage (repository root):  python -m ai_service.evaluation.final_data_governance_closure_2026_12.build_runtime_record_register
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from ai_service.src.agentic.policies import data_governance as dg

ROOT = Path(__file__).resolve().parents[3]
KB = ROOT / "ai_service" / "src" / "db" / "medical_knowledge.db"
DATA = ROOT / "ai_service" / "src" / "data"
REGISTER = dg.REGISTER_PATH
RESULTS = Path(__file__).resolve().parent / "results"
EFFECTIVE_DATE = "2026-12-04"
DECISION = ("Owner decision 2026-12-04 (final data-governance closure): record-level, fail-closed runtime "
            "eligibility across all runtime seed categories; exclusion = quarantine from runtime retrieval, not "
            "deletion. Recorded by the AI-assisted engineering session; owner-led, not an independent review.")
SEED_FILES = {"hospital": "hospitals.json", "doctor": "doctors.json", "treatment": "treatments.json",
              "accommodation": "accommodations.json", "visa": "visa_rules.json", "metadata": "country_metadata.json",
              "airport": "airports_offline_cache.json"}
# Existing classifications of the provider's own websites (rag_dataset_v3/SOURCE_REGISTRY.csv; INC-01).
SITE_CLASSIFICATION = {"kpj": "PROHIBITED (site terms forbid automated collection; INC-01)",
                       "gleneagles": "RESTRICTED (collection; rag_dataset_v3 SOURCE_REGISTRY)"}
PRIOR = {dg.PROHIBITED_SOURCE: "R-2 / INC-01: KPJ PROHIBITED, excluded since 2026-12-02 (preserved)",
         dg.PERSONAL_DATA_UNKNOWN_ORIGIN: "R-3: doctor category withheld since 2026-12-02 (preserved)",
         dg.RESTRICTED_RIGHTS_NOT_ESTABLISHED: "Owner-directed Gleneagles disposition 2026-12-04 (Phase B)",
         dg.RIGHTS_NOT_ESTABLISHED: "R-1 (provenance matrix 2026-12-02): real-named seed record, origin unrecorded"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> dict:
    with closing(sqlite3.connect(f"{KB.as_uri()}?mode=ro", uri=True)) as con:
        rows = con.execute("SELECT entity_id, category, name, full_json FROM knowledge_entities "
                           "ORDER BY category, entity_id").fetchall()
    seed_sha = {c: sha256(DATA / f) for c, f in SEED_FILES.items() if (DATA / f).exists()}
    records, airport = [], Counter()
    totals = defaultdict(Counter)
    for eid, category, name, full_json in rows:
        payload = json.loads(full_json) if full_json else {}
        prov = dg.provenance_of(payload) or {}
        reason = dg.exclusion_reason(category, eid, name, prov)
        disposition = dg.RUNTIME_STATUS[reason] if reason else "ACTIVE"
        totals[category][disposition] += 1
        if category == "airport":
            airport[(prov.get("source"), prov.get("source_url"), reason)] += 1
            continue
        words = set(dg._WORD.findall(str(name or "").casefold()))
        site = next((v for k, v in SITE_CLASSIFICATION.items() if k in words), "not classified")
        records.append({
            "entity_id": str(eid),
            "category": category,
            "name": None if category == "doctor" else str(name),
            "origin": f"project seed file ai_service/src/data/{SEED_FILES.get(category, '?')} via rag_setup.py",
            "seed_file_sha256": seed_sha.get(category),
            "stored_source": prov.get("source"),
            "stored_source_url": prov.get("source_url"),
            "original_publisher": "UNKNOWN (not recorded)",
            "provider_site_classification": site,
            "claim_status": "UNVERIFIED (0 fields evidenced; no claims block)",
            "rights_status": "RIGHTS_NOT_ESTABLISHED" if prov.get("rights_status") is None else prov["rights_status"],
            "is_mock_data": prov.get("is_mock_data"),
            "prior_decision": PRIOR.get(reason),
            "runtime_eligible": reason is None,
            "exclusion_reason": reason,
            "runtime_status": disposition,
            "effective_date": EFFECTIVE_DATE,
            "historical_record": "retained unchanged in the KB and seed file (quarantined from runtime retrieval)",
        })
    category_rules = [{"category": "airport", "records": n, "stored_source": src, "stored_source_url": url,
                       "dataset_origin": "jbrooksuk/JSON-Airports (GitHub) per city_to_iata_code_tool.py; "
                                         "repository licence not recorded (provenance matrix R-4)",
                       "runtime_eligible": reason is None, "exclusion_reason": reason,
                       "runtime_status": dg.RUNTIME_STATUS[reason] if reason else "ACTIVE",
                       "effective_date": EFFECTIVE_DATE,
                       "scope_note": "KB retrieval only. The separate IATA lookup tool reads its own downloaded "
                                     "cache, not the KB; that path is an open owner item (R-4)."}
                      for (src, url, reason), n in sorted(airport.items(), key=str)]
    register = {
        "register": "gowell-runtime-record-register",
        "version": "1.0",
        "effective_date": EFFECTIVE_DATE,
        "decision": DECISION,
        "policy": f"{dg.POLICY_NAME} {dg.POLICY_VERSION}",
        "kb_sha256": sha256(KB),
        "eligibility_rule": ("eligible only if synthetic (is_mock_data true) or rights_status in "
                             f"{sorted(dg.RIGHTS_CLEARED_STATUSES)} with an http(s) source_url and verification_status "
                             f"in {sorted(dg.CLAIM_EVIDENCE_STATUSES)}; excluded-provider names and ids always "
                             "excluded; doctor category always withheld"),
        "gleneagles_runtime_status": dg.GLENEAGLES_RUNTIME_STATUS,
        "records": records,
        "category_rules": category_rules,
    }
    REGISTER.write_text(json.dumps(register, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    RESULTS.mkdir(parents=True, exist_ok=True)
    matrix = {"kb_sha256": register["kb_sha256"], "total_records": len(rows),
              "by_category": {c: dict(v) for c, v in sorted(totals.items())},
              "active_records": sum(v.get("ACTIVE", 0) for v in totals.values())}
    (RESULTS / "disposition_matrix.json").write_text(json.dumps(matrix, indent=2) + "\n", encoding="utf-8")
    return matrix


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
