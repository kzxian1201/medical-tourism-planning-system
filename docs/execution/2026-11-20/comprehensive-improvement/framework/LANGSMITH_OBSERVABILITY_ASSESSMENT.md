# LangSmith observability assessment

| Level | Status | Evidence |
|---|---|---|
| SDK installed | **yes**, langsmith 0.6.6, pulled in as a dependency of langchain-core | `importlib.metadata.requires("langchain-core")` |
| SDK imported by project code | **yes, one dormant place**: `evaluators/plan_evaluator.py:6` (`from langsmith import Client`; `Client()` at `:50`); `PlanEvaluator` has no caller (only named in a docstring, `verification_agent.py:20`) | grep |
| Tracing configured | **forced off by default**: `env.py:34-37` sets `LANGCHAIN_TRACING_V2=false` and `LANGSMITH_TRACING=false` unless `GOCARE_TRACING` is truthy | source |
| Tracing enabled now | not determinable without reading `.env` (not read, by policy); process shell had 0 `LANGSMITH_*`/`LANGCHAIN_TRACING*` variables | `env` |
| Traces generated | no evidence of any | no LangSmith client calls in server path |

## Privacy and data exposure
- If `GOCARE_TRACING` were enabled, every prompt (including profile and medical context) would be sent to a
  third party; the code comment at `env.py:32-33` already states this.
- `PlanEvaluator.evaluate_run` would publish plan data as LangSmith feedback **independently of the tracing
  flag** if anyone called it (dormant path; recommend a guard or removal; production change → approval).
- Official masking options exist (https://docs.langchain.com/langsmith/mask-inputs-outputs,
  https://docs.langchain.com/langsmith/redact-secrets); they reduce, not remove, exposure.

Recommendation: keep LangSmith **off** (D-07). Local `RunReportHandler` covers per-node timing, calls and tokens.
If adopted later: synthetic data only, masking on, owner approval, separate project key.
