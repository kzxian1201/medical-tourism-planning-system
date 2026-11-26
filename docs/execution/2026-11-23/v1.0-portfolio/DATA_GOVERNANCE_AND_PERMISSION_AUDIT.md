# Data governance and permission audit — GoWell MY v1.0

2026-11-23. Read-only for every existing dataset (Active KB `0784932f…`, staged DATA-02 `0acc8ef5…`, seed JSON, `frontend/public`). One new real-data source was retrieved (§3). Three dimensions are kept separate throughout: **data quality**, **source reliability** and **usage permission**. Missing permission evidence is recorded as **NOT ESTABLISHED**, never as permitted or prohibited. This is not a legal opinion.

Executor-prepared; not independently reviewed.

## 1. Existing data (from the read-only feasibility audit of 23 Nov, re-verified hashes today)

| Category | Records | Original source identifiable (Active / Staged) | Retrieval date | Validity date | Verified | Permission documented |
|---|---|---|---|---|---|---|
| Hospitals | 8 | 1 / 8 (provider websites, homepage-level for 3) | 0 | 0 | 0 | **0** |
| Doctors | 7 | 0 / 0 | 0 | 0 | 0 | **0** (provenance unconfirmed, OD-14) |
| Treatments | 5 | 0 / 0 | 0 | 0 | 0 | **0** |
| Visa rules | 5 | 3 / 4 (government portal homepages) | 0 | 0 (1 free-text) | 0 | **0** |
| Accommodation | 8 | 0 / 0 (booking links only) | 0 | 0 | 0 | **0** |
| Local transport (JSON only) | 8 | 0 | 0 | 0 | 0 | **0** |
| Airports | 6,632 | 0 per record (code names a GitHub origin) | 0 | 0 | 0 | **0** |
| Metadata | 2 | 0 | 0 | 0 | 0 | **0** |
| `frontend/public` (Oct 2025 seeds) | 23 | 0 | 0 | 0 | 0 | **0** |
| Synthetic demo options | 9 | project-authored | fixed timestamp | n/a | `synthetic` | author's own (confirm authorship) |

Quality findings carried forward (detail in the 23 Nov audit): 44 unsourced prices; registrar-written dates on 28 Active records; 3 visa rules reversed between versions; accreditation lists changed for 5 hospitals; airport cache has no `city` field (0/6,726 rows), so the city lookup cannot match it; 24 stock-image references with unrecorded terms.

**Restricted from real-evidence use until verified (as instructed):** the 7 doctors, all 44 prices, recovery durations, accreditation/rating/proximity claims, the 8 transport records, the visa `default` record, stock images, and `frontend/public` data.

## 2. Classification of existing data

| Class | Records |
|---|---|
| Official source, recorded but unverified | 12 (Staged: 8 hospital sites, 4 government portals) |
| Authorised partner | **0** |
| Public, permission not established | 6,632 airports (dataset-level origin in code only) |
| Unknown provenance | 7 doctors, 5 treatments, 8 accommodations, 8 transport, 1 visa `default`, 2 metadata, 23 public records |
| Project-authored synthetic | 9 demo options; 52-record RAG corpus v2 (new, §4) |

Document evidence: `LICENSE` is MIT © 2024 "Shaheen Nabi" (software only, names a third party); the FYP2 report (Limitations) states data "that is not publicly available or cannot be used directly" was used (OD-13, unresolved); the UTAR-IR permission form grants UTAR repository rights only.

## 3. New sources investigated (2026-11-23)

Searches and fetches touched only public pages; no account, form, login, contact or terms acceptance. Search-engine summaries were treated as leads; only primary pages count as evidence.

