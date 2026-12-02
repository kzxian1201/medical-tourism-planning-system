"""Live pre-flight (free endpoint): which Gemini models the TEST key can see. Prints model names only.

GOWELL_ISOLATED_TEST_ENV=1 .venv/Scripts/python.exe -m ai_service.evaluation.final_closure_2026_12.live.preflight_models
"""
import json, sys
from ai_service.src.agentic import env as process_env
from ai_service.evaluation.live_bounded_v1.credentials import resolve_test_credential

def main():
    if not process_env.isolated_mode_active() or process_env.dotenv_loaded:
        print("refused: run with GOWELL_ISOLATED_TEST_ENV=1"); return 2
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=resolve_test_credential(),
                          http_options=types.HttpOptions(timeout=30000, retry_options=types.HttpRetryOptions(attempts=1)))
    wanted = ["gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite",
              "gemini-3.1-flash-lite", "gemini-2.5-flash-lite"]
    names = sorted(m.name.split("/")[-1] for m in client.models.list())
    out = {"endpoint": "models.list (free)", "n_models_visible": len(names),
           "configured_models_visible": {w: w in names for w in wanted},
           "flash_models_visible": [n for n in names if "flash" in n]}
    print(json.dumps(out, indent=1))
    return 0

if __name__ == "__main__":
    sys.exit(main())
