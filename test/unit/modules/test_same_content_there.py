"""create_file's refusal of a file that holds what was to be written says so (M-245).

Where the session has no record of who made the file, a model took nine of its own results for
somebody else's. The server compares what it can read without moving data, and states the fact: it
does not say who made the file."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import files as files_api
from onedata_mcp.modules import files
from onedata_mcp.session_memory import SessionMemory
from onedata_mcp.tool_call import ToolCalls
from test.unit.k2val.fakefed import LOCAL_ID, OWNER_ID, FakeFed, Node, error
from test.unit.object_ids import file_id

FILE = "/sp/d/result.txt"
FID = file_id("a" * 32, "space")
HELD = b"92.5\n"
SAME = " It holds exactly the content you gave."


class Fed(FakeFed):
    def __init__(self) -> None:
        super().__init__()
        self.parent = Node(self.new_id("dir"), "d", self.add_space("sp"), "DIR")
        self.nodes[self.parent.fid] = self.parent
        self.unreadable = False
        self.hold(LOCAL_ID)

    def hold(self, provider: str, data: bytes = HELD) -> None:
        blocks = {provider: [[0, len(data)]]}
        self.nodes[FID] = Node(
            FID, "result.txt", self.parent.fid, "REG", size=len(data), data=data, blocks=blocks
        )

    def reads(self) -> int:
        gets = [path for method, _, path in self.requests if method == "GET"]
        return sum(path.endswith("/content") for path in gets)

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.unreadable and request.url.path.endswith("/content"):
            return error(403, "eacces")
        return await super().__call__(request)


@pytest.fixture
def fed(monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock) -> Fed:
    for name in [n for n in os.environ if n.startswith(("ONEDATA_MCP", "MCP_"))]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://local.k2val.datahub.test")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    # no record of who made a file, as where the session has forgotten or there is none
    monkeypatch.setattr(files, "session_memory", lambda _: None)
    fed = Fed()
    httpx_mock.add_callback(fed, is_reusable=True, is_optional=True)
    return fed


@pytest_asyncio.fixture
async def client(fed: Fed) -> AsyncIterator[Client]:
    app = FastMCP(name="onedata-mcp-test")
    app.add_middleware(ToolCalls())
    files.register_module(app)
    async with Client(app) as client:
        yield client


async def _refused(client: Client, content: str, **more: Any) -> str:
    arguments = {"path": FILE, "content": content, "create_parents": False, **more}
    result = await client.call_tool("create_file", arguments, raise_on_error=False)
    assert result.is_error
    return result.content[0].text


def _said(same: bool) -> str:
    return (
        f"Error calling tool 'create_file': File {FILE} already exists, and this server has no "
        f"record that you made it: nothing was written.{SAME if same else ''} If you did not make "
        "it, leave that file as it is, its metadata too: the task cannot go on, so tell the user "
        "that this file is in the way."
    )


@pytest.mark.asyncio
async def test_the_same_content_is_said_and_nothing_of_who_made_it(
    client: Client, fed: Fed
) -> None:
    assert await _refused(client, "92.5\n") == _said(True)
    assert await _refused(client, "92.5", ends_with_newline=True) == _said(True)  # as written
    assert fed.nodes[FID].data == HELD and fed.puts == []


@pytest.mark.asyncio
@pytest.mark.parametrize("content", ["29.1\n", "92.5", "92.5\n\n", ""])
async def test_other_content_is_refused_as_before(client: Client, fed: Fed, content: str) -> None:
    assert await _refused(client, content) == _said(False)
    assert fed.reads() == (len(content.encode()) == len(HELD))  # another size is not read


@pytest.mark.asyncio
async def test_what_cannot_be_read_is_refused_as_before(client: Client, fed: Fed) -> None:
    fed.unreadable = True
    assert await _refused(client, "92.5\n") == _said(False)


@pytest.mark.asyncio
async def test_a_large_file_is_not_read(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(files_api, "OWN_FILE_MAX_BYTES", len(HELD) - 1)
    assert await _refused(client, "92.5\n") == _said(False)
    assert fed.reads() == 0


@pytest.mark.asyncio
async def test_data_that_lies_elsewhere_is_not_brought_here(client: Client, fed: Fed) -> None:
    """A provider asked for content it does not hold copies it there, against a file that stays."""
    fed.hold(OWNER_ID)
    assert await _refused(client, "92.5\n") == _said(False)
    assert fed.reads() == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", [LOCAL_ID, OWNER_ID], ids=["held here", "held elsewhere"])
async def test_after_a_lost_answer_too_only_what_is_held_here_is_read(
    fed: Fed, provider: str
) -> None:
    """The comparison of `_file_after_lost_answer`: none where the data lie elsewhere."""
    fed.hold(provider)
    held = HELD if provider == LOCAL_ID else False
    assert await files_api._entry_with_content(FILE, HELD) == (FID, "REG", len(HELD), held)
    assert fed.reads() == int(provider == LOCAL_ID)


@pytest.mark.asyncio
async def test_where_a_call_aimed_data_elsewhere_is_not_brought_here(fed: Fed) -> None:
    """An earlier call was to put something there: still no read that would move data."""
    fed.hold(OWNER_ID)
    memory = SessionMemory()
    memory.put(files_api._AIMED, "sp/d", True, files_api._monotonic())
    said = await files_api.file_exists_message(memory, FILE, HELD)
    assert "has no record that you made it" in said and SAME not in said
    assert fed.reads() == 0
