# ADR: knowledge-base retrieval method

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | Decision record (PROPOSED; owner approval required) |
| Status | PROPOSED. The production default is unchanged (keyword). |


## Decision

**B. Adopt BM25** as the runtime strategy, **conditional on** implementation change IC-1 and one authorised live
confirmation run (LC-1). Do not implement dense or hybrid now. Re-open hybrid only if live traces show that
semantic-gap phrasings are a material share of real planner queries.

## Decision matrix

| Dimension | Keyword | BM25 | Dense | Hybrid | Hybrid + reranker |
|---|---|---|---|---|---|
| Runtime KB nDCG@3, held-out (n = 40) | 0.668 | 0.930 | 0.937 | 0.979 | not evaluated |
| Benchmark NL R@3 (n = 36) | 0.000 | 0.821 | 0.898 | 0.922 | not evaluated |
| Significant vs keyword | - | yes | yes | yes | - |
| Separable from BM25 | - | - | no | no | - |
| Abstains on unanswerable (runtime KB, of 9) | 9 | 3 | 0 | 0 | - |
| Planner compatibility (procedure in hospital category, NL) | fails | NL ok, H15 fails | best | best | - |
| Tool latency p50 (excl. encoding) | 10.965 ms | 11.605 ms | 11.663 ms + encoding | 11.937 ms + encoding | - |
| Encoding per lookup as implemented | 0 | 0 | up to 579.99 ms (hospital docs) | same | more |
| Memory | baseline | +FTS index per call | +~266 MiB process | same | more |
| New dependencies | none | none (SQLite FTS5) | onnxruntime, tokenizers, model files | same | + reranker model |
| Operational complexity | lowest | low | vector cache + model lifecycle | highest of evaluated | not justified |
| Determinism | yes | yes (ties by id) | yes (1 thread) | yes | - |

## Evidence for BM25

- Keyword fails the planner's natural phrasings: runtime-KB NL Hit@3 0.100 vs bm25
  1.000; benchmark NL R@3 0.000 vs 0.821; the live planner's 18 lookups (reconstructed) 0/18 vs 16/18.
- It is statistically indistinguishable from dense and hybrid on both corpora, with no new dependency, ~1 ms extra.
- It is already implemented, tested and selectable; rollback is one environment variable.

## Evidence against BM25

- **Loses keyword's implicit abstention** (6/9 unanswerable lookups return records), including
  `hip replacement` -> knee record, presented by the tool as "matching" (W12). This is a safety-relevant regression.
- Misses procedure-in-hospital-category queries (H15) that dense/hybrid catch.
- Rebuilds the FTS index per lookup: 160.749 ms p50 on the airport category.
- Actual planner query text is unknown; the advantage on real traffic is inferred, not measured.

## Why not dense or hybrid now

Not separable from BM25 on 40 + 36 queries; requires new native dependencies, a document-vector cache (today's
code would encode all category documents on every lookup: hospital 579.99 ms, treatment 87.79 ms, doctor 188.86 ms, accommodation 417.38 ms, visa 106.23 ms), and cannot serve the
airport category as implemented. They abstain even less than BM25 (9/9 return). Reranking: no evidence of need.

## Statistical uncertainty

Holm-adjusted p for bm25 vs hybrid: 0.2652 (runtime KB), 0.1848 (benchmark).
All queries are AI-authored. A hybrid advantage of a few points is plausible and unproven.

## Required implementation changes (none made in this cycle)

- **IC-1 (blocking)**: for ranked strategies, stop calling results "matching". Say they are ranked candidates
  sharing at least one query word, that the planner must check each record matches the requested procedure and
  place, and report how many query words each result contains. Add W12-style tests that the message changes.
- **IC-2 (recommended)**: a deterministic procedure-consistency check between the user's requested treatment and the
  proposed `treatment_name` (W12 gap), or an explicit owner acceptance that the approval pause is the guard.
- **IC-3 (optional)**: cache the FTS index per category (airport latency).
- **IC-4**: set `GOWELL_KB_RETRIEVAL=bm25` in the deployment configuration only after IC-1 and LC-1.

## Rollback

Unset `GOWELL_KB_RETRIEVAL` (or set `keyword`): the unchanged production path. No data migration is involved.

## If the owner declines

Option F applies: keep keyword and run LC-1 with `GOWELL_KB_TRACE=terms` under both strategies to obtain the real
planner query distribution - the missing experiment.
