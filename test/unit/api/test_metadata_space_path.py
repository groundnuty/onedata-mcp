"""`query_by_metadata`'s `path` when it already starts with the space (M-89, design/24).

The tool takes a space and a subtree "under the space", and gives its matches as absolute paths,
`/<space>/...`. Bielik-11B-v3.2 passed the brief's absolute path as `path` in all 16 of its PPAM A6
trials; the tool joined it under the space again (`/omcp-bielik/omcp-bielik/<dir>/a6/`) and
answered "not found". Now the literal reading comes first, as before; only when it names nothing
(a structured not-found of its lookup) and the path's first part is the space, the path is read as
absolute, and the answer says so (`read_as`), as batch 3 reads a path given as a space (M-76).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import unquote

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import metadata
from onedata_mcp.modules import metadata as metadata_module

API = "https://provider.example/api/v3/oneprovider"
SPACE = "omcp-bielik"
BRIEF = f"/{SPACE}/logs-x/a6/"  # PPAM A6's brief path, as Bielik passed it


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token-z")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


def _enoent() -> httpx.Response:
    return httpx.Response(
        400,
        json={"error": {"id": "posix", "description": "not found", "details": {"errno": "enoent"}}},
    )


class Fed:
    """Directories (absolute path -> their files, relative, with JSON metadata) at one provider.

    A lookup of a path that is not a directory here answers a structured not-found, as 25.0 does
    (the M-89 trials' `Path "..." not found`); `lookup` may replace that answer."""

    def __init__(
        self,
        dirs: dict[str, dict[str, dict[str, Any]]],
        lookup: httpx.Response | None = None,
    ) -> None:
        self.dirs = {d.rstrip("/"): files for d, files in dirs.items()}
        self.ids = {d: f"dir{i}" for i, d in enumerate(self.dirs)}
        self.meta: dict[str, dict[str, Any]] = {}
        self.lookup = lookup
        self.looked_up: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        rel = request.url.raw_path.decode().removeprefix("/api/v3/oneprovider")
        if request.method == "POST" and rel.startswith("/lookup-file-id/"):
            path = unquote(rel.removeprefix("/lookup-file-id/"))
            self.looked_up.append(path)
            key = path.rstrip("/") or "/"
            if key in self.ids:
                return httpx.Response(200, json={"fileId": self.ids[key]})
            return self.lookup if self.lookup is not None else _enoent()
        if request.method == "GET" and rel.endswith("/files"):
            dir_id = rel.split("/")[2]
            directory = next(d for d, i in self.ids.items() if i == dir_id)
            files = []
            for n, (name, meta) in enumerate(self.dirs[directory].items()):
                fid = f"{dir_id}f{n}"
                self.meta[fid] = meta
                files.append({"fileId": fid, "path": name})
            return httpx.Response(200, json={"files": files, "isLast": True, "nextPageToken": None})
        if request.method == "GET" and rel.endswith("/metadata/json"):
            return httpx.Response(200, json=self.meta[rel.split("/")[2]])
        raise AssertionError(f"unexpected request {request.method} {rel}")


A6_FILES = {
    "batch01/f1.txt": {"pipeline_stage": "raw"},
    "batch01/f2.txt": {"pipeline_stage": "raw"},
    "batch02/f3.txt": {"pipeline_stage": "anonymised"},
    "no_meta.txt": {},
}
RIGHT = {f"/{SPACE}/logs-x/a6/batch01/f1.txt", f"/{SPACE}/logs-x/a6/batch01/f2.txt"}


def _paths(result: dict[str, Any]) -> set[str]:
    return {m["path"] for m in result["matches"]}


def _read_as(given: str, absolute: str) -> str:
    return (
        f"path {given!r} starts with the space's name, so it was read as an absolute path: "
        f"{absolute!r}."
    )


# --- the space's own path, given with the space -------------------------------------------------


@pytest.mark.asyncio
async def test_bielik_s_call_is_read_as_the_space_s_own_path(httpx_mock: HTTPXMock) -> None:
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=BRIEF)

    assert _paths(result) == RIGHT
    assert result["read_as"] == _read_as(BRIEF, BRIEF)
    # the literal reading first, as before; then the path as absolute
    assert fed.looked_up == [f"/{SPACE}{BRIEF}", BRIEF]


