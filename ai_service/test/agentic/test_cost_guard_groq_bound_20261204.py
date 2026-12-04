# ai_service/test/agentic/test_cost_guard_groq_bound_20261204.py
"""Cost guard: output bound from LangChain's standard `ls_max_tokens` metadata (2026-12-04).

Found by the first live Judge attempt (2026-12-04, 14/14 calls refused before dispatch, nothing sent): langchain_groq
1.1.1 sends `max_tokens` to Groq but leaves it out of `invocation_params`, so the guard could never bound a Groq call.
The guard now also reads `ls_max_tokens` from the callback metadata. Still fail closed when neither is present.
Offline; no model is called.
"""
import pytest

from ai_service.src.agentic.cost_guard import CostGuard, CostGuardRefused, output_token_bound
from test_live_bounded_v1_library import META, fake


@pytest.fixture(autouse=True)
def fresh_guard():
    CostGuard.reset()
    yield
    CostGuard.reset()


def test_bound_from_params_first_then_standard_metadata():
    assert output_token_bound({"max_tokens": 50}, {"ls_max_tokens": 900}) == 50
    assert output_token_bound({"_type": "groq-chat", "stop": None}, {"ls_max_tokens": 900}) == 900
    for bad in (None, 0, -5, True, "900", 1.5):
        assert output_token_bound({}, {"ls_max_tokens": bad}) is None          # fail closed
    assert output_token_bound({}, None) is None


def test_real_chatgroq_exposes_the_limit_only_in_ls_params():
    from langchain_groq import ChatGroq
    model = ChatGroq(model="openai/gpt-oss-120b", max_tokens=512, groq_api_key="test-placeholder-not-a-key")
    assert output_token_bound(model._get_invocation_params()) is None           # why the first live attempt failed
    assert model._get_ls_params()["ls_max_tokens"] == 512


@pytest.mark.asyncio
async def test_guard_reserves_using_metadata_bound_and_still_refuses_over_budget():
    price = {"m-plan": {"input_per_1m": 0.33, "output_per_1m": 0.71}}
    model = fake("ok")                                       # no max_output_tokens in its params
    meta = {**META, "ls_max_tokens": 1000}
    await model.ainvoke("x", config={"callbacks": [CostGuard(1.0, price, True)], "metadata": meta})
    assert any(r["event"] == "reserved" and r["out_token_bound"] == 1000 for r in CostGuard.ledger)
    CostGuard.reset()
    with pytest.raises(CostGuardRefused, match="exceeds the remaining budget"):
        await model.ainvoke("x", config={"callbacks": [CostGuard(1e-9, price, True)], "metadata": meta})
    CostGuard.reset()
    with pytest.raises(CostGuardRefused, match="no max_output_tokens"):
        await model.ainvoke("x", config={"callbacks": [CostGuard(1.0, price, True)], "metadata": META})
