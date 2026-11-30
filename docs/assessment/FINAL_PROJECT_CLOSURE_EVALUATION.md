# GoWell MY: Final Project Closure Evaluation

**Date:** 2026-12-01 (local, UTC+8). The validation commands ran between 00:00 and 00:06 local time (2026-11-30T16:00–16:06Z).

**Repository:**
- Branch `overhaul/2026-11`. HEAD `0cee964` = `main` = `origin/main` = `origin/overhaul/2026-11`.
- The uncommitted Product & Project Positioning Refinement (accepted 2026-11-30) is in the working tree.

**Evaluator:** an AI engineering assistant, working under the owner's instructions. This is an evaluation, not a development pass. The only file this evaluation creates is this report.

**Evidence statuses used:**

| Status | Meaning |
|---|---|
| **VERIFIED** | Established today, by source inspection, an executed test or runtime output |
| **PARTIALLY VERIFIED** | Some evidence exists, but the coverage is incomplete |
| **HISTORICAL** | Established by a run of record (2026-11-28) on code that is unchanged since |
| **DOCUMENTED ONLY** | Claimed in documentation, without enough independent evidence |
| **PROPOSED** | Designed or planned, not implemented |
| **NOT EVALUATED** | No sufficient evidence |
| **BLOCKED** | Needs credentials, external services or authorisation |

---

## 1. Executive summary

GoWell MY is an AI-assisted, evidence-aware medical travel planning workspace, with Malaysia as the destination.

**What was confirmed today:**
- **The journey works offline.** The core planning journey (intent check → healthcare → travel and accommodation → logistics → final plan, with three human checkpoints) executes end to end through the real FastAPI app and the LangGraph graph, in offline demo mode.
- **The rules are enforced by code.** Its main business rules are enforced by deterministic code, and they are tested.

**Executed today:**

| Check | Result |
|---|---|
| Backend suite | 2,917 passed, 0 failed, 16 skipped |
| Frontend lint | 0 warnings, 0 errors |
| Production build | 10 routes, OK |
| Contract schema check | Current |

The frontend unit tests (340/340) and strict TypeScript (0 errors) were run on 2026-11-30 on the same tree.

**What is not established:**
- live-model behaviour;
- a signed-in browser journey;
- durable persistence;
- real, permissioned provider data;
- production operation.

The documentation discloses all of these.

**New finding.** The service cannot start with a reachable PostgreSQL checkpointer, and so it cannot start in production at all. One README sentence understates this (finding P1-N1). It is a disclosure issue, not a blocker for the portfolio.

**Decision: A. Close the project scope.**

| Readiness level | Status |
|---|---|
| Portfolio demonstration | READY WITH DISCLOSED LIMITATIONS |
| Engineering portfolio | READY WITH DISCLOSED LIMITATIONS |
| Controlled pilot | NOT READY |
| Production | NOT READY |

No P0 issue remains.

## 2. Repository baseline

| Item | Observation | Status |
|---|---|---|
| Branch and refs | `overhaul/2026-11` and `main` at `0cee964`, the same as origin. No unpushed commits. | VERIFIED |
| Last CI | GitHub Actions run `46143506716` on `02c6f3e`: backend and frontend jobs green. `0cee964` is a docs-only commit after it. | HISTORICAL |
| Tracked modifications | `README.md`, `docs/README.md`, `docs/assessment/09_GAP_REGISTER_AND_READINESS.md`, `docs/technical-overview.md`, `frontend/pages/index.tsx` (hero copy only) | VERIFIED |
| New, untracked (refinement) | `docs/project/`, `docs/product/`, `docs/evaluation/evaluation-plan-v1.md`, and this report | VERIFIED |
| Pre-existing untracked files (preserved) | `.claude/`, `1`, `c`, `Claude outputs/`, `GoWell MY UIUX.pdf`, `current uiux.odp`, the 32.6 MB walkthrough `.webm`, the FYP report PDF (personal data; never commit), and the empty file `docs/reference/original-fyp` | VERIFIED |
| Backend source since the UI commit | `git diff dc98b0e 0cee964 -- ai_service/src` is empty, so the backend evidence of 28 Nov applies to the current code | VERIFIED |
| Retrieval code since the metric run | The SHA-256 of `tools/medical_knowledge_base_tool.py` (`805ccf5c9f0f…`) matches the one recorded in the v1.2 artefact | VERIFIED |
| Build side effects | `npm run build` left no tracked file modified | VERIFIED |

## 3. Product acceptance

### 3.1 Product definition

