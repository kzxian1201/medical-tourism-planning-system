# ai_service/src/agentic/local_models.py
"""Optional local staging runtime: Ollama health check (2026-12-05).

The application never needs Ollama to start; CI never calls it. This reports whether a local runtime is
reachable and which models it has, so a staging run can say NOT_CONFIGURED / UNREACHABLE instead of failing
obscurely. Loopback only; nothing is downloaded.

Setup (manual, optional): install Ollama, `ollama pull <small model>` (CPU-friendly, e.g. a 1-4B instruct
model on a 16 GB machine), then run with
    GOCARE_ENV=staging PLANNER_PROVIDER=ollama PLANNER_MODEL=<model> [VERIFIER_PROVIDER=ollama VERIFIER_MODEL=<model>]
Switch back to deterministic tests by unsetting those variables (or GOCARE_DEMO_MODE=1 for scripted agents).
"""
from __future__ import annotations

from typing import Any, Dict, Optional
from urllib.parse import urlparse

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
NOT_CONFIGURED, UNREACHABLE, OK, REFUSED = "NOT_CONFIGURED", "UNREACHABLE", "OK", "REFUSED_NON_LOOPBACK"


def _root(base_url: str) -> str:
    """http://127.0.0.1:11434/v1 -> http://127.0.0.1:11434 (the native API lives at the root)."""
    parsed = urlparse(base_url)
    return f"{parsed.scheme}://{parsed.netloc}"


def ollama_status(base_url: Optional[str], *, timeout: float = 2.0, client: Any = None) -> Dict[str, Any]:
    """{status, models, model_count}; never raises. `client` is injectable for tests (an httpx.Client)."""
    if not base_url:
        return {"status": NOT_CONFIGURED, "models": [], "model_count": 0}
    if urlparse(base_url).hostname not in LOOPBACK_HOSTS:
        return {"status": REFUSED, "models": [], "model_count": 0}
    import httpx
    owned = client is None
    client = client or httpx.Client(timeout=timeout)
    try:
        response = client.get(f"{_root(base_url)}/api/tags")
        response.raise_for_status()
        models = sorted(m.get("name", "") for m in (response.json().get("models") or []) if isinstance(m, dict))
        return {"status": OK, "models": models, "model_count": len(models)}
    except Exception as exc:                       # not installed, not running, bad reply
        return {"status": UNREACHABLE, "models": [], "model_count": 0, "error_class": type(exc).__name__}
    finally:
        if owned:
            client.close()
