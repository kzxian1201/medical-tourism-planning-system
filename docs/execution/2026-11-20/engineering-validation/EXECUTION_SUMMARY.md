# Execution summary: engineering validation and research (2026-11-20)

**Completed:** read-only verification of the 20 Nov deliverables; official documentation research (LangChain,
LangGraph, LangSmith, Deep Agents, via `docs.langchain.com` `.md` pages); agent evaluation framework design;
harness assessment; performance/cost framework; UI/UX skill research and product audit; RAG evaluation audit;
roadmap. Eight new documents in this folder plus this summary.

**Verified:** git scope (61 modified, 151 untracked, 0 staged; nothing changed after the last full run);
backups (exec 31 entries, 0 mismatches; 18 Nov OK); Next.js 15.5.29 in node_modules and lockfile; KB hashes
distinct and unchanged; DATA-02 gated; proposals only outside the repo; backend auth gaps; 1C SQL unchanged.

**Corrections found (evidence integrity):**
1. RAG "precision@3 0.987" is result-set precision; strict P@3 = 0.41, R-precision = 1.00 (G1).
2. RAG denominators: 26 cases / 27 returned records / 7 cases; recall@1 capped for multi-relevant cases.
3. Harness: D's zero violations hold by construction; oracle routes by ground-truth category; B's 0 under
   repeat/never-stop is partly an artefact; unsafe tools exist only in the harness.

**Uncertain / not verified:** sharp exploitability (assessed low exposure, not tested); runtime model
fallback iteration; LangGraph upgrade impact; `webapp-testing` skill contents; responsive behaviour.

**Not executed:** test suites (no changes since the last run; 1.4 GB free), PostgreSQL suites, browser E2E,
live models, any install, any source/config/data change.

**Critical risks:** backend authentication/ownership (P0); no duplicate-request control (P1); sharp
advisories behind `/_next/image` (low exposure); RAG figures quoted without corrected definitions (P0 for
portfolio integrity); static interrupts used for HITL against official guidance (P2, mitigated by R3).

**Owner decisions required:** sharp (recommend `images.unoptimized: true`); apply GAP-KB-1 amendment + E-2 v2,
then DATA-02 activation; 1C revision; SEC-01 implementation; per-session lock; UI fixes (a11y, disabled
buttons, progress); live-model evaluation (E-1); doc-sync batch to correct the 20 Nov RAG figures.

**Recommended next actions:** (1) RAG v1.1 metric correction; (2) caveats in the harness report; (3) sharp
decision; (4) scripted AE-runner; (5) GAP-KB-1 + E-2 v2 → DATA-02 decision.

Quality gate: no source, dependency, database, Firebase, SQL, migration or skill change; no paid or LangSmith
calls; no real patient data; no earlier report overwritten (new subfolder only).
