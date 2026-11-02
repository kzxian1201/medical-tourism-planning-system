"""Request/response models for the HTTP API."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class NextStepRequest(BaseModel):
    user_input: str
    session_id: str
    status: Optional[str] = "active"
    current_stage: Optional[str] = "initial_query"
    chat_history: List[Any] = Field(default_factory=list)
    session_state: Dict[str, Any] = Field(default_factory=dict)
