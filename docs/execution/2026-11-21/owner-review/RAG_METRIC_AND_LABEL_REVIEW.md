# RAG v1.1 metric and label review (49 cases)

Evidence: dataset `16f47027…`, results `64340a0d…` (active) / `1a8abe17…` (staged), staged-KB corpus read
read-only. Labels were **not changed**. "Owner?" = further owner approval needed to act.

## 1. Metric findings
| # | Finding | Evidence | Type | Recommendation | Owner? |
|---|---|---|---|---|---|
| M-1 | Strict P@3 = \|top3 ∩ rel\| / 3 and R@3 = \|top3 ∩ rel\| / \|rel\| are implemented as defined. Recomputed from stored rows: P@3 0.412 (15.667/38), R@3 0.974 (37/38), identical on both KBs | runner `precision_at_k`, `recall_at_k`; recomputation in this review | **Confirmed correct** (independently reproduced) | — | no |
| M-2 | Duplicate handling covers retrieval aggregates only. R-C01 (duplicate of R-T01) is still counted in evidence coverage and date match: 27 pairs incl. duplicate, 26 excl. Active coverage 16/27 → **15/26** excl.; staged 27/27 → 26/26 | stored rows; `retrieval_aggregate` used only for `agg` in the runner | **Confirmed defect** (reporting) | report evidence metrics excluding `retrieval_aggregate: false` cases, or state that duplicates are included | yes (runner change) |
| M-3 | Units mislabelled: "expected records" / "returned relevant records" are **case-record pairs**: 27 pairs cover only **19 unique records** (e.g. `treatment_ortho_01` in R-T01 and R-C01) | recomputation | **Confirmed defect** (labelling) | rename unit to "case-record pairs"; also report unique-record coverage | yes (runner/report) |
| M-4 | `unit_match` conflates "no seed range observed" with "wrong unit". Staged 0/4 occurs because repo code returns no range; all 4 staged `cost_unit` values equal the expected units in the data | runner: `unit_match = kind == seed_range and unit == expected`; staged data (`per knee`, `per procedure`, `per package`) | **Confirmed defect** (metric semantics); the 20 Nov DATA-02 note "unit_match 0/4" can be misread as unit incompatibility | denominator = cases where a range was observed; otherwise report "n/a (0 ranges observed)" | yes (runner) |
| M-5 | Cost expectations are corpus-specific. One expected seed range per case is applied to both KBs. The active KB's rhinoplasty has no `cost_unit`, and its cardiac cost is a bare `$` string with no USD field, so the active "unknown" follows the no-inference rule and is still scored as a failure (R-C02, R-C03) | active data read 20 Nov (`cost_estimate` strings) | **Needs owner decision** | define per-KB expectations, or label active cost results "conformance to staged truth" | yes |
| M-6 | Active and staged runs are equivalent in rules: same dataset hash, same code-file hashes, same case order | result files | **Confirmed** | — | no |
| M-7 | Staged improvements (coverage 27/27, date 27/27) measure conformance to seed-faithful expectations; they are **not** approval to activate DATA-02 | D-04 | **Confirmed** (boundary) | keep DATA-02 GATED | yes (separate) |
| M-8 | Date status match is defined consistently (status, plus date when specified). Active 1/27: the active KB's date fields differ from the seed; the cause was not re-inspected in this review | rows; earlier GAP-KB-1/DATA-02 reports | **Likely correct** (inspected) | — | no |
| M-9 | Incidental passes: V11-KB-28 "Sunway Medical Center" matches via the description text "medical center", and V11-KB-30 "Prince Court Hospital" via "hospitals" in the description, not via variant handling. R-A02 "Tan" also returns `doc_kl_01` via "Consultant" | corpus text | **Confirmed** (limitation) | do not cite these as variant robustness | no |
| M-10 | Hit-rate, R-precision, MRR and nDCG are all 37/38: the dataset still barely discriminates | summary | **Confirmed** (limitation) | RAG v2 (synonyms, graded relevance) | yes |
| M-11 | `expected_answer_constraints` are not evaluated by any metric (retrieval only) | runner | **Confirmed** (scope) | keep NOT RUN | no |

Of these, M-2, M-3 and M-4 are confirmed reporting/metric defects. The headline retrieval numbers (M-1) are unaffected.

