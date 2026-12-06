# GoWell MY: final UI/UX polish, completion report (6 December 2026)

**Status: `UIUX_POLISH_COMPLETE — OWNER-APPROVED FOR RELEASE`**

The work was built on the branch `uiux/final-polish-2026-12`, based on `1230daf`. On 6 December 2026 the owner authorised one commit, a CI run, and a fast-forward of `main`. The resulting commit and CI run are recorded in the release report for that step.

## 1. Files changed

| File | Change |
|---|---|
| `frontend/pages/index.tsx` | Hero illustration. "How planning works" in two columns, with one-family step markers (`NODE_PAUSE` / `NODE_PLAIN`). |
| `frontend/pages/profile/index.tsx` | Manage account is an always-visible section, with a marked group for irreversible actions. |
| `frontend/components/layouts/Header.tsx` | 16 px navigation, 80 px band on wide screens, aqua current-page underline, ripple on the action button. |
| `frontend/components/ui/Button.tsx` | Adds the `gw-ripple` class to all buttons. |
| `frontend/components/ui/MultiSelectPillBoxField.tsx` | `gw-ripple` on pills, and an aqua halo on the selected pill. The `bg-white/15` B3 token is kept. |
| `frontend/pages/_app.tsx` | Installs the ripple listener once. |
| `frontend/styles/globals.css` | Ripple styles and keyframes. Ripple waves are hidden in forced-colors mode and in print. |
| `frontend/tailwind.config.js` | `gw-aqua`, `gw-aqua-soft` tokens. |
| `frontend/lib/ripple.ts` (new) | Delegated, purely visual ripple. |
| `frontend/test/u1_ripple.test.mjs` (new) | 4 tests of the ripple correctness rules. |

In all, 8 files are modified (+149 / −48) and 2 are new.

## 2. Before and after

| Area | Before | After |
|---|---|---|
| Hero visual | An arch holding a blank shape (owner: "unclear photo"). | An arch holding a paper card labelled **"Illustration · planning steps"**, showing the real steps 03–05 and where the planner waits, plus a glass "You choose at every step" chip. The layout is flow-based, so it never overflows; about 380 px tall on mobile. |
| How planning works | Zig-zag timeline; teal and sage markers mixed (owner: "incoherent colours"). | Two columns on wide screens: a sticky heading, a lead and a visual key on the left, and the seven steps on one spine on the right. One column on mobile, in the same order. Pausing steps are solid deep-sage discs with white numerals (5.5:1); the other steps are outlined sage rings. Step wording is unchanged. |
| Manage account | A collapsed disclosure with no hint of its contents (owner: "don't want a fold"). | An always-visible section: an h2, a one-line purpose and a red-outlined group headed "These actions can't be undone. Each one asks you to confirm first." It has two titled rows (Saved profile / Account). The button labels and confirmation dialogs are unchanged. |
| Header | 76 px band; 15 px nav; 13 px descriptor at 60% white. | 80 px band; 16 px nav at 80% white (7.6:1); 14 px descriptor at 70% white (6.2:1); aqua underline for the current page (5.9:1, non-text). |
| Footer | Already compact (Phase 5). | Unchanged. |
| Feedback | Colour change and scale only. | Ripple on buttons, the header CTA and the toggle pills. |

## 3. Liquid Glass

The existing `.gw-veil` material is the Liquid Glass layer:
- a tinted backdrop blur: 24 px on desktop, 14 px on mobile, `saturate(150%)`;
- a light-catching 1 px edge, a soft sheen and a layered ambient shadow;
- variants for panel, float, dialog and popover.

Glass is used only for things that float: the concierge panel, the floating opener, dialogs, popovers and the hero chip. Content stays on solid Paper and Surface. This pass did not add glass to any content card.

Fallbacks, all present and verified:
- `@supports not (backdrop-filter)`: a solid `#F5F7F4` plate. The rule was confirmed present in the served CSS.
- `prefers-reduced-transparency`: a solid plate, no blur.
- `forced-colors`: system Canvas colours. Confirmed in Chromium: the veil background becomes `rgb(255,255,255)`.

## 4. Ripple

`lib/ripple.ts` uses one delegated `pointerdown` and `keydown` listener for any `.gw-ripple` element.
- **Starting point:** the wave starts at the press point. Keyboard presses start from the centre.
- **Timing:** it expands and fades over 520 ms.
- **Layering:** it is painted under the label: the host is `isolation: isolate` and the wave sits at `z-index: -1`.
- **Colour:** `currentColor` at an opacity of 0.2 or below.
- **Behaviour:**
  - It never calls `preventDefault` or `stopPropagation`.
  - It adds no delay.
  - It does nothing on disabled, `aria-disabled` or `aria-busy` controls, or under `prefers-reduced-motion`.
  - The wave is `aria-hidden` with `pointer-events: none`.
  - Each wave removes itself.
  - At most 2 waves exist per control.

