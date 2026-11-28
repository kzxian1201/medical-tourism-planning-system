# 01 — Architecture and Business-Rule Traceability

**Date:** 2026-11-28 · **Basis:** current source at HEAD `9adb8605` plus the uncommitted Phase 3–5 tree (`00` §1). Every claim below was traced to code. Test evidence comes from the run of record on 2026-11-28 (`02`).

---

## 1. Actual architecture (traced, not assumed)

```
Browser (Next.js pages router, React 19)                     FastAPI  "GoWell MY API" 3.0.0  (ai_service/main.py)
 ├─ Firebase Auth (client SDK) ── ID token ──────────────►  current_identity (auth/dependency.py) ── 401 / 503
 ├─ Firestore: profile + session metadata (per-uid paths)    ├─ GET  /health            (only public route)
 ├─ SessionContext / useMedicalAgent (SSE client)  ─────►   ├─ POST /sessions          (owner = verified uid)
 └─ /plan workspace: PlanningBrief · ConciergePanel ·       └─ POST /chat/stream (SSE) ─► SessionRegistry (memory, per process)
    JourneyRail · PlanSummaryDisplay · FinalizedPlanDisplay                               └─► RunManager (one run per session)
                                                                                              └─► LangGraph main graph
   START → input_guard ──(blocked)──────────────────────────────────────────────► close_early ─┐
              │ classify_intent (deterministic; banned words, no-treatment → ask)                │
              ▼                                                                                  │
          medical_dept (subgraph: planner LLM + KB tool + budget gate + recovery check)          │
              │ route_after_medical: stopped / budget stop / no options / NEEDS_REVIEW → close_early
              ▼  ── interrupt_before travel_dept  (HITL: user picks a medical option) ──         │
          travel_dept (planner LLM + flights/hotel/visa/weather tools + verifier LLM)            │
              │ route_after_travel: needs accepted PASS for exactly the selected flight+hotel    │
              ▼  ── interrupt_before logistics_dept (HITL: user picks hotel) ──                  │
          logistics_dept (planner LLM + logistics tools)                                         │
              │ route_after_logistics: stopped → close_early; PASS binding re-checked            │
              ▼  ── interrupt_before finalize (HITL: user picks logistics) ──                    │
          finalize (deterministic budget summary) ──► output_guard ──► END ◄─────────────────────┘
```

Sources: `ai_service/src/agentic/graph/graph.py:368-499` (routing, nodes, `interrupt_before=["travel_dept","logistics_dept","finalize"]`), `graph/server.py:63-82` (checkpointer, `enable_interrupts=True`), `ai_service/main.py:151` (every route except `/health` behind `current_identity`).

### 1.1 Comparison with the conceptual flow in the brief

| Conceptual step | Implemented? | Where | Note |
|---|---|---|---|
| Intent understanding / routing | **Yes, deterministic** | `graph.py:76 make_input_guard_node`, `graph.py:129 classify_intent` | It is not an LLM intent classifier. There is no multi-intent routing: one fixed pipeline. |
| Planning workflow | Yes | LangGraph main graph | **Code-orchestrated** with a fixed order, not an autonomous agent that chooses the next step |
| Medical planning | Yes | `graph/subgraphs/medical_subgraph.py`, `agents/medical_planning_agent.py` | LLM planner with structured output and an allow-listed tool set |
| Travel arrangement | Yes | `travel_subgraph.py`, `agents/travel_arrangement_agent.py` | Tools are stubbed unless `EXTERNAL_TOOLS=live` (C1) |
| Travel logistics | Yes | `logistics_subgraph.py` | |
| Verification | Yes | `agents/verification_agent.py` + deterministic `medical_recovery.py`, `models/verification.py:303 is_pass_for` | The model's verdict is accepted only through deterministic binding |
| Human approval / HITL | Yes | `interrupt_before` + `main.py:_select`/`_redo`/`_parse_user_decision` | Three pauses, plus the over-budget review |
| Finalization | Yes | `graph.py:239 make_finalize_node`, `route_after_logistics` | |
| Final plan | Yes | SSE `result` → `FinalizedPlanDisplay` | Kept in browser memory only (not saved) |

**Architecture change since the FYP:** the FYP described "an LLM-based single-agent system: a central Planning Agent … delegates tasks to … Medical Planning Tool, Travel Arrangement Tool and Travel Logistics Tool" (FYP §1.5, §5.1). Today the LLM no longer chooses the order of steps; a LangGraph graph fixes it, with deterministic gates between LLM steps. The project's own ADR (`docs/adr/ADR-001-agentic-workflow.md`) and README say so ("a code-orchestrated workflow with LLM steps inside it, not an autonomous multi-agent system").

---

## 2. Requirement → Implementation → Test → Evidence matrix

Status: **PASS** = implemented and offline-tested today; **PARTIAL** = implemented but part not verifiable offline; **BLOCKED** = needs permission or environment; **GAP** = not implemented.

### 2.1 Identity and ownership

