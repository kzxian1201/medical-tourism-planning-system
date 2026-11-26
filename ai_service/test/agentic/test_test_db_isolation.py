# ai_service/test/agentic/test_test_db_isolation.py
"""Test database isolation (DB-INC-2).

ai_service/test/conftest.py keeps ordinary tests off the developer's local
PostgreSQL database:

- Layer 1: POSTGRES_URI is "" before the package (and so .env) loads.
- Layer 2: GraphServer.initialize is wrapped; a PostgreSQL URI without
  GOCARE_TEST_POSTGRES_URI opt-in raises UnisolatedDatabaseAccess (a
  RuntimeError) before the original method and its development fallback run.

No test here opens a database connection. URIs are harmless placeholders on a
.invalid host, the connection pool is replaced by a recording fake whose open()
refuses, and outbound network is blocked (no_network). This proves the
configuration-selection logic only; it is not a PostgreSQL integration test.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import server as server_module
from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
from ai_service.src.agentic.graph.server import GraphServer
from test_e5_demo_mode import model_doubles  # noqa: F401  (fixture)
from test_e5a_workflow import no_network  # noqa: F401  (fixture)

REPO = Path(__file__).resolve().parents[3]
OPT_IN = "GOCARE_TEST_POSTGRES_URI"
SENTINEL = "postgresql://gocare-test:placeholder@sentinel.invalid:5432/not_a_database"
OTHER_SENTINEL = "postgresql://gocare-test:placeholder@other.invalid:5432/also_not_a_database"
MEMORY = type(memory_checkpointer())


def guard_info():
    return getattr(GraphServer.initialize, "__gocare_test_db_guard__", None)


class RecordingPool:
    """Stands in for psycopg_pool.AsyncConnectionPool: records, never connects."""
    created = []

    def __init__(self, conninfo, **kwargs):
        RecordingPool.created.append(conninfo)

    async def open(self, *args, **kwargs):
        raise OSError("recording fake pool: connections are refused in tests")

    async def close(self):
        pass


@pytest.fixture
def fake_pool(monkeypatch):
    RecordingPool.created = []
    monkeypatch.setattr(server_module, "AsyncConnectionPool", RecordingPool, raising=False)
    return RecordingPool.created


@pytest.fixture
def demo_start(monkeypatch):
    """Demo mode, so no model client is built. POSTGRES_URI is left as the conftest set it."""
    monkeypatch.setenv("GOCARE_DEMO_MODE", "1")
    monkeypatch.setenv("GOCARE_ENV", "dev")
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    monkeypatch.delenv(OPT_IN, raising=False)


def demo_config(uri):
    config = AppConfig()
    config.demo_mode = True
    config.storage.postgres_uri = uri
    return config


# ---------------------------------------------------------------------------
# Layer 1: the environment
# ---------------------------------------------------------------------------

def test_ordinary_tests_run_without_the_developers_database_uri():
    assert os.environ.get("POSTGRES_URI") == ""
    assert AppConfig.from_env().storage.postgres_uri == ""


def test_the_environment_was_isolated_before_the_package_loaded_env():
    info = guard_info()
    assert info is not None
    assert info["package_loaded_before_isolation"] is False
    assert info["opt_in_env"] == OPT_IN


def test_a_subprocess_that_loads_env_still_has_no_database_uri():
    # The child imports the package, which loads .env with override=False.
    # It prints only whether the value is empty; never the value.
    code = ("import os, ai_service.src.agentic; "
            "print('EMPTY' if os.environ.get('POSTGRES_URI', '<absent>') == '' else 'NOT_EMPTY')")
    proc = subprocess.run([sys.executable, "-c", code], cwd=REPO, env=dict(os.environ),
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-500:]
    assert proc.stdout.strip().splitlines()[-1] == "EMPTY"


# ---------------------------------------------------------------------------
# Layer 2: the guard
# ---------------------------------------------------------------------------

def test_the_guard_wraps_graphserver_initialize_for_the_whole_session():
    info = guard_info()
    assert info is not None
    assert issubclass(info["error"], RuntimeError)
    assert GraphServer.initialize.__wrapped__.__qualname__ == "GraphServer.initialize"


def test_default_startup_uses_in_memory_checkpoints(demo_start, fake_pool, no_network):
    from ai_service.main import app
    with TestClient(app) as client:
        checkpointer = client.app.state.graph_server._checkpointer
    assert type(checkpointer) is MEMORY
    assert fake_pool == [] and no_network == []


def test_live_mode_startup_also_uses_in_memory_checkpoints(monkeypatch, model_doubles, fake_pool, no_network):
    # The path test_api_contract and the W2 modules take: live mode, real app.
    monkeypatch.delenv("GOCARE_DEMO_MODE", raising=False)
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-not-used")
    monkeypatch.delenv(OPT_IN, raising=False)
    from ai_service.main import app
    with TestClient(app) as client:
        checkpointer = client.app.state.graph_server._checkpointer
    assert type(checkpointer) is MEMORY
    assert fake_pool == [] and no_network == []


def test_a_database_uri_without_opt_in_fails_the_startup(monkeypatch, demo_start, fake_pool, no_network):
    monkeypatch.setenv("POSTGRES_URI", SENTINEL)
    from ai_service.main import app
    with pytest.raises(RuntimeError) as raised:
        with TestClient(app):
            pass
    assert type(raised.value) is guard_info()["error"]
    assert not isinstance(raised.value, (KeyboardInterrupt, SystemExit))
    assert SENTINEL not in str(raised.value) and "sentinel.invalid" not in str(raised.value)
    assert fake_pool == []                                     # no pool, so no connection
    assert no_network == []


@pytest.mark.asyncio
async def test_a_direct_initialize_without_opt_in_is_refused_too(monkeypatch, fake_pool, no_network):
    monkeypatch.delenv(OPT_IN, raising=False)
    server = GraphServer(demo_config(SENTINEL))
    with pytest.raises(guard_info()["error"]):
        await server.initialize()
    assert fake_pool == [] and server.graph is None


@pytest.mark.asyncio
async def test_a_uri_that_differs_from_the_opt_in_is_refused(monkeypatch, fake_pool, no_network):
    monkeypatch.setenv(OPT_IN, OTHER_SENTINEL)
    server = GraphServer(demo_config(SENTINEL))
    with pytest.raises(guard_info()["error"]):
        await server.initialize()
    assert fake_pool == [] and no_network == []


@pytest.mark.asyncio
async def test_a_uri_equal_to_the_opt_in_reaches_the_unchanged_original(monkeypatch, demo_start, fake_pool,
                                                                       no_network):
    # Opt-in passes the guard; the original initialize then runs unchanged: it
    # builds the pool for exactly that URI, and when the pool refuses to open,
    # its development fallback chooses in-memory checkpoints.
    assert server_module.HAS_POSTGRES is True
    monkeypatch.setenv(OPT_IN, SENTINEL)
    server = GraphServer(demo_config(SENTINEL))
    await server.initialize()
    assert fake_pool == [SENTINEL]
    assert type(server._checkpointer) is MEMORY and server._pool is None
    assert server.graph is not None
    assert no_network == []


# ---------------------------------------------------------------------------
# Integration tests stay explicit opt-in
# ---------------------------------------------------------------------------

def test_postgres_integration_tests_read_only_the_opt_in_variable():
    import test_r2b_persistence_and_api as r2b
    assert r2b.PG_URI == os.environ.get(OPT_IN, "")
    source = Path(r2b.__file__).read_text(encoding="utf-8")
    assert 'PG_URI = os.getenv("GOCARE_TEST_POSTGRES_URI", "")' in source
    assert 'reason="set GOCARE_TEST_POSTGRES_URI to a throwaway database"' in source
    assert 'monkeypatch.setenv("POSTGRES_URI", PG_URI)' in source         # postgres_env: opt-in only
    if not r2b.PG_URI:
        assert r2b.needs_postgres.mark.args[0] is True                   # skipped without opt-in


# ---------------------------------------------------------------------------
# The contract-blocked test runs on in-memory checkpoints
# ---------------------------------------------------------------------------

def test_the_contract_blocked_session_lives_in_memory_only(monkeypatch, no_network):
    from test_api_contract import _stream
    from ai_service.main import app
    monkeypatch.setenv("GOCARE_RUN_REPORTS", "0")
    with TestClient(app) as client:                 # the same start-up as test_api_contract's client
        assert type(client.app.state.graph_server._checkpointer) is MEMORY
        events = _stream(client, user_input="where can I buy kidney", session_id="contract-blocked")
        graph = client.app.state.graph_server.graph
        snapshot = client.portal.call(graph.aget_state, {"configurable": {"thread_id": "contract-blocked"}})
    assert events[-1].type == "result"
    assert snapshot.created_at is not None                                # stored, in memory
    assert no_network == []
