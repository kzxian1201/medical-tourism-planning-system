# Business scenario feasibility comparison — GoWell MY v1.0

2026-11-23. Scenario A: Malaysian residents travelling **between Malaysian states** for healthcare. Scenario B: **international visitors** travelling into Malaysia for healthcare (OD-02). Outbound travel is out of scope (OD-03). Evidence: `DATA_GOVERNANCE_AND_PERMISSION_AUDIT.md` §3.

## 1. Method

Each dimension is scored 0–3: 0 none; 1 weak; 2 adequate; 3 strong. Weights reflect OD-05 (permission first). The executor states that the weights were set before any score was written and were not adjusted afterwards; no timestamped record of that order exists, so this is executor-stated and not independently verifiable.

| Dimension | Weight | 3 means |
|---|---|---|
| Explicit usage permission | 25 | Licence or written permission covering the intended use, read in a primary source |
| Source authority | 15 | Official government or regulator data owner |
| Claim-level evidence | 15 | The source supports the exact claims the product would show |
| Freshness | 10 | Dated within 12 months, with a stated update cycle |
| Verifiability | 10 | Public, stable URL; file hash reproducible |
| Data completeness | 10 | Covers the claims the scenario needs without gaps |
| User/business value | 10 | Directly answers the scenario's core planning question |
| Feasibility by 30 Nov | 5 | Implementable offline without new dependencies |

**Minimum evidence threshold (all must hold):** permission ≥ 2, authority ≥ 2, verifiability ≥ 2, and weighted score ≥ 50 %. A scenario that fails the threshold gets no real-data implementation.

## 2. Scores

| Dimension | A (inter-state) | Evidence | B (international) | Evidence |
|---|---|---|---|---|
| Permission | **3** | CC BY 4.0 statement on the S-1 page (verbatim) | **0** | IMI reuse terms not found (S-5); MHTC terms give no reuse grant (S-6) |
| Authority | 3 | MOH data on data.gov.my | 3 | IMI is the official source for entry rules |
| Claim-level evidence | 1 | Bed counts by state; no provider claims | 2 | IMI page lists entry conditions by nationality, per a search-engine summary (primary page not read; not snapshotted) |
| Freshness | 2 | Data as of 2024; updated 2026-10-11; next 2026-12-31 | 1 | No date established: only a search-engine summary was seen; the primary page was not read |
| Verifiability | 3 | Public CSV, hash `97cb4cd9…` | 1 | Live page only; no permitted snapshot |
| Completeness | 1 | Public sector only; no names, services or prices | 1 | No permissioned provider or service data |
| User value | 1 | Capacity context for choosing a state, not a provider | 3 | Entry rules are a core visitor question |
| Feasibility | 3 | Done offline (68-row slice) | 1 | Would ship without its core claims |
| **Weighted** | **73.3 %** | (75+45+15+20+30+10+10+15)/300 | **46.7 %** | (0+45+30+10+10+10+30+5)/300 |
| **Threshold** | **MET** | | **NOT MET** (permission 0, verifiability 1, < 50 %) | |

## 3. Executor assessment (pending owner review)

**Executor assessment: Scenario A meets the threshold, limited to aggregate context** (public-sector bed capacity by state, 2024). **This is not an owner decision; it is pending owner review (OD-12 / ND-4), and the owner may accept or override it.** It is not a provider directory and makes no recommendation. The S-1 dataset is relevant to both scenarios; the assessment favours A because B's essential evidence (entry rules, international patient services) has no established permission, so a B slice would lack its core claims.

**What A does not provide:** hospital names, specialties, prices, availability, waiting times, quality or accreditation. These stay unknown and are never filled from seed data.

**Primary demonstration remains T0 (synthetic scenario).** The real slice is shown only as a labelled context card in documentation (`REPRODUCIBLE_SETUP_AND_DEMO_GUIDE.md` §4). It is not loaded into the runtime knowledge base, which is unchanged.

## 4. Sensitivity (reported, not used to choose)

- Permission weight 15 instead of 25 (total 90): A 190/270 = 70.4 %, B 140/270 = 51.9 %. B still fails the permission and verifiability gates.
- Equal weights: A 70.8 %, B 50 %. Same outcome.
- B would qualify only with a primary reuse permission for entry-rule content (owner decision ND-4 / future work).
