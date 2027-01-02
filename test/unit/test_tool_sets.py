"""The named tool sets that ONEDATA_MCP_TOOLS takes, and what the server says of what it leaves out
(design/72)."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import pytest

from onedata_mcp import tool_maturity as tm
from onedata_mcp import tool_sets

READ = "finding and reading files and their metadata"
CHANGE = "creating or changing files and their metadata"
DELETE = "deleting files"
WHERE = "seeing where data are stored and how they are transferred"
COPY_TO = "copying data to a chosen site"
FREE = "freeing storage at a site"
RULES = "choosing or removing placement rules"
READY = "checking that data are ready for an analysis"
MAKE = "making data ready for an analysis"

# what the notice names for each way of starting the server
LEFT_OUT = {
    "all": [],
    "files": [WHERE, COPY_TO, FREE, RULES, READY, MAKE],
    "placement": [READ, CHANGE, DELETE, READY],
    "readiness": [READ, CHANGE, DELETE, WHERE, COPY_TO, FREE, RULES],
    "reading": [CHANGE, DELETE, COPY_TO, FREE, RULES, MAKE],
    "files,placement": [READY],
    "files,placement,readiness": [],
    "reading,readiness": [CHANGE, DELETE, COPY_TO, FREE, RULES],
    "ensure_readiness": [READ, CHANGE, DELETE, WHERE, COPY_TO, FREE, RULES],
}
PARTITION = ("files", "placement", "readiness")


def _server(
    monkeypatch: pytest.MonkeyPatch,
    tools: str | None = None,
    *,
    preview: bool = False,
    writable: bool = True,
) -> Any:
    for name in (tm.TOOLS_ENV, tm.MATURITY_ENV, "ONEDATA_MCP_EXPERIMENTAL"):
        monkeypatch.delenv(name, raising=False)
    if tools is not None:
        monkeypatch.setenv(tm.TOOLS_ENV, tools)
    if preview:
        monkeypatch.setenv("ONEDATA_MCP_EXPERIMENTAL", "1")
    monkeypatch.setattr("onedata_mcp.main.resolve_register_write_tools_sync", lambda: writable)
    from onedata_mcp import main

    return main._create_onedata_mcp_server()


async def _names(server: Any) -> set[str]:
    return {tool.name for tool in await server.list_tools()}


def _off(instructions: str) -> list[str]:
    """The abilities that the notice names."""
    said = re.search(r"without these abilities: (.*?)\. If a task", instructions)
    return said[1].split("; ") if said else []


# --- the sets -------------------------------------------------------------------------------------


def test_every_tool_stands_in_exactly_one_set() -> None:
    """A new tool is put in a set, or this fails (`registered_surface` is held to the live
    registration by test_experimental)."""
    sets = [tool_sets.SETS[name] for name in PARTITION]
    assert frozenset().union(*sets) == tm.registered_surface(True)
    assert sum(len(one) for one in sets) == len(tm.registered_surface(True))
    assert tool_sets.SETS["all"] == tm.registered_surface(True)
    assert not tool_sets.SETS.keys() & tm.registered_surface(True)  # no name means both


@pytest.mark.asyncio
async def test_reading_is_every_tool_that_changes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    tools = await _server(monkeypatch, preview=True).list_tools()
    assert tool_sets.SETS["reading"] == {
        t.name for t in tools if t.annotations and t.annotations.readOnlyHint
    }


def test_the_kinds_cover_every_tool() -> None:
    covered = frozenset().union(*(tools for _, tools in tool_sets.KINDS))
    assert covered == tm.registered_surface(True)


@pytest.mark.asyncio
async def test_no_definition_names_a_tool_outside_its_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """A description must not send a model to a tool that it does not have (design/10, gate 2)."""
    tools = await _server(monkeypatch, preview=True).list_tools()
    texts = {t.name: f"{t.description} {json.dumps(t.parameters)}" for t in tools}
    for name, members in tool_sets.SETS.items():
        pointed = {
            (tool, other)
            for tool in members
            for other in texts.keys() - members
            if re.search(rf"\b{other}\b", texts[tool])
        }
        assert not pointed, name


# --- the setting ----------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sets_and_tool_names_are_mixed(monkeypatch: pytest.MonkeyPatch) -> None:
    server = _server(monkeypatch, "readiness, get_transfer,list_children")
    assert await _names(server) == {
        "check_readiness",
        "ensure_readiness",
        "get_transfer",
        "list_children",
    }


@pytest.mark.parametrize("preview", [False, True])
@pytest.mark.asyncio
async def test_a_set_holds_the_preview_tools_only_with_the_flag(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, preview: bool
) -> None:
    with caplog.at_level(logging.WARNING, logger="onedata_mcp.tool_maturity"):
        server = _server(monkeypatch, "files", preview=preview)
        names = await _names(server)
    assert names == tool_sets.FILES & tm.registered_surface(preview)
    assert "not registered" not in caplog.text  # no warning for a set's preview tools


@pytest.mark.parametrize("wrong", ["file", "files,list_childs", "Reading"])
def test_a_wrong_name_stops_the_server_and_names_the_sets(
    monkeypatch: pytest.MonkeyPatch, wrong: str
) -> None:
    with pytest.raises(ValueError, match=r"\(all, files, placement, readiness, reading\)"):
        _server(monkeypatch, wrong)


# --- the notice -----------------------------------------------------------------------------------


@pytest.mark.parametrize("tools", [None, "all", "files,placement,readiness"])
def test_nothing_is_said_when_every_tool_is_there(
    monkeypatch: pytest.MonkeyPatch, tools: str | None
) -> None:
    from onedata_mcp import main

    assert _server(monkeypatch, tools).instructions == main._BASE_INSTRUCTIONS


@pytest.mark.parametrize(("tools", "off"), LEFT_OUT.items(), ids=list(LEFT_OUT))
@pytest.mark.asyncio
async def test_the_notice_names_what_is_off_by_kind(
    monkeypatch: pytest.MonkeyPatch, tools: str, off: list[str]
) -> None:
    from onedata_mcp import main

    server = _server(monkeypatch, tools)
    assert _off(server.instructions) == off
    assert server.instructions.startswith(main._BASE_INSTRUCTIONS.rstrip())
    assert not [name for name in tm.registered_surface(True) if name in server.instructions]
    # every tool that is left out is of a kind that is named; but for check_readiness beside
    # ensure_readiness, which checks too
    offered = await _names(server)
    named = frozenset().union(*(tools for kind, tools in tool_sets.KINDS if kind in off), ())
    unnamed = tm.registered_surface(False) - offered - named
    assert unnamed == ({"check_readiness"} if tools == "ensure_readiness" else set())


def test_the_notice_is_two_sentences(monkeypatch: pytest.MonkeyPatch) -> None:
    from onedata_mcp import main

    said = _server(monkeypatch, "files,placement").instructions
    assert said.removeprefix(main._BASE_INSTRUCTIONS.rstrip()).strip() == (
        f"This server is set up without these abilities: {READY}. If a task needs one of them, "
        "tell the user that this server does not offer it, and do nothing else in its place."
    )


def test_a_kind_with_one_tool_left_is_not_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """A list of single tools that takes away a part of a kind says nothing of that kind."""
    every_tool_but_one = ",".join(sorted(tm.STABLE - {"get_file_metadata"}))
    assert _off(_server(monkeypatch, every_tool_but_one).instructions) == []


def test_a_read_only_token_is_told_too(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _off(_server(monkeypatch, writable=False).instructions) == [
        CHANGE,
        DELETE,
        COPY_TO,
        FREE,
        RULES,
        MAKE,
    ]


@pytest.mark.parametrize(
    ("tools", "experimental_text"),
    [("placement", False), ("readiness", False), ("files", True), ("reading", True)],
)
def test_the_preview_text_is_given_only_where_every_tool_it_names_is_offered(
    monkeypatch: pytest.MonkeyPatch, tools: str, experimental_text: bool
) -> None:
    said = _server(monkeypatch, tools, preview=True).instructions
    assert ("`get_file_attributes`" in said) is experimental_text
    assert _off(said)
