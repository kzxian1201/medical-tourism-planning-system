# E-2 — Budget Lite: acceptance record

Part of the E phase (branch `overhaul/2026-11`). Base: `045948d`. Not committed (owner decision D-6:
no commits before the 30 November 2026 Concept Demo): the changes are in the working tree on top of
`045948d`, together with the earlier uncommitted work.

**Status: ACCEPTED** by the project owner on 2026-11-16, for the Concept Demo milestone, including the
F-1 legacy zero-display fix. This is not a statement of production readiness.

## What E-2 does
The trip budget on the final proposal is an indicative estimate that never hides what it does not know:

- Unknown, missing, boolean, negative or unparseable amounts are UNKNOWN or INVALID, never 0.
- A model-reported price counts only if the parsed output stated its currency (D-4c). That is recorded
  once, at the department node right after parsing, in the system-owned state key `currency_evidence`
  (`ai_service/src/agentic/models/currency_evidence.py`). E-2.0 showed that after a checkpoint
  round-trip pydantic reports every field as set, so the option objects are never used as evidence.
- Amounts in another currency than the budget are kept in their own currency and not counted; nothing
  is converted or summed across currencies.
- Knowledge-base treatment seed ranges count only from fields that state USD (D-3), labelled as seed
  data, not a hospital quote.
- Stay length comes only from valid departure and return dates.
- The return flight is never priced (one-way flight search), so the estimate is always INCOMPLETE (D-14).
  `within_budget` is False when the known costs alone exceed the budget, True only when complete, else None.
- An incomplete budget never blocks the final proposal; it is shown as incomplete.
- The medical 20% budget tolerance (`policies/budget.py`) is unchanged and not used by the budget tool.

Contract (additive): `FinancialSummary.estimated_total` and `FinalProposal.total_estimated_budget` are
`Money | null` (the counted part, never a placeholder 0); `budget_status`, `missing_components` and
per-component `value_class`, `cost_range`, `reported_amount`, `currency_established`,
`counted_in_total`, `required`, `source_date`. The frontend (`frontend/lib/planView.ts`
`toBudgetView`, `FinalizedPlanDisplay.tsx`) shows complete/incomplete, sources, missing parts and the
comparison; a plan without a status is never shown as complete.

## Evidence (executed 2026-11-16)
- Backend: 1477 passed / 9 skipped / 4 xfailed. The 4 xfails are E-2b only (excluded, D-9); the 9 skips
  need `GOCARE_TEST_POSTGRES_URI`.
- Frontend after F-1: 228/228 pass (60 strict C1 gap tests still open, from earlier work);
  `tsc --noEmit` 0 errors; `next build` 11/11 pages (before F-1).
- Targeted read-only audit (Audits A–C): passed; one Low finding (F-1), fixed in two frontend files.
- Before/after snapshots per slice: `E:\Utar\Degree\Y3\FYP\FYP 2\backup\gocare-e2-20261116\`.

## Accepted limitations
1. Return-flight pricing is unavailable, so budget completeness and within-budget confirmation are
   unavailable until a reliable return-flight price source exists.
2. Legacy fields explicitly named `_usd` are interpreted as USD.
3. Plans saved before E-2 with a 0 total show "Not known yet": a historical placeholder 0 cannot be
   told apart from a genuine 0.
4. Live model output has not been validated (E-1 not executed): whether the live model states
   currencies and medical option ids is unknown; if it does not, its prices are shown but not counted.
