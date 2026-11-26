# Accessibility gap register (verified against current frontend source, 2026-11-20)

Static source review only; no screen-reader, keyboard or contrast tool was run (no dev server started). Counts
over `pages components lib contexts hooks`: `aria-` 2, `role=` 2, `aria-live` 0, `tabIndex` 0, `<img` 1 / `alt=` 1,
`htmlFor` 3, `onKeyDown` 0, `autoFocus` 0, `.focus(` 0, `<h1` 4 / `<h2` 15 / `<h3` 18. Counts are context, not the finding.

| ID | Gap | Evidence | User impact | Severity | Proposed fix | Acceptance criteria |
|---|---|---|---|---|---|---|
| A-1 | Agent progress and new option cards not announced | `ChatHistory.tsx:63-92` (status/streaming and cards rendered with no live region); only `ServiceModeBanner.tsx:16,24` has `role="status"` | screen-reader users do not learn that the plan step finished or that a choice is required | High | `role="status"`/`aria-live="polite"` on agent status; announce "N options, choose one" when cards appear | NVDA/VoiceOver announces status changes and card arrival |
| A-2 | Focus not moved when cards appear or a step ends | 0 `.focus(` / `autoFocus` | keyboard users must tab through the whole chat | High | focus the options heading on arrival | Tab order starts at the options after each pause |
| A-3 | Modal lacks dialog semantics | `LiquidGlassModal.tsx`: no `role="dialog"`, `aria-modal`, Escape handling or focus trap; used in history (`history.tsx:132`) and profile (`profile/index.tsx:366,378`) | delete/confirm dialogs unclear to assistive tech; focus can leave the dialog | Medium | role, labelled title, focus trap, Escape to close, return focus | axe: no dialog violations; keyboard can complete and cancel |
| A-4 | Option buttons identical label "Select This Option" | `PlanSummaryDisplay.tsx:133-137` | screen-reader button list is indistinguishable | Medium | `aria-label={"Select " + card.title}` | each button announced with its option name |
| A-5 | Plan pages have no `<h1>` | `pages/plan/index.tsx`, `pages/plan/history.tsx` (no `<h1>`) | heading navigation lacks a page title | Low | one h1 per page | one h1 per page |
| A-6 | Very small text for evidence and disclaimers | 24 uses of `text-[9-11px]`; sources `text-[10px] text-gray-500` (`PlanSummaryDisplay.tsx:123`), medical note `text-[11px]` (`FinalizedPlanDisplay.tsx:150`) | provenance and medical caveats hard to read, low contrast on dark glass | Medium | ≥ 12-14 px, contrast ≥ 4.5:1 | contrast checker passes AA |
| A-7 | Form labels partial | 3 `htmlFor`, 5 `<label` for more inputs | some fields rely on placeholders | Medium | label every input | axe: no label violations |
| A-8 | Images | 1 `<img>` with `alt` | — | None found | — | — |
