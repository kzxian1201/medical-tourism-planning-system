# 00 — Executive summary: final engineering, RAG methodology and evaluation completion (2026-12-04)

**Decision:** **ENGINEERING-CLOSED — LIVE VALIDATION PENDING.** Not production-ready (doc 14).

**Constraints held:**
- No live API, Firebase, external trace, model download, commit or push.
- Runtime retrieval, graph, API, SSE contract, frontend and README unchanged.

## 1. What this sprint did

| Area | Result | Evidence class |
|---|---|---|
| RAG ablation | 6 first-stage methods (production keyword, exact token overlap, TF-IDF, BM25, dense, hybrid); recall@5/10/20/50; nDCG@3/5; keyword-zero diagnosis; label-quality flags. The runtime functions reproduce the frozen benchmark 41/41 | LOCAL_MODEL_EVALUATION |
| Reranking | Two-stage harness: oracle headroom; bi-encoder rescoring diagnostic; cross-encoder hook, candidate export and scorer prepared (not run, no local model) | LOCAL_MODEL_EVALUATION / NOT_RUN |
| Redaction | **Defect fixed:** the external-trace client exported exception messages verbatim. Now class name only; non-identifier payload keys are no longer listed. New end-to-end offline test through the real tracer and SDK client, plus a negative control | UNIT_TEST + INTEGRATION_TEST |
| Fallback | Re-verified; travel no-fallback decision recorded and guarded | UNIT_TEST |
| Performance | p90 added; mock benchmark re-run | MOCK_EVALUATION |
| Regression | Backend 3361 / 0 failed / 16 skipped (unchanged); frontend 340/340; tsc 0; build OK; contract OK | UNIT + INTEGRATION |

## 2. The owner's thirteen questions

**1. Which RAG method is best on the current dataset, and why?**
- **Hybrid** (RRF of BM25 + MiniLM dense): nDCG@3 **0.918**, MRR@3 0.931 on natural-language queries.
- BM25 and dense fail on different queries: exact terms on travel guidance, paraphrase on institutional facts. Fusion keeps either's hit.
- Only HYBRID > BM25 on natural-language queries is supported beyond noise: +0.133, 95% interval [0.032, 0.241]. On agent-style keyword queries the gain is +0.031, with an interval that includes 0. (doc 02)

**2. Does reranking materially improve quality?**
- **Not measured with a real reranker.** No cross-encoder is available locally.
- **Headroom:** a perfect reranker over the top 10 would lift BM25 0.785 → 1.000, but hybrid only 0.918 → 0.989.
- The only second stage measured, bi-encoder rescoring, helps BM25 (+0.100) and **hurts hybrid** (−0.068: 8 queries degraded, 3 improved). (doc 03)

**3. Is it worth the latency and cost?**
- **Not justified now. Decision: DEFER.**
- The corpus categories are tiny (1–8 records, apart from airports), and the first stage already reaches recall@10 ≥ 0.97.
- A cross-encoder would add a model and a runtime dependency. Its benefit is unmeasured.

**4. Why is keyword retrieval zero?**
- It is the **strict-AND production rule given natural-language questions.**
- Every NL query contains words the target chunk lacks: 220 absent words such as *how* and *many*, plus 53 terms with punctuation attached (`2024?`). 0/36 queries can match.
- On keyword-style queries the same tool scores 0.813. Not a defect; not changed. (doc 02 §4)

**5. Which retrieval architecture should the runtime keep?**
- **BM25, top 3, with the governance and IC-1 filters. No dense, hybrid or reranker yet.**
- Hybrid's significant gain is on natural-language queries, but the runtime receives agent-written keyword queries.
- It would also add an encoder dependency, and it is unmeasured on the runtime knowledge base. (doc 04)

**6. Does multi-model fallback work, and when?**
- It is **implemented and offline-tested**: medical and logistics planners; one switch, on attempt 3 of the OD-4 budget, after infrastructure failures only, to a VERIFIED model, never after visible output.
- It **cannot activate today**: no model is VERIFIED for the planner's structured-output-plus-tools call. It has **never executed live**.
- Travel has no fallback by design: it makes a single, recoverable attempt. (doc 05)

**7. What is the status of LangSmith?**
- **SDK:** 0.8.18, patched for all known advisories. The upstream repository is archived.
- **Tracing:** off by default, behind a five-condition gate, with structural redaction (fixed today for errors).
- **No external trace has ever been sent or received.** Integration-ready, not operational. (doc 06)

**8. What was tested with real models versus mocks?**
- **Real (local):** the MiniLM bi-encoder, through precomputed vectors.
- **Real LLM:** nothing in this sprint. The only historical live record is 1 Dec, an older model and code, with no valid structured plan.
- **Mock:** every agent, system, fallback, judge-path and performance result. (docs 07–10)

**9. How reliable is the agent workflow under the current evaluation?**
- 16/16 agent and 14/14 system scenarios pass (one is a confirmed persistence limitation). 12/12 invariants hold. No coverage gaps.
- This measures the **gates and contracts under scripted models**, not live planning quality. (docs 08, 09)

**10. Component tests vs scenario tests vs true end-to-end?**
- **Component (unit):** one function or policy in isolation, e.g. `fallback_policy.decide`, redaction functions.
- **Scenario (integration):** the real app, graph, guards and SSE in process, with scripted models (AG-*, SYS-*).
- **End to end:** browser, real authentication, real models and a durable store. **Not performed.**

**11. Measured latency, tokens and cost?**
- **Mock journey:** p50 211 ms / p90 265 ms / p95 266 ms (n = 30, one machine; 332 ms p50 on 3 Dec).
- **Retrieval:** BM25 1.4 ms per query on the evaluation corpus; 23 ms on the 6,632-record airport category.
- **Bi-encoder rescoring:** 0.01–0.05 ms.
- **Tokens, cost, LLM latency, TTFT:** **unknown.** Instrumented, never measured. (doc 10)

**12. What prevents production deployment?**
- Durable persistence and multi-worker correctness.
- Real authentication E2E.
- Live provider compatibility and live planning.
- Real cost data.
- Monitoring.
- Data rights: no approved publisher; Gleneagles-named records unresolved.
- Medical and independent review. (doc 13 §1)

**13. What can legitimately be claimed in an interview?**

*Can claim:*
- I built and tested a LangGraph multi-agent planner with human-in-the-loop gates, intent sovereignty, a retry budget and a policy-gated call-time model fallback.
- I ran a fair, reproducible retrieval ablation: the runtime functions reproduce the benchmark, there are bootstrap intervals, an oracle reranking ceiling, and a diagnosed keyword baseline.
- I chose *not* to ship hybrid search or a reranker, with measured reasons.
- I found and fixed a trace-redaction bypass with an end-to-end test.
- I kept a strict line between mock, local-model and live evidence.

*Cannot claim:*
- Production readiness.
- Live LLM accuracy or planning quality.
- A working fallback in production.
- Operational LangSmith tracing.
- Independent or human-validated evaluation.
- Cost per task.

## 3. Documents

| Doc | Topic |
|---|---|
| 01 | Baseline and change inventory |
| 02 | RAG method comparison |
| 03 | Reranking ablation |
| 04 | Runtime recommendation |
| 05 | Registry and fallback |
| 06 | LangSmith and observability |
| 07 | Judge |
| 08 | Agent evaluation |
| 09 | Whole system |
| 10 | Latency, tokens, cost |
| 11 | Data governance |
| 12 | Regression |
| 13 | Limitations and authorisation |
| 14 | Closure |

Hashes are in `MANIFEST.sha256`.
