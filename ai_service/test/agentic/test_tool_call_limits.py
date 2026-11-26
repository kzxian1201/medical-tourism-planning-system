# ai_service/test/agentic/test_tool_call_limits.py
"""Wave 1B: per-run tool-call limits (owner decision C7; contract §10.1).

- Each planner agent factory configures ToolCallLimitMiddleware(run_limit=N,
  exit_behavior="error"): medical 6, travel 6, logistics 8.
- The middleware instance each factory builds is then run inside a real
  create_agent loop with a scripted model (no provider) to show:
  sequential calls stop at N; failed tool calls count; a parallel batch that
  would pass the limit raises before any of its calls run; exactly N parallel
  calls are allowed; the allowance is per agent run.
- Through the graph, a limit stop ends the logistics attempt as a terminal
  failure (FAILED, one call, no retry).
"""
import pytest
from langchain.agents import create_agent
from langchain.agents.middleware import ToolCallLimitMiddleware
from langchain.agents.middleware.tool_call_limit import ToolCallLimitExceededError
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import ToolException, tool

from ai_service.src.agentic.agents import medical_planning_agent, travel_arrangement_agent, travel_logistics_agent
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.models.common import ProposalStatus
from test_graph_flow import CONFIG, agents, app  # noqa: F401  (fixtures)
from test_r7a_logistics_routing import _logistics_start, _through_travel_approval

FACTORIES = [
    (medical_planning_agent, "create_medical_agent", 6),
    (travel_arrangement_agent, "create_travel_agent", 6),
    (travel_logistics_agent, "create_logistics_agent", 8),
]


def configured_limit(monkeypatch, module, factory_name):
    """The ToolCallLimitMiddleware instance the production factory passes to create_agent."""
    captured = {}

    def capture(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(module, "create_agent", capture)
    # Only the middleware configuration is under test here, so no real Gemini
    # model is built (its __del__ can unset pytest-asyncio's event loop when
    # garbage-collected; see test_gemini_transport_bound.detach_client).
    monkeypatch.setattr(module, "get_model", lambda role, config: ScriptedToolModel(messages=iter([])))
    config = AppConfig.from_env()
    config.api.google_api_key = "dummy"
    getattr(module, factory_name)(config)
    limits = [m for m in captured["middleware"] if isinstance(m, ToolCallLimitMiddleware)]
    assert len(limits) == 1
    return limits[0]


@pytest.mark.parametrize("module,factory,limit", FACTORIES, ids=["medical", "travel", "logistics"])
def test_L1_each_agent_has_the_owner_limit_with_error_exit(monkeypatch, module, factory, limit):
    middleware = configured_limit(monkeypatch, module, factory)
    assert middleware.run_limit == limit == module.TOOL_CALL_LIMIT
    assert middleware.thread_limit is None
    assert middleware.tool_name is None                     # all tools count
    assert middleware.exit_behavior == "error"              # not "end" (NotImplementedError on parallel calls)


class ScriptedToolModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def call(name, i):
    return {"name": name, "args": {"x": i}, "id": f"call-{name}-{i}", "type": "tool_call"}


def turns(*batches, final=True):
    messages = [AIMessage(content="", tool_calls=list(batch)) for batch in batches]
    if final:
        messages.append(AIMessage(content="done"))
    return ScriptedToolModel(messages=iter(messages))


def probes():
    executed = []

    @tool
    def probe(x: int) -> str:
        """Record a call."""
        executed.append(x)
        return "ok"

    @tool
    def broken(x: int) -> str:
        """Always fails."""
        executed.append(-x)
        raise ToolException("tool failed")

    broken.handle_tool_error = True                         # the failure becomes an error ToolMessage
    return executed, probe, broken


async def run(model, tools, middleware):
    agent = create_agent(model=model, tools=tools, middleware=[middleware])
    return await agent.ainvoke({"messages": [HumanMessage(content="go")]})


@pytest.mark.asyncio
@pytest.mark.parametrize("module,factory,limit", FACTORIES, ids=["medical", "travel", "logistics"])
async def test_L2_sequential_calls_stop_at_the_limit(monkeypatch, module, factory, limit):
    middleware = configured_limit(monkeypatch, module, factory)
    executed, probe, _ = probes()
    model = turns(*[[call("probe", i)] for i in range(limit + 1)])
    with pytest.raises(ToolCallLimitExceededError):
        await run(model, [probe], middleware)
    assert len(executed) == limit                           # the (limit+1)th call never runs


@pytest.mark.asyncio
@pytest.mark.parametrize("module,factory,limit", FACTORIES, ids=["medical", "travel", "logistics"])
async def test_L3_failed_tool_calls_count(monkeypatch, module, factory, limit):
    middleware = configured_limit(monkeypatch, module, factory)
    executed, probe, broken = probes()
    model = turns(*[[call("broken", i + 1)] for i in range(limit)], [call("probe", 99)])
    with pytest.raises(ToolCallLimitExceededError):
        await run(model, [probe, broken], middleware)
    assert len([x for x in executed if x < 0]) == limit    # all failures ran and counted
    assert 99 not in executed                               # the next call was refused


@pytest.mark.asyncio
@pytest.mark.parametrize("module,factory,limit", FACTORIES, ids=["medical", "travel", "logistics"])
async def test_L4_a_parallel_batch_over_the_limit_raises_before_any_call_runs(monkeypatch, module, factory, limit):
    middleware = configured_limit(monkeypatch, module, factory)
    executed, probe, _ = probes()
    model = turns([call("probe", i) for i in range(limit + 1)])
    with pytest.raises(ToolCallLimitExceededError):
        await run(model, [probe], middleware)
    assert executed == []


@pytest.mark.asyncio
@pytest.mark.parametrize("module,factory,limit", FACTORIES, ids=["medical", "travel", "logistics"])
async def test_L5_exactly_the_limit_in_parallel_is_allowed_then_nothing_more(monkeypatch, module, factory, limit):
    middleware = configured_limit(monkeypatch, module, factory)
    executed, probe, _ = probes()
    result = await run(turns([call("probe", i) for i in range(limit)]), [probe], middleware)
    assert len(executed) == limit and result["messages"][-1].content == "done"

    executed.clear()
    with pytest.raises(ToolCallLimitExceededError):
        await run(turns([call("probe", i) for i in range(limit)], [call("probe", 99)]), [probe], middleware)
    assert len(executed) == limit and 99 not in executed


@pytest.mark.asyncio
async def test_L6_the_allowance_is_per_agent_run(monkeypatch):
    middleware = configured_limit(monkeypatch, travel_logistics_agent, "create_logistics_agent")
    executed, probe, _ = probes()
    for _ in range(2):                                      # a second run (a new attempt) starts from zero
        await run(turns(*[[call("probe", i)] for i in range(8)]), [probe], middleware)
    assert len(executed) == 16


@pytest.mark.asyncio
async def test_L7_a_limit_stop_ends_the_logistics_attempt_as_a_terminal_failure(app, agents):
    agents.logistics.error = ToolCallLimitExceededError(thread_count=9, run_count=9, thread_limit=None,
                                                        run_limit=8, tool_name=None)
    await _through_travel_approval(app, _logistics_start())
    snapshot = await app.aget_state(CONFIG)
    assert agents.logistics.calls == 1                      # not retried, not restarted
    assert snapshot.next == ()
    assert snapshot.values["final_proposal"].status is ProposalStatus.FAILED
    assert snapshot.values["retry_ledger"]["logistics"].failures[-1].reason == "tool_limit"
