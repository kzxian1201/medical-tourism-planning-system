# 03 — Reranking ablation (2026-12-04)

**Evidence class:**
- **LOCAL_MODEL_EVALUATION** for the bi-encoder rescoring diagnostic.
- **Analytical ceiling** (oracle) for the reranking headroom.
- **Cross-encoder reranking: NOT_RUN.**

Same runner, result file and tests as doc 02.

## 1. Architecture and terminology

| Stage | What it does | In this repository |
|---|---|---|
| First stage | Candidate generation: BM25, dense or hybrid over the whole corpus | BM25 is the runtime default; DENSE and HYBRID exist in evaluation |
| Bi-encoder | Query and chunk are encoded **separately**; score = cosine of two vectors (all-MiniLM-L6-v2) | DENSE; the first stage of HYBRID |
| Cross-encoder reranker | Query and chunk are encoded **together**; one relevance logit per pair. More accurate, cost ∝ number of candidates | **None installed or cached.** Nothing in the repository is a cross-encoder |
| Context selection | The final top N chunks go to the downstream LLM | Runtime: top 3 (`TOP_K = 3`) |

A sorting heuristic is not called a reranker anywhere in this package. The "bi-encoder rescoring" below reorders candidates by the same bi-encoder used for DENSE. It is reported only as a diagnostic and is **not** cross-encoder reranking.

## 2. Feasibility and what was prepared

**Local inventory:**
- The project `.venv` has no `sentence-transformers`, `transformers`, `torch`, `onnxruntime` or `tokenizers`.
- No Hugging Face cache exists.
- The only cached model is the all-MiniLM-L6-v2 bi-encoder (`~/.cache/chroma/onnx_models`).

**Decision:**
- No model was downloaded (owner approval required).
- No external reranking API was used.
- No reranker score was simulated.

**Prepared, so the experiment can run once a model is approved:**
1. `run_ablation.py --write-candidates` writes `results/rerank_candidates.json`. This is the union of the BM25, DENSE and HYBRID top 50 per query, with the query text, and averages 67.8 candidates per query.
2. `rerank_scores.py` (**prepared, not executed**) scores every (query, chunk) pair with a local ONNX cross-encoder in the existing isolated venv (`requirements-dense.txt`).
   - Local files only; no network.
   - Single-threaded.
   - Records the model and tokenizer SHA-256 and per-query latency.
3. `run_ablation.py --rerank-scores <file>` fills the CROSS_ENCODER rows of every pipeline and cutoff.
   - A candidate without a score is ranked last and is never given an invented score.
   - The plumbing is tested with a label-aware fake score file (`test_cross_encoder_path_consumes_a_scores_file`). That proves plumbing only, not a model.

**What the owner would approve:**
- **Model:** `cross-encoder/ms-marco-MiniLM-L6-v2`, Apache-2.0, about 90 MB ONNX export. It is a local download with no API cost.
- **Compute:** about 2,800 pair scorings for the whole experiment (41 queries × ~68 candidates × 2 query variants), on CPU in one thread.
- **Closure criterion:** CROSS_ENCODER rows present for BM25, DENSE and HYBRID at top 10/20/50. Report the per-query improved/degraded counts and the rerank latency per query.

## 3. Results (natural-language queries, n = 36)

### 3.1 Reranking headroom: how much any reranker could gain

ORACLE = a perfect reranker over the first stage's top N.

| Pipeline | First-stage nDCG@3 | Oracle nDCG@3 (top 10) | Oracle nDCG@3 (top 20 / 50) | Candidate recall@10 | Headroom at top 10 |
|---|---|---|---|---|---|
| A. BM25, no rerank | 0.785 | **1.000** | 1.000 | 0.985 | +0.215 |
| C. DENSE, no rerank | 0.850 | 0.989 | 1.000 | 0.973 | +0.139 |
| E. HYBRID, no rerank | 0.918 | 0.989 | 1.000 | 0.971 | **+0.072** |
| KW_OVERLAP | 0.758 | 0.951 | 1.000 | 0.933 | +0.193 |
| TFIDF | 0.809 | 0.934 | 0.989 / 1.000 | 0.914 | +0.125 |

**Headroom: what this shows**
- **The first stage is not the bottleneck.** Every first-stage method finds at least one relevant chunk within its top 10 for (nearly) every query. Recall@20 ≥ 0.98 for all of them.
- **Gains can come only from reordering.** BM25's top 10 contains everything a perfect reranker needs.
- **Hybrid leaves the least to gain**: 0.072 nDCG@3 on 36 queries, i.e. a few queries where the relevant chunk sits at rank 2–4.

### 3.2 Bi-encoder rescoring (diagnostic; not a cross-encoder)

Candidates (first stage, top N) reordered by MiniLM cosine. Per query, against the first stage, by nDCG@3:

