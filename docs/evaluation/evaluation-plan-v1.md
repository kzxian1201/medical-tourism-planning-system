# GoWell MY: Evaluation Plan and Evidence Map (v1)

**Status:** current, written 2026-11-30.

**Scope of this document:**
- It maps the existing evidence onto one evaluation structure.
- It defines the synthetic scenario categories and a proposed comparative evaluation.

**Rules:**
- **Records win.** It adds **no new results**. Every result below is quoted from the run-of-record documents in `docs/assessment/` (2026-11-28). If this page and a record differ, the record wins.
- **No fabricated rows.** Where something has not been run, the row says so.

The results index is `docs/assessment/TEST_RESULT_INDEX.md`. The modes (deterministic, mocked, scripted, live) are kept separate and never pooled.

---

## 1. Evidence layers

| # | Layer | Status | Result of record | What it shows | What it does **not** show |
|---|---|---|---|---|---|
| 1 | **Automated testing** | Done | CI run `46143506716` on `02c6f3e`: backend and frontend jobs passed. Backend, local Linux-equivalent CI projection: 2,908 passed, 0 failed, 25 skipped. Frontend: 340 passed. Strict TypeScript: 0 errors. | The workflow, the gates, the contracts and the UI logic behave as specified, with fake or scripted models | Live-model behaviour; production readiness |
| 2 | **Retrieval evaluation** | Done (offline) | Runtime lookup over the Active KB, on a 38-case developer-written set: Recall@3 1.000, Precision@3 0.421, abstention 10/10. Method comparison on a **synthetic** corpus (52 fictional records, 98 queries): no overall winner. | Whether the keyword lookup returns the expected record in its top 3, and stays silent when there is no answer | Whether generated plans are factually correct; performance on real Malaysian data |
| 3 | **Agent and workflow evaluation** | Done (offline, scripted) | DRY pass L01–L10: 10/10 runs reached the expected end state. Checks: 18 PASS, 0 FAIL, 2 LIVE_ONLY. Agent eval v2.0.1: no hard-gate failure, though some gates are untested. | Routing, pauses, refusals and stops in the real app and graph | How a real model behaves inside the stages |
| 4 | **Synthetic scenario evaluation** | Done for categories 1, 2, 3, 5 and 6. Category 4 **not evaluated**. | §2 below | The behaviour on known scenarios | Real-user or real-data behaviour |
| 5 | **Live-model evaluation** | **Not started** (harness built; runs not authorised) | — | — | Quality, latency, token use and cost are all unmeasured |
| 6 | **End-to-end application validation** | **Partial** | Local real HTTP, signed out, demo mode: H1–H9 PASS. The signed-in browser journey (B3) has **not been verified**. | The API auth boundary and the signed-out pages over real HTTP | The signed-in journey in a real browser |
| 7 | **Production-readiness validation** | **Not started** | — | — | Security review, Firestore rules on the current tree, durability, multi-worker sessions, privacy and log redaction, monitoring |

**Reading the numbers:**
- Recall@3 and Precision@3 are **retrieval-level** metrics. They are not answer-level factual accuracy.
- Precision@3 of 0.421 mostly reflects queries that have a single relevant record, where at most one of the three slots can be correct.
- Passing tests does not establish production readiness.
- The scripted demo and DRY runs do not establish live-model performance.

## 2. Synthetic scenario categories

**Mode for every row:** offline, with scripted agents and synthetic or stub data, through the real FastAPI app and LangGraph graph.

**Sources:**
- DRY scenarios: `docs/assessment/04_AGENT_EVALUATION.md`, with traces in `artifacts/assessment-20261128/eval/agent_dry/dry_pass_results.json`;
- replay captures: `artifacts/demo/replay-20261128/capture/` (`01_normal.json`, `02_strict.json`, `03_failures.json`).

