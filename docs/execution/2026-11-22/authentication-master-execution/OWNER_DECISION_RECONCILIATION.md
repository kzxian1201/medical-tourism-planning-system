# Owner decision reconciliation

2026-11-22. Append-only. Source register: `../authentication-architecture/AUTH_OWNER_DECISION_REGISTER.md` (unchanged). Approval provenance for §1: the owner's master briefing of 2026-11-22, section 2.

## 1. OWNER_APPROVED (10)

| Decision | Approved direction (as briefed) | Qualification recorded | Not approved by it |
|---|---|---|---|
| AUTH-OD-01 | Backend identity verification, server-managed ownership registry, internal thread IDs | - | Deployment |
| AUTH-OD-02 | Firebase Admin SDK preferred, subject to dependency and credential feasibility | Verify behaviour, compatibility, initialization, credential strategy, testability first | Installing without checks; creating keys; real credentials, project or configuration |
| AUTH-OD-04 | Model H: registry keyed by `(verified_uid, public_session_id)`, server-generated internal thread ID | - | Durable storage (AUTH-OD-06) |
| AUTH-OD-05 | Explicit `POST /sessions` | - | - |
| AUTH-OD-07 | Uniform 404 for unknown, foreign, deleted sessions on applicable session operations | Scope in plan §4 item 6 | - |
| AUTH-OD-08 | No authentication-off mode in production; isolated synthetic provider only under explicit local test configuration | Must be impossible to activate in production; unknown names, malformed or conflicting settings fail closed | A runtime switch (CT-04) |
| AUTH-OD-10 | Empty body `user_id` 403; nested profile identity ignored; remove untrusted identity fields where feasible | OD-R9 kept | - |
| AUTH-OD-14 | Pre-cutover sessions not migrated or claimed; inaccessible through the new API | Not to be described as migrated, deleted or erased | Legacy checkpoint cleanup |
| AUTH-OD-17 | Preserve v1 and v1.1; new version for authentication/security evaluation | - | Changing existing tests (CT-10) |
| AUTH-OD-21 | Each implementation Wave needs explicit authorization | - | Any Wave so far |

**Difference from the review's recommended default:** AUTH-OD-02 (review: `google-auth`) and AUTH-OD-08 (review: no provider at all). The owner's direction applies.

## 2. Earlier decisions still in force
OD-R3, R6, R7, R8, R9, R11 approved as recorded; OD-R5 deferred; OD-R10 not decided (= AUTH-OD-03); RD-14 design only; RD-11 AE-17 KNOWN_FAIL in v1.1. **OD-R4** (architecture) is answered in substance by AUTH-OD-01 and 04; the historical files are not edited.

## 3. Remaining decisions (12): none approved

| ID | Current state | Recommended choice | Alternatives | Security impact | Dependencies | Blocks the local demo? | Blocks external exposure? | Exact approval required |
|---|---|---|---|---|---|---|---|---|
| AUTH-OD-03 Revocation | Not decided | Initial: no per-request check; document that a revoked or disabled user keeps access until expiry (about one hour) | `check_revoked` every request; cached | Stolen-token window | OD-02 credential strategy K2 for checking | No; **a provisional answer is needed for Wave 1** | Yes | "Approve no revocation check for the local demo, documented" or choose another |
| AUTH-OD-06 Registry storage | Not decided | Memory registry paired with MemorySaver for the demo | PostgreSQL; Firestore server-only | Sessions lost on restart; single process | OD-15 for durable | Wave 2 needs it | Yes | "Approve memory registry for the local single-process demo" |
| AUTH-OD-09 Profile trust | Not decided | Accept profile content, overwrite identity, limit size | Server-side read | Forged content affects the sender's own plan | OD-15, credentials | Wave 2 interim | Yes | "Approve interim client profile content" |
| AUTH-OD-11 Lock | Direction fixed by the briefing; formal approval open | Before `StreamingResponse`, 409, guaranteed release | RD-14: in the generator, SSE busy | Double application | Wave 2 | Wave 3 | Yes | "Approve lock design; supersedes RD-14 placement" |
| AUTH-OD-12 Deletion | Not decided | D1 client-coordinated; recent sign-in; no cancel after threads are removed | D2 server-run | Residual data | OD-13, Wave 3 | Wave 4 | Yes | "Approve D1 or D2, recency limit, cancel rule" |
| AUTH-OD-13 Retention | Not decided | No default proposed; tombstone must outlive token lifetime | - | Over-retention or loss of evidence | Legal | Tombstone period blocks Wave 4 | Yes | Period per store |
| AUTH-OD-15 Hosting | Not decided | Stay local, one worker | Any hosting | Exposure | - | No | Yes | Hosting, TLS, workers, PostgreSQL, outbound HTTPS |
| AUTH-OD-16 CORS, docs, limits, rates | Not decided | Explicit CORS; docs off outside development; 64 KB body, 4,000 characters | Defaults | Abuse, disclosure | OD-15 | Wave 5 (body limit useful in Wave 2) | Yes | Values |
| AUTH-OD-18 Independent review | Deferred (OD-R5) | Before exposure | Owner review | Same-author bias | Waves 1-5 | No | Yes | Reviewer and scope |
| AUTH-OD-19 Identifier minimisation | Not decided | Remove from prompts and logs | Keep | Identifiers to a provider | Prompt tests | Wave 5 | Yes | "Approve prompt and log change" |
| AUTH-OD-20 Strict `GOCARE_ENV` | Not decided; required by briefing §7 (CT-05) | Reject unknown values; list `dev`, `prod`, `production` | Keep fallback | Mislabelled production | Current `.env` value UNKNOWN: a strict check could stop the owner's launch | Wave 5 | Yes | Allowed values; treatment of legacy `ENV` |
| AUTH-OD-22 Deletion page | Not decided | Fix with Wave 4; until then correct or hide the claim | Fix alone | False promise, or deletion without backend cleanup | OD-12 | No | Yes | "Approve interim wording" and/or Wave 4 fix |

