"""An error about one file names it (M-244).

A refusal passed on from Onedata gives a long id and no path: asked which of twenty marks was
refused, a model named the file beside. The file the caller gave stands before the text, which is
as before."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware
from pytest_httpx import HTTPXMock

from benchmark.k2val.app import build_app
from onedata_mcp.answers import FileNamedInErrors
from onedata_mcp.inputs import InputNames
from onedata_mcp.modules import files, metadata
from onedata_mcp.tool_call import ToolCalls
from test.unit.k2val.fakefed import FakeFed, Node
from test.unit.object_ids import file_id

FILE = "/sp/d/data_1.bin"
FID = file_id("a" * 32, "space")
EACCES = {"error": {"id": "posix", "details": {"errno": "eacces"}, "description": "eacces."}}


class Fed(FakeFed):
    """Onedata refuses every write of metadata, every new file and every listing."""

    def __init__(self) -> None:
        super().__init__()
        parent = Node(self.new_id("dir"), "d", self.add_space("sp"), "DIR")
        file = Node(FID, "data_1.bin", parent.fid, "REG", meta={"level": 1})
        self.nodes |= {parent.fid: parent, file.fid: file}

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        listing = request.method == "GET" and request.url.path.endswith("/children")
        if request.method == "PUT" or listing:
            return httpx.Response(403, json=EACCES)
        return await super().__call__(request)


@pytest.fixture(autouse=True)
def fed(monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock) -> Fed:
    for name in [n for n in os.environ if n.startswith(("ONEDATA_MCP", "MCP_"))]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://local.k2val.datahub.test")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    fed = Fed()
    httpx_mock.add_callback(fed, is_reusable=True, is_optional=True)
    return fed


def _server(named: bool) -> FastMCP:
    app = FastMCP(name="onedata-mcp-test")
    app.add_middleware(InputNames())
    if named:
        app.add_middleware(FileNamedInErrors())
    app.add_middleware(ToolCalls())
    for module in (files, metadata):
        module.register_module(app)
    return app


@pytest_asyncio.fixture
async def clients() -> AsyncIterator[tuple[Client, Client]]:
    async with Client(_server(False)) as before, Client(_server(True)) as named:
        yield before, named


async def _error(client: Client, tool: str, arguments: dict[str, Any]) -> str:
    result = await client.call_tool(tool, arguments, raise_on_error=False)
    assert result.is_error, result.content
    return result.content[0].text


def _mark(given: str, **more: Any) -> dict[str, Any]:
    arguments = {"file_id_or_path": given, "metadata_type": "json", "metadata": '{"a": 1}'}
    return {**arguments, **more}


@pytest.mark.asyncio
@pytest.mark.parametrize("given", [FILE, FID])
async def test_a_refusal_passed_on_begins_with_the_file_given(
    clients: tuple[Client, Client], given: str
) -> None:
    """By id too: an id in the address of Onedata's request is no naming. The rest is as before."""
    before, named = clients
    old = await _error(before, "set_file_metadata", _mark(given))
    own = "Error calling tool 'set_file_metadata': "
    assert old.startswith(f"{own}Onedata API request failed: PUT /data/{FID}/metadata/json")
    new = await _error(named, "set_file_metadata", _mark(given))
    assert new == f"{own}{given}: {old.removeprefix(own)}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments", "given"),
    [
        ("set_file_metadata", _mark(FILE, metadata="null"), FILE),  # our own, which names none
        ("set_file_metadata", _mark(FILE, metadata="[1]"), FILE),
        ("set_file_metadata", _mark("/sp/d", metadata="null"), "/sp/d"),  # not data_1's
        ("create_file", {"path": FILE, "content": "1\n"}, FILE),  # Onedata's address lacks /sp
    ],
)
async def test_an_error_that_names_no_file_gets_the_one_given(
    clients: tuple[Client, Client], tool: str, arguments: dict[str, Any], given: str
) -> None:
    before, named = clients
    old, new = [await _error(c, tool, arguments) for c in (before, named)]
    own = f"Error calling tool '{tool}': "
    head = own if old.startswith(own) else ""
    assert new == f"{head}{given}: {old.removeprefix(head)}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        # named already, in our words
        ("get_file_metadata", {"file_id_or_path": "/sp/d/none.txt"}),
        ("set_file_metadata", _mark("/sp/d/none.txt")),
        ("create_file", {"path": FILE, "content": "1\n", "create_parents": False}),
        ("list_children", {"parent_id_or_path": "/sp/d"}),
        # an input that is refused, two files, a search, and an input under another name
        ("list_children", {"parent_id_or_path": FILE, "limit": 0}),
        ("copy_file", {"src_path": "/sp/d/none.txt", "dst_path": "/sp/d/new.txt"}),
        ("query_by_metadata", {"space": "nospace", "predicate": "a=1", "path": "/elsewhere"}),
        ("set_file_metadata", {"file_path": FILE, "metadata": "{}"}),
    ],
)
async def test_else_the_error_is_as_before(
    clients: tuple[Client, Client], tool: str, arguments: dict[str, Any]
) -> None:
    before, named = clients
    assert await _error(named, tool, arguments) == await _error(before, tool, arguments)