@pytest.mark.asyncio
@pytest.mark.parametrize("given", [f"{SPACE}/logs-x/a6/", f"{SPACE}/logs-x/a6"])
async def test_the_path_without_its_leading_slash_is_read_the_same(
    httpx_mock: HTTPXMock, given: str
) -> None:
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=given)

    assert _paths(result) == RIGHT
    assert result["read_as"] == _read_as(given, "/" + given)
    assert fed.looked_up == [f"/{SPACE}/{given}", "/" + given]


@pytest.mark.asyncio
@pytest.mark.parametrize("given", [f"/{SPACE}", f"/{SPACE}/", SPACE, f"{SPACE}/"])
async def test_the_space_itself_given_as_the_path_is_the_whole_space(
    httpx_mock: HTTPXMock, given: str
) -> None:
    fed = Fed({f"/{SPACE}": {"logs-x/a6/batch01/f1.txt": {"pipeline_stage": "raw"}}})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=given)

    assert _paths(result) == {f"/{SPACE}/logs-x/a6/batch01/f1.txt"}
    assert result["read_as"] == _read_as(given, "/" + given.lstrip("/"))


@pytest.mark.asyncio
async def test_the_space_given_with_slashes_is_still_compared_by_its_name(
    httpx_mock: HTTPXMock,
) -> None:
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(f"/{SPACE}/", "pipeline_stage=raw", path=BRIEF)

    assert _paths(result) == RIGHT
    assert "read_as" in result


# --- the literal reading wins whenever it names something ---------------------------------------


@pytest.mark.asyncio
async def test_a_directory_named_like_the_space_keeps_the_literal_reading(
    httpx_mock: HTTPXMock,
) -> None:
    """A space with a top-level directory named like itself: the path under the space exists, so
    it is read as given, and nothing is said (batch 2's review: a form that names something keeps
    its own reading)."""
    fed = Fed(
        {
            f"/{SPACE}/{SPACE}/logs-x/a6": {"inner.txt": {"pipeline_stage": "raw"}},
            f"/{SPACE}/logs-x/a6": A6_FILES,
        }
    )
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=BRIEF)

    assert _paths(result) == {f"/{SPACE}/{SPACE}/logs-x/a6/inner.txt"}
    assert "read_as" not in result
    assert fed.looked_up == [f"/{SPACE}{BRIEF}"]


@pytest.mark.asyncio
@pytest.mark.parametrize("given", ["/logs-x/a6/", "/logs-x/a6", "/"])
async def test_a_path_under_the_space_is_unchanged(httpx_mock: HTTPXMock, given: str) -> None:
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES, f"/{SPACE}": {}})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=given)

    assert "read_as" not in result
    joined = f"/{SPACE}" if given == "/" else f"/{SPACE}{given}"
    assert fed.looked_up == [joined]  # one lookup, as before: no second reading tried
    if given != "/":
        assert _paths(result) == RIGHT


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("given", "joined"),
    [
        ("logs-x/a6/", f"/{SPACE}/logs-x/a6/"),
        ("logs-x/a6", f"/{SPACE}/logs-x/a6"),
    ],
)
async def test_a_relative_path_is_joined_under_the_space_with_a_slash(
    httpx_mock: HTTPXMock, given: str, joined: str
) -> None:
    """The join put no '/' between the space and a path without its leading slash: 'logs-x/a6'
    under 'omcp-bielik' was looked up as '/omcp-bieliklogs-x/a6'."""
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=given)

    assert _paths(result) == RIGHT
    assert "read_as" not in result
    assert fed.looked_up == [joined]


@pytest.mark.asyncio
async def test_a_relative_path_never_runs_into_another_space_s_name(
    httpx_mock: HTTPXMock,
) -> None:
    """'41' under 'omcp-deepseek' was '/omcp-deepseek41': another space of the federation."""
    fed = Fed({"/omcp-deepseek41": {"x.txt": {"k": "v"}}, "/omcp-deepseek/41": {}})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata("omcp-deepseek", "k=v", path="41")

    assert result["matches"] == []
    assert fed.looked_up == ["/omcp-deepseek/41"]