**Wave 1 needs only:** authorization, dependency and credential approval (OD-02 conditions), and a provisional OD-03.

## 4. Change log

| Date | Entry |
|---|---|
| 2026-11-22 | Ten decisions recorded as OWNER_APPROVED from the briefing; twelve recorded as open |

---

# Wave 0.1 addendum (appended 2026-11-22)

No decision was made or changed. The ten OWNER_APPROVED entries stand. Twelve remain open.

## 1. Token policy: five separate questions

| Question | What it answers | Who checks | Needs |
|---|---|---|---|
| Q-A Signature and claims | Is this a genuine, unexpired token for this project? | SDK plus wrapper | Project ID, public keys. Always on |
| Q-B `auth_time` sanity | Is the sign-in time plausible (present, numeric, not in the future)? | Wrapper | Firebase's rule is "Must be in the past" (DOCUMENTED) |
| Q-C Recent sign-in | Did the user sign in recently enough for **this** operation? | Operation-specific | A limit per operation |
| Q-D Revocation | Were tokens revoked after this one was issued? | SDK `check_revoked` (compares `iat` with the account's valid-after time) | Real credential; a network call |
| Q-E Disabled or deleted account | Does the account still exist and is it enabled? | SDK `check_revoked` path (`get_user`) | Same as Q-D |

Without Q-D and Q-E, a revoked, disabled or deleted account keeps access until the token expires (about one hour, DOCUMENTED). It then cannot refresh. A backend tombstone can refuse an account that **this system** deleted, independently of Firebase.

## 2. `auth_time` alternatives

| Option | Effect | Trade-off |
|---|---|---|
| T0 Sanity only | Rejects impossible values | No recency |
| T1 One maximum age for every request | Forces periodic sign-in | Long-lived sessions would be cut off mid-plan; not required by Firebase |
| T2 Recency only for sensitive operations (account deletion; possibly others) | Firebase's own example uses five minutes before issuing a session cookie (DOCUMENTED) | Limits per operation to decide |
| T3 T2 plus re-authentication prompt in the frontend | Best user flow | Frontend work (Wave 4) |

No universal age threshold is assumed. T0 belongs to Wave 1. T2 and T3 belong to AUTH-OD-12.

## 3. Revocation alternatives (AUTH-OD-03, **undecided**)

| Option | Immediate effect of revocation | Credential | Availability and latency | Trade-off |
|---|---|---|---|---|
| P0 None | No; up to about one hour | K1 | No extra call | Simplest; documented window |
| P1 Every request | Next request | K2 | Extra round trip ("an expensive operation", DOCUMENTED); Firebase outage affects requests | Strongest |
| P2 Cached for a few minutes | Within the cache time | K2 | Fewer calls | Cache and failure rules |
| P3 Only on sensitive operations (session creation, finalization, deletion) | At those points | K2 | Few calls | Chat remains in the window |
| P4 Own denylist or tombstone | Immediate for accounts this system knows about | K1 | Registry lookup | Does not see revocations made in Firebase |

P4 can be combined with any other. P1 to P3 must define what happens when the lookup fails (deny is the safe choice). **A provisional answer for Wave 1 is needed only to fix what AT-06 asserts;** W1-F asks for P0 for the local demo and nothing more.

## 4. New decision needed

| ID | Decision | Options | Recommended | Blocks |
|---|---|---|---|---|
| AUTH-OD-23 (new) | LangGraph Studio | S-a remove; S-b developer-only with refusal rules; S-c authenticate | S-a, or S-b if Studio is needed | Wave 2 claim that no unauthenticated path remains; not Wave 1 |

## 5. Open decisions after Wave 0.1

| Needed for | Decisions |
|---|---|
| Wave 1 | W1-A to W1-G (including provisional AUTH-OD-03) |
| Wave 2 | AUTH-OD-06, 09, 23; existing-test changes (CT-10); body limit from AUTH-OD-16 if wanted then |
| Wave 3 | AUTH-OD-11 |
| Wave 4 | AUTH-OD-12, 13, 22 |
| Wave 5 | AUTH-OD-16, 19, 20 |
| Exposure | AUTH-OD-03 (final), 15, 18 |

## 6. Change log

| Date | Entry |
|---|---|
| 2026-11-22 | Wave 0.1: policy questions separated; AUTH-OD-23 registered as open; no decision adopted |
