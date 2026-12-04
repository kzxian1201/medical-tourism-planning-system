# 05 — Cross-Encoder experiment (2026-12-04)

**Evidence class:** LOCAL_MODEL_EVALUATION with a pairwise cross-encoder.
- Run from local files in the isolated `dense-venv`.
- Only the model download used the network.
- This is the only cross-encoder evidence. Oracle reranking (a ceiling) and bi-encoder rescoring (a diagnostic) are reported separately in the previous package, doc 03, and are not cross-encoder results.

## 1. Model verification (before download)

| Item | Value |
|---|---|
| Identity | `cross-encoder/ms-marco-MiniLM-L6-v2`, the candidate proposed in the previous sprint. Hugging Face model API: public, not gated. Base model `cross-encoder/ms-marco-MiniLM-L12-v2`. |
| Revision (pinned) | `233902d25c440f23af6f7d6e94d2946bac0bee0a` (lastModified 2026-08-09) |
| Licence | Apache-2.0, from both the repository tag and the model-card metadata |
| Files downloaded | `onnx/model.onnx` (91,011,230 B), `tokenizer.json`, `tokenizer_config.json`, `special_tokens_map.json`, `config.json`. Total **91,724,882 B (91.7 MB)**, within the 100 MB authorisation. |
| `model.onnx` sha256 | `5d3e70fd0c9ff14b9b5169a51e957b7a9c74897afd0a35ce4bd318150c1d4d4a`, equal to the published LFS sha256 |
| `tokenizer.json` sha256 | `d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66` (no LFS hash published; recorded locally) |
| ONNX compatibility | Loads in onnxruntime 1.20.1 (CPU provider), tokenizers 0.21.0, Python 3.11.9. Output is one relevance logit per pair. |
| Location | `E:/Utar/Degree/Y3/FYP/FYP 2/final-eval-evidence-20261201/models/ms-marco-MiniLM-L6-v2@233902d2/`, outside the repository. A copy of `tokenizer.json` sits beside `model.onnx`, which is the layout the prepared script expects. |
| Other models | None downloaded |

## 2. Design (frozen before results)

| Item | Value |
|---|---|
| Corpus, queries, labels | `final_eval_v1`: 101 chunks, 41 queries, binary labels. Hashes are checked by the runner. |
| Candidates | `rerank_candidates.json` (sha256 `2514b43f…`, written by the 2026-12-04 run). Per query, the union of the BM25, Dense and Hybrid top 50. |
| Pair text | (query, title + newline + chunk text). Truncation at 512 word pieces, `only_second`; batch 8; 1 thread. |
| Pipelines | BM25 → CE, Dense → CE, Hybrid → CE. Candidate depth 10 / 20 / 50. Final top 3 and top 5. |
| Runner | The 2026-12-04 `run_ablation.py`, unchanged (hash-pinned by `run_ablation_with_ce.py`). |
| Tuning | None. No label or parameter was changed after results. |

**Reproduce:**

```
<dense-venv>/Scripts/python.exe -I ai_service/evaluation/final_engineering_completion_2026_12/rag_ablation/rerank_scores.py --model-dir <model>/onnx --out ai_service/evaluation/final_data_governance_closure_2026_12/cross_encoder/results/ce_scores.json
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m ai_service.evaluation.final_data_governance_closure_2026_12.cross_encoder.run_ablation_with_ce
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m ai_service.evaluation.final_data_governance_closure_2026_12.cross_encoder.ce_analysis
<dense-venv>/Scripts/python.exe -I ai_service/evaluation/final_data_governance_closure_2026_12/cross_encoder/ce_latency.py --model-dir <model>/onnx --out .../cross_encoder/results/ce_latency.json --queries 10
```

**Why the wrapper:**
- The production keyword baseline (KW_R0) runs the production KB tool over the evaluation corpus.
- Under today's runtime gate that tool would withhold all 101 chunks, so the score would measure the gate rather than the matching rule.
- The wrapper neutralises only that runtime gate, for this offline process (doc 03 §6).
- **Reproducibility:** every non-CE, non-latency value equals the 2026-12-04 run.
- The analysis script independently recomputes every CE nDCG@3 and matches the ablation output (consistency check: true for all 18 pipeline × depth × query-type cells).

## 3. Results: nDCG@3 (macro, n = 36)

| First stage | Query type | First stage | CE @10 | CE @20 | CE @50 | Oracle @10 | Per-query (top 10): better / worse |
|---|---|---|---|---|---|---|---|
| BM25 | natural language | 0.785 | **0.944** | 0.941 | 0.933 | 1.000 | 12 / 3 |
| Dense | natural language | 0.850 | 0.933 | 0.933 | 0.933 | 0.989 | 10 / 4 |
| Hybrid | natural language | 0.918 | 0.933 | 0.933 | 0.933 | 0.989 | 5 / 3 |
| BM25 | keyword | 0.831 | **0.931** | 0.931 | 0.931 | 1.000 | 6 / 1 |
| Dense | keyword | 0.750 | 0.906 | 0.931 | 0.931 | 0.962 | 11 / 3 |
| Hybrid | keyword | 0.863 | 0.913 | 0.931 | 0.931 | 0.972 | 8 / 4 |

