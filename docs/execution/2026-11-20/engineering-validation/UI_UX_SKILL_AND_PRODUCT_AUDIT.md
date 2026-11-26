# UI/UX skill research and product audit

Nothing installed or changed. A UI/UX **skill** helps produce consistent designs; UI/UX **evaluation** needs
evidence from users completing tasks. GoWell has neither formal usability evidence nor a design skill installed.

## Skills found
| Skill | Source | Capabilities | Dependencies / risk | Suitability |
|---|---|---|---|---|
| `frontend-design` | official `anthropics/skills` (GitHub API listing, 2026-11-20); also cached in `~/.claude/plugins/marketplaces/claude-plugins-official/plugins/frontend-design` (71-line SKILL.md) | aesthetic direction, typography, avoiding templated look | none; instructions only | Useful but aesthetic-first; healthcare needs clarity and trust over distinctiveness |
| `webapp-testing` | official `anthropics/skills` | browser testing of web apps (Playwright-based, per name; contents not read) | needs Playwright | **Most relevant**: maps to the B3 gap (finalize, reload, restart). Read before deciding |
| UI UX Pro Max (`ui-ux-pro-max` core) | `nextlevelbuilder/ui-ux-pro-max-skill` (MIT, org, v2.15.0; analysed 2026-11-19) | local CSV/JSON design database and search scripts; no runtime network calls | Python scripts write files; the **plugin suite** adds scripts that read `GEMINI_API_KEY`/`GOOGLE_API_KEY` and call third-party image APIs, and `npx` commands | Core skill only, pinned, if ever adopted; never the suite in this repo |

## Product audit (existing screens: `frontend/pages/{index,login,register,profile,plan,plan/history}`, `components/displays/*`)
| Area | Evidence | Finding | Severity |
|---|---|---|---|
| Information architecture / journey | pages list; HITL in `ChatHistory` + `PlanSummaryDisplay` | chat-centred journey with option cards at each pause; history page exists | — |
| Persistence of results | `SessionContext.tsx` (FE-01) | history shows sessions without plans; reload loses chat and cards | High |
| Accessibility | 2 `aria-*`, 2 `role=`, 0 `aria-live`, 0 `tabIndex` across pages + components | streamed status and new option cards are not announced to screen readers; keyboard focus not managed when cards appear | High |
| Forms and validation | profile page; strict date validation server-side (S6-B1) messages | errors come back as chat text after submission rather than inline field errors | Medium |
| Loading / streaming | `agentStatus` text; `LoadingSpinner` | progress is text only; no step indicator for the 3 approval stages; no request timeout message (AG-07) | Medium |
| Duplicate actions | option buttons have no disabled state while loading (CONC-01) | double click can send two choices | Medium |
| HITL approval | cards + regenerate; logistics approval via card click (code comment: temporary) | approval meaning ("this approves the plan step") is implicit | Medium |
| Evidence and provenance | `planView.ts` `SOURCE_LABELS` ("seed data, not a live record…", "not verified", "not a quote") | strong, explicit labelling; DATA-06 status not shown yet | Strength |
| Budget | E-2/W2-3 cards ("BUDGET NEEDS ATTENTION"), unknown never 0 | honest; dense text | Low |
| Recovery and dates | E-3 recovery display, S6-B1 messages | correct semantics; wording technical | Low |
| Responsive layout | 67 `sm:/md:/lg:` utilities | some responsive handling; not tested on devices | Unverified |
| Trust and uncertainty | demo banner, synthetic labels, provenance labels | good basis | Strength |
| Error states | network error message shows the backend URL | technical detail to end users | Low |

## Minimal plan (in order; each needs frontend-change approval)
1. Accessibility basics: `aria-live="polite"` on agent status and streamed text, focus to the first new option
   card, labelled buttons (S).
2. Disable option buttons while a request is running (S; also reduces CONC-01 at the UI).
3. Three-step progress indicator (medical → travel → logistics → final) (S).
4. Read the official `webapp-testing` skill, then extend B3 to finalize/reload (M; skill install needs approval).
5. A 5-user task test with the demo scenario (task completion, errors, time) for real UX evidence (M).
