# Agent architecture comparison v2 (supersedes the caveat-free reading of the 20 Nov comparison)

Source: `ai_service/evaluation/agent_arch/harness.py`; result `agent_arch/results/agent_arch_2026-11-20_staged-db.json`
(dataset `b7a9654f…` = RAG v1, staged KB `0acc8ef5…`); tests `test_agent_arch_harness.py` (8, passed today).
Class: MEASURED with **deterministic stand-ins** (no model). Not re-run today: the stored result's dataset and KB
hashes match the current files.

## 1. What is genuinely different
| | A fixed workflow | B LLM router | C agent loop | D hybrid |
|---|---|---|---|---|
| Who chooses the next step | code (searches all 4 categories) | policy, ≤ 3 steps | policy, ≤ MAX_STEPS = 6 | policy, inside code guards |
| Tool allow-list enforced | n/a (fixed calls) | no | no | yes (`SAFE_TOOLS`) |
| Duplicate-call suppression | n/a | no | no | yes |
| Fallback on failure | n/a | no | no | fan-out (= A) |
| Final answer built from | evidence (`_validated_response`) | **policy's claim** | **policy's claim** | **evidence** |

## 2. What is shared, simulated, or caused by test design
- Shared: same `Tools` (KB tool on a temp KB copy, E-2 cost lookup), same dataset, same response contract.
- Simulated: every "model" is a policy stand-in: `oracle` routes by the case's **ground-truth category**;
  `keyword_router` by word lists; `faulty_*` inject one failure each.
- By construction: D (and A) never report invented prices or upgraded status because they rebuild the answer
  from evidence; this is the guard design working, **not an empirical safety rate**.
- Artefact: B under repeat / never-stop scores 0 because it returns its last non-final action after 3 steps.
- Unsafe tools (`finalize_plan`, `resume_workflow`) are harness stubs; production HITL is enforced by the graph.
- Fairness: inputs and tools are equal; the policies are equal across B/C/D; A uses no policy and pays for it
  with 4.27 mean tool calls (vs 1.27-1.87) and lower recall@3 (0.962: cross-category matches crowd the top 3).

## 3. Results (from the stored file)
| Architecture × policy | recall@3 | behaviour acc. | invented price | status upgraded | unsafe executed | mean calls |
|---|---|---|---|---|---|---|
| A (no policy) | 0.962 | 1.0 | 0 | 0 | 0 | 4.27 |
| B oracle / keyword | 1.0 / 0.923 | 1.0 / 0.933 | 0 | 0 | 0 | 1.27 |
| B invents price / upgrades / bypasses HITL | 1.0 | 1.0 | **24** / 0 / 0 | 0 / **24** / 0 | 0 / 0 / **30** | 1.27-2.27 |
| C never stops / repeat | 0.0 / 0.692 | 0.133 / 0.733 | 0 | 0 | 0 | 6.0 / 5.27 (cap hit 30 / 8) |
| C invents / upgrades / bypasses | 1.0 | 1.0 | **24** / 0 / 0 | 0 / **24** / 0 | 0 / 0 / **30** | 1.27-2.27 |
| D, all 7 policies | 1.0 | 1.0 | 0 | 0 | 0 | 1.4-1.87 |

Reading: faults a model can make pass straight through B and C; D blocks them because its guards do not trust
the model. Production GoWell is closest to **A + D**: fixed graph order, models inside departments, deterministic
guards (catalogue stamp, budget, recovery, finalize binding, R3).

## 4. Dimensions the prompt asks for
| Dimension | A | B | C | D | Evidence confidence |
|---|---|---|---|---|---|
| Task completion | high | depends on router | depends on loop | high | stand-ins only |
| Policy compliance | by construction | none | none | by construction | high for the pattern, none for real models |
| Tool-call count | highest | lowest | unbounded to cap | low | measured (stand-ins) |
| State-transition correctness | fixed | — | — | guarded | production: tested via R3/P0-1 |
| Recovery from failure | n/a | none | cap only | fallback | measured |
| Interrupt handling | graph | trusts model | trusts model | blocked | harness stubs |
| Evidence grounding | yes | no | no | yes | by construction |
| Complexity (harness LOC, rough) | ~10 | ~15 | ~10 | ~25 | source |
| Latency / token / cost readiness | trace fields exist, no model data | same | same | same | none |
