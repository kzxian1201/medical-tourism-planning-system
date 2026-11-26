# Real-data slice v1 (Phase 3, 2026-11-23)

`raw/hospital_beds.csv` is an unmodified copy of "Hospital Beds by State and Hospital Type", **Source: Ministry of Health Malaysia, via data.gov.my**, licensed under **Creative Commons Attribution 4.0 International (CC BY 4.0)**, https://creativecommons.org/licenses/by/4.0/. Catalogue page: https://data.gov.my/data-catalogue/hospital_beds. Retrieved 2026-11-23 (UTC).

`normalised_hospital_beds_2024.json` is derived from it. Changes: filtered to 2024 national and state rows; no values altered. `build_provenance_v1.py` rebuilds it deterministically and refuses to overwrite.

Use restriction (project decision, not a licence term): aggregate public-sector capacity context only. Not a provider list, not loaded into the runtime knowledge base, never presented as hospital, service, price or availability information. This README is not a legal opinion; see `PROVENANCE_MANIFEST.json` for the full record.
