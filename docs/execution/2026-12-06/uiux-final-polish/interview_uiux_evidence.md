# GoWell MY: UI/UX evidence for technical interviews (6 December 2026)

Every claim below is backed by code in this repository and the test runs in `uiux_completion_report.md`.

## A. UI engineering decisions

- **Rain & Paper stays the primary language.** A medical-travel planner has to feel calm and credible, not like a futuristic AI dashboard. The material hierarchy gives each surface a job: Canvas; Paper for documents; Surface for work; Veil for things that float; Ink for structure. That makes "what is glass" a rule, not a taste call.
- **Glass is selective.** The `.gw-veil` material (blur, saturation, an edge highlight, a sheen, a layered shadow) is used only on things that float: the concierge, dialogs, popovers and the hero chip. Plan details, prices, warnings, forms and confirmations stay on solid surfaces, so they read the same with glass off. Below 1024 px the floating concierge becomes fully opaque, because it would otherwise sit over text.
- **Ripple is interaction-driven.** It appears only when a control is actually pressed: from the pointer, or from the centre for Enter or Space. There are no idle loops. It is a delegated listener (`lib/ripple.ts`) with no per-component state and no new dependency. Disabled and busy controls don't ripple, so the feedback never contradicts the real state.
- **Tokens keep it consistent.**
  - Colours, radii, shadows, type and motion live in `tailwind.config.js` and the CSS custom properties.
  - The new accent is one token, `gw-aqua`, used only where it has contrast: 5.9:1 on the ink header, and as non-text halos.
  - The suggested palette mapped onto existing tokens, so no second palette was added.
- **Owner feedback was applied literally.** All three annotated issues map to concrete changes:
  - the unclear hero visual became a labelled illustration of the real workflow;
  - the incoherent colours became one sage family for the step markers;
  - "no fold" turned Manage account into an always-visible section.
- **Responsive layout.** "How planning works" is two columns at `lg` (a sticky heading and key, plus one spine) and one column below that, in the same DOM order. Reading order and accessibility order are therefore identical. The hero card is flow-based (no absolute positioning), so it cannot overflow at narrow widths; this was found and fixed by inspecting the mobile screenshot.
- **Accessibility and reduced motion.**
  - One global `:focus-visible` treatment.
  - Pills use `aria-pressed` with a check icon, not colour alone.
  - Destructive actions open an `alertdialog` with focus on Cancel and Escape to close (verified in Playwright).
  - Decorative illustrations and the marker key are `aria-hidden`, because the same facts are in text.
  - `prefers-reduced-motion` removes reveals and ripples; `prefers-reduced-transparency` and `forced-colors` replace glass with solid surfaces.
- **Browser fallbacks.** `@supports not (backdrop-filter)` gives a solid plate. Forced-colors mode uses the system colours; this was observed in Chromium.

## B. Trade-offs

| Trade-off | Choice and reason |
|---|---|
| CSS effects or a rendering library (WebGL / Three.js) | CSS `backdrop-filter`, gradients and masks. It is enough for a restrained material, adds no JS and fails gracefully. A rendering engine would add weight and new failure modes for no product gain. |
| Polish or performance | Blur is 14 px on mobile and 24 px on desktop. Blur is dropped entirely where the concierge covers text on small screens. The ripple is one listener, and its waves are capped and self-removing. No FPS figure is claimed, because none was measured. |
| Transparency or readability | Readability wins. Veils carry a solid inner plate for reading, and content is never placed on glass. |
| Rich animation or accessibility | Short durations (520 ms ripple, 560 ms reveal). Content is visible by default, and reduced motion is honoured globally. |
| Shared components or page-specific styling | Feedback lives in shared primitives (`Button`, pills). Page layouts stay page-local, with no premature abstraction. |
| Tokens or extra abstraction | Only two colour tokens were added. Marker styles are two local constants, not a new component. |

## C. Honest limitations

- Verified in Chromium only. Safari and Firefox rendering of the glass was not checked, though the fallbacks exist.
- No performance measurement: no Lighthouse, FPS or bundle-delta figures.
- The no-`backdrop-filter` fallback was confirmed by its rule being present, not in an unsupported browser.
- No screen-reader session was recorded. Roles, names and focus were checked programmatically.
- The signed-in workspace was not visually re-inspected in this pass (it needs owner test credentials). Its only change is the shared button ripple.
- The profile was inspected through a temporary mocked-session harness, which was deleted afterwards. No real account was used.
- The unused legacy `LiquidGlass*` components were removed on 7 December (see `docs/execution/2026-12-07/portfolio-closure/FINAL_REPOSITORY_STRUCTURE_REPORT.md`).
- The polish is not production-deployed, and GoWell MY remains a concept demo, not a clinical service.
