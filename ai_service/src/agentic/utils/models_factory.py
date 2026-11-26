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

    if provider == "google":
        return _load_gemini(model_name,config.api.google_api_key,max_output_tokens=max_output_tokens,
                            timeout_seconds=config.models.request_timeout_seconds)

    if provider == "groq":
        return _load_groq(model_name,config.api.groq_api_key,max_output_tokens=max_output_tokens,
                          timeout_seconds=config.models.request_timeout_seconds)

    raise ModelFactoryError(
        f"Unsupported provider '{provider}' "
        f"for model '{model_name}'."
    )

PIN_MODELS_ENV = "GOWELL_PIN_MODELS"


def pinned_models() -> bool:
    """GOWELL_PIN_MODELS on: no fallback model is ever built (live evaluation)."""
    return os.getenv(PIN_MODELS_ENV, "").strip().lower() in {"1", "true", "yes", "on"}


# Public Model Router
def get_model(role: ModelRole,config: Optional[AppConfig] = None,) -> BaseChatModel:
    """
    Return the first model in the role's candidate list that can be built.

    Note: this only falls back when a model fails to *construct* (missing key,
    bad provider). A 429 or 5xx at call time is not handled here; runtime
    fallback is done with LangChain's fallback middleware instead.
    """
    if config is None:
        config = AppConfig.from_env()

    candidates = _get_model_candidates(role,config,)
    if pinned_models():
        # Bounded live evaluation: exactly the configured primary model per
        # role, so every result is attributable to one model (no fallback).
        candidates = candidates[:1]

    errors: list[str] = []

    for provider, model_name in candidates:
        try:
            model = _build_model(provider,model_name,config,role=role,)

            logger.info(
                "Selected model: role=%s provider=%s model=%s",
                role,
                provider,
                model_name,
            )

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
