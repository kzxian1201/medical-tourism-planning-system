# Model compatibility matrix

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Official documentation (read 2026-12-02) + code inspection + historical live record; NO live call |


| Dimension | gemini-3.5-flash-lite (historical candidate) | gemini-3.8-flash (recommended alternative) | gemini-3.7-flash (configured default) |
|---|---|---|---|
| Model ID / availability | listed, Stable - **Verified (docs)**; availability to the test key: Unverified (needs an API call) | listed, Stable - **Verified (docs)**; key availability Unverified | **Unavailable** - not on the official models page |
| API compatibility | Gemini API via `langchain-google-genai==4.2.0` / `google-genai==1.59.0` (`utils/models_factory._load_gemini`); 1 Dec live calls succeeded - **Pass (historical)** | same SDK path - **Unverified** (never called) | n/a |
| Structured output | supported (docs) - Pass alone | supported (docs) | n/a |
| Tool calling | supported (docs); 18 tool calls observed live on 1 Dec - **Pass (historical)** | supported (docs) - Unverified in project | n/a |
| Structured output **combined with** tool calling (how the planners call the model: `create_agent(tools=..., response_format=ProviderStrategy(...))`) | **Unverified** - docs name the combination (Preview) for Gemini 3 series 'such as gemini-3.8-flash'; this model is not named; no valid structured plan was produced live on 1 Dec | **Documented (Preview)** - named explicitly; Unverified in project | n/a |
| Context window | 1,048,576 in / 65,536 out (docs) | not transcribed | n/a |
| Planner suitability | docs: 'optimized for ... subagent tasks and document parsing'; multi-step planner use unproven; combined capability unverified | newest Stable Flash; combined capability documented | n/a |
| Pricing (USD / 1M, paid tier) | 0.3 in / 2.5 out incl. thinking; free tier listed (docs, 2026-12-02) | 0.75 in / 3.75 out until 2026-12-31 (docs) | not listed |
| Rate limits / quotas | free-tier RPM/TPM/RPD **not stated** on the public page (AI Studio project page not read); 1 Dec saw 429s on free tier | not stated | n/a |
| Token measurement | provider `usage_metadata` per call -> harness `model_rows` (input/output tokens, `usage_reported`); cost guard reconciles reported usage | same | n/a |
| Timeout / retry | request timeout 90 s (`MODEL_REQUEST_TIMEOUT`); verifier 60 s; SDK `max_retries` = 1 attempt (`GEMINI_SDK_ATTEMPTS`); `max_retries_per_model` = 1; graph bounded retry for transient failures only | same | n/a |
| Budget enforcement | `cost_guard.py` pre-dispatch reservation (`GOWELL_MAX_COST`), `GOWELL_MODEL_CALL_CAP`, `GOWELL_PIN_MODELS=1`; harness authorisation validation | same | n/a |

**Overall: NOT PASS for either model.** For `gemini-3.5-flash-lite` the mandatory planner capability (structured output combined with
function calling in one request) is UNVERIFIED. For `gemini-3.8-flash` it is documented (Preview) but never exercised in this project.
Recommendation (not an owner decision): run the live experiment with `gemini-3.8-flash`, or first a minimal smoke of the combined
capability with the chosen model, before the full experiment. `config.py` model ids were not changed.
