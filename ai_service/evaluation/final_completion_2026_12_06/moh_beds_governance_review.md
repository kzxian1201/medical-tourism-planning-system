# MOH Hospital Beds: governance-only review (2026-12-06)

**Decision: `PARTIALLY_VERIFIED` for review only. EXCLUDED from the Live KB.**

**Explicit exclusion statement:** this review did **not** import, stage or index the dataset. It is not in:
- the Live KB
- any production retrieval index
- any provider recommendation
- any verified provider record

A read-only check of `ai_service/src/db/medical_knowledge.db` (table `knowledge_entities`) found:
- 0 rows matching `moh-beds` or `hospital_beds`
- 0 rows in category `aggregate_statistics`

The 68-record restricted candidate built on 2026-12-05 stays `QUARANTINED_PENDING_RIGHTS`, with approval `{}`. No status was changed. No owner approval was created.

**Inputs:**
- Raw file `ai_service/evaluation/data_provenance_v1/raw/hospital_beds.csv`, sha256 `97cb4cd999b525728c134324732cfc39bfd401b13fa991cde8b6b57d3b784862`, 325,576 bytes, retrieved 2026-11-23.
- Its `PROVENANCE_MANIFEST.json`.
- Today's read of the public dataset page and developer documentation (NEWLY_EXECUTED).
- Today's local data-quality profile (NEWLY_EXECUTED).

| # | Item | Finding | Evidence status |
|---|---|---|---|
| 1 | Source identity | "Hospital Beds by State and Hospital Type", data.gov.my data catalogue id `hospital_beds` | VERIFIED (page read 2026-12-06) |
| 2 | Original publisher / owner | Data source: Ministry of Health Malaysia. Method: "tabulated from the operational hospital-level records maintained by the Health Informatics Centre (PIK)". Published on data.gov.my (Public Sector Open Data). | VERIFIED as stated on the page |
| 3 | Source URL | https://data.gov.my/data-catalogue/hospital_beds; files `https://storage.data.gov.my/healthcare/hospital_beds.csv` and `.parquet` | VERIFIED |
| 4 | Version | No version number. Page "Data as of 2024"; the file carries 2015–2024 | PARTIAL |
| 5 | Publication date | not stated | INSUFFICIENT_EVIDENCE |
| 6 | Update dates | last updated 11 Oct 2026 12:00; next update 31 Dec 2026 16:00 (page). Local copy retrieved 2026-11-23. | VERIFIED; **the local copy may be superseded after 31 Dec 2026** |
| 7 | Collection method | administrative tabulation by MOH PIK from hospital records; "active hospital beds as at 31 December each year" | VERIFIED as stated |
| 8 | Licence | dataset statement, read verbatim again today: "This data is made open under the Creative Commons Attribution 4.0 International License (CC BY 4.0)." | PARTIALLY_VERIFIED: dataset-level statement only |
| 9 | Attribution | CC BY 4.0 requires attribution; the wording in the provenance manifest is ready | VERIFIED (requirement) |
| 10 | Commercial reuse | CC BY 4.0 permits it, subject to attribution. **The portal terms remain unreadable:** `/terms-of-use`, `/disclaimer` and `/privacy-policy` all return HTTP 404 today, as on 2026-11-23. No legal review was done. | RIGHTS_UNCLEAR at portal level |
| 11 | Redistribution | same as 10 | RIGHTS_UNCLEAR at portal level |
| 12 | API / download conditions | open API rate limit "4 requests per minute" (developer.data.gov.my); CSV/Parquet direct download; no API terms of use found | PARTIAL |
| 13 | Completeness | 6,828 rows, 5 columns, **0 missing values** | VERIFIED (computed) |
| 14 | Schema quality | `date, state, district, type, beds`; `beds` all non-negative integers; `date` is a year label fixed to `YYYY-01-01` while the count is "as at 31 December" (a labelling convention to document) | VERIFIED (computed) |
| 15 | Duplicates | 0 duplicate keys (date, state, district, type); 0 identical rows | VERIFIED |
| 16 | Missing values / zeros | 0 missing; **3,690 zero values (54 %)**. In 2024, 360 zeros: 154 `special_medical_institution`, 153 `hospital_non_moh`, 27 `hospital_moh`, 26 `all`. Whether a zero means "no such facility in the district" or "not reported" is **not documented**. | INSUFFICIENT_EVIDENCE about meaning; zeros must not be read as "no capacity available" |
| 17 | Consistency | every `all` row equals the sum of its 3 type rows (1,707/1,707 groups); state "All Districts" rows sum exactly to the national total (2024: 52,048 = 41,209 MOH + 5,193 non-MOH government + 5,646 special institutions); national total rises every year from 45,087 (2015) to 52,048 (2024) | VERIFIED (computed) |
| 18 | Freshness | latest data year 2024; counts are a 31 December snapshot, now almost 2 years old | VERIFIED; **historical** |
| 19 | Geographic coverage | 16 states plus national; 156 district values in the file (155 in 2024) against "160 administrative districts" on the page | PARTIAL (difference not explained) |
| 20 | Provider identity | **none.** The data is aggregated to district, state and nation; no hospital is named | VERIFIED: **cannot identify any provider** |
| 21 | Capacity vs availability | "active hospital beds": installed capacity at a year-end. **Not occupancy, not availability, not appointments, not specialist capacity.** | VERIFIED |
| 22 | Sector coverage (new finding) | the page describes the data as "**public sector** hospital beds" (MOH, special institutions, non-MOH government hospitals such as army hospitals). **Private hospitals are not covered.** Private hospitals are the main providers for inbound medical tourism in Malaysia. | VERIFIED as stated |

