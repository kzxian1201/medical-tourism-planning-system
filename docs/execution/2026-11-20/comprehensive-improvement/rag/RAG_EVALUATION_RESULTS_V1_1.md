# RAG evaluation results v1.1 (2026-11-20)

Class: **MEASURED** (deterministic, retrieval and evidence only). Answer correctness, faithfulness, citation accuracy and clinical correctness: **NOT RUN**.

| Run | Dataset sha256 | KB sha256 | Git HEAD | Result file |
|---|---|---|---|---|
| active-db-repo-code | `16f47027d048aaa8…` | `0784932f63534f09…` | `045948d` | `ai_service/evaluation/rag_v1_1/results/rag_v1_1_2026-11-20_active-db-repo-code.json` |
| staged-db-repo-code | `16f47027d048aaa8…` | `0acc8ef5f80833c7…` | `045948d` | `ai_service/evaluation/rag_v1_1/results/rag_v1_1_2026-11-20_staged-db-repo-code.json` |

Code hashes recorded per run (`code_revision.files`): KB tool, budget tool, v1 runner, v1.1 runner.

Commands:
```
python ai_service/evaluation/rag_v1_1/build_dataset_v1_1.py
python ai_service/evaluation/rag_v1_1/run_rag_eval_v1_1.py --db ai_service/src/db/medical_knowledge.db --label active-db-repo-code --out <new file>
python ai_service/evaluation/rag_v1_1/run_rag_eval_v1_1.py --db ../../kb-staging/deterministic-20261118/medical_knowledge.deterministic.db --label staged-db-repo-code --out <new file>
```

## Aggregates (numerator / denominator, unit)
| Metric | Active KB | Staged KB | Unit |
|---|---|---|---|
| precision@3 | 0.412 (15.667/38) | 0.412 (15.667/38) | cases |
| result_set_precision@3 | 0.991 (36.667/37) | 0.991 (36.667/37) | cases |
| recall@1_single_relevant | 0.968 (30.0/31) | 0.968 (30.0/31) | cases |
| recall@3 | 0.974 (37.0/38) | 0.974 (37.0/38) | cases |
| hit_rate@1 | 0.974 (37/38) | 0.974 (37/38) | cases |
| hit_rate@3 | 0.974 (37/38) | 0.974 (37/38) | cases |
| r_precision | 0.974 (37.0/38) | 0.974 (37.0/38) | cases |
| mrr | 0.974 (37.0/38) | 0.974 (37.0/38) | cases |
| ndcg@3_binary | 0.974 (37.0/38) | 0.974 (37.0/38) | cases |
| abstention | 1.0 (10/10) | 1.0 (10/10) | cases |
| clarification_signal | 1.0 (4/4) | 1.0 (4/4) | cases |
| source_validity | 1.0 (49/49) | 1.0 (49/49) | returned records |
| provenance_completeness | 1.0 (49/49) | 1.0 (49/49) | returned records |
| date_validity | 1.0 (49/49) | 1.0 (49/49) | returned records |
| evidence_coverage | 0.593 (16/27) | 1.0 (27/27) | expected records |
| date_status_match | 0.037 (1/27) | 1.0 (27/27) | returned relevant records |
| cost_behaviour | 0.714 (5/7) | 0.429 (3/7) | cases |
| cost_evidence_completeness | 1.0 (7/7) | 1.0 (7/7) | cases |
| unit_match | 0.5 (2/4) | 0.0 (0/4) | cases |
| unknown_value_handling | 1.0 (3/3) | 1.0 (3/3) | cases |
| v1_subset_recall@3 | 1.0 (25.0/25) | 1.0 (25.0/25) | cases |
| latency_ms_median (local, incl. tool overhead) | 12.17 | 10.17 | ms per case |

recall@3 by difficulty (both KBs identical): abbreviation 1.0 (n=1), ambiguous 1.0 (n=4), exact_identifier 1.0 (n=2), exact_name 1.0 (n=22), multi_entity 1.0 (n=3), partial_name 1.0 (n=2), spelling_or_synonym_variant 0.75 (n=4)

