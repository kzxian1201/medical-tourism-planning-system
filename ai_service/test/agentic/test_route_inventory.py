# ai_service/test/agentic/test_route_inventory.py
"""Wave 2: no route and no graph entry point without authentication (AT-47)."""
import ast
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute

from ai_service import main
from ai_service.src.auth import current_identity

pytestmark = pytest.mark.real_auth

ROOT = Path(__file__).resolve().parents[3]
PUBLIC = {"/health"}
# FastAPI's own pages: the schema only, no application data. Whether they stay is AUTH-OD-16 (open).
DOCUMENTATION = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}


def calls(dependant):
    yield dependant.call
    for child in dependant.dependencies:
        yield from calls(child)


def test_at47_every_application_route_requires_the_verified_identity():
    protected = set()
    for route in main.app.routes:
        if not isinstance(route, APIRoute):
            assert route.path in DOCUMENTATION, route.path
            continue
        if route.path in PUBLIC:
            continue
        assert current_identity in set(calls(route.dependant)), route.path
        protected.add((route.path, tuple(sorted(route.methods))))
    assert protected == {("/sessions", ("POST",)), ("/chat/stream", ("POST",))}


def test_at47_there_is_no_mount_websocket_or_second_application():
    assert all(type(route).__name__ in ("APIRoute", "Route") for route in main.app.routes)
    source = (ROOT / "ai_service/main.py").read_text(encoding="utf-8")
    assert len(re.findall(r"\bFastAPI\(", source)) == 1
    assert ".mount(" not in source and "websocket" not in source.lower()
    assert source.count("@app.") == 1                              # /health; everything else is on the router


def test_at47_the_application_overrides_no_dependency_and_decides_nothing_from_the_url():
    for path in (ROOT / "ai_service").rglob("*.py"):
        if "test" in path.relative_to(ROOT / "ai_service").parts:
            continue
        source = path.read_text(encoding="utf-8")
        assert "dependency_overrides" not in source, path
        if path.name == "main.py" or "auth" in path.parts:              # incoming requests; tools use httpx's own
            assert "request.url" not in source, path
        assert "CompatibilityRegistry" not in source and "auth_support" not in source, path


def test_the_client_session_id_is_used_only_by_the_gate():
    """Checkpoint config, reports and logs never see the id the client sent."""
    tree = ast.parse((ROOT / "ai_service/main.py").read_text(encoding="utf-8"))
    users = set()
    for function in ast.walk(tree):
        if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for node in ast.walk(function):
                if isinstance(node, ast.Attribute) and node.attr == "session_id" \
                        and isinstance(node.value, ast.Name) and node.value.id == "request":
                    users.add(function.name)
    assert users == {"_authorized_session", "_profile_from_request"}


def test_thread_ids_in_the_api_come_only_from_the_handle():
    source = (ROOT / "ai_service/main.py").read_text(encoding="utf-8")
    assert re.findall(r'"thread_id":\s*([^}]+)}', source) == ["handle.thread_id"]


def test_at47_there_is_no_studio_entry_point():
    assert not (ROOT / "langgraph.json").exists()
    for path in (ROOT / "ai_service" / "src").rglob("*.py"):
        assert "get_studio_graph" not in path.read_text(encoding="utf-8"), path
