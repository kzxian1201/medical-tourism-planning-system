# ai_service/test/agentic/test_production_cost_guard_gate_20261204.py
"""Production refuses to start without a pre-dispatch money guard (production-readiness sprint, 2026-12-04).

Offline. The CostGuard is opt-in (GOWELL_MAX_COST); in production that left model spend unbounded. No cap or price
is defaulted: the gate only makes the owner's decision mandatory before a production start.
"""
import pytest

from ai_service.src.agentic.graph.checkpointing import CheckpointerUnavailable, require_cost_guard


@pytest.mark.parametrize("env", ["prod"])
def test_production_without_a_guard_is_refused(monkeypatch, env):
    monkeypatch.setenv("GOCARE_ENV", env)
    with pytest.raises(CheckpointerUnavailable, match="GOWELL_MAX_COST"):
        require_cost_guard(False, demo_mode=False)


def test_production_with_a_guard_or_in_demo_mode_starts(monkeypatch):
    monkeypatch.setenv("GOCARE_ENV", "prod")
    require_cost_guard(True, demo_mode=False)
    require_cost_guard(False, demo_mode=True)


@pytest.mark.parametrize("env", ["dev", "", "staging"])
def test_non_production_is_unchanged(monkeypatch, env):
    monkeypatch.setenv("GOCARE_ENV", env)
    require_cost_guard(False, demo_mode=False)


def test_the_gate_runs_in_the_app_lifespan_before_the_graph_is_built():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[2] / "main.py").read_text(encoding="utf-8")
    assert source.index("require_cost_guard(") < source.index("await server.initialize()")
