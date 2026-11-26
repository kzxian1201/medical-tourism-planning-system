# Implementation progress

Append-only. One section per Wave.

## Wave 0: architecture freeze and preflight (2026-11-22)

| Field | Record |
|---|---|
| Authorization | Briefing section 15 ("Begin with Wave 0"). No source change permitted |
| Scope | Preflight, reconciliation, mapping, feasibility, risks, records |
| Files changed | Eight new documents in this folder. No application file |
| Dependencies added | None |
| Tests executed | None |
| Tests not executed | All (see `TEST_EVIDENCE_REGISTER.md`) |
| Security implications | None at runtime. New findings NF-01 to NF-06 |
| Known limitations | SDK facts come from its GitHub `master` source and PyPI metadata through a fetch agent; not installed or run. Test counts are static. Same author as the design |
| Backups | Three existing backups verified: 517/517, 15/15, 4/4. Manifests `aca6a38b89a8acfe`, `80f6c6f334761b3d`, `8e3c1a5dc9deb4a5` (first 16 digits) |
| Acceptance | **Wave 0 complete.** Awaiting owner review |

**Architecture document hashes (first 16 digits):** ACCOUNT_DELETION `4bf53af371bb6004`; EXECUTIVE_SUMMARY `fa556b8bd2120a05`; FILE_LEVEL_PLAN `57f019ceadc847fa`; OWNER_DECISION_REGISTER `f4df3c19c7ee35c4`; ACCEPTANCE_MATRIX `56ab94b3603ac7ba`; TARGET_ARCHITECTURE `c65bc6f8e95fe01a`; THREAT_MODEL `8d67f3c6a33be3ba`; SESSION_OWNERSHIP `51a2e24c908c5aa3`.

### Wave 1 authorization request

Wave 1 cannot start without all of the following. Nothing else is requested.

| # | Exact approval | Covers | Does not cover |
|---|---|---|---|
| W1-A | Implement Wave 1 as in `MASTER_EXECUTION_PLAN.md` section 7.1 and `FILE_CHANGE_REGISTER.md` section 2 | Nine new files and one line in `requirements.txt`; components **not wired** to live routes | `main.py`, `env.py`, `config.py`, frontend, existing tests |
| W1-B | Resolver run for `firebase-admin` in a scratch virtual environment, with network access to PyPI | Planning and download there | Project `.venv` |
| W1-C | If W1-B shows no change to any pinned package: install the pinned version in the project `.venv` and pin it | The resolved set, listed first in the record | Upgrading anything else. If any existing package would change, stop and report |
| W1-D | Version choice: 7.8.0 (latest; about ten days old) or an earlier release named by the owner | - | - |
| W1-E | Credential strategy K1 for Wave 1: project id plus anonymous credentials, verification only | No secrets | K2, real project access |
| W1-F | Provisional AUTH-OD-03: no revocation check in the local demo, stated as a limit | AT-06 documents the window | Final revocation policy |
| W1-G | Run targeted offline tests with the network blocked. Normal side effects: log files in `log/` if project modules are imported, and `.env` loaded by the package as in every existing run | Wave 1 tests, NC-1, NC-2, NC-10 | Full suite, unless RAM allows and the owner agrees |

Wave 2 will additionally need: changing existing tests (CT-10), AUTH-OD-06 and 09 interim approvals, and the NF-01 choice.

### Backup record
Appended after creation, below.

| Field | Record (2026-11-22 11:54) |
|---|---|
| Location | `E:/Utar/Degree/Y3/FYP/FYP 2/backup/gowellmy-auth-impl-20261122-1154/` (new folder) |
| Content | 328 modified and untracked non-ignored files; Git bundle of the branch (verified by `git bundle verify`); `tracked-changes.patch`; HEAD and status |
| Excluded | `.env` files (none in the list), the knowledge base (in `gowellmy-preserve-20261121`), `log/`, other ignored data |
| Verification | Source hashes unchanged during the copy; copies 328/328 OK; manifest 335/335 OK; manifest sha256 `efbc2efe08a2a85a…`; about 8 MB |
| Existing backups | The three manifest hashes are unchanged |
| Not included | This backup record, added after the copy |
| Restore test | Not performed |

