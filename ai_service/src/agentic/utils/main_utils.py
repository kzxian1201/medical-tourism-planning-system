# ai_service/src/agentic/utils/main_utils.py
from __future__ import annotations
import logging
import re
import sys
import warnings
from typing import Optional
from dotenv import load_dotenv
from proto.marshal.rules import enums
from ..exception import CustomException

load_dotenv()

logger = logging.getLogger(__name__)

# Environment Helpers
def get_environment_variable(name: str,default: Optional[str] = None) -> Optional[str]:
    """
    Return an environment variable after loading .env.

    This helper intentionally does not raise during module import.
    Configuration validation belongs to AppConfig.validate().
    """
    import os

    value = os.getenv(name)

    if value is None or not value.strip():
        return default

    return value

# Legacy-Compatible Model Loader
class LoadModel:
    """
    Legacy-compatible model loader.

    This class is retained only for compatibility with older
    modules and tests.

    New Agentic code must use:

        agentic.utils.models_factory.get_model()

    Do not introduce new dependencies on this class.
    """
    @classmethod
    def load_llm_model(cls,model_name: str = "gemini-3.7-flash",temperature: Optional[float] = None,max_output_tokens: int = 8192):
        """
        Load a Gemini model for legacy callers.

        This method is intentionally retained as a compatibility
        boundary. New code should use the centralized model factory.
        """

        logger.warning(
            "LoadModel.load_llm_model() is a legacy compatibility "
            "API. New code should use models_factory.get_model()."
        )

        try:
            from langchain_google_genai import (ChatGoogleGenerativeAI,)

            api_key = get_environment_variable("GOOGLE_API_KEY")

            if not api_key:
                raise CustomException(sys,ValueError("GOOGLE_API_KEY is not configured."),)

            kwargs = {
                "model": model_name,
                "google_api_key": api_key,
                "max_output_tokens": max_output_tokens,
            }

            if (temperature is not None and not model_name.startswith("gemini-3.")):
                kwargs["temperature"] = temperature

            return ChatGoogleGenerativeAI(**kwargs)

        except CustomException:
            raise

        except Exception as exc:
            logger.exception("Failed to load legacy model '%s'.",model_name,)

            raise CustomException(sys,exc) from exc

# Prompt Formatting Helpers
def escape_braces_except_placeholders(s: str) -> str:
    """
    Escape literal braces while preserving simple format
    placeholders such as {category} or {web_text}.

    Example:
        {"name": "{name}"}

    becomes:
        {{"name": "{name}"}}
    """
    placeholder_pattern = re.compile(
        r"\{[a-zA-Z0-9_]+\}"
    )

    result = []
    last_index = 0

    for match in placeholder_pattern.finditer(s):
        start, end = match.span()

        segment = s[last_index:start]

        segment_escaped = (segment.replace("{", "{{").replace("}", "}}"))

        result.append(segment_escaped)
        result.append(match.group(0))

        last_index = end

    tail_segment = s[last_index:]

    tail_escaped = (tail_segment.replace("{", "{{").replace("}", "}}"))

    result.append(tail_escaped)

    return "".join(result)

# Gemini / Proto Warning Compatibility
def setup_proto_warnings() -> None:
    """
    Configure compatibility handling for unknown protobuf enum
    values returned by upstream Google libraries.

    This function is intentionally opt-in. It is not executed at
    module import time.
    """
    warnings.filterwarnings("ignore",message="Unrecognized FinishReason enum value",)

    original_to_python = getattr(enums.EnumRule,"to_python",None)

    if original_to_python is None:
        return

    # Avoid repeatedly monkey-patching the same function.
    if getattr(enums.EnumRule,"_agentic_safe_to_python_installed",False):
        return

    def safe_to_python(self,value,*,absent=None,):
        try:
            return self._enum_cls(value)

        except Exception:
            warnings.warn(
                f"Unrecognized FinishReason enum value: {value}",
                RuntimeWarning,
                stacklevel=2,
            )

            class _EnumLike:
                def __init__(self, enum_value):
                    self.value = enum_value

                @property
                def name(self):
                    return ("UNKNOWN_FINISH_REASON_"f"{self.value}")

                def __int__(self):
                    return int(self.value)

                def __repr__(self):
                    return (
                        "<EnumLike "
                        f"name={self.name} "
                        f"value={self.value}>"
                    )

            return _EnumLike(value)

    enums.EnumRule.to_python = safe_to_python

    setattr(
        enums.EnumRule,
        "_agentic_safe_to_python_installed",
        True,
    )

    logger.debug(
        "Installed safe protobuf enum conversion."
    )