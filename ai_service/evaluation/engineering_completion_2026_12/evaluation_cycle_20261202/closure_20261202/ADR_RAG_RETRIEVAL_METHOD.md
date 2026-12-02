# ADR: knowledge-base retrieval method (v2, post IC-1)

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (`CHANGE_MANIFEST.json`) |
| Evidence class | Decision record - PROPOSED, awaiting owner approval |
| Supersedes | `../ADR_RAG_RETRIEVAL_METHOD.md` (2 Dec, kept unchanged as the pre-fix record) |
| Status | PROPOSED. Production default unchanged (keyword). |


## Decision proposed

**B. Adopt BM25** as the runtime default (`GOWELL_KB_RETRIEVAL=bm25` in deployment configuration). Conditions from
v1: IC-1 - **done** (deterministic, tested); IC-2 - recommendation to accept the approval pause as a documented
limitation for location and accessibility (`IC2_INTENT_SOVEREIGNTY_DECISION.md`); LC-1 live confirmation - prepared,
not run. Dense / hybrid / reranker: not now.

## Evidence

| | Keyword | BM25 | Dense | Hybrid |
|---|---|---|---|---|
| Held-out nDCG@3 after IC-1 | 0.668 | 0.943 | 0.937 | 0.988 |
| Incompatible treatment records returned after IC-1 | 0 | 0 | 0 | 0 |
| Unanswerable lookups returning records after IC-1 (of 9) | 0 | 4 | 7 | 7 |
| Runtime availability | yes | yes | no encoder | no encoder |

Keyword vs BM25 Holm p 0.001; BM25 vs hybrid 0.2374 (not separable).
Benchmark corpus (2 Dec, unaffected by IC-1, which acts only on KB category `treatment`): NL R@3 keyword 0.000 vs bm25 0.821.

## Approval options for the owner

1. **Approve B now** (default switches after the next deployment configuration change), live LC-1 afterwards as confirmation.
2. **Approve B conditional on LC-1** (recommended): run LC-A/LC-B live, switch only if bm25 is not worse on real planner queries.
3. Decline: keep keyword (option F); LC-1 still recommended to measure real planner queries.

## Rollback

Unset `GOWELL_KB_RETRIEVAL`. IC-1 stays active under keyword (it can only remove incompatible records).
