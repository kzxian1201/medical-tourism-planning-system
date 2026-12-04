# ai_service/src/agentic/tracing_config.py
"""Tracing modes and the gate for external (LangSmith) tracing (master sprint, 2026-12-03).

Modes:
* off (default)  - nothing is traced anywhere.
* local          - structured run reports on disk only (callbacks.RunReportHandler, GOCARE_RUN_REPORTS=1).
                   Codes, ids, counts and timings; no prompts, outputs, tool arguments or secrets.
* external       - LangSmith, only when EVERY condition below holds; otherwise tracing is forced off and the
                   blockers are logged (names only, never values):
    1. GOCARE_TRACING opts in (the switch the project has always used);
    2. GOWELL_EXTERNAL_TRACING_AUTHORIZED=1 (the owner's explicit authorisation for an external service);
    3. a LangSmith API key variable is present (presence is checked; the value is never read into logs);
    4. the installed langsmith is >= 0.8.18 (no published pip advisory affects it; see requirements.txt);
    5. redaction is on: inputs, outputs and metadata are replaced by their shape before export
       (redact_payload). GOWELL_TRACING_REDACTION=off is refused, not honoured.

Redaction boundary (verified against the langsmith 0.8.18 source on 2026-12-04; see test_observability_*):
  inputs / outputs  shape only: type, length, and the top-level keys that are plain identifiers (a key that is not,
                    e.g. an e-mail address or a hospital name used as a key, is counted, never listed);
  metadata          allow-listed id/code keys only (SAFE_METADATA_KEYS);
  error             exception class name only (RedactingClient; the SDK's hide_* hooks do not cover it, and an
                    exception message or traceback can quote user text or a provider error body);
  token events      the SDK itself drops new_token kwargs (Client._filter_new_token_events).
  run name, tags    (2026-12-04, found by the HTTP-boundary capture) kept only when they look like code-set
                    identifiers (CODE_NAME: no spaces, no "@"); anything else becomes REDACTED_NAME / REDACTED_TAG.
  serialized        (2026-12-04, same finding) always dropped: the SDK keeps the manifest of prompt and llm runs,
                    and a prompt template built with an f-string carries user text verbatim.
  NOT redacted      run types, timings, ids and the SDK's runtime environment block (set by code and the SDK).
"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Mapping, Optional

MIN_SAFE_LANGSMITH = (0, 8, 18)
OPT_IN_ENV = "GOCARE_TRACING"
AUTHORIZED_ENV = "GOWELL_EXTERNAL_TRACING_AUTHORIZED"
REDACTION_ENV = "GOWELL_TRACING_REDACTION"
KEY_ENVS = ("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY")
TRACING_ENVS = ("LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING", "LANGCHAIN_TRACING")
# Metadata keys that are safe to export (ids and codes only).
SAFE_METADATA_KEYS = frozenset({"langgraph_node", "langgraph_step", "ls_provider", "ls_model_name", "ls_model_type",
                                "gowell_role", "gowell_requested_model", "gowell_registry_status",
                                "gowell_construction_fallback", "gowell_runtime_fallback", "gowell_fallback_reason"})


def _on(value: Optional[str]) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _version_tuple(text: str) -> tuple:
    parts = []
    for piece in text.split(".")[:3]:
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts + [0] * (3 - len(parts)))


def installed_langsmith() -> Optional[str]:
    try:
        from importlib.metadata import version
        return version("langsmith")
    except Exception:
        return None


def external_tracing_status(env: Optional[Mapping[str, str]] = None,
                            langsmith_version: Optional[str] = None) -> Dict[str, Any]:
    """{"mode", "external_allowed", "blockers"}; reads only variable names and the package version."""
    env = os.environ if env is None else env
    version = langsmith_version if langsmith_version is not None else installed_langsmith()
    blockers: List[str] = []
    if not _on(env.get(OPT_IN_ENV)):
        blockers.append("not_opted_in")
    if not _on(env.get(AUTHORIZED_ENV)):
        blockers.append("external_tracing_not_authorized")
    if not any((env.get(k) or "").strip() for k in KEY_ENVS):
        blockers.append("no_api_key_variable")
    if version is None or _version_tuple(version) < MIN_SAFE_LANGSMITH:
        blockers.append("langsmith_below_0.8.18")
    if (env.get(REDACTION_ENV) or "").strip().lower() in {"off", "0", "false", "none"}:
        blockers.append("redaction_disabled_refused")
    local = _on(env.get("GOCARE_RUN_REPORTS"))
    return {"mode": "external" if not blockers else ("local" if local else "off"),
            "external_allowed": not blockers, "blockers": blockers, "langsmith_version": version}


_SAFE_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
_ERROR_NAME = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_.]{0,127})(?=$|[(:\s])")


def redact_payload(payload: Any) -> Dict[str, Any]:
    """The shape of a traced input or output, never its content."""
    if isinstance(payload, Mapping):
        keys = [str(k) for k in payload.keys()]
        safe = sorted(k for k in keys if _SAFE_KEY.fullmatch(k))[:50]
        out: Dict[str, Any] = {"redacted": True, "type": "object", "keys": safe}
        if len(safe) < len(keys):
            out["unlisted_keys"] = len(keys) - len(safe)
        return out
    if isinstance(payload, (list, tuple)):
        return {"redacted": True, "type": "array", "length": len(payload)}
    return {"redacted": True, "type": type(payload).__name__}


def redact_metadata(metadata: Any) -> Dict[str, Any]:
    if not isinstance(metadata, Mapping):
        return {}
    return {k: v for k, v in metadata.items() if k in SAFE_METADATA_KEYS and isinstance(v, (str, int, bool, float))}


def redact_error(error: Any) -> Optional[str]:
    """An exported run error reduced to the exception class name ("ValueError('...')\n\nTraceback..." ->
    "ValueError"); anything that does not start with a plain name becomes "REDACTED_ERROR"."""
    if error is None:
        return None
    match = _ERROR_NAME.match(str(error))
    return match.group(1) if match else "REDACTED_ERROR"


# A run name or tag kept in an external trace: a code-set identifier ("medical_planner", "seq:step:1",
# "ChannelWrite<a,b>", "gowell-node"). No spaces and no "@", so free text, e-mail addresses and phone numbers fail.
CODE_NAME = re.compile(r"[A-Za-z0-9_.:,<>|^\-]{1,128}")
REDACTED_NAME, REDACTED_TAG = "REDACTED_NAME", "REDACTED_TAG"


def redact_name(name: Any) -> Any:
    if name is None:
        return None
    return name if isinstance(name, str) and CODE_NAME.fullmatch(name) else REDACTED_NAME


def redact_tags(tags: Any) -> Any:
    if tags is None:
        return None
    if not isinstance(tags, (list, tuple)):
        return [REDACTED_TAG]
    return [t if isinstance(t, str) and CODE_NAME.fullmatch(t) else REDACTED_TAG for t in tags]


def _redact_run_fields(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """Fields the SDK's hide_* hooks do not cover: error, name, tags, serialized (see the module docstring)."""
    if kwargs.get("error") is not None:
        kwargs["error"] = redact_error(kwargs["error"])
    if "name" in kwargs:
        kwargs["name"] = redact_name(kwargs["name"])
    if "tags" in kwargs:
        kwargs["tags"] = redact_tags(kwargs["tags"])
    kwargs.pop("serialized", None)
    return kwargs


def redacting_client(**client_kwargs):
    """A LangSmith client that exports only shapes, safe metadata and error class names. Constructing it sends
    nothing. client_kwargs (tests only, e.g. auto_batch_tracing=False) are passed to langsmith.Client."""
    from langsmith import Client

    class RedactingClient(Client):
        # LangChain's tracer and RunTree pass error, name, tags and serialized as keywords to these two methods
        # (langsmith 0.8.18); a positional name is handled too.
        def create_run(self, *args, **kwargs):
            if args:                                   # create_run(name, inputs, run_type, ...)
                args = (redact_name(args[0]),) + tuple(args[1:])
            return super().create_run(*args, **_redact_run_fields(kwargs))

        def update_run(self, *args, **kwargs):
            return super().update_run(*args, **_redact_run_fields(kwargs))

    return RedactingClient(hide_inputs=redact_payload, hide_outputs=redact_payload, hide_metadata=redact_metadata,
                           **client_kwargs)


def force_off(environ=None) -> None:
    environ = os.environ if environ is None else environ
    for name in TRACING_ENVS:
        environ[name] = "false"