| Requirement | Implementation | Tests (2026-11-28 run) | Evidence level | Status |
|---|---|---|---|---|
| Authentication boundary on every route but `/health` | `main.py:151` `APIRouter(dependencies=[Depends(current_identity)])`; `auth/dependency.py` | `test_route_inventory.py`, `test_auth_dependency.py`, `test_auth_api.py` | Offline + **real HTTP today**: `/sessions` and `/chat/stream` return 401 without a token, `/health` returns 200 (`03` §2) | **PASS** (offline + local HTTP) |
| No auth bypass setting; emulator refused | `auth/settings.py` (`REFUSED_VARS`, "There is no setting that turns authentication off") | `test_auth_settings.py` | Offline | **PASS** |
| User identity propagation | `_with_verified_identity` (`main.py:944`): the request's user id is replaced by the verified uid | `test_auth_api.py`, `test_session_ownership.py` | Offline | **PASS** |
| Session ownership / cross-user protection | `session_registry.py`: lookup key is (verified uid, public session id); `SessionNotFound` is the same for unknown and foreign sessions | `test_session_ownership.py`, `test_thread_isolation.py` | Offline | **PASS** |
| Profile and plan ownership (Firestore) | `firestore.rules` per-uid paths; frontend `artifacts/{appId}/users/{uid}/…` | `frontend/test/rules/*` (emulator rules tests, **not run today**: they need the emulator) | Historical emulator run (owner-reported); not re-verified | **PARTIAL** |

### 2.2 Agent workflow

| Requirement | Implementation | Tests | Status |
|---|---|---|---|
| Intent recognition (deterministic refusal of banned and unrecognised requests, 0 model calls) | `classify_intent`, `UNRECOGNISED_MESSAGE` (`graph.py:115`) | `test_ws_f_e2e_acceptance.py` (E2E_04b), DRY L03/L04 | **PASS** (deterministic part). LLM understanding: **NOT TESTED** (live) |
| Routing / node transitions | `route_after_*` (`graph.py:368-431`) | `test_graph_flow.py`, `test_r7a_logistics_routing.py`, `test_od3_logistics_result.py` | **PASS** |
| Tool selection allow-list per agent | `agents/*_agent.py` tool lists | `test_agent_tool_permissions.py` | **PASS** |
| Tool parameter validation / output normalization | Pydantic models in `models/`, `graph/subgraphs/tool_outputs.py` | `test_tool_outputs.py`, `test_tools_common.py`, per-tool tests | **PASS** |
| Repeated / excessive tool calls bounded | `test_tool_call_limits.py`, `graph/retry_budget.py` | `test_tool_call_limits.py`, `test_od4_retry_budget.py` | **PASS** |
| Error and timeout behaviour | `retry_classification.py`, `test_p01_s4_timeout.py`, `test_gemini_transport_bound.py` | as named | **PASS** (offline fault injection) |
| External tools off by default (stub) | `tools/async_http.py` `EXTERNAL_TOOLS` (anything but `live` → stub), exact-host allow-list, redirects re-checked | `test_external_tools_switch.py`, `test_async_http_tools.py` | **PASS** |

### 2.3 HITL

| Requirement | Implementation | Tests | Status |
|---|---|---|---|
| Interrupt is reached; the workflow genuinely pauses | `interrupt_before` with a checkpointer (`server.py:82`) | `test_graph_flow.py`, `test_e5a_workflow.py`, replay capture today (`03_failures.json`) | **PASS** |
| User response validated against the paused step | `_pending_step`, `_pick_card`, `_check_logistics_approval` (`main.py:384-605`) | `test_r3_hitl_input.py`, `test_r2b_verified_selection.py` | **PASS** |
| Free text at a pause never resumes | `_parse_user_decision` (`main.py:334`) | `test_r3_hitl_input.py`, DRY L09, replay scenario 6 | **PASS** |
| Unknown option is refused (no silent fallback) | `_pick_card` raises `InvalidDecision` | `test_r3a_*` (frontend), `test_r3_hitl_input.py` | **PASS** |
| Rejection respected / redo | `_redo` (`main.py:614`); downstream marked stale (`main.py:589`) | `test_r3_s1_redo_session.py` (6 Postgres-only cases **skipped**) | **PASS** (memory); Postgres variant **BLOCKED** |
| Duplicate / concurrent resume | `session_runs.py`: one run per session, "session busy" | `test_session_runs.py`, `test_disconnect_integrity.py` | **PASS** |

### 2.4 Medical recovery (strict owner policy Q6)

