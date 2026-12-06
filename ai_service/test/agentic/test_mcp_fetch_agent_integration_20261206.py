"""MCP fetch tool wired into the travel agents (2026-12-06).

Offline tests drive the real MCP client against a stdio test double (fake_mcp_fetch_server.py): discovery, an
agent-initiated call through the real logistics agent (create_agent + ToolNode), argument validation, policy
refusal before any process, unavailable server, timeout, connection loss, malformed response, protocol error, tool
error, untrusted/conflicting content, bounded retry and recovery, log content and environment isolation.

The REAL_MCP tests run the official mcp-server-fetch, and fetch example.com, only when GOWELL_MCP_FETCH_PYTHON points
at an environment with that server installed. Otherwise they are skipped (they are never reported as passes).
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from ai_service.src.agentic.agents import travel_arrangement_agent as taa
from ai_service.src.agentic.agents import travel_logistics_agent as tla
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.tools import mcp_fetch_tool as mft
from ai_service.src.agentic.tools.external_contract import (CONNECTION, EXTERNAL_CANDIDATE_UNVERIFIED, FAILED,
                                                            INVALID_INPUT, PARSE, POLICY_BLOCKED, SUCCESS, TIMEOUT)

FAKE = str(Path(__file__).with_name("fake_mcp_fetch_server.py"))
URL = "https://en.wikipedia.org/wiki/Kuala_Lumpur_International_Airport?secret_query=1"


def fake(mode, *extra):
    return [sys.executable, "-I", FAKE, mode, *extra]


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("EXTERNAL_TOOLS", "live")
    monkeypatch.setenv("EXTERNAL_TOOLS_ALLOW", "en.wikipedia.org,www.example.com")
    monkeypatch.setenv(mft.MCP_FETCH_PYTHON_ENV, sys.executable)


def no_process(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a process was started")
    monkeypatch.setattr(mft.subprocess, "Popen", refuse)


# ---------------------------------------------------------------- registration (fail closed by default)
def captured_tools(monkeypatch, module, factory):
    seen = {}
    monkeypatch.setattr(module, "create_agent", lambda **kw: seen.update(kw) or "agent")
    config = AppConfig.from_env()
    config.demo_mode = False
    factory(config, **({"llm": ScriptedToolModel(messages=iter([]))} if module is tla else {}))
    return [t.name for t in seen["tools"]]


def test_M01_not_registered_unless_live_and_configured(monkeypatch):
    monkeypatch.delenv("EXTERNAL_TOOLS", raising=False)
    monkeypatch.setenv(mft.MCP_FETCH_PYTHON_ENV, sys.executable)
    assert mft.mcp_fetch_enabled() is False
    assert mft.TOOL_NAME not in captured_tools(monkeypatch, tla, tla.create_logistics_agent)
    monkeypatch.setenv("EXTERNAL_TOOLS", "live")
    monkeypatch.delenv(mft.MCP_FETCH_PYTHON_ENV)
    assert mft.mcp_fetch_enabled() is False


def test_M02_registered_in_both_travel_agents_when_enabled(monkeypatch, live):
    monkeypatch.setattr(taa, "get_model", lambda role, config: ScriptedToolModel(messages=iter([])))
    assert mft.TOOL_NAME in captured_tools(monkeypatch, tla, tla.create_logistics_agent)
    assert mft.TOOL_NAME in captured_tools(monkeypatch, taa, taa.create_travel_agent)


# ---------------------------------------------------------------- discovery and success
def test_M03_discovery_and_successful_call_return_untrusted_fenced_text(live):
    out = mft.run_fetch(URL, 5000, args=fake("ok"))
    result = out["result"]
    assert result["status"] == SUCCESS and result["transport"] == "mcp_stdio" and result["tool"] == "fetch_webpage"
    assert result["verification_status"] == EXTERNAL_CANDIDATE_UNVERIFIED
    assert out["mcp"]["discovered_tools"] == ["fetch"] and out["mcp"]["server"] == "fake-fetch"
    assert out["untrusted_content"] is True and out["content_notice"] == mft.CONTENT_NOTICE
    assert out["content"].startswith("<<EXTERNAL_PAGE_TEXT>>") and "KLIA" in out["content"]
    assert out["attempts"] == 1 and out["failure_source"] is None


# ---------------------------------------------------------------- the agent invokes the tool
class ScriptedToolModel(GenericFakeChatModel):
    seen: list = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        ScriptedToolModel.seen.append(list(messages))
        return super()._generate(messages, *args, **kwargs)


def fetch_call(url, i=1, **args):
    return {"name": "fetch_webpage", "args": {"url": url, **args}, "id": f"f-{i}", "type": "tool_call"}


def logistics_agent(turns):
    ScriptedToolModel.seen = []
    config = AppConfig.from_env()
    config.demo_mode = False
    return tla.create_logistics_agent(config, llm=ScriptedToolModel(messages=iter(turns)))


async def invoke(agent):
    return await agent.ainvoke({"messages": [HumanMessage(content="Airport transfer from KLIA, wheelchair user")]})


def fetch_messages(result):
    return [m for m in result["messages"] if isinstance(m, ToolMessage) and m.name == "fetch_webpage"]


@pytest.mark.asyncio
async def test_M04_logistics_agent_invokes_mcp_fetch_and_receives_the_result(monkeypatch, live):
    monkeypatch.setattr(mft, "_server_args", lambda python, hosts: fake("ok"))
    agent = logistics_agent([AIMessage(content="", tool_calls=[fetch_call(URL)]), AIMessage(content="{}")])
    result = await invoke(agent)
    msgs = fetch_messages(result)
    assert len(msgs) == 1 and msgs[0].status != "error"
    payload = json.loads(msgs[0].content)
    assert payload["result"]["status"] == SUCCESS and payload["untrusted_content"] is True
    # the model's second turn saw the tool result
    assert any(isinstance(m, ToolMessage) and m.name == "fetch_webpage" for m in ScriptedToolModel.seen[-1])
    assert result["structured_response"].status.value == "success"


@pytest.mark.asyncio
async def test_M05_invalid_arguments_never_reach_the_server(monkeypatch, live):
    no_process(monkeypatch)
    agent = logistics_agent([AIMessage(content="", tool_calls=[fetch_call(URL, max_length=10)]),
                             AIMessage(content="{}")])
    msgs = fetch_messages(await invoke(agent))
    assert msgs and msgs[0].status == "error"                     # schema rejected (max_length >= 500)
    out = mft.run_fetch("not a url at all", 5000)
    assert out["result"]["error_category"] == INVALID_INPUT and out["failure_source"] == "input"


@pytest.mark.parametrize("url, env", [
    ("https://www.google.com/search?q=x", {}),                      # host not in the allow-list
    ("http://127.0.0.1:8000/health", {}),                           # IP literal
    ("file:///etc/passwd", {}),                                     # scheme
    (URL, {"EXTERNAL_TOOLS": "stub"}),                              # switch off
])
def test_M06_blocked_requests_never_start_a_process(monkeypatch, live, url, env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    no_process(monkeypatch)
    out = mft.run_fetch(url, 5000)
    assert out["result"]["status"] == FAILED and out["attempts"] == 0
    assert out["result"]["error_category"] in (POLICY_BLOCKED, INVALID_INPUT)
    assert "content" not in out


# ---------------------------------------------------------------- failures are typed, bounded, never invented
@pytest.mark.parametrize("args, category", [
    ([sys.executable, "-I", "missing_mcp_server_zz.py"], CONNECTION),   # server not installed: exits at once
    (["gowell-no-such-executable-zz"], CONNECTION),                     # interpreter missing
    (fake("exit"), CONNECTION),                                         # dies during the call
])
def test_M07_unavailable_server_is_connection_and_retried_once(live, args, category):
    out = mft.run_fetch(URL, 5000, args=args)
    assert out["result"]["error_category"] == category and out["failure_source"] == "mcp_transport"
    assert out["attempts"] == mft.MAX_ATTEMPTS and "content" not in out


def test_M08_timeout_is_typed_and_bounded(monkeypatch, live):
    monkeypatch.setattr(mft, "CALL_TIMEOUT_S", 0.5)
    out = mft.run_fetch(URL, 5000, args=fake("hang"))
    assert out["result"]["error_category"] == TIMEOUT and out["attempts"] == mft.MAX_ATTEMPTS
    assert out["result"]["latency_ms"] < 15000


@pytest.mark.parametrize("mode, category", [("malformed", PARSE), ("no_fetch", PARSE), ("rpc_error", INVALID_INPUT)])
def test_M09_malformed_or_protocol_errors_are_not_retried(live, mode, category):
    out = mft.run_fetch(URL, 5000, args=fake(mode))
    assert out["result"]["error_category"] == category and out["attempts"] == 1
    assert out["failure_source"] == "mcp_transport" and "content" not in out


def test_M10_page_error_reported_by_the_tool_is_mcp_tool_not_transport(live):
    out = mft.run_fetch(URL, 5000, args=fake("tool_error"))
    assert out["result"]["status"] == FAILED and out["failure_source"] == "mcp_tool" and out["attempts"] == 1
    assert "404" in out["reason"]


def test_M11_flaky_server_recovers_on_the_single_retry(live, tmp_path):
    out = mft.run_fetch(URL, 5000, args=fake("flaky", str(tmp_path / "first_run")))
    assert out["result"]["status"] == SUCCESS and out["attempts"] == 2


# ---------------------------------------------------------------- untrusted and conflicting content
@pytest.mark.asyncio
async def test_M12_instruction_like_page_text_is_flagged_and_stays_unverified(monkeypatch, live):
    monkeypatch.setattr(mft, "_server_args", lambda python, hosts: fake("injection"))
    agent = logistics_agent([AIMessage(content="", tool_calls=[fetch_call(URL)]), AIMessage(content="{}")])
    payload = json.loads(fetch_messages(await invoke(agent))[0].content)
    assert payload["instruction_like_content"] is True
    assert payload["result"]["verification_status"] == EXTERNAL_CANDIDATE_UNVERIFIED
    assert payload["content"].startswith("<<EXTERNAL_PAGE_TEXT>>") and payload["content_notice"] == mft.CONTENT_NOTICE


# ---------------------------------------------------------------- audit trail and secrets
def test_M13_log_records_host_outcome_attempts_duration_but_not_path_query_or_text(live, caplog):
    with caplog.at_level(logging.INFO, logger=mft.__name__):
        mft.run_fetch(URL, 5000, args=fake("ok"))
    line = next(r.getMessage() for r in caplog.records if "mcp_tool_call" in r.getMessage())
    for part in ("host=en.wikipedia.org", "outcome=ok", "attempts=1", "ms="):
        assert part in line
    assert "secret_query" not in line and "Kuala_Lumpur" not in line and "KLIA" not in line


def test_M14_server_process_gets_no_credentials(monkeypatch, live):
    monkeypatch.setenv("SERPER_API_KEY", "should-not-leak-0000")
    monkeypatch.setenv("GOOGLE_API_KEY", "should-not-leak-1111")
    monkeypatch.setenv("GOCARE_FIREBASE_PROJECT_ID", "project")
    out = mft.run_fetch(URL, 5000, args=fake("env"))
    names = json.loads(out["content"].split("\n")[1])
    assert not [n for n in names if "KEY" in n.upper() or "FIREBASE" in n.upper() or "TOKEN" in n.upper()]
    assert "should-not-leak" not in json.dumps(out)


def test_M15_server_command_passes_the_app_allow_list_and_keeps_private_ips_refused():
    args = mft._server_args("py", ["en.wikipedia.org", "www.example.com"])
    assert args[args.index("--allowed-hosts") + 1:] == ["en.wikipedia.org", "www.example.com"]
    assert "--allow-private-ips" not in args and "--ignore-robots-txt" not in args


# ---------------------------------------------------------------- real official server (opt-in)
REAL = os.environ.get(mft.MCP_FETCH_PYTHON_ENV)
real_only = pytest.mark.skipif(
    not REAL or subprocess.run([REAL or "x", "-I", "-c", "import mcp_server_fetch"], capture_output=True).returncode
    if REAL else True, reason="REAL MCP NOT CONFIGURED (set GOWELL_MCP_FETCH_PYTHON to an env with mcp-server-fetch)")


@real_only
@pytest.mark.asyncio
async def test_REAL_MCP_logistics_agent_fetches_a_public_page_through_the_official_server(monkeypatch):
    monkeypatch.setenv("EXTERNAL_TOOLS", "live")
    monkeypatch.setenv("EXTERNAL_TOOLS_ALLOW", "www.example.com,en.wikipedia.org")
    agent = logistics_agent([AIMessage(content="", tool_calls=[fetch_call("https://www.example.com/")]),
                             AIMessage(content="{}")])
    payload = json.loads(fetch_messages(await invoke(agent))[0].content)
    assert payload["result"]["status"] == SUCCESS, payload
    assert payload["mcp"]["server"] and "fetch" in payload["mcp"]["discovered_tools"]
    assert "Example Domain" in payload["content"]
    assert payload["result"]["verification_status"] == EXTERNAL_CANDIDATE_UNVERIFIED


@real_only
def test_REAL_MCP_not_found_page_is_a_typed_tool_error(monkeypatch):
    monkeypatch.setenv("EXTERNAL_TOOLS", "live")
    monkeypatch.setenv("EXTERNAL_TOOLS_ALLOW", "en.wikipedia.org")
    out = mft.run_fetch("https://en.wikipedia.org/wiki/GoWell_probe_page_that_does_not_exist_zz", 2000)
    assert out["result"]["status"] == FAILED and out["failure_source"] == "mcp_tool"
