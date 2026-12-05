# ai_service/src/agentic/config.py
from __future__ import annotations
import hashlib
import logging
import math
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .env import app_env, isolated_mode_active

CURRENT_DIR = Path(__file__).parent
PROJECT_ROOT = CURRENT_DIR.parent.parent.parent
REQUIRED_MSG = "Must be provided"

# Provisional default for VERIFIER_TIMEOUT_SECONDS (P0-1 Q2).
DEFAULT_VERIFIER_TIMEOUT_SECONDS = 60.0


def _seconds_from_env(name: str, default: float) -> float:
    """A duration in seconds from the environment, or `default` when unset.

    Anything that is not a finite number greater than zero (text, an empty
    value, 0, a negative number, NaN, Infinity) raises ValueError, so a bad
    value stops the service at startup instead of disabling the limit.
    """
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{name} must be a number of seconds, got {raw!r}") from None
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a finite number of seconds greater than 0, got {raw!r}")
    return value


DEMO_MODE_ENV = "GOCARE_DEMO_MODE"
_DEMO_ON = {"1", "true", "yes", "on"}
_DEMO_OFF = {"", "0", "false", "no", "off"}


def demo_mode_from_env() -> bool:
    """GOCARE_DEMO_MODE as a strict on/off switch (E-5.0).

    Unset or an explicit "off" value is off. Anything that is neither on nor
    off raises ValueError, so a mistyped value stops the service at startup
    instead of silently choosing a mode.
    """
    raw = os.getenv(DEMO_MODE_ENV)
    value = (raw or "").strip().lower()
    if value in _DEMO_ON:
        return True
    if value in _DEMO_OFF:
        return False
    raise ValueError(f"{DEMO_MODE_ENV} must be one of 1/true/yes/on or 0/false/no/off, got {raw!r}")


logger = logging.getLogger(__name__)

# Prompt Configuration
@dataclass
class PromptConfig:
    """
    Experiment-layer prompt configuration.

    Responsibilities:
    - Resolve versioned prompt files.
    - Cache loaded prompt contents.
    - Validate that prompts exist and are not empty.
    - Provide a stable prompt hash for observability/evaluation.
    """

    base_dir: Path = CURRENT_DIR / "prompt"
    version: str = "default"

    _cache: Dict[str, str] = field(default_factory=dict,init=False,repr=False)

    def get_prompt_path(self, agent_name: str) -> Path:
        """
        Return the path of the configured prompt version.
        """
        suffix = "" if self.version == "default" else f"_{self.version}"
        filename = f"{agent_name}_prompt{suffix}.txt"
        return self.base_dir / filename

    def list_versions(self, agent_name: str) -> List[str]:
        """
        Return all available prompt versions for an agent.
        """
        versions: List[str] = []

        for path in self.base_dir.glob(f"{agent_name}_prompt*.txt"):
            version = (path.stem.replace(f"{agent_name}_prompt", "").strip("_")or "default")
            versions.append(version)

        return sorted(set(versions))

    def load_prompt(self, agent_name: str) -> str:
        """
        Load and cache a prompt.
        Raises:
            FileNotFoundError: If the requested prompt does not exist.
            ValueError: If the prompt exists but is empty.
        """
        cache_key = f"{agent_name}:{self.version}"

        if cache_key in self._cache:
            return self._cache[cache_key]

        path = self.get_prompt_path(agent_name)

        if not path.exists():
            available = self.list_versions(agent_name)

            raise FileNotFoundError(
                f"Prompt not found: {path}\n"
                f"Available versions for '{agent_name}': {available}"
            )

        content = path.read_text(encoding="utf-8")

        if not content.strip():
            raise ValueError(f"Prompt file is empty: {path}")

        self._cache[cache_key] = content

        logger.info(
            "Loaded prompt: agent=%s version=%s",
            agent_name,
            self.version,
        )
        return content

    def get_prompt_hash(self, agent_name: str) -> str:
        """
        Return a short stable hash of the loaded prompt.
        Useful for LangSmith/evaluation metadata.
        """
        content = self.load_prompt(agent_name)

        return hashlib.md5(content.encode("utf-8")).hexdigest()[:8]

