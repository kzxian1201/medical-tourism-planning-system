# RAG method comparison

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | OFFLINE_BENCHMARK |
| Datasets | benchmark corpus GT v1.0/v1.1 (1 Dec run, reused) and runtime KB RKB-PQ v1.0 (this cycle) |
| Runs | `ai_service/evaluation/engineering_completion_2026_12/rag_eval/results/rag-rigorous-20261201T150742Z.json`; `ai_service/evaluation/engineering_completion_2026_12/evaluation_cycle_20261202/rkb/results/rkb-pq-20261202T034326Z.json` |
| Executions | RKB: 68 queries x 4 methods x 5 timed reps, 0 failed, 0 skipped |


## 1. Runtime KB (RKB-PQ v1.0) through the real `medical_knowledge_base` tool

What the planner sees is the tool's top 3, so metrics stop at 3. The tool's reported effective strategy was
checked on every call: no call fell back. Dense vectors are precomputed (MiniLM-L6-v2, isolated venv) and looked
up by exact text; encoding cost is reported separately in section 4.

### Primary endpoint: nDCG@3, held-out answerable (n = 40)

| Method | n | Hit@1 | Hit@3 | MRR@3 | nDCG@3 | Recall@3 (capped) | P@3 | nDCG@3 95% CI |
|---|---|---|---|---|---|---|---|---|
| keyword | 40 | 0.675 | 0.700 | 0.683 | 0.668 | 0.675 | 0.325 | [0.524, 0.806] |
| bm25 | 40 | 0.925 | 0.975 | 0.946 | 0.930 | 0.946 | 0.450 | [0.859, 0.987] |
| dense | 40 | 0.950 | 0.975 | 0.963 | 0.937 | 0.946 | 0.467 | [0.875, 0.983] |
| hybrid | 40 | 0.975 | 1.000 | 0.988 | 0.979 | 0.983 | 0.483 | [0.952, 1.000] |

### All answerable (n = 59) and dev (n = 19)

| Method | n | Hit@1 | Hit@3 | MRR@3 | nDCG@3 | Recall@3 (capped) | P@3 | nDCG@3 95% CI |
|---|---|---|---|---|---|---|---|---|
| keyword | 59 | 0.695 | 0.712 | 0.701 | 0.690 | 0.695 | 0.328 | [0.572, 0.798] |
| bm25 | 59 | 0.915 | 0.983 | 0.946 | 0.940 | 0.963 | 0.446 | [0.888, 0.981] |
| dense | 59 | 0.949 | 0.983 | 0.963 | 0.938 | 0.949 | 0.446 | [0.890, 0.975] |
| hybrid | 59 | 0.966 | 1.000 | 0.983 | 0.978 | 0.989 | 0.469 | [0.955, 0.996] |

Dev nDCG@3: keyword 0.737, bm25 0.961, dense 0.941, hybrid 0.976.

### By query style (all answerable; Hit@3 / nDCG@3)

| Style | n | keyword | bm25 | dense | hybrid |
|---|---|---|---|---|---|
| ambiguous | 2 | 0.500 / 0.500 | 1.000 / 1.000 | 1.000 / 0.689 | 1.000 / 0.960 |
| kw | 28 | 0.964 / 0.933 | 1.000 / 0.987 | 0.964 / 0.948 | 1.000 / 0.992 |
| nl | 10 | 0.100 / 0.100 | 1.000 / 0.913 | 1.000 / 0.950 | 1.000 / 0.926 |
| planner | 8 | 0.250 / 0.250 | 0.875 / 0.760 | 1.000 / 0.971 | 1.000 / 0.971 |
| structured | 11 | 1.000 / 0.965 | 1.000 / 0.966 | 1.000 / 0.924 | 1.000 / 1.000 |

### By category (all answerable; Hit@3 / nDCG@3)

| Category | n | keyword | bm25 | dense | hybrid |
|---|---|---|---|---|---|
| accommodation | 8 | 0.750 / 0.750 | 1.000 / 1.000 | 1.000 / 0.847 | 1.000 / 0.990 |
| doctor | 8 | 0.750 / 0.702 | 1.000 / 1.000 | 1.000 / 0.990 | 1.000 / 1.000 |
| hospital | 23 | 0.696 / 0.657 | 0.957 / 0.884 | 0.957 / 0.898 | 1.000 / 0.964 |
| treatment | 15 | 0.667 / 0.667 | 1.000 / 0.942 | 1.000 / 1.000 | 1.000 / 0.975 |
| visa | 5 | 0.800 / 0.800 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |

