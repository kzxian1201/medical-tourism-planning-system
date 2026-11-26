# WS-01D Phase 1: supplementary backup and U3 MemorySaver recovery test

Date: 2026-11-21. Owner authorisation: A-0 (supplementary backup) and A-6 for U3 only.

**Outcome:**
- **A-0 done and verified.**
- **U3: BLOCKED, not executed.** The mandatory resource gate (at least 3 GB free RAM) failed on two consecutive readings, so no process was started.
- No HTTP request was sent. No checkpoint, persistence or restart behaviour was observed.

**Not tested:** PostgreSQL recovery (U4), browser refresh (U2) and account deletion (U5). Not approved and not attempted.

**No authentication option is selected:** OD-R4 remains UNDECIDED.

## 1. Supplementary backup (A-0)
| Item | Result |
|---|---|
| Existing backups, verified first | `gowellmy-preserve-20261121`: 517/517 OK. `gowellmy-eval-addendum-20261121`: 4/4 OK. Both manifests' hashes identical before and after; neither modified |
| Scope rule | Every file created or modified after the primary backup that neither earlier backup covers: source-hash check of the primary backup, plus a scan of untracked files |
| Destination | `E:/Utar/Degree/Y3/FYP/FYP 2/backup/gowellmy-ws01-addendum-20261121/` (new; repository-relative paths) |
| Included (12) | The 11 WS-01 documents in `docs/execution/2026-11-22/security-assessment/` (as at 22:1x on 2026-11-21, before this report) and `docs/gap-register.md` (WS-01B version, `8d1688bd…`) |
| Per-file verification | Source hashed before and after copying and compared with the copy: 12/12 identical |
| Manifest | `MANIFEST.sha256`: 15 entries (12 files, `README.md`, `meta/file-list.txt`, `meta/source-hashes.sha256`). Independent `sha256sum -c`: 15/15 OK. Manifest sha256 `80f6c6f334761b3dd39bbf8f34db4c856b1cafd77b8b8098824fc3c3b6db599d`. Size 164 KB |
| Exclusions | `1`, `c` (already in the primary backup's `quarantine/`, unchanged); `agent_eval_v1_1_2026-11-21_full.json` (already in the eval addendum; hash identical); `.env`, `frontend/.env.local` (secrets; not opened). No other changed file exists |
| Not included | **This report**, which was written after the backup |

## 2. U3 preflight (Part 2)
| # | Condition | Result | Evidence |
|---|---|---|---|
| 1 | At least 3 GB free RAM | **FAILED**: 2.85 GB, then 2.48 GB (22:13:41) | `Win32_OperatingSystem.FreePhysicalMemory`. The largest consumers are desktop applications (memory compression 929 MB, two editor processes, several browser processes); none was touched |
| 2 | Port 8001 free | Verified: 0 connections | `Get-NetTCPConnection -LocalPort 8001` |
| 3 | No existing process affected | Verified: no backend on :8000 or :8001; the unrelated `java.exe` on :8080 and PostgreSQL on :5432 would not be touched | Phase 0 report §1 and this check |
| 4 | Launch environment | **Prepared, not applied:** `POSTGRES_URI=""`, `GOCARE_DEMO_MODE=1` (accepted: `config.py:44`, `_DEMO_ON = {"1","true","yes","on"}`), `GOCARE_ENV=dev`, `GOCARE_RUN_REPORTS=0`. Process variables override `.env` (`env.py:31`, `override=False`) | source |
| 5 | Scripted agents; no Gemini or Groq | Verified statically: each of the four agent builders switches to scripted agents when `config.demo_mode` is set (`agents/medical_planning_agent.py:41`, `travel_arrangement_agent.py:41`, `travel_logistics_agent.py:37`, `verification_agent.py:27`). `scripted_agents.py` imports no model client or HTTP library (`:22-33`). Startup runs `assert_demo_ready()` (`main.py:65-68`). Demo mode needs no Google key (`config.py:360-363`) | source |
| 6 | No Firebase credentials; no outbound network | Verified statically: no Firebase use in the backend (WS-01C S4). E-5A runs the demo workflow with every non-loopback lookup and connection refused **and recorded**, and asserts nothing was recorded (`test_e5a_workflow.py:14-17, 57-66`). That is test evidence from an earlier accepted run, not re-run here. Live-process behaviour **not observed** (U3 not run) | source / earlier test record |
| 7 | Synthetic identifiers and data only | Prepared: a generated UUID session id and the built-in synthetic scenario `gocare-demo-jakarta-kl-knee-v1` | — |

**Decision:** condition 1 failed, so per the brief: **STOP, U3 BLOCKED**. No process was started.

## 3-6. Test sequence, checkpoint persistence, restart behaviour, HTTP responses
**Not executed.** No observation exists. The predictions in `WS01C_PERSISTENCE_EVIDENCE_ASSESSMENT.md` §6 remain **unverified at runtime**. They are not recorded as results.

## 7. Resource usage
- No test process was started, so the test used no resources.
- Free RAM readings: 2.85 GB and 2.48 GB.

## 8. Log files generated
None by this work: no backend process was started. Existing `log/` files were not touched.

## 9. Deviations and unexpected behaviour
- No deviation from the authorised scope.
- One observation: free RAM is falling and fluctuating (3.19 GB → 2.35 GB → 2.85 GB → 2.48 GB across today's checks), so the 3 GB gate depends on other applications' memory use.

## 10. Limitations and remaining unknowns
- U3's runtime questions remain open:
  - whether the pre-restart pause and options appear as predicted;
  - the post-restart responses to free text, select and redo;
  - whether a new session runs normally after restart;
  - whether the live process attempts any outbound connection.
- **To unblock U3:** free memory to at least 3 GB, for example by closing browser or editor windows, which is the owner's choice. Then re-run Part 2 and Part 3 under the existing A-6 authorisation. A-0 does not need repeating unless further files change; this report would then need adding to a backup.
- U1, U2, U4 and U5 remain not approved or blocked, as in the Phase 0 report.
