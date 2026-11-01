# ai_service/src/agentic/policies/compliance.py
from __future__ import annotations
from ..models.verification import PolicySeverity, PolicyViolation,VerificationDecision
from .base import BasePolicy, PolicyContext, PolicyResult

class CompliancePolicy(BasePolicy):
    """
    Finalization gate.

    This policy validates the prerequisites required before
    a medical tourism plan can be finalized.

    It checks:
        - selected medical plan exists
        - final verification exists and passes
        - supporting evidence exists
        - required human approval has been granted

    CompliancePolicy does not duplicate domain validation.

    Aggregate policy status and Graph routing remain the
    responsibility of PolicyDecision and the Graph.
    """
    name = "compliance_policy"

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        state = context.state
        violations = []

        medical_plan = state.get("final_selected_medical_plan")

        if medical_plan is None:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="medical_plan_selected",
                    severity=PolicySeverity.CRITICAL,
                    message=(
                        "A medical plan must be selected "
                        "before finalization."
                    ),
                    field="final_selected_medical_plan",
                )
            )

        final_verification = state.get("final_verification")

        if final_verification is None:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="final_verification_required",
                    severity=PolicySeverity.CRITICAL,
                    message=(
                        "Final verification must be "
                        "completed before finalization."
                    ),
                    field="final_verification",
                )
            )

        elif (final_verification.decision != VerificationDecision.PASS):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="final_verification_passed",
                    severity=PolicySeverity.CRITICAL,
                    message=(
                        "Final verification must pass "
                        "before finalization."
                    ),
                    field="final_verification",
                )
            )

        evidence = state.get("evidence")

        if (evidence is None or not evidence.items):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="evidence_required",
                    severity=PolicySeverity.CRITICAL,
                    message=(
                        "At least one supporting evidence "
                        "item is required before finalization."
                    ),
                    field="evidence",
                )
            )

        workflow = state.get("workflow")

        if workflow is not None:
            if (
                workflow.human_approval_required
                and not workflow.human_approval_granted
            ):
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="human_approval_required",
                        severity=PolicySeverity.CRITICAL,
                        message=(
                            "Human approval is required "
                            "before finalization."
                        ),
                        field="human_approval_granted",
                        human_review_required=True,
                    )
                )

        return PolicyResult(violations=violations)