@pytest.mark.asyncio
async def test_a_first_part_that_only_starts_like_the_space_is_not_read_as_absolute(
    httpx_mock: HTTPXMock,
) -> None:
    fed = Fed({f"/{SPACE}2/logs-x": {"x.txt": {"k": "v"}}})
    httpx_mock.add_callback(fed, is_reusable=True)

    with pytest.raises(FileNotFoundError, match=f'Path "/{SPACE}/{SPACE}2/logs-x" not found'):
        await metadata.query_by_metadata(SPACE, "k=v", path=f"/{SPACE}2/logs-x")
    assert fed.looked_up == [f"/{SPACE}/{SPACE}2/logs-x"]


@pytest.mark.asyncio
async def test_another_space_s_path_is_not_read_as_absolute(httpx_mock: HTTPXMock) -> None:
    fed = Fed({"/omcp-other/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    with pytest.raises(FileNotFoundError, match=f'Path "/{SPACE}/omcp-other/logs-x/a6/" not found'):
        await metadata.query_by_metadata(SPACE, "k=v", path="/omcp-other/logs-x/a6/")
    assert fed.looked_up == [f"/{SPACE}/omcp-other/logs-x/a6/"]


@pytest.mark.asyncio
@pytest.mark.parametrize("given", [f"/{SPACE}/../omcp-other/a6", f"/{SPACE}/./logs-x/a6"])
async def test_a_path_with_dot_parts_is_not_read_as_absolute(
    httpx_mock: HTTPXMock, given: str
) -> None:
    """'/omcp-bielik/../omcp-other' read as absolute would search a space other than `space`."""
    fed = Fed({"/omcp-other/a6": A6_FILES, f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    with pytest.raises(FileNotFoundError):
        await metadata.query_by_metadata(SPACE, "k=v", path=given)
    assert fed.looked_up == [f"/{SPACE}{given}"]


# --- when neither reading names anything, or the lookup fails otherwise -------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("given", "named"),
    [
        (f"/{SPACE}/logs-x/a7/", f"/{SPACE}/logs-x/a7/"),
        (f"{SPACE}/logs-x/a7", f"/{SPACE}/logs-x/a7"),
    ],
)
async def test_neither_reading_found_names_the_path_as_given_not_the_doubled_one(
    httpx_mock: HTTPXMock, given: str, named: str
) -> None:
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    with pytest.raises(FileNotFoundError) as caught:
        await metadata.query_by_metadata(SPACE, "k=v", path=given)
    assert f'Path "{named}" not found' in str(caught.value)
    assert f"/{SPACE}/{SPACE}" not in str(caught.value)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(404, text="no such thing"),  # a bare 404: not a structured not-found
        httpx.Response(
            500, json={"error": {"id": "posix", "details": {"errno": "enoent"}}}
        ),  # a 5xx that mentions a missing item: not established
        httpx.Response(403, json={"error": {"id": "forbidden"}}),
    ],
)
async def test_other_lookup_failures_do_not_try_the_second_reading(
    httpx_mock: HTTPXMock, answer: httpx.Response
) -> None:
    fed = Fed({}, lookup=answer)
    httpx_mock.add_callback(fed, is_reusable=True)

    with pytest.raises(Exception) as caught:
        await metadata.query_by_metadata(SPACE, "k=v", path=BRIEF)
    assert not isinstance(caught.value, FileNotFoundError)
    assert fed.looked_up == [f"/{SPACE}{BRIEF}"]


# --- through the MCP tool ------------------------------------------------------------------------


@pytest.fixture
def server() -> FastMCP:
    mcp = FastMCP(name="onedata-mcp-test")
    metadata_module.register_module(mcp)
    return mcp


@pytest.mark.asyncio
async def test_the_tool_s_answer_carries_the_reading(
    httpx_mock: HTTPXMock, server: FastMCP
) -> None:
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    async with Client(server) as client:
        result = await client.call_tool(
            "query_by_metadata",
            {"space": SPACE, "predicate": "pipeline_stage=raw", "path": BRIEF},
        )

    assert {m["path"] for m in result.data["matches"]} == RIGHT
    assert result.data["read_as"] == _read_as(BRIEF, BRIEF)
