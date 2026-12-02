# Failed and skipped test register (2026-12-01)

## Failures in the final runs

None:
- Backend full: 0 (3,043 at phase 6; 3,048 at the evidence closure).
- Frontend unit, tsc, lint and build: 0.
- Browser E2E: 0.

## Transient failures during development

These were fixed before the final runs; they are recorded here, not hidden.

1. `test_SYS05_retrieval_failure_and_no_match` failed after the first category-normalisation edit. An empty knowledge base reported "Unknown category" instead of "no match". **Fix:** an empty knowledge base keeps the requested category, so it reports no match.
2. The new test `test_tool_limit_failure_has_a_specific_message_and_is_not_retried` read a non-existent attribute (`WorkflowContext.error`). **Fix:** the test reads `errors[-1]`. It was a test error, not a product error.
3. The first evaluation run raised a KeyError, because the historical file stores answerable queries only. **Fix:** parity is compared on the stored queries (288 comparisons).
4. The first E2E backend start failed with `GOCARE_FIREBASE_PROJECT_ID is required`. **Fix:** it was restarted with the public project id, as in the previous cycle.

5. Evidence closure: `test_schema_and_description_list_the_same_categories` first asserted that the word "metadata" was absent from the whole tool description, but the docstring prose says "provenance metadata". **Fix:** the assertion now checks the single category list. It was a test error, not a product error.

6. RAG cycle: `test_rt01_…` first failed because the test's scripted plan used a wrong `estimated_cost` shape. The **real** structured-output parser rejected it ("Failed to parse data to MedicalPlanningOutput"), and the workflow reported an internal error with no plan invented, which is the correct product behaviour. **Fix:** the fixture now uses the actual `MoneyRange` shape. It was a test-fixture error.
7. RAG cycle: the first benchmark run (`rag-rigorous-20261201T150648Z.json`) recorded `chunking: null`, because it read the wrong file. It was re-run with the builder's `CHUNK_CONFIG`; the metrics are identical. The first file is kept as superseded.

Backend skips are unchanged in the RAG cycle: 16 (15 Postgres opt-in, 1 live run not authorised). Full run: 3,064 passed, 0 failed.

## Skips

| Suite | Count | Exact reason |
|---|---|---|
| Backend | 15 | `set GOCARE_TEST_POSTGRES_URI to a throwaway database` |
| Backend | 1 | `REAL GEMINI API CALLS NOT AUTHORISED (needs GOWELL_LIVE_EVAL=1 and a valid owner authorisation file)` |
| Browser B3 | 4 | `set GOWELL_E2E_EMAIL and GOWELL_E2E_PASSWORD (synthetic demo account)`: `test_wrong_password_is_rejected_and_stays_on_login`, `test_signed_in_user_reaches_the_profile_and_plan_pages`, `test_synthetic_hotel_selection_resumes_the_session_on_the_real_backend`, `test_an_unreachable_backend_shows_a_connection_error` |

## Not run

- Python lint and type-check: no tool is configured or installed.
- Live LLM evaluation: not authorised.
- Reranking: none exists.
- Browser stages 2 and 3: the core authenticated stage is blocked.
