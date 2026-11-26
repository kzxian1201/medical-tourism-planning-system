# Known gaps and risks

2026-11-22, Wave 0. Findings AF-01 to AF-28 remain open; see `../authentication-architecture/AUTH_THREAT_MODEL_AND_ROOT_CAUSE.md`. This register adds programme risks and new findings. Contradictions CT-nn: `MASTER_EXECUTION_PLAN.md` section 3.

## 1. New findings in Wave 0

| ID | Finding | Label | Severity | Handling |
|---|---|---|---|---|
| NF-01 | `langgraph.json` and `get_studio_graph()` (`graph/server.py:124-130`) expose the graph through LangGraph Studio without authentication. It is a separate process with its own memory saver, so it does not share API checkpoints; the file also names `.env` as its environment | VERIFIED configuration; runtime not observed | High if ever reachable; Low on one local machine | Owner choice at Wave 2: developer-only and documented, or removed. Until then, do not expose it |
| NF-02 | `FIREBASE_AUTH_EMULATOR_HOST` makes the approved SDK accept unsigned tokens | SDK source, not run | Critical if unhandled | Refuse at startup and on each verification; NC-10 |
| NF-03 | `.env` is loaded into the process by `agentic/env.py:31`, so it could set the emulator variable, `GOOGLE_APPLICATION_CREDENTIALS` or `FIREBASE_CONFIG`. Contents UNKNOWN | VERIFIED mechanism | High | Settings checks run after `.env` is loaded; explicit SDK options; no ADC in K1 |
| NF-04 | Default credentials may probe local or metadata sources when the SDK client is built | Source / INFERRED | Medium | Explicit credential object |
| NF-05 | `.langgraph_api/store.pckl` and `store.vectors.pckl` exist (ignored by Git, April). Contents not inspected | VERIFIED presence | Unknown | Include in retention decision (AUTH-OD-13) |
| NF-06 | Twelve documents were in no 21 Nov backup | VERIFIED | Low | New backup |

## 2. Programme risks

| ID | Risk | Likelihood | Impact | Mitigation | Owner of decision |
|---|---|---|---|---|---|
| R-01 | Firebase Admin dependencies conflict with pinned packages | Unknown | Blocks Wave 1 | Resolver in a scratch environment; stop on conflict | Owner |
| R-02 | The SDK release is about ten days old | Medium | Defects or supply-chain exposure | Owner may choose an earlier release; hashes recorded | Owner |
| R-03 | Verification-only pattern (K1) is undocumented | Medium | Breaks on upgrade | Pin; tests; K2 alternative | Owner |
| R-04 | gRPC and storage packages increase memory and start-up cost | Unknown | RAM gate | Measure in the scratch environment | - |
| R-05 | Wave 1 finished, Wave 2 delayed: an impression of protection | Medium | False claims | Not wired, not deployed, stated in every record | - |
| R-06 | The cutover touches many existing tests | High | Lost coverage or weakened assertions | Test registry limited to legacy tests; security tests use real components; hash report | Owner (CT-10) |
| R-07 | The test provider reaches the application | Low | Bypass | Test tree only; import test; production negative tests | - |
| R-08 | `POST /sessions` makes plan start depend on the backend | Certain | Demo behaviour change | Clear error; B3 update | Approved by AUTH-OD-05 |
| R-09 | Memory registry loses sessions on restart | Certain | 404 after restart | Documented; paired with MemorySaver | AUTH-OD-06 |
| R-10 | Lock leak before the generator starts | Medium | Session stuck | Releasing response type; AT-51; V-4 | AUTH-OD-11 |
| R-11 | Deletion races | Medium | Resurrected data | Lock, cancel, re-check | AUTH-OD-12 |
| R-12 | Strict environment values stop an existing launch | Unknown | Demo fails to start | Owner confirms values first | AUTH-OD-20 |
| R-13 | Free RAM close to the 3 GB gate | High | Tests blocked | Targeted tests; no overlap | - |
| R-14 | Schedule: 30 November demo | High | Partial programme | Waves 1-3 give the core protection; later Waves stay honest gaps | Owner |
| R-15 | Same author for design, code and tests | Certain | Missed defects | AUTH-OD-18 | Owner |
| R-16 | Prompt changes alter model behaviour | Low to Medium | Quality | Prompt tests; no live evaluation exists | AUTH-OD-19 |
| R-17 | B3 blocks unlisted hosts; token refresh uses one | Medium | E2E failure | Check the allow-list (V-12) | - |
| R-18 | 10 unpushed commits and a large uncommitted tree | Certain | Loss | Backup; no commit without approval | Owner |

