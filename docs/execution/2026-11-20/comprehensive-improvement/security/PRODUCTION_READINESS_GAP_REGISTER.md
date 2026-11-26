# Production readiness gap register (GoWell MY is **not** production-ready)

| ID | Gap | Severity | Evidence | Remediation | Dependencies | Acceptance | Authorization |
|---|---|---|---|---|---|---|---|
| PR-1 | No backend authentication | Critical | AUTH-01 | SEC-01 A-1 | Firebase Admin | 401 without token | owner |
| PR-2 | Session ownership | Critical | AUTH-02 | owner-keyed threads | PR-1 | AE-17 PASS | owner |
| PR-3 | Concurrency | High | SESSION_CONCURRENCY_DESIGN | per-thread lock + idempotency | — | concurrency tests | owner |
| PR-4 | Plan persistence | High | FE-01 / IR-4 | persist final proposal | — | reload restores | owner |
| PR-5 | DATA-02 not active (active KB evidence labels non-conformant) | High (data integrity) | DATA02_READINESS G4-G7 | apply proposals, full suite, activate | owner | gates met | owner |
| PR-6 | Retry ledger (Wave-0 1C) not deployed; F1-F10 open | Medium | `WAVE0_1C_STATIC_REVIEW.md` | revise SQL (F1-F5), retention (F9) | SEC-01 for keying (F8) | review passes | owner |
| PR-7 | Logs contain user medical queries | Medium | AUTH-06 | redaction | — | log scan clean | owner |
| PR-8 | No rate limiting | Medium | AUTH-04 | limiter | PR-1 | 429 test | owner |
| PR-9 | No live-model evaluation or performance data | Medium | `performance/AGENT_PERFORMANCE_BASELINE.md` | E-1 | credentials, cost | measured report | owner |
| PR-10 | sharp advisories | Low-Medium | DEPENDENCY_SECURITY_ASSESSMENT | unoptimized or upgrade | — | `npm audit` clean or accepted | owner |
| PR-11 | Accessibility gaps | Medium | ACCESSIBILITY_GAP_REGISTER | U-1..U-6 | — | axe clean | owner |
| PR-12 | Dormant LangSmith feedback path | Low | `plan_evaluator.py:50` | guard behind the tracing flag or remove | — | no client created when tracing off | owner |
| PR-13 | Static interrupts (not recommended for HITL) | Low (now) | LANGGRAPH_COMPATIBILITY_ASSESSMENT | R8 after demo | regression suites | R3/P0-1 green after migration | owner |
