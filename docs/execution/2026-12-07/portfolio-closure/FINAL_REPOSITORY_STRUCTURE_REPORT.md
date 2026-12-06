# GoWell MY: final repository structure and naming consolidation (7 December 2026)

**Disposition: `REPOSITORY_STRUCTURE_CLEANUP_COMPLETE_WITH_DOCUMENTED_LIMITATIONS`**

## 1. Executive summary

I inventoried all 1,545 tracked files at `e43fd45` (`main` = `origin/main`), plus the untracked paths.

- **No application source file has a date in its name.** This covers `ai_service/src`, `ai_service/main.py` and every frontend source folder.
- **The date-named code is all tests or evaluation code.** It sits in `ai_service/test/agentic` and `ai_service/evaluation`. These names are tied to:
  - recorded monitoring runs, whose JSON lists the test file names;
  - sha256 result manifests;
  - the daily monitoring check list.

  Renaming them would break that traceability, so they were kept on purpose (section 3).
- **Five dead frontend files were removed.** No file in the repository imports them. The strict TypeScript check, lint and all 354 frontend tests pass without them.
- **Two documentation lines were corrected.**
- Nothing was moved, staged, committed or pushed.

## 2. Structure before and after

The structure is unchanged except for the five deletions under `frontend/`. The existing layout already separates responsibilities:

| Path | Role | Tracked files |
|---|---|---|
| `ai_service/src/` | Backend and agent runtime | 129 |
| `ai_service/test/` | Backend tests. `agentic/` is the CI suite (`pytest.ini` `testpaths`); `legacy_v0/` is excluded by `conftest.py` | 200 |
| `ai_service/evaluation/` | Evaluation code, data and dated evidence packages, indexed in its `README.md` (all 38 folders listed) | 704 |
| `ai_service/migrations/`, `kb_rebuild.py`, `rag_setup.py`, `main.py` | Schema drafts, knowledge-base build, entry point | 7 |
| `frontend/` | Next.js app (`pages`, `components`, `lib`, `motion`, `hooks`, `styles`, `test`, `types`) | 141 → 136 |
| `e2e/`, `scripts/`, `.github/` | Browser tests, reusable development scripts, CI | 2 / 4 / 5 |
| `docs/` | Maintained documents plus `execution/<date>/` records, indexed in `docs/README.md` | 300 (+2 new reports) |
| `artifacts/` | 28 November assessment snapshot and demo materials | 42 |

## 3. Audit of date-named code

| Original path (pattern) | Purpose | Class | Action | Reason | References checked | Validation |
|---|---|---|---|---|---|---|
| `ai_service/src/**`, `ai_service/main.py`, `frontend/{pages,components,lib,hooks,motion,contexts,styles}/**` | Application code | A | None needed | None of these files has a date in its name | `git ls-files` with a date regex: 0 hits | — |
| `ai_service/test/agentic/test_*_2026120[2-6].py` (30 files) and `langsmith_external_smoke_20261204.py` | Active regression tests, named after the milestone that added them. This follows the suite's existing tag convention (`test_p01_*`, `test_e22_*`, `test_s6b1_*`, `test_ic1_*`). | B/C (test code with traceable provenance) | Kept | The names appear in: `ai_service/evaluation/monitoring/checks.py` (the daily monitoring check list); recorded monitoring runs (`*/monitoring_runs/daily_20261205T*.json`); evidence builders (`controlled_execution_2026_12/build_controlled_execution.py`, `evaluation_cycle_20261202/*.py`); cross-test comments; and 1–35 report files each. Renaming would either rewrite historical evidence or leave it pointing at missing files. | `git grep` per file: counts recorded during the audit | No change |
| `ai_service/evaluation/*_2026_12*/**/*.py` (runners, builders, probes, `pre_change_snapshot/` copies) | Code that produced dated evidence; snapshots of code before a change | C | Kept | `ai_service/evaluation/README.md` records that paths are fixed so result-to-code sha256 traceability holds (repository consolidation, 26 November). `*_20261206.py` probes are cited by the 6 December completion report. | Index covers all 38 folders (checked by script) | No change |
| `*_v1`, `*_v2`, `*_v3`, `*_v4` evaluation folders and runners | Versioned datasets and methods | C | Kept | Versions identify distinct methods and datasets, and are cited by the README and registry | `registry_v1.json` is checked by `test_evaluation_registry.py` | No change |
| `artifacts/demo/recording-20261128/record_walkthrough.py` | Script that recorded the 28 November video | B | Kept | Stays with its own recording | Cited by the recording notes | No change |
| `e2e/test_final_closure_signed_out.py`, `frontend/test/c1_final_plan.test.mjs` | Active tests ("final" means the final plan or closure, not a version) | A | Kept | The names describe what is tested | Run by CI / Playwright | 354/354 frontend |
| Class D (obsolete dated files) | — | D | None found | — | — | — |

## 4. Organisation problems found

1. **Dead frontend code.** These files were not imported anywhere, including tests:
   - `components/ui/LiquidGlassButton.tsx`
   - `components/ui/LiquidGlassCard.tsx`
   - `components/ui/LiquidGlassModal.tsx`
   - `hooks/useLiquidGlass.ts`, used only by the card
   - `components/ui/TogglePasswordVisibility.tsx`, unchanged since the 1 November snapshot

   The UI/UX audit had already identified the first three as unused.
