# 03 — Runtime fallback and reliability

**Labels:** runtime fallback is IMPLEMENTED and TESTED OFFLINE, and **wired into the planner attempts**. It is **inactive in practice**: no candidate is VERIFIED, so every attempt uses the primary. NOT VERIFIED WITH A LIVE PROVIDER.

## Three separate capabilities

| Capability | Where | When |
|---|---|---|
| Model registration | `model_registry.py` | Static facts and evidence |
| Construction-time fallback | `models_factory.get_model` | The primary cannot be *built*. Logged as `CONSTRUCTION-TIME fallback … not a call-time fallback` |
| Runtime (call-time) fallback | `graph/runtime_fallback.py` + `graph/fallback_policy.py`, called by `medical_subgraph` and `logistics_subgraph` | A call fails at runtime and the OD-4 budget grants another attempt |

## How the runtime fallback works

1. The OD-4 reservation node counts the attempt; this is unchanged. Before calling the agent, the planner node asks `RoleAgents.for_attempt(ledger)` which agent this attempt should use.
2. `fallback_policy.decide` applies these rules:

   | Situation | Model used |
   |---|---|
   | Attempts 1 and 2 | Always the primary |
   | Attempt 3, after an **infrastructure** failure on attempt 2 (connect, read timeout, disconnect, HTTP 408, HTTP 5xx, rate limit, ambiguous 429, own timeout) | May use **one** fallback, only if it is VERIFIED for the role |
   | Semantic, evidence, business or safety outcomes (treatment or city mismatch, no options, invalid budget, prohibited provider, budget exhausted) | **Never** switches; these are terminal under OD-4 anyway |
   | Any failure, while partial output could have been shown to the user | Never switches: blocked |
   | Any failure, when the cost budget is exhausted | Never switches: blocked |
   | Any failure, after one fallback has been used | Never switches again |

3. The fallback agent is built **lazily** by `models_factory.build_specific_model`. It refuses an unregistered or non-selectable model. Its metadata carries `gowell_runtime_fallback` and `gowell_fallback_reason`. If the build fails, the attempt stays on the primary (`fallback_build_failed`).
4. The attempt then runs exactly once under the same deadline. Its output passes the same parsing, intent, prohibited-provider, city and budget checks, and it stays AGENT_SUGGESTED.
5. When a fallback is used, the ledger's `RetryRecord.fallback` records the attempt, both models, the reason, the category and the elapsed time. The decision trace shows it as `retry_detail.<op>.fallback_applied`, and the run report marks the model call `runtime_fallback=true`.
6. When every eligible attempt fails, the user sees the existing controlled, recoverable error. There is no 4th attempt (`test_R6`, `test_R16`).

**Off switches:**
- `GOWELL_RUNTIME_FALLBACK=0` (kill switch);
- `GOWELL_PIN_MODELS=1` (live evaluation must stay attributable);
- demo mode.

**Travel** makes a single attempt (`test_R19`) and has no fallback. The verifier, curator and auditor have no call-time fallback.

## No retry multiplication

- The SDK makes 1 HTTP attempt per call (`test_R20`, `test_R22`).
- There is no `ModelRetryMiddleware` and no LangGraph `RetryPolicy`.
- The fallback adds no attempt: it only changes which agent the OD-4-granted attempt calls.
- Maximum per operation: 3 attempts and 1 model switch. The 420 s total budget still applies.

## Streaming safety (sprint §2.4)

- Department model tokens are never forwarded to SSE (`main.top_level_node` filter). A failed planner attempt therefore cannot have shown partial output, and a fallback attempt cannot append to or contradict visible text.
- `fallback_policy.DEPARTMENT_TOKENS_USER_VISIBLE=False` is kept in step with `main` by a test. If it ever becomes true, switching is blocked (`blocked_partial_output_visible`).
- Tokens outside the departments are still streamed. Stage, status and tool events are unchanged. The SSE schema is unchanged; the frontend tests (340/340) and the contract check pass.
- Streaming errors end in an `ErrorEvent` with a user-safe message and never in a success:
  - `SYS-11` (provider outage);
  - `test_E2E_09_an_agent_failure_never_ends_as_a_success`;
  - `test_failed_attempt_leaves_no_partial_content_for_the_retry`.

## Tests

`test_runtime_fallback_20261203.py` contains 19 tests:
- **Through the real graph with scripted agents:**
  - 2 infrastructure failures, then a VERIFIED fallback on attempt 3 (same input, 3 attempts in total, ledger records it);
  - no VERIFIED candidate, so the primary is used 3 times and fails closed;
  - a terminal 400 never switches.
- **Unit:** the decision table, the disabled and build-failure paths, partial-output blocking, the enablement switches, `mark_fallback`, the trace, and the builder refusing deprecated or unregistered models.
- **Wiring:** a check that both planner subgraphs are wired.

**Existing suites passing unchanged** (2 deliberate assertion updates, listed below):
- OD-4 `test_od4_retry_budget.py`;
- the sprint tests 01–15, including CostGuard refusing an unpriced fallback (test 07);
- the semantic and business never-fallback tests (09–10);
- the USER_SELECTED isolation test (11).

**Deliberate assertion updates:**

| Test | Change | Why |
|---|---|---|
| `test_reliability_sprint_20261203.py::test_12` | `RUNTIME_FALLBACK_ENABLED is False` → `RUNTIME_FALLBACK_WIRED is True` | The feature now exists; the test's other assertions still prove the gate blocks when output may be visible |
| `test_runtime_fallback` test fixture | Patches `planner_agents`, not the agents' builders | — |

These are not weakened assertions: they assert the new, stricter behaviour.
