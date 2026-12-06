# 10 — Git Closure Preparation (no staging, commit or push performed)

**Rules followed:** no `git add`, `commit`, `push`, `reset`, `clean`, `stash` or branch switch. All Git commands used `--no-optional-locks` and were read-only. Actual staging needs separate, explicit owner approval.

## 0. Path-level reconciliation (re-verified 2026-11-28, closure-reconciliation pass)

Derived by script from the actual `git status --porcelain=v1 -uall` paths and the literal `git add` path lists in §4. Nothing was estimated.

| # | Measure | Count | Notes |
|---|---|---:|---|
| 1 | Status entries | **133** | 33 modified tracked (` M`) + **100 untracked** (`??`); 0 staged, deleted or renamed |
| 1a | Untracked files that predate this task | 41 | 26 Phase 3–5 files (commit 1) + 15 owner artefacts / source material (excluded) |
| 1b | Untracked files created by this task | 59 | 58 (commit 2) + 1 video (excluded, D-G2) |
| 2 | Commit 1 manifest | **59** unique | 33 modified tracked + 26 untracked. Modified tracked files are **intended** here (the Phase 3–5 edits), not a mistake. |
| 3 | Commit 2 manifest | **58** unique | 58 untracked, all created by this task |
| 4 | Intersection of commit 1 and commit 2 | **0** | |
| 5 | In status but in neither manifest | **16** | = the explicit exclusions in §0.1 |
| 6 | Manifest entries that don't exist | **0** | |
| 7 | Unmodified tracked files in either manifest | **0** | No manifest path is git-ignored |
| 8 | Explicit exclusions | **16** | §0.1 |
| 9 | Final commit counts | **59 + 58 = 117** | 117 + 16 = 133 = every status entry, each accounted for exactly once |

**The earlier "59" ambiguity, explained:** the "59 new untracked files" were the files *this task created* (row 1b). "Commit 1: 59 files" is a different set: the owner's pre-existing Phase 3–5 work (row 2). The two sets don't overlap. They only happen to have the same size.

**Privacy correction applied:** the original FYP report's filename contains the author's name and student id. It appeared in `00`, `ORIGINAL_FYP_…` and this file, and has been replaced by `docs/reference/<original FYP report>.pdf`. A scan of all 117 manifest files for the student id, name or e-mail now finds **0 hits**. The Windows user name `REDACTED-USER` appears in local paths inside several evidence logs. It is not student information, but the owner may redact it (D-G5).

### 0.1 Excluded files (kept locally; none deleted)

| Path | Size | Reason |
|---|---:|---|
| `docs/reference/<original FYP report>.pdf` (the only PDF in `docs/reference/`) | 9.37 MB | Personal student information (D-G1) |
| `artifacts/demo/recording-20261128/output/GoWell_MY_Portfolio_Walkthrough_20261128.webm` | 32.6 MB | Large binary; release asset or Git LFS instead (D-G2). sha256 `d59cd13e…defcf3`, recorded in the committed notes. |
| `Claude outputs/r2b-uncommitted-v2.diff`, `Claude outputs/r2b-uncommitted.diff`, `Claude outputs/session-handoff-2026-11-06.md`, `Claude outputs/stageA-docs.diff` | 70 KB | Claude outputs (owner decision D-2) |
| `.claude/skills/gocare-{audit,doc-sync,handoff,regression,test-first}/SKILL.md` (5 files) | 17 KB | `.claude/`: not separately approved |
| `GoWell MY UIUX.pdf`, `current uiux.odp` | 1.8 MB / 14.5 MB | UI/UX design files |
| `docs/reference/original-fyp` | 0 B | Empty placeholder file |
| `1`, `c` | 2.8 KB / 20 KB | Unrelated owner root files (D-2) |
| `.env`, `frontend/.env.local` | — | Git-ignored; never opened; never staged |

### 0.2 Backup status