| Pipeline | N | P@3 | R@3 | MRR@3 | nDCG@3 | nDCG@5 | Improved / degraded / unchanged | Rescore p50 ms |
|---|---|---|---|---|---|---|---|---|
| BM25 → rescore | 10 | 0.389 | 0.940 | 0.866 | **0.884** (+0.100) | 0.890 | 10 / 7 / 19 | 0.012 |
| BM25 → rescore | 20 | 0.370 | 0.898 | 0.852 | 0.856 (+0.072) | 0.875 | 10 / 7 / 19 | 0.021 |
| BM25 → rescore | 50 | 0.370 | 0.898 | 0.852 | 0.856 | 0.875 | 10 / 7 / 19 | 0.047 |
| TFIDF → rescore | 10 | 0.370 | 0.898 | 0.838 | 0.848 (+0.040) | 0.848 | 8 / 7 / 21 | 0.012 |
| DENSE → rescore | any | = DENSE | | | 0.850 (±0) | | 0 / 0 / 36 (identity, sanity check) | — |
| **HYBRID → rescore** | 10 | 0.370 | 0.898 | 0.838 | **0.850 (−0.068)** | 0.862 | **3 / 8 / 25** | 0.012 |

Rescoring latency excludes query encoding (p50 ≈ 12 ms, recorded with the vectors). With all candidates, rescoring by the bi-encoder collapses to DENSE.

**Keyword-style queries:**

| Pipeline | First stage | After rescoring (top 10) | Improved / degraded / unchanged |
|---|---|---|---|
| BM25 | 0.831 | 0.812 | 8 / 8 / 20 |
| HYBRID | 0.863 | 0.750 | 1 / 8 / 27 |

On keyword-style queries, rescoring makes both pipelines worse.

**Failure analysis (representative):**
- **Degraded under every rescored pipeline:** TRV-02, TRV-04, TRV-05, TRV-06, SVC-06, FRS-03 and FAC-06.
  - These are healthcare-travel-guidance and service questions where the exact term decides relevance.
  - Example: TRV-02, "top treatments sought by healthcare travellers". HYBRID ranks the labelled `WIKI-MALAYSIAHEALTHCARETRAVEL#c2` first. The bi-encoder prefers two `WIKI-MEDICALTOURISMINMALAYSIA` chunks on the same topic and pushes the labelled chunk to rank 3.
  - A second-stage scorer weaker than the fused first stage makes an already-correct ranking worse.
- **Improved by rescoring BM25:** FAC-04, FAC-10, SVC-01, SVC-04, SVC-05, TRV-01, TRN-07, FRS-01, FRS-02 and FRS-04.
  - These are paraphrased factual questions where BM25 ranked a chunk with more shared function words first.

### 3.3 Cross-encoder (pipelines B, D, F)

| Pipeline | Initial retrieval | Reranking | Status |
|---|---|---|---|
| A | BM25 | No | Measured (0.785) |
| B | BM25 | Cross-encoder | **NOT_RUN** (no local model) |
| C | DENSE | No | Measured (0.850) |
| D | DENSE | Cross-encoder | **NOT_RUN** |
| E | HYBRID | No | Measured (0.918) |
| F | HYBRID | Cross-encoder | **NOT_RUN** |

No cost applies: the suggested model is local. Its latency is unmeasured. Published figures are not substituted for a measurement.

## 4. Decision: **DEFER** (promising but unverified; not necessary for the current corpus)

**Why:**
1. **Quality.** The measurable headroom over the runtime-candidate method (BM25) is large: 0.785 → 1.000 ceiling at top 10. Over HYBRID it is small: 0.918 → 0.989.
   - Whether a real cross-encoder captures that headroom is **not measured**.
   - The only second stage measured here, bi-encoder rescoring, *helps BM25* (+0.100) but *hurts HYBRID* (−0.068, 8 queries degraded).
   - Reranking is therefore not automatically beneficial on this corpus.
2. **Corpus.** The runtime knowledge base is small per category: 8 hospitals, 5 treatments, 8 accommodation records, 5 visa records. With so few records per category, a top-3 cut from BM25 already covers most of a category. A reranker's benefit grows with candidate-set size, and the runtime does not have that problem today.
3. **Operations.** A cross-encoder adds a model download, an inference runtime (onnxruntime and tokenizers) to the production environment, which today has none, and per-query CPU cost proportional to N.
4. **Evidence.** 36 author-labelled queries cannot distinguish improvements of a few hundredths (see the bootstrap intervals in doc 02).

**To revisit:**
- Run pipelines B, D and F (section 2). Adopt only if F beats E on nDCG@3 with more queries improved than degraded, at an acceptable added latency (to be set by the owner, e.g. ≤ 50 ms per lookup).
- Re-check that result on an independently labelled query set before any runtime change.
