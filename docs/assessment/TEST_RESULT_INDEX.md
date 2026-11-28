# Consolidated Test Result Index (run of record 2026-11-28)

Every row is a separate suite, mode or version. **Do not add the rows together.**

| Suite | Mode | Result | Evidence file | Report |
|---|---|---|---|---|
| Backend agentic (CI) | Offline unit / graph / API (ASGI) | 2903 passed · 0 failed · 16 skipped (15 need a Postgres DB, 1 needs a live model) | `artifacts/assessment-20261128/logs/be_agentic.txt` | `02` |
| Frontend unit | Offline (`node --test`) | 340 / 340 | `logs/fe_unit.txt` | `02` |
| TypeScript, `tsconfig` | Static | 0 errors | `logs/tsc_ts.txt` | `02` |
| TypeScript, `jsconfig` (CI variant) | Static | 7 errors (pre-existing, `LiquidGlassModal.tsx`) | `logs/tsc_js.txt` | `02` |
| Contract schema / generated types | Static | Current / match | `logs/schema_check.txt` | `02` |
| Lint | Static | 0 warnings, 0 errors | `logs/lint.txt` | `02` |
| Production build | Build | OK (10 routes) | `logs/build.txt` | `02` |
| Local real HTTP (backend + frontend) | Real HTTP, signed out, demo mode | H1–H9 PASS | `03` §2; `artifacts/demo/recording-20261128/output/recording_log.json` | `03` |
| Responsive (390 / 820 px) | Real browser, signed out | 0 px overflow on 6 routes; the skip link is the first Tab stop | `artifacts/assessment-20261128/screens/responsive_check_2026-11-28.json` | `08` |
| Demo replay capture | Offline, real FastAPI app, scripted models | 3 / 3; 6 scenarios, 15 steps | `artifacts/demo/replay-20261128/capture/` | `07`, demo notes |
| Agent DRY L01–L10 | Offline, scripted | 10 / 10 runs; checks 18 PASS · 0 FAIL · 2 LIVE_ONLY | `artifacts/assessment-20261128/eval/agent_dry/` | `04` |
| Agent eval v2.0.1 | Offline L1 / L2 | No hard-gate failure (untested gates exist); 0 rows changed vs 23 Nov | `eval/agent_eval_v2_0_1_2026-11-28_offline.json` | `04` |
| RAG method v2 | Offline, **synthetic** | NO WINNER (table in `05A`) | `eval/rag_method_v2_2026-11-28_synthetic.json` | `05A` |
| RAG metrics v1.2 | Offline, Active KB, retrieval only | R@3 1.000, P@3 0.421, abstention 10/10 (38-case developer set) | `eval/rag_v1_2_2026-11-28_active-db.json` | `05B` |
| Firestore rules (emulator) | — | NOT TESTED | — | `02` |
| B3 browser E2E | — | BLOCKED (real Firebase) | — | `03` |
| Live model evaluation | — | NOT AUTHORISED | — | `04` |
| Formal RAG E1 / E2 | — | BLOCKED | — | `05A`, `05B` |
| Postgres persistence | — | BLOCKED (15 skipped) | — | `06` |

**Addendum (2026-11-28, after publication; the rows above are unchanged).**
- **CI.** GitHub Actions run `46143506716` passed both jobs on `02c6f3e`.
- **TypeScript.** The `jsconfig` row is superseded: CI now runs `tsc --noEmit -p tsconfig.json --strict`, with 0 errors.
- **Backend projection.** A local, Linux-equivalent CI projection of `02c6f3e` gives 2,908 passed, 0 failed, 25 skipped. That includes the 3 Active Knowledge Base tests, which are skipped, not passed. See `02` §8.
