# Release closure: `overhaul/2026-11` → `main` (2026-12-06)

**Scope:** release consolidation only. No new features. The final commit SHA and the GitHub CI result are recorded after the push in `CI_RESULT.md`, next to this file. A commit cannot contain its own SHA, and the CI result doesn't exist until the push.

## 1. Integration

| Item | Value |
|---|---|
| Source branch | `overhaul/2026-11` |
| Target branch | `main` |
| Base | `main` = `origin/main` = merge base `e5bc791` (no remote divergence; 0 commits on `main` that the source lacks) |
| Method | fast-forward of `main` to the source head (`git merge --ff-only`): every existing commit is kept unchanged, there is no merge commit, and nothing is rewritten or force-pushed |
| Commits integrated | `feab369`, `226f795`, `ef29727`, `b3f8989` (already on `origin/overhaul/2026-11`; CI green on `b3f8989`), then `d7dbb78`, `35d6c60`, `e9ce879`, `9f9e9a2` and the release commit that adds this file |
| Excluded | the local `.env` (git-ignored, never staged) and the 9 owner-untracked paths |

## 2. Tests (each row a separate run; do not add them together)

| Run | Environment | Result | Fresh or historical |
|---|---|---|---|
| Focused: flight tool, tools config, external contract, evidence line endings | offline; after the `.env` cleanup | 45 passed | fresh |
| Backend full suite (`ai_service/test`) | Windows, Python 3.11; disposable PostgreSQL 18 (deleted afterwards); official `mcp-server-fetch` in a separate local environment; no hosted model | **3947 passed, 0 failed, 2 skipped** (06:39:47–06:43:56Z). Skips: hosted-model test not authorised; local-model test needs its own flags | fresh |
| Frontend unit tests; `tsc --strict`; ESLint; `gen_frontend_types --check` | Node 22, offline | **350/350**; exit 0; clean; exit 0 (06:44Z) | fresh, after the final backend change |
| Signed-out browser E2E | local demo backend + Next.js dev server; no Firebase account | **12 passed**, 3 skipped (need `GOWELL_E2E_*`), 1 deselected (wrong-password test against a live sign-in service); HTTP 401 without a valid token on both protected routes | fresh |
| Backend after the redaction | without PostgreSQL or MCP | 3921 passed, 0 failed, 28 skipped | historical (earlier the same day) |
| Ollama `llama3.2:1b`, 2 lanes | local CPU | 5/1/6 each (PASS/FAIL/UNCERTAIN); `EVALUATED_NOT_APPROVED` | historical (pass 3); not rerun: no release check depends on it |
| Real external tools and MCP | Serper, ExchangeRate-API, Open-Meteo, example.com | PASS; error paths typed | historical (passes 2 and 3), except the MCP rows inside the fresh backend run |

Not run: hosted LLM lanes (not authorised); signed-in and cross-user E2E (no credentials, no second identity); production-facing tests.

Raw output: `TEST_SUMMARY.txt`. The logs themselves are git-ignored.

## 3. README synchronisation (facts only; structure and positioning kept)
- **Status line:** dated 6 December; wording aligned to "production-oriented agentic AI engineering project and reproducible concept demo"; "no model (hosted or local) is approved".
- **§2–§3:**
  - model source claims kept for audit only;
  - city stop;
  - free text held at ended-run pauses;
  - MCP fetch tool (opt-in) and its controls;
  - typed provider errors;
  - technology-stack row for external tools.
- **§4:**
  - MOH Beds shown as `PARTIALLY_VERIFIED — REVIEW_ONLY — EXCLUDED_FROM_LIVE_KB` (public-sector only; zero values unclear; terms page 404);
  - 6 December real-tool probes, with billing marked unverified;
  - the flight blocker stated precisely;
  - the MCP untrusted-content boundary.
- **§5:** new "Latest runs (6 December)" table. The 5 December table is kept as "Previous offline runs". The redaction erratum is mentioned. A row records that model-driven tool selection is not demonstrated.
- **§6:** local model evaluated, not approved; real tools and MCP called only outside a full journey.
- **§7:** `EXTERNAL_TOOLS_ALLOW` and `GOWELL_MCP_FETCH_PYTHON` documented.
- **§8:** documentation table points to the 6 December report.

**Correction found during the release audit:** the pass-3 evidence said the MCP tool needed the allowlist to be *registered*. In the code, registration needs only `EXTERNAL_TOOLS=live` and `GOWELL_MCP_FETCH_PYTHON`. The allowlist then limits hosts, and an empty one refuses every host. Fixed in the README, `mcp_agent_integration.md`, `FINAL_COMPLETION_REPORT.md` §13.1 and the gap register (G-20).

## 4. Local environment cleanup (values never displayed)
- **Target file:** the repository-root `.env`. It is git-ignored (`.gitignore` line 126), untracked and never in any commit.
- **Removed:** exactly two assignments, `SKYSCANNER_API_KEY` and `SKYSCANNER_COOKIE`; both were present before. An independent line diff against the pre-cleanup copy shows only those 2 deletions, with the other 27 lines unchanged. The temporary copy was deleted.
- **Code impact:** none needed. The cookie setting defaults to empty, and `search_flights_tool` attaches the cookie only when it is set, so the credential path is now inert. No code ever read `SKYSCANNER_API_KEY`. The flight tool's tests pass, and no flight call was made.

## 5. Security review
- **Commits being released:** no secret patterns and no `.env` values in their added lines. No owner-untracked paths, no dependency files, no AI trailer.
- **Redaction erratum `ER-REDACT-2026-12-06`** (`../security_redaction/`): 59/59 re-pins verified. The current tree has 0 occurrences of the reviewed hostname, username and session-identifier patterns. History is preserved; the originals remain in earlier commits.

## 6. External services during this release task
| Provider | Calls | Purpose | Estimated cost | Actual billed |
|---|---|---|---|---|
| example.com via the official MCP fetch server | 2 tool calls (plus the server's robots.txt read) inside the fresh backend run | REAL_MCP regression tests | USD 0 | not applicable |
| Any paid provider, RapidAPI Flights, hosted LLM | 0 | — | — | — |

Cumulative estimated spend, all passes: **≤ USD 0.01** of the USD 10 ceiling. **Actual billing has not been verified** (no provider dashboard or invoice was accessed).

## 7. Remaining limitations
- no production-approved model;
- 0 `LIVE_APPROVED` knowledge-base records;
- no signed-in E2E and no two-identity cross-user test;
- flight search blocked;
- MCP model-driven tool selection not demonstrated;
- persistence tested only on a disposable database;
- the session migration is still a draft;
- single-worker runtime;
- no deployment, monitoring or alerting;
- pushed history still contains the redacted identifiers.

## 8. Production boundary
No production deployment, no production database creation or migration, no Firebase change, no hosted LLM call, no force push, and no history rewrite.
