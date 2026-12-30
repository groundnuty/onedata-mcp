"""The trash that listings and queries leave out (design/69)."""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import files
from test.unit.api.said_support import Fed, app, done, fed

__all__ = ["app", "fed"]  # the fixtures


def _paths(answer: dict) -> list[str]:
    return [f["path"] for f in answer["files"]]


@pytest.mark.asyncio
async def test_a_listing_of_a_space_leaves_the_trash_out(fed: Fed, app: FastMCP) -> None:
    """What was deleted is not listed as there."""
    fed.file("/sp/.mcp-trash/x/a.csv")
    fed.file("/sp/d/a.csv")
    async with Client(app) as client:
        answer = await done(client, "list_files_recursively", parent_id_or_path="/sp")
    assert _paths(answer) == ["/sp/d/a.csv"]


@pytest.mark.asyncio
async def test_a_page_of_nothing_but_the_trash_is_passed(fed: Fed, app: FastMCP) -> None:
    """An empty page with a token would read as nothing there."""
    for i in range(5):
        fed.file(f"/sp/.mcp-trash/x/old_{i}")
    fed.file("/sp/d/a.csv")
    async with Client(app) as client:
        answer = await done(client, "list_files_recursively", parent_id_or_path="/sp", limit=2)
    assert _paths(answer) == ["/sp/d/a.csv"] and not answer.get("nextPageToken")


@pytest.mark.asyncio
async def test_a_space_of_nothing_but_the_trash_is_empty(fed: Fed, app: FastMCP) -> None:
    """The last page ends it."""
    fed.file("/sp/.mcp-trash/x/old")
    async with Client(app) as client:
        answer = await done(client, "list_files_recursively", parent_id_or_path="/sp", limit=1)
    assert answer["files"] == [] and not answer.get("nextPageToken")


@pytest.mark.asyncio
async def test_the_trash_itself_can_be_listed(fed: Fed, app: FastMCP) -> None:
    """To find what to put back."""
    fed.file("/sp/.mcp-trash/x/old")
    async with Client(app) as client:
        answer = await done(client, "list_files_recursively", parent_id_or_path="/sp/.mcp-trash")
    assert _paths(answer) == ["/sp/.mcp-trash/x/old"]


async def _query(app: FastMCP, **arguments: object) -> dict:
    async with Client(app) as client:
        return await done(client, "query_by_metadata", space="sp", predicate="k=1", **arguments)


@pytest.mark.asyncio
async def test_a_query_of_a_space_finds_nothing_in_the_trash(fed: Fed, app: FastMCP) -> None:
    """A deleted file is no match."""
    fed.file("/sp/.mcp-trash/x/a.json", meta={"k": "1"})
    assert (await _query(app))["matches"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("by", ["path", "id"])
async def test_only_a_spaces_own_trash_is_left_out(fed: Fed, app: FastMCP, by: str) -> None:
    """A user's own directory of that name, deeper down, is listed."""
    fed.file("/sp/d/.mcp-trash/mine.txt")
    fed.file("/sp/.mcp-trash/x/old")
    node = fed.folder("/sp/d")
    async with Client(app) as client:
        below = await done(
            client, "list_files_recursively", parent_id_or_path=node.fid if by == "id" else "/sp/d"
        )
        top = await done(
            client,
            "list_files_recursively",
            parent_id_or_path=fed.by_path("/sp").fid if by == "id" else "/sp",
        )
    assert [p.rsplit("/", 2)[-2:] for p in _paths(below)] == [[".mcp-trash", "mine.txt"]]
    assert [p.rsplit("/", 1)[-1] for p in _paths(top)] == ["mine.txt"]


@pytest.mark.asyncio
async def test_listing_a_space_lists_its_children_with_the_trash(fed: Fed, app: FastMCP) -> None:
    """The way to what can be put back."""
    fed.file("/sp/.mcp-trash/x/old")
    async with Client(app) as client:
        answer = await done(client, "list_children", parent_id_or_path="/sp")
    assert [c["name"] for c in answer["children"]] == [".mcp-trash"]


@pytest.mark.asyncio
async def test_a_large_trash_is_passed_without_recursion(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Twelve hundred pages that hold nothing but the trash."""

    async def pages(config, method, path, *args, **kwargs):
        if "lookup-file-id" in path:
            return {"body": {"fileId": "id"}}
        n = int((kwargs.get("json_body") or {}).get("token") or 0)
        more = n < 1200
        found = {"path": f".mcp-trash/x/f{n}" if more else "d/a"}
        return {"body": {"files": [found], "nextPageToken": str(n + 1) if more else None}}

    monkeypatch.setattr(files, "request", pages)
    page = await files.list_files_recursively("/sp", limit=1)
    assert page["files"] == [{"path": "d/a"}] and not page.get("nextPageToken")
