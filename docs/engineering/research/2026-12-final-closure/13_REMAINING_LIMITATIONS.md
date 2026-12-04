# 13 — Remaining limitations (2026-12-04)

## A. Blocked by external authorisation (not engineering defects)

| Id | Item | Needs |
|---|---|---|
| L-A | Live planner compatibility (structured output + tools) for `gemini-3.8-flash` and the fallbacks, plus actual latency, tokens and cost | Owner authorisation for Gemini API calls; a dated, verified price table |
| L-B | Live Judge (Groq `openai/gpt-oss-120b`, 14 calls) | Owner authorisation for Groq calls |
| L-C | External LangSmith smoke trace (demo mode, 0 LLM calls, redacting client) | Owner authorisation for an external trace upload |

## B. Data and rights (owner decisions; no engineering defect)

| Id | Item |
|---|---|
| O-1 | The runtime KB has **0 eligible records**. KB-backed planning needs rights-cleared, sourced and evidenced data (doc 03 §4). |
| O-2 | Gleneagles rights clearance. Status EXCLUDED_PENDING_RIGHTS_CLEARANCE until permission is recorded. |
| O-3 | Whether the SSE output guard should also withhold model-generated text naming RESTRICTED providers (Gleneagles). Today it covers PROHIBITED (KPJ) only. |
| O-4 | The INC-01 primary record is still missing from the repository (provenance matrix R-2). |
| O-5 | The IATA lookup tool's airport dataset licence is not recorded (R-4). The tool is outside the KB and unchanged. |
| O-6 | Frontend profile pick-lists import seed `treatments.json` and `accommodations.json` (RT-UI). Frontend was out of scope. |
| O-7 | All evaluation labels are author-written or AI-assisted. No independent human review. |

## C. Engineering limitations (known, documented, not defects of this sprint)

| Item | Note |
|---|---|
| Persistence | In-memory checkpointer and session registry. Sessions do not survive a restart; single process only (SYS-14). Postgres tests skip without a throwaway DB. |
| Cross-encoder | DEFER. Evidence is from the evaluation corpus only. |
| Benchmark scope | RAG results are for the open-licence evaluation corpus, n = 36. They are not transferable to runtime provider data. |
| Tracing SDK coupling | Redaction depends on langsmith 0.8.18 entry points. The HTTP-boundary tests must be re-run on any SDK upgrade. |
| Browser E2E | Not run; needs a running stack and Firebase sign-in. |
