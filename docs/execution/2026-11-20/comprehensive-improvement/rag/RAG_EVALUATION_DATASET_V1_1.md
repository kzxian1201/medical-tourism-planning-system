# RAG evaluation dataset v1.1

File: `ai_service/evaluation/rag_v1_1/rag_eval_dataset_v1_1.json`, sha256 `16f47027d048aaa8e045c6937dcf8418f6ce092f555ddacf6940f571cbb978d3`.
Corpus: curated/synthetic demonstration KB (33 records); no real patient data. All labels developer-authored;
`manual_review_status: pending` on every case (owner review not done).

## Composition (49 cases)
| Origin | Cases | Notes |
|---|---|---|
| `rag_eval_dataset_v1.json` (v1.0.0) | 30 | unchanged; annotated with `origin`, `difficulty`, `retrieval_aggregate` |
| `kb_lookup_cases.json` (17 Nov) | 19 | only cases whose (category, query) is not in v1; retrieval expectations only |

| Difficulty | Cases | Expected behaviour | Cases |
|---|---|---|---|
| exact_name | 23 | answer | 35 |
| negative_control (not in KB) | 10 | abstain | 10 |
| ambiguous | 4 | clarify | 4 |
| spelling_or_synonym_variant | 4 | | |
| multi_entity | 3 | | |
| partial_name | 2 | | |
| exact_identifier | 2 | | |
| abbreviation | 1 | | |

## Quality review
| Check | Finding | Action in v1.1 |
|---|---|---|
| Duplicate queries | R-T01 / R-C01 (treatment, "Knee Replacement") | R-C01 kept for cost evaluation, excluded from retrieval aggregates (`duplicate_of: R-T01`) |
| Duplicate expected documents | many cases share a target (e.g. `treatment_ortho_01`: R-T01, R-C01, V11-KB-09, V11-KB-27) | kept: they test different query forms; not double-counted as the same query |
| Ambiguous labels | ambiguous cases list acceptable sets (Gleneagles ×3) | behaviour = clarify when ≥ 2 acceptable; question wording not evaluated |
| Overly easy cases | 23/49 exact names; recall@3 = 1.0 on all of them | difficulty annotated; aggregates reported by difficulty |
| Negative controls | v1 had 4; now 10 | from `kb_lookup_cases.json` |
| Difficult cases | variants 4, abbreviation 1, partial 2 | first discriminating result: V11-KB-27 synonym miss |
| Cannot distinguish strategies | exact-name cases do not separate keyword from dense retrieval | v2 design below |

## Discriminative design for v2 (PROPOSED; needs owner review of labels)
Add, per category, owner-reviewed: synonym and clinical-term queries (arthroplasty, CABG variants),
misspellings, description queries ("hospital in Penang with cardiology"), cross-category confusers
(doctor name equal to a hospital word), and graded relevance (2 = exact entity, 1 = acceptable alternative)
so nDCG becomes meaningful. Do not add facts not in the corpus.