The implemented experience supports the positioning: a planning and coordination workspace, not a booking, diagnostic or clinical system.
- **Homepage.** The hero says "Plan a healthcare trip in or to Malaysia…". The homepage disclaimer says it "doesn't book, take payment, diagnose or give medical clearance", and that in demo mode everything is synthetic.
- **No guessing the treatment.** The medical prompt forbids guessing a treatment, and the intent check (`input_guard`) asks for one when it is missing.

**Status:** VERIFIED (source); the copy was checked in the refinement acceptance.

### 3.2 User journey, per stage

**Offline API E2E** below means tests that drive the real FastAPI app with `TestClient`: real graph, real pauses, real gates, scripted model calls, network blocked (`ai_service/test/agentic/test_ws_f_e2e_acceptance.py`). They passed today as part of the full suite.

| Stage | UI | Backend | Executes | Data handover | Understandable | Errors and missing data | Data basis | Status |
|---|---|---|---|---|---|---|---|---|
| 1. Requirements input | `/profile`: service, origin, dates including treatment and return, budget, accessibility and dietary needs | `UserProfile`; `_profile_from_request` | Yes (offline API E2E) | The profile is sent with the request; FE `s6b0_*` and `s6b1_*` tests | Yes | Clarifying question when no purpose is named (E2E_03, E2E_04b) | User input | VERIFIED offline. Signed-in browser: BLOCKED. |
| 2. Healthcare and facility planning | Option cards with source labels | `medical_dept`: planner, KB lookup, catalogue match, budget gate | Yes (E2E_01, E2E_05, E2E_06) | The selected option is kept in typed state | Labels from `lib/planView.ts` (FE `e4_catalogue_labels`) | Budget stop; currency refusal; over-budget review | Synthetic (demo) or seed-derived KB (live), **no verified data** | VERIFIED offline |
| 3. Travel and accommodation | Flight and hotel cards; recovery note | `travel_dept`: planner, stub tools, recovery check, LLM verifier, pair binding | Yes (E2E_01, E2E_02) | The selected medical plan, the dates and the selected pair | Recovery display (FE `s6b1_recovery_*`, `ws_c_recovery_evidence`) | Recovery INCOMPLETE or BLOCK; verifier fails closed | Synthetic or stubbed; flight search one-way | VERIFIED offline. Live tools: NOT EVALUATED. |
| 4. Local logistics | Logistics approval card | `logistics_dept` planner | Yes (E2E_01) | The selected pair, accessibility and dietary needs | Yes | A failed or empty step is never offered (E2E_09; `test_r7a_logistics_routing.py`) | Synthetic | VERIFIED offline |
| 5. Review and confirmation | Choose / redo controls | `_pending_step`, `_pick_card`, `_check_logistics_approval` (`main.py`) | Yes (E2E_07, E2E_08; `test_r3_hitl_input.py`) | A choice is checked against the paused step | Yes | Free text, unknown ids and ids from another step are rejected | n/a | VERIFIED offline |
| 6. Final planning summary | `FinalizedPlanDisplay`: printable, "Still to check", plan-not-saved note | `finalize`: budget summary, verified-pair guard | Yes (E2E_01; FE `c1_final_plan`) | All selections | Yes | Never "complete" while a cost is unknown; **not saved** | Synthetic or seed | VERIFIED offline. Persistence: absent (G-P1-01). |

**Journey caveat:** a refused or unclear request is shown in the final-itinerary layout (G-P1-05). That is still true in `FinalizedPlanDisplay.tsx` (VERIFIED). It is disclosed and is not a blocker.

### 3.3 Product boundaries

| Must not imply | Observation | Status |
|---|---|---|
| Diagnosis or clinical advice | Out-of-scope statements on the homepage, README and charter; the medical prompt forbids guessing a treatment | VERIFIED |
| Fitness-to-travel certification | Stated as out of scope. The recovery check is a date and evidence rule, and it is labelled as such. | VERIFIED |
| Guaranteed availability | Scenario options carry "Suggestion only · not booked." (`demo/scenario.py`) | VERIFIED |
| Verified recommendations | `BudgetValueClass` has no "verified" class; catalogue labels never say "verified" | VERIFIED |
| Bookings or payments | Not implemented; disclaimed on the homepage | VERIFIED |
| Complete flight availability | One-way stub or live search; the budget is never marked complete | VERIFIED |

**Mismatch found:** none that is material.

**Minor note:** the recorded walkthrough of 28 Nov shows the earlier hero copy ("Plan a medical trip to Malaysia…"). A re-recording will show the new wording. Neither version is misleading (P2-N2).

## 4. Agentic AI and architecture evaluation

### 4.1 Actual architecture

