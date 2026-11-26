# ai_service/test/agentic/test_city_to_iata_code_tool.py
import json

import pytest

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import city_to_iata_code_tool as mod
from ai_service.src.agentic.tools.city_to_iata_code_tool import create_city_to_iata_code_tool
from test_tools_common import make_config


def test_normalize_and_cache_search_are_deterministic(tmp_path):
    cache = tmp_path / "airports.json"
    cache.write_text(json.dumps([
        {"city": "Kuala Lumpur", "iata": "KUL", "country": "MY", "name": "KLIA"},
        {"city": "Kuala Lumpur", "iata": "KUL", "country": "MY", "name": "Duplicate"},
        {"city": "Kuala Lumpur International", "iata": "KUL2", "country": "MY", "name": "Other"},
    ]), encoding="utf-8")
    results = mod._search_airport_cache("  KUALA   LUMPUR ", cache)
    assert [item.iata_code for item in results] == ["KUL", "KUL2"]


@pytest.mark.asyncio
async def test_iata_tool_success_uses_existing_cache(tmp_path):
    config = make_config(tmp_path)
    config.storage.data_dir.mkdir(parents=True)
    cache = config.storage.data_dir / "airports_offline_cache.json"
    cache.write_text(json.dumps([
        {"city": "Singapore", "iata": "SIN", "country": "SG", "name": "Changi"}
    ]), encoding="utf-8")
    tool = create_city_to_iata_code_tool(config)
    result = await tool.ainvoke({"city_name": "Singapore"})
    assert result.status == OperationStatus.SUCCESS
    assert result.airports[0].iata_code == "SIN"


@pytest.mark.asyncio
async def test_iata_tool_returns_partial_when_not_found(tmp_path):
    config = make_config(tmp_path)
    config.storage.data_dir.mkdir(parents=True)
    (config.storage.data_dir / "airports_offline_cache.json").write_text("[]", encoding="utf-8")
    result = await create_city_to_iata_code_tool(config).ainvoke({"city_name": "Nowhere"})
    assert result.status == OperationStatus.PARTIAL
    assert result.airports == []


@pytest.mark.asyncio
async def test_iata_tool_returns_failed_on_cache_error(tmp_path, monkeypatch):
    config = make_config(tmp_path)
    async def fail(*args, **kwargs):
        raise OSError("cache failure")
    # The download boundary is async since the IATA correction (no blocking urlretrieve).
    monkeypatch.setattr(mod, "_download_airport_database", fail)
    result = await create_city_to_iata_code_tool(config).ainvoke({"city_name": "Kuala Lumpur"})
    assert result.status == OperationStatus.FAILED
    assert "cache failure" in result.error


# ---------------------------------------------------------------------------
# Cache download correction: async with a 30 s timeout, validated before it is
# written, written atomically. Offline: HTTP through httpx.MockTransport.
# ---------------------------------------------------------------------------

import asyncio  # noqa: E402
import os  # noqa: E402

import httpx  # noqa: E402

from http_mock_support import use_http  # noqa: E402

AIRPORTS = [{"city": "Singapore", "iata": "SIN", "country": "SG", "name": "Changi"}]


def cache_path(config):
    return config.storage.data_dir / "airports_offline_cache.json"


def leftovers(config):
    directory = config.storage.data_dir
    return sorted(p.name for p in directory.iterdir()) if directory.exists() else []


async def lookup(config, city="Singapore"):
    return await create_city_to_iata_code_tool(config).ainvoke({"city_name": city})


@pytest.mark.asyncio
async def test_I1_a_cache_miss_downloads_validates_and_writes_the_cache(tmp_path, monkeypatch):
    seen = []

    def respond(request):
        seen.append((str(request.url), request.extensions["timeout"]))
        return httpx.Response(200, json=AIRPORTS)

    use_http(monkeypatch, respond)
    config = make_config(tmp_path)
    result = await lookup(config)
    assert result.status == OperationStatus.SUCCESS and result.airports[0].iata_code == "SIN"
    assert seen == [(mod.AIRPORTS_JSON_URL, {"connect": 30.0, "read": 30.0, "write": 30.0, "pool": 30.0})]
    assert json.loads(cache_path(config).read_text(encoding="utf-8")) == AIRPORTS
    assert leftovers(config) == ["airports_offline_cache.json"]           # no temporary file left


