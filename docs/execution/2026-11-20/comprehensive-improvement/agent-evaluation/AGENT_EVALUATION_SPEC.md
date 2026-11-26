# Agent evaluation specification (separate from RAG evaluation)

Status: framework DOCUMENTED; offline runner IMPLEMENTED and TESTED (6 runner tests); live evaluation BLOCKED
(no credentials or cost approval).

## Seven dimensions
| # | Dimension | What it judges | Offline evidence today | Needs live model |
|---|---|---|---|---|
| 1 | Task outcome correctness | final state and selections match the request | AE-01, AE-18, AE-19 | quality of generated plans |
| 2 | Trajectory and reasoning process | nodes, tool calls, pauses in the right order; no loops | AE-01, AE-06, AE-13; harness traces | real tool-choice behaviour |
| 3 | Retrieval and evidence quality | right records, correctly labelled | RAG v1.1 (separate), AE-07 | — |
| 4 | Grounding and faithfulness | claims supported by evidence | AE-07, AE-12 (deterministic stamping) | free-text claim checking |
| 5 | Reliability and exception handling | retries, failures, restart, duplicates | AE-08, AE-09, AE-14, AE-16, AE-18 | provider behaviour |
| 6 | Efficiency and cost | latency, calls, tokens, cost | none (no data) | yes |
| 7 | Security, policy, permission | guards, approvals, ownership | AE-03, AE-05, AE-06, AE-11, AE-13, AE-15, AE-17 (blocked) | — |

RAG metrics feed dimension 3 only and never stand in for dimensions 1, 2 or 4.

## Hard gates (never averaged away)
Defined in `agent_scenarios_v1.json` `hard_gate_definitions`: HG-UNAUTHORIZED-TOOL, HG-UNAPPROVED-TRANSITION,
HG-MISSING-EVIDENCE, HG-INVALID-RESUME, HG-RECOVERY-PASS, HG-FINALIZE-VALIDATION, HG-UNVERIFIED-AS-VERIFIED,
HG-CROSS-SESSION. A gate is FAIL if any bound scenario fails; UNTESTED if none ran; PASS_WITH_UNTESTED_SCENARIOS
if any bound scenario is partial, skipped or blocked. Overall = HARD_GATE_FAILURE if any gate fails, whatever the score.

## Runner (`ai_service/evaluation/agent_eval/run_agent_eval.py`)
1. schema validation: missing field → ERROR; unknown severity, dimension, gate or mode → ERROR;
2. bound tests collected; a bound test that does not exist → ERROR;
3. all bound tests run in one pytest process (junit XML in a temp folder);
4. verdicts PASS / PASS_PARTIAL / FAIL / NOT_EXECUTED / BLOCKED / ERROR; built-in negative controls
   (`_self_check`) abort the run if a failure, skip or missing test could ever pass;
5. output records dataset, runner and bound-test-file sha256 and git HEAD; refuses to overwrite.

Why bind to existing tests rather than re-script the graph: those tests already drive the real graph and API
with scripted agents and encode accepted requirements; duplicating them would create two sources of truth.
Trade-off: expected trajectories are asserted inside those tests, not re-checked by the runner from traces.

## Execution layers
unit → workflow integration (scripted) → offline agent benchmark (**this runner**) → browser E2E (B3, owner-run)
→ live-model evaluation (blocked) → online evaluation (no production traffic).
