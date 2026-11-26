# RAG metric definitions (v1.1)

Notation per case: `ret` = ordered ids returned by the KB tool (≤ 3); `rel` = expected relevant ids; K = 3.
Retrieval aggregates use cases with expected behaviour answer/clarify, a non-empty `rel`, and
`retrieval_aggregate = true` (duplicates excluded). Code: `ai_service/evaluation/rag_v1_1/run_rag_eval_v1_1.py`.

| Metric | Formula | Numerator / denominator | Unit | Limitation |
|---|---|---|---|---|
| precision@3 (strict) | \|ret[:3] ∩ rel\| / 3 | sum over cases / number of cases | cases | upper bound \|rel\|/3: 0.33 for single-relevant cases; low by construction on this dataset |
| result_set_precision@3 | \|ret[:3] ∩ rel\| / \|ret[:3]\|; undefined (excluded) when nothing returned | as above, cases with ≥ 1 result | cases | **v1's "precision@3"**; rewards returning few results |
| recall@k | \|ret[:k] ∩ rel\| / \|rel\| | mean over cases | cases | recall@1 capped at 1/\|rel\|, so reported for single-relevant cases only |
| hit_rate@k | 1 if ret[:k] ∩ rel ≠ ∅ | hits / cases | cases | ignores how many relevant were found |
| R-precision | \|ret[:R] ∩ rel\| / R, R = \|rel\| | mean over cases | cases | defined only with known \|rel\| (all cases here) |
| MRR | 1 / rank of first relevant, 0 if none | mean | cases | — |
| nDCG@3 (binary) | DCG over binary relevance / ideal DCG | mean | cases | **graded relevance not available**; binary only |
| abstention | 1 if nothing returned for a no-answer case | hits / no-answer cases | cases | — |
| clarification_signal | ≥ 2 acceptable records returned for an ambiguous case | hits / ambiguous cases | cases | signal only; the clarifying question itself is not evaluated |
| source_validity | returned record has `provenance.source` | records / returned records | returned records | presence, not truth of the source |
| provenance_completeness | `_verification_status` ∈ {verified, recorded_unverified, unknown, synthetic} ∧ `_date_status` present ∧ source present | records / returned records | returned records | — |
| date_validity | `_date_status` ∈ {recorded_unverified, unknown}; unknown ⇒ no date; recorded ⇒ ISO date | records / returned records | returned records | format and consistency, not currency |
| evidence_coverage | each record with an expected status is returned AND carries that status | records / expected records | expected records | = v1 provenance accuracy, plus "not returned" counts as a miss |
| date_status_match | returned relevant record's `_date_status` (and date, if specified) equals the expectation | records / returned relevant records | records | v1 date accuracy |
| cost_behaviour | observed cost kind (seed range / unknown / record price) and values equal the expectation | cases / cost cases | cases | v1 definition |
| cost_evidence_completeness | seed range has currency, low, high, unit; or kind is unknown | cases / cost cases | cases | — |
| unit_match | observed seed `cost_unit` equals the expected unit | cases / cost cases expecting a seed range | cases | no unit conversion is ever applied |
| unknown_value_handling | expected-unknown cost is observed unknown with **no number (never 0)** | cases / cost cases expecting unknown | cases | — |

Not available (not substituted): answer correctness, faithfulness, citation accuracy, groundedness of free
text, clinical correctness, graded nDCG, token use, cost. They need generated answers or graded labels.
