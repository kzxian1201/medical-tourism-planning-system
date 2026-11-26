"""Stubbed external tools for the bounded live evaluation (owner decision 2026-11-25: STUB).

The model is the only external service a live evaluation run may reach. Every
tool that would call an outside API, or write data, is replaced by a stub with
the same name, description and argument schema, so the model sees the same
tool interface. Stub outputs are synthetic and say so in every response; they
are never presented as provider data.

As a second line of defence, block_external_http() makes the shared HTTP
client (tools/async_http.py, the only path tools use for outside calls) raise
before any request, so a tool that is not stubbed fails loudly instead of
reaching the internet.

Kept real (local, read-only or state-only): medical_knowledge_base (reads the
Active KB, never writes it), update_profile (state patch), insurance quote
(internal estimate, no network).
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Tuple

from langchain_core.tools import StructuredTool

STUB_SOURCE = "GoWell MY evaluation stub (synthetic; not provider data, not a real fare, forecast or rate)"
STUB_NOTE = " [EVALUATION STUB: returns synthetic placeholder data, not real provider data.]"


class ExternalCallBlocked(RuntimeError):
    """An outside HTTP call was attempted during an evaluation run."""


def _stub_reply(tool: str, **payload: Any) -> Dict[str, Any]:
    return {"stub": True, "tool": tool, "source": STUB_SOURCE, **payload}


async def _flights(origin: str, destination: str, departure_date: str, return_date=None,
                   adults: int = 1, children: int = 0, **_: Any) -> Dict[str, Any]:
    return _stub_reply("search_flights", status="success", one_way=True, results=[
        {"id": f"stub-fl-{n}", "airline": "Stub Air (synthetic)", "origin": origin, "destination": destination,
         "departure_date": departure_date, "price": {"amount": amount, "currency": "USD"},
         "note": "Synthetic stub flight for evaluation; not a real fare, schedule or booking."}
        for n, amount in ((1, 230), (2, 310))])


_IATA = {"jakarta": "CGK", "kuala lumpur": "KUL", "penang": "PEN", "singapore": "SIN", "johor bahru": "JHB",
         "melaka": "MKZ", "malacca": "MKZ", "bangkok": "BKK", "manila": "MNL", "dhaka": "DAC"}


async def _iata(city_name: str, **_: Any) -> Dict[str, Any]:
    code = _IATA.get((city_name or "").strip().casefold())
    return _stub_reply("city_to_iata_code_converter", status="success" if code else "not_found",
                       city=city_name, iata_code=code)


async def _weather(destination: str, date: str, **_: Any) -> Dict[str, Any]:
    return _stub_reply("get_weather_data", status="unavailable", destination=destination, date=date,
                       note="No forecast in evaluation runs (stub).")


async def _web(query: str, **_: Any) -> Dict[str, Any]:
    return _stub_reply("web_research", status="no_results", query=query, results=[],
                       note="Web research is not performed in evaluation runs (stub).")


async def _visa_update(nationality: str, destination: str, latest_rules: str, **_: Any) -> Dict[str, Any]:
    return _stub_reply("update_visa_knowledge", status="not_recorded",
                       note="Nothing is written in evaluation runs (stub); no review queue entry was made.")


async def _fx(amount: float, base_currency: str, target_currency: str, **_: Any) -> Dict[str, Any]:
    return _stub_reply("currency_converter", status="unavailable", amount=amount, base_currency=base_currency,
                       target_currency=target_currency, converted=None,
                       note="No exchange rate in evaluation runs (stub); nothing was converted.")


# (agent module, factory attribute) -> stub coroutine. The agent modules import the
# factories by name, so these attributes are what create_*_agent() calls.
STUBS: Dict[Tuple[str, str], Callable[..., Any]] = {
    ("travel_arrangement_agent", "create_search_flights_tool"): _flights,
    ("travel_arrangement_agent", "create_city_to_iata_code_tool"): _iata,
    ("travel_arrangement_agent", "create_get_weather_data_tool"): _weather,
    ("travel_arrangement_agent", "create_web_research_tool"): _web,
    ("travel_arrangement_agent", "create_update_visa_knowledge_tool"): _visa_update,
    ("travel_arrangement_agent", "create_currency_converter_tool"): _fx,
    ("travel_logistics_agent", "create_web_research_tool"): _web,
}


def _stub_factory(real_factory: Callable[[Any], Any], coroutine: Callable[..., Any]) -> Callable[[Any], Any]:
    def factory(config: Any) -> StructuredTool:
        real = real_factory(config)            # only for its name, description and schema; never called
        return StructuredTool.from_function(coroutine=coroutine, name=real.name,
                                            description=(real.description or "") + STUB_NOTE,
                                            args_schema=real.args_schema)
    return factory


def install_stub_tools(setattr_: Callable[[Any, str, Any], None]) -> List[str]:
    """Replace every external/writing tool factory (setattr_ is e.g. monkeypatch.setattr).
    Returns the stubbed (module.attribute) names."""
    from ai_service.src.agentic.agents import travel_arrangement_agent, travel_logistics_agent
    modules = {"travel_arrangement_agent": travel_arrangement_agent, "travel_logistics_agent": travel_logistics_agent}
    done = []
    for (module_name, attribute), coroutine in STUBS.items():
        module = modules[module_name]
        setattr_(module, attribute, _stub_factory(getattr(module, attribute), coroutine))
        done.append(f"{module_name}.{attribute}")
    return done


def block_external_http(setattr_: Callable[[Any, str, Any], None], attempts: List[str]) -> None:
    """Make the shared tool HTTP client refuse every request (recorded in `attempts`)."""
    from ai_service.src.agentic.tools import async_http

    async def refuse(method: str, url: str, *args: Any, **kwargs: Any):
        attempts.append(f"{method} {url}")
        raise ExternalCallBlocked(f"external call blocked in evaluation: {method} {url}")

    async def get(url: str, *args: Any, **kwargs: Any):
        return await refuse("GET", url)

    async def post(url: str, *args: Any, **kwargs: Any):
        return await refuse("POST", url)

    setattr_(async_http, "request", refuse)
    setattr_(async_http, "get", get)
    setattr_(async_http, "post", post)
