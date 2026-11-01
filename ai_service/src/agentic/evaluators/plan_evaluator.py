# ai_service/src/agentic/evaluators/plan_evaluator.py
from __future__ import annotations
import asyncio
import json
from langchain_core.prompts import ChatPromptTemplate
from langsmith import Client
from ..config import AppConfig
from ..logger import logging
from ..models import AuditorVerdict
from ..utils.models_factory import get_model

def load_prompt_content(config: AppConfig,agent_name: str) -> str:
    """Load a required evaluator prompt."""

    path = config.prompts.get_prompt_path(agent_name)

    if not path.exists():
        raise FileNotFoundError(f"Required evaluator prompt not found: {path}")

    return path.read_text(encoding="utf-8")

class PlanEvaluator:
    """
    Offline Evaluation Layer.

    Uses an independently configured auditor model to assess
    completed medical tourism planning runs.

    This evaluation is intentionally separate from runtime
    verification.
    """
    FEEDBACK_KEY = "agentic_plan_audit"

    def __init__(self, config: AppConfig):
        self.config = config

        self.auditor = get_model("auditor",config)

        prompt_text = load_prompt_content(config,"evaluator")

        self.prompt = ChatPromptTemplate.from_template(prompt_text)

        self.chain = (
            self.prompt
            | self.auditor.with_structured_output(
                AuditorVerdict
            )
        )

        self.client = Client()

    async def evaluate_run(self,run_id: str,plan_data: dict) -> AuditorVerdict | None:
        """
        Evaluate a completed planning run.

        The audit result is returned locally and, when a run ID
        is available, published to LangSmith.
        """

        if not run_id:
            logging.warning(
                "[PlanEvaluator] Missing run_id; "
                "skipping LangSmith feedback."
            )
            return None

        if not isinstance(plan_data, dict):
            raise TypeError("plan_data must be a dictionary")

        try:
            plan_str = json.dumps(plan_data,indent=2,ensure_ascii=False,default=str)

            result = await self.chain.ainvoke({"plan": plan_str,})

            if not isinstance(result, AuditorVerdict):
                raise TypeError(
                    "Plan evaluator did not return "
                    "AuditorVerdict"
                )

            await asyncio.to_thread(
                self.client.create_feedback,
                run_id=run_id,
                key=self.FEEDBACK_KEY,
                score=result.score,
                comment=result.reason,
                value=str(result.is_pass),
            )

            status = "PASS" if result.is_pass else "FAIL"

            logging.info(
                "[PlanEvaluator] Audit %s | score=%s | reason=%s",
                status,
                result.score,
                result.reason,
            )

            return result

        except Exception:
            logging.exception("[PlanEvaluator] Plan evaluation failed")
            raise