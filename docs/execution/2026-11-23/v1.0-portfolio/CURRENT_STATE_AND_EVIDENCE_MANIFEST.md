# Current state and evidence manifest — GoWell MY v1.0

Recorded 2026-11-23, 10:20–(end of programme, §5) local time (UTC+8). Repository `E:/Utar/Degree/Y3/FYP/FYP 2/test/medical-tourism-planning-system`.

Executor-prepared; not independently reviewed.

## 1. Git state at the start (before any change)

| Item | Value |
|---|---|
| Branch | `overhaul/2026-11` (expected) |
| HEAD | `045948d58f3f1e7f8ed00691c3f33bd38402a20e` (expected; no reset, rebase or checkout performed) |
| Staged | 0 |
| Stashes | 0 |
| Status entries | **205** = 68 modified tracked, 1 deleted tracked (`langgraph.json`), 136 untracked, 0 renamed |
| Status fingerprint | sha256 of `git status --porcelain` recorded in `v1.0-evidence-20261123/runner/out_pre_status.sha` |

**Why 205:** all uncommitted overhaul work since `045948d` (owner decision D-6: no commits before the 30 Nov demo). Modified tracked: backend source 32 (`ai_service/src`), `main.py`, backend tests 18, frontend 14, `README.md`, `requirements.txt`, 1 progress doc. Untracked: 63 test files and fixtures, 11 new backend modules, 26 progress records, `docs/execution/`, `ai_service/evaluation/`, `ai_service/migrations/`, `e2e/`, `firestore.rules`, frontend client and tests. **All entries are pre-existing user work and were preserved.**

**Untracked oddities, preserved, not used:** `1` (2.8 KB, 10 Nov) and `c` (20 KB, 7 Nov) are console captures (a `git diff` pager output and a Git warning log); `Claude outputs/` (diffs and a handoff, 5–8 Nov); `.claude/skills/`.

**Relevant ignored artifacts:** `.env` (not opened), `frontend/.env.local` (not opened), `.venv/`, `ai_service/src/db/` (Active KB, `0784932f63534f09ab27072d2d2e70657b32b5609dfa4e586dbf7a2e4e591534`, unchanged), `.langgraph_api/`, caches, `frontend/.next` (built 20 Nov 14:13, before the auth cutover; stale), `log/`.

## 2. Backups (verified 23 Nov 10:22; nothing written to any backup)

| Backup | Manifest lines | Result | Manifest sha256 (16) |
|---|---|---|---|
| `gowellmy-auth-complete-20261123-0045` (final auth) | 581 | OK | `a2c2c0a580f3f04d` |
| `gowellmy-auth-B2-20261122-2245` (cutover rollback) | 565 | OK | `a57b3812896fcebd` |
| `gowellmy-auth-W3-20261123-0030` | 701 | OK | `7608d553fcb3e5e4` |
| `gowellmy-auth-W2-20261122-2325` | 669 | OK | `920ca232d0528772` |
| `gowellmy-auth-W2partial-20261122-2225` | 607 | OK | `97c0f7d06efdac17` |
| `gowellmy-auth-W1-20261122-2217` | 650 | OK | `7a3a5377d0e71078` |
| `gowellmy-auth-final-20261122-2232` | 565 | OK | `70578e4241bb74bf` |
| `gowellmy-auth-B0-20261122-2155` | 555 | OK | `f877f15df1fda5b5` |
| `gowellmy-auth-impl-20261122-1154` | 335 | OK | `efbc2efe08a2a85a` |
| `gowellmy-preserve-20261121` | 517 | OK | `aca6a38b89a8acfe` |
| `gowellmy-preserve-20261118-1358` (includes KB copy) | 195 | OK | `d2d99337e178465e` |
| `gowellmy-preserve-20261117-2120` | 163 | OK | `06caf943a85546f9` |
| `gowellmy-exec-20261120` | 31 | OK | `974a6b564c6bc81f` |
| `gowellmy-eval-addendum-20261121` | 4 | OK | `8e3c1a5dc9deb4a5` |
| `gowellmy-ws01-addendum-20261121` | 15 | OK | `80f6c6f334761b3d` |
| `gocare-p1-20261115-101721` | 136 | Artifact section 6/6 OK; the other sections hash the 15 Nov **working tree** (repo-relative paths), not backup contents, so they do not apply | `b7ab9e895a4063d2` |
| 10 older `gocare-*` / `gowellmy-b2/b3` folders and `gocare_2026-11-01.bundle` | — | No manifest; not verified (NOT APPLICABLE) | — |

Full listing: `v1.0-evidence-20261123/phase0/backup_verification.txt`.

## 3. Existing test evidence (historical; reconciled in `AUTHENTICATION_AND_SESSION_SECURITY_REPORT.md` §2)

