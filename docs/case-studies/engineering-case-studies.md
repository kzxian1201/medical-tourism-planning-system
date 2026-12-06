# Engineering case studies

> **Written mid-November 2026.** Each case study describes the code at that date. Since then, **case study 8's gap has been closed**: Firebase ID-token verification and per-user session ownership are implemented and tested offline (`../assessment/06_SECURITY_PRIVACY_PERSISTENCE.md` §1). That also resolves the session-ownership limitation noted in case study 2. The current status is in `../assessment/09_GAP_REGISTER_AND_READINESS.md`. Two later changes also apply. Knowledge-base retrieval now uses BM25 by default, with keyword lookup as an option. A PostgreSQL-backed session registry exists, tested only on a local throwaway database. See the README, sections 3 and 5.

Eight evidence-backed case studies from GoWell MY (code name GoCare), November 2026. Each cites the
tests or records behind it. No performance, accuracy, cost or business-impact figures are claimed beyond
what the cited evidence measures. All evidence is offline (deterministic, mocked or scripted) unless
stated otherwise; no live-model evaluation has been run.

---

## 1. A fixed workflow instead of an autonomous agent

**Problem.** The first version used one LangChain `AgentExecutor` that chose the next tool for up to 40
iterations. Medical travel has a safety-relevant order (treatment before flights; flights before local
logistics), and a model choosing that order was hard to test or explain.

**Decision.** A LangGraph `StateGraph` with three departments in a fixed order. Routing is plain code
(`route_after_medical`, `route_after_travel`, `route_after_logistics`); each department contains one LLM
planner with structured output and an allow-listed set of read-only tools (`docs/adr/ADR-001-agentic-workflow.md`).

**Alternatives.** A supervisor agent routing between specialists; a single agent with all tools.
Both make the order a model decision and multiply hand-offs.

**Implementation.** `graph/graph.py`; per-department subgraphs; `test_agent_tool_permissions.py` pins
which tools each agent may have (no database write tool).

**Evidence.** `test_graph_flow.py` (every route); `test_r7a_logistics_routing.py`; `test_e5a_workflow.py`
(the whole journey through the real API with scripted agents and outbound network refused).

**Trade-offs.** Less flexible: a request that does not fit the three-step shape is not handled
creatively. Every new route needs code and a test.

**Limitations.** The routing is not an intent classifier; the input guard is a keyword list.

**Next.** Keep the order fixed; add measured live-model evaluation of each planner (E-1).

---

## 2. Human-in-the-loop pauses that cannot be bypassed

**Problem.** Pauses before travel, logistics and finalize existed, but free text sent while a step was
waiting resumed the graph, and unknown option ids could fall through to a default. A stray message could
approve a plan.

**Decision.** Only structured choices move a paused plan: `select` with an id that belongs to the paused
step, or `redo` of a known step. Free text holds the pause and writes nothing (R3). A redo for a session
the server has no record of is rejected (S1).

**Alternatives.** Interpreting free text as approval with an LLM; accepting names as selectors. Both are
ambiguous (two hospitals can share a name) and untestable as a guarantee.

**Implementation.** `main.py` `_prepare_stream_input`, `_select`, `_redo`; frontend card ids computed by
the same rule as the backend (`frontend/lib/planView.ts`).

**Evidence.** `test_r3_hitl_input.py` (101 collected tests: free text at each pause, unknown, duplicated
and other-step ids, names as selectors, double submits), `test_r3_s1_redo_session.py`, and the frontend
`r3a_card_ids.test.mjs`. In a browser, B3 checks the decoded resume request (owner-reported 8/8).

**Trade-offs.** The user must click; typing "yes" does nothing. That is deliberate.

**Limitations.** Session ownership is not checked: anyone with a session id could make valid choices
(case 8).

---

## 3. A verifier that fails closed

**Problem.** The travel verifier is an LLM. In the baseline, an error, a timeout or a malformed answer
left the plan ACTIVE and offered the unverified flight and hotel for approval. A verdict could also be
reused after the user changed the hotel.

**Decision.** Anything other than an accepted PASS is not a pass: errors, timeouts, unusable output and
unserialisable input become INCOMPLETE; a PASS is bound to the exact flight and hotel it verified, and a
changed pair is verified again; finalize refuses a plan without such a PASS, whatever path reached it.

**Alternatives.** Retrying until a PASS (hides failures); trusting the last verdict (stale).

**Implementation.** `graph/subgraphs/travel_subgraph.py`, `graph/graph.py` (`is_pass_for`, finalize
guard), verifier deadline (P01-S4).

**Evidence.** `test_w2_known_gaps.py::test_verifier_crash_does_not_count_as_a_pass`,
`test_s6b2b_verifier_input.py` (I3–I5), `test_p01_s4_timeout.py`, `test_r2b_verified_selection.py`,
`test_p01_reapproval_and_finalize.py`.

**Trade-offs.** More stops for review when the model or network is flaky.

**Limitations.** The quality of the verifier's judgement on live data is not measured. In demo mode the
verifier is a deterministic stub.

---

## 4. Budget correctness: unknown is not zero, and currencies are not mixed

**Problem.** Totals treated missing prices as 0 and added amounts in different currencies, so a plan could
look "within budget" while its main costs were unknown. Separately, the medical step treated a budget of
0, a negative budget or unreadable text as "no budget", and silently skipped the check when the budget
and cost currencies differed (W2-3).

**Decision.** E-2: unknown costs stay unknown and there is no total when a core cost is missing;
currencies are kept apart and only stated currencies count; `within_budget` is true, false or unknown.
W2-3: a separate validation layer classifies the profile budget as absent, valid or invalid. An invalid
budget stops the medical step before any model call and asks for a fix; a currency mismatch stops the
plan (owner decision: block) with a message naming both currencies.