- **Latest existing backups:**
  - `v1.0-evidence-20261123/repo-consolidation-20261126/backup/working_tree_pre_consolidation.tar` (26 Nov, with SHA256SUMS), which predates commit `9adb8605`;
  - `FYP 2/backup/` (per-milestone folders up to 24 Nov, plus `gocare_2026-11-01.bundle`).
- **Gap:** **no backup covers the 27–28 Nov working tree.** That tree holds the uncommitted Phase 3–5 work (33 modified + 26 new files) and this assessment. The Phase 3/4/4.1/5 evidence folders hold reports and screenshots, not the source.
- **Recommendation (not executed):** run this from the repository root into a **new** folder, so no existing backup is overwritten. The location is local and private, outside the repository. Secrets are excluded from the archive; back up the env files separately in a private location if needed.

```
B="../../backup/gowellmy-preclose-$(date +%Y%m%d-%H%M)"; test -e "$B" && echo "exists: stop" || mkdir -p "$B"
git bundle create "$B/history.bundle" --all && git bundle verify "$B/history.bundle"
git --no-optional-locks status --porcelain=v1 -uall > "$B/status.txt"
git --no-optional-locks diff > "$B/tracked_changes.diff"
tar --exclude=./.env --exclude=./frontend/.env.local --exclude=./.venv --exclude=./frontend/node_modules \
    --exclude=./frontend/.next --exclude='*/__pycache__' --exclude=./.pytest_cache -cf "$B/working_tree.tar" .
(cd "$B" && sha256sum history.bundle status.txt tracked_changes.diff working_tree.tar > SHA256SUMS.txt)
tar -tf "$B/working_tree.tar" | grep -E '(^|/)\.env' && echo "SECRET FOUND: delete archive" || echo "no env files in archive"
```

The tar includes `.git/` (history, index, branch) and every tracked and untracked file, so it preserves the exact working-tree state. Check that the backup exists and verifies **before** running the §4 commands.

## 1. Inventory: initial vs final

| Item | Initial (task start) | Final (task end) |
|---|---|---|
| Branch / HEAD | `overhaul/2026-11` @ `9adb8605d938a0ffee6dbc85e469fb7fbe9dc7fe` | same |
| Upstream | ahead of `origin/overhaul/2026-11` by 11, not pushed | same |
| Staged | 0 | 0 |
| Index hash (`git ls-files -s \| sha256sum`) | — | **identical** to the initial value |
| Tracked-file diff (`git diff --stat`) | 33 files, +2520 / −1599 | **identical** (0 tracked files changed by this task) |
| Untracked files (`-uall`) | 41 | 41 + **59 new** from this task (56 when the inventory was taken; 3 more docs, this file among them, written afterwards) |
| Deleted / renamed | none | none |
| Ignored, relevant | `.env`, `.venv/`, `.langgraph_api/`, `.pytest_cache/`, `__pycache__/`, `log/`, `frontend/node_modules/`, `frontend/.next/` | + new run logs in `log/` and a rebuilt `frontend/.next/` (both ignored) |

## 2. Change attribution

| Category | Files | Owner |
|---|---:|---|
| Existing owner work before this task: Phase 3–5 UI plus 3 backend copy-only files | 59 | Owner (earlier sessions, uncommitted) |
| Assessment documentation (`docs/assessment/`) | 16 | This task |
| Test / evaluation evidence (`artifacts/assessment-20261128/`) | 29 | This task |
| Demo artefacts (`artifacts/demo/`) | 14 (1 is the 32.6 MB video) | This task |
| Confirmed remediation | 0 | — |
| Owner root artefacts and source material | 16 | Owner |
| Sensitive / excluded | `.env`, `frontend/.env.local` (ignored, never opened); no secrets found in new files (pattern scan: 0 hits) | — |

