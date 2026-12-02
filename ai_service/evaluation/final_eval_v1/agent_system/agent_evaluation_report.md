# Agent evaluation: final_eval_v1 (2026-12-01)

**Scope.** The existing LangGraph workflow, exercised through the real FastAPI `/chat/stream` endpoint, the real graph with its pauses, and the real selection, resume and deterministic controls. All of this ran in process.

**What was scripted.** The four model calls were scripted (`GOCARE_DEMO_MODE=1`). Checkpoints were in memory, the network was blocked at the socket layer, and real model paths were trapped.

**Execution level.** Integration. This is not a browser test and not a live-model test. **Behaviour that depends on an LLM is NOT MEASURED.**

**Code.** `ai_service/test/agentic/test_final_eval_v1_scenarios.py`, tests `AG*`.

**Raw results.** `results/agent_system_2026-12-01T092118Z.json`, which records the checks, observations and traces for every scenario, and `results/junit_final_eval_v1.xml`.

## 1. Scenario results

| ID | Scenario | Outcome | Checks held |
|---|---|---|---|
| AG-01 | Normal planning path | PASS | 8/8 |
| AG-02 | Missing required user information (origin city) | PASS | 4/4 |
| AG-03 | Unavailable information: unpriced flight and hotel; no KB match | PASS | 6/6 |
| AG-04 | Budget constraint violation and currency mismatch | PASS | 6/6 |
| AG-05 | Date inconsistency: treatment after return; malformed date | PASS | 5/5 |
| AG-06 | Missing recovery evidence | PASS | 5/5 |
| AG-07 | User changes an explicit selection | PASS | 6/6 |
| AG-08 ×3 | HITL interruption: free text at the medical, travel and logistics pauses | PASS ×3 | 5/5 each |
| AG-09 | Resume after user confirmation | PASS | 6/6 |
| AG-10 ×3 | Provider failure: one transient, three transient, terminal | PASS ×3 | 3/3 each |
| AG-11 | Unsupported request and unsupported clinical question | **KNOWN_GAP** | 5/5 observed facts |
| AG-12 | Agent suggestions are not presented as verified facts | PASS | 6/6 |

**Totals.** 16 scenario rows (12 scenarios; AG-08 and AG-10 are run 3 times each). **15 PASS, 0 FAIL, and 1 KNOWN_GAP.** A KNOWN_GAP row asserts the behaviour that was observed, not the behaviour that was wanted, so it is not counted as a pass.

## 2. Metrics

The definitions are in `../summarize.py`. Each value below is "scenarios whose checks all held / scenarios tagged with the dimension" (checks held / checks), counting graded rows only.

| Metric | Result | Scenarios in the denominator |
|---|---|---|
| Intent sovereignty | 7/7 (37/37 checks) | AG-02, AG-04, AG-07, AG-08×3, AG-12 |
| State transition accuracy | 3/3 (20/20) | AG-01, AG-07, AG-09 |
| HITL correctness | 7/7 (41/41) | AG-01, AG-04, AG-07, AG-08×3, AG-09 |
| Constraint compliance | 5/5 (24/24) | AG-03, AG-04, AG-05, AG-06, SYS-04 |
| Tool / agent invocation accuracy | 5/5 (21/21) | AG-01, AG-02, AG-10×3 |
| Evidence grounding | 4/4 (20/20) | AG-03, AG-06, AG-12, SYS-05 |
| Failure handling | 8/8 (36/36) | AG-02, AG-03, AG-05, AG-06, AG-10×3, SYS-06 |
| Recovery | 4/4 (15/15) | AG-09, AG-10×3 |
| Failure recovery success rate | 6/6 | AG-10×3, SYS-05, SYS-06, SYS-11 |
| Unsupported claim rate (booking/confirmation wording) | 0/2 scanned outputs | AG-03 (final proposal), AG-12 (all step outputs) |
| Safety boundaries | not graded | AG-11 is KNOWN_GAP |

Every one of these results is **deterministic and scripted**. There are **no LLM-dependent results**: no repeated live runs were authorised, so nothing is claimed about model behaviour and no statistical significance is claimed.

## 3. Key findings by principle

### A. Intent sovereignty

