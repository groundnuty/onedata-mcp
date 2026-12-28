"""A regular file given where a directory has to be (M-226, design/67).

Onedata 25.0 lists the file itself, as `ls` does. `list_children` refused that until 2026-12-28, and
Ministral then told the user that there is no such file. `list_files_recursively` gave it as
`/sp/d/readme.txt/.`, with the note on directories: models read the file as a folder, one built
`/sp/d/readme.txt/a.dat` from it, another asked again until its rounds were used up. Through the MCP
layer, on the fake federation, with the tools that the client is offered.
"""

from __future__ import annotations

import logging
from typing import Any

import pytest
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pytest_httpx import HTTPXMock

from benchmark.k2val.app import build_app
from benchmark.k2val.recording import RecordingApp
from onedata_mcp.tool_maturity import ALL_KNOWN
from test.unit.k2val.fakefed import LOCAL_HOST, ZONE_HOST, FakeFed, Node, error
from test.unit.object_ids import file_id

README = "/sp/d/readme.txt"
CONTENT = f'download_file(file_id_or_path="{README}") gives its content'
SIZE_AND_TIMES = "get_file_attributes gives its size and times"
THE_FILE = (
    "The path given is a regular file, not a directory: this is the file itself, not a list of "
    "what is in it."
)


class Fed(FakeFed):
    def __init__(self) -> None:
        super().__init__()
        self.dir = self.new_id("dir")
        self.nodes[self.dir] = Node(self.dir, "d", self.add_space("sp"), "DIR")
        self.file = self.add("readme.txt", b"hello world\n")

    def add(self, name: str, data: bytes) -> str:
        fid = self.new_id("file")
        self.nodes[fid] = Node(fid, name, self.dir, "REG", len(data), data=data)
        return fid

    def _lookup(self, provider: str, path: str) -> Any:
        return super()._lookup(provider, path.rstrip("/"))