```
Browser (Next.js 15, pages router)
  ├─ Firebase Auth (sign-in) ─ Firestore (profile; per-uid rules)
  └─ POST /sessions, POST /chat/stream (SSE), Authorization: Bearer <Firebase ID token>
        │
FastAPI (ai_service/main.py)
  ├─ FirebaseTokenVerifier ─ identity rewritten from the token; foreign or unknown session → 404
  ├─ MemorySessionRegistry (uid, session) ─ one run per session (RunManager)
  └─ GraphServer ─ LangGraph StateGraph + MemorySaver checkpoints (in process)
        input_guard (deterministic) ──refused/unclear──► close_early
          └► medical_dept [LLM planner + KB keyword tool + catalogue matcher + budget_gate]
               ⏸ interrupt (choose option)
          └► travel_dept  [LLM planner + flight/hotel/visa/weather tools (stubbed unless EXTERNAL_TOOLS=live)
                           + check_medical_recovery (deterministic) + LLM verifier + is_pass_for binding]
               ⏸ interrupt (choose flight + hotel)
          └► logistics_dept [LLM planner]
               ⏸ interrupt (approve)
          └► finalize [deterministic budget summary + verified-pair guard + output sanitiser]
Demo mode: the same graph; the four model roles are replaced by scripted agents.
```

There is no autonomous supervisor, no agent-to-agent hand-off, no embedding store and no booking integration. **Status:** VERIFIED (source: `graph/graph.py`, `graph/subgraphs/*`, `graph/server.py`, `main.py`).

### 4.2 Agentic workflow

| Step | Kind | Status |
|---|---|---|
| `input_guard` | Deterministic (0 model calls; DRY L03, L04) | VERIFIED |
| Medical, travel and logistics planners | LLM reasoning (LangChain `create_agent`, structured output, allow-listed tools) | VERIFIED (code). Live behaviour: NOT EVALUATED. |
| Travel verifier | LLM judgement; the verdict is bound to the pair by code, and fails closed | VERIFIED (code and tests) |
| KB lookup, catalogue matcher | Data retrieval or transformation, deterministic | VERIFIED |
| Budget gate, recovery check, choice validation, finalize guard | Deterministic application logic | VERIFIED |
| Routing (`route_after_*`, `close_early`) | Deterministic; no model decides the next step | VERIFIED |

**Workflow properties:**
- **State.** State transitions are meaningful, and typed state carries the selections across stages.
- **Confirmation.** User confirmation changes the execution: over-budget review re-routes to medical, and a changed pair is re-verified.
- **Failures.** Failures produce honest terminal statuses (DRAFT, NEEDS_REVIEW, FAILED, BLOCKED). Transient failures retry at most three times, with the count checkpointed (`test_od4_retry_budget.py`).

**Accurate description:** *the application orchestrates the workflow; LLM-powered planning steps provide contextual reasoning within it.*

### 4.3 Human-in-the-loop

| Behaviour | Evidence | Status |
|---|---|---|
| Pauses before travel, logistics and finalize | `interrupt_before`; E2E_01 | VERIFIED |
| Structured `select` / `redo` only | `test_r3_hitl_input.py`, `test_r3_s1_redo_session.py` | VERIFIED |
| Free text never resumes | E2E_07; DRY L09 | VERIFIED |
| A choice for another step is rejected | E2E_08 | VERIFIED |
| A changed flight or hotel is re-verified | `test_r2b_verified_selection.py` | VERIFIED |
| Over budget needs explicit approval | E2E_06; DRY L06 | VERIFIED |
| USER_SELECTED / AGENT_SUGGESTED / SYSTEM_VERIFIED / USER_RECONFIRMED labels | Found only in `docs/progress/w2-destination-trust-contract.md` (which names the last one USER_CONFIRMED; status BLOCKED). No match in `ai_service/` or `frontend/`. | **PROPOSED** |

### 4.4 Business-rule enforcement

