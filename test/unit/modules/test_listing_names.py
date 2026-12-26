"""A listing's entries say which file each one is, whatever attributes were asked for (M-158).

GLM-4.7-Flash listed a directory for `size` and `mtime`, got entries of those two only, could not
tell which was which, and gave the task up. So each entry of `list_files_recursively` carries its
`path`, and each entry of `list_children` its `name`, as `get_file_attributes`' answer carries the
name (M-33). The fake here answers as Onedata does, with the attributes asked for and no others;
a recursive listing's paths are relative to the listed directory, a listing of entries' absolute.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api.files import DEFAULT_FILE_ATTRIBUTE_KEYS
from onedata_mcp.api.files import list_files_recursively as api_list_files_recursively
from onedata_mcp.modules import files as files_module
from test.unit.object_ids import file_id

DIR = "/Alpha/x/d"
DIR_ID = file_id("dir-d", "s0")
DEFAULT = list(DEFAULT_FILE_ATTRIBUTE_KEYS)
SIXTY_FOUR = [f"xattr.k{i}" for i in range(64)]


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token-z")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def files_mcp() -> FastMCP:
    mcp = FastMCP(name="onedata-mcp-test")
    files_module.register_module(mcp)
    return mcp


def _attributes(relative: str, kind: str, path: str) -> dict[str, Any]:
    return {
        "path": path,
        "name": relative.rsplit("/", 1)[-1],
        "type": kind,
        "size": len(relative),
        "posixPermissions": "664",
        "atime": 1,
        "mtime": 2,
    }


class Provider:
    """One directory, DIR: the file `a.dat`, and the file `b.dat` in its subdirectory `sub`."""

    def __init__(self) -> None:
        self.requests: list[str] = []
        self.asked: list[list[str]] = []  # the `attributes` of each listing request

    def __call__(self, request: httpx.Request) -> httpx.Response:
        rel = request.url.raw_path.decode().removeprefix("/api/v3/oneprovider")
        self.requests.append(f"{request.method} {rel}")
        if request.method == "POST" and rel.startswith("/lookup-file-id/"):
            return httpx.Response(200, json={"fileId": DIR_ID})
        body = json.loads(request.content)
        asked = body["attributes"]
        self.asked.append(asked)

        def only_asked(entry: dict[str, Any]) -> dict[str, Any]:
            return {key: entry[key] for key in asked if key in entry}

        if rel == f"/data/{DIR_ID}/files":
            files = [
                only_asked(_attributes(relative, "REG", relative))
                for relative in ("a.dat", "sub/b.dat")
                if relative.startswith(body.get("prefix", ""))
            ]
            return httpx.Response(200, json={"files": files, "nextPageToken": None})
        if rel == f"/data/{DIR_ID}/children":
            children = [
                only_asked(_attributes(name, kind, f"{DIR}/{name}"))
                for name, kind in (("a.dat", "REG"), ("sub", "DIR"))
            ]
            return httpx.Response(200, json={"children": children, "isLast": True})
        raise AssertionError(f"unexpected request {request.method} {rel}")


@pytest.fixture
def provider(httpx_mock: HTTPXMock) -> Provider:
    fake = Provider()
    httpx_mock.add_callback(fake, is_reusable=True, is_optional=True)
    return fake


async def _call(mcp: FastMCP, tool: str, **args: Any) -> Any:
    async with Client(mcp) as client:
        return await client.call_tool(tool, args, raise_on_error=False)


async def _files(mcp: FastMCP, parent: str = DIR, **args: Any) -> list[dict[str, Any]]:
    result = await _call(mcp, "list_files_recursively", parent_id_or_path=parent, **args)
    assert not result.is_error, result.content
    return result.data["files"]


async def _children(mcp: FastMCP, **args: Any) -> list[dict[str, Any]]:
    result = await _call(mcp, "list_children", parent_id_or_path=DIR, **args)
    assert not result.is_error, result.content
    return result.data["children"]


# --- list_files_recursively: `path` -----------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("asked", "sent"),
    [
        (["size", "mtime"], ["size", "mtime", "path"]),
        ('["size", "mtime"]', ["size", "mtime", "path"]),  # a list sent as its JSON text
        ("size,mtime", ["size", "mtime", "path"]),  # names joined by commas (M-115)
        (["name"], ["name", "path"]),  # a name does not say which subdirectory
        (["path", "size"], ["path", "size"]),
        (["size", "path"], ["size", "path"]),
    ],
)
async def test_every_file_has_its_path_beside_the_attributes_asked_for(
    files_mcp: FastMCP, provider: Provider, asked: list[str] | str, sent: list[str]
) -> None:
    files = await _files(files_mcp, attributes=asked)
    assert provider.asked == [sent]
    assert [f["path"] for f in files] == [f"{DIR}/a.dat", f"{DIR}/sub/b.dat"]
    assert all(set(f) == set(sent) for f in files)


@pytest.mark.asyncio
@pytest.mark.parametrize("args", [{}, {"attributes": None}, {"attributes": []}])
async def test_without_attributes_the_recursive_listing_asks_for_the_default_set(
    files_mcp: FastMCP, provider: Provider, args: dict[str, Any]
) -> None:
    await _files(files_mcp, **args)
    assert provider.asked == [DEFAULT]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("parent", "paths"),
    [
        (DIR, [f"{DIR}/a.dat", f"{DIR}/sub/b.dat"]),
        (f"{DIR}/", [f"{DIR}/a.dat", f"{DIR}/sub/b.dat"]),
        (DIR_ID, ["a.dat", "sub/b.dat"]),  # by id the paths stay relative, as they were
    ],
    ids=["a path", "a path with a closing slash", "an id"],
)
async def test_the_path_has_the_same_form_as_without_attributes(
    files_mcp: FastMCP, provider: Provider, parent: str, paths: list[str]
) -> None:
    assert [f["path"] for f in await _files(files_mcp, parent)] == paths
    assert [f["path"] for f in await _files(files_mcp, parent, attributes=["size"])] == paths


@pytest.mark.asyncio
async def test_a_prefix_read_the_other_way_lists_with_the_path_too(
    files_mcp: FastMCP, provider: Provider
) -> None:
    """M-12's two listings: the literal prefix, which names nothing, then none."""
    files = await _files(files_mcp, attributes=["size"], prefix="x/d/")
    assert provider.asked == [["size", "path"], ["size", "path"]]
    assert [f["path"] for f in files] == [f"{DIR}/a.dat", f"{DIR}/sub/b.dat"]


