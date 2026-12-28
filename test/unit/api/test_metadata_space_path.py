"""`query_by_metadata`'s `path` when it already starts with the space (M-89, design/24).

The tool takes a space and a subtree "under the space", and gives its matches as absolute paths,
`/<space>/...`. Bielik-11B-v3.2 passed the brief's absolute path as `path` in all 16 of its PPAM A6
trials; the tool joined it under the space again (`/omcp-bielik/omcp-bielik/<dir>/a6/`) and
answered "not found". Now the literal reading comes first, as before; only when it names nothing
(a structured not-found of its lookup) and the path's first part is the space, the path is read as
absolute, and the answer says so (`read_as`), as batch 3 reads a path given as a space (M-76).
"""

from __future__ import annotations

import json
import posixpath
from typing import Any
from urllib.parse import unquote

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import metadata
from onedata_mcp.modules import metadata as metadata_module
from onedata_mcp.utils import OnedataApiError, OnedataSpaceNotSupportedError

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

    A lookup resolves its path as POSIX does (`..`, `.` and empty parts), so a path that left
    the space would be found here: a test that no such path is ever looked up means something.
    A lookup of a path that is not a directory here answers a structured not-found, as 25.0 does
    (the M-89 trials' `Path "..." not found`); `lookup` may replace that answer, and a directory
    in `gone_after` stops resolving after that many lookups. A listing gives `page` files a page,
    each page but the last with a token."""

    def __init__(
        self,
        dirs: dict[str, dict[str, dict[str, Any]]],
        lookup: httpx.Response | None = None,
        *,
        page: int = 1000,
        gone_after: dict[str, int] | None = None,
    ) -> None:
        self.dirs = {d.rstrip("/"): files for d, files in dirs.items()}
        self.ids = {d: f"dir{i}" for i, d in enumerate(self.dirs)}
        self.meta: dict[str, dict[str, Any]] = {}
        self.lookup = lookup
        self.page = page
        self.gone_after = {d.rstrip("/"): n for d, n in (gone_after or {}).items()}
        self.looked_up: list[str] = []
        self.requests: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        rel = request.url.raw_path.decode().removeprefix("/api/v3/oneprovider")
        self.requests.append(f"{request.method} {rel}")
        if request.method == "POST" and rel.startswith("/lookup-file-id/"):
            path = unquote(rel.removeprefix("/lookup-file-id/"))
            self.looked_up.append(path)
            key = posixpath.normpath(path) if path else "/"
            key = "/" + key.lstrip("/")
            seen = sum(1 for p in self.looked_up if posixpath.normpath(p) == key)
            if key in self.gone_after and seen > self.gone_after[key]:
                return _enoent()
            if key in self.ids:
                return httpx.Response(200, json={"fileId": self.ids[key]})
            return self.lookup if self.lookup is not None else _enoent()
        if request.method == "GET" and rel.endswith("/files"):
            dir_id = rel.split("/")[2]
            directory = next(d for d, i in self.ids.items() if i == dir_id)
            start = int(json.loads(request.content or b"{}").get("token") or 0)
            names = list(self.dirs[directory].items())
            files = []
            for n, (name, meta) in enumerate(names[start : start + self.page], start):
                fid = f"{dir_id}f{n}"
                self.meta[fid] = meta
                files.append({"fileId": fid, "path": name})
            last = start + self.page >= len(names)
            token = None if last else str(start + self.page)
            body = {"files": files, "isLast": last, "nextPageToken": token}
            return httpx.Response(200, json=body)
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


def _read_as(*_given: str) -> str:
    """The answer's `read_as`: one sentence for every path, naming none (an echo of it in an answer
    must not be read as an answer path; test_ppam_port)."""
    return metadata.READ_AS


def test_read_as_names_no_path() -> None:
    assert "/" not in metadata.READ_AS
    assert "/" not in metadata.PATH_SEARCHED
    assert metadata.READ_AS == (
        "The path starts with the space's name and names nothing under the space, so it was "
        "read as an absolute path."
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


# --- a whole path in both inputs (M-190, design/62) ----------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "space", [BRIEF, BRIEF.rstrip("/"), f"{SPACE}/logs-x/a6", f"/{SPACE}/logs-x"]
)
async def test_a_whole_path_in_both_inputs_searches_the_one_in_path(
    httpx_mock: HTTPXMock, space: str
) -> None:
    """With all 23 tools on offer Bielik gave the brief's path as `space` and as `path`. The two
    were joined, and `Path "/…/inbox/omcp-bielik/…/inbox/" not found` was drawn 40 times running."""
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES, f"/{SPACE}/logs-x": {}})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(space, "pipeline_stage=raw", path=BRIEF)

    assert _paths(result) == RIGHT
    assert result["read_as"] == metadata.PATH_SEARCHED
    # the literal reading first, as for a space given by its name
    assert fed.looked_up == [f"/{space.strip('/')}{BRIEF}", BRIEF]


@pytest.mark.asyncio
async def test_a_path_in_another_directory_of_the_space_is_the_one_searched(
    httpx_mock: HTTPXMock,
) -> None:
    fed = Fed(
        {f"/{SPACE}/logs-x/a6": A6_FILES, f"/{SPACE}/other": {"x": {"pipeline_stage": "raw"}}}
    )
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(f"/{SPACE}/other", "pipeline_stage=raw", path=BRIEF)

    assert _paths(result) == RIGHT
    assert result["read_as"] == metadata.PATH_SEARCHED


@pytest.mark.asyncio
async def test_a_path_under_a_space_given_as_a_path_is_joined_as_before(
    httpx_mock: HTTPXMock,
) -> None:
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(f"{SPACE}/logs-x", "pipeline_stage=raw", path="a6/")

    assert _paths(result) == RIGHT
    assert "read_as" not in result
    assert fed.looked_up == [f"/{SPACE}/logs-x/a6/"]


@pytest.mark.asyncio
async def test_a_whole_path_in_both_that_is_not_there_is_named_once(httpx_mock: HTTPXMock) -> None:
    fed = Fed({f"/{SPACE}": {}})
    httpx_mock.add_callback(fed, is_reusable=True)
    gone = f"/{SPACE}/logs-y/a6"

    with pytest.raises(FileNotFoundError, match=f'^Path "{gone}" not found'):
        await metadata.query_by_metadata(gone, "k=v", path=gone)


@pytest.mark.asyncio
async def test_another_space_in_path_is_not_searched_for_a_space_given_as_a_path(
    httpx_mock: HTTPXMock,
) -> None:
    fed = Fed({"/omcp-other/a6": A6_FILES, f"/{SPACE}/logs-x": {}})
    httpx_mock.add_callback(fed, is_reusable=True)

    with pytest.raises(FileNotFoundError, match=f'"/{SPACE}/logs-x/omcp-other/a6" not found'):
        await metadata.query_by_metadata(f"/{SPACE}/logs-x", "k=v", path="/omcp-other/a6")
    assert "/omcp-other/a6" not in fed.looked_up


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
    # the one reading, then the look for a miscopied directory on its way (design/40)
    assert fed.looked_up == [f"/{SPACE}/{SPACE}2/logs-x", f"/{SPACE}"]


@pytest.mark.asyncio
async def test_another_space_s_path_is_not_read_as_absolute(httpx_mock: HTTPXMock) -> None:
    fed = Fed({"/omcp-other/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    with pytest.raises(FileNotFoundError, match=f'Path "/{SPACE}/omcp-other/logs-x/a6/" not found'):
        await metadata.query_by_metadata(SPACE, "k=v", path="/omcp-other/logs-x/a6/")
    # the one reading, then the look for a miscopied directory on its way (design/40)
    literal = f"/{SPACE}/omcp-other"
    assert fed.looked_up == [f"{literal}/logs-x/a6/", literal, f"/{SPACE}"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "given",
    [
        f"/{SPACE}/../omcp-other/a6",
        f"/{SPACE}/./logs-x/a6",
        "../omcp-other/a6",  # the join's '/' would have made '/omcp-bielik/../omcp-other/a6'
        "/../omcp-other/a6",
        f"/{SPACE}/../../omcp-other/a6",
        "./logs-x/a6",
        "/logs-x/a6/..",
    ],
)
async def test_a_path_with_dot_parts_is_refused_before_any_request(
    httpx_mock: HTTPXMock, given: str
) -> None:
    """The external review: a path with '..' can leave the space in either reading, and the
    fake provider here resolves '..' as POSIX does, so a lookup of it would find another space."""
    fed = Fed({"/omcp-other/a6": A6_FILES, f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True, is_optional=True)

    with pytest.raises(ValueError, match=r"has a '\.' or '\.\.' part"):
        await metadata.query_by_metadata(SPACE, "k=v", path=given)
    assert fed.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("space", ["", "/", "//", "..", ".", f"{SPACE}/../omcp-other", "./x"])
async def test_a_space_that_names_no_space_or_has_dot_parts_is_refused_before_any_request(
    httpx_mock: HTTPXMock, space: str
) -> None:
    fed = Fed({"/omcp-other/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True, is_optional=True)

    with pytest.raises(ValueError, match=r"space"):
        await metadata.query_by_metadata(space, "k=v", path="/omcp-other/a6")
    assert fed.requests == []


# --- empty parts: one canonical path everywhere ---------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("given", "joined"),
    [
        ("", f"/{SPACE}"),
        ("//", f"/{SPACE}"),
        ("///", f"/{SPACE}"),
        ("/logs-x//a6/", f"/{SPACE}/logs-x/a6/"),
        ("logs-x//a6", f"/{SPACE}/logs-x/a6"),
    ],
)
async def test_empty_parts_are_dropped_from_the_path_looked_up(
    httpx_mock: HTTPXMock, given: str, joined: str
) -> None:
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES, f"/{SPACE}": {}})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=given)

    assert fed.looked_up == [joined]
    assert "read_as" not in result
    if "a6" in joined:
        assert _paths(result) == RIGHT  # no '//' in the matches either


@pytest.mark.asyncio
async def test_the_absolute_reading_drops_empty_parts_from_read_as_and_matches(
    httpx_mock: HTTPXMock,
) -> None:
    given = f"/{SPACE}//logs-x/a6/"
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=given)

    assert fed.looked_up == [f"/{SPACE}/{SPACE}/logs-x/a6/", BRIEF]
    assert result["read_as"] == _read_as(given, BRIEF)
    assert _paths(result) == RIGHT


# --- the reading is decided once, on the first page ---------------------------------------------


@pytest.mark.asyncio
async def test_after_the_absolute_reading_every_page_is_read_there(
    httpx_mock: HTTPXMock,
) -> None:
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES}, page=1)
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=BRIEF)

    assert _paths(result) == RIGHT
    assert result["files_visited"] == 4
    assert result["read_as"] == _read_as(BRIEF, BRIEF)
    # the literal lookup once, then the absolute path on each of the four pages
    assert fed.looked_up == [f"/{SPACE}{BRIEF}"] + [BRIEF] * 4


@pytest.mark.asyncio
async def test_the_absolute_reading_gone_after_the_first_page_is_raised(
    httpx_mock: HTTPXMock,
) -> None:
    """A not-found on a later page (the directory removed between pages) is raised, under the
    reading the first page took: never the literal reading tried again."""
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES}, page=1, gone_after={f"/{SPACE}/logs-x/a6": 1})
    httpx_mock.add_callback(fed, is_reusable=True)

    with pytest.raises(FileNotFoundError, match=f'Path "{BRIEF}" not found'):
        await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=BRIEF)
    assert fed.looked_up == [f"/{SPACE}{BRIEF}", BRIEF, BRIEF]


@pytest.mark.asyncio
async def test_the_literal_reading_gone_after_the_first_page_is_not_read_as_absolute(
    httpx_mock: HTTPXMock,
) -> None:
    """A space with a directory named like itself: the first page reads the literal path; if it
    is gone on the second, the listing must not go on in the other directory, mixing the two."""
    literal = f"/{SPACE}/{SPACE}/logs-x/a6"
    fed = Fed(
        {
            literal: {"inner.txt": {"k": "v"}, "inner2.txt": {"k": "v"}},
            f"/{SPACE}/logs-x/a6": A6_FILES,
        },
        page=1,
        gone_after={literal: 1},
    )
    httpx_mock.add_callback(fed, is_reusable=True)

    with pytest.raises(FileNotFoundError, match=f'Path "{literal}/" not found'):
        await metadata.query_by_metadata(SPACE, "k=v", path=BRIEF)
    assert BRIEF not in fed.looked_up


@pytest.mark.asyncio
async def test_a_space_given_as_a_path_without_dot_parts_is_joined_as_before(
    httpx_mock: HTTPXMock,
) -> None:
    """A `space` with a '/' inside was joined as a path before batch 4, and still is."""
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(f"{SPACE}/logs-x", "pipeline_stage=raw", path="/a6/")

    assert fed.looked_up == [BRIEF]
    assert _paths(result) == RIGHT
    assert "read_as" not in result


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
async def test_a_not_found_by_error_id_alone_also_takes_the_second_reading(
    httpx_mock: HTTPXMock,
) -> None:
    """A structured not-found is an `enoent` errno or the `notFound` error id (`_is_not_found`)."""
    not_found = httpx.Response(404, json={"error": {"id": "notFound", "description": "no"}})
    fed = Fed({f"/{SPACE}/logs-x/a6": A6_FILES}, lookup=not_found)
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "pipeline_stage=raw", path=BRIEF)

    assert _paths(result) == RIGHT
    assert result["read_as"] == _read_as(BRIEF, BRIEF)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("answer", "kind"),
    [
        # a bare 404: not a structured not-found
        (httpx.Response(404, text="no such thing"), OnedataApiError),
        # a 5xx that mentions a missing item: not established
        (
            httpx.Response(500, json={"error": {"id": "posix", "details": {"errno": "enoent"}}}),
            OnedataApiError,
        ),
        (httpx.Response(403, json={"error": {"id": "forbidden"}}), OnedataApiError),
        # a component that is a regular file
        (
            httpx.Response(400, json={"error": {"id": "posix", "details": {"errno": "enotdir"}}}),
            OnedataApiError,
        ),
        (
            httpx.Response(400, json={"error": {"id": "spaceNotSupportedBy", "details": {}}}),
            OnedataSpaceNotSupportedError,
        ),
    ],
)
async def test_other_lookup_failures_do_not_try_the_second_reading(
    httpx_mock: HTTPXMock, answer: httpx.Response, kind: type[Exception]
) -> None:
    fed = Fed({}, lookup=answer)
    httpx_mock.add_callback(fed, is_reusable=True)

    with pytest.raises(kind) as caught:
        await metadata.query_by_metadata(SPACE, "k=v", path=BRIEF)
    assert not isinstance(caught.value, FileNotFoundError)
    # after an enotdir the path's own upper parts are looked up, to say which is a file (M-226)
    whole = f"/{SPACE}{BRIEF}"
    assert fed.looked_up[0] == whole and BRIEF not in fed.looked_up
    assert all(whole.startswith(path) for path in fed.looked_up)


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


# --- max_depth on the paths 25.0 gives (the coordinator's decision on design/24) ----------------


DEEP_FILES = {
    "top.txt": {"k": "v"},  # depth 1
    "d1/two.txt": {"k": "v"},  # depth 2
    "d1/d2/three.txt": {"k": "v"},  # depth 3
}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("max_depth", "kept"),
    [
        (1, {"top.txt"}),
        (2, {"top.txt", "d1/two.txt"}),
        (3, {"top.txt", "d1/two.txt", "d1/d2/three.txt"}),
    ],
)
@pytest.mark.parametrize("form", ["relative", "absolute"])
async def test_max_depth_keeps_the_files_at_the_limit_and_drops_deeper_ones(
    httpx_mock: HTTPXMock, max_depth: int, kept: set[str], form: str
) -> None:
    """A file directly in `path` is at depth 1. 25.0's recursive listing gives paths relative to
    the listed directory (M-6), which `_depth_of` sliced by the root's length, so the cap never
    dropped a file; the absolute form, which earlier tests used, was counted right."""
    root = f"/{SPACE}/logs-x/a6"
    files = DEEP_FILES if form == "relative" else {f"{root}/{n}": m for n, m in DEEP_FILES.items()}
    fed = Fed({root: files})
    httpx_mock.add_callback(fed, is_reusable=True)

    result = await metadata.query_by_metadata(SPACE, "k=v", path="/logs-x/a6/", max_depth=max_depth)

    assert _paths(result) == {f"{root}/{n}" for n in kept}
    assert result["files_visited"] == 3  # every file listed is counted, kept or not


@pytest.mark.parametrize(
    ("file_path", "root", "depth"),
    [
        ("top.txt", "/s/a6", 1),
        ("d1/d2/three.txt", "/s/a6/", 3),
        ("/s/a6/d1/two.txt", "/s/a6", 2),
        ("/s/a6/d1/two.txt", "/s/a6/", 2),
        ("/s/a6x/f.txt", "/s/a6", 3),  # not under the root: counted from the top, never less
    ],
)
def test_depth_of_both_path_forms(file_path: str, root: str, depth: int) -> None:
    assert metadata._depth_of(file_path, root) == depth
