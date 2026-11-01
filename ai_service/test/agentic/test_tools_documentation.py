# ai_service/test/agentic/test_tools_documentation.py
import inspect
import re

import pytest

from ai_service.src.agentic.tools.calculate_budget_tool import (
    create_calculate_budget_tool,
)
from ai_service.src.agentic.tools.city_to_iata_code_tool import (
    create_city_to_iata_code_tool,
)
from ai_service.src.agentic.tools.currency_converter_tool import (
    create_currency_converter_tool,
)
from ai_service.src.agentic.tools.db_write_tool import (
    create_db_write_tool,
)
from ai_service.src.agentic.tools.get_weather_data_tool import (
    create_get_weather_data_tool,
)
from ai_service.src.agentic.tools.insurance_quote_tool import (
    create_insurance_quote_tool,
)
from ai_service.src.agentic.tools.medical_knowledge_base_tool import (
    create_medical_knowledge_base_tool,
)
from ai_service.src.agentic.tools.search_flights_tool import (
    create_search_flights_tool,
)
from ai_service.src.agentic.tools.update_profile_tool import (
    create_update_profile_tool,
)
from ai_service.src.agentic.tools.update_visa_knowledge_tool import (
    create_update_visa_knowledge_tool,
)
from ai_service.src.agentic.tools.web_research_tool import (
    create_web_research_tool,
)


TOOL_FACTORIES = (
    create_calculate_budget_tool,
    create_city_to_iata_code_tool,
    create_currency_converter_tool,
    create_db_write_tool,
    create_get_weather_data_tool,
    create_insurance_quote_tool,
    create_medical_knowledge_base_tool,
    create_search_flights_tool,
    create_update_profile_tool,
    create_update_visa_knowledge_tool,
    create_web_research_tool,
)


def _build_tools(app_config):
    """Instantiate every registered agentic tool used by this test suite."""
    return [
        factory(app_config)
        for factory in TOOL_FACTORIES
    ]


def _normalize_docstring(docstring: str) -> str:
    """Normalize insignificant whitespace for documentation comparisons."""
    return inspect.cleandoc(docstring).strip()


def _extract_parameter_names(tool) -> set[str]:
    """
    Extract top-level tool argument names from the LangChain tool schema.

    The schema is the authoritative public input contract exposed to the LLM.
    """
    args_schema = getattr(tool, "args_schema", None)

    if args_schema is None:
        return set()

    model_fields = getattr(args_schema, "model_fields", None)

    if isinstance(model_fields, dict):
        return set(model_fields)

    fields = getattr(args_schema, "__fields__", None)

    if isinstance(fields, dict):
        return set(fields)

    return set()


def _extract_documented_parameters(docstring: str) -> set[str]:
    """
    Extract parameter names documented under the Args section.

    This intentionally supports the Google-style docstring format used by
    the agentic tool layer.
    """
    match = re.search(
        r"(?ms)^Args:\s*\n(.*?)(?:^\w[\w ]*:\s*$|\Z)",
        docstring,
    )

    if not match:
        return set()

    section = match.group(1)

    return set(
        re.findall(
            r"(?m)^\s{4}([A-Za-z_][A-Za-z0-9_]*)\s*:",
            section,
        )
    )

def _get_tool_callable(tool):
    """
    Return the underlying Python callable for both synchronous and
    asynchronous LangChain tools.
    """
    coroutine = getattr(tool, "coroutine", None)

    if coroutine is not None:
        return coroutine

    return getattr(tool, "func", None)

def test_all_agentic_tools_have_descriptions(app_config):
    """Every registered LangChain tool must expose a meaningful description."""
    tools = _build_tools(app_config)

    assert tools, "No agentic tools were registered."

    for registered_tool in tools:
        assert registered_tool.name, (
            "Agentic tool is missing a name."
        )

        assert registered_tool.description, (
            f"Tool '{registered_tool.name}' is missing a description."
        )

        assert registered_tool.description.strip(), (
            f"Tool '{registered_tool.name}' has an empty description."
        )