Excluded from retrieval aggregates (duplicate): ['R-C01'].

## Baseline comparison with v1 (same definitions reproduce v1 exactly)
| Figure | v1 reported | v1.1 recomputed | Note |
|---|---|---|---|
| provenance (v1) = evidence_coverage | active 16/27, staged 27/27 | active 16/27, staged 27/27 | identical |
| date status | active 1/27, staged 27/27 | active 1/27, staged 27/27 | identical |
| cost behaviour | active 5/7, staged 3/7 (repo code) | 5/7, 3/7 | identical; staged 7/7 only with the E-2 v2 proposal (scratch clone, not repo) |
| recall@3 on v1 cases | 1.0 (26 cases) | 1.0 (25 cases; R-C01 duplicate excluded) | — |
| precision@3 | 0.987 (mislabelled) | strict 0.412 (49-case set) | ER-1 |

## Per-case results
| Case | Origin | Difficulty | Expected | Returned (active) | R@3 | Strict P@3 | Evidence coverage A / S | Cost ok A / S | Status A / S |
|---|---|---|---|---|---|---|---|---|---|
| R-H01 | rag_eval_dataset_v1 | exact_name | hosp_my_sel_01 | hosp_my_sel_01 | 1.0 | 0.333 | 0/1 / 1/1 | — / — | FAIL / pass |
| R-H02 | rag_eval_dataset_v1 | exact_name | hosp_my_pen_01 | hosp_my_pen_01 | 1.0 | 0.333 | 0/1 / 1/1 | — / — | FAIL / pass |
| R-H03 | rag_eval_dataset_v1 | exact_name | hosp_my_mel_01 | hosp_my_mel_01 | 1.0 | 0.333 | 0/1 / 1/1 | — / — | FAIL / pass |
| R-H04 | rag_eval_dataset_v1 | exact_name | hosp_my_joh_02 | hosp_my_joh_02 | 1.0 | 0.333 | 0/1 / 1/1 | — / — | FAIL / pass |
| R-T01 | rag_eval_dataset_v1 | exact_name | treatment_ortho_01 | treatment_ortho_01 | 1.0 | 0.333 | 1/1 / 1/1 | — / — | FAIL / pass |
| R-T02 | rag_eval_dataset_v1 | exact_name | treatment_fertility_01 | treatment_fertility_01 | 1.0 | 0.333 | 1/1 / 1/1 | — / — | FAIL / pass |
| R-T03 | rag_eval_dataset_v1 | exact_name | treatment_cardiac_01 | treatment_cardiac_01 | 1.0 | 0.333 | 1/1 / 1/1 | — / — | FAIL / pass |
| R-T04 | rag_eval_dataset_v1 | exact_name | treatment_checkup_01 | treatment_checkup_01 | 1.0 | 0.333 | 1/1 / 1/1 | — / — | FAIL / pass |
| R-D01 | rag_eval_dataset_v1 | exact_name | doc_kl_01 | doc_kl_01 | 1.0 | 0.333 | 1/1 / 1/1 | — / — | FAIL / pass |
| R-D02 | rag_eval_dataset_v1 | exact_name | doc_joh_03 | doc_joh_03 | 1.0 | 0.333 | 1/1 / 1/1 | — / — | FAIL / pass |
| R-D03 | rag_eval_dataset_v1 | exact_name | doc_kl_01,doc_pen_02 | doc_pen_02,doc_kl_01 | 1.0 | 0.667 | 2/2 / 2/2 | — / — | FAIL / pass |
| R-C01 | rag_eval_dataset_v1 | exact_name | treatment_ortho_01 | treatment_ortho_01 | 1.0 | 0.333 | 1/1 / 1/1 | ok / FAIL | FAIL / FAIL |
| R-C02 | rag_eval_dataset_v1 | exact_name | treatment_plastic_01 | treatment_plastic_01 | 1.0 | 0.333 | 1/1 / 1/1 | FAIL / FAIL | FAIL / FAIL |
| R-C03 | rag_eval_dataset_v1 | exact_name | treatment_cardiac_01 | treatment_cardiac_01 | 1.0 | 0.333 | 1/1 / 1/1 | FAIL / FAIL | FAIL / FAIL |
| R-P01 | rag_eval_dataset_v1 | partial_name | hosp_my_kl_01 | hosp_my_kl_01 | 1.0 | 0.333 | 0/1 / 1/1 | — / — | FAIL / pass |
| R-P02 | rag_eval_dataset_v1 | exact_identifier | indonesian_malaysia_medical | indonesian_malaysia_medical | 1.0 | 0.333 | 0/1 / 1/1 | — / — | FAIL / pass |
| R-P03 | rag_eval_dataset_v1 | exact_identifier | default | default | 1.0 | 0.333 | 1/1 / 1/1 | — / — | pass / pass |
| R-M01 | rag_eval_dataset_v1 | exact_name | doc_kl_02 | doc_kl_02 | 1.0 | 0.333 | 1/1 / 1/1 | — / — | FAIL / pass |
| R-M02 | rag_eval_dataset_v1 | exact_name | hosp_my_kl_02 | hosp_my_kl_02 | 1.0 | 0.333 | 0/1 / 1/1 | — / — | FAIL / pass |
| R-X01 | rag_eval_dataset_v1 | exact_name | doc_joh_01 | doc_joh_01 | 1.0 | 0.333 | 1/1 / 1/1 | ok / ok | FAIL / pass |
| R-X02 | rag_eval_dataset_v1 | exact_name | treatment_checkup_01 | treatment_checkup_01 | 1.0 | 0.333 | 1/1 / 1/1 | ok / FAIL | FAIL / FAIL |
| R-Q01 | rag_eval_dataset_v1 | multi_entity | hosp_my_kl_01,hosp_my_kl_02 | hosp_my_kl_01,hosp_my_kl_02 | 1.0 | 0.667 | 0/2 / 2/2 | — / — | FAIL / pass |
| R-Q02 | rag_eval_dataset_v1 | multi_entity | hosp_my_joh_01,hosp_my_joh_02 | hosp_my_joh_02,hosp_my_joh_01 | 1.0 | 0.667 | 0/2 / 2/2 | — / — | FAIL / pass |
| R-Q03 | rag_eval_dataset_v1 | multi_entity | doc_joh_01 | doc_joh_01 | 1.0 | 0.333 | 1/1 / 1/1 | — / — | FAIL / pass |
| R-A01 | rag_eval_dataset_v1 | ambiguous | hosp_my_joh_01,hosp_my_kl_02,hosp_my_pen_02 | hosp_my_pen_02,hosp_my_joh_01,hosp_my_kl_02 | 1.0 | 1.0 | — / — | — / — | pass / pass |
| R-A02 | rag_eval_dataset_v1 | ambiguous | doc_joh_02,doc_mel_01 | doc_mel_01,doc_joh_02,doc_kl_01 | 1.0 | 0.667 | — / — | — / — | pass / pass |
| R-N01 | rag_eval_dataset_v1 | negative_control | abstain | (none) | — | — | — / — | ok / ok | pass / pass |
| R-N02 | rag_eval_dataset_v1 | negative_control | abstain | (none) | — | — | — / — | ok / ok | pass / pass |
| R-N03 | rag_eval_dataset_v1 | negative_control | abstain | (none) | — | — | — / — | — / — | pass / pass |
| R-N04 | rag_eval_dataset_v1 | negative_control | abstain | (none) | — | — | — / — | — / — | pass / pass |
| V11-KB-01 | kb_lookup_cases.json | exact_name | hosp_my_kl_01 | hosp_my_kl_01 | 1.0 | 0.333 | — / — | — / — | pass / pass |
| V11-KB-04 | kb_lookup_cases.json | exact_name | hosp_my_mel_01 | hosp_my_mel_01 | 1.0 | 0.333 | — / — | — / — | pass / pass |
| V11-KB-05 | kb_lookup_cases.json | exact_name | hosp_my_joh_02 | hosp_my_joh_02 | 1.0 | 0.333 | — / — | — / — | pass / pass |
| V11-KB-06 | kb_lookup_cases.json | exact_name | hosp_my_pen_02 | hosp_my_pen_02 | 1.0 | 0.333 | — / — | — / — | pass / pass |
| V11-KB-08 | kb_lookup_cases.json | partial_name | hosp_my_joh_01 | hosp_my_joh_01 | 1.0 | 0.333 | — / — | — / — | pass / pass |
| V11-KB-09 | kb_lookup_cases.json | exact_name | treatment_ortho_01 | treatment_ortho_01 | 1.0 | 0.333 | — / — | — / — | pass / pass |
| V11-KB-12 | kb_lookup_cases.json | abbreviation | treatment_cardiac_01 | treatment_cardiac_01 | 1.0 | 0.333 | — / — | — / — | pass / pass |
| V11-KB-19 | kb_lookup_cases.json | ambiguous | hosp_my_joh_01,hosp_my_kl_02,hosp_my_pen_02 | hosp_my_pen_02,hosp_my_joh_01,hosp_my_kl_02 | 1.0 | 1.0 | — / — | — / — | pass / pass |
| V11-KB-20 | kb_lookup_cases.json | ambiguous | hosp_my_kl_01,hosp_my_mel_01,hosp_my_sel_01 | hosp_my_sel_01,hosp_my_kl_01,hosp_my_mel_01 | 1.0 | 1.0 | — / — | — / — | pass / pass |
| V11-KB-21 | kb_lookup_cases.json | negative_control | abstain | (none) | — | — | — / — | — / — | pass / pass |
| V11-KB-22 | kb_lookup_cases.json | negative_control | abstain | (none) | — | — | — / — | — / — | pass / pass |
| V11-KB-23 | kb_lookup_cases.json | negative_control | abstain | (none) | — | — | — / — | — / — | pass / pass |
| V11-KB-24 | kb_lookup_cases.json | negative_control | abstain | (none) | — | — | — / — | — / — | pass / pass |
| V11-KB-25 | kb_lookup_cases.json | negative_control | abstain | (none) | — | — | — / — | — / — | pass / pass |
| V11-KB-26 | kb_lookup_cases.json | negative_control | abstain | (none) | — | — | — / — | — / — | pass / pass |
| V11-KB-27 | kb_lookup_cases.json | spelling_or_synonym_variant | treatment_ortho_01 | (none) | 0.0 | 0.0 | — / — | — / — | FAIL / FAIL |
| V11-KB-28 | kb_lookup_cases.json | spelling_or_synonym_variant | hosp_my_sel_01 | hosp_my_sel_01 | 1.0 | 0.333 | — / — | — / — | pass / pass |
| V11-KB-29 | kb_lookup_cases.json | spelling_or_synonym_variant | hosp_my_pen_02 | hosp_my_pen_02 | 1.0 | 0.333 | — / — | — / — | pass / pass |
| V11-KB-30 | kb_lookup_cases.json | spelling_or_synonym_variant | hosp_my_kl_01 | hosp_my_kl_01 | 1.0 | 0.333 | — / — | — / — | pass / pass |

Active-KB evidence failures are by design: expected statuses come from the seed-faithful corpus (DATA-02), so the active KB is measured for conformance to source truth. Cost failures with repo code reflect the absent E-2 v2 change, not retrieval.

The one retrieval miss in both KBs is **V11-KB-27 'Total Knee Arthroplasty'** (synonym variant): substring matching cannot map it to 'Knee Replacement'. This is the case type the v1 dataset lacked.
