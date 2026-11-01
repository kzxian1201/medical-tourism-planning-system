# ai_service/src/agentic/policies/medical_safety.py
from __future__ import annotations
from ..models.verification import PolicySeverity, PolicyViolation
from .base import BasePolicy, PolicyContext, PolicyResult

class MedicalSafetyPolicy(BasePolicy):
    """
    Medical-domain safety gate.

    This policy validates whether a selected medical plan contains
    sufficient basic medical planning information.

    It does not determine clinical treatment appropriateness itself.
    Clinical facts must come from supplied evidence / domain tools.
    """

    name = "medical_safety_policy"

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        state = context.state

        selected_plan = state.get("final_selected_medical_plan")

        if selected_plan is None:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="medical_plan_required",
                        severity=PolicySeverity.ERROR,
                        message=(
                            "A medical plan must exist "
                            "before finalization."
                        ),
                        field="final_selected_medical_plan",
                    )
                ]
            )

        violations = []

        treatment_name = str(selected_plan.treatment_name or "").strip()
        clinic_name = str(selected_plan.clinic_name or "").strip()
        clinic_location = str(selected_plan.clinic_location or "").strip()

        if not treatment_name or treatment_name.casefold() == "unknown":
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="treatment_identified",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "The selected medical plan must "
                        "identify the treatment."
                    ),
                    field="treatment_name",
                )
            )

        if not clinic_name or clinic_name.casefold() == "unknown":
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="medical_provider_identified",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "The selected medical plan must "
                        "identify the medical provider."
                    ),
                    field="clinic_name",
                )
            )

        if (not clinic_location or clinic_location.casefold() == "unknown"):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="medical_location_identified",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "The selected medical plan must "
                        "identify the treatment location."
                    ),
                    field="clinic_location",
                )
            )

        provenance = getattr(selected_plan, "provenance", None)
        evidence_ids = getattr(selected_plan, "supporting_evidence_ids", [])

        if provenance is None and not evidence_ids:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="medical_evidence_linked",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "The selected medical plan must "
                        "be supported by evidence or "
                        "provenance."
                    ),
                    field="supporting_evidence_ids",
                )
            )

        return PolicyResult(violations=violations)
