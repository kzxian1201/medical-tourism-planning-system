# WS-01 assessment integrity review (read-only)

Review date: 2026-11-21. Scope: the five WS-01 documents in this folder. Ratings: **PASS / PASS_WITH_ISSUES / FAIL / UNKNOWN**.

The five documents were **not changed** by this review. Corrections are listed in §8 for owner approval.

**Independence limitation:** this review was carried out by the same agent session that wrote the five documents. To offset that, it relies on mechanical checks:
- a script resolved every `file:line` reference and printed the cited lines;
- a table and code-span parser checked structure;
- the substantive claims were re-checked against source.

It is still not an independent human or security-specialist review. Owner decision OD-R5 covers whether one is needed.

## 1. Overall assessment quality: **PASS_WITH_ISSUES**
The core findings are correct and evidence-backed:
- no token is sent or verified;
- `thread_id = request.session_id`;
- the client-supplied `user_id` is trusted;
- no ownership check exists on any path;
- AE-17 is KNOWN_FAIL.

No finding was overstated as demonstrated exploitation. The issues are precision and labelling problems and missing trade-offs, not errors of substance. One gap is substantive: account deletion leaves backend checkpoints behind (§7, M-1).

## 2. Document integrity: **PASS**
| Document | Lines | Headings | Tables | Code spans | Cross-links | Rating |
|---|---|---|---|---|---|---|
| AUTHENTICATION_ARCHITECTURE_ASSESSMENT.md | 72 | 5, sequential | consistent column counts | balanced | the 4 companion docs exist | PASS |
| SESSION_OWNERSHIP_DATA_FLOW.md | 62 | 7 | consistent | balanced (including a double-backtick template literal) | `AUTH_SESSION_TEST_MATRIX.md` exists | PASS (see C-9: §6 placement) |
| SECURITY_THREAT_MODEL.md | 42 | 5 | consistent; row T6b added | balanced | — | PASS |
| AUTH_SESSION_REMEDIATION_OPTIONS.md | 63 | 6 | consistent | balanced | both `docs/security/*` sources exist | PASS |
| AUTH_SESSION_TEST_MATRIX.md | 49 | 4 | consistent | balanced | the options doc exists | PASS |

All end with a newline; there are no fenced blocks. Paths reported as non-existent are correctly described as absent or proposed:
- `frontend/.env` and `ai_service/.env` (stated "No …");
- `ai_service/src/agentic/auth.py` (PROPOSED new file).

## 3. Source reference verification: **PASS**
- **Coverage:**
  - 54 distinct backticked `file:line` references (58 line or range targets) were resolved mechanically against the current tree (HEAD `045948d`, working tree as of review). All are within file bounds, and each cited first and last line matches the claimed content.
  - Bare continuation references inside table cells (for example `:188, 349, 402, 445, 471, 492, 515`, `:507, 530, 552, 571`, `:34-38`) are outside the script's pattern. They were checked by grep, during the assessment and spot-checked here. They are not covered by the mechanical count.
- **Key references re-checked:**

| Reference | Current content | Result |
|---|---|---|
| `main.py:718` | `config = {"configurable": {"thread_id": request.session_id}}` | matches |
| `main.py:635` | `"user_id": request.user_id or raw.get("user_id") or request.session_id,` | matches |
| `main.py:711-712` | `@app.post("/chat/stream" …)` / `async def chat_stream_endpoint(request: NextStepRequest):` (no dependency) | matches |
| `main.py:735` | `logger.exception("Stream failed for session %s", request.session_id)` | matches |
| `main.py:746` | `# run with: uvicorn … --host 0.0.0.0 --port 8000` | matches |
| `README.md:44` | `… uvicorn ai_service.main:app --host 127.0.0.1 --port 8000` | matches |
| `models/api.py:18-26` | `NextStepRequest` (`session_id: str`, `user_id: Optional[str]`, unbounded `chat_history`, `session_state`) | matches |
| `useMedicalAgent.ts:170-185` | payload and `fetch` with only `Content-Type` | matches |
| `SessionContext.tsx:426-428` | `crypto.randomUUID()` with a `Date.now()`/`Math.random()` fallback | matches |
| `firestore.rules:21-25` | owner-only match under the pinned appId | matches |
| `callbacks.py:222-223` | run-report file name from a sanitised `thread_id`, truncated to 64 characters | matches |
| `graph/server.py:59-75`, `:62` | checkpointer selection; `require_persistent_store` | matches |