**Alternatives.** Converting currencies with a live rate API (adds a dependency, provenance and failure
mode; deferred); warning and continuing on a mismatch (rejected by the owner).

**Implementation.** `tools/calculate_budget_tool.py`; `graph/subgraphs/medical_subgraph.py`
(`validate_budget`); the stop reaches the UI as a medical budget prompt, not the travel template.
The E-2 reading (`budget_ceiling`) was left unchanged, and a test pins it.

**Evidence.** `test_e22_budget_lite.py` (72), `test_e21_currency_evidence.py`; W2-3: the four strict
xfails in `test_w2_known_gaps.py` now pass with unchanged assertions, plus
`test_w2_3_budget_validation.py` (52) and `frontend/test/w2_3_budget_stop.test.mjs` (5).

**Trade-offs.** A user with a budget in MYR must re-enter it in USD when costs are in USD.

**Limitations.** No exchange rates; the profile form itself still accepts 0. W2-3 is not yet owner-accepted.

---

## 5. Recovery dates decided by code, not by the model

**Problem.** Whether the trip leaves enough recovery time after treatment was left to prompts, and the
code fell back to trip length when the treatment date was missing.

**Decision.** "Strict A": available days = return date − the user's explicit treatment date; required
days must be attested by the planner. Any missing evidence is INCOMPLETE; a treatment date outside the
trip or too short a window is BLOCK; no default or trip-length substitute. The check runs before the
verifier, and the final plan shows the exact check that gated it (E-3).

**Alternatives.** Asking the verifier LLM to judge dates; deriving the treatment date from departure.

**Implementation.** `models/medical_recovery.py`, travel subgraph, `FinalProposal.medical_recovery`.

**Evidence.** `test_s6b1_recovery_check.py` (106 collected tests, including leap years, boundaries and
"trip length is never substituted"), `test_e3_recovery_disclosure.py`, frontend `e3_recovery_view.test.mjs`.

**Trade-offs.** More INCOMPLETE stops when users leave dates empty.

**Limitations.** Required recovery days are an LLM estimate labelled "not clinically verified"; this is a
scheduling check, not medical clearance.

---

## 6. Evaluating knowledge-base lookup honestly

**Problem.** The knowledge base is a small SQLite file of 2024 seed data with keyword lookup. It would be
easy to call it "RAG" and quote a perfect score.

**Decision.** Evaluate what exists, under its real name. A 30-case dataset (exact, partial, abbreviation,
variant, ambiguous, not-in-KB) runs against both real lookups on a copy of the database; metrics are
top-1, Recall@3, MRR, abstention, ambiguity safety and provenance.

**Evidence.** `ai_service/evaluation/run_kb_lookup_eval.py`, `kb_lookup_cases.json`,
`kb_lookup_baseline_2026-11-17.json`: tool top-1 20/21 and abstention 6/6; strict matcher top-1 16/19 and
abstention 6/6. The first draft of the dataset scored 100%; four realistic variants were added and
exposed the synonym and spelling misses. The provenance metric found a real defect: the tool returns the
lookup time as the record date (0/29), so seed data from 2024 looks current (GAP-KB-1).

**Trade-offs.** A developer-written dataset over 13 entities measures behaviour on known cases, not
real-world retrieval quality.

**Follow-up (2026-11-18).** Tracing the date showed the stored value is a date written at curation time,
not a source date, and that the tool had dropped it in a pre-overhaul rewrite. The fix returns the stored
date labelled "seed record date, not a verification date", or "unknown"; the same dataset now gives 29/29
with every other metric and every returned id unchanged (`gap-kb-1-gap-test-1-defect-closure.md`).

**Next.** Measure any synonym handling on the same dataset, so improvements and new false matches are
both visible; source or remove the untraceable record dates (GAP-KB-3).

---

## 7. Bounded retries that survive a restart

**Problem.** Retries were stacked: the SDK default of 6 attempts inside a node loop of up to 5, and the
count lived in memory, so a resume reset it.

**Decision.** At most three logical attempts per operation, only for transient failures, counted in
checkpointed state; exhaustion fails closed; SDK retries disabled.

**Evidence.** `test_od4_retry_budget.py` (44 collected tests: transient classification, a fourth attempt
never starts, a crash and resume do not reset the count, separate threads have separate budgets),
`test_retry_classification.py`.

**Trade-offs.** Fewer automatic recoveries from a flaky provider.

**Limitations.** OD-4 is implemented and tested but **pending owner review**; the Wave-0 design proposes
to replace parts of it. No live latency or cost data.

---

## 8. Identified production gap: backend authentication and session ownership

**Problem.** The Firestore rules restrict documents to their owner, but the backend's plan state lives in
LangGraph checkpoints keyed by a client-chosen session id, and `/chat/stream` takes no token. Anyone with
a session id could resume, change or finalize that plan.

**Decision.** Recorded as a P0 production readiness gap rather than patched before the demo; a design
with requirements and tests was written first (`docs/security/backend-auth-session-ownership-design.md`):
Firebase ID token verification on every request, a server-side owner record (or owner-scoped thread
ids), identical responses for unknown and foreign sessions, ownership checked before every checkpoint
read or write, and one active run per session (lock plus optimistic versioning for choices).

**Evidence.** Source facts verified 2026-11-17 (`useMedicalAgent.ts` sends no Authorization header;
`thread_id = request.session_id`). Registry SEC-04 is a KNOWN GAP with no test, because the feature
does not exist.

**Trade-offs.** Durable ownership and multi-worker locking need PostgreSQL, which is also not yet
validated.

**Limitations.** Not implemented; not reviewed by a security specialist.
