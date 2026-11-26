# ai_service/src/agentic/agents/verification_agent.py
from __future__ import annotations
import json
from langchain.agents import create_agent
from langchain.agents.structured_output import ProviderStrategy
from ..config import AppConfig
from ..demo.scripted_agents import DemoModeError, scripted_verifier_agents
from ..logger import logging
from ..models import VerificationOutput
from ..utils.models_factory import get_model

class VerificationAgent:
    """
    Quality Assurance Layer.

    Verifies generated plans against the user profile and
    scope-specific business constraints.

    This is runtime verification and is distinct from the
    offline PlanEvaluator.
    """

    VALID_SCOPES = frozenset({"medical","travel","logistics"})

    def __init__(self, config: AppConfig):
        self.config = config
        if config.demo_mode:
            # E-5.0: scripted synthetic verifier for every scope; no model is
            # built, and verify_plan below runs unchanged on its output.
            self.llm = None
            self.base_template = ""
            self.agents = scripted_verifier_agents()
            if set(self.agents) != self.VALID_SCOPES:
                raise DemoModeError("Scripted verifier scopes do not match VerificationAgent.VALID_SCOPES")
            return
        self.llm = get_model("verifier", config)

        self.base_template = self._load_base_prompt()

        self.agents = {
            scope: self._build_agent_for_scope(scope)
            for scope in self.VALID_SCOPES
        }

    def _load_base_prompt(self) -> str:
        """Load the shared verification system prompt."""

        path = self.config.prompts.get_prompt_path("verification")

        if not path.exists():
            raise FileNotFoundError(f"Required verification prompt not found: {path}")

        return path.read_text(encoding="utf-8")

    @staticmethod
    def _scope_rules(scope: str) -> str:
        """Return additional verification rules for a scope."""

        rules = {
            "medical": (
                "Medical verification:\n"
                "1. Verify that clinic_location exists.\n"
                "2. Verify that clinic_location matches the "
                "target country.\n"
                "3. Verify that estimated medical cost is present."
            ),
            "travel": (
                "Travel verification:\n"
                "1. Verify that the selected flight connects the trip "
                "origin with the destination country, as established "
                "from the data.\n"
                "2. Verify that the selected hotel is in the medical "
                "destination city.\n"
                "3. A detail that a required check needs but that cannot "
                "be established from the data is an evidence gap, "
                "never a pass."
            ),
            "logistics": (
                "Logistics verification:\n"
                "1. Verify that local transportation information "
                "is present.\n"
                "2. Verify that dietary recommendations respect "
                "user preferences.\n"
                "3. Verify accessibility requirements when provided."
            ),
        }

        return rules[scope]

    def _build_agent_for_scope(self, scope: str):
        """Build a dedicated verification agent for one scope."""

        system_prompt = (
            f"{self.base_template}\n\n"
            f"{self._scope_rules(scope)}"
        )

        return create_agent(
            model=self.llm,
            tools=[],
            system_prompt=system_prompt,
            response_format=ProviderStrategy(schema=VerificationOutput),
        )

    @staticmethod
    def _encode(section: str, data: dict, scope: str) -> str:
        """Strict JSON for one input section (S6-B2-B).

        Callers pass JSON-compatible data (models dumped in JSON mode). Anything
        else (a datetime, an arbitrary object, NaN or infinity) is not converted
        or dropped: it raises, naming the section, before any model call.
        """
        try:
            return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise TypeError(
                f"Verifier input '{section}' for scope={scope} is not JSON-serializable: {exc}"
            ) from exc

    async def verify_plan(self,user_profile: dict,plan_data: dict,scope: str = "travel") -> VerificationOutput:
        """
        Verify one planning scope.

        Unknown scopes are rejected instead of silently routed
        to an unrelated verification policy.
        """

        if scope not in self.VALID_SCOPES:
            raise ValueError(f"Unsupported verification scope: {scope}")

        if not isinstance(user_profile, dict):
            raise TypeError("user_profile must be a dictionary")

        if not isinstance(plan_data, dict):
            raise TypeError("plan_data must be a dictionary")

        agent = self.agents[scope]

        input_content = (
            "Verify the following plan.\n\n"
            "User Profile:\n"
            f"{self._encode('User Profile', user_profile, scope)}\n\n"
            "Plan Data:\n"
            f"{self._encode('Plan Data', plan_data, scope)}"
        )

        try:
            result = await agent.ainvoke({"messages": [{"role": "user","content": input_content,}]})

            structured_response = result.get("structured_response")

            if not isinstance(structured_response,VerificationOutput):
                raise TypeError(
                    "Verification agent did not return "
                    "VerificationOutput"
                )

            return structured_response

        except Exception:
            logging.exception(
                "[VerificationAgent] Verification failed "
                "for scope=%s",
                scope,
            )
            raise