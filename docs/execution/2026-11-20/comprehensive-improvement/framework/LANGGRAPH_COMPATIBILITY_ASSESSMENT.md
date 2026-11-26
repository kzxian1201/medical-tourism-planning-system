# LangGraph compatibility assessment

Installed (verified 20 Nov): langgraph 1.2.10, langgraph-checkpoint 4.1.1, langgraph-checkpoint-postgres 3.0.4,
langchain 1.3.14, langchain-core 1.5.3. Official docs read on 2026-11-20 (`docs.langchain.com`, `.md` pages); the docs
site is unversioned and describes the current release line, so applicability to 1.2.10 is stated per row.

| Topic | Official doc (URL) | GoWell implementation | Compatibility conclusion | Remaining uncertainty |
|---|---|---|---|---|
| Static interrupts | https://docs.langchain.com/oss/python/langgraph/interrupts : "Static interrupts are **not** recommended for human-in-the-loop workflows. Use the `interrupt` function instead." | `interrupt_before=["travel_dept","logistics_dept","finalize"]` (`graph.py:446-448`) | **Supported** in 1.2.10 (tests pass); **not the recommended pattern** | whether a future major removes static interrupts: not stated |
| Dynamic `interrupt()` + `Command(resume=…)` | same page; node restarts from its beginning on resume | not used; choices written with `aupdate_state` + `as_node` (`main.py:480-571`) | migration possible, not required | idempotency of node code before `interrupt()` would need review |
| Checkpoint persistence | https://docs.langchain.com/oss/python/langgraph/persistence | MemorySaver / AsyncPostgresSaver; DB-01 restart tested 18 Nov on throwaway PG | compatible | PG suite not re-run today (no URI) |
| Thread id semantics | persistence + interrupts pages: thread_id is the persistent cursor; keep under 255 chars for Postgres | `thread_id = request.session_id` (`main.py:718`), client-chosen | compatible technically; **security gap** (anyone with the id resumes the thread) | — |
| Resume semantics | interrupts page | resume = `astream_events(None, config)` after `aupdate_state` | compatible | — |
| Idempotency / duplicate requests | not provided by the framework | sequential duplicates rejected (R3 SN2); no per-session lock | gap is GoWell's, not LangGraph's | concurrent behaviour untested |
| State validation | — | R3 `_select` validates ids against the paused step | GoWell-owned, tested | — |
| `config_schema` | deprecation warning observed in tests (`graph.py:395`) | uses `config_schema` | works; deprecated in favour of `context_schema` | removal version not verified |
| `create_react_agent` | https://docs.langchain.com/oss/python/releases/langgraph-v1 : deprecated for `create_agent` | uses `create_agent` | compatible | — |

## Is a dynamic-interrupt migration (R8) justified?
Not before 30 Nov. Benefits: the officially recommended HITL API, the resume value is passed explicitly, and
the interrupt can be raised inside a node after validation. Costs: rewrite of `_select`/`_redo` and the three
pause points, node re-execution on resume (code before `interrupt()` re-runs), and full regression of R3,
P0-1 reapproval and old-session handling. Precondition: R3 / P0-1 / E-5a suites as the contract; old checkpoints
created with static interrupts must still resume or be explicitly re-approved. Decision: **DEFERRED, owner decision**.
Preserved invariants for any migration: free text never resumes; unknown options never fall back; finalize
never bypasses validation; old sessions re-approve; recovery never PASS without treatment date and required
recovery evidence.
