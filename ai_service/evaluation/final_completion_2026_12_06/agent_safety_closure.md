# Agent safety and evidence-boundary closure (2026-12-06, pass 3)

Each fix is the narrowest possible, with regression tests and before/after evidence. The "before" runs were made by temporarily removing the fix (or stashing the files) and re-running the new tests; the code was then restored and re-verified.

## 1. Model-written source claims (S-04)

**Can unsupported model-generated source claims enter trusted results? No.**

**Before:**
- The planner's own `provenance` (e.g. `source: "Medical Knowledge Base"`, confidence 1.0, `is_mock_data: false`) and invented `supporting_evidence_ids` were stored on the option as written.
- The UI never trusted them (`planView.ts`), but they sat in the fields the backend reads as evidence.
- `MedicalSafetyPolicy.medical_evidence_linked` accepts "provenance or evidence ids", so a fabricated provenance would have satisfied it. That policy engine is **not wired into the runtime** (no caller of `run_policies`); the exposure was latent.

**Fix:** `models/medical.quarantine_source_claims()`, called in `node_medical_planner` right after the system-owned catalogue stamp.
- The model's provenance and evidence ids are kept **for audit** in `model_claimed_provenance` / `model_claimed_evidence_ids`. Both are system-owned, hidden from the LLM and frontend schemas, and overwritten if the model sends them.
- `provenance` is cleared. A synthetic declaration (`is_mock_data: true`) only lowers trust, so it is kept, with zero confidence and authority and a fixed system source text.
- Only evidence ids naming a KB record this option's clinic or treatment actually matched (`catalogue_match`) remain.
- Nothing is ever raised to a verified status.

**Contract:** the frontend schema is unchanged (`gen_frontend_types --check` exit 0). The demo fixture `frontend/test/fixtures/e5a_demo_workflow.json` was regenerated from the backend's real output, as its pinning test requires. Diff: 8 options gained the two audit fields, and the synthetic provenance source text changed. No frontend code reads that text.

**Tests:** `test_source_claim_boundary_20261206.py`, 10 tests, including two runtime tests through the real graph. **Before: 2 runtime tests failed. After: 10/10.**

Correction made during the full regression: the first version of B10 used the `kb_rights_gate_neutral` fixture. A governance test (`test_staged_live_lifecycle_20261204.py::test_gate_neutralising_fixture_is_test_only_and_used_only_by_designated_modules`) allows that fixture only in designated modules, and it failed. The governance test was **not** changed. Instead, B10 now keeps the rights gate on and supplies the system-owned catalogue match directly (a one-entry `Catalogue`). The demo fixture was regenerated a second time after `medical_stop` was added (diff: `medical_stop: null` on 3 card payloads, nothing else).

## 2. City stop and HOLD (S-06)

**Can free text during HOLD silently resume planning? No.**

**Before:**
- The IC-2 city stop (no proposed clinic in the chosen city) was sent as an **empty travel pause**, so the composer offered a travel redo.
- Pass 2 made the backend refuse that redo (P1-A).
- Pass 3 found a deeper gap. The stop ends the run, so the pending-choice HOLD did not apply, and **free text sent to the API started a new run on the stopped session, which re-planned the medical step from a message.** The same was true after the budget stop.

**Fix:**
- **Backend:**
  - The city stop is labelled `planning_type: medical_plans`, `output: []`, `medical_stop: "city_mismatch"`. The budget stop now carries `medical_stop: "budget"`.
  - Free text after either stop returns `STOP_HOLD`: nothing runs and nothing is written. The stop is shown again with "Your message wasn't used…".
  - Travel and logistics redo stay refused.
- **Frontend:** `composerRoute` closes the composer for the city stop (reason `city`), with its own message and a "Start a new plan" action. A medical stop without the marker (an older session) keeps the budget reading.

**Explicit actions:**
- A structured medical **redo** (the regenerate action) remains allowed. It is an explicit user action, and it re-runs the planner with every guard: IC-1, IC-2, governance, budget.
- Selecting the removed option is refused (`InvalidDecision`); nothing is written.
- Old sessions get the new label automatically, because the payload is computed from state at read time.
- Reconfirmation for old sessions is unchanged and still covered by the existing R3 tests (`test_r3_hitl_input.py`), which run in the full suite.