# Storage Configuration
@dataclass
class StorageConfig:
    """
    Storage and database path configuration.
    """
    data_dir: Path = PROJECT_ROOT / "ai_service" / "src" / "data"
    db_dir: Path = PROJECT_ROOT / "ai_service" / "src" / "db"

    postgres_uri: str = ""

    medical_rag_db: Path = field(init=False)
    chroma_vector_store: Path = field(init=False)
    pending_review_file: Path = field(init=False)
    users_db_file: Path = field(init=False)

    def __post_init__(self) -> None:
        self.medical_rag_db = self.db_dir / "medical_rag.db"
        self.chroma_vector_store = self.db_dir / "chroma_vector_store"
        self.pending_review_file = self.data_dir / "pending_review.json"
        self.users_db_file = self.db_dir / "users.json"

    def ensure_directories(self) -> None:
        """
        Create application storage directories if required.
        """
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_dir.mkdir(parents=True, exist_ok=True)

# API Keys
class APIKeysConfig(BaseSettings):
    """
    External service credentials.
    Google Gemini is required for the default LLM stack.
    Groq is optional because it is primarily used as an
    independent auditor/fallback provider.
    Search/travel integrations remain optional at object
    construction time so that unit tests and components that
    do not use those tools can still initialize AppConfig.
    """
    # repr=False: a repr of the config (debug print, traceback) never shows a credential.
    google_api_key: str = Field(default="",alias="GOOGLE_API_KEY",repr=False)
    groq_api_key: str = Field(default="",alias="GROQ_API_KEY",repr=False)
    serper_api_key: str = Field(default="",alias="SERPER_API_KEY",repr=False)
    rapid_api_key: str = Field(default="",alias="RAPID_API_KEY",repr=False)
    skyscanner_cookie: str = Field(default="",alias="SKYSCANNER_COOKIE",repr=False)
    # Local staging runtime (2026-12-05): an Ollama OpenAI-compatible endpoint. Not a credential; loopback only.
    ollama_base_url: str = Field(default="http://127.0.0.1:11434/v1",alias="OLLAMA_BASE_URL")
    model_config = SettingsConfigDict(env_file=".env",extra="ignore",populate_by_name=True)

MODEL_PROVIDERS = ("google", "groq", "ollama")


def _provider_from_env(name: str, default: str) -> str:
    """A known provider key, or ValueError (fail closed: a typo never selects another provider)."""
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    if raw not in MODEL_PROVIDERS:
        raise ValueError(f"{name} must be one of {', '.join(MODEL_PROVIDERS)}")
    return raw


