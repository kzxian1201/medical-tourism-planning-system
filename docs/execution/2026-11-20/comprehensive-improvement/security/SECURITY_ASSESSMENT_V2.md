# Security assessment v2 (read-only; supersedes nothing, consolidates 20 Nov findings with re-verification)

| Area | Status | Detail |
|---|---|---|
| Authentication / identity | NOT IMPLEMENTED | `AUTHENTICATION_AND_SESSION_OWNERSHIP_GAP.md` AUTH-01..03 |
| Session ownership / cross-session isolation / checkpoint access | NOT IMPLEMENTED | AUTH-02; agent eval AE-17 BLOCKED, HG-CROSS-SESSION UNTESTED |
| Concurrent requests | NOT IMPLEMENTED (sequential duplicates TESTED) | `SESSION_CONCURRENCY_DESIGN.md` |
| Replay | partly mitigated by R3 | AUTH-05 |
| Rate limiting | NOT IMPLEMENTED | AUTH-04 |
| Tool permissions | IMPLEMENTED, TESTED | AE-06 PASS; no write/booking tools |
| HITL and finalization guards | IMPLEMENTED, TESTED | AE-13/15/19 PASS (scripted agents) |
| Sensitive logging | gap | AUTH-06 |
| Third-party data egress | tracing forced off by default; dormant LangSmith feedback path | `framework/LANGSMITH_OBSERVABILITY_ASSESSMENT.md` |
| Network exposure (current) | backend on 127.0.0.1:8000 only; CORS localhost origins | `netstat`; `main.py:88-92` |
| Dependencies | sharp (low exposure), langgraph advisory | `DEPENDENCY_SECURITY_ASSESSMENT.md` |
| Data integrity: DATA-02 | GATED | `DATA02_READINESS_ASSESSMENT.md` |
| GAP-KB-1 / E-2 | accepted guarantee intact in the repo: neither proposal applied (`git apply --check` of both patches succeeds, so they are not yet in the tree; no `_SEED_RANGE_UNITS` in `calculate_budget_tool.py`) | `DATA02_READINESS_ASSESSMENT.md` |
| Wave-0 1C | static review only; F1-F10 stand | `WAVE0_1C_STATIC_REVIEW.md` |
| SEC-01 | PLAN; not implemented | — |
| Firebase rules / config | not modified, not re-reviewed today | `firestore.rules:21-24` (earlier review) |

Overall: suitable for a **localhost concept demo with synthetic data**; not suitable for exposure to untrusted
networks or real patient data until PR-1..PR-3 are closed.
