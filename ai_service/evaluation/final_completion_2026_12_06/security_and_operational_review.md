# Security and operational review (2026-12-06, pass 2)

## 1. Findings

| ID | Finding | Priority | Status |
|---|---|---|---|
| P1-A | After the IC-2 city stop, a typed reply was accepted as a travel redo. Travel (and then logistics) would be planned for a trip with no treatment, and the medical step never re-ran. | P1 (core workflow) | **FIXED** (§2) |
| P1-B | OpenAI-SDK errors from the local Ollama lane were classified UNKNOWN/terminal, so transient local failures were never retried. | P1 (staged reliability) | **FIXED** (`ollama_local_llm_evaluation.md` §3) |
| E-01 | 3 of 5 manifest hashes from pass 1 did not match the committed bytes (Windows CRLF vs LF blobs). | P2 (evidence integrity) | **FIXED**: all hashes are now LF-normalised (equal to the git blob); see `run_manifest.json` |
| E-02 | Git-ignored local logs contain machine paths and the OS username. | — | acceptable: never committed (`.gitignore *.log`); verified by `git check-ignore` |
| S-04 | The model's own `provenance` (e.g. `source: "Medical Knowledge Base"`, confidence 1.0), `recovery_days_attested`, `supporting_evidence_ids` and visa notes pass through unchanged in the SSE payload when nothing matched the KB. The UI never shows them as verified (`planView.ts`), but any other API consumer would see the claims. | P2 | documented; a fix would change the API contract (owner decision) |
| S-05 | A Serper authentication failure (HTTP 403) is classified `PROVIDER_ERROR`, not an auth category. | P3 | documented |
| S-06 | The city-stop pause is labelled `planning_type: travel_arrangements` with an empty list, so the frontend opens the composer as a travel redo. The redo is now refused with a clear message (P1-A), but the label and composer behaviour stay as they are. | P2 | needs a product decision: close the composer, or route to a medical redo |
| S-07 | Ollama's OpenAI-compatible stream reports no token usage. The ledger shows UNKNOWN (correct: unknown is not zero). | P2 (observability) | documented |
| S-08 | Weather tool logs a full traceback for an expected provider 400 (out-of-window date). No secret appears in it (URL with coordinates only). | P3 | documented |
| S-09 | `/health` and the 401 bodies expose no secrets; token strings never appear in logs (0 hits in the backend log); credential values: 0 hits across 41 of today's app logs and in every new evidence file | — | verified |
| S-10 | `async_http`: stub by default, exact-host allow-list, refusal before any socket (F3/F4 in the provider probe), credential-header list `x-api-key` / `x-rapidapi-key` / `authorization` stripped on cross-origin redirects | — | verified (real and offline) |
| S-11 | MCP fetch: private addresses, hosts off the allow-list and malformed URLs are refused (real) | — | verified at MCP level; MCP is not wired |

## 2. P1-A: root cause and fix

**Root cause.**
- `ai_service/main.py::_early_stop_payload` sends any DRAFT stop without a budget stop as an empty `travel_arrangements` pause. That covers the IC-2 city stop added on 2026-12-02.
- `frontend/lib/composerRoute.ts` turns typed text at an empty travel pause into `{type: redo, target_node: travel_dept}`.
- `_budget_redo_refusal` returned None, because no plan is selected at a city stop.
- `travel_subgraph._build_travel_prompt` accepts `final_selected_medical_plan = None`: its prompt literally includes "[MEDICAL PLAN TO SUPPORT] None".

**Reachable today:** yes, with any planner model that names a clinic outside the requested city. The model's own location claim is enough (see the existing IC-2 test). It was observed 6 times with the local model in the rights-neutral pass.

**Fix** (`ai_service/main.py`, +17/−1):
- `REDO_AT_CITY_STOP` plus `_city_stop_redo_refusal()`. A `travel_dept` or `logistics_dept` redo is refused when no plan is selected and the last workflow error is `clinic_city_mismatch`.
- It is checked in `_redo` before the existing budget refusal. Nothing is written on refusal.
- A medical redo and a new request are unaffected.
- No business rule, label or API shape changed.

**Tests** (`ai_service/test/agentic/test_city_stop_redo_20261206.py`, 4):
- travel and logistics redo refused and state unchanged; the travel and logistics agents were never called
- medical redo still works
- unit rule

**Before** (HEAD `main.py`): the 2 refusal tests fail with `DID NOT RAISE`. **After:** 4/4 pass.

## 3. Environment separation (Workstream F)

