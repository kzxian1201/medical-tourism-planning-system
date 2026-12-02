# Context, token and agent-performance baseline (2026-12-01)

This is a measured baseline, not a refactor. Every number below comes from the live result files: `live_llm_results.json`, `live/results/agent_live/live_pass_results.json` and `live/results/live_rag_2026-12-01T103047Z.json`.

## What is measurable today

| Context layer | Measured value | Source |
|---|---|---|
| System + conversation + agent state + tool schemas (medical planner, first call) | 2,681–2,696 input tokens per first planner call (L01, L02, L07) | L-A model rows |
| Tool context growth | About +90 to +125 input tokens per extra planner turn (one KB tool round trip with an empty result): 2,696 → 2,811 → 2,938 → … → 3,301 over 7 calls | L-A model rows |
| Planner output per turn | 22–66 tokens (tool-call messages) | L-A |
| RAG context (L-B prompt) | N = 3 chunks: mean 938 input tokens; N = 5: 1,450; N = 8: 2,126. That is about 200–230 tokens per chunk on top of a ~250-token instruction and schema | L-B |
| Final answer (L-B) | 4,939 output tokens over 59 answers (about 84 per answer); thinking tokens reported as 0 at `thinking_level=low` | L-B |
| Retrieved chunks per answer | 5 (N = 5); 1.0 relevant chunk cited per answerable question (18/18 cited one relevant chunk) | L-B |
| Tool calls per run | Live L01: 7 KB calls in runs 1 and 2, **all returning 0 matches** (18 lookups across the pass), ended by the app's 6-call tool limit | L-A, app log |
| Cost-guard reservation vs actual | Input bound 22,658 tokens per planner call vs about 2,700 actual (about 8.4× over-reservation by design: bytes bound tokens, plus a 4,096-token overhead) | L-A cost-guard ledger |
| Confirmed user choices across transitions | Preserved in offline scripted runs (AG-07, AG-12, SYS-09). **Live: NOT MEASURED** (no live run reached a selection) | agent_system_rerun |
| Per-node latency (live) | NOT MEASURED (not recorded by the harness). L-B end-to-end answer latency: P50 1,252 ms, P95 6,997 ms (n = 59) | L-B |

## Findings

1. **Repeated tool calls are the main measured waste.** The live planner spent 7 calls (about 20,000 input tokens per run) on KB lookups that all returned nothing, and then failed. The cause is the strict all-terms substring match of `medical_knowledge_base` against model-phrased queries. The offline benchmark predicted this: A_R0 Hit@3 is 0.000 on natural-language queries.
2. **RAG context is not the bottleneck.** Answer quality on answerable questions was 18/18 at N = 5. N = 8 added about 680 input tokens per request with no gain on this sample (8/9 vs 7/7).
3. **Near-duplicate chunks.** The 16 state-level bed chunks share one template. BM25 ranks them above the national totals (FAC-04, SVC-01), which shows chunk similarity cutting ranking quality. Hybrid mitigates it.
4. **Transcript and state duplication.** Not observed as a cost driver at this scale. The prompt grows only by tool round trips.
5. **Tool-output size.** The KB tool returns full provenance and verification fields per hit. In the live runs all results were empty, so the cost of large results was **not measured**.

## Recommendations (justified by the evidence above; not implemented in this cycle)

| # | Recommendation | Evidence |
|---|---|---|
| R1 | Make KB lookups by the planner robust to model phrasing. Options: retrieve with the measured hybrid or BM25 path for planner-issued queries, or return a "no match; stop searching" signal the planner respects. Then re-run L01 | L-A 18/18 zero-match lookups; offline A_R0 nl Hit@3 0.000 vs hybrid 0.972 |
| R2 | Map `ToolCallLimitExceededError` to a specific user message ("the knowledge base had no matching records") instead of "internal error" | L-A L01 runs 1–2 |
| R3 | Add an explicit conflict check to the answer step: compare cited values across chunks before answering | L-B conflict answerability 1/3 (FRS-02 picked 2005 silently) |
| R4 | Use N = 5 as the RAG context default on this corpus | K-sweep + L-B N sweep |

No JEV, fine-tuning or new routing model is proposed.
