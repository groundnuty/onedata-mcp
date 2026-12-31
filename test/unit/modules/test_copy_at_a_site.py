"""copy_file taken for a copy at a site (M-251).

Asked to make a copy at a site, models called copy_file, were refused and ended there. A refusal
of a call that shows that wish ends with the fact that schedule_file_replication makes a further
copy of a file's data at a site, and no new file. No call is spelled out."""

from __future__ import annotations

import os
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api.files import COPY_MAX_ENV
from onedata_mcp.inputs import InputNames
from onedata_mcp.modules import files, transfers
from onedata_mcp.tool_call import ToolCalls
from onedata_mcp.utils import OnedataApiError
from test.unit.k2val.fakefed import FakeFed, Node
from test.unit.object_ids import file_id

BIG, SMALL = "/sp/d/log.dat", "/sp/d/notes.txt"
LIMIT_MB = 1


class Fed(FakeFed):
    def __init__(self) -> None:
        super().__init__()
        self.list_spaces = True
        parent = Node(self.new_id("dir"), "d", self.add_space("sp"), "DIR")
        big = Node(file_id("a" * 32, "space"), "log.dat", parent.fid, "REG", size=2_000_000)
        small = Node(file_id("b" * 32, "space"), "notes.txt", parent.fid, "REG", size=4)
        self.nodes |= {n.fid: n for n in (parent, big, small)}

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        response = await super().__call__(request)
        if request.method != "GET" or not request.url.path.endswith("/spaces"):
            return response
        # as Oneprovider 25.0: each space of the listing names its providers
        providers = [{"providerId": p, "providerName": n} for p, n in self.PROVIDER_NAMES.items()]
        listed = [{**space, "providers": providers} for space in response.json()]
        return httpx.Response(200, json=listed)

    def copies(self) -> int:
        return sum(method == "PUT" for method, _, _ in self.requests)


@pytest.fixture(params=["off", "trash", "trash_only"])
def fed(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, request: pytest.FixtureRequest
) -> Fed:
    for name in [n for n in os.environ if n.startswith(("ONEDATA_MCP", "MCP_"))]:
        monkeypatch.delenv(name)
    for service in ("ONEPROVIDER", "ONEZONE"):
        monkeypatch.setenv(f"ONEDATA_{service}_HOST", "https://local.k2val.datahub.test")
        monkeypatch.setenv(f"ONEDATA_{service}_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.setenv(COPY_MAX_ENV, str(LIMIT_MB))
    monkeypatch.setenv("ONEDATA_MCP_DELETE_PROTECTION", request.param)
    fed = Fed()
    httpx_mock.add_callback(fed, is_reusable=True, is_optional=True)
    return fed


async def _refused(src: str, dst: str, *, replication: bool = True) -> str:
    app = FastMCP(name="onedata-mcp-test")
    app.add_middleware(InputNames())  # it fills in said_of_existing, as the server's does
    app.add_middleware(ToolCalls())
    for module in (files, transfers) if replication else (files,):
        module.register_module(app)
    async with Client(app) as client:
        arguments: dict[str, Any] = {"src_path": src, "dst_path": dst}
        result = await client.call_tool("copy_file", arguments, raise_on_error=False)
    assert result.is_error
    return result.content[0].text.removeprefix("Error calling tool 'copy_file': ")


@pytest.mark.asyncio
@pytest.mark.parametrize("path", [BIG, SMALL])
async def test_onto_itself_is_said_and_nothing_is_asked(fed: Fed, path: str) -> None:
    said = await _refused(path, path)
    assert said == f"{files.SAME_PATH} {files.FURTHER_COPY}"
    assert fed.requests == []  # before the file could be moved aside to make way for itself


@pytest.mark.asyncio
@pytest.mark.parametrize("dst", ["/sp/d/log_copy.dat", "/sp/d/copy_of_log.dat"])
async def test_a_target_named_as_the_copy_ends_the_size_refusal_with_the_fact(
    fed: Fed, dst: str
) -> None:
    said = await _refused(BIG, dst)
    assert said.startswith(f"'{BIG}' is 2000000 bytes, over this tool's limit of 1 MB")
    assert said.endswith(f"in its place. {files.FURTHER_COPY}")
    assert fed.copies() == 0


@pytest.mark.asyncio
async def test_a_site_where_the_space_belongs_is_said_to_be_one(fed: Fed) -> None:
    said = await _refused("/vistula-dc/abc", "/vistula-dc/abc_copy")
    site = '"vistula-dc" is a site, not a space: a path begins with a space.'
    assert said.endswith(f"{site} {files.FURTHER_COPY}")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("src", "dst"),
    [(BIG, "/sp/d/old.dat"), (BIG, "/sp/e/log_copy.dat"), ("/sp/d/none.txt", "/sp/d/x.txt")],
)
async def test_else_the_refusal_is_as_before(fed: Fed, src: str, dst: str) -> None:
    said = await _refused(src, dst)
    assert "schedule_file_replication" not in said and "is a site" not in said


@pytest.mark.asyncio
async def test_a_request_that_failed_is_not_answered_with_it(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def failed(*args: Any, **kwargs: Any) -> None:
        raise OnedataApiError("The copy did not finish within 150 s.")

    monkeypatch.setattr(files, "copy_file", failed)
    said = await _refused(SMALL, "/sp/d/notes_copy.txt")
    assert said == "The copy did not finish within 150 s."


@pytest.mark.asyncio
async def test_the_tool_that_is_not_offered_is_not_named(fed: Fed) -> None:
    assert await _refused(SMALL, SMALL, replication=False) == files.SAME_PATH
    assert "schedule_file_replication" not in await _refused(
        BIG, "/sp/d/log_copy.dat", replication=False
    )
