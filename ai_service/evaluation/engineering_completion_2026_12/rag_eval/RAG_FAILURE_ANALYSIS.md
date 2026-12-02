# Failure analysis (2026-12-01)

**Sources:**
- `results/rag-rigorous-20261201T150742Z.json`: `failures_hit@3_zero`, `rankings`, `per_query`.
- `results/rag-answerability-20261201T150929Z.json`.

A failure is Hit@3 = 0: no relevant chunk in the top 3, the runtime TOP_K. The first relevant rank is taken from the depth-10 ranking.

## Retrieval failures, natural-language queries

| Query | keyword | bm25 | dense_offline | hybrid_offline | Cause |
|---|---|---|---|---|---|
| all 36 | fail | — | — | — | strict AND over whole-sentence terms: some term (for example "the", "?" or a word form) is absent from every chunk |
| FAC-04 (national total beds) | fail | fail (rank 9) | ok (1) | ok (1) | **near-duplicate template chunks**: the 16 state bed chunks share wording and outrank the national-totals chunk under BM25 |
| SVC-01 (doctors, 2022) | fail | fail (6) | ok (1) | ok (1) | the per-state staff chunks repeat the same terms and outrank the national row |
| SVC-04 (bed methodology) | fail | fail (4) | ok (1) | ok (1) | BM25's top 3 are arrivals chunks (`DGM-ARR-2025-SOE#c1`, `DGM-ARR-META#c2`) and a Wikipedia chunk. Likely cause, not verified term by term: generic question words match those chunks, while the relevant chunk words it as "tabulated … as at 31 December" |
| TRN-04 (KLIA Transit hours and frequency) | fail | fail (9) | fail (7) | **fail (8)** | **chunking:** the relevant chunk `WIKI-KLIATRANSIT#c3` starts with accident and suspension text, and the operations sentence is last. The KLIA Ekspres operations chunk is a strong hard negative |
| TRV-06 (KL Hospital accommodation) | fail | ok (1) | fail (4) | ok (2) | the relevant facilities chunk is mostly about banking, gym and parking; dense ranks the other HKL chunks first |

## Keyword-style queries (sensitivity)

| Strategy | Hit@3 = 0 |
|---|---|
| keyword | TRN-02, TRN-03, TRN-04, TRN-05 (short forms such as "KLIA Ekspres fare" need every token in one chunk) |
| bm25 | FAC-04, SVC-01, TRN-03, TRN-04 |
| dense_offline | FAC-03, FAC-06, SVC-01, SVC-06, TRV-06, TRN-04 (short queries give weak embeddings) |
| hybrid_offline | FAC-06, TRV-06, TRN-04 |

## Recurring failure classes

| Class | Queries affected (nl) | Remedy (proposed, not implemented) |
|---|---|---|
| Query phrasing vs strict AND (keyword) | 36/36 nl; 4/36 kw | the BM25 strategy (measured); planner query guidance (needs a live check) |
| Near-duplicate template chunks | FAC-04, SVC-01, plus partly SVC-05 | a hybrid ranking (measured to fix both); metadata filtering by geography (not available) |
| Chunk-boundary dilution | TRN-04 (all methods), TRV-06 | re-chunking at section boundaries. **It would change chunk ids and need new labels**, so it was not done |
| Short-query embedding weakness | 6/36 kw for dense | the hybrid ranking compensates on 3 of them |

## Unanswerable and out-of-scope queries

- Every ranked method returns 3 chunks for all 5 such queries. For example, for UNA-01 hybrid returns the Johor, Terengganu and Putrajaya bed chunks: plausible-looking but non-answering evidence.
- Retrieval cannot abstain. In the recorded live sample the answer step abstained correctly (5/5).
- The planner path relies on the no-match message and on the catalogue match; the latter checks that plan names match KB records.

## Answer-level failures (recorded live sample, re-scored)

| Query | Expected | Model | Class |
|---|---|---|---|
| FRS-02 (MHTC founding year) | CONFLICTING_EVIDENCE (2005 vs 2009) | ANSWERED "2005", 3/3 repeats | **silent conflict resolution** |
| FRS-04 (ridership coverage) | CONFLICTING_EVIDENCE (metadata vs data) | ANSWERED, 1/1 | silent conflict resolution |
| FRS-01 (HKL beds vs official KL beds) | CONFLICTING_EVIDENCE | INSUFFICIENT_EVIDENCE, 2/2 | abstained instead of flagging the conflict (safe but not informative) |

There were no false answers on unanswerable questions and no citation outside the context (59/59).

## Runtime failures (live, earlier cycle)

- 18 lookups returned 0 rows, because the categories `hospitals`, `treatments` and `orthopedics` were filtered exactly.
- **Fixed in code:** normalisation, the unknown-category message, and one shared category list.
- **Not re-verified live.** See `RAG_RUNTIME_INTEGRATION_REPORT.md`.
