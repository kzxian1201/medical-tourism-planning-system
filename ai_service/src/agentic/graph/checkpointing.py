# ai_service/src/agentic/graph/checkpointing.py
"""Checkpointer construction.

Two concerns live here:

* Which of our types may be rebuilt from a checkpoint. LangGraph currently
  loads any class it finds in checkpoint data (with a warning) and has said
  it will stop doing that. We register our own domain models explicitly so
  upgrades don't break resume, and so nothing else gets imported on load.
* Where checkpoints are stored. In-memory is fine for local development but
  loses every paused plan on restart and isn't shared between workers, so
  production refuses to start without Postgres.
"""
from __future__ import annotations

import importlib
import inspect
import logging
import pkgutil
from enum import Enum
from typing import List, Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from pydantic import BaseModel

from .. import models as models_pkg
from ..env import is_production

logger = logging.getLogger(__name__)


def _domain_types() -> List[type]:
    """Every pydantic model and enum defined under agentic.models."""
    found: List[type] = []
    for info in pkgutil.iter_modules(models_pkg.__path__):
        module = importlib.import_module(f"{models_pkg.__name__}.{info.name}")
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if obj.__module__ != module.__name__:
                continue
            if issubclass(obj, (BaseModel, Enum)):
                found.append(obj)
    return found


def make_serializer() -> JsonPlusSerializer:
    return JsonPlusSerializer(allowed_msgpack_modules=_domain_types())


def memory_checkpointer() -> MemorySaver:
    return MemorySaver(serde=make_serializer())


class CheckpointerUnavailable(RuntimeError):
    pass


def require_cost_guard(guard_configured: bool, demo_mode: bool) -> None:
    """Fail fast in production when no pre-dispatch money guard is configured (2026-12-04).

    The CostGuard (cost_guard.py) is off unless GOWELL_MAX_COST and owner-confirmed prices are set; in production
    that would leave model spend unbounded. Demo mode calls no model. The cap and the prices are owner decisions:
    nothing is defaulted here."""
    if is_production() and not demo_mode and not guard_configured:
        raise CheckpointerUnavailable(
            "Production requires GOWELL_MAX_COST and owner-confirmed model prices (GOWELL_PRICING_JSON).")


def require_persistent_store(postgres_uri: Optional[str], has_driver: bool) -> None:
    """Fail fast in production when durable checkpoints can't be set up."""
    if not is_production():
        return
    if not has_driver:
        raise CheckpointerUnavailable(
            "Production requires langgraph-checkpoint-postgres and psycopg-pool."
        )
    if not postgres_uri:
        raise CheckpointerUnavailable("Production requires POSTGRES_URI.")
