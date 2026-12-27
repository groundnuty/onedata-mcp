"""Both listings give a hundred entries when the call names no `limit` (M-210, design/66).

At ten, Gemma E4B marked the files of the first page and called it done, LFM3 and Ministral read
page after page, and the long page tokens were miscopied on the way.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastmcp import FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val.app import build_app
from benchmark.k2val.recording import RecordingApp
from onedata_mcp.tool_maturity import ALL_KNOWN
from test.unit.k2val.fakefed import LOCAL_HOST, ZONE_HOST, FakeFed, Node

LISTINGS = ["list_children", "list_files_recursively"]
# What Claude Code does with an answer by default (code.claude.com/docs/en/mcp, read 2026-12-27): a
# warning past 10,000 tokens; past 25,000 tokens or 50,000 characters the model gets a file's name.
SAVED_TO_A_FILE = 50_000


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", ZONE_HOST)
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture(scope="module")
def app() -> FastMCP:
    return build_app()


async def _listed(
    app: FastMCP, httpx_mock: HTTPXMock, tool: str, files: int, directory: str = "d", **more: Any
) -> tuple[dict[str, Any], list[Any]]:
    """The tool's answer for a directory of so many files, and the `limit` of each request."""
    fed = FakeFed()
    parent = Node(fed.new_id("dir"), directory, fed.add_space("sp"), "DIR")
    fed.nodes[parent.fid] = parent
    for n in range(files):
        file = Node(fed.new_id("file"), f"img_{n:04}.raw", parent.fid, "REG", size=4096)
        fed.nodes[file.fid] = file
    limits: list[Any] = []

    async def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(("/children", "/files")):
            limits.append(json.loads(request.content)["limit"])
        return await fed(request)

    httpx_mock.add_callback(answer, is_reusable=True)
    client = RecordingApp(app, allowed=frozenset(ALL_KNOWN))
    result = await client.call_tool(tool, {"parent_id_or_path": f"/sp/{directory}", **more})
    return result.structured_content, limits


@pytest.mark.parametrize("tool", LISTINGS)
@pytest.mark.asyncio
async def test_the_published_default_is_the_most_a_page_may_hold(app: FastMCP, tool: str) -> None:
    (limit,) = [
        t.parameters["properties"]["limit"] for t in await app.list_tools() if t.name == tool
    ]
    assert (limit["default"], limit["minimum"], limit["maximum"]) == (100, 1, 100)


@pytest.mark.parametrize("tool", LISTINGS)
@pytest.mark.asyncio
async def test_thirty_files_need_no_second_page(
    app: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    answer, limits = await _listed(app, httpx_mock, tool, 30)
    entries = answer["children" if tool == "list_children" else "files"]
    assert (len(entries), limits) == (30, [100])
    assert not answer.get("nextPageToken") and "more" not in answer


@pytest.mark.parametrize("tool", LISTINGS)
@pytest.mark.asyncio
async def test_a_limit_that_is_given_holds(app: FastMCP, httpx_mock: HTTPXMock, tool: str) -> None:
    _, limits = await _listed(app, httpx_mock, tool, 30, limit=10)
    assert limits == [10]


@pytest.mark.asyncio
async def test_only_returns_as_many_as_before(app: FastMCP, httpx_mock: HTTPXMock) -> None:
    """Up to a hundred without `limit`, and as many as a `limit` of ten says."""
    answer, _ = await _listed(app, httpx_mock, "list_children", 130, only="files")
    assert (len(answer["children"]), answer["count"]) == (100, 130)
    fewer = {"parent_id_or_path": "/sp/d", "only": "files", "limit": 10}
    client = RecordingApp(app, allowed=frozenset(ALL_KNOWN))
    answer = (await client.call_tool("list_children", fewer)).structured_content
    assert (len(answer["children"]), answer["count"]) == (10, 130)


@pytest.mark.parametrize("tool", LISTINGS)
@pytest.mark.parametrize(("directory", "at_most"), [("d", 20_000), ("deep" * 60, 45_000)])
@pytest.mark.asyncio
async def test_a_page_of_a_hundred_stays_below_what_a_client_puts_away(
    app: FastMCP, httpx_mock: HTTPXMock, tool: str, directory: str, at_most: int
) -> None:
    """With the attributes a call gets by default, also where each path has 250 characters."""
    answer, _ = await _listed(app, httpx_mock, tool, 100, directory)
    size = len(json.dumps(answer, ensure_ascii=False))
    assert 10_000 < size < at_most < SAVED_TO_A_FILE
