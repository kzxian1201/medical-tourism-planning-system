# Owner decision register: authentication and session security

Date: 2026-11-22. **Every entry is OWNER_DECISION_REQUIRED. No default has been adopted.** A recommended default is advice only. Existing decisions stand until the owner changes them.

## 1. Existing decisions carried forward (not changed)

| Decision | State | Effect here |
|---|---|---|
| OD-R3, OD-R8 acceptance conditions and thresholds | Approved | Reused in the matrix |
| OD-R4 authentication architecture | **UNDECIDED** | AUTH-OD-01, 04 |
| OD-R5 independent review | Deferred | AUTH-OD-18 |
| OD-R7 GAP-DEL-1 registered | Approved | Lifecycle document |
| OD-R9 body `user_id` mismatch is 403; absent uses the verified UID | Approved as a requirement, not implemented | AD-4 |
| OD-R10 revocation | **NOT DECIDED** | AUTH-OD-03 |
| OD-R11 C-15 | Approved with limits | Unchanged |
| RD-14 lock | Design only. "OD-R14" was not found in the records | AUTH-OD-11 |
| RD-11 AE-17 KNOWN_FAIL | Recorded | Unchanged in v1.1 |
| Deployment | **UNDECIDED** | AUTH-OD-15 |

## 2. Register

### Blocking P0

| ID | Decision | Recommended default | Alternatives | Risk if wrong or delayed | Approval needed | Depends on |
|---|---|---|---|---|---|---|
| AUTH-OD-01 | Adopt the target direction (backend verification + registry + internal thread ids) | Adopt | Keep localhost-only; other architecture | The system stays unprotected | Owner | - |
| AUTH-OD-02 | Verification library | `google-auth` core with mandatory wrapper checks, pinned | `firebase-admin`; another JWT library | Wrapper mistakes (AF-20); or credential handling | Owner; dependency approval | 01 (03 may later change the choice) |
| AUTH-OD-04 | Ownership model | H: registry keyed by (UID, session id) | A: derived thread id; B: global key; A + B | Isolation or lifecycle gaps | Owner | 01 |
| AUTH-OD-05 | Session creation | Explicit `POST /sessions` | Implicit on first chat | Parity (implicit); plan start needs the backend (explicit) | Owner | 04 |
| AUTH-OD-07 | Uniform 404 for unknown, foreign, deleted on every path | Yes | Keep the present per-path messages | Existence leak; changes free text on unknown ids | Owner | 04, 05 |
| AUTH-OD-08 | Authentication-off switch | None | Switch refused in production | Fail-open through a wrong label (AF-19) | Owner | 17 |
| AUTH-OD-10 | Edge cases: empty `user_id` is 403; nested profile identity ignored; field removed from the contract | Yes | Ignore empty; keep field | Ambiguity | Owner | OD-R9 |
| AUTH-OD-14 | Sessions and threads created before the change | Not migrated; unreachable; remove later by separate authorization | Claim by first use (unsafe: an attacker could claim); back-fill from Firestore (needs credentials, and documents are client-writable) | Data left behind, or wrong ownership | Owner | Removal only: 13 |
| AUTH-OD-17 | Modify existing tests; new evaluation dataset version and gates | Yes, in a new version; v1 and v1.1 frozen | Separate suites only | Loss of comparability | Owner | - |
| AUTH-OD-21 | Authorise implementation, per wave, and commits | Per wave | One approval | Unreviewed change | Owner | The other entries in this table |

### Needed before exposure

| ID | Decision | Recommended default | Alternatives | Risk | Approval needed | Depends on |
|---|---|---|---|---|---|---|
| AUTH-OD-03 | Token revocation (OD-R10) | No per-request check at first; document the window of about one hour; revisit with Admin SDK | `check_revoked` each request; cached check | Stolen token usable until expiry; or latency and availability cost | Owner | 02, 15 |
| AUTH-OD-06 | Registry storage | Memory now; PostgreSQL when deployed | Firestore (server-only collection, credentials) | Lost sessions on restart; inconsistent pairs | Owner; SQL review | 15 |
| AUTH-OD-09 | Client-supplied profile | Accept content, overwrite identity (interim) | Server-side read (credentials) | Forged profile content affects only the caller's plan | Owner | 15 |
| AUTH-OD-11 | Lock position and busy answer | Before the stream, 409, guaranteed release | RD-14 preference: in the generator, SSE busy event | Lock leak, or no HTTP status | Owner | RD-14 |
| AUTH-OD-15 | Hosting, TLS, workers, PostgreSQL, outbound HTTPS | Undecided; single worker, localhost until decided | - | Design limits in AD section 6 | Owner | - |
| AUTH-OD-16 | Docs routes, CORS list, size limits, rate limits | Docs off outside development; explicit CORS; limits from SEC-01 §3; rate limits later | Keep defaults | Exposure, abuse | Owner | 15 |
| AUTH-OD-18 | Independent security review (OD-R5) | Required before exposure | Owner review only | Same author for design and checks | Owner | 02, 04 |
| AUTH-OD-20 | Reject unknown `GOCARE_ENV` values | Yes | Keep "anything else is dev" | Demo or memory mode in a mislabelled deployment | Owner | - |

### Lifecycle and privacy

| ID | Decision | Recommended default | Alternatives | Risk | Approval needed | Depends on |
|---|---|---|---|---|---|---|
| AUTH-OD-12 | Deletion architecture, recent sign-in limit, cancel rule | D1 client-coordinated first; cancel not possible once threads are removed | D2 server-run with Admin credentials | Unfinished deletions (D1); credential risk (D2) | Owner | 02, 15 |
| AUTH-OD-13 | Retention for checkpoints, unused sessions, tombstones, audit, logs, reports, backups | Owner and legal decision; no default period proposed, except that tombstones outlive token lifetime | - | Over-retention; or loss of evidence | Owner, legal | - |
| AUTH-OD-19 | Remove `user_id` and `session_id` from prompts and logs | Yes | Keep | Identifiers sent to a provider (AF-13); prompt change needs evaluation | Owner | - |
| AUTH-OD-22 | Account-deletion button defect (AF-15) | Fix together with backend deletion (WP-14); meanwhile correct or hide the claim on the page | Fix now alone | Alone, it enables deletion that leaves checkpoints; unfixed, users cannot delete | Owner | 12 |

## 3. Order of decisions
1. 01, 04, 02 (with a provisional answer to 03). 2. 05, 07, 08, 10, 14. 3. 17, 21 (Waves 0-2). 4. 11, 12, 19, 20, 22. 5. 13, 16, 18. 6. 06, 09, 15.

## 4. Dependencies that cannot be decided in code
Durable sessions, several workers, revocation and server-run deletion depend on AUTH-OD-15 and on credentials. The P0 design does not.

This register does not request approval for any action beyond deciding these items.
