"""Refusals that asked for something their reader cannot do (M-172, M-176, M-178, M-179, M-180,
design/60): open a web page, check a token, call again for ever, use tools that are not offered. Now
each says what is wrong, and then the call or what to tell the user."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP

from onedata_mcp.api import files, qos
from onedata_mcp.tool_maturity import OFFERED_TOOLS
from test.unit import test_lost_writes as lost
from test.unit.k2val.fakefed import error
from test.unit.test_lost_writes import FILE, NEW, NOT, Fed

fed = lost.fed
app = lost.app


@pytest_asyncio.fixture
async def client(fed: Fed, app: FastMCP) -> AsyncIterator[Client]:
    async with Client(app) as client:
        yield client


async def refused(client: Client, tool: str, **arguments: Any) -> str:
    is_error, text = await lost._call(client, tool, arguments)
    assert is_error, text
    return text


# --- an input that is missing or has a wrong value (M-178) ----------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments", "said"),
    [
        ("set_file_metadata", {"metadata_type": "json"}, "file_id_or_path is missing; metadata is"),
        (
            "set_file_metadata",
            {"file_id_or_path": FILE, "metadata_type": "json", "metadata": 7},
            "metadata must be a text; got 7.",
        ),
        (
            "add_file_qos_requirement",
            {"file_id_or_path": FILE, "expression": "geo=EU", "replicas_num": "two"},
            'replicas_num must be a whole number; got "two".',
        ),
        (
            "add_file_qos_requirement",
            {"file_id_or_path": FILE, "expression": "geo=EU", "replicas_num": 0},
            "replicas_num must be greater than or equal to 1; got 0.",
        ),
        (
            "list_space_transfers",
            {"space_id": "sp", "state": "done"},
            "state must be 'waiting', 'ongoing' or 'ended'; got \"done\".",
        ),
        (
            "get_file_metadata",
            {"file_id_or_path": FILE, "metadata_types": "json"},
            'metadata_types must be a list; got "json".',
        ),
        ("check_readiness", {"extent": [{"files": ["a"]}]}, "extent[0].dataset is missing."),
        ("check_readiness", {"extent": [{"dataset": "/sp/d", "files": []}]}, "extent[0].files is"),
        ("ensure_readiness", {}, "extent is missing."),
        (
            "create_file",
            {"path": NEW, "content": {"a": 1}, "create_parents": "maybe"},
            'content must be a text; got {"a": 1}; create_parents must be true or false; got '
            '"maybe".',
        ),
        (
            "set_file_xattrs",  # takes an object or a text: told of the one that came further
            {"file_id_or_path": FILE, "xattrs": {"a": 1}},
            "xattrs.a must be a text; got 1.",
        ),
    ],
)
async def test_a_wrong_input_is_named_with_what_it_must_be(
    client: Client, fed: Fed, tool: str, arguments: dict[str, Any], said: str
) -> None:
    text = await refused(client, tool, **arguments)
    assert text.startswith(said)
    assert text.endswith(f". Nothing was done: correct it and call {tool} again.")
    for theirs in ("pydantic", "https://", "validation error", "[type=", "Value error", ".. "):
        assert theirs not in text
    assert fed.requests == [] and fed.sent == []


@pytest.mark.asyncio
async def test_a_long_value_is_cut(client: Client) -> None:
    text = await refused(client, "create_file", path=NEW, content={"a": "x" * 5000})
    assert len(text) < 250


@pytest.mark.asyncio
@pytest.mark.parametrize("metadata", [{"reviewed": False}, [1, "ż"], '{"reviewed": false}'])
async def test_metadata_given_as_an_object_is_taken_as_its_text(
    client: Client, fed: Fed, metadata: Any
) -> None:
    arguments = {"file_id_or_path": FILE, "metadata_type": "json", "metadata": metadata}
    await client.call_tool("set_file_metadata", arguments)
    given = json.loads(metadata) if isinstance(metadata, str) else metadata
    assert fed.by_path(FILE).meta == given


@pytest.mark.asyncio
async def test_an_object_is_no_rdf(client: Client, fed: Fed) -> None:
    text = await refused(
        client, "set_file_metadata", file_id_or_path=FILE, metadata_type="rdf", metadata={"a": 1}
    )
    assert text.startswith(
        "Nothing was changed: RDF metadata is taken as RDF/XML only, and this is not XML. "
    )
    assert fed.sent == []


@pytest.mark.asyncio
async def test_the_published_input_is_still_a_text(app: FastMCP) -> None:
    tool = await app.get_tool("set_file_metadata")
    assert tool.parameters["properties"]["metadata"] == {
        "description": "Metadata content to set",
        "type": "string",
    }


# --- empty metadata (M-179) -----------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("metadata_type", ["json", "custom", "rdf", "xattrs"])
@pytest.mark.parametrize("empty", ["", " \n"])
async def test_empty_metadata_is_refused_before_any_request(
    client: Client, fed: Fed, metadata_type: str, empty: str
) -> None:
    fed.by_path(FILE).meta = {"rows": "2"}
    text = await refused(
        client,
        "set_file_metadata",
        file_id_or_path=FILE,
        metadata_type=metadata_type,
        metadata=empty,
    )
    assert text == (
        "Nothing was changed: metadata is empty. Give what is to be set, such as '{\"a\": 1}'. To "
        f'read the file\'s metadata, call get_file_metadata(file_id_or_path="{FILE}").'
    )
    assert fed.requests == [] and fed.by_path(FILE).meta == {"rows": "2"}


# --- a tool is named only where it is offered -----------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments", "named"),
    [
        ("create_file", {"path": "/sp/d/archive", "content": ""}, "create_directory"),
        (
            "set_file_metadata",
            {"file_id_or_path": FILE, "metadata_type": "json", "metadata": ""},
            "get_file_metadata",
        ),
    ],
)
async def test_the_other_tool_is_named_only_where_it_is_offered(
    fed: Fed, app: FastMCP, tool: str, arguments: dict[str, Any], named: str
) -> None:
    for offered in ({tool}, {tool, named}):
        token = OFFERED_TOOLS.set(frozenset(offered))
        try:
            with pytest.raises(Exception, match="Nothing was") as failed:
                await app.call_tool(tool, arguments)
        finally:
            OFFERED_TOOLS.reset(token)
        assert (named in str(failed.value)) == (named in offered)


# --- what to tell the user ------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_file_over_the_limit_is_not_to_be_replaced_by_another(
    client: Client, fed: Fed
) -> None:
    fed.by_path(FILE).size = 6_000_009
    for extra in ({}, {"first_characters": 50}):
        assert await refused(client, "download_file", file_id_or_path=FILE, **extra) == (
            f"'{FILE}' is 6000009 bytes, over this tool's limit of 5242880, so its content was not "
            "read. Tell the user so. Do not write another file in its place."
        )


@pytest.mark.asyncio
async def test_a_directory_is_not_a_file_to_read(client: Client) -> None:
    assert await refused(client, "download_file", file_id_or_path="/sp/d") == (
        "'/sp/d' is a directory, and this tool reads one file. Give the path of a file in it."
    )


@pytest.mark.asyncio
async def test_a_move_to_another_space_names_no_way_that_loses_data(
    client: Client, fed: Fed
) -> None:
    assert await refused(client, "move_file", src_path=FILE, dst_path="/other/b.txt") == (
        "Nothing was moved: a file or directory can be moved only within its space, 'sp', and "
        "dst_path is in the space 'other'. Tell the user so. Do not copy and delete it instead "
        "unless the user asks for that."
    )
    assert fed.requests == []


@pytest.mark.asyncio
async def test_an_id_of_no_rule_says_where_the_ids_are(client: Client) -> None:
    whole = "c84f669f9522c46976fee490d80651f0ch5a10"
    text = await refused(client, "get_qos_requirement", qos_id=whole)
    assert "status=404" in text  # Onedata's own, where it does not say that it is not there


@pytest.mark.asyncio
async def test_a_rule_that_onedata_says_is_not_there(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    whole = "c84f669f9522c46976fee490d80651f0ch5a10"
    gone = httpx.Response(404, json={"error": {"id": "notFound"}})
    monkeypatch.setattr(fed, "_qos_one", lambda *_: gone)
    text = await refused(client, "get_qos_requirement", qos_id=whole)
    assert text.startswith(
        f"No QoS requirement has the id '{whole}' now. {qos._WHERE_IDS_ARE} [Onedata API"
    )


@pytest.mark.asyncio
async def test_no_access_is_for_the_user_to_know(client: Client, fed: Fed) -> None:
    fed.faults = [(NOT, error(403, "eacces"))]
    text = await refused(client, "create_directory", path="/sp/d/new")
    assert "Calling again will not help: tell the user so." in text


def test_what_a_404_without_a_reason_and_a_failing_provider_ask_for() -> None:
    bare = files._bare_404_hint("path '/s/f'", "it may not exist")
    assert "token's access" not in bare and bare.endswith(
        "Check the path or id. If it is right, tell the user that this provider does not find it, "
        "or does not show it to this token."
    )
    failing = files.OnedataApiError("x", {"status_code": 500, "body": {}})
    assert files._unconfirmed_hint("path '/s/f'", failing).endswith(
        "Check the path or id, and make the same call once more. If it fails again, tell the user "
        "that the provider failed."
    )


def test_a_rule_whose_status_is_not_known_is_not_added_again() -> None:
    assert qos.status_note(None, None) == (
        "It was added, so do not add it again. Its status could not be read afterwards."
    )


# --- the published definitions (M-180, M-181) -----------------------------------------------------


@pytest.mark.asyncio
async def test_no_definition_sends_its_reader_to_a_document_it_does_not_have(app: FastMCP) -> None:
    for tool in await app.list_tools():
        published = json.dumps([tool.description, tool.parameters], ensure_ascii=False)
        for elsewhere in ("research/", "design/", ".md", "federation's docs", "delete_file inst"):
            assert elsewhere not in published, (tool.name, elsewhere)


@pytest.mark.asyncio
async def test_the_rules_expression_says_where_the_labels_are_and_names_no_tool(
    app: FastMCP,
) -> None:
    tools = {tool.name: tool for tool in await app.list_tools()}
    said = tools["add_file_qos_requirement"].parameters["properties"]["expression"]["description"]
    assert "are in the listing of your spaces (storageQosLabels)" in said
    assert not [name for name in tools if name in said]


@pytest.mark.asyncio
async def test_a_move_names_no_way_around_its_space(app: FastMCP) -> None:
    description = (await app.get_tool("move_file")).description
    assert "a move to\nanother space is refused" in description
    assert "download_file" not in description and "delete_file" not in description
