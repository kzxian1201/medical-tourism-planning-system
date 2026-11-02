# ai_service/src/agentic/graph/server.py
import sys
import os
import asyncio

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, "../../../../"))

# `langgraph dev` loads this file by path, so the repo root may not be importable yet.
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph.checkpointing import (
    make_serializer,
    memory_checkpointer,
    require_persistent_store,
)
from ai_service.src.agentic.graph.graph import create_main_graph
from ai_service.src.agentic.env import is_production
from ai_service.src.agentic.logger import logging
from ai_service.src.agentic.models import UserProfile
from langchain_core.messages import HumanMessage

# Postgres support is an optional install for local development.
try:
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg_pool import AsyncConnectionPool
    HAS_POSTGRES = True
except ImportError:
    HAS_POSTGRES = False


class GraphServer:
    """Owns the compiled graph and its checkpoint store for the app's lifetime."""

    def __init__(self, config: AppConfig):
        self.config = config
        self.graph = None
        self._pool = None
        self._checkpointer = None

    async def _postgres_checkpointer(self, uri: str):
        self._pool = AsyncConnectionPool(
            conninfo=uri,
            min_size=1,
            max_size=5,
            kwargs={"autocommit": True, "prepare_threshold": 0},
            open=False,
        )
        await self._pool.open()
        saver = AsyncPostgresSaver(self._pool, serde=make_serializer())
        await saver.setup()
        return saver

    async def initialize(self):
        uri = self.config.storage.postgres_uri
        # Raises in production if Postgres isn't configured; no-op in dev.
        require_persistent_store(uri, HAS_POSTGRES)

        if HAS_POSTGRES and uri:
            try:
                self._checkpointer = await self._postgres_checkpointer(uri)
                logging.info("Using Postgres checkpointer")
            except Exception:
                if is_production():
                    raise
                logging.exception("Postgres unavailable, falling back to in-memory checkpoints")
                await self._close_pool()
        if self._checkpointer is None:
            self._checkpointer = memory_checkpointer()
            logging.info("Using in-memory checkpointer (dev only, state is lost on restart)")

        self.graph = create_main_graph(
            self.config,
            checkpointer=self._checkpointer,
            enable_interrupts=True,
        )
        logging.info("Graph compiled")

    async def _close_pool(self):
        if self._pool:
            await self._pool.close()
            self._pool = None

    async def shutdown(self):
        await self._close_pool()


async def run_demo():
    """Run one request end to end against the real models. Needs API keys."""
    config = AppConfig.from_env()
    server = GraphServer(config)
    await server.initialize()

    profile = UserProfile(
        user_id="test_user_01",
        session_id="test_session_01",
        name="Demo User",
        nationality="Australian",
        preferences={"dietary_needs": ["Vegetarian"], "preferred_language": "English"},
    )
    runtime_config = {
        "configurable": {"thread_id": "test_thread_01", "max_retries": 5},
        "recursion_limit": 50,
    }
    inputs = {
        "messages": [HumanMessage(content="I need a general medical checkup in a good hospital in Malaysia.")],
        "user_profile": profile,
        "data_update_queue": [],
    }

    try:
        async for event in server.graph.astream_events(inputs, config=runtime_config, version="v2"):
            if event["event"] == "on_chain_end":
                print(f"finished: {event['name']}")
    finally:
        await server.shutdown()


def get_studio_graph():
    """Graph factory for LangGraph Studio (`langgraph dev`).

    Referenced from langgraph.json. Building the graph here instead of at import
    time keeps `import server` cheap and side-effect free.
    """
    return create_main_graph(AppConfig.from_env(), checkpointer=memory_checkpointer(), enable_interrupts=True)


if __name__ == "__main__":
    asyncio.run(run_demo())

# Studio: langgraph dev --host localhost