| Requirement | Implementation (inspected and exercised) | Evidence |
|---|---|---|
| Explicit environments | `GOCARE_ENV` ∈ dev / staging / prod; an unknown value stops start-up | full suite |
| Staged = local LLM | staging admits `ollama`; loopback only; no cloud fallback (`test_a_local_planner_that_cannot_build_does_not_fall_back_to_the_cloud`) | today's staging passes ran with cloud keys empty and 0 cloud calls |
| Production = approved data + approved model | prod refuses evaluation profiles and demo mode; requires `GOWELL_MAX_COST` and prices; 0 `QUALIFIED_FOR_PRODUCTION` models; 0 LIVE_APPROVED records | runtime-profile tests; daily monitor |
| No accidental provider fallback | pinned models; fallback inactive until a model is VERIFIED | model rows today: `runtime_fallback None` |
| Staged data never labelled live | record-level dispositions; `STAGED_EVALUATION_ONLY` is reachable only by evaluation runners | governance tests; KB 6,667 records, 0 eligible |
| Credentials per environment | test-key isolation for hosted evaluation (`GOWELL_TEST_GOOGLE_API_KEY`, no fallback); staging needs no cloud key | existing tests |

**Gaps:**
- There is no staging deployment; all of this ran on one laptop.
- No secret manager.
- Real authentication is not separated by project, because there is no test Firebase project evidence.

## 4. Operations

- **Scheduled workflows** (`daily-monitoring.yml`, `weekly-evaluation.yml`) still exist only on `overhaul/2026-11`.
  - `main` is still `e5bc791` without them, so **they have never run on GitHub**.
  - Their logic ran locally in pass 1 (daily: HEALTHY).
- **Multi-worker:** unsafe. RunManager, the CostGuard ledger and rate-limit counters are per process.
- **Deployment:** none. No container or hosting configuration.
- **Alerting:** none (GAP-OPS-1).
- **Data deletion:** account deletion is emulator-verified. There is no backend session-delete endpoint; the registry TTL is optional.
- **Resource use:** the local model needs about 1.5–1.9 GB free RAM while loaded. Free memory fell from 5.03 to 3.09 GB during the first staging pass.

## 5. Pass 3 (2026-12-06)

### 5.1 Fixed this pass
| ID | Finding | Status |
|---|---|---|
| S-04 | model-written provenance and evidence ids stored as trusted fields | **FIXED**: quarantined to audit fields (`agent_safety_closure.md` §1) |
| S-05 / S-08 | raw provider errors, tracebacks with coordinate URLs, untyped auth failures | **FIXED** and re-checked with real calls (§3) |
| S-06 | city stop shown as a travel pause; free text after a stop or review re-planned | **FIXED** (§2, §2a) |
| MCP | untrusted page text reaching an agent | contained: fenced, labelled `untrusted_content`, instruction-like text flagged, host allowlist, IP literals refused, minimal child environment, no retries of non-idempotent actions (`mcp_agent_integration.md`) |

### 5.2 Already-pushed material (history not rewritten)
A scan of commits already on `origin` found no API keys, JWTs, private keys or e-mail addresses. It found:

| Finding | Where | Risk |
|---|---|---|
| Machine hostname (`<HOST>`) | about 60 committed junit XML files, many hash-pinned by run manifests | Low: identifies the developer machine |
| OS username in local paths | 8 files: 3 junit XML, 4 under `artifacts/assessment-20261128/`, `docs/assessment/10_GIT_CLOSURE_PREPARATION.md` | Low: personal identifier |
| One Google `gsessionid` URL parameter | `ai_service/evaluation/final_architecture_closure_2026_12/external_tools/results/live_tool_probe_2026-12-04.json` | Low–medium: a session identifier captured in a probe result; such identifiers are short-lived, but it should not be published |

**Remediation performed (security cleanup, 2026-12-06): erratum `ER-REDACT-2026-12-06`** (`security_redaction/`).
- 57 files redacted in the current tree: 51 hostname, 360 username and 4 session-identifier occurrences.
- 14 manifests re-pinned (59 entries), in the byte form each originally used. Every changed manifest verifies the same number of entries as before.
- **History not rewritten:** the original values remain readable in commits already on `origin`. Removing them from history needs a rewrite and force-push, which is an owner decision.
- **Session identifier:** issued by Google inside Serper search-result redirect links (Serper's upstream session), not tied to any owner account. Its validity was not tested and it was not used, so it is treated as **potentially exposed**. No owner-side revocation is available.

Pass-3 evidence was redacted before commit (`<HOME>`, `<HOST>`, `<USER>`).

### 5.3 Local commits
The two unpushed local commits (`d7dbb78`, `35d6c60`) and this pass's files contain no credentials (scanned).