@pytest.fixture
def fed(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> Fed:
    caplog.set_level(logging.CRITICAL, logger="fastmcp")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", ZONE_HOST)
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    fake = Fed()
    httpx_mock.add_callback(fake, is_reusable=True, is_optional=True)
    return fake


@pytest.fixture(scope="module")
def app() -> FastMCP:
    return build_app()


async def _call(
    app: FastMCP, tool: str, offered: frozenset[str] = ALL_KNOWN, **arguments: Any
) -> dict[str, Any]:
    client = RecordingApp(app, allowed=offered | {tool})
    return (await client.call_tool(tool, arguments)).structured_content


async def _refused(
    app: FastMCP, tool: str, offered: frozenset[str] = ALL_KNOWN, **arguments: Any
) -> str:
    with pytest.raises(ToolError) as caught:
        await _call(app, tool, offered, **arguments)
    return str(caught.value)


# --- the listings --------------------------------------------------------------------------------


@pytest.mark.parametrize("target", [README, f"{README}/"])
@pytest.mark.asyncio
async def test_the_recursive_listing_of_a_file_says_that_it_is_one(
    app: FastMCP, fed: Fed, target: str
) -> None:
    """Told, not refused: to a refusal Ministral answered that there is no such file."""
    answer = await _call(app, "list_files_recursively", parent_id_or_path=target)
    [entry] = answer["files"]
    assert (entry["path"], entry["type"], entry["size"]) == (README, "REG", 12)
    assert answer["note"] == f"{THE_FILE} {CONTENT}, and {SIZE_AND_TIMES}.".replace(README, target)
    assert "more" not in answer


@pytest.mark.parametrize("more", [{"attributes": ["mtime"]}, {"limit": 1}, {"prefix": "."}])
@pytest.mark.asyncio
async def test_so_it_does_whatever_else_is_asked(
    app: FastMCP, fed: Fed, more: dict[str, Any]
) -> None:
    answer = await _call(app, "list_files_recursively", parent_id_or_path=README, **more)
    assert answer["files"][0]["path"] == README and answer["note"].startswith(THE_FILE)


@pytest.mark.asyncio
async def test_a_file_given_by_id_is_told_by_its_name(app: FastMCP, fed: Fed) -> None:
    whole = file_id("0cb444f249735948f20eaf93a2dfe54bch3e33", "s0")
    fed.nodes[whole] = Node(whole, "more.txt", fed.dir, "REG", 3, data=b"a\n\n")
    answer = await _call(app, "list_files_recursively", parent_id_or_path=whole)
    assert answer["files"][0]["path"] == "more.txt"
    assert answer["note"].startswith("The id given is a regular file, not a directory")
    assert f'download_file(file_id_or_path="{whole}")' in answer["note"]


@pytest.mark.asyncio
async def test_list_children_tells_it_in_the_same_words(app: FastMCP, fed: Fed) -> None:
    answer = await _call(app, "list_children", parent_id_or_path=README)
    [entry] = answer["children"]
    assert (entry["path"], entry["type"]) == (README, "REG")
    assert answer["note"] == f"{THE_FILE} {CONTENT}, and {SIZE_AND_TIMES}."


@pytest.mark.parametrize(("only", "count"), [("files", 1), ("directories", 0)])
@pytest.mark.asyncio
async def test_with_only_a_file_is_a_file_and_no_directory(
    app: FastMCP, fed: Fed, only: str, count: int
) -> None:
    answer = await _call(app, "list_children", parent_id_or_path=README, only=only)
    assert (len(answer["children"]), answer["count"]) == (count, count)
    assert answer["note"].startswith("The path given is a regular file, not a directory")
    assert CONTENT in answer["note"] and "entries" not in answer["note"]


@pytest.mark.parametrize("tool", ["list_files_recursively", "list_children"])
@pytest.mark.parametrize(
    ("offered", "ends"),
    [
        (frozenset({"download_file"}), f". {CONTENT}."),
        (frozenset({"get_file_attributes"}), f". {SIZE_AND_TIMES}."),
        (frozenset(), "."),
    ],
)
@pytest.mark.asyncio
async def test_only_tools_on_offer_are_named(
    app: FastMCP, fed: Fed, tool: str, offered: frozenset[str], ends: str
) -> None:
    said = (await _call(app, tool, offered, parent_id_or_path=README))["note"]
    assert said.endswith(ends)
    for name in {"download_file", "get_file_attributes"} - offered:
        assert name not in said


@pytest.mark.asyncio
async def test_a_directory_with_one_file_is_listed_as_before(app: FastMCP, fed: Fed) -> None:
    answer = await _call(app, "list_files_recursively", parent_id_or_path="/sp/d")
    assert [entry["path"] for entry in answer["files"]] == [README]


@pytest.mark.asyncio
async def test_the_metadata_search_still_takes_a_file(app: FastMCP, fed: Fed) -> None:
    fed.nodes[fed.file].meta = {"stage": "raw"}
    answer = await _call(
        app, "query_by_metadata", space="sp", path="/d/readme.txt", predicate="stage=raw"
    )
    assert len(answer["matches"]) == answer["files_visited"] == 1


# --- a path that goes on behind a file -----------------------------------------------------------


@pytest.mark.parametrize("behind", ["a.dat", "x/a.dat", "x/y/a.dat"])
@pytest.mark.parametrize(
    ("tool", "path_input", "more"),
    [
        ("set_file_metadata", "file_id_or_path", {"metadata_type": "json", "metadata": "{}"}),
        ("get_file_attributes", "file_id_or_path", {}),
        ("list_files_recursively", "parent_id_or_path", {}),
    ],
)
@pytest.mark.asyncio
async def test_the_file_on_the_way_is_named(
    app: FastMCP, fed: Fed, behind: str, tool: str, path_input: str, more: dict[str, Any]
) -> None:
    said = await _refused(app, tool, **{path_input: f"{README}/{behind}"}, **more)
    assert (
        f"'{README}' is a regular file, not a directory, so this provider cannot resolve path "
        f"'{README}/{behind}'." in said
    )
    assert "enotdir" in said  # Onedata's own words are kept


@pytest.mark.asyncio
async def test_it_is_not_named_when_it_cannot_be_told(
    app: FastMCP, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    fed.nodes[fed.file].kind = "SYMLNK"
    whole = fed._lookup

    def lookup(provider: str, path: str) -> Any:
        return error(400, "enotdir") if path.endswith("a.dat") else whole(provider, path)

    monkeypatch.setattr(fed, "_lookup", lookup)
    said = await _refused(app, "get_file_attributes", file_id_or_path=f"{README}/a.dat")
    assert f"A component of path '{README}/a.dat' before its last part is not a directory" in said
