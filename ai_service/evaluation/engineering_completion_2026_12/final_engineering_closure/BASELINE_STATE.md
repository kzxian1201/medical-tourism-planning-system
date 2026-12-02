# Baseline state

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Read-only inspection |


- Repository root: `E:/Utar/Degree/Y3/FYP/FYP 2/test/medical-tourism-planning-system`; branch `overhaul/2026-11`; HEAD `c20b21c9f9552cb85c20249721d8fc8c2f10b8f5` (unchanged; nothing committed in this mission).
- At start the working tree held 8 modified tracked files and 25 untracked paths, matching the previous record.
  The previous closure package verified 34/34 hashes; the 2 Dec package showed its one disclosed change (W12).
- This mission edited tracked files that already carried owner (1 Dec) work: `medical_subgraph.py` (also IC-1),
  and the previously untouched `travel_subgraph.py`, `models/medical.py`, `models/verification.py`, `graph/state.py`,
  `main.py`, three tests and one frontend fixture. Every one was copied to `pre_change_snapshot/` with SHA-256 before
  editing (`pre_change_snapshot/SHA256.txt`; `test_p01_model_verdict.HEAD.py` is the committed version).
- Current `git status --porcelain`: 43 entries
  (15 modified tracked, 27 untracked).
- No reset, checkout, stash, clean or history change was performed.