@pytest.mark.asyncio
async def test_the_recursive_listing_takes_64_names_and_the_path(
    files_mcp: FastMCP, provider: Provider
) -> None:
    await _files(files_mcp, attributes=SIXTY_FOUR)
    assert provider.asked == [[*SIXTY_FOUR, "path"]]


@pytest.mark.asyncio
async def test_the_api_listing_s_other_callers_keep_the_attributes_they_ask_for(
    provider: Provider,
) -> None:
    """Readiness and the metadata query call the API function with their own lists."""
    page = await api_list_files_recursively(DIR, attributes=["size"], limit=10)
    assert provider.asked == [["size"]]
    assert page["files"] == [{"size": 5}, {"size": 9}]


# --- list_children: `name` --------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("asked", "sent"),
    [
        (["size", "mtime"], ["size", "mtime", "type", "name"]),
        ('["size", "mtime"]', ["size", "mtime", "type", "name"]),
        ("size,mtime", ["size", "mtime", "type", "name"]),
        (["name", "size"], ["name", "size", "type"]),
        (["type"], ["type", "name"]),
        (["name", "type"], ["name", "type"]),
    ],
)
async def test_every_entry_has_its_name_beside_the_attributes_asked_for(
    files_mcp: FastMCP, provider: Provider, asked: list[str] | str, sent: list[str]
) -> None:
    children = await _children(files_mcp, attributes=asked)
    assert provider.asked == [sent]
    assert [c["name"] for c in children] == ["a.dat", "sub"]
    assert all(set(c) == set(sent) for c in children)


@pytest.mark.asyncio
@pytest.mark.parametrize("args", [{}, {"attributes": None}, {"attributes": []}])
async def test_without_attributes_the_listing_of_entries_asks_for_the_default_set(
    files_mcp: FastMCP, provider: Provider, args: dict[str, Any]
) -> None:
    await _children(files_mcp, **args)
    assert provider.asked == [DEFAULT]


@pytest.mark.asyncio
@pytest.mark.parametrize(("only", "name"), [("files", "a.dat"), ("directories", "sub")])
async def test_the_entries_of_one_type_have_their_names(
    files_mcp: FastMCP, provider: Provider, only: str, name: str
) -> None:
    children = await _children(files_mcp, attributes=["size"], only=only)
    assert provider.asked == [["size", "type", "name"]]
    assert [c["name"] for c in children] == [name]


@pytest.mark.asyncio
async def test_64_names_are_still_a_valid_request_and_65_are_not(
    files_mcp: FastMCP, provider: Provider
) -> None:
    """The limit is on what the caller sends, not on what the server adds."""
    await _children(files_mcp, attributes=SIXTY_FOUR)
    assert provider.asked == [[*SIXTY_FOUR, "type", "name"]]

    refused = await _call(
        files_mcp, "list_children", parent_id_or_path=DIR, attributes=[*SIXTY_FOUR, "size"]
    )
    assert refused.is_error
    assert len(provider.asked) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["list_children", "list_files_recursively"])
async def test_a_deprecated_name_is_still_refused_before_any_request(
    files_mcp: FastMCP, provider: Provider, tool: str
) -> None:
    result = await _call(files_mcp, tool, parent_id_or_path=DIR, attributes=["mode"])
    assert result.is_error
    assert "mode->posixPermissions" in result.content[0].text
    assert provider.requests == []
