"""download_file's answer names its file first (M-239).

A model that reads many files in one round has only the order of the answers to go by: Ministral 3
8B, after reading 17 and 20 in a round, mixed them up. The answer begins with `file`: the path the
call gave; for an id, the path as the attribute read that the tool makes anyway has it, or else the
id. No request is added and the content is as before, byte for byte.
"""

from __future__ import annotations

import json
from urllib.parse import quote

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.modules import files as files_module
from test.unit.object_ids import file_id

API = "https://provider.example/api/v3/oneprovider"
FID = file_id("a" * 32, "space")
PATH = "/space/records/r-07.txt"
RAW = b"file: /space/other.txt\nvalue 7\n"  # content that looks like a name stays content


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def mcp() -> FastMCP:
    server = FastMCP(name="onedata-mcp-test")
    files_module.register_module(server)
    return server


def _attributes(httpx_mock: HTTPXMock, **more: object) -> None:
    attributes = {"type": "REG", "size": len(RAW), **more}
    httpx_mock.add_response(method="GET", url=f"{API}/data/{FID}", json=attributes)
    httpx_mock.add_response(method="GET", url=f"{API}/data/{FID}/content", content=RAW)


async def _download(mcp: FastMCP, **arguments: object) -> dict:
    async with Client(mcp) as client:
        result = await client.call_tool("download_file", arguments)
    answer = json.loads(result.content[0].text)
    assert list(answer) == list(result.structured_content)
    return answer


@pytest.mark.asyncio
async def test_read_by_its_id_a_file_is_named_by_its_path(
    httpx_mock: HTTPXMock, mcp: FastMCP
) -> None:
    """With the two requests that were made before: the attributes and the content."""
    _attributes(httpx_mock, path=PATH)
    answer = await _download(mcp, file_id_or_path=FID)
    assert list(answer)[0] == "file" and answer["file"] == PATH
    assert answer["content"].encode() == RAW and answer["size_bytes"] == len(RAW)
    asked = [(r.method, r.url.path.rsplit("/", 1)[1]) for r in httpx_mock.get_requests()]
    assert asked == [("GET", FID), ("GET", "content")]
    body = json.loads(httpx_mock.get_requests()[0].content)
    assert "path" in body["attributes"]


@pytest.mark.asyncio
async def test_where_the_read_gives_no_path_the_file_is_named_as_it_was_given(
    httpx_mock: HTTPXMock, mcp: FastMCP
) -> None:
    _attributes(httpx_mock)
    answer = await _download(mcp, file_id_or_path=FID)
    assert answer["file"] == FID


@pytest.mark.asyncio
async def test_the_start_of_a_file_is_named_too(httpx_mock: HTTPXMock, mcp: FastMCP) -> None:
    _attributes(httpx_mock, path=PATH)
    answer = await _download(mcp, file_id_or_path=FID, first_characters=4)
    assert list(answer) == ["file", "size_bytes", "content", "note"]
    assert (answer["file"], answer["content"]) == (PATH, "file")


@pytest.mark.asyncio
async def test_a_path_is_named_as_given_though_the_read_has_another(
    httpx_mock: HTTPXMock, mcp: FastMCP
) -> None:
    """Of a file with two names (a hard link) the attribute read gives one, perhaps the other."""
    httpx_mock.add_response(
        method="POST",
        url=f"{API}/lookup-file-id/{quote(PATH, safe='')}",
        json={"fileId": FID},
        is_reusable=True,
    )
    _attributes(httpx_mock, path="/space/records/other-name.txt")
    assert (await _download(mcp, file_id_or_path=PATH))["file"] == PATH
