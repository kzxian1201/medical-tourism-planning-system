# ai_service/src/agentic/runtime_profile.py
"""Runtime profiles: one validated name over the switches that already exist (2026-12-05, unified evaluation sprint).

Nothing here is a new registry. Each lifecycle dimension is read from its existing source of truth:

  dataset  data_governance dispositions and the runtime register (only LIVE_APPROVED records reach runtime reads;
           STAGED_EVALUATION_ONLY corpora are reachable only by evaluation runners that build their own KB)
  model    config providers + model_registry qualifications:
             SCRIPTED            demo mode (scripted agents; a replay, never live reasoning)
             LOCAL_STAGED        a local provider (Ollama); never production
             HOSTED_EVALUATION   a hosted model not QUALIFIED_FOR_PRODUCTION (evaluation evidence only)
             PRODUCTION_APPROVED QUALIFIED_FOR_PRODUCTION (set by the owner only; none today)
  tools    async_http's EXTERNAL_TOOLS switch:
             MOCK          every outbound tool request refused (typed "unavailable" results; tests inject fixtures)
             SANDBOX       no adapter has a sandbox endpoint; this state is never reported (documented gap)
             LIVE_APPROVED EXTERNAL_TOOLS=live with an explicit host allow-list

``GOWELL_RUNTIME_PROFILE`` names the intended profile. Unset keeps today's behaviour (profile UNSPECIFIED; every
existing gate still applies). Set, it must be one of PROFILES and the actual configuration must satisfy that
profile's rules, or start-up stops (fail closed). A profile never grants anything: it only refuses combinations.
``describe`` gives the identity for logs, /health and evaluation manifests: no keys, URIs, paths or hosts.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Mapping, Optional

PROFILE_ENV = "GOWELL_RUNTIME_PROFILE"
UNSPECIFIED = "UNSPECIFIED"
OFFLINE_EVALUATION = "OFFLINE_EVALUATION"
LIVE_MODEL_EVALUATION = "LIVE_MODEL_EVALUATION"
LIVE_TOOL_EVALUATION = "LIVE_TOOL_EVALUATION"
WHOLE_SYSTEM_EVALUATION = "WHOLE_SYSTEM_EVALUATION"
PROFILES = (OFFLINE_EVALUATION, LIVE_MODEL_EVALUATION, LIVE_TOOL_EVALUATION, WHOLE_SYSTEM_EVALUATION)

SCRIPTED, LOCAL_STAGED, HOSTED_EVALUATION, PRODUCTION_APPROVED = (
    "SCRIPTED", "LOCAL_STAGED", "HOSTED_EVALUATION", "PRODUCTION_APPROVED")
MOCK, SANDBOX, TOOLS_LIVE_APPROVED = "MOCK", "SANDBOX", "LIVE_APPROVED"
ROLES = ("planner", "curator", "verifier")
EXECUTION = {SCRIPTED: "scripted_replay", LOCAL_STAGED: "local_model", HOSTED_EVALUATION: "hosted_model",
             PRODUCTION_APPROVED: "hosted_model"}


class RuntimeProfileError(ValueError):
    """The named runtime profile is unknown, or the configuration violates it. Start-up stops."""


@dataclass(frozen=True)
class RuntimeIdentity:
    profile: str
    environment: str
    execution: str                       # scripted_replay | local_model | hosted_model | mixed
    model_states: Dict[str, str]          # role -> SCRIPTED / LOCAL_STAGED / HOSTED_EVALUATION / PRODUCTION_APPROVED
    tool_state: str                       # MOCK | LIVE_APPROVED
    dataset_live_approved: Optional[int]  # register count; None when the register is unreadable
    cost_guard: bool
    durable_sessions: bool
    violations: List[str] = field(default_factory=list)

    def public(self) -> Dict[str, Any]:
        """The /health subset: fixed vocabulary only."""
        return {"profile": self.profile, "execution": self.execution, "tools": self.tool_state.lower()}

    def manifest(self) -> Dict[str, Any]:
        return asdict(self)


def _model_state(config: Any, role: str) -> str:
    from . import model_registry as mr
    if getattr(config, "demo_mode", False):
        return SCRIPTED
    models = config.models
    provider = getattr(models, f"{role}_provider", "google")
    if provider in mr.LOCAL_PROVIDERS:
        return LOCAL_STAGED
    status = mr.qualification(provider, getattr(models, f"{role}_primary", ""), role).status
    return PRODUCTION_APPROVED if status is mr.QualificationStatus.QUALIFIED_FOR_PRODUCTION else HOSTED_EVALUATION


def _live_approved_count() -> Optional[int]:
    from .policies import data_governance as dg
    try:
        value = json.loads(dg.REGISTER_PATH.read_text(encoding="utf-8"))["lifecycle"]["live_approved_records"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def resolve(config: Any, environ: Optional[Mapping[str, str]] = None) -> RuntimeIdentity:
    """The runtime identity and the rule violations for the named profile (does not raise)."""
    from .env import app_env
    from .tools import async_http
    env = os.environ if environ is None else environ
    raw = (env.get(PROFILE_ENV) or "").strip()
    profile = raw.upper() if raw else UNSPECIFIED
    states = {role: _model_state(config, role) for role in ROLES}
    kinds = {EXECUTION[s] for s in states.values()}
    execution = kinds.pop() if len(kinds) == 1 else "mixed"
    live_tools = (env.get(async_http.EXTERNAL_TOOLS_ENV) or "").strip().lower() == "live" and bool(
        [h for h in (env.get(async_http.EXTERNAL_TOOLS_ALLOW_ENV) or "").split(",") if h.strip()])
    tool_state = TOOLS_LIVE_APPROVED if live_tools else MOCK
    environment = app_env()
    identity_kwargs = dict(
        profile=profile, environment=environment, execution=execution, model_states=states, tool_state=tool_state,
        dataset_live_approved=_live_approved_count(),
        cost_guard=bool((env.get("GOWELL_MAX_COST") or "").strip()),
        durable_sessions=bool(getattr(getattr(config, "storage", None), "postgres_uri", "")))
    checks = {k: v for k, v in identity_kwargs.items() if k != "profile"}
    return RuntimeIdentity(violations=_violations(profile, env, **checks), **identity_kwargs)


def _violations(profile: str, env: Mapping[str, str], *, environment: str, execution: str,
                model_states: Dict[str, str], tool_state: str, dataset_live_approved: Optional[int],
                cost_guard: bool, durable_sessions: bool, **_: Any) -> List[str]:
    if profile == UNSPECIFIED:
        return []
    if profile not in PROFILES:
        return [f"unknown runtime profile {profile!r}; use one of {', '.join(PROFILES)}"]
    out: List[str] = []
    if environment == "prod":
        out.append("evaluation profiles never run in the prod environment")
    hosted = any(s in (HOSTED_EVALUATION, PRODUCTION_APPROVED) for s in model_states.values())
    if profile == OFFLINE_EVALUATION:
        if hosted:
            out.append("OFFLINE_EVALUATION allows only scripted or local models (a hosted model is configured)")
        if tool_state != MOCK:
            out.append("OFFLINE_EVALUATION requires mock tools (EXTERNAL_TOOLS is live)")
    elif profile == LIVE_MODEL_EVALUATION:
        if execution != "hosted_model":
            out.append("LIVE_MODEL_EVALUATION requires a hosted model for every role (not demo, not local)")
        if (env.get("GOWELL_CLOUD_EVAL") or "").strip() != "1" or (env.get("GOWELL_LIVE_EVAL") or "").strip() != "1":
            out.append("LIVE_MODEL_EVALUATION runs only inside the authorised evaluation lane "
                       "(GOWELL_LIVE_EVAL=1 and GOWELL_CLOUD_EVAL=1, set by the live harness)")
        if not cost_guard:
            out.append("LIVE_MODEL_EVALUATION requires a cost cap (GOWELL_MAX_COST)")
        if tool_state != MOCK:
            out.append("LIVE_MODEL_EVALUATION uses mock tools (no sandbox adapter exists; live tools are a "
                       "separate profile)")
    elif profile == LIVE_TOOL_EVALUATION:
        if tool_state != TOOLS_LIVE_APPROVED:
            out.append("LIVE_TOOL_EVALUATION requires EXTERNAL_TOOLS=live with an explicit host allow-list")
        if not dataset_live_approved:
            out.append("LIVE_TOOL_EVALUATION requires at least one LIVE_APPROVED dataset record (register: "
                       f"{dataset_live_approved})")
        if not all(s == PRODUCTION_APPROVED for s in model_states.values()):
            out.append("LIVE_TOOL_EVALUATION requires an approved model profile (QUALIFIED_FOR_PRODUCTION; none is)")
        if not cost_guard:
            out.append("LIVE_TOOL_EVALUATION requires a cost cap (GOWELL_MAX_COST)")
    elif profile == WHOLE_SYSTEM_EVALUATION:
        if not durable_sessions:
            out.append("WHOLE_SYSTEM_EVALUATION requires an isolated test database (POSTGRES_URI)")
        if tool_state != MOCK and not dataset_live_approved:
            out.append("WHOLE_SYSTEM_EVALUATION with live tools also needs LIVE_TOOL_EVALUATION's conditions")
        if hosted and not cost_guard:
            out.append("WHOLE_SYSTEM_EVALUATION with a hosted model requires a cost cap (GOWELL_MAX_COST)")
    return out


def validate(config: Any, environ: Optional[Mapping[str, str]] = None) -> RuntimeIdentity:
    """resolve(), raising RuntimeProfileError on any violation (start-up calls this)."""
    identity = resolve(config, environ)
    if identity.violations:
        raise RuntimeProfileError("; ".join(identity.violations))
    return identity
