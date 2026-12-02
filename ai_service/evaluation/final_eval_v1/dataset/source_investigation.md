# Source investigation: IAED and alternative official sources (2026-12-01)

These are screening notes, not legal opinions. Every statement below is based on a page or file that was read on 2026-12-01. "Not stated" means the text was looked for and not found.

## 1. International Academies of Emergency Dispatch (IAED)

The owner's former team leader recommended IAED. The investigation separated six kinds of resource.

| # | Resource | What was found | Downloadable? | Licence / permission | Decision |
|---|---|---|---|---|---|
| 1 | Research publications: *Annals of Emergency Dispatch & Response* (AEDR), aedrjournal.org; publisher Priority Press for IAED | The current issue is offered as a PDF. Footer: "Copyright © 2026 Annals of Emergency Dispatch & Response. All rights reserved." | Issue PDFs only; no datasets | No Creative Commons or reuse licence found | REFERENCE_ONLY (methodology citation) |
| 2 | Public downloadable datasets | None found on iaedjournal.org, aedrjournal.org or the readable IAED pages | No | n/a | None exists to use |
| 3 | Aggregated benchmarking dashboards (dataportal.emergencydispatch.org) | "based on overall aggregated and de-identified data from all agencies participating in the Data Center", "publicly available to any person/agency for benchmarking purposes" | Not stated; viewing is not downloading | No licence or reuse terms stated | REFERENCE_ONLY; not fetched |
| 4 | Institution-contributed datasets (IAED Data Center) | Agencies share "a copy of their ProQA data" through the Fusion app | No | Data Protection Policy: "Access to data in the Data Center will be restricted to assigned IAED Data Analysts/Statisticians and, in some instances, with external research partners", under Data Processing Agreements; "All rights reserved" | EXCLUDED |
| 5 | Restricted dispatch records | The same Data Center records (case-level ProQA data; the policy refers to HIPAA and GDPR) | No | Restricted | EXCLUDED |
| 6 | Proprietary protocols and instruments (MPDS / ProQA) | ProQA® is a registered mark. emergencydispatch.org pages, including the terms pages, returned a 47-character stub | No | No open licence found | EXCLUDED; not accessed |

**Conclusion.** IAED provides no dataset that GoWell MY may download, redistribute, ingest into RAG, or use to build derivative evaluation data. Its domain is emergency dispatch, which is different from medical travel planning. It is not forced into the corpus.

IAED is still useful as a methodology reference: longitudinal, de-identified, aggregated benchmarking with access control and Data Processing Agreements. This shows how operational health data should be governed. It is the opposite of treating "publicly visible" as "reusable".

**Evidence.** The policy PDF is kept outside the repository: `final-eval-evidence-20261201/raw/iaed/Academy-Data-Center-Data-Protection-Policy.pdf`, sha256 `c70e7f24…26bb1`, with its extracted text. The page readings were taken on 2026-12-01.

## 2. Official Malaysian and intergovernmental sources used

| Source | Licence evidence | Use |
|---|---|---|
| data.gov.my, Hospital Beds by State and Hospital Type (MOH) | The catalogue page says, verbatim: "This data is made open under the Creative Commons Attribution 4.0 International License (CC BY 4.0)". The raw file hash is the same as the 23 Nov provenance slice (`97cb4cd9…`) | Corpus |
| data.gov.my, Healthcare Staff by State and Staff Type (MOH) | Same verbatim statement on the catalogue page | Corpus |
| data.gov.my, Monthly Arrivals by State of Entry, Nationality & Sex (Imigresen) | Same verbatim statement | Corpus (aggregated) |
| data.gov.my, Daily Public Transport Ridership (Prasarana / MOT) | Same verbatim statement | Corpus (aggregated) |
| data.gov.my catalogue metadata (github.com/data-gov-my/datagovmy-meta) | The repository licence is MIT. The texts describe the CC BY datasets | Description, methodology and caveat documents |
| World Bank WDI, Malaysia: SH.MED.BEDS.ZS, SH.MED.PHYS.ZS, SH.MED.NUMW.P3, SH.XPD.CHEX.GD.ZS | Series metadata `License_Type: CC BY-4.0` | Corpus; source of the conflicting-figures cases |
| English Wikipedia, 11 articles at pinned revisions | Page footer: "Creative Commons Attribution-ShareAlike 4.0 License" | Corpus, status PARTIAL (community-edited; not official) |

## 3. Coverage gaps the sources could not fill

- **No openly licensed official patient-guidance or healthcare-travel guidance.** The MHTC and MOH website content has no verified reuse licence. The healthcare-travel questions therefore rely on community-edited Wikipedia text and are labelled as such.
- **No official accessibility information** (airport or hospital). The Accessibility dimension of RAG therefore has no evaluation questions.
- **No facility-level official data.** The MOH open data is aggregated by state and district. The dataset does not support inferences about any individual hospital: current bed availability, which treatments it offers, whether it accepts international patients, or its prices. The unanswerable questions test exactly these inferences.
- **Private hospitals** are not covered by the MOH bed or staff data.
