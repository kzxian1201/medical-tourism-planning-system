# WS-01 Security threat model: authentication, session ownership, cross-session isolation

Assessment date: 2026-11-21. Scope: the backend `/chat/stream` path, LangGraph checkpoints, and the frontend-to-backend boundary. Firestore is covered only where it interacts with the backend.

## 1. Assets and trust boundaries
| Asset | Location | Current guard |
|---|---|---|
| Plan state (profile used, medical options, travel and logistics, final proposal) | LangGraph checkpoints keyed by `thread_id` = client `session_id` (`main.py:718`) | Secrecy of the UUID only |
| User profile (medical context, dates, nationality) | Firestore `profile/public` (rules); copied into every new run from the request body (`main.py:629-637`) | Firestore rules; the backend trusts the body |
| Session ids | Browser (localStorage, Firestore); backend logs and run reports (`main.py:735`, `callbacks.py:222`) | None (plain text) |
| Service capacity / model spend | Backend process | Localhost CORS default; demo mode is offline |

Trust boundaries:
- **TB1** browser ↔ Firebase: Firebase Auth plus rules. VERIFIED (repo rules).
- **TB2** browser or any client ↔ backend: **no authentication**. VERIFIED.
- **TB3** backend ↔ checkpoint store: trusted server credential; no per-user partition. VERIFIED.

## 2. Threats (STRIDE-style)
| ID | Threat | Precondition | Path | Impact | Likelihood today | Existing mitigation | Status |
|---|---|---|---|---|---|---|---|
| T1 | **Spoofing**: act as any user | Network reach to the backend | Any `/chat/stream` call; `user_id` is free (`main.py:635`) | Plans created under any claimed uid | High once reachable | Localhost CORS default; README binds to 127.0.0.1 | VERIFIED gap |
| T2 | **Cross-session read** (information disclosure) | Knowledge of another user's `session_id` | Free text or HOLD → `_closing_event` returns the pause payload or `FinalProposal` (`main.py:660-700`) | Disclosure of plan contents (medical context reflected in options and proposal) | Medium: a UUIDv4 is not guessable, but leaks via logs, run reports, screen shares or a shared device | Random UUID | Inferred from code (no executable test) |
| T3 | **Cross-session tampering** (select / redo) | Same as T2 | `_select` / `_redo` → `aupdate_state` (`main.py:450-531`) | The victim's plan changes; R3 limits choices to valid options for the paused step | Medium | R3, S1 | Inferred from code |
| T4 | **Cross-session resume / finalize** | Same as T2, plan at the logistics pause | Select at logistics → finalize (`main.py:515-523`) | Victim's plan finalized without consent | Medium | Validation gates (not identity) | Inferred from code |
| T5 | **Thread hijack via new run** | Same as T2, thread finished (no pending step) | New input on that `thread_id` (`main.py:675-679`, `:727`) | Victim's thread gets new input and an attacker-supplied profile | Medium | none | Inferred from code |
| T6 | **Session identifier tampering / injection** | Any client | Arbitrary `session_id` string (no format or length limit, `api.py:20`) | Creating threads under chosen ids; log and report-name noise (the file name is sanitised, `callbacks.py:222`) | High | File-name sanitising only | VERIFIED gap |
| T6b | **Predictable session id** | Frontend served over plain HTTP from a non-localhost address (no secure context, so no `crypto.randomUUID`) | Fallback `Date.now()` + `Math.random()` (`SessionContext.tsx:426-428`) | Ids become partly guessable, which raises T2-T5 likelihood | Low today (localhost is a secure context); UNKNOWN for any other deployment | none | VERIFIED code path; runtime use UNKNOWN |
| T7 | **Identity mismatch** | Any client | `user_id` differs from the stored profile's uid | Never detected: there is no stored ownership to compare against | High | none | VERIFIED (no comparison exists) |
| T8 | **Repudiation / audit** | — | No verified identity in logs | Actions cannot be attributed | — | none | VERIFIED |
| T9 | **Session id leakage** | Access to `log/` | Run reports and the error log hold raw session ids | Enables T2-T5 | Medium (local files) | `log/` is git-ignored and excluded from backups | VERIFIED |
| T10 | **DoS / cost abuse** | Network reach | Unbounded body fields (`chat_history`, `session_state`: `api.py:25-26`); no rate limit | Resource exhaustion; live-model cost outside demo mode | Medium | none | VERIFIED gap |
| T11 | **Concurrent same-session requests** | Two requests on one thread | No per-session lock (RD-14 design only) | Interleaved updates | Low-medium | R3 (sequential duplicate) | VERIFIED gap (AE-16 PASS_PARTIAL) |
| T12 | **Unauthorised checkpoint store access** | Database credentials or network | PostgreSQL :5432 listens on all interfaces; pg_hba allows loopback only (SEC-02) | Direct read of all checkpoints | UNKNOWN (firewall NOT FULLY VERIFIED, SEC-02) | pg_hba loopback-only | See SEC-02 |

## 3. Demonstrated versus inferred
- **Demonstrated** (by reading code, VERIFIED): there is no token, no ownership check and no owner key; `thread_id` equals the client `session_id`; `user_id` is client-supplied.
- **Inferred, not demonstrated:** T2-T5 succeeding end to end with two distinct users. No executable cross-user test, penetration test or live reproduction exists. The inference is strong, because the code has no branch that could reject the request on identity grounds.

## 4. Context and severity
- **Demo** (localhost, synthetic data, single owner): low practical exposure.
- **Production or any shared network:** T1-T5 are blockers (consistent with AUTH-01 and AUTH-02 = P0 in the 20 Nov assessment).
- This model is not a substitute for a security specialist's review. It has not had one.