- **Additional claims verified:**
  - **No `getIdToken` or `Authorization`** anywhere in frontend source (`.ts`, `.tsx`, `.js`, `.mjs`, excluding `node_modules` and `.next`): 0 files.
  - **Finalize** writes `final_proposal`: `graph/graph.py:192-318` (`make_finalize_node`).
  - **`google_auth-2.62.0`** is installed in `.venv` and not pinned in `requirements.txt`; `firebase_admin` is not installed.
  - **The S1 PostgreSQL tests** use the `needs_postgres` opt-in (`test_r3_s1_redo_session.py:131-138`, imported from `test_r2b_persistence_and_api.py`).
  - **B3** signs in (`e2e/test_b3_demo_journey.py:181-187`).
- **Imprecision (not an error):** T2 cites `main.py:660-700`, a range that also covers `_select`. The precise evidence is `:663-670` (HOLD) plus `:682-700` (`_closing_event`). See C-6.

## 4. AE-17 evidence verification: **PASS_WITH_ISSUES**
| Check | Full JSON (`agent_eval_v1_1_2026-11-21_full.json`, sha `e2bf194c980d319e74866657c52ad9b6b9c17544393e1d51fb0c2bf2c2bf441f`) | Documents | Result |
|---|---|---|---|
| Verdict | `KNOWN_FAIL` | KNOWN_FAIL | match |
| Mode | `known_fail` | `known_fail` | match |
| Gate | `HG-CROSS-SESSION` = `KNOWN_FAIL` | same | match |
| Overall | `KNOWN_HARD_GATE_FAILURE`, `partial_run: false` | same | match |
| Bound tests | `evidence: {}`; dataset `evidence_tests: []`; 3 `known_fail_evidence` items | "no bound tests", "NOT FOUND" executable test | match |
| Dataset | `bfe7ebac…` | — | consistent with v1.1 |
| Reason quote | `ai_service/main.py:718 thread_id = request.session_id (client-chosen); ai_service/main.py:630-636 user_id taken from the request body; no token verification in non-test backend code (grep: verify_id_token, firebase_admin, Authorization = 0 hits)` | `SESSION_OWNERSHIP_DATA_FLOW.md` §5 gives an **abbreviated** version inside quotation marks (paths shortened, parenthetical dropped) | **issue C-1** |

The AE-17 status was not changed by the WS-01 documents. Correct.

## 5. Cross-document consistency: **PASS_WITH_ISSUES**
| Topic | Finding | Rating |
|---|---|---|
| Core facts (no token, client key, trusted `user_id`, 2 endpoints) | identical in all five | PASS |
| Session-id fallback | in the data flow and threat model (T6b); **missing** from the architecture doc §4 and from the threat-model asset table | PASS_WITH_ISSUES (C-7) |
| Not-found parity | Options A says a foreign id "addresses an empty thread … S1 … then applies", implying parity comes for free. In current code an empty thread gives **different** responses per path: redo → `SESSION_NOT_FOUND` (`main.py:455-459`); select → "Nothing is waiting for a choice right now." (`:501-502`); free text → a **new run** for the caller. The test matrix T-06/T-12 expects parity | **inconsistency C-3** |
| Host binding | Architecture row 12 separates README, comment and runtime (UNKNOWN). Threat model T1 says "README binds to 127.0.0.1", which reads as a runtime fact | **C-2** |
| Severity | Demo: low; production: blocker. Consistent with the 20 Nov AUTH-01/02 = P0 | PASS |