## 5. Tests executed (6 December 2026, local Windows, Node 22, Chromium via Playwright)

| Check | Result |
|---|---|
| Frontend unit suite (`node --test test/*.test.mjs`) | **354 / 354 pass**: 350 existing plus 4 new ripple tests, run on the final code at 15:29 UTC. |
| TypeScript, `tsc --noEmit -p tsconfig.json --strict` | **0 errors** |
| Lint (`next lint`) | **No warnings or errors** |
| Generated types in sync (`gen:types` + `git diff`) | **In sync** |
| Production build (`next build`) | **Compiled successfully**. `/` First Load JS is 239 kB and `/profile` is 275 kB. Pre-change sizes were not measured, so no size delta is claimed. |
| Signed-out browser E2E, B3 (final build, `next start`, demo-mode backend) | **4 passed, 3 skipped** (need a test account), **1 deselected** (it would sign in against the configured Firebase project) |
| Signed-out browser E2E, final-closure (FC01–FC08) | **8 passed** |
| Playwright interaction checks | All passed; see the table below. |
| Contrast (WCAG formula) | All text uses are 4.65:1 or higher; aqua is used only on ink (5.9:1) or as a non-text decoration. |
| Horizontal overflow | 0 px on 5 routes × 4 viewports (intermediate build). The final build was re-checked on the homepage and profile at laptop and mobile: 0 px. |

Playwright interaction checks:
- **Pill:** click toggles `aria-pressed` and produces a wave, which is gone after 1 s. Six rapid presses leave at most 2 waves.
- **Keyboard:** Space on a focused pill toggles it.
- **Disabled controls:** the disabled "Sync profile data" button produces no wave.
- **Reduced motion:** no wave is created, and 0 reveal blocks stay hidden.
- **Manage account:** visible with no interaction, and contains no `<details>` element.
- **Delete account / Delete saved profile:** each opens an `alertdialog`, focus starts on Cancel, and Escape closes it.
- **Focus ring:** visible on the header link.
- **Page errors:** none.

Profile screenshots and checks used a **temporary, uncommitted harness page**. It rendered the real `ProfilePage` with a mocked session (no Firebase identity, no network writes) and was deleted before the final test run. Because of the harness, the header in those screenshots shows the signed-out state. No signed-in browser journey was run.

## 6. Evidence

These files in `screenshots/` are committed:

| File | Shows |
|---|---|
| `before/home-laptop.png` | Homepage before: the blank arch hero, the zig-zag "How planning works" and its mixed marker colours |
| `before/profile-laptop.png` | Profile before: Manage account collapsed (mocked-session harness, so the header shows the signed-out state) |
| `after/hero-laptop.png`, `after/hero-mobile.png` | The labelled hero illustration and its glass chip (dev server, so the service-mode banner reads "unknown") |
| `after/journey-laptop.png`, `after/journey-mobile.png` | "How planning works": two columns with one-family markers, and the mobile stack. In the element capture, the sticky service banner overlaps the top of the laptop image. |
| `after/manage-laptop.png`, `after/manage-mobile.png` | Manage account, always visible |
| `after/verify2.json` | Final-state checks: Manage account visible with no `<details>`, both delete confirmations, focus on Cancel, Escape closes, no overflow, no page errors |
| `after/interaction.json` | Ripple, keyboard, disabled state, reduced motion and glass fallback. Its `chevron_rotated` and `manage_open_by_keyboard` fields come from the intermediate collapsible design that the owner's note removed. `delete_account_opens_confirm_dialog: false` was a probe error (it queried `dialog`, not `alertdialog`); `verify2.json` re-checks it correctly. |

The other captures (tablet and wide views, and full-page profile views) stay local and uncommitted.

## 7. Remaining limitations

- No signed-in browser journey: it needs owner test credentials. The plan workspace (concierge, option cards, final plan) was not visually re-inspected in this pass, because its only change is the shared button ripple.
- Browser coverage is Chromium only. Safari and Firefox `backdrop-filter` rendering was not checked, though the fallbacks are in place.
- No performance measurement: no FPS, Lighthouse or bundle-delta figures are claimed.
- The no-`backdrop-filter` fallback was verified by the presence of its rule, not in a browser that lacks support.
- No screen-reader session was run (NVDA or VoiceOver). Semantics were checked through roles, names and focus behaviour.
- The legacy `LiquidGlass*` components are unused dead code and were not removed.
- Demo script §0 disclosure 3 was updated in the UI release commit. Disclosures 4 and 5 (retrieval default, session persistence) were corrected afterwards in the portfolio closure pass (`docs/execution/2026-12-07/portfolio-closure/`).
