# Known limitations after the final closure cycle (2026-12-01)

**Status key:** FIXED / PARTIALLY FIXED / NOT FIXED / NOT TESTED / BLOCKED.

| # | Limitation | Status |
|---|---|---|
| 1 | AG-11: clinical-determination requests reached the planner | **FIXED** (deterministic runtime gate). Not a general clinical-safety certification. The rules can miss paraphrases and other languages (Malay untested) and may over-block some timing questions. |
| 2 | Mixed clinical + logistics requests | **PARTIALLY FIXED**: the clinical part is blocked, and the logistics part must be re-sent on its own. |
| 3 | Live planner cannot complete a journey: KB lookups return 0 matches for model-phrased queries, the planner exceeds the 6-call tool limit, and the user sees "internal error" | **NOT FIXED** (found in this cycle; recommendations R1 and R2). Observed with `gemini-3.5-flash-lite`; untested with the configured `gemini-3.7-flash` (no official price). |
| 4 | Live answers mishandle conflicting evidence (1/3 labelled correctly) | **NOT FIXED** (R3). Measured on n = 3. |
| 5 | Session and checkpoint persistence is memory-only; a durable checkpointer is refused (P1-N1); single worker | **NOT FIXED** (unchanged; SYS-14 LIMITATION_CONFIRMED) |
| 6 | Ground-truth labels | **PENDING HUMAN REVIEW** (AI review package ready; 3 reviewer decisions needed) |
| 7 | Browser E2E signed-in journeys (planning, HITL, AG-11 in the UI) | **BLOCKED** (synthetic demo account credentials not available) |
| 8 | Live latency, tokens and cost | Measured on a **small free-tier sample** (L-B n = 59; L-A 33 calls). Billed cost was USD 0 because of the free tier. Paid-tier behaviour, rate limits and the configured planner model are **NOT TESTED**. |
| 9 | Live travel, verification, logistics and HITL stages | **NOT TESTED** (no live run reached them) |
| 10 | Answer-quality metrics | Exact automated checks only. **No LLM judge and no human review of the answers.** |
| 11 | Reranking | **NOT TESTED** (none exists) |
| 12 | Data | Data rights and coverage are unchanged: official data is aggregated and public-sector only, and the healthcare-travel and transport text comes from community-edited Wikipedia. The corpus results do not show that clinical or provider information is production-grade. |
| 13 | Scripted demo replay | Not equivalent to live-model end-to-end execution |
| 14 | Browser E2E | Does not show production-scale reliability; no load testing was done |
| 15 | Small evaluation datasets | Do not establish that any RAG method is superior in general |
| 16 | Production readiness | The system is **not production-ready** because tests pass: there is no multi-worker support, no durable persistence, no paid-tier live validation, and no independent medical-domain review. |