## 6. Security severity review: **PASS_WITH_ISSUES**
- **Demonstrated vs inferred:** correctly separated in the threat model §3 and data flow §5. T2-T5 are labelled "Inferred from code (no executable test)". PASS.
- **Labelling precision issues:**
  - **C-4:** The data flow "Create" row is labelled VERIFIED but includes an inferred effect ("appends to that thread"). The code path (same `thread_id`, new input) is VERIFIED; the resulting merged state was not executed.
  - **C-5:** T9 is labelled "VERIFIED", but what is verified is the *code path* that writes session ids to run reports and the error log. Whether the files in `log/` actually contain session ids was **not inspected** (`log/` was not read), and no leak has been observed. The architecture doc §4 correctly lists "whether session ids have leaked" as UNKNOWN. The wording should match.
  - **T6** "Likelihood High": the action (sending an arbitrary id) is trivially possible, but its impact is low. Acceptable, but the rating mixes ease with consequence. Optional C-8.
- **Boundary separation:**
  - The architecture doc keeps Firebase Auth (frontend), Firestore rules, backend authentication and checkpoints separate.
  - The threat model's trust boundaries list TB1-TB3, but **backend session ownership (authorisation)** is folded into TB3 rather than shown as its own boundary distinct from authentication.

  PASS_WITH_ISSUES (C-10).
- **0.0.0.0 vs README vs runtime:** handled correctly in the architecture doc (runtime UNKNOWN); not in threat model T1 (C-2). PASS_WITH_ISSUES.
- **Session-id logging:** never claimed as confirmed leakage. PASS, apart from the T9 label (C-5).

## 7. Missing evidence and analysis
| ID | Gap | Evidence | Affects |
|---|---|---|---|
| M-1 | **Account deletion leaves backend checkpoints.** `deleteAccount` deletes the Firestore sessions and profile and the Firebase user (`SessionContext.tsx:578-593`) but makes no backend call. Checkpoints keyed by those session ids remain (in memory until restart; in PostgreSQL indefinitely). None of the five documents covers data retention or deletion | VERIFIED code path | threat model, options (A orphans keys too), test matrix |
| M-2 | Verifier failure mode: Google certificate fetch failure or timeout must fail **closed** | not discussed | options, test matrix |
| M-3 | Token revocation and disabled accounts (`check_revoked`, the 1-hour token lifetime) | only in `docs/security`, not in WS-01 | options, test matrix |
| M-4 | Option A key length: uid (up to 128 characters; typically 28) + `:` + UUID (36) exceeds the 64-character run-report truncation (`callbacks.py:222`), so the file name loses the session suffix | VERIFIED code | Option A migration note |
| M-5 | Option B: check-then-act between the ownership check and the stream (a revoked or transferred owner mid-stream), and its relation to the RD-14 per-session lock | not discussed | Option B |
| M-6 | A + B: two sources of truth (key-embedded owner vs table). The rule for which one is authoritative on disagreement is undefined | not discussed | A + B |
| M-7 | No written report of the 21 Nov full v1.1 run; no current handoff | stated in the architecture doc §2 | context |
| M-8 | Runtime binding, `CORS_ORIGINS`, deployed rules text, and actual log contents | UNKNOWN (correctly stated) | — |

