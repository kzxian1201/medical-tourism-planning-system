# scripts/check_models.py
"""List the Gemini models visible to a key (manual developer utility).

C10 remediation (2026-11-26). The original script, when merely run or imported:
- built a client from GOOGLE_API_KEY (the production key) at module level;
- sent a raw ``requests.get(".../models?key=<key>")``, putting the key in a URL
  query string (URLs end up in proxies, logs and exception messages);
- printed raw exceptions, which can contain that URL.

Now:
- importing this module does nothing (no dotenv load, no client, no network);
- the raw URL request path is removed; listing goes through the google-genai
  SDK, which sends the key in the ``x-goog-api-key`` header (google-genai
  1.59.0, ``_api_client.py``), never in the URL;
- running it refuses unless BOTH ``--live`` is passed AND
  ``GOWELL_ISOLATED_TEST_ENV=1``; only ``GOWELL_TEST_GOOGLE_API_KEY`` is used,
  never GOOGLE_API_KEY (no fallback);
- on failure only the exception type name is printed, never its text.

Running it with --live is a real provider call: it needs the owner's separate
authorisation. It has not been run.
"""
from __future__ import annotations

import os
import sys
from typing import Any, Callable, Iterable, List, Optional

ISOLATED_FLAG = "GOWELL_ISOLATED_TEST_ENV"
TEST_KEY_ENV = "GOWELL_TEST_GOOGLE_API_KEY"
REFUSED_EXIT = 2


def list_models(client: Any, out: Callable[[str], None] = print) -> int:
    """Print model names by capability. Returns 0 on success, 1 on any error (type name only)."""
    try:
        models: Iterable[Any] = client.models.list()
        for m in models:
            name = getattr(m, "name", "?")
            actions: List[str] = list(getattr(m, "supported_actions", None) or [])
            if "generateContent" in actions:
                out(f"GENERATE: {name}")
            if "embedContent" in actions:
                out(f"EMBED:    {name}")
        return 0
    except Exception as exc:  # noqa: BLE001 - the message may contain request details; print the type only
        out(f"Error listing models: {type(exc).__name__}")
        return 1


def main(argv: Optional[List[str]] = None, environ: Optional[dict] = None,
         make_client: Optional[Callable[[str], Any]] = None, out: Callable[[str], None] = print) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    environ = os.environ if environ is None else environ
    if "--live" not in argv:
        out("Refused: this makes a real provider call. Pass --live (requires separate owner authorisation).")
        return REFUSED_EXIT
    if environ.get(ISOLATED_FLAG) != "1":
        out(f"Refused: {ISOLATED_FLAG}=1 is required (isolated test environment only).")
        return REFUSED_EXIT
    key = environ.get(TEST_KEY_ENV) or ""
    if not key.strip():
        out(f"Refused: {TEST_KEY_ENV} is not set (GOOGLE_API_KEY is never used here).")
        return REFUSED_EXIT
    if make_client is None:
        def make_client(api_key: str) -> Any:
            from google import genai
            return genai.Client(api_key=api_key)
    try:
        client = make_client(key)
    except Exception as exc:  # noqa: BLE001
        out(f"Error creating client: {type(exc).__name__}")
        return 1
    return list_models(client, out)


if __name__ == "__main__":
    sys.exit(main())
