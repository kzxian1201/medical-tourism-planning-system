"""Build the Phase 3 real-data provenance manifest and normalised slice (2026-11-23).

    python ai_service/evaluation/data_provenance_v1/build_provenance_v1.py

Raw source (unchanged copy): raw/hospital_beds.csv, retrieved from data.gov.my on
2026-11-23T02:23:29Z-02:23:31Z (UTC). The catalogue page holding the licence statement is kept
outside the repository; raw/licence_statement_excerpt.txt records its hash and the sentence. Licence stated on the page, verbatim:
"This data is made open under the Creative Commons Attribution 4.0 International License (CC BY 4.0)."

Normalisation: rows for 2024 at national ("Malaysia", district "All") and state level
(district "All Districts"); values copied as integers; nothing derived, estimated or filled in.
This is aggregate public-sector bed capacity. It names no hospital, provider, service, price
or availability and is never presented as such. It is NOT loaded into the runtime knowledge
base (the Active KB is unchanged). Writes normalised_hospital_beds_2024.json and
PROVENANCE_MANIFEST.json; refuses to overwrite.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
OUT = HERE / "normalised_hospital_beds_2024.json"
MANIFEST = HERE / "PROVENANCE_MANIFEST.json"
LICENCE_TEXT = ("This data is made open under the Creative Commons Attribution 4.0 International License "
                "(CC BY 4.0).")
PAGE_SHA256 = "834c970b3727eb7ac6d91412501cc8651c8216bbe5e50c7e2d3fb2256dcb09bf"
EXTERNAL_PAGE = Path(r"E:/Utar/Degree/Y3/FYP/FYP 2/v1.0-evidence-20261123/phase2/raw/hospital_beds_page.html")
ATTRIBUTION = ("Source: Ministry of Health Malaysia, 'Hospital Beds by State and Hospital Type', data.gov.my, "
               "licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Retrieved 2026-11-23. "
               "Changes: filtered to 2024 national and state rows; no values altered.")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build() -> tuple[dict, dict]:
    # The retrieved page itself is kept outside the repository (site content is not covered by the
    # dataset licence); its hash and the verbatim licence sentence are recorded in the excerpt file.
    excerpt = (RAW / "licence_statement_excerpt.txt").read_text(encoding="utf-8")
    assert LICENCE_TEXT in excerpt and PAGE_SHA256 in excerpt, "licence excerpt does not match the recorded page"
    if EXTERNAL_PAGE.exists():
        assert sha256(EXTERNAL_PAGE) == PAGE_SHA256 and LICENCE_TEXT in EXTERNAL_PAGE.read_text(encoding="utf-8")
    with open(RAW / "hospital_beds.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows and list(rows[0]) == ["date", "state", "district", "type", "beds"]
    keep = [r for r in rows if r["date"].startswith("2024")
            and ((r["state"] == "Malaysia" and r["district"] == "All") or r["district"] == "All Districts")]
    records = [{"record_id": f"moh-beds-2024-{r['state'].lower().replace(' ', '-').replace('.', '')}-{r['type']}",
                "date": r["date"], "state": r["state"], "level": "national" if r["state"] == "Malaysia" else "state",
                "hospital_type": r["type"], "beds": int(r["beds"]),
                "claim": f"{r['state']}: {int(r['beds'])} public-sector beds of type '{r['type']}' as at 31 December 2024 "
                         "(MOH, data.gov.my)"} for r in keep]
    ids = [x["record_id"] for x in records]
    assert len(ids) == len(set(ids))
    # internal consistency check: each 'all' equals the sum of the three types (recorded, not corrected)
    checks = {}
    for st in sorted({x["state"] for x in records}):
        part = {x["hospital_type"]: x["beds"] for x in records if x["state"] == st}
        checks[st] = part.get("all") == sum(v for k, v in part.items() if k != "all")
    normalised = {"dataset": "gowellmy-real-data-slice-moh-hospital-beds-2024", "version": "1.0.0",
                  "synthetic": False, "record_count": len(records), "attribution": ATTRIBUTION,
                  "use_restriction": ("aggregate capacity context only; not a provider list; not loaded into the "
                                      "runtime knowledge base"), "records": records}
    manifest = {
        "manifest_id": "gowellmy-data-provenance-v1", "created": "2026-11-23",
        "sources": [{
            "source_id": "SRC-MOH-BEDS",
            "data_owner": "Ministry of Health Malaysia (stated as data source on the page)",
            "publisher": "data.gov.my (Malaysian government open data portal)",
            "title": "Hospital Beds by State and Hospital Type",
            "catalogue_url": "https://data.gov.my/data-catalogue/hospital_beds",
            "download_url": "https://storage.data.gov.my/healthcare/hospital_beds.csv",
            "retrieved_utc": ["2026-11-23T02:23:29Z", "2026-11-23T02:23:31Z"],
            "retrieved_by": "Claude Code session (automated HTTP GET, public URL, no login)",
            "page_last_updated": "2026-10-11 12:00 (page metadata)", "page_next_update": "2026-12-31 16:00 (page metadata)",
            "data_as_of": "2024 (page metadata); beds counted at 31 December each year (page methodology)",
            "validity": "until superseded by the next update; the page states the next update date",
            "licence": "CC BY 4.0", "licence_statement_verbatim": LICENCE_TEXT,
            "licence_url": "https://creativecommons.org/licenses/by/4.0/",
            "attribution_required": ATTRIBUTION,
            "commercial_use": "permitted by CC BY 4.0 with attribution (licence terms; not a legal opinion)",
            "portal_terms": "data.gov.my terms page not found (HTTP 404 at /terms-of-use and /terms); only the dataset-level licence statement was read",
            "verification_status": "retrieval_verified",
            "verification_meaning": ("file hashes recorded and the licence sentence found verbatim in the retrieved page; "
                                     "the correctness of the counts is the publisher's and was not independently checked"),
            "raw_files": {"raw/hospital_beds.csv": sha256(RAW / "hospital_beds.csv"),
                          "retrieved page (outside the repository)": PAGE_SHA256},
            "raw_rows": len(rows),
            "limitations": ["aggregate only: no hospital names, locations, services, prices or availability",
                            "public sector only (MOH, non-MOH public, special medical institutions); private hospitals not covered",
                            "the catalogue page was read by automated fetch; the owner should confirm the licence on the live page"],
        }],
        "normalised": {"file": OUT.name, "records": len(records), "rule": "2024; national 'All' and state 'All Districts' rows",
                       "internal_sum_check": checks},
        "excluded_existing_data": "all seed and KB records (see DATA_GOVERNANCE_AND_PERMISSION_AUDIT.md); none qualifies as permissioned real data",
    }
    return normalised, manifest


def main() -> None:
    for p in (OUT, MANIFEST):
        if p.exists():
            raise SystemExit(f"{p} exists; never overwritten")
    normalised, manifest = build()
    OUT.write_text(json.dumps(normalised, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    manifest["normalised"]["sha256"] = sha256(OUT)
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(OUT, MANIFEST)


if __name__ == "__main__":
    main()
