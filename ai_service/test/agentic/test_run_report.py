# ai_service/test/agentic/test_run_report.py
import json

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from ai_service.src.agentic.callbacks import RunReportHandler, run_reports_enabled
from test_graph_flow import CONFIG, agents, app, run, start  # noqa: F401  (fixtures)


@pytest.mark.asyncio
async def test_report_records_nodes_and_outcome(app, tmp_path):
    handler = RunReportHandler("thread/1", out_dir=tmp_path)
    config = {**CONFIG, "callbacks": [handler]}

    async for _ in app.astream(start(), config):
        pass

    handler.record_outcome("interrupt:medical_plans")

    report = json.loads(handler.path.read_text())
    assert report["status"] == "completed"
    assert report["outcome"] == "interrupt:medical_plans"
    # medical_dept/reserve counts the attempt before the planner runs (OD-4 retry budget, 2026-11-14).
    assert [n["name"] for n in report["nodes"]] == ["input_guard", "medical_dept", "medical_dept/reserve",
                                                   "medical_dept/planner"]
    assert all(n["ms"] is not None for n in report["nodes"])
    assert "langgraph" in report["versions"]
    assert handler.path.name.endswith("-thread_1.json")


@pytest.mark.asyncio
async def test_report_counts_model_tokens(tmp_path):
    model = GenericFakeChatModel(messages=iter([
        AIMessage(content="ok", usage_metadata={"input_tokens": 120, "output_tokens": 30, "total_tokens": 150}),
    ]))
    handler = RunReportHandler("t", out_dir=tmp_path)

    await model.ainvoke("hello", config={"callbacks": [handler]})
    handler._finish("completed")

    report = json.loads(handler.path.read_text())
    assert report["totals"]["input_tokens"] == 120
    assert report["totals"]["output_tokens"] == 30
    assert report["model_calls"][0]["ms"] is not None


def test_report_never_contains_prompt_text(tmp_path):
    handler = RunReportHandler("t", out_dir=tmp_path)
    handler.on_chat_model_start({}, [["my HIV status is positive"]], run_id=__import__("uuid").uuid4())
    handler._finish("completed")
    assert "HIV" not in handler.path.read_text()


@pytest.mark.parametrize("env, flag, expected", [
    ("dev", None, True), ("prod", None, False), ("prod", "1", True), ("dev", "0", False),
])
def test_reports_default_on_in_dev_only(monkeypatch, env, flag, expected):
    monkeypatch.setenv("GOCARE_ENV", env)
    if flag is None:
        monkeypatch.delenv("GOCARE_RUN_REPORTS", raising=False)
    else:
        monkeypatch.setenv("GOCARE_RUN_REPORTS", flag)
    assert run_reports_enabled() is expected