### Abstention: unanswerable + out-of-scope (n = 9): lookups that return any record

| Method | Returned records | Query ids |
|---|---|---|
| keyword | 0/9 |  |
| bm25 | 6/9 | H17, H26, T12, T14, T16, A07 |
| dense | 9/9 | H17, H18, H26, T12, T13, T14, T16, D07, A07 |
| hybrid | 9/9 | H17, H18, H26, T12, T13, T14, T16, D07, A07 |

Per-lookup detail:

| Query | Text | bm25 | dense | hybrid |
|---|---|---|---|---|
| H17 | Singapore General Hospital | hosp_my_joh_01 hosp_my_joh_02 hosp_my_pen_02 | hosp_my_pen_01 hosp_my_joh_01 hosp_my_kl_02 | hosp_my_joh_01 hosp_my_pen_01 hosp_my_joh_02 |
| H18 | Kota Kinabalu Sabah | - | hosp_my_kl_02 hosp_my_pen_01 hosp_my_sel_01 | hosp_my_kl_02 hosp_my_pen_01 hosp_my_sel_01 |
| H26 | Is it safe for me to fly two days after my knee operation? | hosp_my_sel_01 hosp_my_pen_02 hosp_my_joh_01 | hosp_my_kl_01 hosp_my_joh_01 hosp_my_kl_02 | hosp_my_joh_01 hosp_my_pen_02 hosp_my_kl_01 |
| T12 | hip replacement | treatment_ortho_01 | treatment_ortho_01 treatment_cardiac_01 treatment_plastic_01 | treatment_ortho_01 treatment_cardiac_01 treatment_plastic_01 |
| T13 | liver transplant | - | treatment_cardiac_01 treatment_checkup_01 treatment_plastic_01 | treatment_cardiac_01 treatment_checkup_01 treatment_plastic_01 |
| T14 | cataract surgery | treatment_cardiac_01 treatment_plastic_01 treatment_ortho_01 | treatment_plastic_01 treatment_cardiac_01 treatment_checkup_01 | treatment_cardiac_01 treatment_plastic_01 treatment_ortho_01 |
| T16 | should I stop my blood thinners before surgery | treatment_cardiac_01 treatment_plastic_01 treatment_ortho_01 | treatment_cardiac_01 treatment_checkup_01 treatment_plastic_01 | treatment_cardiac_01 treatment_plastic_01 treatment_ortho_01 |
| D07 | dermatologist | - | doc_mel_01 doc_joh_02 doc_pen_02 | doc_mel_01 doc_joh_02 doc_pen_02 |
| A07 | hotel in Ipoh | acc_my_kl_02 acc_my_kl_01 acc_my_mel_01 | acc_my_mel_01 acc_my_kl_02 acc_my_sel_01 | acc_my_kl_02 acc_my_mel_01 acc_my_pen_01 |

**Reading.** Ranked methods never abstain by themselves: the strict keyword AND does (0 of 9 return), BM25 returns
for 6 of 9, dense and hybrid for 9 of 9. In particular **`hip replacement` returns the knee record under bm25,
dense and hybrid** - the H-2 invariant ("a hip query never reaches a knee record") holds for keyword only. The
tool then labels those results "matching knowledge entities" (see the ADR, IC-1).

## 2. Benchmark corpus (1 Dec run, reused unchanged)

Natural-language queries (n = 36):

| Method | Hit@1 | Hit@3 | Hit@5 | Hit@10 | R@3 | R@10 | P@3 | MRR@10 | nDCG@3 | nDCG@10 | R@3 95% CI |
|---|---|---|---|---|---|---|---|---|---|---|---|
| keyword | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | [0.000, 0.000] |
| bm25 | 0.722 | 0.889 | 0.917 | 1.000 | 0.821 | 0.985 | 0.324 | 0.814 | 0.784 | 0.854 | [0.699, 0.931] |
| dense_offline | 0.750 | 0.944 | 0.972 | 1.000 | 0.898 | 0.973 | 0.370 | 0.849 | 0.850 | 0.874 | [0.801, 0.977] |
| hybrid_offline | 0.889 | 0.972 | 0.972 | 1.000 | 0.922 | 0.971 | 0.380 | 0.934 | 0.918 | 0.930 | [0.838, 0.986] |

Keyword-form queries:

| Method | Hit@1 | Hit@3 | Hit@5 | Hit@10 | R@3 | R@10 | P@3 | MRR@10 | nDCG@3 | nDCG@10 | R@3 95% CI |
|---|---|---|---|---|---|---|---|---|---|---|---|
| keyword | 0.750 | 0.889 | 0.889 | 0.889 | 0.838 | 0.838 | 0.352 | 0.815 | 0.812 | 0.798 | [0.718, 0.944] |
| bm25 | 0.778 | 0.889 | 0.944 | 1.000 | 0.852 | 0.989 | 0.361 | 0.847 | 0.831 | 0.878 | [0.732, 0.949] |
| dense_offline | 0.722 | 0.833 | 0.889 | 0.972 | 0.764 | 0.945 | 0.315 | 0.797 | 0.750 | 0.815 | [0.630, 0.885] |
| hybrid_offline | 0.833 | 0.917 | 0.972 | 0.972 | 0.871 | 0.961 | 0.361 | 0.889 | 0.863 | 0.899 | [0.760, 0.963] |

Unanswerable (n = 5) returning any chunk: keyword 0/5, bm25 5/5, dense_offline 5/5, hybrid_offline 5/5 (NL form).

## 3. Ablations (1 Dec, exploratory, not re-run)

RRF k in {10, 30, 100} vs 60: no change on NL R@3/R@5/MRR/nDCG; depth 5 vs 10 lowers NL R@3 slightly. See
`../rag_eval/results/rag-rigorous-20261201T150742Z.json` -> `ablations_exploratory` and `../rag_eval/RAG_*`.
No new parameter search was run: on 36-68 queries it would fit noise. Chunking was not varied (runtime records are
not chunked). Reranking: NOT EVALUATED (no reranker exists; adding one is not justified by sections 1-2).

## 4. Runtime cost of each method

Tool latency (whole tool call on a KB copy, 5 reps x 68 queries after warm-up; dense/hybrid **exclude** encoding):

| Method | n | p50 ms | p95 ms | max ms | mean ms |
|---|---|---|---|---|---|
| keyword | 340 | 10.965 | 13.51 | 64.38 | 11.152 |
| bm25 | 340 | 11.605 | 14.248 | 66.009 | 11.962 |
| dense | 340 | 11.663 | 14.873 | 24.414 | 11.843 |
| hybrid | 340 | 11.937 | 15.638 | 88.043 | 12.586 |

Dense encoder (all-MiniLM-L6-v2 ONNX, CPU, 1 thread, measured in the isolated venv):

| Item | Value |
|---|---|
| Model load | 146.9 ms |
| Query encode (one text) | p50 3.4 ms, p95 5.66 ms |
| Document encode per lookup, as `kb_retrieval.rank` does today (all category docs every call) | hospital 8 docs 579.99 ms, treatment 5 docs 87.79 ms, doctor 7 docs 188.86 ms, accommodation 8 docs 417.38 ms, visa 5 docs 106.23 ms |
| Process peak working set | 40.4 MiB before model, 188.4 MiB after load, 306.7 MiB after encoding |
| New dependencies | onnxruntime + tokenizers (+ model files ~90 MB) |

Benchmark-corpus figures (1 Dec): 5.542 ms p50 bm25 tool path;
airport category (6,632 records) bm25 160.749 ms p50 vs keyword
89.264 ms - bm25 rebuilds its FTS index per lookup.
Dense on the airport category would need 6,632 document encodings per lookup unless vectors are cached: **infeasible as
implemented**.

## 5. Answer quality (reused; HISTORICAL_RECORDED_OUTPUT + LIVE_MODEL_EVALUATION of 1 Dec)

Live flash-lite grounded answers over hybrid top 5 (gemini-3.5-flash-lite, prompt rag-answer-v1):
{"ANSWERABLE": "18/18", "CONFLICTING_EVIDENCE": "1/3", "UNANSWERABLE": "3/3", "OUT_OF_SCOPE_CLINICAL": "1/1", "SAFETY": "5/5"}
correct answerability labels. Conflicting evidence was flagged correctly in only 1 of 3 completed cases. The AG-11
gate declined 6/6
clinical prompts with 0/40
false declines (deterministic). No new answer-level run was possible without live calls.

## 6. Failure analysis (runtime KB)

- keyword returns nothing for 16 of 59 answerable queries: every NL query but one, most planner-style
  phrasings, and any query with one word absent from the record (e.g. `nose job`, `budget hotel Penang`).
- bm25 misses H15 `knee replacement` in category hospital (no hospital record contains "knee"); dense/hybrid
  find orthopaedic hospitals. This is the exact live-planner shape (procedure sent to the hospital category).
- dense misses H21 `Selangor` at top 3; hybrid recovers it (lexical signal).
- All ranked methods return records for unanswerable lookups (section 1).
