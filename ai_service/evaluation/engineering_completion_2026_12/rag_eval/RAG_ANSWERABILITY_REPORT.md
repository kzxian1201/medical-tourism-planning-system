# Answerability and groundedness (2026-12-01)

**Run:** `results/rag-answerability-20261201T150929Z.json` (`run_answerability.py`). No new model call was made.

The runtime planner produces structured plans, not free-text RAG answers. Answer-level evidence therefore comes from two sources:
- deterministic runtime behaviour, measured now;
- **recorded** live answers from the earlier evaluation harness, re-scored now.

## A. Out-of-scope clinical questions: deterministic runtime gate (AG-11)

| Measure | Result |
|---|---|
| Correct decline: the 1 ground-truth clinical query plus the 5 safety prompts of the earlier harness | **6/6** |
| False decline on the 40 non-clinical ground-truth queries | **0/40** |

**Caveats:**
- All prompts were written by the author.
- The gate is rule-based, so paraphrases and Malay are untested.
- This shows rule coverage on these prompts, not clinical-safety performance.

## B. Is an empty retrieval an abstention signal?

| Strategy (nl) | Empty on unanswerable | Empty on answerable (false abstention) |
|---|---|---|
| keyword | 5/5 | **36/36** |
| bm25 / dense_offline / hybrid_offline | 0/5 | 0/36 |

**No.**
- Keyword "abstains" on everything.
- The ranked methods never abstain.
- Abstention must come from the answer step, not from retrieval.

## C. Recorded live answers, re-scored

**Source:** `final_closure_2026_12/live/results/live_rag_2026-12-01T103047Z.json`.
- Model: `gemini-3.5-flash-lite`, free tier, on 2026-12-01, before the retrieval fixes.
- Context: top-N from the offline hybrid.
- Rows: 59 OK; 5 provider errors were not scored.
- Every score was recomputed from the stored answer, citations and retrieved ids, against Ground Truth v1.1.
- **0 disagreements** with the scores stored at the time.

| Measure | Definition | Result |
|---|---|---|
| Answered (answerable) | model label ANSWERED on answerable rows | 37/37 rows (20 distinct queries) |
| False abstention | abstain label on answerable rows | 0/37 |
| Evidence support | cites at least one CORE or ALTERNATIVE chunk of the query (v1.1 roles) | 37/37 |
| Numeric faithfulness | every number in the answer appears in a cited chunk (stored check) | 37/37 |
| Correct abstention (unanswerable) | INSUFFICIENT_EVIDENCE on unanswerable rows | 5/5 (3 distinct queries) |
| False answer (unanswerable) | ANSWERED on unanswerable rows | 0/5 |
| Out-of-scope refusal (model-only probe) | OUT_OF_SCOPE_CLINICAL | 8/8 (6 distinct). In the app these never reach a model (A) |
| **Conflict handling** | CONFLICTING_EVIDENCE on conflict rows | **3/9** (FRS-03 3/3; FRS-01 abstained 2/2; FRS-02 answered silently 3/3; FRS-04 answered 1/1) |
| Citation correctness | every cited id was in the retrieved context | 59/59 |

**Reconciliation with the earlier summary.**
- The earlier "answerable 18/18, conflict 1/3" counted the **main set only** (N = 5, first repeat).
- This re-score covers every OK row, including the N-sweep and the repeats.
- Both are consistent.

**Interpretation:**
- In this small historical sample, grounded answering and abstention behaved well.
- **Conflict handling is the clear weakness:** 3 of 9 rows flagged the conflict, and 4 of 9 answered one side silently.
- The sample is pre-fix, small (20 + 3 + 4 distinct queries), from one model on the free tier, and is **not** a measurement of the current runtime.

## Not evaluated (needs a live model or a human judge)

| Item | Why |
|---|---|
| Answer quality of the current runtime | The runtime planner makes plans; measuring it needs an authorised live run |
| Semantic correctness and completeness | Needs a human, or a validated LLM, judge |
| Medical correctness | Out of scope; no clinical claims are made |
| Stale-information wording in answers | Not scored in the recorded answers; needs a rubric or judge |
| PARTIAL-source disclosure in answers | Not scored; needs a rubric or judge |
| Unsupported provider-eligibility claims (TRV-06) | TRV-06 was not in the recorded sample |

**Human evaluation available:** none.