def test_all_agentic_tools_have_meaningful_inner_docstrings(app_config):
    """
    Every registered tool function must provide a complete agent-facing
    docstring with Args, Returns, and Important sections.
    """
    tools = _build_tools(app_config)

    for registered_tool in tools:
        tool_callable = _get_tool_callable(registered_tool)

        assert tool_callable, (
            f"Tool '{registered_tool.name}' has no underlying callable."
        )

        function_doc = inspect.getdoc(tool_callable)

        assert function_doc, (
            f"Tool '{registered_tool.name}' is missing an inner "
            "function docstring."
        )

        normalized_doc = _normalize_docstring(function_doc)

        assert len(normalized_doc) >= 120, (
            f"Tool '{registered_tool.name}' has a docstring that is too "
            f"short ({len(normalized_doc)} characters)."
        )

        assert "Args:" in normalized_doc, (
            f"Tool '{registered_tool.name}' docstring is missing "
            "'Args:'."
        )

        assert "Returns:" in normalized_doc, (
            f"Tool '{registered_tool.name}' docstring is missing "
            "'Returns:'."
        )

        assert "Important:" in normalized_doc, (
            f"Tool '{registered_tool.name}' docstring is missing "
            "'Important:'."
        )


def test_langchain_description_matches_inner_docstring(app_config):
    """
    Ensure LangChain exposes the same meaningful documentation declared by
    the actual tool function.
    """
    tools = _build_tools(app_config)

    for registered_tool in tools:
        tool_callable = _get_tool_callable(registered_tool)

        assert tool_callable, (
            f"Tool '{registered_tool.name}' has no underlying callable."
        )

        function_doc = inspect.getdoc(tool_callable)

        assert function_doc, (
            f"Tool '{registered_tool.name}' has no function docstring."
        )

        expected = _normalize_docstring(function_doc)
        actual = _normalize_docstring(registered_tool.description)

        assert actual == expected, (
            f"Tool '{registered_tool.name}' description does not match "
            "its inner function docstring.\n\n"
            f"Expected:\n{expected}\n\n"
            f"Actual:\n{actual}"
        )


def test_tool_docstrings_document_all_schema_parameters(app_config):
    """
    Every public input exposed by a tool schema should be documented under
    the Args section of its inner function docstring.
    """
    tools = _build_tools(app_config)

    for registered_tool in tools:
        tool_callable = _get_tool_callable(registered_tool)

        assert tool_callable, (
            f"Tool '{registered_tool.name}' has no underlying callable."
        )

        function_doc = inspect.getdoc(tool_callable)

        assert function_doc, (
            f"Tool '{registered_tool.name}' has no function docstring."
        )

        schema_parameters = _extract_parameter_names(
            registered_tool
        )

        documented_parameters = _extract_documented_parameters(
            function_doc
        )

        missing = schema_parameters - documented_parameters

        assert not missing, (
            f"Tool '{registered_tool.name}' does not document these "
            f"schema parameters in Args: {sorted(missing)}"
        )


@pytest.mark.parametrize(
    "factory",
    TOOL_FACTORIES,
    ids=lambda factory: factory.__name__,
)
def test_tool_factory_has_docstring(factory):
    """
    Every tool factory should also document its architectural responsibility.
    """
    factory_doc = inspect.getdoc(factory)

    assert factory_doc, (
        f"Tool factory '{factory.__name__}' is missing a docstring."
    )

    assert len(factory_doc.strip()) >= 40, (
        f"Tool factory '{factory.__name__}' has an insufficient "
        "docstring."
    )

def test_all_agentic_tools_have_unique_names(app_config):
    """Every registered agentic tool must have a unique LangChain name."""
    tools = _build_tools(app_config)

    names = [registered_tool.name for registered_tool in tools]

    assert len(names) == len(set(names)), (
        "Duplicate agentic tool names detected: "
        f"{names}"
    )

