# C2 — Frontend P0: render safety of option cards and money values

Part of the C2–R5 phase (branch `overhaul/2026-11`). Base: `1deb997` (C1 regression tests).

## Problem
The plan page builds every option card in one render (`PlanSummaryDisplay.tsx`, `cards = output.map(toOptionCard)`).
Some values in an interrupt payload made `frontend/lib/planView.ts` throw, so the whole option list
disappeared and the user could not choose anything:

| Input (any card in the list) | Error | Where |
|---|---|---|
| a price that is `true`/`false` | `Cannot use 'in' operator to search for 'amount'` | `formatMoney` |
| `{amount: null}`, `{min: null, max: null}` | `Cannot read properties of null (reading 'toLocaleString')` | `formatMoney` |
| `accessibility_features` that is text, an object or a number | `o.accessibility_features?.join is not a function` | `toOptionCard` (hotel) |
| an object as hotel name, clinic location, airline names or route summary | React: "Objects are not valid as a React child" | `toOptionCard` |

Free-form logistics suggestions reach the frontend with these shapes: on the current backend any
item that fails `MedicalPlanOption` validation is sent unchanged, and R3/O-1 sends all logistics items
unchanged. Non-throwing cases also showed made-up prices ("USD NaN", "USD 12" for a text amount,
"USD 5 – 1" for a reversed range).

## Change (`frontend/lib/planView.ts` only)
- `formatMoney` never throws. It is strict: anything that is not a usable amount shows `N/A`
  (`FALLBACK_MONEY`) — booleans, null/text/non-finite amounts, reversed or incomplete ranges, blank text,
  arrays. A blank currency falls back to `USD`. Valid values are formatted exactly as before.
- `optionCardId(option, index)` is new and exported. It contains the existing card-id expressions,
  moved without change; `toOptionCard` uses it. The id is what a click sends as `selected_id`, and the
  backend matches it with the same rule, so it must not change. Tests compare it with a frozen copy
  (`frontend/test/support/oracle.mjs`, unchanged) over 2,000 generated JSON items and all recorded
  payloads, and with the ids computed by the backend.
- Every display field of a card is text: object-valued labels show nothing (or the existing
  fallback: `Flight`); `accessibility_features` is joined only when it is a list; a hotel without a
  usable name shows `Hotel name not provided`.
- Not changed: components, API contract, generated types, backend, card ids.

## Tests and scope
C1 marks known gaps with a strict expected-failure helper (`gap(...)`): the test fails if the gap is
fixed and the marker is still there. C2 turns the markers of the gaps it fixes into plain tests; the
assertions are unchanged.

**C2 owns 46 gaps, not the 44 planned in the C2–R5 review.** The two added tests are
`R3A-04c` (hotel card without a name, `{"cost_per_night": null}` and `{"name": ""}`, expect
`Hotel name not provided`), first assigned to C4/P2-3. Two C2-owned tests already require that
behaviour — `C1-C02` (object-valued hotel name shows `Hotel name not provided`) and `C1-R04a`
(every card title is text) — and one rule ("a name that is not usable text shows the label")
covers all three; keeping the two tests failing would need a deliberately inconsistent special case.
Approved by the project owner on 2026-11-07. Their assertions are unchanged; `C1-N09` (the same text
in the final-plan view) and every other C4 test stay as expected failures.

Remaining frontend gaps after C2: 60 (C3/P1 wording: 11; C4/P2: 48; backend-owned R3A-08b: 1).

## Verification
The two environments are reported separately; neither result stands in for the other.

**Sandbox** (Linux replica of the Windows tree at `1deb997`, identical tree id; Node v22.14.0), 2026-11-07:
- C1 suite `node --import ./test/support/register.mjs --test "test/*.test.mjs"`: 169 tests, 169 pass, exit 0.
- Same with `RUNXFAIL=1` (gap bodies run plainly): 109 pass, 60 fail, exit 1 — exactly the 60 remaining gap tests.
- `tsc --noEmit -p tsconfig.json`: 0 errors. `next build`: lint and type check pass, 11/11 pages.

**Windows acceptance** (project owner's machine, Node v22.14.0, working tree = `1deb997` + this patch,
applied with `git apply`, not committed), 2026-11-07 14:07–14:08, script `.venv/_xfer/c2/c2_windows_acceptance.cmd`:
- Patch SHA256 `8aa2e63e…`; `git apply --check` clean; Git blobs of all 8 changed files equal the reviewed ones.
- C1 suite: 169 tests, 169 pass, 0 fail, 0 skipped, exit 0.
- `RUNXFAIL=1`: 109 pass, 60 fail, 0 skipped, exit 1; the 60 failures are all gap-marked tests, no
  other test fails. Test names, pass/fail per test and error messages are identical to the sandbox run.
- `tsc --noEmit -p tsconfig.json`: exit 0. `next build`: exit 0, 11/11 pages.
- Backend regression (unchanged by C2; CI environment, `POSTGRES_URI` empty): 294 passed, 3 skipped,
  13 xfailed, exit 0; the 68 warnings are the known LangGraph `config_schema` and anyio deprecation notices.
- `git diff --check`: clean.

## Limits
- Free-form logistics values that are objects show as empty text; they are not described or
  flattened. Medical card titles and the hotel location line still use plain string conversion
  (P2 wording, out of scope).
- Clickable cards that the backend would reject, duplicate React keys and the final-plan view are
  C4 (P2) work.
