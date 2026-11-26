# Agent performance, routing and cost optimisation

Principle: optimise the measured bottleneck. **GoWell has no real latency, token or cost measurements yet**
(17 run reports, all scripted: 0 model calls, median 7 ms; KB lookups ~5 ms in the 20 Nov benchmark). Every
statement below about where time or tokens go is a hypothesis to be measured, not a result.

## E1. Latency decomposition (what to measure, not what it is)
| Stage | GoWell implementation | Likely cost driver | Measurement | Optimisation if confirmed | Trade-off |
|---|---|---|---|---|---|
| Context preparation | deterministic (profile, prompt build) | negligible | node `ms` | — | — |
| Intent / routing | fixed graph (no LLM router) | none | — | none needed | — |
| Retrieval | SQLite substring lookup | ~5 ms measured offline | tool span | none needed at 33 records | — |
| External tools | flights, weather, web search (live mode) | network | tool spans | parallel calls, caching per session | freshness |
| LLM reasoning | 3 planners + verifier, each a `create_agent` loop (call limits) | **expected dominant** | `model_calls`, node `ms`, tokens | smaller model for verifier/simple steps; fewer loop turns; cache identical calls | quality, fail-closed verifier must stay |
| Validation | deterministic | negligible | node `ms` | — | — |
| HITL pauses | human time | not system latency | — | report separately | — |

## E2. Routing options
| Option | Fit for GoWell | Assessment |
|---|---|---|
| Rule / code routing (current) | fixed medical → travel → logistics order | correct choice: zero latency, auditable, matches HITL |
| Prompt classification | not needed: no open-ended intents | adds a model call for no gain |
| Structured LLM routing | only if new task types arrive | defer |
| Retrieval-assisted classification | no intent corpus | not justified |
| Fine-tuned classifier | no labelled intent data | not justified |
Agent-harness evidence: an LLM router without deterministic guards passes faults through (20 Nov harness).
"JEV" (from earlier notes): **unresolved term**; no official product or model could be identified; not used.

## E3. Context and token budget (candidates, to verify with live run reports)
- Keep per-department context isolation (already in place).
- Measure tool-result size passed to planners (KB results include full `data` dicts and notes); trim to fields
  the planner uses if tokens prove significant.
- Deterministic replacements already in place: budget, dates, recovery, catalogue, finalize guard; the verifier
  is the main remaining model call that could run on a cheaper model, but only if its fail-closed tests hold.

## E4. Fine-tuning vs RAG (decision framework for GoWell)
| Need | Use | GoWell status |
|---|---|---|
| Changing business facts with provenance (hospitals, prices, visa rules) | retrieval over curated data | yes: KB (keyword lookup) |
| Stable output format | structured output + validation | yes |
| Specialised behaviour with ≥ hundreds of high-quality labelled examples and a measured gap over prompting | fine-tuning | **no data, no measured gap: not justified** |

## E5. Top-K, reranking, retrieval depth
Objective: smallest K that meets the recall target with acceptable downstream answers. GoWell: top 3, 33
curated records, recall@3 = 1.0 on a near-ceiling dataset; dense, hybrid, reranking or dynamic K are **not
justified** until a larger or less name-like corpus exists (the 17 Nov 30-case dataset shows the real gap is
synonyms/variants: deterministic aliases first).

## E6. Layered hallucination control (what exists)
Data provenance (DATA-02 staged, DATA-06 status) → strict retrieval → structured output → deterministic
business rules → fail-closed verifier → HITL approval → run reports. Not guarantees: temperature 0, JSON-schema
validity, LLM-as-judge verdicts and retrieval scores do not establish truth; 100 % accuracy cannot be promised.
The goal is that unsupported output is never presented as verified (E-4 labels, DATA-06 status, unknown ≠ 0).

Next measurable step: one authorised live run (E-1) to obtain per-node `ms`, `model_calls` and tokens, then
decide; no optimisation work is justified before that.
