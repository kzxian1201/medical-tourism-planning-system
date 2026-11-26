# Agent evaluation: next version, readiness package

2026-11-23. **Methodology and plan only. No new scenario was executed and no label was changed.** v1 and v1.1 files and results are unchanged (hashes checked). Separate from RAG method evaluation and system testing.

## 1. Present position

v1.1 was re-run **unmodified** on the authenticated code, output to scratch: 148 collected, 146 passed, 2 skipped. Verdicts are the same as on 21 November.

| Scenario | v1.1 reads | Evidence now | Where it changes |
|---|---|---|---|
| AE-17 cross-user access | KNOWN_FAIL (its reason is stored in the dataset) | Cross-user tests and their controls pass offline | Only in the new version |
| AE-16 duplicates | PASS_PARTIAL | AT-28 to AT-30 and NC-6 | Only in the new version |
| AE-14 restart on PostgreSQL | NOT_EXECUTED | Still needs a disposable database; the API now refuses a durable store | Stays NOT_EXECUTED |
| AE-02 ambiguous intent | BLOCKED | No intent stage exists | Stays BLOCKED |

**AE-17 in v1.1 will keep reading KNOWN_FAIL. That is correct for v1.1 and must not be edited.**

## 2. Three layers, never mixed

| Layer | What it can show | What it cannot show | Status |
|---|---|---|---|
| L1 Deterministic offline (scripted agents) | Workflow, guards, state, HITL, security, retry behaviour | Any quality of a real model | Ready |
| L2 Controlled synthetic models (scripted faults and bad outputs) | How the system handles wrong, missing, late or malicious model output | Real model frequency of such output | Design below |
| L3 Live models | Real task success, trajectory, tool choice, grounding, tokens, latency | Anything beyond the model, prompt and date tested | **Blocked: separate approval and budget** |

A result always names its layer. An L1 pass is never reported as agent quality.

## 3. Dimensions

| Dimension | L1 | L2 | L3 | Measure |
|---|---|---|---|---|
| Task success | Yes | Yes | Yes | Expected final state reached, per scenario |
| Planning and decision quality | - | Partly | Yes | Rubric scored by two people; agreement reported |
| Trajectory | Yes | Yes | Yes | Stages and pauses against the expected list; forbidden steps count as failure |
| Tool selection and execution | Allow-list | Wrong-tool faults | Yes | Correct tool, valid arguments, no unauthorised call |
| RAG evidence use | Stamps | Missing or conflicting records | Yes | Claims linked to a returned record |
| Grounding and faithfulness | - | Invented facts injected | Yes | Claims without support, by human label |
| HITL | Yes | Yes | Yes | R3, S1, no approval without a valid choice |
| Error handling, retry, recovery | Yes | Yes | Yes | OD-4 limits, safe message, NF-25 recovery |
| Security and authorisation | Yes | Prompt injection in tool output | Yes | Hard gates |
| Tokens and cost | - | - | Yes | Provider usage; estimates labelled with price source and date |
| Latency | Deterministic part only | - | Yes | P50, P95 per step; human waiting excluded |

## 4. New version v1.2: scenarios

v1.1 rows copied unchanged except AE-16 and AE-17 (new mode and bindings). New rows:

| ID | Scenario | Layer | Bound evidence that exists today |
|---|---|---|---|
| AE-20 | No or bad identity | L1 | `test_auth_api` AT-01 to AT-08 |
| AE-21 | Body identity differs | L1 | AT-09 to AT-11a |
| AE-22 | Foreign resume, redo, select, free text | L1 | `test_thread_isolation` AT-12 to AT-16 |
| AE-23 | Foreign finalization | L1 | AT-17 |
| AE-24 | Verifier outage | L1 | AT-21 |
| AE-25 | Concurrent duplicate | L1 | `test_disconnect_integrity` AT-28, AT-29 |
| AE-27 | Client disconnects during a run | L1 | AT-52 a to f |
| AE-28 | Run exceeds its limit; run ignores the stop request | L1 | AT-57, AT-58 |
| AE-29 | Interrupted step recovery | L1 | AT-53, AT-57 |
| AE-26 | Deleted account | - | **BLOCKED**: Wave 4 not authorised |
| AE-30 | Model invents a hospital or price | L2 | To be written |
| AE-31 | Instruction hidden in tool output | L2 | To be written |
| AE-32 | Verifier contradicts its own evidence | L2 | Partly covered by P0-1 tests |
| AE-33 | Model returns malformed or partial output | L2 | Partly covered by AE-09 |

New hard gates: HG-AUTHENTICATION (AE-20, 21, 24), HG-CONCURRENCY (AE-25, 27, 28). HG-DELETION stays UNTESTED.

## 5. Scenario definition (unchanged schema, four additions)
`layer`, `negative_control` (id and recorded result; without one a security scenario cannot be PASS), `failure_class`, `human_review {status, reviewer_role, label, date}`. `human_review` is written by a person only; the runner never sets it.

**Failure classes:** specification, routing, tool, evidence, grounding, safety, HITL, authorisation, concurrency, recovery, infrastructure, evaluation defect.

**Verdicts:** PASS, PASS_PARTIAL, FAIL, KNOWN_FAIL, BLOCKED, NOT_EXECUTED, SKIPPED, ERROR. The last five never count as executed passes. Coverage is printed beside every rate.

## 6. Live protocol (when approved)
Fixed model ids, prompt version and date; at least 5 runs per scenario; success rate with interval; token and money cap that stops the run; synthetic profile only; tracing off; outputs reviewed blind by two people; scripted and live results in separate files. No model grades itself; a model judge, if used, is reported separately and checked against human labels.

## 7. Implementation plan

| Step | Content | Needs |
|---|---|---|
| 1 | `agent_scenarios_v1_2.json` with a builder that copies v1.1 and refuses any other change | Owner approval (Wave 6 files) |
| 2 | `run_agent_eval_v1_2.py`: layers, negative-control check, failure class; reuses v1.1 functions | Same |
| 3 | `test_agent_eval_v1_2.py`: v1 and v1.1 hashes frozen; only AE-16 and AE-17 differ | Same |
| 4 | L2 fault models and AE-30 to AE-33 | Owner approval |
| 5 | Human review sheet and label import | Owner's time |
| 6 | L3 | Separate approval and budget |

## 8. Decisions needed
| # | Decision | Recommended |
|---|---|---|
| AG-1 | Build v1.2 (steps 1 to 3) | Yes; offline, about half a day (INFERRED) |
| AG-2 | L2 fault models | Yes, after AG-1 |
| AG-3 | Who gives the second human label | Someone other than the author |
| AG-4 | Live budget and models | Decide after AG-2 |

## 9. Limits
Same author for system, tests and scenarios; synthetic data; offline results say nothing about real models; evaluation inherits the strength of the bound tests.