| # | Candidate | Owner | Exact URL | Claim it could support | Licence / permission found | Result |
|---|---|---|---|---|---|---|
| S-1 | Hospital Beds by State and Hospital Type | Ministry of Health Malaysia (data source stated on page); published on data.gov.my | https://data.gov.my/data-catalogue/hospital_beds ; CSV https://storage.data.gov.my/healthcare/hospital_beds.csv | Public-sector bed counts by state, district and hospital type, 2015–2024 | **Verbatim on the page:** "This data is made open under the Creative Commons Attribution 4.0 International License (CC BY 4.0)." | **QUALIFIES** (aggregate context only) |
| S-2 | data.gov.my portal-wide terms | data.gov.my | /terms-of-use and /terms | Portal-wide conditions | HTTP 404 on both; not read | NOT ESTABLISHED (the dataset statement in S-1 was relied on, not a portal licence) |
| S-3 | Government Open Data Terms of Use 1.0 (copies on agency sites) | Various agencies | dosm.gov.my PDF copy: DNS failure on the v1 host | Attribution-based reuse of government open data | Only secondary search summaries; primary text not read | NOT ESTABLISHED |
| S-4 | MOH open data catalogue (KKMNOW) | MOH | https://data.moh.gov.my/data-catalogue | Facility lists | No facility/hospital-by-name dataset listed; no licence statement on the catalogue page | No qualifying record |
| S-5 | Visa requirement by country | Immigration Department of Malaysia | https://www.imi.gov.my/index.php/en/main-services/visa/visa-requirement-by-country/ | Entry rules for international visitors | Reuse terms not found; not fetched in full | **NOT ESTABLISHED** — not used |
| S-6 | MHTC hospital finder | Malaysia Healthcare Travel Council | https://malaysiahealthcare.org/find-hospital | Member hospital names | Terms of use page exists (search summary: last updated 20 Jan 2026); no reuse grant found | **NOT ESTABLISHED** — not used |
| S-7 | Archived accredited-MOH-hospitals list (2017 data) | MOH via archive.data.gov.my | archive.data.gov.my (search result only) | Hospital names and accreditation | Not fetched; data 2017, last updated 2018 | Stale and unread — not used |

### S-1 record (full provenance in `ai_service/evaluation/data_provenance_v1/PROVENANCE_MANIFEST.json`)

| Field | Value |
|---|---|
| Data owner | Ministry of Health Malaysia (as stated on the page); publisher data.gov.my |
| Retrieved | 2026-11-23T02:23:29Z–02:23:31Z (UTC), automated GET of public URLs |
| Page metadata | data as of 2024; last updated 2026-10-11 12:00; next update 2026-12-31 16:00 |
| Validity | until superseded at the next stated update |
| Licence | CC BY 4.0 (verbatim statement above), link https://creativecommons.org/licenses/by/4.0/ |
| Attribution | "Source: Ministry of Health Malaysia, 'Hospital Beds by State and Hospital Type', data.gov.my, licensed CC BY 4.0 … Changes: filtered to 2024 national and state rows; no values altered." |
| Commercial use | permitted by the CC BY 4.0 terms with attribution (licence text; not a legal opinion) |
| Hashes | raw CSV `97cb4cd9…b3784862` (6,828 rows); retrieved page `834c970b…cb09bf` (kept outside the repository: site content is not covered by the dataset licence) |
| Verification status | `retrieval_verified`: hash recorded and licence sentence found verbatim. The counts themselves are the publisher's and were **not** independently verified |
| Internal consistency | for all 17 national/state groups, `all` equals the sum of the three types (checked, not corrected) |
| Limitations | aggregate only (no hospital names, services, prices or availability); public sector only; licence read via automated fetch — owner should view the live page once |

## 4. Synthetic data created in this programme

`ai_service/evaluation/rag_method_v2/corpus_v2.json` (52 records) and `queries_v2.json` (98 cases): author-written, every record named "(synthetic)", `is_mock_data: true`, `verification_status: synthetic`, no prices/ratings/doctors/durations (enforced by `test_rag_method_eval_v2.py`). Real place names are locations only.

## 5. Outcome

- **Usable real data:** one aggregate CC BY 4.0 slice (68 rows). Nothing provider-level qualifies.
- **Seed and KB data:** unchanged and not upgraded; remain demo/test material with permission NOT ESTABLISHED.
- **DATA-02:** not activated. **Active KB:** unchanged (hash re-checked).