| Rule | Implemented | Tested | Enforced on every relevant path | Status |
|---|---|---|---|---|
| Budget, 20% tolerance | `policies/budget_gate.py`, used by `medical_subgraph.py` and `main.py` | `test_ws_c_budget_gate.py`, E2E_06 | Yes: the medical step and the API selection | VERIFIED |
| Currency: no mixing, no conversion | Budget gate and `calculate_budget_tool` | E2E_05, DRY L05 | Yes | VERIFIED |
| Unknown cost never counted as 0 | `models/budget.py` (`estimated_cost` None, `counted_in_total`) | `test_e22_budget_lite.py` | Yes (summary and totals) | VERIFIED |
| Invalid budgets stop the plan | Budget validation | `test_w2_3_budget_validation.py` | Yes | VERIFIED |
| Date consistency (departure ≤ treatment < return) | `models/medical_recovery.py` | `test_s6b1_recovery_check.py`; FE `s6b1_*` | Yes, inside the recovery check (travel) | VERIFIED |
| Required recovery evidence | `RecoveryEvidenceRegistry`; no approved evidence → INCOMPLETE | E2E_02, DRY L07 | Yes. In live mode the registry is empty, so it is always INCOMPLETE. | VERIFIED |
| Valid option selection | `main.py` pending-step checks | E2E_08, `test_r3_*` | Yes | VERIFIED |
| Finalization needs a PASS for exactly the selected pair | `is_pass_for` (`graph.py:411`, `427`) | `test_r2b_verified_selection.py` | Yes | VERIFIED |
| Accessibility constraints | `policies/accessibility.py` exists, but `PolicyRunner` has **0 runtime references** | Unit only | **No.** Needs reach the LLM prompts and the verifier only. | PARTIALLY VERIFIED (code exists; not enforced; G-P2-11) |
| Freshness, provenance, visa policy classes | Exist | Unit only | No runtime consumer (AG-01) | DOCUMENTED ONLY as runtime rules |
| Conflicting information | No conflict-resolution step | — | — | NOT EVALUATED |

### 4.5 Differentiation from general-purpose assistants

No comparative scores exist, and none are claimed.

| Differentiator | Status | Basis |
|---|---|---|
| Structured multi-stage workflow | VERIFIED | Graph and E2E_01 |
| Application-controlled transitions | VERIFIED | Code-only routing; E2E_07, E2E_08 |
| Session-based context | VERIFIED (in memory, single process). Durable context: NOT EVALUATED. | `MemorySaver`; `MemorySessionRegistry` |
| Domain-specific data organisation | PARTIALLY VERIFIED | Typed models and a small seed KB; no real data |
| Deterministic constraints | VERIFIED for budget, currency, dates, recovery, choices, finalization. Accessibility: not enforced. | §4.4 |
| User confirmation checkpoints | VERIFIED | §4.3 |
| Evidence and provenance handling | VERIFIED for labelling; no verified data exists | E-4 labels; `BudgetValueClass` |
| Reproducible evaluation | VERIFIED (offline) | DRY artefact; hash-pinned specs; this re-run |
| Comparison with general AI | PROPOSED | `docs/evaluation/evaluation-plan-v1.md` §3 |

## 5. Knowledge retrieval and data governance

### 5.1 Retrieval architecture

| Technique | In the runtime? | Evidence |
|---|---|---|
| SQLite keyword lookup with an alias table and deterministic tie-break | **Yes** | `tools/medical_knowledge_base_tool.py` |
| Strict catalogue name matcher (labels) | **Yes** | `tools/medical_catalogue.py` |
| Embeddings, vector DB, dense, hybrid, reranking | **No.** The ChromaDB store was removed in `52cac0f` (April 2026). BM25, trigram, TF-IDF and hybrid methods exist only in the offline comparison (`05A`). | Source; the artefact field `"embedding": null` |

**Status:** VERIFIED. "Keyword retrieval, not semantic RAG" is the correct description.

### 5.2 Retrieval metrics

| Metric set | Version and date | Dataset | Result | Status |
|---|---|---|---|---|
| Runtime retrieval | RAG metrics **v1.2.0**, run label `active-db-2026-11-28`, mode deterministic, k = 3 | 38 developer-written cases over the git-ignored Active KB; 1 duplicate (R-C01) excluded | Recall@3 **1.000** (38/38); Precision@3 **0.421**; result-set P@3 0.991; abstention 10/10 | HISTORICAL. The retrieval code hash still matches. The 3 Active-KB tests passed in today's suite. |
| Earlier runtime retrieval | v1.1 (before the alias and tie-break change) | Same family | P@3 0.412 | HISTORICAL. **A different run; not to be combined with v1.2.** |
| Method comparison | `rag_method_v2`, 2026-11-28, **synthetic** | 52 fictional records; 98 queries (81 answerable, 17 no-answer controls) | No overall winner | HISTORICAL |

**Interpretation:**
- **Precision@3 is low by construction.** Up to 3 records are returned, and most queries have 1 relevant record.
- **Not measured:** answer correctness, faithfulness, citation accuracy and clinical correctness are listed as `not_run` in the artefact itself.
- **What this means:** retrieval relevance is not answer-level factual accuracy.

### 5.3 and 5.4 Knowledge quality and pilot sufficiency

