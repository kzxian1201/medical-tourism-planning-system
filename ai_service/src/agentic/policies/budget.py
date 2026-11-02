# ai_service/src/agentic/policies/budget.py
from __future__ import annotations
from ..models.verification import PolicySeverity, PolicyViolation
from .base import BasePolicy, PolicyContext, PolicyResult

# Shared with the medical subgraph so the early check and the final check
# agree on what "too far over budget" means.
BUDGET_TOLERANCE = 0.20


class BudgetPolicy(BasePolicy):
    """
    Deterministic financial constraint policy.

    within budget                -> pass
    up to BUDGET_TOLERANCE over  -> warning, plan continues
    beyond that                  -> error flagged for human review

    Going over budget is the user's call, not ours, so this never halts the
    workflow on its own; it asks the user to confirm or change the budget.

    Currency mismatch is always blocking because comparing different
    currencies without conversion is invalid.
    """
    name = "budget_policy"

    DEFAULT_WARNING_OVERAGE_RATIO = BUDGET_TOLERANCE

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        requirements = context.state.get("requirements")
        financial_summary = context.state.get("financial_summary")

        if requirements is None:
            return PolicyResult()

        budget = getattr(requirements, "budget", None)

        if budget is None:
            return PolicyResult()

        if financial_summary is None:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="financial_summary_required",
                        severity=PolicySeverity.ERROR,
                        message=(
                            "A financial summary is required "
                            "when a budget constraint exists."
                        ),
                        field="financial_summary",
                    )
                ]
            )

        total = getattr(financial_summary, "estimated_total", None)

        if total is None:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="estimated_total_required",
                        severity=PolicySeverity.ERROR,
                        message=(
                            "Estimated total cost is required "
                            "for budget validation."
                        ),
                        field="estimated_total",
                    )
                ]
            )

        if total.currency != budget.currency:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="budget_currency_match",
                        severity=PolicySeverity.ERROR,
                        message=(
                            "Budget comparison requires "
                            "matching currencies. "
                            f"Estimated total is "
                            f"{total.currency}, while "
                            f"the requested budget is "
                            f"{budget.currency}."
                        ),
                        field="currency",
                    )
                ]
            )

        if total.amount <= budget.max:
            return PolicyResult()

        overage_ratio = (total.amount - budget.max) / max(budget.max, 1.0)

        needs_review = overage_ratio > self.DEFAULT_WARNING_OVERAGE_RATIO
        severity = PolicySeverity.ERROR if needs_review else PolicySeverity.WARNING

        percentage = overage_ratio * 100

        return PolicyResult(
            violations=[
                PolicyViolation(
                    policy=self.name,
                    rule="budget_limit",
                    severity=severity,
                    message=(
                        f"Estimated cost "
                        f"{total.amount:.2f} "
                        f"{total.currency} exceeds "
                        f"the budget limit "
                        f"{budget.max:.2f} "
                        f"{budget.currency} "
                        f"by approximately "
                        f"{percentage:.1f}%."
                    ),
                    field="estimated_total",
                    human_review_required=needs_review,
                )
            ]
        )