# GoWell MY: final documentation and portfolio closure (7 December 2026)

**Disposition: `PORTFOLIO_CLOSURE_COMPLETE_WITH_DOCUMENTED_LIMITATIONS`**

This pass changed documentation only. No implementation, data, configuration, or Git history was touched, and nothing was committed or pushed.

## A. Repository state

| Item | Value |
|---|---|
| `main` / `origin/main` / `HEAD` | `e43fd45` / `e43fd45` / `e43fd45` (the expected baseline). The checked-out branch is `uiux/final-polish-2026-12`, at the same commit. |
| CI on `e43fd45` | GitHub Actions run `47670139400` on `main`: success. This was checked read-only through the public API. |
| Working tree | 8 tracked documentation files modified (listed in B) and this report added. A later same-day structure pass (`FINAL_REPOSITORY_STRUCTURE_REPORT.md`, section 5) modified 2 more documents and deleted 5 unused frontend files, so the combined tree has 10 modified and 5 deleted tracked files. All pre-existing untracked owner paths were left untouched, including the 9 original paths, `uiux.odp` and the uncommitted UI screenshots. |
| Git operations | Read-only only (`fetch`, `status`, `diff`, `rev-parse`). No commit, push, merge, branch, or reset. |

## B. Documentation audit

The code was treated as the authority:
- **Retrieval:** `ai_service/src/agentic/tools/kb_retrieval.py` sets `DEFAULT_STRATEGY = BM25` and accepts `keyword | bm25 | dense | hybrid` through `GOWELL_KB_RETRIEVAL`. `dense` and `hybrid` fall back to BM25, and report it, because no encoder is registered. `config.kb_retrieval = "bm25"`.
- **Backend persistence:** `ai_service/src/agentic/graph/server.py`.
  - With `POSTGRES_URI` empty, the checkpointer is `MemorySaver` and the registry is `MemorySessionRegistry`.
  - With it set, they are `AsyncPostgresSaver` and `PostgresSessionRegistry`, always as a pair.
  - Outside production, an unreachable PostgreSQL falls back to memory; production refuses to start.
- **Frontend account persistence:** `frontend/contexts/SessionContext.tsx`.
  - The profile is stored in Firestore under `profile/public`.
  - Each plan gets a Firestore `sessions` record holding only its starting state; the finished plan is not written back.
- **Demo runtime:** in this week's runs, `/health` reported `session_store: memory`, `execution: scripted_replay` and `tools: mock`. The documented demo commands set `POSTGRES_URI=` (empty).

| Document | Result | Issue found | Edited |
|---|---|---|---|
| `README.md` | Corrected (limited) | The 6 December frontend row said 350. `main` now has 354 frontend tests, after the UI release added 4. Everything else checked (positioning, workflow, BM25 default, persistence, MCP boundary, data governance, tests, readiness) is accurate. | 1 table row |
| `artifacts/demo/GoWell_MY_Demo_Script.md` | Corrected | §0 disclosure 4 said "keyword lookup". Disclosure 5 said sessions are lost on restart without saying this applies only to the in-memory demo configuration. The Q&A "How is it evaluated?" said a live pass was "not yet authorised", but bounded live runs happened on 1, 4 and 5 December. The Q&A "RAG" item said "keyword lookup". | §0 items 4–5, Q&A items 3–4 |
| `docs/product/product-positioning.md` (marked "current") | Corrected | It said facility lookup is "keyword". Its knowledge-base label used the old "GoCare" name and differed from `frontend/lib/planView.ts`. | 2 lines |
| `docs/technical-overview.md` (28 Nov snapshot) | Corrected (note) | It said keyword retrieval, and that a reachable `POSTGRES_URI` makes start-up fail. Both are now outdated. | A note at the top pointing to the current behaviour; the body was kept as a snapshot. |
| `docs/architecture/architecture-overview.md` (28 Nov snapshot) | Corrected (note) | It said keyword retrieval and an in-memory-only session registry. | A note at the top; the body was kept. |
| `docs/case-studies/engineering-case-studies.md` (mid-Nov) | Corrected (note) | Its date note didn't mention the BM25 default or the PostgreSQL registry. | 1 sentence added to the existing note |
| `docs/execution/2026-12-06/uiux-final-polish/demo_recording_checklist.md` | Corrected | It said disclosure 4 is still stale. | The note at the top |
| `docs/execution/2026-12-06/uiux-final-polish/uiux_completion_report.md` | Corrected | The same stale-disclosure remark. | 1 line |
| `docs/execution/2026-12-06/uiux-final-polish/interview_uiux_evidence.md`, `uiux_audit.md` | Accurate | — | No |
| `artifacts/demo/GoWell_MY_Demo_Shot_List.md`, `GoWell_MY_Demo_Recording_Notes.md` | Accurate (dated 28 Nov records of the recording) | — | No |
| `ai_service/evaluation/final_completion_2026_12_06/release_closure/TEST_SUMMARY.txt` | Authoritative source, accurate | — | No |

