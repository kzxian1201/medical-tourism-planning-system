# ai_service/test/agentic/test_frontend_contract_schema.py
"""The committed frontend schema must match the pydantic models.

If this fails, run `python scripts/gen_frontend_types.py` and then
`npm run gen:types` in frontend/, and commit both generated files.
"""
import importlib.util
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "gen_frontend_types.py"


def test_frontend_schema_is_up_to_date():
    spec = importlib.util.spec_from_file_location("gen_frontend_types", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # pydantic resolves the script's annotations through sys.modules.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    committed = module.SCHEMA_PATH.read_text(encoding="utf-8")
    assert committed == module.build_schema()
