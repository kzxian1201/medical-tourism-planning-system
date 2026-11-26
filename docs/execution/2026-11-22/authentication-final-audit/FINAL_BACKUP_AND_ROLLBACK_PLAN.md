# Final backup and rollback plan

2026-11-22. No backup was created by this audit.

## 1. Is a new backup needed? **Yes, before any implementation.**

| Content | In `gowellmy-auth-impl-20261122-1154`? |
|---|---|
| Modified and untracked source and tests | Yes (current; hashes match) |
| Git bundle of the branch, including the 10 unpushed commits | Yes |
| Five Wave 0.1 appendices | No |
| `authentication-consolidated-programme/`, `authentication-final-audit/` | No |
| Byte-exact copies of unmodified tracked files (NF-13) | No |
| Knowledge base (4.1 MB) | No; in `gowellmy-preserve-20261121` |
| Installed package list | No |

## 2. Backup B0 (first authorized step)

Folder `E:/Utar/Degree/Y3/FYP/FYP 2/backup/gowellmy-auth-B0-<time>/`, new, outside the repository:
1. All 261 tracked files byte-exact from the working tree, and all untracked non-ignored files.
2. The knowledge base file, hashed before and after copying.
3. `git bundle` of the branch; `git status`, `git diff`, HEAD, `core.autocrlf`.
4. `.venv` package list, read from metadata.
5. `MANIFEST.sha256` with plain relative paths, `README.md` with the restore steps.
6. Restore test into scratch: hashes of every file equal the manifest.

Not included: `.env*` (yours to protect), `log/`, `.langgraph_api/`, `.venv`, `node_modules`. Size about 15 MB (INFERRED).
Each Wave starts with B1 to B6: changed files since the last backup, same checks. Existing backups are never modified.

## 3. Rollback

| Wave | Method | Not reversible |
|---|---|---|
| 1 | Remove the nine files and the one line; `.venv` from the recorded list (with your approval) | - |
| 2 | Restore the whole cutover, backend and frontend together, from B2. Never partly | Memory sessions |
| 3 | Restore from B3; Wave 4 must not be active | - |
| 4 | Restore from B4 | Deletions performed (synthetic only) |
| 5 | Restore from B5 | Text already logged |
| 6 | Remove the new version | - |

Restore order: stop processes started for the test; record state; restore listed files; compare hashes; run the smallest relevant batch under the RAM gate; record. Restoring over the working tree needs your confirmation.

## 4. Triggers
A failing acceptance criterion or existing test without an approved explanation; a negative control that does not fail; a package change outside the list; an unexpected repository change; B3 failing after the Wave 2 cutover.

## 5. Demo protection
Before Wave 2 wiring: B2 complete and restore-tested. If the cutover is not accepted by **27 November**, restore B2 and demonstrate the present system on localhost with synthetic data, stating that authentication is unfinished. (Date PROPOSED.)

## 6. After exposure
Not planned. Never return to an unauthenticated build.

## 7. Backup and rollback record (2026-11-22 evening)

| Item | Result |
|---|---|
| B0 | **NOT CREATED.** Below 3 GB the briefing allows only documentation and read-only inspection |
| Existing manifests (`sha256sum -c`) | 7 of 7 pass: auth-impl 335, eval-addendum 4, exec-20261120 31, preserve-20261117 163, preserve-20261118 195, preserve-20261121 517, ws01 15 |
| P1 manifest (`gocare-p1-20261115-101721`) | Not re-verified (section paths; needs its own procedure). Not evidence of damage |
| Knowledge base hash | `0784932f...1534`, equal to the P1 record |
| B0 exclusions, for when it runs | `.env`, `frontend/.env.local`, `log/`, `.langgraph_api/`, `.venv`, `node_modules`, `.next`, caches |
| B0 addition needed | `agent_eval_v1_1_2026-11-21_full.pytest.log` is ignored by git but is evaluation evidence; include it |
| Rollback performed | None; nothing to roll back |

## 8. Backups made (2026-11-22)

| Backup | Manifest | Restore test |
|---|---|---|
| `gowellmy-auth-B0-20261122-2155` | 555/555 (`f877f15df1fda5b5`) | 546/546 byte-identical, 0 line-ending differences, diff and HEAD equal |
| `gowellmy-auth-W1-20261122-2217` | 650/650 (`7a3a5377d0e71078`) | 555/555 byte-identical, 0 line-ending differences, diff and HEAD equal |
| `gowellmy-auth-W2partial-20261122-2225` | 607/607 (`97c0f7d06efdac17`) | 556/556 byte-identical, 0 line-ending differences, diff and HEAD equal. Made before these final record entries |

In a fresh clone, Git status first listed extra files because of stale sizes in the clone index. After the index was rebuilt from HEAD, its entries were identical (B0) and the status was byte-equal (all three).

**Rollback.** Wave 2 part: delete `session_registry.py` and `test_session_ownership.py`; restore `langgraph.json` and `graph/server.py` from W1. Wave 1: delete `ai_service/src/auth/` and the four Wave 1 test files; remove the `firebase-admin` line. `.venv`: uninstall only the 16 packages in `evidence/ev_w1/locked.txt`, with owner approval. Restoring over the working tree needs owner confirmation.

## 9. Backups for Waves 2 and 3
B2 (565/565), W2 (669/669), W3 (701/701), all byte-identical on restore. Rollback of the cutover: from B2, backend and frontend together; `../../2026-11-23/AUTHENTICATION_COMPLETION_REPORT.md`, section 5.