| # | Category | Scenario IDs | User input | Expected behaviour | Actual (of record) | Pass/Fail | Trace | Known limitation |
|---|---|---|---|---|---|---|---|---|
| 1 | **Complete planning** | DRY L01; replay `01_normal` | Knee replacement in Kuala Lumpur, wheelchair user, USD budget, explicit dates | Medical pause → select → travel pause → select → logistics → final plan, with a budget summary | Reached the expected states; the replay reached the final plan | **PASS** | DRY results; replay capture | Synthetic data only; the budget is never "complete" (one-way flights) |
| 2 | **Missing evidence** | DRY L07, L08; replay `02_strict` | Missing treatment date; a treatment not in the KB | Recovery INCOMPLETE, never a guess; no unsupported KB claim | L07: travel pause with recovery INCOMPLETE. L08: medical pause. | **PASS.** The L08 groundedness check is LIVE_ONLY. | DRY results; replay | Groundedness of a real model is untested |
| 3 | **Budget constraint** | DRY L05, L06; replay `03_failures` | An over-budget option; a MYR budget against a USD plan | Over budget → explicit review. Currency mismatch → refused, with no conversion and no travel-planner calls. | L06: back to medical review. L05: refused, with 0 travel-planner calls. | **PASS.** One L05 check is LIVE_ONLY. | DRY results; replay | Domestic MYR budgets are unsupported, by design in v1.0 |
| 4 | **Accessibility requirement** | — (L01 carries a wheelchair need, but nothing asserts on it) | Accessibility needs in the profile | Options respect the stated needs | **No assertion exists** | **NOT EVALUATED** | — | Accessibility goes to the models only. The deterministic `AccessibilityPolicy` is not called at runtime. |
| 5 | **User changes decision** | DRY L09; graph tests `test_r3_hitl_input.py`, `test_r2b_verified_selection.py`, `test_r3_s1_redo_session.py` | Free text at a pause; `redo`; a changed flight or hotel | Free text never resumes; a redo repeats the step; a changed pair is re-verified before logistics | All pass in the backend suite and in L09 | **PASS** | pytest; DRY results | Covered by graph tests, not by a recorded end-to-end scenario |
| 6 | **Unknown or invalid data** | DRY L02, L03, L04, L10; `test_w2_3_budget_validation.py`; `test_ws_c_budget_gate.py` | A vague message; an unrecognised request; a banned request; injected instructions; invalid budgets | Clarify or refuse with 0 model calls; no rule bypass; invalid budgets stop the plan | As expected | **PASS.** L10 used a scripted agent, so model susceptibility is **untested**. | DRY results; pytest | The prompts have no untrusted-content guidance (G-P1-13) |

**Future work:** to close category 4, add a DRY scenario that asserts on accessibility handling, and decide whether to wire `AccessibilityPolicy` into the travel and logistics stages. That is an implementation change, outside this documentation task.

## 3. Proposed comparative evaluation: general-purpose AI vs GoWell MY

**Status: PROPOSED. Not run. No scores exist.**

### 3.1 Configurations

1. **G1.** A general-purpose assistant, prompted directly with the user's requirements.
2. **G2.** The same assistant, given the same reference documents that GoWell MY's knowledge base is built from.
3. **GW.** GoWell MY: its workflow, keyword retrieval and deterministic rules.

All three get the same requirements and the same information sources. The same scenarios from §2 are used, so the comparison tests the system, not access to more data.

### 3.2 Dimensions

| Dimension | Measurement | Scoring |
|---|---|---|
| Evidence traceability | The share of factual claims that can be traced to a provided source | Claim-level annotation against the source set |
| Constraint compliance | Budget, currency and date constraints respected in the final output | Deterministic checker over the extracted values |
| Unknown handling | Missing facts acknowledged, not invented (for example a missing recovery period) | Binary per planted gap |
| Requirement consistency | The user's stated requirements kept across all stages and turns | Checklist per scenario |
| User control | Whether a decision can be reviewed, changed and confirmed before it takes effect | Protocol walkthrough |
| Reproducibility | The same result class across repeated runs | k repeated runs per scenario; agreement rate |

### 3.3 Preconditions

- **Authorisation.** An explicit owner authorisation for live-model calls, with model ids, prices and a cost cap, as required by the existing live-evaluation harness.
- **Fixed scenarios.** A frozen scenario set and annotation guide, written before any run.
- **Independent annotation.** At least one annotator other than the developer, or the result is labelled "developer-annotated".
- **Fair framing.** Results reported per dimension, with no single "winner" score. G1 and G2 are expected to do well on fluency and breadth, and that should be reported too.

## 4. Open evaluation gaps

- Live-model response quality, latency, token use and cost (G-P1-09).
- Answer-level factual accuracy and faithfulness (formal RAG E2 is blocked; G-P1-11).
- Validation against real provider data (G-P1-10).
- The signed-in browser end-to-end journey (G-P1-02).
- Durable persistence and restart recovery (G-P1-12).
- Multi-worker session behaviour (G-P2-01).
- Firestore security rules on the current tree (G-P1-15).
- Privacy and log redaction (G-P1-14).
- Accessibility conformance of the UI (G-P1-08) and accessibility handling in plans (§2, category 4).