## 3. Dependency and credential blockers

| Item | State |
|---|---|
| `firebase-admin` installation | BLOCKED: needs authorization |
| Resolver run (network to PyPI) | BLOCKED: needs authorization |
| Credential strategy K1 or K2 | Owner decision |
| Firebase project id value | Supplied by the owner at launch; tests use a synthetic id; `.env` not opened |
| Real Firebase verification | Not planned; separate approval |
| Disposable PostgreSQL | Not available; deferred items only |
| Independent reviewer | None |

## 4. Open verification items
V-1 to V-12 remain open. V-8 (SDK claim checks) is **partly answered from source** (plan section 6) and must be repeated on the installed version. V-11 (how the project id reaches each launch) is open. New: V-13 resolver result; V-14 K1 pattern works offline; V-15 memory cost.

## 5. Residual limits accepted only if the owner approves
Token window without revocation; one process; memory sessions; unverified profile content; no rate limits; legacy threads left in place; provider and backup retention.

---

# Wave 0.1 addendum (appended 2026-11-22)

## Corrections
- **NF-01** was already recorded on 12-14 November (S6-B1 F6; W2 v2 and v3). Details: plan addendum B. Severity unchanged. Exposure: **UNKNOWN**, with no evidence of any.
- **NF-05:** the two files are 6 bytes each, an empty serialised value.
- **R-10:** a simpler option exists (plan addendum C.4). NOT_TESTED.

## New

| ID | Item | Label | Handling |
|---|---|---|---|
| NF-07 | Studio packages are installed in the **global** Python, so `langgraph dev` can be started from this repository without the venv | VERIFIED | S-a or S-b |
| NF-08 | SDK default HTTP timeout is 120 seconds | Source | Short `httpTimeout` |
| NF-09 | A malformed `iat`/`exp` raises `TypeError` past the SDK | VERIFIED in `google-auth`; SDK `except` list from source | Wrapper catch-all; AT-05 |
| NF-10 | `google-auth` 2.62.0 may inspect client-certificate settings before a request (`_configure_mtls_if_needed`) | VERIFIED call; behaviour not read | Check in Wave 1 that it reads no secret in K1 |
| NF-11 | `ai_service/test/conftest.py` imports `graph.server` at `pytest_configure`, which creates a log file and loads `.env` for **every** run under `ai_service/test` | VERIFIED | Isolated runs use `--noconftest` (test register) |
| NF-12 | Two third-party pytest plugins load automatically (`langsmith_plugin`, `anyio`) | VERIFIED | Plugin autoload off in isolated runs |
| NF-13 | Restoring the backup gives correct content, but **107 of 261 tracked files (all unmodified) come back with different line endings** under the machine's `autocrlf=true`; a checkout with LF leaves 75 different | VERIFIED | Content is identical ignoring line endings. `requirements.txt` is one of them. Byte-exact copies of those files are in no tested restore path |
| NF-14 | The backup does not contain the knowledge base, `.env` or `log/`, so a restored tree is not runnable by itself | VERIFIED | By design; KB is in `gowellmy-preserve-20261121` |

## Updated risks

| ID | Change |
|---|---|
| R-01 | Still UNKNOWN. `google-cloud-firestore` and `google-cloud-storage` are unconditional requirements even though the files read do not import them |
| R-02 | Unchanged |
| R-03 | K1 is supported by the code's type checks but not by the official guide |
| R-07 | Reduced by location: the provider stays in the test tree and the application has no switch |
| R-13 | Free RAM was 3.021 GB at 12:11 |
| R-19 (new) | Byte differences after a restore could affect checks that hash tracked files. Which checks would be affected: UNKNOWN |

## Verification items
V-8 **answered from v7.8.0 source** for the claim checks; to be repeated on the installed files. V-13, V-14 and V-15 open. New: V-16 `resolved_session` body sharing; V-17 `yield` lock release on disconnect; V-18 mTLS inspection.
