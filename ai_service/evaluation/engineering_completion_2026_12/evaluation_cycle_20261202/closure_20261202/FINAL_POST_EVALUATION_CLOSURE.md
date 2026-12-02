# Final post-evaluation closure

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (`CHANGE_MANIFEST.json`) |
| Evidence class | Summary of this closure |
| Live calls | 0 |
| Commits / pushes / deployments | 0 / 0 / 0 |


## Completion criteria

| # | Criterion | Status |
|---|---|---|
| 1 | IC-1 deterministic implementation + passing tests | **Done**: 33 passed / 0 failed / 0 skipped (2.0 s) |
| 2 | IC-2 explicit recommendation | **Done**: accept approval pause as documented limitation (location, accessibility) for current scope; implement before pilot |
| 3 | BM25 readiness on actual runtime evidence | **Done offline** (real tool, real graph, scripted model); live not run |
| 4 | Complete backend regression recorded | 3109 passed / 0 failed / 16 skipped (221.2 s) |
| 5 | ADR ready for approval | `ADR_RAG_RETRIEVAL_METHOD.md` (v2) |
| 6 | Live + signed-in E2E prerequisites explicit | `LIVE_EVALUATION_EXECUTION_READINESS.md`, `E2E_REMAINING_COVERAGE.md` |
| 7 | Manifests verify | see `SHA256_MANIFEST.json` (verified by this builder) |

## Evidence classes

- Verified runtime code behaviour (deterministic tests on the real tool / graph): IC-1 tests, W01-W12.
- Offline retrieval evaluation: RKB-PQ before/after (real tool code path, precomputed dense vectors).
- Historical live results: 1 Dec only. Newly executed live results: **none**.
- Unverified assumptions: live planner behaviour after IC-1; real planner query distribution; current pricing and
  model availability.

## Owner decisions required

1. ADR v2: approve BM25 as default - now, conditional on LC-1 (recommended), or decline.
2. IC-2: accept the documented limitation for clinic location and accessibility (or order IC-2a/IC-2b now).
3. Live LC-A/LC-B: authorise two runs (130 calls, USD 1.50 each, flash-lite, trace=terms) with fresh authorisation
   files and a confirmed price.
4. Signed-in E2E: create the synthetic `gowell-my-demo` account and provide its credentials at run time.
5. Note: the configured planner `gemini-3.7-flash` remains unpriced and unused.
