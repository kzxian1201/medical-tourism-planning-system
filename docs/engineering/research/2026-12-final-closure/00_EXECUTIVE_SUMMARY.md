# 00 — Executive summary: final data governance, RAG and engineering closure (2026-12-04)

**Branch:** `overhaul/2026-11` at HEAD `1aea18b`. Nothing was committed or pushed.
**Scope:** this package records only the delta to the previous package. It references `docs/engineering/research/2026-12-final-engineering-completion/`, whose 39 manifest hashes were re-verified intact before work began.

## Final decision

**`ENGINEERING_CLOSED_LIVE_VALIDATION_PENDING`** (doc 14).

All local engineering and governance work is complete and tested. Live model, judge and LangSmith validation remain blocked by external authorisation, not by any engineering defect.

## What changed in this sprint

| Area | Result | Doc |
|---|---|---|
| Gleneagles | `GLENEAGLES_RUNTIME_STATUS = EXCLUDED_PENDING_RIGHTS_CLEARANCE`. All 3 records are excluded by id and by name, from every strategy and every runtime reader. A query naming Gleneagles returns nothing, and no other provider is substituted. They are not reclassified as PROHIBITED. | 02 |
| Record-level governance (owner decision 2026-12-04) | 6,667 KB records reviewed. **0 remain runtime-eligible.** No seed record establishes origin, claim support and usage rights, so all are quarantined, not deleted. KPJ stays PROHIBITED; the doctor category stays withheld. | 03 |
| Cross-Encoder | **Executed.** Model `cross-encoder/ms-marco-MiniLM-L6-v2` at revision `233902d2`, Apache-2.0, 91.7 MB, ONNX sha256 verified. BM25→CE top 10 scores natural-language nDCG@3 0.944 against BM25 0.785, a significant gain. It is not significantly better than Hybrid (0.918). Cost is 0.8–1.4 s per lookup. Decision: **DEFER**. | 05 |
| RAG runtime | **BM25 unchanged.** | 06 |
| Fallback | Invalid structured output now **never** falls back; before, it could take one verified fallback. No model is VERIFIED for any role. `LIVE_COMPATIBILITY = NOT_RUN_OWNER_AUTHORIZATION_REQUIRED`. | 07 |
| LangSmith | **Defect found and fixed.** Captured at the real HTTP boundary on the SDK's default batched path, run names, tags and the `serialized` prompt manifest carried sensitive text past the existing redaction. These are now redacted or dropped. 21 new tests, including a negative control. | 08 |
| Judge, Agent, Whole-System | Offline only. Judge precedence is tested directly. Scripted scenarios: 27/27 PASS plus 3/3 security scenarios. No live result exists. | 09, 10 |
| Regression | **Backend:** 3477 passed, 16 skipped, 0 failed. **Frontend:** 340/340. **TypeScript:** 0 errors. **Build:** 11/11 pages. **Contract:** no drift. | 12 |

## Functional consequence to note

With no eligible seed record, the live planner receives **no knowledge-base evidence**:
- every lookup returns PARTIAL, with a "withheld by data governance" note;
- catalogue match, IC-2 knowledge-base place evidence and budget seed ranges are all empty.

Demo mode is unaffected, because its scenario is synthetic and calls no tool. No data was fabricated to compensate (doc 03 §4).

## Evidence classes used

- INTEGRATION_TEST with scripted models.
- LOCAL_MODEL_EVALUATION: bi-encoder and cross-encoder, run on local files.
- Deterministic computation.
- An offline HTTP capture.

**Not used anywhere:** live LLM calls, Groq calls, LangSmith uploads, Firebase.
