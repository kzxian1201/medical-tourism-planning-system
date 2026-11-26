# RAG v1.2 metric results (2026-11-21; deterministic, retrieval and evidence only)

| Run | Dataset | KB | HEAD | File |
|---|---|---|---|---|
| active-db-repo-code | `6ec9901f…` | `0784932f…` | `045948d` | `ai_service/evaluation/rag_v1_2/results/rag_v1_2_2026-11-21_active-db-repo-code.json` |
| staged-db-repo-code | `6ec9901f…` | `0acc8ef5…` | `045948d` | `…_staged-db-repo-code.json` |

Command: `python ai_service/evaluation/rag_v1_2/run_rag_eval_v1_2.py --db <db> --label <label> --out <new file>`.
Excluded duplicate: **R-C01** (same category and query as R-T01), removed from retrieval and evidence aggregates and kept for cost.

## v1.1 → v1.2 (numerator/denominator; unit)
| Metric | v1.1 active | v1.2 active | v1.1 staged | v1.2 staged | Change |
|---|---|---|---|---|---|
| precision@3 (strict) | 0.412 (15.667/38) | 0.412 (15.667/38) | same | same | none |
| recall@3 | 0.974 (37/38) | 0.974 (37/38) | same | same | none |
| recall@1 single-relevant | 0.968 (30/31) | same | same | same | none |
| hit-rate@3, R-precision, MRR, nDCG@3 | 0.974 (37/38) | same | same | same | none |
| abstention / clarification | 10/10, 4/4 | same | same | same | none |
| source validity | 49/49 records | **48/48 pairs; 22/22 unique records** | same | same | duplicate excluded; units |
| provenance completeness | 49/49 | **48/48 pairs; 22/22 records** | same | same | same |
| date validity | 49/49 | **48/48 pairs; 22/22 records** | same | same | same |
| evidence coverage | 16/27 "expected records" | **15/26 pairs; 11/19 unique records** | 27/27 | **26/26; 19/19** | RD-1 (ER-9) |
| date status match | 1/27 | **1/26 pairs; 1/19 records** | 27/27 | **26/26; 19/19** | RD-1 |
| cost range accuracy (v1 "cost behaviour") | 5/7 | 5/7 | 3/7 | 3/7 | renamed only |
| **cost conformance** (new) | — | **7/7** | — | **7/7** | RD-3 |
| unit match | 2/4 | **2/2 observed ranges**; not observed: R-C02, R-C03 | 0/4 | **0/0 (n/a)**; not observed: R-C01, R-C02, R-C03, R-X02 | RD-2 (ER-10) |
| unknown-value handling | 3/3 | 3/3 | 3/3 | 3/3 | none |

Cost conformance classes:
| KB | Range supported by USD evidence | Conservative unknown (USD evidence unused) | Unknown, only unlabelled `$` amounts | Unknown, no evidence | Violations |
|---|---|---|---|---|---|
| Active | 2 (R-C01, R-X02) | 0 | 2 (R-C02, R-C03) | 3 (R-X01, R-N01, R-N02) | **0** |
| Staged | 0 | **4** (R-C01, R-C02, R-C03, R-X02: numeric `_usd_min/_usd_max` fields that the repo code's `_SEED_FIELDS` does not read) | 0 | 3 | **0** |

Reading:
- **Active KB:** no invented price, currency or unit. Its two cost-range "failures" (R-C02, R-C03) are records with no USD field, where unknown is the correct conservative output.
- **Staged KB:** also conformant, but conservative. USD-labelled ranges exist and go unused until E-2 v2. This is a staged-unit compatibility finding, kept separate from active conformance, and it is not DATA-02 approval.
- **Unit match:** no unit mismatch was found in either KB.

recall@3 by difficulty (v1.2 annotations, both KBs):
- exact_name 1.0 (n=15); partial_name 1.0 (6); attribute_query 1.0 (2); abbreviation 1.0 (2);
- ambiguous 1.0 (4); multi_entity 1.0 (3); exact_identifier 1.0 (2);
- spelling_or_synonym_variant 0.75 (4): two of its three passes are incidental (ER-11).

## Limitations (unchanged from v1.1 unless stated)
- Retrieval-only; answer, faithfulness and clinical metrics are NOT RUN.
- 33-record curated corpus; developer labels, with owner review done (OD-B) but RD-4 deferred.
- Cost conformance checks consistency with record fields, not real-world price accuracy.
- Not re-run for reproducibility in this execution (memory); v1.1 reproduction was shown on 20 Nov, and v1.2 retrieval figures equal v1.1 exactly.
