# ai_service/src/agentic/model_registry.py
"""Model capability registry (reliability sprint, 2026-12-03).

One record per (provider, model id) that the project configures or has
considered. It answers two questions for the model factory and the fallback
policy:

* may this model be selected at all? (never when DEPRECATED / UNSUPPORTED)
* may it stand in for another model at call time? (only when every capability
  the role needs is VERIFIED)

Status rules:
* VERIFIED needs project evidence (a recorded run or compatibility test of the
  project's own call shape). Documentation alone never makes a capability
  VERIFIED, and neither does an installed package.
* UNSUPPORTED is allowed from an official statement that the capability is not
  available.
* DEPRECATED means the provider deprecated or shut the model down.
* Everything else stays UNVERIFIED.

Update this table when the official-docs-research review (docs/engineering/official-docs/)
finds a deprecation, or when a bounded compatibility test produces evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, Iterable, Optional, Tuple


class CapabilityStatus(str, Enum):
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    UNSUPPORTED = "UNSUPPORTED"
    DEPRECATED = "DEPRECATED"


V, U, X, D = (CapabilityStatus.VERIFIED, CapabilityStatus.UNVERIFIED,
              CapabilityStatus.UNSUPPORTED, CapabilityStatus.DEPRECATED)

# What each role's call shape needs (code evidence):
# planner  - create_agent(tools=[...], response_format=ProviderStrategy(...)) (medical/travel/logistics agents)
# verifier - create_agent(tools=[], response_format=ProviderStrategy(...)) (verification_agent.py)
#            and with_structured_output (evaluators/knowledge_validator_agent.py)
# curator  - with_structured_output (agents/knowledge_registrar_agent.py)
# auditor  - with_structured_output, offline (evaluators/plan_evaluator.py)
ROLE_REQUIREMENTS: Dict[str, Tuple[str, ...]] = {
    "planner": ("structured_output", "tool_calling", "structured_with_tools"),
    "verifier": ("structured_output",),
    "curator": ("structured_output",),
    "auditor": ("structured_output",),
}

CHECKED_ON = "2026-12-03"
_GEMINI_DOCS = ("https://aistudio.google.com/docs/models; https://aistudio.google.com/docs/changelog; "
                "https://aistudio.google.com/docs/structured-output")
_GROQ_DOCS = ("https://console.groq.com/docs/models; https://console.groq.com/docs/deprecations; "
              "https://console.groq.com/docs/structured-outputs; https://console.groq.com/docs/tool-use")
_LIVE_1DEC = "ai_service/evaluation/live_llm_preparation_2026_12/MODEL_COMPATIBILITY_MATRIX.md (1 Dec live record)"


@dataclass(frozen=True)
class ModelRecord:
    provider: str                       # factory provider key: "google" | "groq"
    model_id: str
    roles: Tuple[str, ...]              # roles the project configures it for
    lifecycle: CapabilityStatus         # DEPRECATED, or UNVERIFIED (= listed by the provider, not deprecated)
    structured_output: CapabilityStatus
    tool_calling: CapabilityStatus
    structured_with_tools: CapabilityStatus
    streaming: CapabilityStatus
    context_limits: Optional[str]       # only as stated by an official source
    checked_on: str
    evidence: str
    notes: str = ""
    replaced_by: Optional[str] = None

    def capability(self, name: str) -> CapabilityStatus:
        return getattr(self, name)

    @property
    def selectable(self) -> bool:
        """May be built at all (primary or construction-time candidate)."""
        return self.lifecycle not in (D, X)

    def compatibility(self, role: str) -> CapabilityStatus:
        """Overall status for a role: DEPRECATED, else the weakest required capability."""
        if self.lifecycle is D:
            return D
        needed = [self.capability(name) for name in ROLE_REQUIREMENTS.get(role, ())]
        if any(s is X for s in needed):
            return X
        if needed and all(s is V for s in needed):
            return V
        return U


_RECORDS: Tuple[ModelRecord, ...] = (
    # ---- Gemini (Developer API) ----------------------------------------------------------------------
    ModelRecord("google", "gemini-3.8-flash", ("planner",), U, U, U, U, U, None, CHECKED_ON, _GEMINI_DOCS,
                "Stable. Structured outputs combined with function calling is documented (Preview) and names "
                "this model; never called by the project, so UNVERIFIED."),
    ModelRecord("google", "gemini-3.7-flash", (), D, U, U, U, U, None, CHECKED_ON, _GEMINI_DOCS,
                "Changelog 2026-10-08: requests are automatically routed to gemini-3.8-flash.",
                replaced_by="gemini-3.8-flash"),
    ModelRecord("google", "gemini-3.6-flash", ("planner",), U, U, U, U, U, "1,048,576 in / 65,536 out", CHECKED_ON,
                _GEMINI_DOCS, "Stable. Structured output + tools combination not named for this model."),
    ModelRecord("google", "gemini-3.5-flash", (), D, U, U, U, U, None, CHECKED_ON, _GEMINI_DOCS,
                "Changelog 2026-10-08: requests are automatically routed to gemini-3.6-flash.",
                replaced_by="gemini-3.6-flash"),
    ModelRecord("google", "gemini-3.5-flash-lite", ("planner", "curator", "verifier"), U, U, V, U, U,
                "1,048,576 in / 65,536 out", CHECKED_ON, f"{_GEMINI_DOCS}; {_LIVE_1DEC}",
                "Stable. Tool calling observed live (18 calls, 1 Dec). Structured output combined with tools is "
                "not documented for this model and no valid structured plan was produced live."),
    ModelRecord("google", "gemini-3.1-flash-lite", ("curator", "verifier"), U, U, U, U, U, None, CHECKED_ON,
                _GEMINI_DOCS, "Stable."),
    ModelRecord("google", "gemini-2.5-flash-lite", ("curator", "verifier"), U, U, U, U, U, None, CHECKED_ON,
                _GEMINI_DOCS, "Not deprecated; since 2026-09-18 only for users who used 2.5 models before."),
    # ---- Groq (offline auditor) ---------------------------------------------------------------------
    ModelRecord("groq", "openai/gpt-oss-120b", ("auditor",), U, U, U, X, U, None, CHECKED_ON, _GROQ_DOCS,
                "Production. Strict JSON schema listed; 'Streaming and tool use are not currently supported "
                "with Structured Outputs'."),
    ModelRecord("groq", "qwen/qwen3.6-27b", (), D, U, U, U, U, None, CHECKED_ON, _GROQ_DOCS,
                "Deprecated; shutdown 09/14/26 (free and developer tiers).", replaced_by="qwen/qwen3.8-27b"),
    ModelRecord("groq", "qwen/qwen3.8-27b", (), U, U, U, X, U, "131,072 context / 16,384 completion", CHECKED_ON,
                _GROQ_DOCS, "Preview model. Official successor of qwen3.6-27b; not configured until a "
                "compatibility test exists."),
)

REGISTRY: Dict[Tuple[str, str], ModelRecord] = {(r.provider, r.model_id): r for r in _RECORDS}


def lookup(provider: str, model_id: str,
           registry: Optional[Dict[Tuple[str, str], ModelRecord]] = None) -> Optional[ModelRecord]:
    return (REGISTRY if registry is None else registry).get((provider, model_id))


def call_time_fallbacks(role: str, candidates: Iterable[Tuple[str, str]],
                        registry: Optional[Dict[Tuple[str, str], ModelRecord]] = None) -> list:
    """The candidates that may replace the primary during a call: registered and VERIFIED for the role."""
    found = []
    for provider, model_id in candidates:
        record = lookup(provider, model_id, registry)
        if record is not None and record.compatibility(role) is V:
            found.append((provider, model_id))
    return found


# -- Summary statuses (master sprint, 2026-12-03) --------------------------------------------------------------
# The capability statuses above stay the source of truth; these summaries only aggregate them for reports.

# Provider-stated release stage, only where an official page was read on CHECKED_ON (else NOT_RECORDED).
PROVIDER_STAGE: Dict[Tuple[str, str], str] = {
    ("google", "gemini-3.8-flash"): "STABLE",
    ("google", "gemini-3.7-flash"): "DEPRECATED (auto-routed to gemini-3.8-flash)",
    ("google", "gemini-3.5-flash"): "DEPRECATED (auto-routed to gemini-3.6-flash)",
    ("groq", "openai/gpt-oss-120b"): "PRODUCTION",
    ("groq", "qwen/qwen3.6-27b"): "SHUT_DOWN (2026-09-14)",
    ("groq", "qwen/qwen3.8-27b"): "PREVIEW",
}
_CAPABILITIES = ("structured_output", "tool_calling", "structured_with_tools", "streaming")


def verification_status(record: ModelRecord, role: Optional[str] = None) -> str:
    """VERIFIED | PARTIALLY_VERIFIED | NOT_VERIFIED | UNSUPPORTED | DEPRECATED, for one role or all capabilities.

    PARTIALLY_VERIFIED: some, not all, of the relevant capabilities have project evidence. It never qualifies a
    model as a call-time fallback (call_time_fallbacks needs VERIFIED for every capability the role needs).
    """
    if record.lifecycle is D:
        return "DEPRECATED"
    names = ROLE_REQUIREMENTS.get(role, ()) if role else _CAPABILITIES
    states = [record.capability(n) for n in names]
    if role and any(s is X for s in states):
        return "UNSUPPORTED"
    verified = sum(s is V for s in states)
    if states and verified == len(states):
        return "VERIFIED"
    return "PARTIALLY_VERIFIED" if verified else "NOT_VERIFIED"


def export_registry(registry: Optional[Dict[Tuple[str, str], ModelRecord]] = None) -> list:
    """A JSON-ready view of the registry (evidence package manifest)."""
    rows = []
    for (provider, model_id), r in sorted((REGISTRY if registry is None else registry).items()):
        rows.append({
            "provider": provider, "model_id": model_id, "configured_roles": list(r.roles),
            "lifecycle": r.lifecycle.value, "provider_stage": PROVIDER_STAGE.get((provider, model_id), "NOT_RECORDED"),
            "selectable": r.selectable, "replaced_by": r.replaced_by,
            "capabilities": {n: r.capability(n).value for n in _CAPABILITIES},
            "verification_overall": verification_status(r),
            "verification_by_role": {role: verification_status(r, role) for role in ROLE_REQUIREMENTS},
            "context_limits": r.context_limits, "checked_on": r.checked_on, "evidence": r.evidence,
            "notes": r.notes,
        })
    return rows


# -- Qualification and environment admission (2026-12-05) ------------------------------------------------------
# Capability statuses (above) say what a model CAN do by documentation or evidence. Qualification says whether the
# project's Model Admission evaluation has admitted it for a role and environment. Only the owner changes a status
# to QUALIFIED_FOR_*; automation never does (monitoring only reports).

class QualificationStatus(str, Enum):
    NOT_EVALUATED = "NOT_EVALUATED"
    EVALUATION_BLOCKED = "EVALUATION_BLOCKED"          # e.g. provider quota: not a quality verdict
    QUALIFIED_FOR_STAGING = "QUALIFIED_FOR_STAGING"
    QUALIFIED_FOR_PRODUCTION = "QUALIFIED_FOR_PRODUCTION"
    REJECTED = "REJECTED"
    DEPRECATED = "DEPRECATED"


LOCAL_PROVIDERS = frozenset({"ollama"})                 # local staging runtime; never production
CLOUD_EVAL_ENV = "GOWELL_CLOUD_EVAL"                     # explicit cloud-evaluation lane in staging (default off)
ADMISSION_SCENARIOS = "live_bounded_v1 scenarios_v1.json sha256 dc7d099ea6a0686afabe2af2b942bf6f043f94ae828e4f8c1c0f1cb6e07960fa"
_EVID_1205 = "ai_service/evaluation/master_completion_2026_12_05/FINAL_EVIDENCE_PACKAGE.md section D"


@dataclass(frozen=True)
class Qualification:
    status: QualificationStatus
    evaluated_on: Optional[str]
    scenario_set: Optional[str]
    evidence: str
    note: str = ""


Q = QualificationStatus
# Keyed by (provider, model_id, role). Anything absent is NOT_EVALUATED (DEPRECATED if the record is deprecated).
QUALIFICATIONS: Dict[Tuple[str, str, str], Qualification] = {
    ("google", "gemini-3.8-flash", "planner"): Qualification(
        Q.EVALUATION_BLOCKED, "2026-12-05", ADMISSION_SCENARIOS, _EVID_1205,
        "19/42 calls; test-project quota (HTTP 429). Not a quality verdict."),
    ("google", "gemini-3.6-flash", "planner"): Qualification(
        Q.EVALUATION_BLOCKED, "2026-12-05", ADMISSION_SCENARIOS, _EVID_1205,
        "8/27 calls (quota); one no_options_despite_evidence."),
    ("google", "gemini-3.5-flash-lite", "planner"): Qualification(
        Q.REJECTED, "2026-12-05", ADMISSION_SCENARIOS, _EVID_1205,
        "KB skipped in 3 of 4 L01/L02 runs; 2 unsupported claims in its one grounded option."),
    ("groq", "openai/gpt-oss-120b", "planner"): Qualification(
        Q.REJECTED, "2026-12-03", None, _GROQ_DOCS,
        "Provider documents no structured output together with tool use (planner call shape)."),
    # 2026-12-05 local staging (Ollama 0.40.21, CPU): the factory probe passed (structured output, tool call, timeout,
    # grounded answer) but the 10-scenario graph pass was stopped by the 3 GB RAM floor after 18 requests / 21 calls
    # (travel planning failed once; no complete plan). Staging use stays allowed; never production (local).
    ("ollama", "llama3.2:1b", "planner"): Qualification(
        Q.EVALUATION_BLOCKED, "2026-12-05", "live_bounded_v1 (L01-L10), partial",
        "ai_service/evaluation/final_evidence_consolidation_2026_12_05/ollama/",
        "Resource gate stopped the graph pass; not a quality verdict. Local models are never production-admitted."),
}


def qualification(provider: str, model_id: str, role: str) -> Qualification:
    found = QUALIFICATIONS.get((provider, model_id, role))
    if found is not None:
        return found
    record = lookup(provider, model_id)
    if record is not None and record.lifecycle is D:
        return Qualification(Q.DEPRECATED, record.checked_on, None, record.evidence, record.notes)
    return Qualification(Q.NOT_EVALUATED, None, None, "no admission evaluation recorded")


def admission(environment: str, provider: str, model_id: str, role: str,
              cloud_eval: bool = False) -> Tuple[bool, str]:
    """Whether `environment` may build this model for `role` as the configured primary. (admitted, reason)

    prod     only QUALIFIED_FOR_PRODUCTION; a local provider never.
    staging  a local provider (any status but REJECTED/DEPRECATED); a cloud model only in the explicit
             evaluation lane (GOWELL_CLOUD_EVAL=1) or when QUALIFIED_FOR_STAGING / _PRODUCTION.
    dev      anything not DEPRECATED, and not REJECTED outside the evaluation lane.
    """
    status = qualification(provider, model_id, role).status
    if status is Q.DEPRECATED or (status is Q.REJECTED and not cloud_eval):
        # A REJECTED model may be re-evaluated, but only in the explicit evaluation lane.
        return False, f"{status.value} for role {role}"
    local = provider in LOCAL_PROVIDERS
    if environment == "prod":
        if local:
            return False, "a local model is never admitted in production"
        if status is not Q.QUALIFIED_FOR_PRODUCTION:
            return False, f"{status.value}: production needs QUALIFIED_FOR_PRODUCTION"
        return True, status.value
    if environment == "staging":
        if local or status in (Q.QUALIFIED_FOR_STAGING, Q.QUALIFIED_FOR_PRODUCTION):
            return True, status.value
        if cloud_eval:
            return True, f"{status.value} (cloud evaluation lane)"
        return False, f"{status.value}: a cloud model in staging needs {CLOUD_EVAL_ENV}=1 or staging qualification"
    return True, status.value


def export_qualifications() -> list:
    rows = []
    keys = {(p, m, role) for (p, m), r in REGISTRY.items() for role in r.roles} | set(QUALIFICATIONS)
    for provider, model_id, role in sorted(keys):
        q = qualification(provider, model_id, role)
        rows.append({"provider": provider, "model_id": model_id, "role": role, "status": q.status.value,
                     "evaluated_on": q.evaluated_on, "scenario_set": q.scenario_set, "evidence": q.evidence,
                     "note": q.note,
                     "admitted": {env: admission(env, provider, model_id, role)[0] for env in ("dev", "staging", "prod")}})
    return rows
