"""No published tool lists an input after a nested one (design/35).

A small model writes a call's arguments in the schema's order, and after a nested input it may
miscount the closing brackets: an input still to come then lands outside the arguments (M-97).
"""

from __future__ import annotations

import inspect
import pkgutil
from importlib import import_module
from typing import Any

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp import modules
from onedata_mcp import tool_maturity as tm

# tool name -> why its nested input may come before another input. None today.
EXCEPTIONS: dict[str, str] = {}

SCALARS = ("string", "integer", "number", "boolean", "null")


def _is_flat(schema: dict[str, Any], defs: dict[str, Any], *, in_array: bool = False) -> bool:
    """A scalar, a list of scalars (a list of strings is not nested), or a choice of these.
    An object, a list of objects and a free-form JSON value are nested."""
    if "$ref" in schema:
        return _is_flat(defs[schema["$ref"].rsplit("/", 1)[-1]], defs, in_array=in_array)
    choices = schema.get("anyOf") or schema.get("oneOf") or schema.get("allOf")
    if choices:
        return all(_is_flat(choice, defs, in_array=in_array) for choice in choices)
    if schema.get("type") == "array" and not in_array:
        return _is_flat(schema.get("items", {}), defs, in_array=True)
    return schema.get("type") in SCALARS


def _out_of_order(input_schema: dict[str, Any]) -> list[str]:
    """The lists ('properties', 'required') in which a flat input follows a nested one."""
    properties = input_schema.get("properties", {})
    defs = input_schema.get("$defs", {})
    flat = {name: _is_flat(schema, defs) for name, schema in properties.items()}
    orders = {"properties": list(properties), "required": input_schema.get("required", [])}
    # flat inputs first, then nested ones: False sorts before True
    return [
        where
        for where, names in orders.items()
        if [not flat[n] for n in names] != sorted(not flat[n] for n in names)
    ]


def _every_tool_server() -> FastMCP:
    """Every module under onedata_mcp.modules, registered with the preview flag on."""
    server = FastMCP(name="test")
    for info in pkgutil.iter_modules(modules.__path__):
        register = import_module(f"{modules.__name__}.{info.name}").register_module
        preview = "experimental" in inspect.signature(register).parameters
        register(server, **({"experimental": True} if preview else {}))
    return server


@pytest.mark.asyncio
async def test_every_published_tool_lists_its_nested_input_last() -> None:
    async with Client(_every_tool_server()) as client:
        tools = await client.list_tools()

    assert {tool.name for tool in tools} == tm.registered_surface(True)
    broken = {tool.name: where for tool in tools if (where := _out_of_order(tool.inputSchema))}
    assert set(broken) == set(EXCEPTIONS), f"a nested input is not last: {broken}"


@pytest.mark.parametrize(
    ("first", "flat"),
    [
        ({"type": "string"}, True),
        ({"type": "array", "items": {"type": "string"}}, True),
        ({"anyOf": [{"type": "string"}, {"type": "null"}]}, True),
        ({"type": "object"}, False),
        ({"$ref": "#/$defs/Item"}, False),
        ({"type": "array", "items": {"$ref": "#/$defs/Item"}}, False),
        ({"type": "array", "items": {"type": "array", "items": {"type": "string"}}}, False),
        ({"anyOf": [{"type": "object"}, {"type": "string"}]}, False),
        ({}, False),
    ],
)
def test_what_counts_as_nested(first: dict[str, Any], flat: bool) -> None:
    schema = {
        "properties": {"first": first, "second": {"type": "integer"}},
        "required": ["first", "second"],
        "$defs": {"Item": {"type": "object"}},
    }
    assert _out_of_order(schema) == ([] if flat else ["properties", "required"])