2. **Outdated index line.** The `docs/README.md` entry for `execution/<date>/` said "2026-11-20 to 2026-11-23". It did not mention the 6 and 7 December folders.
3. **Evidence in two places.** Execution records from November are in `docs/execution/<date>/`; evidence packages from 1–6 December are in `ai_service/evaluation/<name>_2026_12*/`. Both are indexed (`docs/README.md` states the split). Merging them would mean moving hundreds of hash-referenced files, so they were left in place (section 9).
4. **Two December naming styles.** Evaluation folders use both `_2026_12` and `_2026_12_05` / `_2026_12_06`. Renaming them would break README and manifest paths, so they were kept.
5. **Root-level `reproduce_findings.py`.** This is a one-off review script from November. It resolves `ROOT` from its own location, and `docs/README.md` records that it remains at the root on purpose. Moving it would require a code change, so it was kept.
6. **`docs/progress/w2-master-execution-2026-11-14{,-v2,-v3}.md`.** These are successive versions of a historical plan. They are kept as history and not merged.

## 5. Changes made

| Change | Path |
|---|---|
| Deleted (unstaged), dead code | `frontend/components/ui/LiquidGlassButton.tsx`, `frontend/components/ui/LiquidGlassCard.tsx`, `frontend/components/ui/LiquidGlassModal.tsx`, `frontend/hooks/useLiquidGlass.ts`, `frontend/components/ui/TogglePasswordVisibility.tsx` |
| Index line corrected | `docs/README.md` (`execution/<date>/` row) |
| Interview limitation line updated (the components are now removed) | `docs/execution/2026-12-06/uiux-final-polish/interview_uiux_evidence.md` |
| New report | this file |

No file was renamed or moved. No CSS was removed: no Tailwind or style rule names "liquid".

## 6. Files kept on purpose

These are covered in sections 3 and 4:
- the dated tests;
- all evaluation folders and snapshots;
- the versioned datasets;
- `reproduce_findings.py`;
- historical execution and progress records;
- the `artifacts/` snapshots;
- the dated reports that mention the removed components (`uiux_audit.md`, `uiux_completion_report.md`, assessment logs). These describe the code as it was on their date.

The comment in `frontend/components/ui/Dialog.tsx` still mentions the removed `LiquidGlassModal`, as history.

**Untracked paths not touched:**
- the owner files: `.claude/`, `1`, `c`, `Claude outputs/`, `GoWell MY UIUX.pdf`, `current uiux.odp`, `uiux.odp`, the walkthrough `.webm`, the FYP report PDF, `docs/reference/original-fyp`;
- the uncommitted UI screenshots.

`1` and `c` look like captured terminal output from 7 and 10 November.

## 7. Dependency and reference checks

- **Code imports:** after deletion, `git grep` for `LiquidGlass`, `useLiquidGlass` and `TogglePasswordVisibility` across `frontend`, `e2e`, `scripts`, `.github` and every JS/TS/JSON file finds only the comment in `Dialog.tsx`. No imports.
- **Dynamic imports, CI and scripts:** none reference the removed files.
- **Backend:** unchanged. No Python file was renamed, moved or edited, so the Python import graph is unchanged.
- **Documentation links:** no moved or renamed paths, so no link could break. The changed Markdown has no broken local links.

## 8. Validation

All runs went through `scripts/ram_gated_run.py`. The first reading was 2.63 GB free, so nothing started until a later reading was above 3 GB (4.16–4.21 GB).

| Check | Result |
|---|---|
| Frontend tests, CI command (`node --import ./test/support/register.mjs --test "test/*.test.mjs"`) | **Passed: 354 / 354** |
| `npx tsc --noEmit -p tsconfig.json --strict` (CI type check) | **Passed: 0 errors** |
| `npx tsc --noEmit --jsx preserve -p jsconfig.json` | Passed (exit 0) |
| `next lint` | Passed (no warnings or errors) |
| Backend suite | Not run: no backend file changed |
| Production build | Not run. A developer server was active and the build would overwrite its `.next`. The task changed no build input other than removing unimported files. |
| `scripts/check_file_headers.py` | Exit 1, as before this task. It is an advisory scan, not in CI, and it walked 12,877 files, including untracked environment folders. Deleting files cannot add failures to it. |
| Untracked owner files preserved | Passed |

## 9. Owner decisions

- **Dated test file names.** Rename the 31 milestone-dated test files (30 tests plus the LangSmith smoke file) to subject-only names? This needs `monitoring/checks.py` updated, and accepting that dated reports and recorded monitoring runs would then cite old names. Recommendation: keep them.
- **Evidence in two places.** Leave the `docs/execution/` and `ai_service/evaluation/` split as it is, indexed both ways (recommended), or move everything to one place, which would break hash and report paths.
- **Root-level files `1` and `c`.** These are untracked files of terminal output that you own. Keep or delete them yourself.

## 10. Final disposition

**`REPOSITORY_STRUCTURE_CLEANUP_COMPLETE_WITH_DOCUMENTED_LIMITATIONS`**

The repository's application code has no date-named files, and its folder roles are consistent and indexed. The remaining limitations are the deliberate retentions above. Every top-level directory and every date-named or vaguely named file was inspected. I did not read the contents of individual historical reports beyond their names and references.