| Data type | Real | Current | Traceable | Permissioned | Independently verified |
|---|---|---|---|---|---|
| Hospitals (8), treatments (5), doctors (7) | Seed-derived; the Active copy was rewritten by an LLM step | Seed dated 2024 | Record provenance is stored; 0 of 416 fields have evidence | No rights-cleared corpus (0 passages); one provider's data PROHIBITED (INC-01) | **No** |
| Accommodation (8), visa rules (5) | Seed | 2024 | Stored provenance | Not assessed as permissioned | **No** |
| Recovery periods | Registry empty (live); synthetic records for the demo only | — | — | — | **No** |
| Transport, flights, hotels | Stubbed; live tools only with `EXTERNAL_TOOLS=live` (not evaluated) | — | — | — | **No** |
| MOH hospital-beds slice (68 rows) | Real, CC BY | 2024 | Yes | Attribution required | **Not integrated** |

**Verdict:** the knowledge base is **not sufficient for a controlled pilot**. The application does present uncertainty honestly: labels, Unknown, INCOMPLETE, synthetic chips. **Status:** VERIFIED (source and `09`, G-P1-10). No external data was collected.

## 6. Engineering validation

### 6.1 Backend: executed today

```
python scripts/ram_gated_run.py --log <scratch>/ramgate.jsonl -- .venv/Scripts/python.exe -m pytest ai_service/test/agentic -q -p no:cacheprovider -rs
(GOCARE_RUN_REPORTS=0; RAM gate: 4.951 GB free at start, gate 3.0 GB)
→ 2917 passed, 16 skipped, 490 warnings in 235.10s; exit 0
```

**Skipped tests (16):**
- 15 need `GOCARE_TEST_POSTGRES_URI` (`test_r2b_persistence_and_api.py`, `test_r3_s1_redo_session.py`, `test_wave0_1c_retry_ledger_migration.py`, `test_db01_postgres_process_restart.py` and others);
- 1 is `test_live_bounded_v1_harness.py:283`, "REAL GEMINI API CALLS NOT AUTHORISED".

**Reconciling with the CI projection** (2,908 passed, 25 skipped): on this Windows machine the 3 Active-KB tests, the 5 local-KB-file tests and the 1 Windows-only test run and pass. 2,908 + 9 = 2,917, and 25 − 9 = 16.

**Coverage areas** (offline, scripted or fake models): API contracts, input validation, workflow, state transitions, error handling, authentication, session ownership, SSE events, business rules, retrieval, final plan generation.

**Contract:** `python scripts/gen_frontend_types.py --check` → exit 0 (current).

**Status:** VERIFIED (offline).

### 6.2 Frontend