| Rule | Implementation | Tests | Status |
|---|---|---|---|
| PASS needs a real `treatment_date` **and** approved evidence | `models/medical_recovery.py:158 check_medical_recovery` (rules 1–4 in its docstring) | `test_s6b1_recovery_check.py`, `test_ws_c_*`, `test_e3_recovery_disclosure.py` | **PASS** |
| Missing treatment date → INCOMPLETE | `RecoveryRule.TREATMENT_DATE_MISSING` | DRY L07; `test_s6b0_treatment_date_contract.py` | **PASS** |
| Missing evidence → INCOMPLETE; the planner's estimate is never used | `planner_estimate_days` is display-only (`medical_recovery.py:95`) | replay scenario 2 (production registry approves nothing → INCOMPLETE, verifier not called) | **PASS** |
| Trip length or default stay can't substitute | rule 1 precedes the date arithmetic | `test_s6b1_*` | **PASS** |
| The shipped registry is empty | `ai_service/src/data/recovery_evidence.json` | `test_ws_c_*` | Consequence: outside demo mode, recovery is **always INCOMPLETE** (by design) |
| Synthetic evidence can't reach production | registry calls `refuse_in_production()` (R-3) | ISO1–3 | **PASS** |
| Dormant non-strict `policies/recovery.py` | no runtime consumer (static check, PG-35) | — | Open hygiene item (`09`) |

### 2.5 Budget

| Rule | Implementation | Tests | Status |
|---|---|---|---|
| 20% tolerance (unchanged) | `policies/budget.py:8 BUDGET_TOLERANCE = 0.20`; strict `>` in `budget_gate.py` | `test_ws_c_budget_gate.py`, `test_e22_budget_lite.py`, `test_w2_3_budget_validation.py` | **PASS** |
| Unknown cost never counted as 0 | `GateState.COST_UNKNOWN`; the UI shows "N/A · Unknown · not provided" and "Known costs so far (incomplete)" (seen in today's recording) | `test_c1_money` (FE), `test_e24_budget_view` (FE) | **PASS** |
| Currency mismatch never silently ignored; no conversion | `CURRENCY_MISMATCH`, `CURRENCY_UNKNOWN` (`budget_gate.py:48-52, 113-133`) | `test_e20_*`, `test_e21_*`, DRY L05, replay scenario 4 | **PASS** |
| Budget stop prevents continuation | `route_after_medical` → `close_early` (`graph.py:376`) | `test_w2_3_budget_validation.py`, FE `w2_3_budget_stop` | **PASS** |
| Over budget → explicit approval → resume | `_approval_update` (`main.py:485`) | DRY L06, replay scenario 3 | **PASS** |
| Profile correction then a new plan | The plan uses the profile it started with (`useMedicalAgent.ts:209`); the copy says "start a new plan" (Phase 5 §11.1) | FE `w2_3_budget_stop`, `s6b0_profile_sync` | **PASS** |
| Domestic budgets in MYR | Profile field is "Budget in US Dollars" (`profile/index.tsx:336`); MYR against a USD price is refused | replay scenario 4 | **GAP** (`G-P1-03`) |

### 2.6 Finalization

| Rule | Implementation | Tests | Status |
|---|---|---|---|
| Finalize only with an accepted verification PASS for exactly the selected flight and hotel | `is_pass_for` in `route_after_travel` and `route_after_logistics` | `test_p01_reapproval_and_finalize.py`, `test_p01_verdict_acceptance.py`, `test_p01_model_verdict.py` | **PASS** |
| A stale approval can't authorise a changed plan | the binding is to the exact pair; a redo marks downstream stale | `test_p01_s5_reapproval.py`, `test_s6b2_*` | **PASS** |
| Incomplete or rejected requirements block finalization | `close_early` paths; the recovery INCOMPLETE stop | replay scenario 2 | **PASS** |

### 2.7 Persistence (three separate things)

| Layer | Actual implementation | Verified durability | Status |
|---|---|---|---|
| 1. Finished-plan persistence | **None.** It is kept in React state only (`SessionContext.tsx:289-296`); the UI says so (`PLAN_NOT_SAVED_NOTE`) | n/a | **GAP** (owner decision D-A0 / P7-OD-04 open) |
| 2. LangGraph checkpoints | In-memory `MemorySaver` by default; Postgres if `POSTGRES_URI` is set and reachable, otherwise a silent fallback to memory in dev (`server.py:63-77`) | Postgres restart tests exist but were **skipped** (15 tests; no throwaway DB authorised). The last verified run was on 2026-11-18 (historical). | **PARTIAL / BLOCKED** |
| 3. Session registry | Memory-only, single process (`session_registry.py:1-7`, AUTH-OD-06) | Lost on restart by design | **As designed, not durable** |

There is no claim of restart durability or multi-instance consistency.

---

## 3. Observations that matter for the demo narrative

1. **Agentic, but bounded:** the LLM plans *inside* steps; code decides *between* steps. This is the main engineering point, and it is honest to present it as such.
2. **The original FYP integration failures** (null and non-string responses, missing UserID/SessionID) are addressed structurally: typed SSE events, a generated contract schema (types match, `02`), and verified-uid-only sessions. See `ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md`.
3. **The KB is a keyword lookup over SQLite**, not dense RAG. The RAG method comparison (`05A`) is a separate synthetic experiment and has not changed the runtime.
