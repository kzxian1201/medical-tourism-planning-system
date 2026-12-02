# Demo known limitations

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Register |


- Demo mode uses scripted synthetic agents and synthetic clinics/hotels; it demonstrates the workflow, gates and UI,
  not model quality. No live LLM has completed a journey.
- Signed-in browser demo needs the owner's synthetic account; without it, use the offline replay.
- Sessions live in memory only: a backend restart loses them; single process only.
- Hotel accessibility in the demo is planner-stated only (no verified source); the UI says so.
- B3 browser assertions have not been re-run since the IC-2 card notes were added.
- `next lint` is deprecated upstream (works in the current Next.js version).
