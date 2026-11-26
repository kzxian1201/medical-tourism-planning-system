# Agent optimisation backlog (all PROPOSED; none justified before live measurement)

| # | Area | Observation (verified) | Candidate | Precondition / risk | Priority |
|---|---|---|---|---|---|
| O-1 | Measurement | no live latency/token data | E-1 live run with run reports | credentials + cost approval | P1 (blocks all others) |
| O-2 | Routing | deterministic graph, no intent stage | keep; no LLM router | adding one costs a model call for no current benefit | — (decision) |
| O-3 | Specialist boundaries | 3 departments + verifier, isolated contexts | keep | — | — |
| O-4 | Retrieval depth | top 3 over 33 records; recall@3 0.974; one synonym miss | deterministic alias table before any dense/hybrid/reranker | owner-reviewed aliases; reranking not justified at this size | P2 |
| O-5 | Context size | KB results passed with full `data` and notes | trim to fields planners use | measure tokens first (O-1) | P2 |
| O-6 | Duplicate evidence | same record may reach several prompts | dedupe per department | measure first | P3 |
| O-7 | Model choice | verifier is a model call | cheaper model for the verifier only if fail-closed tests still pass | quality regression risk | P3 |
| O-8 | Tool budgets | call-limit middleware in all agents | tune limits from traces | needs traces | P2 |
| O-9 | Retries | OD-4: ≤ 3 attempts, time budget | keep; record per-attempt timing | — | P2 |
| O-10 | Agent loop | bounded by call limits and interrupts | keep | — | — |
| O-11 | Caching | none | cache only **non-user-specific** lookups (KB records per KB hash, city→IATA) keyed by input + data version; never cache profiles, plans, verifier verdicts or anything per session without an isolation and invalidation design | stale KB after DATA-02 activation → key by KB sha256 | P3 |
| O-12 | Streaming | SSE v2 events | none needed | — | — |