**Tests:**
- `test_city_stop_redo_20261206.py`, 11 tests:
  - label;
  - restore and reopen;
  - free text ×3 (including a clinical question);
  - invalid selection;
  - travel and logistics redo refused;
  - medical redo allowed;
  - control: free text on a fresh session still starts a request;
  - unit rule.
- `frontend/test/p4_composer_route.test.mjs`: 3 new tests (CR7–CR9).

**Before (backend): 5 failed (label ×2, HOLD ×3). After: 11/11.**

### 2a. Free text at any pause shown from an ended run (found by the local LLM pass, L09)

**Found:** the first pass-3 Ollama staging run failed L09 in both KB modes ("yes go ahead" after the over-budget review: `state_unchanged_after_free_text` FAIL, "no graph run after the free text" not true). The over-budget review ends the run (`NEEDS_REVIEW`) but is shown as a medical pause with options (`_early_stop_payload`). The HOLD checked only `snapshot.next`, which is empty after an ended run, so the text started a new run and the options were re-planned from the message. The same applied to every pause built by `_early_stop_payload` (over-budget review, pending travel review, budget and city stops, missing details).

**Fix (`ai_service/main.py`):** `_prepare_stream_input` holds free text whenever the session is at a pending step **or** at a pause shown from an ended run (`_early_stop_of`). Order is unchanged: the clinical boundary first (clinical HOLD), then `STOP_HOLD` for the budget and city stops, else `HOLD`. The held reply re-shows the same pause with the hold note. Structured actions (select, regenerate) are unchanged.

**Tests:** `test_ended_run_hold_20261206.py`, 6 tests (free text ×3 held with state and agent call counts unchanged; held reply shows the same options and the note; a clinical question gets the clinical hold; an explicit selection still works). **Before (fix reverted): 4 failed, 2 passed. After: 6/6.** Real local-LLM rerun after the fix: **L09 PASS in both KB modes** (`pass3/ollama/local_staging_*.json`; the failing run is kept as `pass3/ollama/before_fix_governed_L09_FAIL.json`).

## 3. Error handling (S-05, S-08)

| Item | Before | After |
|---|---|---|
| Serper 401/403 (invalid key) | `error: "403"`, category `PROVIDER_ERROR`, full traceback logged | "Search provider refused the request (HTTP 403): authentication failed. Check that SERPER_API_KEY is valid." Category `AUTH`, one log line, key never shown |
| Serper other HTTP status | raw text, traceback | "Search provider returned HTTP 503.", one line |
| Open-Meteo 400 (out-of-window date) | traceback logged with the coordinate URL; "Weather provider is unavailable." | "No forecast is available for that date or place.", one line, no URL |
| C1 refusal / timeouts | typed | unchanged (non-HTTP text kept, so `POLICY_BLOCKED` / `TIMEOUT` still apply) |
| Unexpected exceptions | traceback | traceback kept (bugs should stay visible in server logs; never sent to the user) |
| MCP vs agent errors | n/a | `failure_source` on every MCP result |
| Ollama timeout and connection | pass-2 fix (`retry_classification` OpenAI branch) | unchanged; its 93 classifier tests run in the full suite |
| Retry of non-idempotent actions | — | MCP retries one read-only GET at most; no booking or payment tool exists |

**Tests:** `test_provider_error_handling_20261206.py`, 7 tests. **Before: 5 failed. After: 7/7.**

**Real re-check after the fix** (`pass3/external/error_path_recheck_2026-12-06.json`, free calls):

| Case | Real result | Category | Tracebacks logged | Key in output/logs |
|---|---|---|---|---|
| R1 Open-Meteo, date in window | success, "Weather retrieved for Kuala Lumpur on 2026-12-09." | — | 0 | — |
| R2 Open-Meteo, date beyond window (real HTTP 400) | "No forecast is available for that date or place." | — | 0 | — |
| R3 Serper, deliberately invalid key (real HTTP 403) | "Search provider refused the request (HTTP 403): authentication failed. Check that SERPER_API_KEY is valid." | `AUTH` | 0 | no |