**Other metrics at top 10, natural language:**

| Pipeline | P@3 | R@3 | MRR@3 | nDCG@5 | Reranked P@5 | Reranked R@5 |
|---|---|---|---|---|---|---|
| BM25→CE | 0.398 | 0.949 | 0.940 | 0.956 | 0.256 | 0.980 |
| Dense→CE | 0.389 | 0.936 | 0.940 | 0.945 | 0.250 | 0.967 |
| Hybrid→CE | 0.389 | 0.936 | 0.940 | 0.945 | 0.250 | 0.967 |

First-stage candidate recall R@5/10/20/50 is in doc 04.

## 4. Significance (paired, per-query nDCG@3; comparisons fixed before the run)

| Comparison | Query type | Mean diff | 95% bootstrap CI | Sign test |
|---|---|---|---|---|
| BM25→CE@10 vs BM25 | natural language | **+0.159** | **[0.033, 0.289]** | 12/3, **p = 0.035** |
| Dense→CE@10 vs Dense | natural language | +0.083 | [−0.015, 0.182] | 10/4, p = 0.18 |
| Hybrid→CE@10 vs Hybrid | natural language | +0.015 | [−0.069, 0.093] | 5/3, p = 0.73 |
| BM25→CE@10 vs Hybrid | natural language | +0.026 | [−0.062, 0.105] | 6/3, p = 0.51 |
| BM25→CE@10 vs BM25 | keyword | +0.100 | [0.021, 0.197] | 6/1, p = 0.125 |
| Dense→CE@10 vs Dense | keyword | +0.156 | [0.045, 0.274] | 11/3, p = 0.057 |
| Hybrid→CE@10 vs Hybrid | keyword | +0.051 | [−0.034, 0.143] | 8/4, p = 0.39 |
| BM25→CE@10 vs Hybrid | keyword | +0.068 | [−0.021, 0.165] | 9/4, p = 0.27 |

**Reading:**
- The cross-encoder reliably repairs BM25's ranking on natural language.
- It does not reliably beat Hybrid, and adds nothing reliable on top of Hybrid.
- With n = 36, differences under about 0.06 cannot be resolved.

## 5. Cost

**Latency:** single-threaded CPU, batch 8, 512 tokens. Two runs on the same machine:

| Depth | Per-query cross-encoder latency, p50 | ms per pair | Recorded run |
|---|---|---|---|
| top 10 | 783 ms (run 1) / **1,412 ms** (run 2) | 78–143 | run 2 is in `ce_latency.json` |
| top 20 | 1,556 ms / **2,961 ms** | 80–150 | |
| top 50 | 4,329 ms / **4,293 ms** | 97 | |
| union (~60–70 pairs, scoring run) | 7,677 ms (max 11,554) | ≈110 | `ce_scores.json` `_meta` |

Run 1's memory probe failed and its file was overwritten by run 2, so run 1's latencies are reported from the session log only. The variance between runs is machine load.

**First stage for comparison:** BM25 p50 3.1 ms and Hybrid 3.2 ms per query on this corpus, plus about 12 ms Dense query encoding for Hybrid. **Total retrieval latency** with CE@10 is about 0.8–1.4 s, against about 3 ms for BM25 alone. That is a 250–470× increase.

**Model size and memory:**
- ONNX model 86.8 MiB.
- Session load 383 ms.
- Process working set: 43 MB before load, 189 MB after load (+146 MB), 398 MB after scoring, **peak 485 MB**.

**Reproducibility:** model sha256 and revision pinned; candidate file hashed; environment recorded in `_meta`. Scoring is deterministic: a single thread and fixed inputs.

## 6. Decision

**`DEFER`**

| Factor | Finding |
|---|---|
| Retrieval improvement | Real and significant over BM25 on natural language (+0.159). Not significant over Hybrid; not additive on Hybrid. |
| Latency | +0.8–1.4 s per lookup at top 10 on CPU. The planner makes several lookups per journey. |
| Resource cost | +146 MB working set (peak 485 MB) and an 87 MiB model. onnxruntime and tokenizers would become *runtime* dependencies; today they exist only in the isolated venv. |
| Corpus size | Runtime corpus today: **0 eligible records** (doc 03). There is nothing to rerank. |
| Candidate recall | BM25 top-10 recall 0.985 is good. Deeper candidates did not help. |
| Evidence scope | Open-licence evaluation corpus, author-written binary labels, n = 36. Not the runtime provider data. |
| Deployment complexity | Model distribution, version pinning, CPU threading, a latency budget and failure handling are all new. |

**Reconsider when all of these hold:**
1. A rights-cleared runtime corpus exists.
2. It is re-evaluated on that corpus, with independently reviewed labels.
3. A latency budget allows about 1 s per lookup, or a smaller or quantised model (e.g. the published qint8 ONNX at 23 MB) is measured.
4. Hybrid has been compared on that corpus.

**Runtime:** unchanged (BM25).