| Check | Command | Result | Date | Status |
|---|---|---|---|---|
| Unit and component | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` | 340/340 | 2026-11-30, same tree | VERIFIED |
| TypeScript | `npx tsc --noEmit -p tsconfig.json --strict` | 0 errors | 2026-11-30 | VERIFIED |
| Lint | `npm run lint` (through the RAM gate) | "No ESLint warnings or errors" | 2026-12-01 | VERIFIED |
| Production build | `npm run build` (through the RAM gate) | Compiled; 10 static routes | 2026-12-01 | VERIFIED |

These are Node tests of view logic, the SSE client, option cards, money, recovery display and claims. They are **not** browser E2E.

### 6.3 Full user journey

| Layer | Result | Status |
|---|---|---|
| Real FastAPI app + graph + gates, demo mode, `TestClient` | E2E_01–E2E_09 passed today | VERIFIED (offline API E2E) |
| Real local HTTP: backend + frontend, signed out | H1–H9 PASS (`03`, 28 Nov). Code unchanged since, except the hero text. | HISTORICAL |
| Signed-in browser journey (`e2e/test_b3_demo_journey.py`) | **It stops at sign-in.** It needs a real Firebase project and test account. | BLOCKED |

### 6.4 Authentication and security

| Item | Evidence | Status |
|---|---|---|
| Protected endpoints and token enforcement | `test_auth_api.py`; H2–H4 (401) | VERIFIED (offline) / HISTORICAL (HTTP) |
| Session ownership | `test_session_ownership.py`, `test_thread_isolation.py` | VERIFIED (offline) |
| Firebase integration with a real token | — | BLOCKED |
| Firestore rules | `frontend/test/rules/*` needs the emulator; not run on the current tree | NOT EVALUATED (G-P1-15) |
| Sensitive data handling | Run reports are metadata-only; the finalize sanitiser masks passport-like strings only (`graph.py:351`); the travel planner gets the full profile (G-P2-04) | PARTIALLY VERIFIED |
| Log redaction | No general redaction | NOT EVALUATED / absent (G-P1-14) |

This is **not** a complete security assessment.

### 6.5 Persistence and recovery

| Question | Finding | Status |
|---|---|---|
| Sessions survive a restart? | **No.** `MemorySaver` and `MemorySessionRegistry` are in process. | VERIFIED (source) |
| Durable planning state? | **No** in any startable configuration. See below. | VERIFIED (source) |
| Interrupted workflows resume? | Yes **within one process**: interrupt and resume from the checkpoint (E2E_01, E2E_06) | VERIFIED |
| Checkpoints persisted to a DB? | Postgres code exists, but its 15 tests are skipped | NOT EVALUATED |
| Multiple workers? | Unsupported (one registry per worker) | VERIFIED (source); G-P2-01 |
| User data deletion | Profile deleted; the photo and backend data are left behind | VERIFIED (G-P1-07, G-P1-14) |

**New finding (P1-N1): the PostgreSQL checkpointer cannot be used, and production cannot start.**
- `GraphServer.initialize` uses `AsyncPostgresSaver` when `POSTGRES_URI` is set and reachable.
- `create_session_registry` (`graph/server.py:97`) then raises "Sessions are kept in memory, so checkpoints must be too. Start the service with POSTGRES_URI empty."
- `require_persistent_store` makes production require Postgres.

**What follows:**
- **Dev, Postgres reachable:** the service refuses to start.
- **Dev, Postgres unreachable:** it falls back to memory.
- **Production:** it can never start.

This is deliberately fail-closed: owners in memory cannot be paired with plans in a database. It agrees with "production not ready". But `README.md` §13 ("`POSTGRES_URI` turns on a PostgreSQL checkpointer, but its durability hasn't been verified") and `06` §4 do not say that startup is refused.

### 6.6 Reliability and operations

| Item | Evidence | Status |
|---|---|---|
| Logging | Python logging; metadata-only run reports (`callbacks.py`, `decision_trace.py`) | VERIFIED |
| Timeouts | `async_http.py`: an explicit timeout on every call (default 15 s); verifier timeout | VERIFIED (source and tests) |
| Retries | At most 3 per operation, transient only, checkpointed | VERIFIED |
| Cost guards | Call cap and pre-dispatch cost guard (`cost_guard.py`) | VERIFIED (offline) |
| Rate limiting (inbound) | None; only upstream 429 classification | Absent |
| Configuration | `AppConfig.from_env().validate()`; demo refused in production; CORS fails closed | VERIFIED |
| Observability, deployment, rollback, SLA | None | Absent (G-P2-02) |
| Resource use | Suite run within the RAM gate (4.95 GB free) | VERIFIED (local only) |

## 7. Test and evaluation evidence matrix

| Area | Evidence | Result | Status | Remaining gap |
|---|---|---|---|---|
| Backend tests | Today's full run | 2,917 passed, 0 failed, 16 skipped | VERIFIED | Postgres (15) and live (1) skipped |
| Backend in CI | Run `46143506716` on `02c6f3e`; the local Linux projection | Green; 2,908 passed, 25 skipped | HISTORICAL | Not re-run on `0cee964`, which is docs only |
| Frontend tests | node test runner | 340/340 (2026-11-30) | VERIFIED | Not browser tests |
| TypeScript | `tsc --strict` | 0 errors | VERIFIED | — |
| Lint | `npm run lint` | 0 warnings, 0 errors | VERIFIED | Not in CI |
| Build | `npm run build` | 10 routes | VERIFIED | — |
| Contract | `gen_frontend_types.py --check` | Current | VERIFIED | — |
| Agent behaviour | `agent_dry/dry_pass_results.json` (DRY: scripted, 0 model calls) | 10/10 runs; 18 PASS, 0 FAIL, 2 LIVE_ONLY; `evaluation_complete: false` | HISTORICAL; the backend is unchanged | Live behaviour |
| Retrieval | `rag_v1_2_2026-11-28_active-db.json` | R@3 1.000, P@3 0.421 (38 cases) | HISTORICAL; the code hash matches | Answer-level quality |
| Business rules | §4.4 tests in today's run | Pass | VERIFIED | Accessibility not enforced |
| HITL | E2E_06–08; `test_r3_*`; `test_r2b_*` | Pass | VERIFIED | Decision labels PROPOSED |
| Integration (FE + BE) | Offline API E2E; H1–H9 (signed out) | Pass | VERIFIED / HISTORICAL | Signed-in |
| Browser E2E | `e2e/test_b3_demo_journey.py` | Not run | BLOCKED | Firebase test project |
| Authentication | Offline tests; 401 over HTTP | Pass | VERIFIED / HISTORICAL | Real tokens; Firestore rules |
| Persistence | Source; 15 skipped tests | Memory only; Postgres refused at startup | VERIFIED (absent) | P1-N1; G-P1-12 |
| Live model | — | — | BLOCKED (not authorised) | Quality, latency, tokens, cost |
| Data governance | `09`; artefact `not_run` list | 0 verified fields | VERIFIED (absent) | Permissioned data |
| Operational readiness | §6.6 | Minimal | VERIFIED (absent) | Operations |

No numbers are added across rows.

## 8. Demo readiness

**Scenario `gocare-demo-jakarta-kl-knee-v1`** (`ai_service/src/agentic/demo/scenario.py`):
- Jakarta → Kuala Lumpur; knee replacement; "I use a wheelchair"; USD budget 15,000.
- Departure 2026-12-01, treatment 2026-12-03, return 2026-12-22, which gives a 19-day window.

It matches the brief. **VERIFIED.** It is executable: E2E_01 and the replay-capture test passed today.

**Date note:** today is 2026-12-01, the scenario's departure date. The dates are fixed user input with a fixed timestamp, and today's suite passed, so it still runs. A viewer may still notice that the dates are not in the future (P2-N1).

### 8.1 Authenticity

| Element | Nature |
|---|---|
| Homepage, profile, `/plan` workspace, banner | Actual frontend (production build) |
| API, graph, pauses, gates, labels, budget summary | Actual backend, deterministic |
| Planner, verifier and logistics outputs | **Scripted** agents (demo mode); **not live LLM output** |
| Facilities, airlines, hotels, prices, recovery evidence | **Synthetic**, labelled "(synthetic)" and `is_mock_data` |
| Replay page `artifacts/demo/replay-20261128/site/index.html` | **Replayed** captures of real backend runs (scripted models) |
| DRY and retrieval figures | Precomputed evaluation results (28 Nov) |

**Never label the demo a live AI demonstration.**

### 8.2 Completeness

| Step | Covered |
|---|---|
| 1. Requirement input | Yes |
| 2. Healthcare planning | Yes |
| 3. Travel and accommodation | Yes |
| 4. Local logistics | Yes |
| 5. User confirmation | Yes |
| 6. Final plan presentation | Yes |
| 7. Evidence and uncertainty communication | Yes: labels, INCOMPLETE recovery stop, over-budget review, currency refusal, clarification, free text at a pause |

**Steps missing from the recording:**
- the signed-in, live end-to-end journey (blocked by sign-in);
- an accessibility-handling demonstration (not enforced).

**Neither prevents an honest portfolio demo.**

### 8.3 Recording readiness

| Aspect | Observation |
|---|---|
| Build | Succeeds; 10 routes |
| Demo banner | Driven by `/health` (H5) |
| Signed-out pages | H6 and H7 PASS; no overflow at 390 and 820 px on 6 routes (`08`) |
| Replay | Opens without a backend |
| Recording script | `artifacts/demo/GoWell_MY_Demo_Script.md` |
| Signed-in recording | Needs the owner's Firebase sign-in |

**Status:** READY. The signed-out walkthrough and the replay can be recorded now. The signed-in segment is ready once the owner signs in.

## 9. FYP and project-evolution traceability

| Item | Finding | Status |
|---|---|---|
| Original objectives (O1–O3) | Quoted unchanged in `docs/project/project-charter.md` §2.1. O1 (verifiable information) is not met for real data. O2 and O3 are advanced offline. | VERIFIED against the report text |
| Original scope | "The medical tourist", international. Narrowed on 28 Nov 2026 to Malaysia (domestic + inbound), kept distinct from the original. | VERIFIED |
| Methodology | Agile + Scrum-based sprint planning + DevOps (report §1.6, §3.1.8). Sprints S1–S3 from the WBS §3.3. No ceremonies are claimed. Gantt dates are not reproduced. | VERIFIED |
| DevOps practice now | CI on `main`, `overhaul/**` and PRs; Dependabot; contract check; pinned specs. No CD. | VERIFIED |
| Technical evolution | Report Sept 2025 → repo Oct 2025 (LangGraph Nov 2025) → April 2026 refactor (ChromaDB removed) → Nov 2026 overhaul. Git history supports it. | VERIFIED |
| Testing progression | The FYP did backend unit and integration testing (E2E and UAT excluded, Table 7.3) → today 2,917 backend + 340 frontend tests, offline API E2E, DRY evaluation | VERIFIED |

The narrative is coherent and not inflated.

## 10. Production readiness

| Level | Decision | Evidence |
|---|---|---|
| **A. Portfolio demonstration** | **READY WITH DISCLOSED LIMITATIONS** | The journey runs offline end to end (§3.2). The demo is reproducible (§8). The disclosures are in place. |
| **B. Engineering portfolio** | **READY WITH DISCLOSED LIMITATIONS** | The architecture, rules, HITL, tests and retrieval can each be traced to code and tests (§4–§7). The limitations are explicit, including P1-N1. |
| **C. Controlled pilot** | **NOT READY** | No permissioned or verified data (§5.4); live model not evaluated; signed-in E2E blocked; no durable persistence and a refused Postgres start (§6.5); consent, legal and deletion gaps (G-P1-06, 07, 14); Firestore rules not re-verified |
| **D. Production** | **NOT READY** | Everything in C, plus: the service cannot start in production (§6.5); single process; no inbound rate limiting, observability, deployment or rollback; no medical or legal governance |

**Changes since 28 Nov:**
- Levels C and D are still NOT READY. One additional reason was found: P1-N1.
- No upgrade was made, because there is no evidence for one.
- The earlier "P0 engineering prototype / NOT_READY" gate statuses for external evaluation are unchanged.

## 11. Findings

### P0: blocking

**None.** The intended portfolio journey is demonstrable. No materially misleading product claim was found, and no critical correctness defect was found.

### P1: important, disclose

| ID | Finding | Evidence | Minimal correction (owner's choice) |
|---|---|---|---|
| **P1-N1 (new)** | A reachable `POSTGRES_URI` makes startup fail. Production can never start. The README §13 and `06` §4 wording understates this. | `graph/server.py:62-101`; `checkpointing.require_persistent_store` | A one-sentence documentation correction (for example: "Setting `POSTGRES_URI` to a reachable database currently stops start-up, because sessions are memory-only; production start is refused for the same reason"). No code change is needed for the portfolio. |
| G-P2-11 (accessibility) | Accessibility needs are passed to the LLMs, not enforced by code; no scenario asserts on them | `PolicyRunner` has 0 runtime references | Disclosed. Future work. |
| G-P1-01 | The finished plan is not saved | `PLAN_NOT_SAVED_NOTE` | Disclosed |
| G-P1-02 | Signed-in browser E2E not run | Firebase needed | Owner-run B3 |
| G-P1-03 | No MYR budgets (domestic users) | Disclosed | — |
| G-P1-05 | Refusals shown in the itinerary layout | `FinalizedPlanDisplay.tsx` | — |
| G-P1-06, 07, 14 | Consent, legal pages, deletion, retention, log redaction | `09` | — |
| G-P1-09, 11 | Live-model and answer-level evaluation not done | Skipped live test; artefact `not_run` | — |
| G-P1-10 | No permissioned, verified data | §5.4 | — |
| G-P1-12, 15 | Durability; Firestore rules | §6.4, §6.5 | — |
| G-P1-13 | No untrusted-content guidance in the prompts | `09` | — |

### P2: future improvement

| ID | Finding |
|---|---|
| P2-N1 | The scenario's departure date (2026-12-01) is today. Moving the dates forward would make a future recording look current. It is optional and touches hash-relevant fixtures, so it needs a deliberate owner decision. |
| P2-N2 | The recorded walkthrough of 28 Nov shows the earlier hero copy |
| Others | Multi-instance (G-P2-01), operations (G-P2-02), governance (G-P2-03), full profile sent to the travel planner (G-P2-04), one-way flights (G-P2-05), dormant `policies/recovery.py` (G-P2-06), the decision-authority lifecycle (PROPOSED), the comparative evaluation (PROPOSED), inbound rate limiting, the `next lint` deprecation |

## 12. Final acceptance decision

**DECISION A: CLOSE THE PROJECT SCOPE.**

**Why:**
- the core journey is demonstrable and was executed today (offline API E2E);
- there is no P0;
- the implemented capabilities are represented accurately, with the one P1 wording gap noted;
- the limitations are disclosed;
- the evidence is traceable to artefacts, code hashes and today's runs;
- the remaining items are reasonable limitations or future work.

## 13. Recommended next actions

1. **The only action needed: move to demo preparation and recording.** Use the existing script and disclosures, and record the signed-out walkthrough and the replay. Record the signed-in segment only if the owner signs in.
2. **Optional, owner-authorised, documentation only:** correct the `POSTGRES_URI` sentence (P1-N1) before the work is committed.
3. **Optional:** commit the refinement and this report. Exclude the FYP PDF, the `.webm` and the root scratch files.

No further development is recommended for closure.

## 14. Closure statement

As of 2026-12-01, GoWell MY's current development scope is **closed**.

GoWell MY is:
- an honest, reproducible, technically defensible engineering portfolio project;
- ready to demonstrate, with disclosed limitations;
- **not** ready for a pilot or for production.

Further work, such as data, a live evaluation, persistence, privacy or operations, is a new scope and needs its own owner decision.

---

**Addendum (2026-12-01, publication).** The P1-N1 documentation correction was applied before commit to `README.md` §13–§14, `docs/technical-overview.md` §10, `docs/project/project-charter.md` §4 and `09` §6. The README demo text now says "offline demonstration with scripted models and synthetic data". No code was changed, and the findings and decision above are unchanged.
