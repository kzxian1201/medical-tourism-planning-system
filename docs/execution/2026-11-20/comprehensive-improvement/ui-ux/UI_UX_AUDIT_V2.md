# UI/UX audit v2 (supersedes parts of `engineering-validation/UI_UX_SKILL_AND_PRODUCT_AUDIT.md`)

Method: static review of current source (no dev server, no user test). Changes vs v1 audit: ER-5 (duplicate
choice risk overstated for the card path), ER-6 (one `role="status"` exists), plus new findings A-3..A-6, IR-2, IR-5.

| Area | Verified finding | Register |
|---|---|---|
| Plan history | finalized plans are never saved; history entries show "In progress" | IR-4 |
| Evidence provenance | strength: explicit labels in `lib/planView.ts` (`SOURCE_LABELS`, KB record date note) and per-card sources; weakness: 10 px grey text | A-6 |
| Unknown / incomplete states | strength: unknown cost never 0; INCOMPLETE recovery shown with reasons (`FinalizedPlanDisplay.tsx:111`) | — |
| Cost presentation | honest (budget-needs-attention, currency kept); dense | — |
| Recovery information | correct semantics; disclaimer at 11 px | A-6 |
| Medical disclaimer placement | `MEDICAL_CONFIRM_NOTE` only on the finalized plan (`FinalizedPlanDisplay.tsx:150`), not at the medical option cards where the user chooses | new: show at the medical pause |
| Understanding agent decisions | status text only; no step indicator | backlog U-4 |
| Confirmation / approval | implicit approval by card click | IR-6 |
| Accessibility | live regions, focus, dialog semantics missing | A-1..A-7 |
| Interaction reliability | cancel, timeout, reload | IR-1..IR-5 |

Skills (research only, nothing installed): official `anthropics/skills` `webapp-testing` is the most relevant
(browser E2E for the B3 gap); `frontend-design` is aesthetic-first; UI UX Pro Max core only if ever adopted (its
suite reads API keys and calls third-party APIs). A design skill is not usability evidence.
