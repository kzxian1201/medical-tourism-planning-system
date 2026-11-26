# W2-3 — Budget validation in the medical step

Branch `overhaul/2026-11`, base `045948d`. Not committed (owner decision D-6).

**Status update 2026-11-18: ACCEPTED — CLOSED by the project owner, offline regression scope** (browser and
live-model limits remain open). The original status line below is kept as written.

**Status: IMPLEMENTED AND TESTED OFFLINE — NOT ACCEPTED** (2026-11-17). Implementation authorised in the
18–30 Nov execution brief, including the owner decision that a currency mismatch **blocks** rather than
continues. No live model, provider or currency API was called.

## Defects (confirmed in source and by running the strict xfails with `--runxfail` before the change)
The medical step's own budget check (`graph/subgraphs/medical_subgraph.py` `check_budget`) treated:

| Input | Before | Cause |
|---|---|---|
| Budget `0` | "no budget"; travel went ahead | `if not budget` (falsy check) |
| Budget `-500` | a "-700% above your budget" note; travel went ahead | no sign check |
| `"about a lot"` | "no budget"; travel went ahead | unreadable read as absent |
| Budget in MYR, cost in USD | treated as fine; travel went ahead | early `return None` on a currency difference |

All four failed with `('travel_dept',) == ()` or `ACTIVE != ACTIVE`.

## Design
- **Separate validation layer** `validate_budget()` (`medical_subgraph.py`): ABSENT (nothing supplied,
  including empty or whitespace text), VALID (a finite amount above zero in a supported currency) or
  INVALID (zero, negative including `"-500"` text, NaN, infinity, unreadable text, Booleans, a dict
  without an amount or with a non-numeric/Boolean amount, an unsupported or non-text currency, any
  other type). Accepted shapes follow the existing profile contract: a number, numeric text (`"5000"`,
  `"5,000"`, `"3000-5000"` read as its upper bound, as before), a Money / MoneyRange dict or model.
- **Supported currencies** (`SUPPORTED_BUDGET_CURRENCIES`): an explicit list of 21 ISO 4217 codes
  (USD, regional Asian currencies and major ones). The profile page itself only sends USD.
- **`budget_ceiling()` and `check_budget()` are unchanged**, so the accepted E-2 reading of the budget
  (`calculate_budget_tool._budget`, which imports `budget_ceiling`) is unchanged; a test pins
  `budget_ceiling`'s results for the W2-3 inputs.

## Behaviour
- **Invalid budget:** the medical step stops **before any model call** with `NEEDS_INPUT`, a workflow
  error at the medical stage with `details.code = "budget_invalid"` and the message "The budget on your
  profile can't be used: <reason>. Correct the budget on your Profile page (or clear it), then send your
  request again." The attempt is settled as terminal (not retried).
- **Currency mismatch** (valid budget, known cost, different currency): stops after the plan is parsed
  with `NEEDS_INPUT`, `details.code = "budget_currency_mismatch"`, naming both currencies and saying
  GoCare does not convert currencies. No exchange rate is used or fetched; nothing says "within budget".
  An unknown cost is still not a mismatch (nothing to compare), as before.
- **Absent budget:** unchanged (the plan carries on; E-2 states the budget was not provided).
- **Routing:** `route_after_medical` sends a budget stop to `close_early` (no travel, no verifier).
  The early proposal is DRAFT with the stop message as its only next step (`_early_next_steps`).
- **What the frontend receives:** `main._early_stop_payload` returns an `InterruptPayload` with
  `planning_type "medical_plans"`, no options and the message. `PlanSummaryDisplay` shows "BUDGET NEEDS
  ATTENTION" with that message and no retry link (redoing the step reuses the same profile). Before this
  change an empty pause could only show the travel "missing details" or the logistics template.
- **Stale stops:** a later medical run that passes removes earlier budget-stop errors
  (`without_budget_stops`), so a later travel "missing details" stop is not mistaken for a budget stop.

Additive contract change: `update_workflow(..., details=...)` fills the existing
`WorkflowError.details`. No API model, generated type or E-2 file changed.

## Files
`ai_service/src/agentic/graph/workflow_state.py`, `graph/subgraphs/medical_subgraph.py`,
`graph/graph.py`, `ai_service/main.py`, `frontend/components/displays/PlanSummaryDisplay.tsx`;
tests `ai_service/test/agentic/test_w2_3_budget_validation.py` (new, 52),
`ai_service/test/agentic/test_w2_known_gaps.py` (two strict markers removed, assertions unchanged),
`frontend/test/w2_3_budget_stop.test.mjs` (new, 5).

## Evidence (2026-11-17, offline)
- `test_w2_known_gaps.py` + `test_w2_3_budget_validation.py`: 61 passed, 0 xfailed.
- Full backend `python -m pytest -q`: 1,671 passed, 9 skipped, 0 xfailed, **3 failed**, all in
  `test_pytest_collection_config.py` and **not caused by W2-3** (see below). Final run of the whole
  execution (with the evaluation registry checks added): 1,722 passed, 9 skipped, 0 xfailed, the same 3
  failed.
- E-2 group (`test_e20_currency_evidence_boundary.py`, `test_e21_currency_evidence.py`,
  `test_e22_budget_lite.py`, `test_calculate_budget_tool.py`, `test_graph_flow.py`): 142 passed.
- Frontend `node --import ./test/support/register.mjs --test "test/*.test.mjs"`: 281/281.
  `tsc --noEmit`: 0 errors. `next build`: 11/11 pages.

## Pre-existing failure found during regression (not fixed; needs an owner decision)
`test_pytest_collection_config.py` (3 tests) copies `ai_service/test/conftest.py` into a throwaway test
tree outside the repository and runs pytest there. Since the test database isolation guard (accepted with
E-5B B1) the conftest's `pytest_configure` imports `ai_service.src.agentic.graph.server`, which is not
importable from that tree, so pytest stops with `ModuleNotFoundError: No module named 'ai_service'`.
The conftest is byte-identical to the 2026-11-17 preservation backup, and W2-3 did not touch it or the
test. With the repository root on `PYTHONPATH` the module passes (8/8), so the failure depends on the
environment: the documented plain `python -m pytest` fails it. The B1 acceptance totals (no failures)
were most likely produced with `PYTHONPATH` set; that is inferred, not verified. A likely fix (install the
guard only when the application package is importable, or put the repository root on the subprocess's
`PYTHONPATH`) touches accepted work, so it is left for the owner (GAP-TEST-1).

## Limitations
- Only same-currency comparison; a non-USD budget can stop a plan whose cost is quoted in USD. That is
  the owner's chosen behaviour until a reviewed exchange-rate source exists.
- The profile page accepts any number in a `type="number"` field; the backend now rejects 0 and negative
  values, the form itself does not.