# Model Configuration
@dataclass
class ModelConfig:
    """
    Centralized LLM configuration.
    The system deliberately separates models by responsibility.
    Planner:
        Strong agentic model for multi-step planning/tool use.
    Curator:
        Cheaper/high-throughput model for extraction and
        structured data processing.
    Verifier:
        Low-cost model for consistency/QA checks.
    Auditor:
        Independent provider/model where possible, so the
        evaluator is not identical to the primary planner.
    IMPORTANT:
        Model names can be overridden through environment
        variables without changing application code.
    """
    # Primary Gemini models. Model statuses and evidence: model_registry.py.
    # 2026-12-03: gemini-3.7-flash and gemini-3.5-flash are deprecated (Gemini changelog 2026-10-08; requests
    # were auto-routed to gemini-3.8-flash / gemini-3.6-flash). The planner default now names the model that
    # actually served those requests; it is UNVERIFIED for the planner call shape (never called by the project).
    planner_primary: str = "gemini-3.8-flash"
    planner_fallbacks: List[str] = field(default_factory=lambda: ["gemini-3.6-flash","gemini-3.5-flash-lite"])
    curator_primary: str = "gemini-3.5-flash-lite"
    curator_fallbacks: List[str] = field(default_factory=lambda: ["gemini-3.1-flash-lite","gemini-2.5-flash-lite"])
    verifier_primary: str = "gemini-3.5-flash-lite"
    verifier_fallbacks: List[str] = field(default_factory=lambda: ["gemini-3.1-flash-lite","gemini-2.5-flash-lite"])

    # Independent auditor
    auditor_primary: str = "openai/gpt-oss-120b"
    # qwen/qwen3.6-27b was shut down on Groq (2026-09-14). Its successor qwen/qwen3.8-27b is a Preview model
    # with no project compatibility evidence, so no auditor fallback is configured (fail safe: the auditor is
    # optional and offline).
    auditor_fallbacks: List[str] = field(default_factory=list)

    # Provider per role (2026-12-05): "google" (default), "groq" or "ollama" (local staging runtime).
    # A non-default provider has no fallback list: the configured model is used or the build fails.
    planner_provider: str = "google"
    curator_provider: str = "google"
    verifier_provider: str = "google"


    # Generation limits
    planner_max_output_tokens: int = 8192
    curator_max_output_tokens: int = 8192
    verifier_max_output_tokens: int = 4096
    auditor_max_output_tokens: int = 4096

    # Timeouts / retry
    request_timeout_seconds: float = 90.0
    max_retries_per_model: int = 1
    # Overall limit on one verifier call, any SDK-level retries included
    # (VERIFIER_TIMEOUT_SECONDS, P0-1 Q2). Provisional default.
    verifier_timeout_seconds: float = DEFAULT_VERIFIER_TIMEOUT_SECONDS

    # Agent execution limits
    planner_run_limit: int = 10
    planner_thread_limit: int = 50
    verifier_run_limit: int = 3
    verifier_thread_limit: int = 10

    # Summarization
    enable_summarization: bool = True
    planner_summary_trigger_tokens: int = 10000
    planner_summary_keep_messages: int = 20
    verifier_summary_trigger_tokens: int = 8000
    verifier_summary_keep_messages: int = 16

    @classmethod
    def from_env(cls) -> "ModelConfig":
        """
        Build ModelConfig using environment overrides.
        This keeps model selection out of individual agents.
        """
        config = cls()

        config.planner_primary = os.getenv("PLANNER_MODEL",config.planner_primary)
        config.curator_primary = os.getenv("CURATOR_MODEL",config.curator_primary)
        config.verifier_primary = os.getenv("VERIFIER_MODEL",config.verifier_primary)
        config.auditor_primary = os.getenv("AUDITOR_MODEL",config.auditor_primary)
        config.planner_provider = _provider_from_env("PLANNER_PROVIDER", config.planner_provider)
        config.curator_provider = _provider_from_env("CURATOR_PROVIDER", config.curator_provider)
        config.verifier_provider = _provider_from_env("VERIFIER_PROVIDER", config.verifier_provider)
        config.planner_max_output_tokens = int(os.getenv("PLANNER_MAX_OUTPUT_TOKENS",config.planner_max_output_tokens))
        config.curator_max_output_tokens = int(os.getenv("CURATOR_MAX_OUTPUT_TOKENS",config.curator_max_output_tokens))
        config.verifier_max_output_tokens = int(os.getenv("VERIFIER_MAX_OUTPUT_TOKENS",config.verifier_max_output_tokens))
        config.auditor_max_output_tokens = int(os.getenv("AUDITOR_MAX_OUTPUT_TOKENS",config.auditor_max_output_tokens))
        config.request_timeout_seconds = float(os.getenv("MODEL_REQUEST_TIMEOUT",config.request_timeout_seconds))
        config.max_retries_per_model = int(os.getenv("MODEL_MAX_RETRIES",config.max_retries_per_model))
        config.verifier_timeout_seconds = _seconds_from_env("VERIFIER_TIMEOUT_SECONDS", config.verifier_timeout_seconds)
        config.enable_summarization = (os.getenv("ENABLE_MODEL_SUMMARIZATION",str(config.enable_summarization)).lower()in {"1", "true", "yes", "on"})

        return config

# Domain Configuration
@dataclass
class DomainConfig:
    """
    Domain-specific business rules and deterministic constants.
    """

    default_recovery_days: int = 21
    local_transport_daily_cost_usd: float = 20.0

    banned_keywords: List[str] = field(default_factory=lambda: ["organ trade","buy kidney","sell kidney","illegal drug","suicide","euthanasia"])

    @property
    def dynamic_default_date(self) -> str:
        """
        Return the default future planning date.
        """
        return (
            datetime.now() + timedelta(days=30)
        ).strftime("%Y-%m-%d")

