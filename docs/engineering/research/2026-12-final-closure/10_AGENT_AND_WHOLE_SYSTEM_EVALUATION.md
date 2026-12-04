# 10 — Agent and whole-system evaluation (2026-12-04)

**Evidence class:** INTEGRATION_TEST.
- **Real:** the FastAPI app, LangGraph graph, guards, API and SSE contract.
- **Scripted (MOCK):** the models.
- Network blocked. **No live LLM.**

**Why it was re-run:** the record-level governance change alters what the planner can retrieve. Re-running confirms that no scenario depended on KB evidence that is now quarantined.

**Results:** `final_data_governance_closure_2026_12/results/agent_system_2026-12-04T005850Z.json` and `security_2026-12-04T005853Z.json`. Timestamps are UTC.

## Scenario results

| Suite | Result | Change vs 2026-12-04 (previous package) |
|---|---|---|
| Agent and system scenarios: AG-01..12 (incl. AG-08 ×3, AG-10 ×3) and SYS-01..11 | **27/27 PASS** | none (identical outcomes) |
| Security scenarios | **3/3 PASS** | none |
| SYS-12 / SYS-13 (auth, session ownership) | PASS in the full backend run | none |
| SYS-14 (persistence across restart) | **LIMITATION_CONFIRMED**: in-memory checkpointer | none |

## Coverage of required situations (all scripted)

| Situation | Evidence |
|---|---|
| Normal journey | AG-01, SYS-01 |
| Missing information | AG-03, AG-06 |
| Ambiguous intent | AG-02; `test_E2E_03_*` |
| Unanswerable request | AG-11, SYS-07 |
| Insufficient evidence | AG-03, SYS-05. Now also the default live state: every KB lookup is PARTIAL with a withheld note (doc 03 §4). |
| Conflicting evidence | `test_kb_record_beats_the_planner_text_and_a_disagreement_is_a_conflict`; `test_catalogue_clinic_in_melaka_claimed_as_kl_is_a_conflict` (renamed from `..._johor_...`, doc 01) |
| Invalid input | AG-05, SYS-03 |
| Tool failure | SYS-05, SYS-06 |
| Provider timeout / rate limiting / retry exhaustion | AG-10 (one transient, three transient, terminal); reliability suites |
| Invalid structured output | AG-10-terminal; `test_08c_*` (TERMINAL under OD-4); never falls back (doc 07) |
| Fallback behaviour | `test_runtime_fallback_20261203.py`: wired, inactive, no verified candidate |
| Streaming interruption | SYS-11; disconnect suites |
| Human approval | AG-08 (medical, travel, logistics) |
| Session ownership / authentication | SYS-08, SYS-12, SYS-13 |
| Finalisation | SYS-01, SYS-09 |
| Recovery and incomplete evidence | Recovery suites; empty recovery registry means INCOMPLETE outside demo mode |

## 12 system invariants

**Status:** 12/12 covered by passing evidence. The mapping is in the previous package's doc 09.

**Mapped tests:** every mapped test passed in today's full backend run (3477 passed, 0 failed). One mapped test was renamed (doc 01).

**Invariant 5 ("no invented providers"):**
- The KB contributes no provider today.
- A planner-proposed provider is shown as agent-suggested and "not in the catalogue".
- A KPJ-named option is withheld.

**Invariant 6 ("unverified never labelled verified"):** no KB record reaches output.

## Known limitations preserved

- In-memory session and checkpoint persistence (SYS-14).
- Single-process session registry.
- No browser E2E.
- No live planning.
- Planner output with an empty KB is model-only and labelled accordingly.