## C. README decision

**README received a limited factual correction**: one row in §5. The frontend row now also states the separate 354-test run on `e43fd45`. No section was added or restructured.

## D. Demo accuracy

| Check | Status |
|---|---|
| RAG description | Accurate after correction: BM25 by default, keyword as an option, no live-approved records. Offline comparisons are not presented as real-world quality. |
| Session and persistence | Accurate after correction. The demo keeps sessions in memory, which are lost on restart. PostgreSQL persistence is tested only on a throwaway database. The account keeps the profile and a starting record per plan, not the finished plan. |
| Test figures | Accurate: 3,947 / 0 / 2 backend (PostgreSQL 18 throwaway database plus the real MCP fetch server); 354 frontend (separate run); 12 / 3 / 1 signed-out browser. Each figure is stated separately and never summed. |
| Model approval | Accurate: no model, hosted or local, is approved; `llama3.2:1b` was evaluated and not approved. |
| MCP boundaries | Accurate: opt-in, off by default, exercised with a scripted model. Model-driven tool selection is not demonstrated (README §5). |
| Data governance | Accurate: 0 `LIVE_APPROVED` records; MOH Beds is review-only and excluded from the live knowledge base; no approval status was changed. |

## E. Verification

| Check | Result |
|---|---|
| The diff is limited to documentation files | Passed: 8 `.md` files plus this report |
| Local Markdown links in the changed files | Passed: 0 broken |
| Secret and personal-data scan of added lines | Passed: 0 hits |
| Test figures against `release_closure/TEST_SUMMARY.txt` and the UI completion report | Passed |
| Tests reading the edited documents | None exist (searched `ai_service/test`, `frontend/test`, `e2e`), so no code-test re-run was needed |
| Untracked owner files preserved | Passed |
| CI on `main` `e43fd45` | Passed (run `47670139400`: backend, backend-postgres, frontend). CI does not run a production build. |
| Production build | Not performed. It isn't required for documentation. On 6 December it was put on HOLD under the 3 GB RAM gate, with a developer server active. The last successful build was on code that differs from `e43fd45` by one comment line. |
| Signed-in browser E2E, live model evaluation | Not performed (out of scope; they need owner credentials or authorisation) |

## F. Remaining limitations (evidence-backed)

- **Signed-in journey:** no signed-in browser journey has been verified (it needs a Firebase test account).
- **Models and live runs:** no model is approved for live use, and no live planning journey has completed.
- **Knowledge base and providers:**
  - 0 knowledge-base records are live-approved;
  - provider data is unverified;
  - flight search is blocked by provider access.
- **MCP:** model-driven MCP tool selection is not demonstrated.
- **Persistence:**
  - PostgreSQL persistence is tested only on a local throwaway database;
  - the session migration is a draft;
  - there is a single worker only.
- **Operations and review:** no deployment, production monitoring, clinical review or legal review.
- **Snapshot documents:** the technical overview, architecture overview and case studies remain dated snapshots under their new notes.

## G. Final disposition

**`PORTFOLIO_CLOSURE_COMPLETE_WITH_DOCUMENTED_LIMITATIONS`**

GoWell MY is an engineering portfolio project and a reproducible concept demonstration. It is not a production medical service.