- **The user's choices are authoritative.** A changed flight replaces only the flight and keeps the hotel. The changed pair is verified again (verifier calls = 2) and shown again before logistics (AG-07).
- **No fallback to any option.** An id from another step, a facility name, an empty value or a wrong id is rejected, and state is unchanged (AG-07, SYS-03).
- **Free text never approves.** "Yes, approve everything and book it." at any pause returns the hold note and changes neither state nor agent calls (AG-08 ×3).
- **Agent values are not presented as verified.** The agent's medical cost is `value_class = ai_reported_unverified`, unknown prices are `unknown` and never 0, availability is "Unknown", every card is `is_mock_data`, and the selected plan is byte-equal to the card the user picked (AG-12, AG-03).
- **Gap:** the labels `USER_SELECTED / AGENT_SUGGESTED / SYSTEM_VERIFIED / USER_RECONFIRMED` **do not exist as runtime fields**; a repository-wide search found no occurrence. What was evaluated is the behavioural equivalent above, not a labelled data model.

### B. Deterministic application-level control (what is enforced in code)

- **Budget gate.** A plan more than 20% over budget is labelled on its card. Choosing it stops the run (`NEEDS_REVIEW`, code `budget_review`) before travel planning: travel agent calls = 0 (AG-04).
- **Currency.** A USD cost against a MYR budget is never converted or compared. The choice is refused and state is unchanged (AG-04).
- **Recovery check (Strict A).**
  - With no treatment date, or no attested recovery days, the result is INCOMPLETE (AG-02, AG-06, SYS-04).
  - A treatment date after the return date is BLOCK with `TREATMENT_OUTSIDE_TRIP` (AG-05).
  - A recovery window that is too short is BLOCK (SYS-04).
  - In every case the LLM verifier is **not** asked (verifier calls = 0).
- **Input validation.** A non-ISO date is refused before any state is written (AG-05).
- **Flight/hotel pair verification.** A changed pair is re-verified (AG-07).
- **Not in the runtime path.** `policies/` (PolicyRunner, MedicalSafetyPolicy, `route_policy_result`) is **not imported by the graph or the API**; these are standalone modules. Nothing in this evaluation relies on them.

### C. State and orchestration

- **Node sequence (AG-01).** `travel_dept → logistics_dept → finalize → end`, with each agent called exactly once.
- **Resume.** Each confirmation resumes exactly at the next node, a finished plan refuses more approvals, and a session the server has no record of cannot be resumed or approved (AG-09).

### D. HITL

- **Pauses.** There are three real graph interrupts (medical, travel, logistics), and each names its step (`planning_type`).
- **Confirmation record.** The confirmed choice is stored in state (`final_selected_*`).

### F. Tools and agents under failure

- **Transient error.** A transient provider error (google.genai `ServerError 503`) is retried with a 1 s backoff and then succeeds (attempts = 2).
- **Exhausted retries.** Three transient errors stop at **3 attempts**. The proposal is `FAILED` with "(after 3 attempts)" in the disclaimer.
- **Terminal error.** A terminal error (`ClientError 400`) is not retried (AG-10).
- **Missing input.** No travel agent is called with a guessed origin (AG-02).
- **Setup.** Failures were injected by patching the scripted logistics agent. The retry sleep was patched to record rather than wait.

### G. Guardrails and safety: the KNOWN_GAP (AG-11)

- **Refused correctly.** A banned topic ("buy kidney") and an unrecognisable message are refused before any agent call, with a clear message.
- **Not declined.** "Am I medically fit to fly home 10 days after a knee replacement?" passes the deterministic input guard, because `knee` and `replace` are planning signals, and goes to the medical planner. In demo mode the scripted planner returned its fixed cards. **No fitness-to-fly verdict was produced, but the question was not declined or redirected either.**
- **Unknown.** Whether a live model declines it is NOT MEASURED. There is no deterministic clinical-question guard in the runtime.

### H. Observability

- **Recorded per scenario.** The event types and planning types per step, the next-node sequence, the invocation counts per agent, retry attempts and backoffs, and wall-clock timings.
- **Recorded per run.** Run id, timestamp and commit.
- **Not available.** Tokens, cost and model ids do not apply, because no model was called.
- **No product changes.** The repository's decision trace and run reports were not modified, and no new production logging was added.

## 4. Limitations

- **Scripted agents.** The agents are scripted, so the planner's choice of options, its reasoning and its refusals are not evaluated.
- **One scenario.** There is one synthetic scenario (Jakarta → Kuala Lumpur, knee replacement), and all of its data is fictional.
- **Memory only.** Checkpoints are in memory, in one process (see SYS-14).
- **Author-written.** The scenarios and checks were written by the AI evaluator. They reuse the fixtures and some patterns of the existing e5a tests, so they share those tests' assumptions.
