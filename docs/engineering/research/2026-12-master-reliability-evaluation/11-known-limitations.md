# 11 — Known limitations

## Model and provider

1. **No model is VERIFIED for the planner call shape** (structured output combined with tools). The runtime fallback is therefore wired but cannot activate, and the primary `gemini-3.8-flash` has never been called by this project. The only live planner evidence (1 Dec, `gemini-3.5-flash-lite`) produced no valid structured plan.
2. **Groq `openai/gpt-oss-120b` structured output is UNVERIFIED.** Groq's integration echoes the requested model name, so the evaluator's actual model stays `UNKNOWN`.
3. **Gemini `actual_model`** comes from the server's `model_version` through the integration. That it reports the routed-to model is inferred from the API reference, not observed live.
4. **Neither provider integration exposes a provider response ID.** `response_id` is null.

## Reliability

5. **Travel makes a single attempt and has no fallback.** Neither the verifier nor the curator has a call-time fallback.
6. **Invalid structured output is TERMINAL under OD-4,** so it gets no retry and no fallback. Changing that is an owner decision.
7. **Sessions use in-memory checkpointing in this configuration** (SYS-14, LIMITATION_CONFIRMED). The Postgres checkpointer is not live-verified, and there is no multi-worker deployment.

## Observability

8. **Paused nodes have no end time in the run report** (`GraphInterrupt`). Travel and logistics node latency is missing.
9. **External tracing has never been exercised.** The LangSmith SDK repository was archived on 2026-11-11, so future advisories need watching.
10. **No prices are configured.** Every cost is `unpriced` or `NOT_AVAILABLE` until the owner supplies a dated price table.

## Evaluation

11. **Agent and system scenarios use scripted agents.** They prove gates, state and SSE, not model planning quality.
12. **The RAG corpus is small** (41 queries, 101 chunks), its labels are author-written, and the reranker was not run. It is not the runtime knowledge base.
13. **The independent evaluation datasets are SYNTHETIC and author-labelled.** The 14/14 and 36/36 agreements are consistency checks. The LLM-judge path has only been exercised with a MOCK judge. There was no independent human review.
14. **Performance figures are mock and come from one machine.** True cold start, live model latency, TTFT and tokens were not measured.
15. **No browser, Firebase or signed-in end-to-end run** happened in this sprint.

## Repository

16. **Everything is uncommitted** on `overhaul/2026-11`. CI has not run on these changes.
