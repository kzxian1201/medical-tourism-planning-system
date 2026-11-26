# Baseline report, 2026-11-20 (pre-flight + Phase 0)

Status: **VERIFIED**. No repository file was modified before Phase 1.

## Pre-flight
| Item | Before | After |
|---|---|---|
| Physical memory | 15.7 GB total, 2.1 GB free (13 %); commit 27.8 / 44.7 GB; CPU 3 % | 2.0 GB free (unchanged: usage dominated by Chrome, VS Code, Word, Claude) |
| Frontend dev server | PID 16720 `…\frontend\node_modules\next\dist\server\lib\start-server.js`, parent 8868 `next dev --hostname 127.0.0.1 --port 3000` ← 31940 cmd ← 13036 `npx next dev --hostname 127.0.0.1 --port 3000` (started 2026-11-19 23:11 by the previous Claude session); listening 127.0.0.1:3000 only | **Stopped** (tree rooted at 13036, command line checked first). Reason: Phase 1 replaces `node_modules/next` that it was running from, and memory was tight. Not restarted (no validation needs it) |
| Backend | PID 24100 uvicorn, 127.0.0.1:8000 | untouched, 127.0.0.1:8000 |
| Other Node processes | 27188 SonarLint (VS Code extension) | untouched |

## Repository
| Item | Value |
|---|---|
| Root / branch / HEAD | `E:/Utar/Degree/Y3/FYP/FYP 2/test/medical-tourism-planning-system` · `overhaul/2026-11` · `045948d58f3f1e7f8ed00691c3f33bd38402a20e` |
| Status | 0 staged, 59 modified, 134 untracked; versus `backup/gowellmy-preserve-20261118-1358`: 4 tracked + 23 untracked differ (same as 18-19 Nov) |
| Backup | `gowellmy-preserve-20261118-1358` (the brief's "gowell-my-…" name does not exist): manifest OK, 195 entries |
| New execution backup | `backup/gowellmy-exec-20261120/` (package.json, package-lock.json at HEAD, npm ls, README): manifest OK, 6 entries |
| package.json / lockfile | `dafc2395a52a306a…` / `1eb3aa937de79031…` (both equal to HEAD) |
| Active KB | `ai_service/src/db/medical_knowledge.db` `0784932f63534f09…` |
| Staged KB | `kb-staging/deterministic-20261118/medical_knowledge.deterministic.db` `0acc8ef5f80833c7…` |
| Next.js | installed 15.5.3; package.json `^15.5.3`; lockfile 15.5.3; `eslint-config-next` 15.3.4 |
| Node / npm | v22.14.0 / 10.9.2 |