# Application Configuration
@dataclass
class AppConfig:
    """
    Application-wide configuration.

    Architecture:

        .env
        ↓
        AppConfig
        ├── api
        ├── models
        ├── storage
        ├── prompts
        └── domain

    Agents and tools should consume AppConfig rather than
    independently reading environment variables.
    """

    environment: str = "dev"
    # E-5.0: GOCARE_DEMO_MODE replaces all four model calls with scripted
    # synthetic agents (ai_service/src/agentic/demo). Off unless set explicitly.
    demo_mode: bool = False
    # Medical KB retrieval strategy, GOWELL_KB_RETRIEVAL (bm25 | keyword | dense | hybrid). Default BM25 by owner
    # decision 2026-12-02 (kb_retrieval.DEFAULT_STRATEGY); keyword = explicit override / rollback.
    kb_retrieval: str = "bm25"
    # Opt-in KB retrieval tracing, GOWELL_KB_TRACE (off | fingerprint | terms). Off unless set; never raw input.
    kb_trace: str = "off"

    storage: StorageConfig = field(default_factory=StorageConfig)
    api: APIKeysConfig = field(default_factory=APIKeysConfig)
    models: ModelConfig = field(default_factory=ModelConfig)
    domain: DomainConfig = field(default_factory=DomainConfig)
    prompts: PromptConfig = field(default_factory=PromptConfig)

    @classmethod
    def from_env(cls) -> "AppConfig":
        """
        Build the complete application configuration from
        environment variables.
        """
        # WS-10: in isolated testing mode the .env file is never parsed here either.
        # The credentials object is passed in, not assigned afterwards: cls() alone would
        # run the `api` default_factory (APIKeysConfig() with env_file=".env") and parse
        # the working-directory .env before the isolated choice was applied (test I6).
        config = cls(api=APIKeysConfig(_env_file=None) if isolated_mode_active() else APIKeysConfig())

        config.environment = app_env()
        config.demo_mode = demo_mode_from_env()
        from ai_service.src.agentic.tools.kb_retrieval import strategy_from_env, trace_mode_from_env
        config.kb_retrieval = strategy_from_env()
        config.kb_trace = trace_mode_from_env()
        config.storage.postgres_uri = os.getenv("POSTGRES_URI","")
        config.prompts.version = os.getenv("PROMPT_VERSION","default")
        config.models = ModelConfig.from_env()

        return config

    def validate(self,*,require_postgres: bool = False,require_search: bool = False,require_groq: bool = False) -> None:
        """
        Validate configuration according to application context.

        Validation is intentionally capability-based instead of
        requiring every API key at startup.

        This prevents unrelated unit tests/components from failing
        merely because a service they do not use is not configured.
        """
        missing: List[str] = []

        # E-5B B1: demo mode builds no model (all four calls are scripted), so it
        # needs no Google key. Live mode keeps requiring it while any graph role uses Google
        # (2026-12-05: a staging run with every role on a local Ollama model needs no cloud key).
        google_roles = {self.models.planner_provider, self.models.curator_provider, self.models.verifier_provider}
        if not self.demo_mode and "google" in google_roles and not self.api.google_api_key:
            missing.append("GOOGLE_API_KEY")

        if require_postgres and not self.storage.postgres_uri:
            missing.append("POSTGRES_URI")

        if require_search and not self.api.serper_api_key:
            missing.append("SERPER_API_KEY")

        if require_groq and not self.api.groq_api_key:
            missing.append("GROQ_API_KEY")

        if not self.prompts.version:
            missing.append("PROMPT_VERSION")

        if missing:
            raise ValueError(
                "Missing required configuration: "
                + ", ".join(missing)
            )

        self.storage.ensure_directories()

    def has_google(self) -> bool:
        """Return whether Gemini credentials are configured."""
        return bool(self.api.google_api_key)

    def has_groq(self) -> bool:
        """Return whether Groq credentials are configured."""
        return bool(self.api.groq_api_key)
