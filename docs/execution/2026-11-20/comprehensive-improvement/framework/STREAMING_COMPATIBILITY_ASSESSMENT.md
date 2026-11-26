# Streaming compatibility assessment

| Question | Finding | Evidence |
|---|---|---|
| Which version does GoWell use? | `astream_events(..., version="v2")` | `main.py:727` |
| Is it supported by the installed code? | **Yes.** `Pregel.astream_events` in langgraph 1.2.10 defaults to `"v2"`; langchain-core 1.5.3 accepts `Literal["v1","v2","v3"]` | `inspect.signature` / source of the installed packages (20 Nov) |
| Does the installed code also offer v3? | Yes: its source references `v3` and `Pregel.stream_events` exists | same |
| Are newer docs directly applicable? | Partly. Official interrupt examples use `stream_events(..., version="v3")`; the v3 event shape differs, and the frontend parser (`useMedicalAgent.ts` `processStreamLine`) and `main.py:129` mapping are written for v2 events | https://docs.langchain.com/oss/python/langgraph/interrupts |
| Is the current implementation broken? | No: a newer example is not evidence of breakage; v2 runs and is tested (`test_api_contract.py`, E-5a API tests) | agent eval AE-01 PASS |
| Migration risks | event names/payloads change → backend mapping and frontend parser must change together; SSE contract tests must be updated; frontend fixture (`test_the_frontend_fixture_is_the_output_of_this_workflow`) would change | — |
| Necessary now? | **No.** Revisit when upgrading LangGraph, if v2 is announced deprecated | — |
