# ai_service/src/agentic/utils/models_factory.py
from __future__ import annotations
import logging
import os
from functools import lru_cache
from typing import Literal, Optional
from langchain_core.language_models import BaseChatModel
from ..config import AppConfig, ModelConfig


logger = logging.getLogger(__name__)

ModelRole = Literal["planner","curator","verifier","auditor",]

# Owner decision OD-4 (2026-11-14): the SDK never retries on its own. The retry
# budget (3 attempts in total) belongs to the graph (graph/retry_budget.py), so
# an SDK retry would multiply it. google-genai: HttpRetryOptions(attempts=1) is
# exactly one HTTP call (attempts=0 would mean its default of 5). groq/openai
# SDK: max_retries counts retries after the first call, so 0.
GEMINI_SDK_ATTEMPTS = 1
GROQ_SDK_RETRIES = 0
ModelCandidate = tuple[str, str]

# Exceptions
class ModelFactoryError(RuntimeError):
    """Raised when no configured model can be initialized."""

# Provider Loaders
def _load_gemini(model_name: str,api_key: str,*,max_output_tokens: int,
                 timeout_seconds: Optional[float] = None) -> BaseChatModel:
    """
    Construct a Google Gemini Chat model.

    Gemini 3.x models intentionally do not receive a forced
    temperature parameter.
    """
    from langchain_google_genai import (ChatGoogleGenerativeAI,)

    if not api_key:
        raise ModelFactoryError("GOOGLE_API_KEY is not configured.")

    logger.info("Initializing Gemini model: %s",model_name,)

    kwargs = _gemini_kwargs(model_name, api_key, max_output_tokens, timeout_seconds)
    testing = os.getenv("GOWELL_TESTING_CREDENTIAL_MODE") == "1"
    if testing:
        # Phase 8 WS-A: in a testing-credential process only the Developer API path is
        # allowed; refuse before construction (environment and arguments) and after it.
        from ai_service.evaluation.live_bounded_v1 import credentials
        credentials.assert_developer_api_environment(os.environ)
        credentials.assert_developer_api_kwargs(kwargs)
    model = ChatGoogleGenerativeAI(**kwargs)
    if testing:
        credentials.assert_developer_api_model(model)
    return model


def _gemini_kwargs(model_name: str, api_key: str, max_output_tokens: int,
                   timeout_seconds: Optional[float]) -> dict:
    """The Gemini constructor arguments (Developer API: no project, location or vertexai)."""
    return dict(model=model_name, google_api_key=api_key, max_output_tokens=max_output_tokens,
                max_retries=GEMINI_SDK_ATTEMPTS, timeout=timeout_seconds)

def _load_groq(model_name: str,api_key: str,*,max_output_tokens: int,
               timeout_seconds: Optional[float] = None) -> BaseChatModel:
    """
    Construct a Groq-hosted chat model.

    Groq is intentionally treated as an optional independent
    provider rather than the primary free model provider.
    """
    from langchain_groq import ChatGroq

    if not api_key:
        raise ModelFactoryError(
            "GROQ_API_KEY is not configured."
        )

    logger.info(
        "Initializing Groq model: %s",
        model_name,
    )

    return ChatGroq(
        model=model_name,
        temperature=0.1,
        max_tokens=max_output_tokens,
        groq_api_key=api_key,
        max_retries=GROQ_SDK_RETRIES,
        timeout=timeout_seconds,
    )

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _load_ollama(model_name: str, base_url: str, *, max_output_tokens: int,
                 timeout_seconds: Optional[float] = None) -> BaseChatModel:
    """Local staging runtime (2026-12-05): an Ollama model through its OpenAI-compatible endpoint.

    Uses the already-installed langchain_openai client (no new dependency, no LiteLLM). Loopback only: a
    remote URL would send prompts off the machine, so it is refused. Ollama ignores the API key; a fixed
    placeholder is sent. Nothing is downloaded here: `ollama pull <model>` is a manual, optional step.
    """
    from urllib.parse import urlparse
    from langchain_openai import ChatOpenAI

    host = urlparse(base_url or "").hostname
    if host not in LOOPBACK_HOSTS:
        raise ModelFactoryError("OLLAMA_BASE_URL must point at this machine (127.0.0.1, localhost or ::1)")
    logger.info("Initializing local Ollama model: %s", model_name)
    return ChatOpenAI(model=model_name, base_url=base_url, api_key="ollama-local", temperature=0.1,
                      max_tokens=max_output_tokens, max_retries=GROQ_SDK_RETRIES, timeout=timeout_seconds)


