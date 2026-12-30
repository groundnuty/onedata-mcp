"""What a model has to compare by itself otherwise (design/69): the files that a list names, the
files below the depth of a metadata query, and the trash that listings leave out."""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import files, names_there
from test.unit.api.said_support import Fed, app, done, fed

__all__ = ["app", "fed"]  # the fixtures


@pytest.mark.parametrize(
    ("text", "names"),
    [
        (b"a.csv\nb.csv\n", ["a.csv", "b.csv"]),
        (b"./a.csv\n\n./b c.txt\n", ["a.csv", "b c.txt"]),
        (f"{'0' * 64}  a.nc\n{'f' * 32} *b.nc\n".encode(), ["a.nc", "b.nc"]),
        (b"a.csv\na.csv\n", ["a.csv"]),
        (b"a.csv\n", []),
        (b"a.csv\nthen some words\n", []),
        (b"name,size\na.csv,3\n", []),
        (b"dir/a.csv\ndir/b.csv\n", []),
        (b"a.csv\nb.csv\n" * 20000, []),
    ],
    ids=["names", "dots", "sha256sum", "twice", "one line", "prose", "a table", "paths", "long"],
)
def test_which_texts_are_lists_of_names(text: bytes, names: list[str]) -> None:
    """One name to a line and nothing else."""
    assert names_there._names_in(text) == names


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("there", "said"),
    [
        (["a.csv", "b.csv", "c.csv"], "All 3 files that it names are in its directory."),
        (
            ["a.csv", "b.csv", "c_old.csv"],
            "Of the 3 files that it names, 2 are in its directory; c.csv is not. Another file "
            "with a similar name is not the one it names: tell the user what is missing.",
        ),
        (["a.csv"], None),
    ],
    ids=["all", "one missing", "of another directory"],
)
async def test_a_downloaded_list_says_which_of_its_files_are_beside_it(
    fed: Fed, app: FastMCP, there: list[str], said: str | None
) -> None:
    """A list of names of something else is not spoken of."""
    fed.file("/sp/d/manifest.txt", b"a.csv\nb.csv\nc.csv\n")
    for name in there:
        fed.file(f"/sp/d/{name}")
    async with Client(app) as client:
        answer = await done(client, "download_file", file_id_or_path="/sp/d/manifest.txt")
    assert answer.get("files_named") == said


@pytest.mark.asyncio
async def test_a_list_read_by_id_says_nothing_of_its_neighbours(fed: Fed, app: FastMCP) -> None:
    """Its directory is not at hand."""
    node = fed.file("/sp/d/manifest.txt", b"a.csv\nb.csv\n")
    async with Client(app) as client:
        answer = await done(client, "download_file", file_id_or_path=node.fid)
    assert "files_named" not in answer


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
@pytest.mark.parametrize(("deep", "said"), [(1, "1 file"), (2, "2 files")])
async def test_files_below_the_depth_are_said_not_to_be_searched(
    fed: Fed, app: FastMCP, deep: int, said: str
) -> None:
    """ "None" is no answer for them."""
    fed.file("/sp/top.json", meta={"k": "1"})
    for i in range(deep):
        fed.file(f"/sp/a/b/low_{i}.json", meta={"k": "1"})
    answer = await _query(app, max_depth=2)
    assert answer["truncated"] is True and len(answer["matches"]) == 1
    assert answer["not_searched"] == f"{said} deeper than max_depth=2"


@pytest.mark.asyncio
async def test_a_query_that_reached_everything_is_whole(fed: Fed, app: FastMCP) -> None:
    """Nothing is said to be left."""
    fed.file("/sp/a/b/low.json", meta={"k": "1"})
    answer = await _query(app, max_depth=3)
    assert answer["truncated"] is False and "not_searched" not in answer


@pytest.mark.asyncio
async def test_a_query_of_a_space_finds_nothing_in_the_trash(fed: Fed, app: FastMCP) -> None:
    """A deleted file is no match."""
    fed.file("/sp/.mcp-trash/x/a.json", meta={"k": "1"})
    assert (await _query(app))["matches"] == []


@pytest.mark.asyncio
async def test_more_than_ten_missing_names_are_counted(fed: Fed, app: FastMCP) -> None:
    """Ten are named."""
    fed.file("/sp/m/manifest.txt", "".join(f"f{i:02}.csv\n" for i in range(30)).encode())
    for i in range(18):
        fed.file(f"/sp/m/f{i:02}.csv")
    async with Client(app) as client:
        answer = await done(client, "download_file", file_id_or_path="/sp/m/manifest.txt")
    assert "f27.csv and 2 more are not." in answer["files_named"]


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
