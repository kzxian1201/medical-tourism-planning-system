# ai_service/src/agentic/demo/scripted_agents.py
"""Scripted stand-ins for the four model calls (E-5.0 demo mode).

With AppConfig.demo_mode on, the three department-agent factories and the
VerificationAgent build these instead of model-backed agents. All four are
replaced together: every factory reads the same config flag, and nothing here
or in those factories falls back to a model on an error.

A scripted agent has the same interface as a langchain agent (`ainvoke`
returning `structured_response` and `messages`). Its output is the scenario's
JSON text parsed by langchain's own ProviderStrategy parser, the same code
that parses real model output, so the subgraphs' parsing, validation and
system stamps (recovery days, catalogue match, currency evidence) all run on
it unchanged. Scripted agents never call tools, so no knowledge-base search,
flight, hotel, weather, web or currency service can be reached through them.

Fail-closed:
- building any scripted agent in production raises DemoModeError;
- an unknown role or a scenario output that does not parse raises at build
  time, so the service does not start.
"""
from __future__ import annotations

import logging
from collections import Counter
from typing import Any, Dict

from langchain.agents.structured_output import ProviderStrategy, ProviderStrategyBinding
from langchain_core.messages import AIMessage

from ..env import is_production
from ..models import MedicalPlanningOutput, TravelArrangementOutput, TravelLogisticsOutput, VerificationOutput
from . import scenario

logger = logging.getLogger(__name__)

DEMO_BANNER = ("DEMO MODE: scripted agents and synthetic data (scenario %s). "
               "No model or provider is called; nothing shown is a real hospital, price, booking or availability.")

# role -> (output schema, scenario output)
_ROLES: Dict[str, tuple] = {
    "medical": (MedicalPlanningOutput, scenario.MEDICAL_OUTPUT),
    "travel": (TravelArrangementOutput, scenario.TRAVEL_OUTPUT),
    "logistics": (TravelLogisticsOutput, scenario.LOGISTICS_OUTPUT),
    "verifier": (VerificationOutput, scenario.VERIFIER_OUTPUT),
}
VERIFIER_SCOPES = ("medical", "travel", "logistics")

# How often each scripted agent ran in this process ("medical", "travel",
# "logistics", "verifier:<scope>"). Evidence for tests; never read by the app.
invocations: Counter = Counter()


class DemoModeError(RuntimeError):
    """Demo mode cannot run safely; the caller must stop, never fall back to a model."""


def refuse_in_production() -> None:
    if is_production():
        raise DemoModeError("GOCARE_DEMO_MODE is not allowed in production (GOCARE_ENV/ENV is prod).")


class ScriptedAgent:
    """Returns the scenario output for one role, parsed like real model output."""

    def __init__(self, role: str, label: str):
        if role not in _ROLES:
            raise DemoModeError(f"No scripted agent for role {role!r}")
        refuse_in_production()
        schema, output = _ROLES[role]
        self.role = role
        self.label = label
        self._parser = ProviderStrategyBinding.from_schema_spec(ProviderStrategy(schema).schema_spec)
        self._text = scenario.output_text(output)
        # Parse once now: a broken scenario stops startup instead of a run.
        self._parse()

    def _parse(self) -> Any:
        return self._parser.parse(AIMessage(content=self._text))

    async def ainvoke(self, _input: Any, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        invocations[self.label] += 1
        message = AIMessage(content=self._text, name=f"gocare-demo-{self.role}")
        return {"structured_response": self._parse(), "messages": [message]}


def scripted_agent(role: str) -> ScriptedAgent:
    """The scripted department agent for 'medical', 'travel' or 'logistics'."""
    if role == "verifier":
        raise DemoModeError("Use scripted_verifier_agents() for the verifier")
    return ScriptedAgent(role, role)


def scripted_verifier_agents() -> Dict[str, ScriptedAgent]:
    """One scripted verifier per VerificationAgent scope."""
    return {scope: ScriptedAgent("verifier", f"verifier:{scope}") for scope in VERIFIER_SCOPES}


def assert_demo_ready() -> str:
    """Startup check: refuse production, build all four scripted agents, return the banner.

    Any failure raises, which stops startup.
    """
    refuse_in_production()
    for role in ("medical", "travel", "logistics"):
        scripted_agent(role)
    scripted_verifier_agents()
    return DEMO_BANNER % scenario.SCENARIO_ID