class ModelNotAdmittedError(ModelFactoryError):
    """The environment does not admit this primary model (model_registry.admission). Never falls back."""
    refuse_fallback = True


# Provider extension point: a new provider is one loader function plus one entry in each table (and its
# models in model_registry.py). No gateway or proxy is required.
PROVIDER_LOADERS = {"google": "_load_gemini", "groq": "_load_groq", "ollama": "_load_ollama"}
PROVIDER_KEYS = {"google": "google_api_key", "groq": "groq_api_key", "ollama": "ollama_base_url"}

# Model Specification
def _get_model_candidates(role: ModelRole,config: AppConfig) -> list[tuple[str, str]]:
    """
    Return ordered (provider, model) candidates for a role.

    Google Gemini is always preferred for the main planning/
    extraction/verification stack because the project is designed
    to minimize cost through the available Gemini free tier.

    Groq is reserved primarily for independent auditing.
    """
    models = config.models

    # 2026-12-05: a non-default provider for planner/curator/verifier is exactly one candidate (no cloud
    # fallback behind a local model, no Gemini fallback behind another provider).
    provider = getattr(models, f"{role}_provider", "google")
    if role in ("planner", "curator", "verifier") and provider != "google":
        return [(provider, getattr(models, f"{role}_primary"))]

    if role == "planner":
        return [
            ("google", models.planner_primary),
            *[
                ("google", model)
                for model in models.planner_fallbacks
            ],
        ]

    if role == "curator":
        return [
            ("google", models.curator_primary),
            *[
                ("google", model)
                for model in models.curator_fallbacks
            ],
        ]

    if role == "verifier":
        return [
            ("google", models.verifier_primary),
            *[
                ("google", model)
                for model in models.verifier_fallbacks
            ],
        ]

    if role == "auditor":
        return [
            ("groq", models.auditor_primary),
            *[
                ("groq", model)
                for model in models.auditor_fallbacks
            ],
        ]

    raise ValueError(
        f"Unsupported model role: {role}"
    )

# Provider-aware Construction
def _build_model(provider: str,model_name: str,config: AppConfig,*,role: ModelRole) -> BaseChatModel:
    """
    Build one concrete model instance.
    """
    if role == "planner":
        max_output_tokens = (config.models.planner_max_output_tokens)

    elif role == "curator":
        max_output_tokens = (config.models.curator_max_output_tokens)

    elif role == "verifier":
        max_output_tokens = (config.models.verifier_max_output_tokens)

    elif role == "auditor":
        max_output_tokens = (config.models.auditor_max_output_tokens)

    else:
        raise ValueError(f"Unsupported model role: {role}")

    loader = PROVIDER_LOADERS.get(provider)
    if loader is not None:
        # Looked up by name at call time, so tests can still replace _load_gemini / _load_groq.
        return globals()[loader](model_name, getattr(config.api, PROVIDER_KEYS[provider]),
                                 max_output_tokens=max_output_tokens,
                                 timeout_seconds=config.models.request_timeout_seconds)

    raise ModelFactoryError(
        f"Unsupported provider '{provider}' "
        f"for model '{model_name}'."
    )

class DeprecatedModelError(ModelFactoryError):
    """The requested primary model is DEPRECATED or UNSUPPORTED in the model registry."""
    refuse_fallback = True