**Checks on the new files:**
- no credentials, environment files, local databases, browser profiles or build outputs;
- the logs contain local paths with the Windows user name `REDACTED-USER` (low sensitivity; acceptable or redactable at the owner's choice);
- `*.log` is git-ignored, so the evidence logs were saved as `.txt`;
- the rejected take 1 video was moved out of the repository.

## 3. Proposed staging manifest (file level)

Actions: **STAGE (commit 1)** = owner Phase 3–5 work; **STAGE (commit 2)** = this assessment; **EXCLUDE**; **DECIDE** = owner decision needed.

| File Path | Status | Category | Reason for Inclusion / Exclusion | Proposed Action |
|---|---|---|---|---|
| `ai_service/main.py` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `ai_service/src/agentic/graph/subgraphs/medical_subgraph.py` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `ai_service/src/agentic/policies/budget_gate.py` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/displays/ChatHistory.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/displays/FinalizedPlanDisplay.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/displays/HistoricalPlanCard.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/displays/PlanSummaryDisplay.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/layouts/AgentPlanningPageLayout.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/layouts/AuthLayout.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/layouts/Footer.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/layouts/Header.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/layouts/MainLayout.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/layouts/ServiceModeBanner.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/ui/InputField.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/ui/LoadingSpinner.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/ui/MultiSelectPillBoxField.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/ui/SingleSelectPillBoxField.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/contexts/SessionContext.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/hooks/useMedicalAgent.ts` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/lib/backendClient.ts` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/motion/react/Provider.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/_app.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/forgot-password.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/index.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/login.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/plan/history.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/plan/index.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/privacy-policy.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/profile/index.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/register.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/terms-of-service.tsx` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/styles/globals.css` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/tailwind.config.js` | M | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `.claude/skills/gocare-audit/SKILL.md` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `.claude/skills/gocare-doc-sync/SKILL.md` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `.claude/skills/gocare-handoff/SKILL.md` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `.claude/skills/gocare-regression/SKILL.md` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `.claude/skills/gocare-test-first/SKILL.md` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `1` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `Claude outputs/r2b-uncommitted-v2.diff` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `Claude outputs/r2b-uncommitted.diff` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `Claude outputs/session-handoff-2026-11-06.md` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `Claude outputs/stageA-docs.diff` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `GoWell MY UIUX.pdf` | new (untracked) | Owner design material (added after D-2) | Owner design files (1.8 MB PDF / 14.5 MB ODP); not product source; not covered by D-2 | EXCLUDE |
| `artifacts/assessment-20261128/eval/agent_dry.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/agent_dry/cost_guard_pre_dispatch_verification.json` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/agent_dry/dry_pass_results.json` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/agent_dry/global_cap_classification.json` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/agent_dry/zero_cap_verification.json` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/agent_eval_v2_0_1.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/agent_eval_v2_0_1_2026-11-28_offline.json` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/kb_sha_before.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/rag_method_v2.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/rag_method_v2_2026-11-28_synthetic.json` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/rag_v1_2.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/eval/rag_v1_2_2026-11-28_active-db.json` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/logs/be_agentic.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/logs/be_start.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/logs/build.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/logs/fe_unit.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/logs/lint.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/logs/per_file.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/logs/schema_check.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/logs/tsc_js.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/logs/tsc_ts.txt` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/screens/resp_390.png` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/screens/resp_820.png` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/screens/responsive_check_2026-11-28.json` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/screens/video_frame_160s.png` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/screens/video_frame_20s.png` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/screens/video_frame_250s.png` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/screens/video_frame_268s.png` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/assessment-20261128/screens/video_frame_80s.png` | new (untracked) | Test/evaluation evidence | Run of record 2026-11-28; secret scan 0 hits | STAGE (commit 2) |
| `artifacts/demo/GoWell_MY_Demo_Recording_Notes.md` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/GoWell_MY_Demo_Script.md` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/GoWell_MY_Demo_Shot_List.md` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/recording-20261128/cards/01_title.html` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/recording-20261128/cards/02_closing.html` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/recording-20261128/cards/style.css` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/recording-20261128/output/GoWell_MY_Portfolio_Walkthrough_20261128.webm` | new (untracked) | Demo artefact (video) | 32.6 MB binary; useful evidence; consider Git LFS or a release asset instead of the main history | DECIDE (D-G2) |
| `artifacts/demo/recording-20261128/output/recording_log.json` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/recording-20261128/record_walkthrough.py` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/replay-20261128/capture/01_normal.json` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/replay-20261128/capture/02_strict.json` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/replay-20261128/capture/03_failures.json` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/replay-20261128/replay.css` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `artifacts/demo/replay-20261128/site/index.html` | new (untracked) | Demo artefact | Reproducible demo materials (script, shot list, notes, recorder, capture, replay site) | STAGE (commit 2) |
| `c` | new (untracked) | Owner root artefacts (D-2) | Left untracked by owner decision D-2 (26 Nov) | EXCLUDE |
| `current uiux.odp` | new (untracked) | Owner design material (added after D-2) | Owner design files (1.8 MB PDF / 14.5 MB ODP); not product source; not covered by D-2 | EXCLUDE |
| `docs/assessment/00_CURRENT_BASELINE.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/02_OFFLINE_REGRESSION_RESULTS.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/03_REAL_HTTP_E2E_READINESS.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/04_AGENT_EVALUATION.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/05A_RAG_METHOD_EVALUATION.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/05B_RAG_METRICS_EVALUATION.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/06_SECURITY_PRIVACY_PERSISTENCE.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/07_PERFORMANCE_COST_RELIABILITY.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/08_PRODUCT_ACCEPTANCE.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/09_GAP_REGISTER_AND_READINESS.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/assessment/REMEDIATION_CHANGE_LOG.md` | new (untracked) | Assessment documentation | Deliverable of this task | STAGE (commit 2) |
| `docs/reference/<original FYP report>.pdf` (owner-held, filename withheld: it contains personal student information) | new (untracked) | Owner source material | Original FYP report (9.4 MB PDF); contains the author name and student id in the filename and body; commit only if the repository visibility is acceptable | DECIDE (D-G1) |
| `docs/reference/original-fyp` | new (untracked) | Owner artefact | Empty 0-byte file (not a folder); no content | EXCLUDE |
| `frontend/components/ui/BambooMotif.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/ui/Button.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/ui/Dialog.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/ui/Notice.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/ui/ProvenanceChip.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/ui/StatusBadge.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/ui/Surface.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/workspace/ConciergePanel.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/workspace/JourneyRail.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/workspace/PlanningBrief.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/components/workspace/journey.ts` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/lib/composerRoute.ts` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/lib/listedTime.ts` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/motion/system.ts` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/motion/useReveal.ts` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/pages/_document.tsx` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/styles/fonts/OFL-CormorantGaramond.txt` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/styles/fonts/OFL-SourceSans3.txt` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/styles/fonts/README.md` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/styles/fonts/cormorantgaramond-500-latin.woff2` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/styles/fonts/cormorantgaramond-600-latin.woff2` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/styles/fonts/sourcesans3-400-latin.woff2` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/styles/fonts/sourcesans3-500-latin.woff2` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/styles/fonts/sourcesans3-600-latin.woff2` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/test/p4_composer_route.test.mjs` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) |
| `frontend/test/p5_listed_time.test.mjs` | new (untracked) | Existing owner work (Phase 3–5) | Phase 3–5 implementation; tests 340/340, backend 2903/0/16 on this tree (02) | STAGE (commit 1) || `docs/assessment/10_GIT_CLOSURE_PREPARATION.md` | new (untracked) | Assessment documentation | This file | STAGE (commit 2) |
| `docs/assessment/EXECUTIVE_SUMMARY.md` | new (untracked) | Assessment documentation | Final executive summary | STAGE (commit 2) |
| `docs/assessment/TEST_RESULT_INDEX.md` | new (untracked) | Assessment documentation | Consolidated test result index | STAGE (commit 2) |

### Owner decisions needed before staging

| ID | Decision | Recommendation |
|---|---|---|
| D-G1 | Commit the original FYP report PDF (9.4 MB, names the author and student id)? | **Exclude** if the repository is or may become public; cite it by title in the docs instead |
| D-G2 | Commit the 32.6 MB walkthrough video? | **Keep it out of the main history.** Attach it to a GitHub release or use Git LFS, and commit `recording_log.json` plus the sha256 only. The commit 2 list below excludes the video. |
| D-G3 | Commit the Phase 3–5 work as one commit or split it by phase? | One commit (commit 1): the phases were verified together as one tree (`02`) |
| D-G4 | Commit-message trailer | **No AI co-author trailer** (owner preference recorded 26 Nov; it overrides the tool default) |
| D-G5 | Redact the Windows user name `REDACTED-USER` in the local paths inside the evidence logs (`artifacts/assessment-20261128/logs/*.txt`, `eval/*.txt`) before committing? | Optional. It isn't student information. If chosen, redact in place before staging; no count changes. |
| D-G6 | Take the pre-closure backup (§0.2) before staging? | **Yes.** No backup covers the 27–28 Nov work. |

## 4. Commit preparation

**Pre-commit checklist:**
1. RAM ≥ 3.0 GB, then re-run `.venv/Scripts/python.exe -m pytest ai_service/test/agentic -q` (expect 2903 passed / 16 skipped) and the frontend suite (expect 340/340). Skip this only if nothing changed since 2026-11-28.
2. `git --no-optional-locks status --porcelain=v1 -uall` matches §3.
3. `git diff --cached --name-only` after staging lists exactly the paths below, and nothing from EXCLUDE or DECIDE.
4. Line endings: Git warns that LF will be replaced by CRLF for 14 files (`.gitattributes` has 12 bytes). Accept, or set the policy first. Don't renormalise in the same commit.
5. Run a secret scan over the staged diff: `git diff --cached | grep -nE "AIza|sk-|BEGIN (RSA|PRIVATE)|password="` must be empty.

### Commit 1: owner Phase 3–5 product experience (59 files)

```
git add -- \
  'ai_service/main.py' \
  'ai_service/src/agentic/graph/subgraphs/medical_subgraph.py' \
  'ai_service/src/agentic/policies/budget_gate.py' \
  'frontend/components/displays/ChatHistory.tsx' \
  'frontend/components/displays/FinalizedPlanDisplay.tsx' \
  'frontend/components/displays/HistoricalPlanCard.tsx' \
  'frontend/components/displays/PlanSummaryDisplay.tsx' \
  'frontend/components/layouts/AgentPlanningPageLayout.tsx' \
  'frontend/components/layouts/AuthLayout.tsx' \
  'frontend/components/layouts/Footer.tsx' \
  'frontend/components/layouts/Header.tsx' \
  'frontend/components/layouts/MainLayout.tsx' \
  'frontend/components/layouts/ServiceModeBanner.tsx' \
  'frontend/components/ui/InputField.tsx' \
  'frontend/components/ui/LoadingSpinner.tsx' \
  'frontend/components/ui/MultiSelectPillBoxField.tsx' \
  'frontend/components/ui/SingleSelectPillBoxField.tsx' \
  'frontend/contexts/SessionContext.tsx' \
  'frontend/hooks/useMedicalAgent.ts' \
  'frontend/lib/backendClient.ts' \
  'frontend/motion/react/Provider.tsx' \
  'frontend/pages/_app.tsx' \
  'frontend/pages/forgot-password.tsx' \
  'frontend/pages/index.tsx' \
  'frontend/pages/login.tsx' \
  'frontend/pages/plan/history.tsx' \
  'frontend/pages/plan/index.tsx' \
  'frontend/pages/privacy-policy.tsx' \
  'frontend/pages/profile/index.tsx' \
  'frontend/pages/register.tsx' \
  'frontend/pages/terms-of-service.tsx' \
  'frontend/styles/globals.css' \
  'frontend/tailwind.config.js' \
  'frontend/components/ui/BambooMotif.tsx' \
  'frontend/components/ui/Button.tsx' \
  'frontend/components/ui/Dialog.tsx' \
  'frontend/components/ui/Notice.tsx' \
  'frontend/components/ui/ProvenanceChip.tsx' \
  'frontend/components/ui/StatusBadge.tsx' \
  'frontend/components/ui/Surface.tsx' \
  'frontend/components/workspace/ConciergePanel.tsx' \
  'frontend/components/workspace/JourneyRail.tsx' \
  'frontend/components/workspace/PlanningBrief.tsx' \
  'frontend/components/workspace/journey.ts' \
  'frontend/lib/composerRoute.ts' \
  'frontend/lib/listedTime.ts' \
  'frontend/motion/system.ts' \
  'frontend/motion/useReveal.ts' \
  'frontend/pages/_document.tsx' \
  'frontend/styles/fonts/OFL-CormorantGaramond.txt' \
  'frontend/styles/fonts/OFL-SourceSans3.txt' \
  'frontend/styles/fonts/README.md' \
  'frontend/styles/fonts/cormorantgaramond-500-latin.woff2' \
  'frontend/styles/fonts/cormorantgaramond-600-latin.woff2' \
  'frontend/styles/fonts/sourcesans3-400-latin.woff2' \
  'frontend/styles/fonts/sourcesans3-500-latin.woff2' \
  'frontend/styles/fonts/sourcesans3-600-latin.woff2' \
  'frontend/test/p4_composer_route.test.mjs' \
  'frontend/test/p5_listed_time.test.mjs'
```

Proposed message (no AI trailer, per owner preference):

```
feat(ui): Rain & Paper planning workspace and final product experience (Phases 3-5)

- Planning workspace: PlanningBrief, ConciergePanel (modal below 1024 px), JourneyRail
- UI primitives (Button, Dialog, Notice, ProvenanceChip, StatusBadge, Surface), motion system, scroll reveal
- Self-hosted OFL fonts; header, footer and homepage timeline; listed-time formatting
- Backend copy only: budget-stop and currency messages now say "start a new plan"
- Tests: frontend 340/340; backend agentic 2903 passed / 16 skipped (2026-11-28)
```

### Commit 2: comprehensive validation, evidence and demo materials (58 files, the video excluded per D-G2)

```
git add -- \
  'artifacts/assessment-20261128/eval/agent_dry.txt' \
  'artifacts/assessment-20261128/eval/agent_dry/cost_guard_pre_dispatch_verification.json' \
  'artifacts/assessment-20261128/eval/agent_dry/dry_pass_results.json' \
  'artifacts/assessment-20261128/eval/agent_dry/global_cap_classification.json' \
  'artifacts/assessment-20261128/eval/agent_dry/zero_cap_verification.json' \
  'artifacts/assessment-20261128/eval/agent_eval_v2_0_1.txt' \
  'artifacts/assessment-20261128/eval/agent_eval_v2_0_1_2026-11-28_offline.json' \
  'artifacts/assessment-20261128/eval/kb_sha_before.txt' \
  'artifacts/assessment-20261128/eval/rag_method_v2.txt' \
  'artifacts/assessment-20261128/eval/rag_method_v2_2026-11-28_synthetic.json' \
  'artifacts/assessment-20261128/eval/rag_v1_2.txt' \
  'artifacts/assessment-20261128/eval/rag_v1_2_2026-11-28_active-db.json' \
  'artifacts/assessment-20261128/logs/be_agentic.txt' \
  'artifacts/assessment-20261128/logs/be_start.txt' \
  'artifacts/assessment-20261128/logs/build.txt' \
  'artifacts/assessment-20261128/logs/fe_unit.txt' \
  'artifacts/assessment-20261128/logs/lint.txt' \
  'artifacts/assessment-20261128/logs/per_file.txt' \
  'artifacts/assessment-20261128/logs/schema_check.txt' \
  'artifacts/assessment-20261128/logs/tsc_js.txt' \
  'artifacts/assessment-20261128/logs/tsc_ts.txt' \
  'artifacts/assessment-20261128/screens/resp_390.png' \
  'artifacts/assessment-20261128/screens/resp_820.png' \
  'artifacts/assessment-20261128/screens/responsive_check_2026-11-28.json' \
  'artifacts/assessment-20261128/screens/video_frame_160s.png' \
  'artifacts/assessment-20261128/screens/video_frame_20s.png' \
  'artifacts/assessment-20261128/screens/video_frame_250s.png' \
  'artifacts/assessment-20261128/screens/video_frame_268s.png' \
  'artifacts/assessment-20261128/screens/video_frame_80s.png' \
  'artifacts/demo/GoWell_MY_Demo_Recording_Notes.md' \
  'artifacts/demo/GoWell_MY_Demo_Script.md' \
  'artifacts/demo/GoWell_MY_Demo_Shot_List.md' \
  'artifacts/demo/recording-20261128/cards/01_title.html' \
  'artifacts/demo/recording-20261128/cards/02_closing.html' \
  'artifacts/demo/recording-20261128/cards/style.css' \
  'artifacts/demo/recording-20261128/output/recording_log.json' \
  'artifacts/demo/recording-20261128/record_walkthrough.py' \
  'artifacts/demo/replay-20261128/capture/01_normal.json' \
  'artifacts/demo/replay-20261128/capture/02_strict.json' \
  'artifacts/demo/replay-20261128/capture/03_failures.json' \
  'artifacts/demo/replay-20261128/replay.css' \
  'artifacts/demo/replay-20261128/site/index.html' \
  'docs/assessment/00_CURRENT_BASELINE.md' \
  'docs/assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md' \
  'docs/assessment/02_OFFLINE_REGRESSION_RESULTS.md' \
  'docs/assessment/03_REAL_HTTP_E2E_READINESS.md' \
  'docs/assessment/04_AGENT_EVALUATION.md' \
  'docs/assessment/05A_RAG_METHOD_EVALUATION.md' \
  'docs/assessment/05B_RAG_METRICS_EVALUATION.md' \
  'docs/assessment/06_SECURITY_PRIVACY_PERSISTENCE.md' \
  'docs/assessment/07_PERFORMANCE_COST_RELIABILITY.md' \
  'docs/assessment/08_PRODUCT_ACCEPTANCE.md' \
  'docs/assessment/09_GAP_REGISTER_AND_READINESS.md' \
  'docs/assessment/10_GIT_CLOSURE_PREPARATION.md' \
  'docs/assessment/EXECUTIVE_SUMMARY.md' \
  'docs/assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md' \
  'docs/assessment/REMEDIATION_CHANGE_LOG.md' \
  'docs/assessment/TEST_RESULT_INDEX.md'
```

Proposed message:

```
docs(assessment): comprehensive validation, evidence and portfolio demo materials (2026-11-28)

- docs/assessment 00-10: baseline, traceability, offline regression, real-HTTP E2E readiness,
  agent evaluation, RAG method (synthetic, no winner) and RAG metrics (retrieval only),
  security/privacy/persistence, performance, product acceptance, gap register and readiness, Git closure
- Original FYP achievement and evolution report; remediation log (no product changes); executive summary
- artifacts/assessment-20261128: run-of-record logs and offline evaluation outputs
- artifacts/demo: walkthrough script, shot list, recording notes, recorder, replay capture and site
Readiness: portfolio READY WITH DOCUMENTED LIMITATIONS; pilot and production NOT READY.
```

**Post-commit checklist:**
1. `git log --oneline -3` shows the two new commits on `overhaul/2026-11`.
2. `git status --porcelain=v1 -uall` lists only the EXCLUDE and DECIDE items.
3. `git show --stat HEAD~1 HEAD` file counts are 59 and 58.
4. With separate approval: push, then observe one green remote CI run (D-8) before anything else.
