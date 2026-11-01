# ai_service/src/agentic/utils/models_factory.py
from __future__ import annotations
import logging
from functools import lru_cache
from typing import Literal, Optional
from dotenv import load_dotenv
from langchain_core.language_models import BaseChatModel
from ..config import AppConfig, ModelConfig

load_dotenv()

logger = logging.getLogger(__name__)

ModelRole = Literal["planner","curator","verifier","auditor",]
ModelCandidate = tuple[str, str]

# Exceptions
class ModelFactoryError(RuntimeError):
    """Raised when no configured model can be initialized."""

# Provider Loaders
def _load_gemini(model_name: str,api_key: str,*,max_output_tokens: int) -> BaseChatModel:
    """
    Construct a Google Gemini Chat model.

    Gemini 3.x models intentionally do not receive a forced
    temperature parameter.
    """
    from langchain_google_genai import (ChatGoogleGenerativeAI,)

    if not api_key:
        raise ModelFactoryError("GOOGLE_API_KEY is not configured.")

    logger.info("Initializing Gemini model: %s",model_name,)

    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        max_output_tokens=max_output_tokens,
    )

def _load_groq(model_name: str,api_key: str,*,max_output_tokens: int) -> BaseChatModel:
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
    )

def _load_openrouter(model_name: str,api_key: str,*,max_output_tokens: int) -> BaseChatModel:
    """
    Construct an OpenRouter-compatible chat model.

    This remains optional. It is not required by the default
    configuration and is only used when explicitly configured.
    """
    from langchain_openai import ChatOpenAI

    if not api_key:
        raise ModelFactoryError("OPENROUTER_API_KEY is not configured.")

    logger.info(
        "Initializing OpenRouter model: %s",
        model_name,
    )

    return ChatOpenAI(
        model=model_name,
        api_key=api_key,
        base_url="https://openrouter.ai/api/v1",
        max_tokens=max_output_tokens,
        temperature=0.1,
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
        return _load_gemini(model_name,config.api.google_api_key,max_output_tokens=max_output_tokens,)

    if provider == "groq":
        return _load_groq(model_name,config.api.groq_api_key,max_output_tokens=max_output_tokens,)

    if provider == "openrouter":
        return _load_openrouter(model_name,config.api.openrouter_api_key,max_output_tokens=max_output_tokens,)

    raise ModelFactoryError(
        f"Unsupported provider '{provider}' "
        f"for model '{model_name}'."
    )

# Public Model Router
def get_model(role: ModelRole,config: Optional[AppConfig] = None,) -> BaseChatModel:
    """
    Return the best available configured model for a role.

    Model initialization falls back through the configured
    candidate list. Runtime request failures are not silently
    switched here.
    """
    if config is None:
        config = AppConfig.from_env()

    candidates = _get_model_candidates(role,config,)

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
            error = (
                f"{provider}:{model_name} -> "
                f"{type(exc).__name__}: {exc}"
            )

            errors.append(error)

            logger.warning(
                "Model unavailable: %s",
                error,
            )

    # Optional OpenRouter emergency fallback

    if (role in {"planner", "curator", "verifier"} and config.api.openrouter_api_key and config.models.openrouter_fallback_model):
        try:
            model_name = (config.models.openrouter_fallback_model)

            model = _build_model("openrouter",model_name,config,role=role,)

            logger.warning(
                "Using OpenRouter emergency fallback: "
                "role=%s model=%s",
                role,
                model_name,
            )

            return model

        except Exception as exc:
            errors.append(
                "openrouter:"
                f"{config.models.openrouter_fallback_model}"
                f" -> {type(exc).__name__}: {exc}"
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
