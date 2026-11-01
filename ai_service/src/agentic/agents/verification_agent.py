# ai_service/src/agentic/agents/verification_agent.py
from __future__ import annotations
import json
from langchain.agents import create_agent
from langchain.agents.structured_output import ProviderStrategy
from ..config import AppConfig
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
                "1. Verify that flights connect the origin and "
                "destination.\n"
                "2. If origin and destination are adjacent cities, "
                "an empty flight list may be acceptable."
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
            f"{json.dumps(user_profile, ensure_ascii=False, indent=2)}\n\n"
            "Plan Data:\n"
            f"{json.dumps(plan_data, ensure_ascii=False, indent=2)}"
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