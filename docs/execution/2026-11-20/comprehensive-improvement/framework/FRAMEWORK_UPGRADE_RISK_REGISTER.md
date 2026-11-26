# Framework upgrade risk register (no upgrade performed)

Installed versions verified 20 Nov; "latest" from the 19 Nov PyPI check (not re-checked today).

| Package | Installed | Latest seen | Known issue | Upgrade risk | Recommendation |
|---|---|---|---|---|---|
| langgraph | 1.2.10 | 1.2.23 | medium advisory GHSA-3fx2-cqw9-xr3c, fixed in 1.2.14 (19 Nov research; not re-verified today) | patch-level; checkpoint/serializer and interrupt behaviour must be regression-tested | P2: upgrade to ≥ 1.2.14 in a scratch clone, run full offline + PG suites; owner approval |
| langgraph-checkpoint-postgres | 3.0.4 | 3.2.1 | — | schema/migration changes to checkpoint tables possible | together with langgraph; test on throwaway PG only |
| langchain | 1.3.14 | 1.5.2 | — | middleware and `create_agent` behaviour | P3 |
| langchain-core | 1.5.3 | 1.8.3 | — | streaming event shapes, structured output | P3 |
| langsmith | 0.6.6 | 0.15.0 | — | transitive only | follows langchain-core |
| next | 15.5.29 | (15.5.x line) | — | done 20 Nov | — |
| sharp (via next) | 0.34.4 | ≥ 0.35.5 per advisories | 3 high advisories | see `security/DEPENDENCY_SECURITY_ASSESSMENT.md` | owner decision |

Deprecations to handle at upgrade time: `config_schema` → `context_schema` (`graph.py:395`); static interrupts
(not deprecated, not recommended for HITL); streaming v2 → v3 optional.