@pytest.mark.asyncio
async def test_I2_a_valid_cache_is_not_downloaded_again(tmp_path, monkeypatch):
    def fail(request):
        raise AssertionError("network should not be called")

    use_http(monkeypatch, fail)
    config = make_config(tmp_path)
    config.storage.data_dir.mkdir(parents=True)
    cache_path(config).write_text(json.dumps(AIRPORTS), encoding="utf-8")
    for _ in range(2):
        assert (await lookup(config)).status == OperationStatus.SUCCESS


@pytest.mark.asyncio
@pytest.mark.parametrize("respond,detail", [
    (lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("timed out", request=request)), "timed out"),
    (lambda request: httpx.Response(503, text="unavailable"), "503"),
    (lambda request: httpx.Response(200, content=b"{not json"), ""),
    (lambda request: httpx.Response(200, json={"airports": AIRPORTS}), "not a JSON list"),
], ids=["timeout", "http error", "invalid json", "not a list"])
async def test_I3_a_failed_download_fails_the_lookup_and_writes_nothing(tmp_path, monkeypatch, respond, detail):
    use_http(monkeypatch, respond)
    config = make_config(tmp_path)
    result = await lookup(config)
    assert result.status == OperationStatus.FAILED
    assert detail in (result.error or "")
    assert not cache_path(config).exists()
    assert leftovers(config) == []


@pytest.mark.asyncio
async def test_I4_a_cancelled_download_leaves_no_cache(tmp_path, monkeypatch):
    state = {"cancelled": False}

    async def hang(request):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            state["cancelled"] = True
            raise

    use_http(monkeypatch, hang)
    config = make_config(tmp_path)
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(lookup(config), timeout=0.05)
    assert state["cancelled"] is True
    assert not cache_path(config).exists() and leftovers(config) == []


@pytest.mark.asyncio
async def test_I5_a_failed_write_leaves_no_partial_cache(tmp_path, monkeypatch):
    use_http(monkeypatch, lambda request: httpx.Response(200, json=AIRPORTS))

    def broken_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(mod.os, "replace", broken_replace)
    config = make_config(tmp_path)
    result = await lookup(config)
    assert result.status == OperationStatus.FAILED and "disk full" in result.error
    assert not cache_path(config).exists()
    assert leftovers(config) == []                                        # the temporary file was removed


@pytest.mark.asyncio
@pytest.mark.parametrize("corrupt", ['[{"city": "Singapore", "iata": "S', "", '{"not": "a list"}'],
                         ids=["truncated", "empty", "wrong type"])
async def test_I6_an_existing_corrupt_cache_is_downloaded_again(tmp_path, monkeypatch, corrupt):
    use_http(monkeypatch, lambda request: httpx.Response(200, json=AIRPORTS))
    config = make_config(tmp_path)
    config.storage.data_dir.mkdir(parents=True)
    cache_path(config).write_text(corrupt, encoding="utf-8")
    result = await lookup(config)
    assert result.status == OperationStatus.SUCCESS and result.airports[0].iata_code == "SIN"
    assert json.loads(cache_path(config).read_text(encoding="utf-8")) == AIRPORTS


@pytest.mark.asyncio
async def test_I7_a_leftover_temporary_file_is_never_read_as_the_cache(tmp_path, monkeypatch):
    # A crash mid-write leaves only a temporary file: it does not pass the cache check.
    use_http(monkeypatch, lambda request: httpx.Response(200, json=AIRPORTS))
    config = make_config(tmp_path)
    config.storage.data_dir.mkdir(parents=True)
    (config.storage.data_dir / ".airports_offline_cache.json.deadbeef.tmp").write_text("[", encoding="utf-8")
    assert not mod._cache_is_valid(cache_path(config))
    assert (await lookup(config)).status == OperationStatus.SUCCESS


def test_I8_the_write_is_atomic_and_cleans_up(tmp_path):
    target = tmp_path / "sub" / "airports_offline_cache.json"
    mod._write_cache_atomically(target, json.dumps(AIRPORTS).encode())
    assert json.loads(target.read_text(encoding="utf-8")) == AIRPORTS
    assert sorted(os.listdir(target.parent)) == ["airports_offline_cache.json"]