| Evidence | Result | File |
|---|---|---|
| Backend, 23 Nov 00:21 | 2219 tests: 2202 pass, 2 known failures, 15 skipped | W3 backup `authfinal/summary.json` |
| Frontend, 23 Nov | 313/313 | W3 backup `fe/fe_w3.log` |
| Agent v1 (20 Nov) | 19 scenarios: 15 PASS, 1 PASS_PARTIAL, 1 NOT_EXECUTED, 2 BLOCKED | `ai_service/evaluation/agent_eval/results/agent_eval_2026-11-20_offline.json` |
| Agent v1.1 (21 Nov) | 20: 16 PASS, 1 PASS_PARTIAL, 1 KNOWN_FAIL, 1 NOT_EXECUTED, 1 BLOCKED; 146/148 tests passed, 2 skipped | `…/agent_eval_v1_1_2026-11-21_full.json` |
| Agent v1.1 re-run on authenticated code (23 Nov) | identical verdicts; 146 pass, 2 skipped | final backup `evidence/ev_final/agent_v1_1_rerun.json` |
| RAG v1.2 (21 Nov) | 38 ranked: R@3 0.974, P@3 0.412 (ceiling 0.421) | `ai_service/evaluation/rag_v1_2/results/…active-db-repo-code.json` |
| B3 | ACCEPTED 17 Nov **for pre-cutover code only**; NOT EXECUTED after the cutover | `docs/progress/b3-playwright-browser-e2e.md` |

## 4. Contradictory or stale status claims found (not rewritten; listed here)

| # | Claim | Where | Current evidence |
|---|---|---|---|
| C-1 | B3 "ACCEPTED" | `acceptance-register.md`, `b3-playwright-browser-e2e.md` | Applies to 17 Nov code; post-cutover B3 not run (OD-07 hold) |
| C-2 | Backend "1786 passed, 15 skipped" | `ai_service/evaluation/registry_v1.json` (18 Nov) | 2219 tests today; registry is a dated snapshot |
| C-3 | "Status (18 Nov 2026)" and no backend auth | `README.md`; B3 test header | Waves 1–3 implemented 23 Nov |
| C-4 | SI-02 "already asserted in B3" | `SYSTEM_INTEGRATION_TESTING_READINESS.md` | B3 asserts only the hotel-selection request |
| C-5 | Firestore "session history"; ADR-001 policy enforcement | architecture docs (DOC-03, AG-01) | Not wired / not persisted |
| C-6 | `FINAL_IMPLEMENTATION_MASTER_PLAN.md` "No Wave has started" | line 130 | Superseded by line 142 (history kept in place) |

## 5. Changes made in this programme

**New files only. No existing file in the repository was modified or deleted** (verified against backup `gowellmy-auth-complete-20261123-0045`: `ai_service/src`, `main.py`, frontend source, existing tests and historical evaluation files byte-identical). Git status: 205 → 208 entries (the three new test files; all other additions are inside folders that were already untracked). Ignored `log/` gained run logs from the test processes (expected under OEB-1 category 3). Two of them (10:50:55 and 10:51:03) came from direct debug calls made while fixing the Agent v2 runner, outside the queue and without the OEB-1 guard; they ran one collection and one single-test run through the runner's pytest wrapper. Rollback = delete the files below. Final inventory and hashes: `FINAL_ENGINEERING_ACCEPTANCE_REPORT.md` §6.

| Area | Files |
|---|---|
| RAG method evaluation v2 | `ai_service/evaluation/rag_method_v2/` (2 builders, corpus, queries, runner, 1 result) |
| Agent evaluation v2 | `ai_service/evaluation/agent_eval/{build_scenarios_v2.py, agent_scenarios_v2.json, run_agent_eval_v2.py}`, 3 result files (attempts 2, 3 and the authoritative attempt 4) |
| Real-data slice | `ai_service/evaluation/data_provenance_v1/` (builder, README, manifest, normalised slice, raw CSV, licence excerpt) |
| Tests | `ai_service/test/agentic/{test_rag_method_eval_v2.py, test_agent_eval_v2.py, test_data_provenance_v1.py}` |
| Documents | `docs/execution/2026-11-23/v1.0-portfolio/` (13 reports) |
| Outside the repository | `E:/Utar/Degree/Y3/FYP/FYP 2/v1.0-evidence-20261123/` (runner copies, logs, JUnit, guard records, retrieved page, backup verification) |

## 6. Actions not performed

B3; any Firestore/Firebase write; live models or external LLM APIs; DATA-02 activation; any database migration; deployment; push; commit; GitHub visibility change; deletion of seed data; backup overwrite; dependency installation; opening `.env` or `frontend/.env.local`.