def _registry_gate(role: ModelRole, candidates: list[ModelCandidate]) -> list[ModelCandidate]:
    """Refuse a deprecated primary; keep only registered, selectable construction-time candidates."""
    from ..model_registry import lookup

    if not candidates:
        return candidates
    (provider, model_name), rest = candidates[0], candidates[1:]
    record = lookup(provider, model_name)
    if record is not None and not record.selectable:
        hint = f"; replaced by {record.replaced_by}" if record.replaced_by else ""
        raise DeprecatedModelError(
            f"Model '{model_name}' for role '{role}' is {record.lifecycle.value} in the model registry{hint}.")
    if record is None:
        logger.warning("Model %s:%s for role %s is not in the model registry (UNVERIFIED)",
                       provider, model_name, role)
    # Environment admission (2026-12-05): production builds only QUALIFIED_FOR_PRODUCTION models, staging only
    # local models or the explicit cloud-evaluation lane; an unadmitted primary is refused, never substituted.
    from ..env import app_env
    from ..model_registry import CLOUD_EVAL_ENV, admission
    environment = app_env()
    cloud_eval = os.getenv(CLOUD_EVAL_ENV, "").strip().lower() in {"1", "true", "yes", "on"}
    admitted, reason = admission(environment, provider, model_name, role, cloud_eval=cloud_eval)
    if not admitted:
        raise ModelNotAdmittedError(
            f"Model '{provider}/{model_name}' for role '{role}' is not admitted in environment '{environment}': {reason}")
    kept = [candidates[0]]
    for provider, model_name in rest:
        record = lookup(provider, model_name)
        if record is not None and record.selectable and not admission(
                environment, provider, model_name, role, cloud_eval=cloud_eval)[0]:
            logger.warning("Skipping construction-time candidate %s:%s for role %s (not admitted in %s)",
                           provider, model_name, role, environment)
            continue
        if record is None or not record.selectable:
            logger.warning("Skipping construction-time candidate %s:%s for role %s (%s)", provider, model_name,
                           role, "not registered" if record is None else record.lifecycle.value)
            continue
        kept.append((provider, model_name))
    return kept


def build_specific_model(role: ModelRole, provider: str, model_name: str, config: AppConfig, *,
                         runtime_fallback_reason: str) -> BaseChatModel:
    """Build exactly this model for a call-time fallback attempt (no candidate list, no substitution).

    Only graph/runtime_fallback.py calls this, and only for a candidate the registry marks VERIFIED for the role.
    A failure to build raises; the caller then stays on the primary.
    """
    from ..model_registry import lookup
    record = lookup(provider, model_name)
    if record is None or not record.selectable:
        raise DeprecatedModelError(f"{provider}/{model_name} is not a selectable registered model")
    model = _build_model(provider, model_name, config, role=role)
    _attach_attribution(model, role, provider, model_name, construction_fallback=False)
    try:
        model.metadata = {**model.metadata, "gowell_runtime_fallback": True,
                          "gowell_fallback_reason": runtime_fallback_reason}
    except Exception:
        pass
    logger.warning("CALL-TIME fallback model built: role=%s provider=%s model=%s reason=%s",
                   role, provider, model_name, runtime_fallback_reason)
    return model


def attribution(role: str, provider: str, model_name: str, *, construction_fallback: bool) -> dict:
    """Run metadata that reaches every callback of this model's calls (run report attribution; no secrets)."""
    from ..model_registry import lookup
    record = lookup(provider, model_name)
    return {"gowell_role": role, "gowell_factory_provider": provider, "gowell_requested_model": model_name,
            "gowell_registry_status": record.compatibility(role).value if record else "UNREGISTERED",
            "gowell_construction_fallback": construction_fallback}


def _attach_attribution(model, role, provider, model_name, *, construction_fallback: bool) -> None:
    """Merge attribution into the model's LangChain metadata; never fails the build."""
    try:
        meta = dict(getattr(model, "metadata", None) or {})
        meta.update(attribution(role, provider, model_name, construction_fallback=construction_fallback))
        model.metadata = meta
    except Exception:  # a test double or an object without metadata: attribution is best effort
        logger.debug("Could not attach attribution metadata to %r", type(model).__name__)


PIN_MODELS_ENV = "GOWELL_PIN_MODELS"


def pinned_models() -> bool:
    """GOWELL_PIN_MODELS on: no fallback model is ever built (live evaluation)."""
    return os.getenv(PIN_MODELS_ENV, "").strip().lower() in {"1", "true", "yes", "on"}


