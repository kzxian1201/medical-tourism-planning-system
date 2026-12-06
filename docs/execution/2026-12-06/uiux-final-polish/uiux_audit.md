# GoWell MY: final UI/UX polish, audit (6 December 2026)

Positioning is unchanged: production-oriented agentic AI engineering, plus a reproducible concept demo. This audit only covers UI and UX. It changes no business logic.

## 1. Baseline

| Item | Value |
|---|---|
| Released baseline | `main` = `origin/main` = `1230daf` (verified locally before any change) |
| Working branch | `uiux/final-polish-2026-12`, created locally from `main` at the start of the pass |
| Working tree at start | clean (tracked); 9 owner-untracked paths preserved |
| Owner review inputs | `current uiux.odp` (26 Nov). Its screenshots predate the Rain & Paper redesign, so most of them no longer match the code.<br>`uiux.odp` (added by the owner at 18:20 during this pass). It has 3 annotated slides, read below. |

### What `uiux.odp` (6 December) asks for
1. **Homepage hero visual:** "来图不明的照片" (a photo of unclear origin or meaning).
2. **"How planning works":** "色彩搭配上显得不连贯" (the colour combination looks incoherent).
3. **Profile → Manage account:** "折叠 option for 这个部分 – don't want" (no collapse or fold for this section).

## 2. Frontend architecture

- **Stack:** Next.js 15 (pages router), React 19, TypeScript (strict-clean), Tailwind 3 with `@tailwindcss/typography`.
- **Icons and motion libraries:** `lucide-react` icons. `framer-motion` is installed but is not used for the effects covered here.
- **Tokens:** `frontend/tailwind.config.js` (`gw.*` colours, radii, shadows, type scale, motion durations and easings) and `frontend/styles/globals.css` (motion and veil custom properties, material classes).
- **Materials (already in place):**
  - Canvas, Paper (`.gw-paper`), Surface (`bg-gw-rice` with a hairline), Ink (header);
  - Veil, the glass material (`.gw-veil` with the `data-veil` variants panel, float, dialog and popover). It already has fallbacks for missing `backdrop-filter` support, `prefers-reduced-transparency` and `forced-colors`.
- **Motion (already in place):**
  - CSS motion tokens;
  - `motion/useReveal.ts`: one IntersectionObserver, content visible by default, skipped under reduced motion;
  - a global reduced-motion clamp.
- **Legacy, not used by any page:** `LiquidGlassButton`, `LiquidGlassCard`, `LiquidGlassModal` and `hooks/useLiquidGlass`. These were left alone, because deleting them is out of scope.

## 3. Pages and components in scope

| Area | File |
|---|---|
| Homepage (hero, How planning works, example plan, does / doesn't) | `pages/index.tsx` |
| Header / Footer | `components/layouts/Header.tsx`, `Footer.tsx` |
| Profile and Manage account | `pages/profile/index.tsx` |
| Buttons, toggle pills | `components/ui/Button.tsx`, `MultiSelectPillBoxField.tsx` (also used by `SingleSelectPillBoxField`) |
| Dialogs (glass) | `components/ui/Dialog.tsx` (unchanged) |

## 4. Issues confirmed in the current implementation (before screenshots)

Before screenshots were captured at four viewports (wide 1600, laptop 1280, tablet 820, mobile 390), with no horizontal overflow on any route.

| # | Issue | Evidence | Decision |
|---|---|---|---|
| A1 | The hero visual was an arch holding a blank beige shape and a faint motif. It communicated nothing, and on mobile it took about 450 px. Matches owner note 1. | `screenshots/before/home-laptop.png` | Replace it with a labelled illustration of the real workflow steps. No photograph, facility, person, price or provider. |
| A2 | "How planning works" alternated title and description left and right (zig-zag reading). Its markers mixed two colour families: teal outlines and sage fills. Matches owner note 2. | `before/home-laptop.png` | Use two columns (heading and key on the left, one spine on the right) and one colour family for the markers. |
| A3 | Manage account was a collapsed `<details>` with no affordance or description. Matches owner note 3. | `before/profile-laptop.png` | Make it an always-visible section with a clear group for the irreversible actions. Confirmations unchanged. |
| A4 | Controls gave no feedback beyond the colour change and a 0.98 scale. | code | Add a restrained, interaction-driven ripple. |
| A5 | There was no accent for active and selected states. The suggested "Aqua Splash" `#75CFC9` is 1.6:1 on the light canvas. | contrast script | Add `gw-aqua` only as a non-text indicator: on the ink header (5.9:1), as selection halos, and in the hero status dot. |
| A6 | The header descriptor was 13 px at 60% white, and the nav was 15 px. | code | Use 16 px nav, a 14 px descriptor at 70% white (6.2:1) and an 80 px band on wide screens. |
| A7 | The footer was already compact (Phase 5). The concern raised in the 26 Nov screenshots is resolved. | `before/home-laptop.png` | No change. |
| A8 | The example plan and "does / doesn't" sections were coherent, with honest content. | screenshots | No change. |

## 5. The suggested palette and existing tokens

The suggested palette (Paper White, Warm Sand, Sage, Deep Teal, Mist) maps onto existing tokens:

| Suggested colour | Existing token |
|---|---|
| Paper White | `gw-rice` / `gw-paper` |
| Warm Sand | `gw-sand` |
| Sage | `gw-sage` / `gw-decision` |
| Deep Teal | `gw-ink` |
| Mist | `gw-stone` / `gw-mist` |

A second, competing palette was not introduced. Only `gw-aqua` and `gw-aqua-soft` were added.

## 6. Out of scope (unchanged)

The following were not touched:
- agent, RAG, medical policy, HITL or provenance semantics, MCP, auth, sessions, backend, schema, configuration;
- all workflow wording (the step text is unchanged);
- the demo scenario data;
- README and repository metadata.

## 7. Regression risks and coverage

| Risk | Coverage |
|---|---|
| UI-claims source tests (`wsd_ui_claims`) and wordmark markup | Full frontend suite |
| B3 E2E couplings (pill class `bg-white/15`, demo banner, login form) | Signed-out E2E rerun |
| Ripple interfering with clicks, keyboard or submit | Unit tests `u1_ripple.test.mjs` and Playwright interaction checks |
| Destructive confirmations | Playwright: each delete opens an `alertdialog`, focus starts on Cancel, Escape closes it |