## 2. Per-case review
How each case was checked:
- **Basis R:** the record exists, the all-words match agrees with the label, and the name/data semantics fit.
- **Basis P:** the expected status matches stored provenance (source URL → `recorded_unverified`, none → `unknown`; seed date → `recorded_unverified`) and is reproduced by the staged run.

"Active fail" = corpus-specific (M-5/M-7), not a label error.

| Case | Expected | Observed (A / S) | Verdict | Conf. | Issue / note | Correction proposed | Owner? |
|---|---|---|---|---|---|---|---|
| R-H01 | sel_01, recorded_unverified, date unknown | returned sel_01 both; coverage A✗ S✓ | CONFIRMED_CORRECT | high | R+P | — | no |
| R-H02 | pen_01, recorded_unverified | same pattern | CONFIRMED_CORRECT | high | R+P | — | no |
| R-H03 | mel_01 ("Mahkota") | same | CONFIRMED_CORRECT | high | difficulty is partial, not exact | difficulty → partial_name | yes |
| R-H04 | joh_02 ("KPJ Puteri") | same | CONFIRMED_CORRECT | high | same | difficulty → partial_name | yes |
| R-T01 | ortho_01, unknown | ✓ both; date A✗ | CONFIRMED_CORRECT | high | R+P | — | no |
| R-T02 | fertility_01 ("IVF") | ✓ | CONFIRMED_CORRECT | high | "IVF" is in the stored name | difficulty → abbreviation (in name) | yes |
| R-T03 | cardiac_01 ("heart bypass") | ✓ | CONFIRMED_CORRECT | high | partial | difficulty → partial_name | yes |
| R-T04 | checkup_01 ("health screening") | ✓ | CONFIRMED_CORRECT | high | partial | difficulty → partial_name | yes |
| R-D01 | doc_kl_01 | ✓ | CONFIRMED_CORRECT | high | answer constraint (unsourced ratings) not evaluated | — | no |
| R-D02 | doc_joh_03 ("fertility specialist") | ✓ | CONFIRMED_CORRECT | high | attribute query, not a name | difficulty → attribute_query | yes |
| R-D03 | doc_kl_01, doc_pen_02 | both returned | CONFIRMED_CORRECT | high | both are Cardiothoracic Surgery | difficulty → attribute_query | yes |
| R-C01 | ortho_01; USD 10,000-16,000 per knee | A range ✓; S unknown (repo code lacks E-2 v2) | CONFIRMED_CORRECT | high | duplicate query of R-T01; counted in evidence metrics (M-2) | — | no |
| R-C02 | plastic_01; USD 3,000-6,000 per procedure | A unknown; S unknown | NEEDS_OWNER_DECISION | medium | matches staged data; the active KB has no unit, so unknown there is rule-consistent (M-5) | per-KB expectation | yes |
| R-C03 | cardiac_01; USD 15,000-25,000 per procedure | A unknown; S unknown | NEEDS_OWNER_DECISION | medium | the active KB has only a `$` string, no USD field (M-5) | per-KB expectation | yes |
| R-P01 | kl_01, recorded_unverified | ✓; A✗ S✓ | CONFIRMED_CORRECT | high | R+P | — | no |
| R-P02 | indonesian visa, recorded_unverified, 2026-02-24 | S✓ | CONFIRMED_CORRECT | high | date equals stored `last_updated` | — | no |
| R-P03 | default visa, unknown; date recorded_unverified 2026-02-24 | A✓ S✓ | CONFIRMED_CORRECT | high | no source URL, but a seed date: both statuses consistent | — | no |
| R-M01 | doc_kl_02, date unknown | ✓ | CONFIRMED_CORRECT | high | — | — | no |
| R-M02 | kl_02, date unknown | ✓ | CONFIRMED_CORRECT | high | — | — | no |
| R-X01 | doc_joh_01; cost unknown | unknown both | CONFIRMED_CORRECT | high | doctor data has no fee field | — | no |
| R-X02 | checkup_01; USD 300-1,000 per package | A range ✓; S unknown | CONFIRMED_CORRECT | high | staged fail = missing E-2 v2 | — | no |
| R-Q01 | kl_01, kl_02 ("cardiology kuala lumpur") | both | CONFIRMED_CORRECT | high | both records' data contain both terms | — | no |
| R-Q02 | joh_01, joh_02 ("orthopaedics johor") | both | CONFIRMED_CORRECT | high | same | — | no |
| R-Q03 | doc_joh_01 only ("cardiology english malay") | doc_joh_01 | NEEDS_OWNER_DECISION | medium | doc_kl_01 and doc_pen_02 are cardiothoracic surgeons who speak English + Malay; relevance to "cardiology" is a domain decision | decide whether cardiothoracic surgeons count | yes |
| R-A01 | 3 Gleneagles branches, clarify | all 3 | CONFIRMED_CORRECT | high | — | — | no |
| R-A02 | doc_mel_01, doc_joh_02, clarify | both + doc_kl_01 (noise) | CONFIRMED_CORRECT | high | noise via "Consultant" substring (M-9) | — | no |
| R-N01 | abstain; cost unknown | nothing returned | CONFIRMED_CORRECT | high | Mayo Clinic not in corpus | — | no |
| R-N02 | abstain ("liver transplant") | nothing | CONFIRMED_CORRECT | high | — | — | no |
| R-N03 | abstain ("Gregory House") | nothing | CONFIRMED_CORRECT | high | — | — | no |
| R-N04 | abstain ("Bangkok Hospital") | nothing | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-01 | kl_01 (exact) | ✓ | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-04 | mel_01 (exact) | ✓ | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-05 | joh_02 (exact) | ✓ | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-06 | pen_02 (exact) | ✓ | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-08 | joh_01 ("Gleneagles Medini") | ✓ | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-09 | ortho_01 (exact) | ✓ | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-12 | cardiac_01 ("CABG") | ✓ | CONFIRMED_CORRECT | high | "(CABG)" is in the stored name, so it is a weak abbreviation test | note in difficulty | yes |
| V11-KB-19 | 3 Gleneagles, clarify | all 3 | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-20 | kl_01, sel_01, mel_01 ("Medical Centre"), clarify | all 3 | LIKELY_CORRECT | medium | the label = hospitals named "Medical Centre"; whether a generic query should trigger clarification is a product choice | — | yes (confirm) |
| V11-KB-21 | abstain (Mount Elizabeth) | nothing | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-22 | abstain (Bumrungrad) | nothing | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-23 | abstain (Pantai KL) | nothing | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-24 | abstain (Hip Replacement) | nothing | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-25 | abstain (Cataract) | nothing | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-26 | abstain (Dental Implants) | nothing | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-27 | ortho_01 ("Total Knee Arthroplasty") | nothing (miss) | CONFIRMED_CORRECT | high | standard clinical synonym; the system misses it | — | no |
| V11-KB-28 | sel_01 ("Sunway Medical Center") | ✓ | LIKELY_CORRECT | high (label) | passes only through description text (M-9) | difficulty note: incidental match | yes |
| V11-KB-29 | pen_02 ("Gleneagles Penang") | ✓ | CONFIRMED_CORRECT | high | — | — | no |
| V11-KB-30 | kl_01 ("Prince Court Hospital") | ✓ | LIKELY_CORRECT | high (label) | passes only through "hospitals" in the description (M-9) | same | yes |

## 3. Totals
| Verdict | Cases |
|---|---|
| CONFIRMED_CORRECT | 43 |
| LIKELY_CORRECT | 3 (V11-KB-20, 28, 30) |
| NEEDS_OWNER_DECISION | 3 (R-C02, R-C03, R-Q03) |
| INCORRECT_LABEL_PROPOSED (expected results) | 0 |
| INSUFFICIENT_EVIDENCE / NOT_REVIEWABLE | 0 |

Separately, 10 difficulty-annotation corrections are proposed:
- 7 label changes: R-H03, R-H04, R-T02, R-T03, R-T04, R-D02, R-D03.
- 3 notes: V11-KB-12, V11-KB-28, V11-KB-30.

They affect only the by-difficulty breakdown, never the expected results.

## 4. Proposed append-only errata (not applied)
- **ER-9:** evidence coverage and date match units are case-record pairs (27 pairs, 19 unique records), and the duplicate R-C01 is included; excluding it, active coverage is 15/26.
- **ER-10:** staged `unit_match` 0/4 reflects absent ranges under repo code, not unit incompatibility.
- **ER-11:** the "spelling_or_synonym_variant" recall of 0.75 includes two incidental passes; only V11-KB-29 and the KB-27 miss reflect variant handling.