# Public Model Router
def get_model(role: ModelRole,config: Optional[AppConfig] = None,) -> BaseChatModel:
    """
    Return the first model in the role's candidate list that can be built.

    Note: this only falls back when a model fails to *construct* (missing key,
    bad provider). A 429 or 5xx at call time is NOT handled here, and there is
    no call-time fallback anywhere: create_agent has no fallback middleware
    (graph/retry_budget.py) and a transient failure is retried on the same
    model under the graph's OD-4 budget. The call-time fallback policy and its
    blockers are in graph/fallback_policy.py.

    Registry gate (model_registry.py, 2026-12-03): a DEPRECATED or UNSUPPORTED
    primary is refused (no silent substitution: the requested model must stay
    the attributable one), and a construction-time candidate is used only if
    it is registered and selectable. An unregistered primary (an environment
    override) is allowed and logged as UNVERIFIED.
    """
    if config is None:
        config = AppConfig.from_env()

    candidates = _get_model_candidates(role,config,)
    if pinned_models():
        # Bounded live evaluation: exactly the configured primary model per
        # role, so every result is attributable to one model (no fallback).
        candidates = candidates[:1]
    candidates = _registry_gate(role, candidates)

    errors: list[str] = []

    for index, (provider, model_name) in enumerate(candidates):
        try:
            model = _build_model(provider,model_name,config,role=role,)

            logger.info(
                "Selected model: role=%s provider=%s model=%s%s",
                role,
                provider,
                model_name,
                "" if index == 0 else " (CONSTRUCTION-TIME fallback: the primary could not be built; "
                                      "this is not a call-time fallback)",
            )
            _attach_attribution(model, role, provider, model_name, construction_fallback=index > 0)

            return model

        except Exception as exc:
            if getattr(exc, "refuse_fallback", False):
                # A testing-credential / backend refusal: fail closed, never try another model.
                raise
            error = (
                f"{provider}:{model_name} -> "
                f"{type(exc).__name__}: {exc}"
            )

            errors.append(error)

            logger.warning(
                "Model unavailable: %s",
                error,
            )

    raise ModelFactoryError(
        f"No available model for role '{role}'. "
        f"Attempts: {' | '.join(errors)}"
    )

# Backwards-Compatible Factory Wrappers
@lru_cache(maxsize=1)
def get_gemini_planner() -> BaseChatModel:
    """
    Backwards-compatible wrapper for legacy code.

    New code must use:
        get_model("planner", config)
    """
    config = AppConfig.from_env()

    return get_model("planner",config)

@lru_cache(maxsize=1)
def get_curator_model() -> BaseChatModel:
    """
    Return the model dedicated to data curation/extraction.
    """
    config = AppConfig.from_env()

    return get_model("curator",config)

@lru_cache(maxsize=1)
def get_verifier_model() -> BaseChatModel:
    """
    Return the low-cost verification model.
    """
    config = AppConfig.from_env()

    return get_model("verifier",config)

@lru_cache(maxsize=1)
def get_auditor_model() -> Optional[BaseChatModel]:
    """
    Return the independent auditor model.

    Auditor availability is optional.

    If Groq credentials are not configured, return None instead
    of crashing the entire application. This preserves the
    existing evaluator behaviour.
    """
    config = AppConfig.from_env()

    if not config.api.groq_api_key:
        logger.warning(
            "GROQ_API_KEY not configured; "
            "independent auditor is disabled."
        )

        return None

    try:
        return get_model("auditor",config)

    except ModelFactoryError as exc:
        logger.error(
            "Auditor model unavailable: %s",
            exc,
        )

        return None

# Factory Cache Management
def clear_model_caches() -> None:
    """
    Clear cached model instances.

    Useful for:
    - pytest
    - model switching experiments
    - runtime configuration tests
    """
    get_gemini_planner.cache_clear()
    get_curator_model.cache_clear()
    get_verifier_model.cache_clear()
    get_auditor_model.cache_clear()

    logger.info("Cleared all cached model instances.")
