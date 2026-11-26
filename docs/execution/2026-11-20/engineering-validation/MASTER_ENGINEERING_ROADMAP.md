# Master engineering roadmap (from the 20 Nov verification and research)

Priorities: P0 correctness/security/evidence integrity · P1 needed for 30 Nov · P2 after P0/P1 · P3 future.
Effort S/M/L is relative. "Approval" = owner decision needed before work.

| WS | Status | Verified evidence | Gaps | Priority | Effort | Portfolio value | Approval | Next action |
|---|---|---|---|---|---|---|---|---|
| WS-1 Official docs | Done (research) | `OFFICIAL_FRAMEWORK_DOCUMENTATION_RESEARCH.md` | API reference not read; LangGraph upgrade impact (v3 streaming, `context_schema`) unassessed | P2 | S | Medium: shows framework-current reasoning (static vs dynamic interrupts) | none for research; upgrade needs approval | Assess langgraph ≥ 1.2.14 (advisory) in a scratch clone |
| WS-2 Agent evaluation | Designed | 19 AE cases, 14 executable via existing suites | scripted AE-runner; AE-16/17 untestable until CONC-01/SEC-01; no live data | P1 | S-M | High: end-to-end evaluation story distinct from RAG | live runs need credentials + cost approval | Build the offline scripted AE-runner (evaluation code only) |
| WS-3 Harness engineering | Assessed | D1/D2 tables | duplicate-request control; identity; R8 dynamic interrupts | P0 (CONC-01, AUTH) / P2 (R8) | M / L | High (interview) | production code: approval | Per-session lock + test; SEC-01 decision |
| WS-4 RAG evaluation | Audited | G1-G9 | metric labels (G1-G3); v2 dataset; answer metrics | **P0 (G1 evidence integrity)** then P1 | S | High if corrected; harmful if quoted as is | docs/runner v1.1: none beyond doc sync | v1.1 runner + corrected figures in reports |
| WS-5 UI/UX | Audited | 14-area audit | accessibility, persistence (FE-01), progress, disabled buttons | P1 (a11y, buttons) | S | Medium-High (demo quality) | frontend changes: approval | Approve the 3 small fixes |
| WS-6 Portfolio presentation | Partly ready | execution reports, benchmarks with hashes | corrected metrics; stale README/doc figures | P1 | S | High | doc sync batch | Correct G1 wording, add harness caveats, then assemble demo narrative |

## Decision boundaries kept
Sharp remediation: owner decision (recommended `images.unoptimized: true`; low assessed exposure). GAP-KB-1 /
E-2 main-repo integration: owner decision. DATA-02: GATED. Wave-0 1C: static review only. Backend auth:
production-readiness gap, no implementation. LangSmith, Deep Agents, UI/UX skills: research only. Live LLM
evaluation and paid calls: not authorised.

## Sequence
- **Can proceed now (evaluation/doc code only):** 1) RAG v1.1 metric correction (new results, v1 kept);
  2) harness-report caveats; 3) scripted AE-runner over existing scripted agents.
- **Blocked by owner decision:** sharp; GAP-KB-1 + E-2 v2 → DATA-02; 1C revision → 1D; per-session lock;
  UI fixes; SEC-01.
- **Needs credentials/external services:** E-1 live smoke; any LangSmith use; live agent evaluation.
- **Needs more evidence first:** performance/cost optimisation (no live measurements).
- **Beyond 30 Nov:** R8 `interrupt()` migration, Deep Agents, LangSmith integration, retrieval upgrades.