@pytest.mark.parametrize(
    ("text", "given", "names"),
    [
        ('Path "/sp/d/x" not found', "/sp/d", False),
        ("File /sp/a.txt.bak already exists", "/sp/a.txt", False),
        ("File /sp/a.txt~ already exists", "/sp/a.txt", False),
        ("File /dir./sp/a.txt already exists", "/sp/a.txt", False),
        ("Nothing was copied to /sp/a.txt.", "/sp/a.txt", True),
        ('get_file_metadata(file_id_or_path="/sp/a.txt").', "/sp/a.txt", True),
        ("[Onedata API request failed: PUT /data/r1/path/d/a.txt (status=403)]", "d/a.txt", False),
        ("PUT /data/00AB/metadata/json (status=403)", "json", False),
    ],
)
def test_what_counts_as_naming_the_file(text: str, given: str, names: bool) -> None:
    from onedata_mcp.answers import _names_it

    assert _names_it(text, given) is names


@pytest.mark.asyncio
@pytest.mark.parametrize("given", ["/sp/d/data_1.bin\n", "\n"])
async def test_a_name_with_a_newline_is_escaped_not_cut(
    clients: tuple[Client, Client], given: str
) -> None:
    _, named = clients
    # refused before the path is looked up, so that the words do not hold it
    error = await _error(named, "set_file_metadata", _mark(given, metadata_type="nope"))
    assert error.startswith(f"Error calling tool 'set_file_metadata': {given!r}: ")


@pytest.mark.asyncio
async def test_the_error_stays_the_same_one_with_its_cause() -> None:
    """For the tracing outside, and whatever else reads it."""
    seen: list[BaseException] = []

    class Outer(Middleware):
        async def on_call_tool(self, context: Any, call_next: Any) -> Any:
            try:
                return await call_next(context)
            except Exception as e:
                seen.append(e)
                raise

    app = FastMCP(name="onedata-mcp-test")
    app.add_middleware(Outer())
    app.add_middleware(FileNamedInErrors())
    files.register_module(app)
    async with Client(app) as client:
        await _error(client, "set_file_metadata", _mark(FILE, metadata="null"))
    assert isinstance(seen[0], ToolError) and isinstance(seen[0].__cause__, ValueError)


def test_the_server_and_the_panels_server_name_files_between_the_other_two() -> None:
    from onedata_mcp.main import mcp as main

    for server in (main, build_app()):
        kinds = [type(m) for m in server.middleware]
        ours = [k for k in kinds if k in (FileNamedInErrors, InputNames, ToolCalls)]
        assert ours == [InputNames, FileNamedInErrors, ToolCalls]