## 8. Required corrections (for owner approval; **not applied**)
| ID | Document | Correction | Severity |
|---|---|---|---|
| C-1 | SESSION_OWNERSHIP_DATA_FLOW §5 | Quote the AE-17 reason verbatim from the JSON, or mark it as a paraphrase | Minor |
| C-2 | SECURITY_THREAT_MODEL T1 | "README binds to 127.0.0.1" → "README instructs `--host 127.0.0.1`; `main.py:746` comment says `0.0.0.0`; runtime binding UNKNOWN" | Moderate |
| C-3 | AUTH_SESSION_REMEDIATION_OPTIONS (Option A) | State that not-found parity is **not** automatic: on an empty owner-keyed thread, redo, select and free text currently respond differently (`main.py:455-459`, `:501-502`, `:675-679`). Parity needs explicit handling under every option | Moderate |
| C-4 | SESSION_OWNERSHIP_DATA_FLOW §2 "Create" row | Split the label: code path VERIFIED; merged-state effect inferred | Minor |
| C-5 | SECURITY_THREAT_MODEL T9 | "VERIFIED" → "VERIFIED code path; contents of `log/` not inspected; no leak observed" | Moderate |
| C-6 | SECURITY_THREAT_MODEL T2 | Narrow `main.py:660-700` to `:663-670` and `:682-700` | Minor |
| C-7 | AUTHENTICATION_ARCHITECTURE_ASSESSMENT §4; threat model asset table | Add the non-secure-context session-id fallback | Minor |
| C-8 | SECURITY_THREAT_MODEL T6 | Optional: separate ease (high) from impact (low) | Optional |
| C-9 | SESSION_OWNERSHIP_DATA_FLOW §6 | Move the run-report and log note back under §4 (it was split there by an edit) | Cosmetic |
| C-10 | SECURITY_THREAT_MODEL §1 | Add TB4 "backend session ownership (authorisation)", distinct from TB2 authentication | Minor |
| C-11 | Options and threat model | Add M-1 (deletion and retention), M-2 (fail closed), M-3 (revocation), M-4 (key length), M-5 (check-then-act), M-6 (A+B source of truth) | Moderate |
| C-12 | AUTH_SESSION_TEST_MATRIX | Add the acceptance conditions in §8a | Moderate |

### 8a. Missing acceptance conditions in the test matrix
1. **Negative control:** with the ownership check deliberately disabled, T-06..T-10 must fail. This proves the tests detect the defect, as the B2 rules tests did.
2. **Fail closed:** the verifier or certificate source is unavailable → 401 or 503, never a pass-through (M-2).
3. **Revoked or disabled user** → 401 when `check_revoked` is in scope (M-3).
4. **Parity defined measurably:** identical status code and body for unknown and foreign ids on **each** path (new run, HOLD, select, redo, finalize). "Timing class" needs a concrete bound or should be dropped.
5. **"State unchanged" defined:** the same latest `checkpoint_id` and the same checkpoint count for the victim thread, before and after.
6. **Token never logged:** a sentinel token is absent from captured logs **and** run reports, on every case including failures.
7. **Production refusal:** `GOCARE_AUTH_MODE=off` (if adopted) is refused in production (a startup test).
8. **Deletion:** after account deletion, the backend has no reachable checkpoint for the user's sessions, or a documented retention rule (M-1).
9. **Regression baseline:** the full Agent Evaluation v1.1 keeps 0 FAIL, with gates other than HG-CROSS-SESSION unchanged (21 Nov baseline: 146 passed, 2 skipped, 148 collected), and HG-CROSS-SESSION becomes PASS.
10. **Frontend:** 401 → one forced refresh then a sign-in prompt; 404 → "plan not found"; B3 asserts the presence of the `Authorization` header without logging it.

## 9. Owner decision items
- **OD-R1:** Approve, amend or reject corrections C-1..C-12 (applied as a dated "Corrections" note or errata, without rewriting history).
- **OD-R2:** Whether M-1 (account deletion leaving checkpoints) becomes a tracked gap item.
- **OD-R3:** Whether the §8a acceptance conditions become mandatory for SEC-01 acceptance.
- **OD-R4:** Remediation option: **still UNDECIDED** (not selected by this review).
- **OD-R5:** Whether an independent review (another reviewer or a security specialist) is needed before relying on WS-01.

## 10. Final acceptance recommendation: **PASS_WITH_ISSUES**
- The five documents are fit for owner review of the authentication decision: facts verified, references accurate, demonstrated vs inferred kept apart.
- Before they serve as the reference for an SEC-01 implementation, apply corrections C-2, C-3, C-5, C-11 and C-12 (moderate) at minimum.
- No FAIL items. UNKNOWN items (runtime binding, `CORS_ORIGINS`, deployed rules, log contents) are correctly labelled and need owner-run checks to resolve.