## Permitted and prohibited uses

**Permitted, if approved separately (review only today):**
- Background context such as "Malaysia's public sector had 52,048 active beds at end-2024 (MOH, CC BY 4.0)", with attribution, date and the public-sector caveat.
- Evaluation corpora (already used as an open-licence RAG evaluation slice).

**Prohibited or unclear:**
- any statement about an individual hospital
- availability, waiting time or appointment slots
- specialist availability or treatment capability
- prices
- ranking or recommending providers
- inferring private-hospital capacity
- treating zeros as "none available"
- presenting 2024 figures as current

The existing runtime controls already enforce the main restriction:
- policy 2.2 aggregate contract
- purpose restriction with a default of `PROVIDER_EVIDENCE`
- the allowlist query gate
- these are covered by 116 tests in `test_moh_beds_restricted_readiness_20261205.py`, which run inside the full suite

## Decision per source

| Source | Decision |
|---|---|
| MOH Hospital Beds by State and Hospital Type (data.gov.my) | **PARTIALLY_VERIFIED**: identity, publisher, method and data quality verified; licence statement seen; portal terms and legal review missing |
| data.gov.my portal terms | **INSUFFICIENT_EVIDENCE** (404) |
| Suitability for GoWell MY's provider use case | **NOT SUITABLE**: aggregate, public sector only, historical |
| Overall | remains **EXCLUDED from the Live KB** pending a separate explicit approval |

## Future approval checklist (all required; none is satisfied by this review)
1. Owner (or legal adviser) confirms the reuse terms at portal level, or accepts the dataset-level CC BY 4.0 statement as sufficient, in writing.
2. Approved purpose is limited to `MACRO_STATISTICS` (explicit historical-statistics consumers only), never `PROVIDER_EVIDENCE`, which stays the default for every KB reader.
3. Attribution text and the "public sector only, as at 31 Dec 2024, not availability" caveat are shown wherever a figure appears.
4. A refresh duty after each publisher update (next 31 Dec 2026), with a re-run of the quality profile.
5. A documented meaning of zero values, or zeros are excluded from any user-facing figure.
6. Owner approval recorded through `promotion_gate` with `method == "owner_approval"`. Automated approvers are rejected by design.
7. Regression: the 116 restricted-readiness tests and the aggregate isolation tests pass after ingestion.

## Pass 3 re-verification (2026-12-06)

**Decision unchanged: `PARTIALLY_VERIFIED — REVIEW_ONLY — EXCLUDED_FROM_LIVE_KB`.**

| Check | Result |
|---|---|
| `medical_knowledge.db`: rows mentioning hospital beds / MOH beds | **0** |
| `aggregate_statistics` rows | **0** |
| Vector store | none exists, so nothing is embedded |
| Runtime references | only the governance restricted-URL list |
| CSV re-hash | sha256 `97cb4cd9…` unchanged; 6,828 rows, 0 missing values, 3,690 zeros; 2024 national total 52,048 (MOH 41,209 / non-MOH 5,193 / special 5,646) |
| Import, seed, index, embed, expose | none performed |