---

## Wave 0.1: security gate clarification (2026-11-22)

| Field | Record |
|---|---|
| Authorization | Owner's Wave 0.1 brief. Read-only, plus append-only records |
| Scope | Studio, SDK credentials, token policy, ordering, test isolation, backup restore |
| Files changed | Appended: `MASTER_EXECUTION_PLAN.md`, `KNOWN_GAPS_AND_RISKS.md`, `OWNER_DECISION_RECONCILIATION.md`, `TEST_EVIDENCE_REGISTER.md`, this file. Not changed: `FILE_CHANGE_REGISTER.md`, `ACCEPTANCE_MATRIX.md`, `FINAL_SECURITY_SUMMARY.md` |
| Dependencies added | None; `.venv` untouched |
| Tests executed | None |
| Runtime observation | None of Studio, Firebase or the application was started |
| Acceptance | Clarification complete; **Wave 1 not started** |

### Restore test of `gowellmy-auth-impl-20261122-1154`

| Step | Result |
|---|---|
| Path and artefacts | Present: `README.md`, `MANIFEST.sha256`, `git/` (bundle, patch), `worktree/`, `meta/` |
| Restore instructions | README names the content and the verify command; it has **no step-by-step restore procedure** |
| Manifest before | 335/335 OK; `efbc2efe08a2a85a` |
| Clone from bundle into scratch | HEAD `045948d…`, equal to the recorded HEAD; 41 commits; clean |
| Overlay of `worktree/` | 328/328 files match `source-hashes.before` |
| `git status` | Identical to the recorded status (328 entries) |
| `git diff` hash | `e27652431d83b0f4`, equal to the original and to the saved patch |
| Patch-only path (second clone) | Applies cleanly; 61 modified; same diff hash. Bytes: 26 identical, 35 differ from the working tree |
| Tracked files against the original working tree | 154 byte-identical; **107 differ in line endings only**; 0 differ in content |
| LF checkout (third clone) | 186 identical, 75 line endings only, 0 content; status identical |
| Excluded data | No `.env`, `log/` or knowledge base in the restore, as designed |
| Original backup after | Unchanged (sizes, times, 335/335 OK) |

**Result: PASS for Git state, uncommitted work and content. PARTIAL for byte-exact unmodified files** (line endings). The working overlay path is the reliable one; the patch-only path changes line endings in some files. This also answers the older "CRLF apply untested" note.

Restored copies remain in the session scratch folder (`r1`, `r2`, `r3`); they are temporary and were not run.

**Restore procedure that worked**
1. Verify `MANIFEST.sha256`.
2. `git clone -b overhaul/2026-11 git/overhaul-2026-11.bundle <new folder>` with long paths enabled.
3. Copy `worktree/` over it, keeping times.
4. Check `meta/source-hashes.before` and `meta/status.txt`.
5. Add the knowledge base and environment files from their own protected locations if the tree must run.

### Approvals still required (unchanged in number, two revised)

| # | State after Wave 0.1 |
|---|---|
| W1-A | Required. Revised file list: `ai_service/src/auth/` (five files), four test files, one `requirements.txt` line. No route class. Not wired |
| W1-B | Required: resolver in a scratch environment, network to PyPI |
| W1-C | Required: install only if no existing package changes |
| W1-D | Required: 7.8.0 (source read at its tag) or another version, whose source must then be re-read |
| W1-E | Required: K1 verification-only. Outside Firebase's documented path; stop if V-14 fails |
| W1-F | Required: P0 (no revocation check) as a provisional local-demo policy; AUTH-OD-03 stays open |
| W1-G | Required, **narrower**: targeted tests by the isolated method (no `.env`, no `log/` writes expected) |

None is granted by this record.
