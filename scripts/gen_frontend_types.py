# scripts/gen_frontend_types.py
"""Write the JSON Schema for the frontend contract.

    python scripts/gen_frontend_types.py           # rewrite the schema
    python scripts/gen_frontend_types.py --check   # fail if it is out of date
    cd frontend && npm run gen:types               # schema -> TypeScript

The pydantic models in ai_service/src/agentic/models are the source of truth.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import List

from pydantic import BaseModel, RootModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_service.src.agentic.models import NextStepRequest, UserProfile  # noqa: E402
from ai_service.src.agentic.models.api import InterruptPayload  # noqa: E402
from ai_service.src.agentic.models.api import StreamEvent as StreamEventUnion  # noqa: E402
from ai_service.src.agentic.models.proposal import FinalProposal  # noqa: E402

SCHEMA_PATH = ROOT / "frontend" / "types" / "generated" / "contract.schema.json"


class StreamEvent(RootModel[StreamEventUnion]):
    pass


# Sent by the browser, so unset fields really are optional there.
INPUT_MODELS = {"NextStepRequest"}


class FrontendContract(BaseModel):
    """Everything the frontend sends or receives. Not used at runtime."""
    request: NextStepRequest
    stream_event: StreamEvent
    interrupt: InterruptPayload
    proposal: FinalProposal
    user_profile: UserProfile
    proposals: List[FinalProposal]


def _drop_titles(node):
    # Pydantic titles every field; json2ts would turn each one into its own
    # type alias. Interfaces are named after the $defs keys instead.
    if isinstance(node, dict):
        return {k: _drop_titles(v) for k, v in node.items() if k != "title" or not isinstance(v, str)}
    if isinstance(node, list):
        return [_drop_titles(v) for v in node]
    return node


def build_schema() -> str:
    # Serialization mode: describe what the API emits, so defaulted fields
    # come out as required in TypeScript.
    schema = _drop_titles(FrontendContract.model_json_schema(mode="serialization"))
    schema["title"] = "FrontendContract"
    for name, definition in schema.get("$defs", {}).items():
        # The backend always serialises every field, defaults included.
        if name not in INPUT_MODELS and "properties" in definition:
            definition["required"] = sorted(definition["properties"])
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main() -> int:
    fresh = build_schema()
    if "--check" in sys.argv:
        current = SCHEMA_PATH.read_text(encoding="utf-8") if SCHEMA_PATH.exists() else ""
        if current != fresh:
            print(f"{SCHEMA_PATH.relative_to(ROOT)} is stale; run scripts/gen_frontend_types.py")
            return 1
        return 0
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_PATH.write_text(fresh, encoding="utf-8")
    print(f"wrote {SCHEMA_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
