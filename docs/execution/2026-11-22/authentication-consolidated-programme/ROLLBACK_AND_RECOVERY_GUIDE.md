# Rollback and recovery guide

2026-11-22. PROPOSED procedure. Only the restore steps in section 2 have been exercised (Wave 0.1, scratch folder).

## 1. Backups

| Backup (under `E:/Utar/Degree/Y3/FYP/FYP 2/backup/`) | Checked today |
|---|---|
| `gowellmy-auth-impl-20261122-1154` | 335/335 OK; manifest `efbc2efe08a2a85a`. Holds the modified and untracked files and a Git bundle. Does not hold the Wave 0.1 appendices or this folder |
| `gowellmy-preserve-20261121`, `gowellmy-ws01-addendum-20261121`, `gowellmy-eval-addendum-20261121` | Not re-checked in this review; verified in Wave 0 |

**At each Wave start (after AUTH-OD-25):** create `gowellmy-auth-waveN-<time>` with changed and untracked files, hashes, `git status`, `git diff` and a package list. Existing backups are never modified. No commit is used (D-6).

## 2. Restore (tested in Wave 0.1)

1. Verify `MANIFEST.sha256`.
2. `git clone -b overhaul/2026-11 git/overhaul-2026-11.bundle <new folder>` with long paths enabled.
3. Copy `worktree/` over it, keeping times.
4. Compare with `meta/source-hashes.before` and `meta/status.txt`.
5. Add the knowledge base and environment files from their own locations if it must run.

Limits: 107 unmodified files come back with different line endings, content identical (NF-13). Use the overlay, not the patch alone. Restore into a new folder; replacing the working tree needs owner confirmation.

## 3. Per Wave

| Wave | Undo | Cannot be undone |
|---|---|---|
| 1 | Delete the nine new files and the one `requirements.txt` line. Packages: reinstall the recorded list, or recreate `.venv` (owner approval) | - |
| 2 | Restore the **whole** cutover from the Wave 2 start backup, backend and frontend together. Partial rollback is not allowed: it would leave a half-protected API. Result: today's unprotected system, acceptable on this machine only | Memory sessions are lost |
| 3 | Remove the lock module and its gate step. Requests are unserialised again, so Wave 4 deletion must be off too | - |
| 4 | Remove routes and frontend changes | **Deletions performed.** Tests use synthetic, in-memory data only |
| 5 | Restore the files | Text already written to logs |
| 6 | Remove the new evaluation version | - |

If S-a (AUTH-OD-23) is chosen, `langgraph.json` and the factory are restored from Git or the backup.

## 4. Triggers

Any failing existing test without an approved explanation; a negative control that does not fail; a package change outside the approved list; an unexpected repository change; B3 not passing after the Wave 2 cutover.

## 5. After exposure (not planned)

Never return to an unauthenticated build. Stop the service or deploy a corrected authenticated build.

## 6. Order

Stop the local processes started for the test; record state and hashes; restore; re-run the smallest relevant test batch (RAM gate); append the result to `SECURITY_IMPLEMENTATION_STATUS.md`.
