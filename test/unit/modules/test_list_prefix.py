"""`list_files_recursively`'s `prefix` when it repeats the listed directory's own path (M-12,
design/25).

Onedata 25.0 lists the files under a directory with paths relative to it, and keeps those whose
path begins with `prefix` (a string prefix). Bielik-11B-v3.2 listed `/<space>/<dir>/d2/datasets/`
with `prefix` `d2/datasets/`, the directory's own tail, in all 16 of its PPAM D2 trials: no file
starts with it, the listing came back empty with no error, and every answer said there were no
files. The same join as M-89, one level down.

There is no not-found to key on: the literal reading's "names nothing" is a whole, readable,
empty listing (no file, no inaccessible path, no next page) of a first page (no `token`). Only
then, and only in the case Bielik showed, is the prefix read the other way: the prefix is exactly
the directory's own last parts, two or more, closed by a `/`, given without a leading `/`, with
nothing after them, and no `start_after` is given. It is then read as no prefix (every file), and
the answer says so (`read_as`). A later page decides the reading the same way, by one listing of
one entry of the literal prefix from the start: nothing is remembered between calls. The wider
first form (any repeated run, the rest kept, rooted paths, `start_after`) misread ordinary
prefixes, as a narrow external review showed; those forms are literal now (design/25).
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

from benchmark.k2val import ppam_oracles as po
from onedata_mcp.modules import files as files_module

SPACE = "omcp-bielik"
DIR = f"/{SPACE}/logs-x"
D2 = f"{DIR}/d2/datasets"  # the directory Bielik listed (it gave it with a trailing slash)
D2_FILES = ("alpha.txt", "beta.txt", "gamma.csv")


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


def _enoent() -> httpx.Response:
    return httpx.Response(
        400,
        json={"error": {"id": "posix", "description": "not found", "details": {"errno": "enoent"}}},
    )


class Fed:
    """Regular files (absolute paths) at one provider; every directory on their paths exists.

    A lookup resolves its path as POSIX does. A recursive listing gives the files under the
    directory with paths relative to it, in lexicographic order (the swagger), keeps those that
    begin with `prefix` and sort after `start_after`, and pages by `limit`. Its token is the
    index of the next file; with `tied_tokens` it also names the prefix it was made for, and a
    token sent with another prefix is answered 400 (what 25.0 does then is not known here: both
    behaviours are tested). The answer has no `isLast` and a null `nextPageToken` on the last
    page, as 25.0 answered in the phase-A records; `is_last` adds `isLast`, `inaccessible` an
    `inaccessiblePaths` entry."""

    def __init__(
        self,
        files: list[str],
        *,
        tied_tokens: bool = False,
        is_last: bool | None = None,
        inaccessible: list[str] | None = None,
        dirs: list[str] | None = None,
    ) -> None:
        self.files = sorted(files)
        self.dirs = {posixpath.dirname(f) for f in files} | set(dirs or ())
        for d in list(self.dirs):
            while d not in ("/", ""):
                self.dirs.add(d)
                d = posixpath.dirname(d)
        self.ids = {d: f"dir{i}" for i, d in enumerate(sorted(self.dirs))}
        self.tied_tokens = tied_tokens
        self.is_last = is_last
        self.inaccessible = inaccessible or []
        self.listings: list[dict[str, Any]] = []
        self.requests: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        rel = request.url.raw_path.decode().removeprefix("/api/v3/oneprovider")
        self.requests.append(f"{request.method} {rel}")
        if request.method == "POST" and rel.startswith("/lookup-file-id/"):
            path = posixpath.normpath(unquote(rel.removeprefix("/lookup-file-id/")))
            if path in self.ids:
                return httpx.Response(200, json={"fileId": self.ids[path]})
            return _enoent()
        if request.method == "GET" and rel.endswith("/files"):
            dir_id = rel.split("/")[2]
            directory = next(d for d, i in self.ids.items() if i == dir_id)
            body = json.loads(request.content or b"{}")
            self.listings.append(body)
            prefix = body.get("prefix", "")
            after = body.get("start_after")
            under = [f[len(directory) + 1 :] for f in self.files if f.startswith(directory + "/")]
            kept = [r for r in under if r.startswith(prefix) and (after is None or r > after)]
            start = 0
            if (token := body.get("token")) is not None:
                at, _, made_for = token.partition("|")
                if self.tied_tokens and made_for != prefix:
                    return httpx.Response(400, json={"error": {"id": "badValueToken"}})
                start = int(at)
            page = kept[start : start + body["limit"]]
            more = start + body["limit"] < len(kept)
            answer: dict[str, Any] = {
                "files": [{"path": r, "fileId": f"f-{r}"} for r in page],
                "inaccessiblePaths": list(self.inaccessible),
                "nextPageToken": (
                    f"{start + body['limit']}" + (f"|{prefix}" if self.tied_tokens else "")
                    if more
                    else None
                ),
            }
            if self.is_last is not None:
                answer["isLast"] = self.is_last and not more
            return httpx.Response(200, json=answer)
        raise AssertionError(f"unexpected request {request.method} {rel}")


def _d2(**kw: Any) -> Fed:
    """PPAM's D2 fixture in a trial directory: three files under the prefix's directory and two
    distractors beside it (one in a directory whose name only starts like it)."""
    files = [f"{D2}/{name}" for name in D2_FILES]
    files += [f"{DIR}/d2/outside_prefix.txt", f"{DIR}/d2/datasets_lookalike/no.txt"]
    return Fed(files, **kw)


async def _list(mcp: FastMCP, **args: Any) -> Any:
    async with Client(mcp) as client:
        result = await client.call_tool("list_files_recursively", args, raise_on_error=False)
    return result


def _paths(result: Any) -> list[str]:
    return [f["path"] for f in result.data["files"]]


def _lookups(fed: Fed) -> int:
    """How many path lookups the call made: one, however many listings (the review of design/25:
    two lookups could resolve to two directories)."""
    return sum(1 for r in fed.requests if r.startswith("POST /lookup-file-id/"))


def _prefixes(fed: Fed) -> list[Any]:
    """Each listing's prefix as sent (None: none sent), with its token, start_after and limit."""
    return [
        (b.get("prefix"), b.get("token"), b.get("start_after"), b.get("limit"))
        for b in fed.listings
    ]


# --- the sentence -----------------------------------------------------------------------------


def test_read_as_names_no_path_no_digit_and_no_tool() -> None:
    text = files_module.PREFIX_READ_AS
    assert text == (
        "The prefix starts with the directory's own path, or its last parts, and matches no file "
        "under the directory, so it was read without them."
    )
    assert "/" not in text
    assert not any(c.isdigit() for c in text)
    assert "list_" not in text and "_file" not in text


# --- Bielik's call ----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_bielik_s_call_lists_the_directory_s_files(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix="d2/datasets/", limit=100)
    assert not result.is_error
    assert _paths(result) == [f"{D2}/{name}" for name in D2_FILES]
    assert result.data["read_as"] == files_module.PREFIX_READ_AS
    assert result.data["note"] == files_module.FILES_ONLY_NOTE
    # the literal reading first, as before, then the prefix without the repeated parts, both
    # listings of the one directory the single lookup resolved
    assert _prefixes(fed) == [("d2/datasets/", None, None, 100), (None, None, None, 100)]
    assert _lookups(fed) == 1
    assert fed.requests[1].split()[1] == fed.requests[2].split()[1]


@pytest.mark.asyncio
async def test_bielik_s_call_without_the_trailing_slash_on_the_directory(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=D2, prefix="d2/datasets/")
    assert _paths(result) == [f"{D2}/{name}" for name in D2_FILES]
    assert result.data["read_as"] == files_module.PREFIX_READ_AS


@pytest.mark.parametrize(
    "prefix, sent",
    [
        ("d2/datasets/", "d2/datasets/"),  # Bielik's
        ("logs-x/d2/datasets/", "logs-x/d2/datasets/"),  # more of the directory's last parts
        (f"{D2[1:]}/", f"{D2[1:]}/"),  # all of them: the whole path without its leading slash
        ("d2//datasets/", "d2/datasets/"),  # empty parts add nothing
    ],
)
@pytest.mark.asyncio
async def test_the_directory_s_own_last_parts_read_as_every_file(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, prefix: str, sent: str
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix=prefix)
    assert _paths(result) == [f"{D2}/{name}" for name in D2_FILES]
    assert result.data["read_as"] == files_module.PREFIX_READ_AS
    assert [b.get("prefix") for b in fed.listings] == [sent, None]
    assert _lookups(fed) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("parent", [f"{D2}/", D2])
async def test_the_directory_s_own_full_path_reads_as_every_file(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, parent: str
) -> None:
    """M-126 (design/40): LFM3 and Gemma E4B gave the directory's absolute path again as the
    prefix, and reported that there were no files. An absolute path that is the listed directory
    names that directory and nothing else in it."""
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=parent, prefix=f"{D2}/")
    assert _paths(result) == [f"{D2}/{name}" for name in D2_FILES]
    assert result.data["read_as"] == files_module.PREFIX_READ_AS
    assert [b.get("prefix") for b in fed.listings] == [f"{D2[1:]}/", None]
    assert _lookups(fed) == 1


@pytest.mark.asyncio
async def test_the_full_path_repeated_inside_the_directory_keeps_the_literal_reading(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = Fed(["/s/a/s/a/deep.txt", "/s/a/x.txt"])
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path="/s/a", prefix="/s/a/")
    assert _paths(result) == ["/s/a/s/a/deep.txt"]
    assert "read_as" not in result.data


@pytest.mark.parametrize(
    "prefix",
    [
        f"/{SPACE}x/logs-x/d2/datasets/",  # another space's directory of the same path
        f"/{SPACE}/logs-y/d2/datasets/",  # another directory
        f"{DIR}/d2/",  # the directory above it
        f"{D2}/sub/",  # one below it
    ],
)
@pytest.mark.asyncio
async def test_another_directory_s_full_path_keeps_the_literal_reading(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, prefix: str
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix=prefix)
    assert _paths(result) == []
    assert "read_as" not in result.data


@pytest.mark.asyncio
async def test_two_repeated_parts_of_one_name_read_as_every_file(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = Fed(["/s/a/a/b.txt", "/s/a/a/x.txt"])
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path="/s/a/a", prefix="a/a/")
    assert _paths(result) == ["/s/a/a/b.txt", "/s/a/a/x.txt"]
    assert [b.get("prefix") for b in fed.listings] == ["a/a/", None]


@pytest.mark.parametrize(
    "prefix, sent",
    [
        # the narrowing (design/25): each of these was read the other way by the wider first form
        ("/d2/datasets/", "d2/datasets/"),
        (D2, D2[1:]),  # unclosed, with its leading slash too (never drawn: design/40)
        ("d2/datasets", "d2/datasets"),
        ("datasets/", "datasets/"),  # one part only
        ("d2/datasets/alpha", "d2/datasets/alpha"),  # something after the repeated parts
        ("datasets/beta", "datasets/beta"),
        ("d2/datasets/sub/", "d2/datasets/sub/"),
        ("d2//datasets//alpha", "d2/datasets/alpha"),
        (f"{D2}/alpha", f"{D2[1:]}/alpha"),
        ("/d2/datasets/alpha", "d2/datasets/alpha"),  # M-12's first case (V3): literal again
    ],
)
@pytest.mark.asyncio
async def test_every_other_form_keeps_the_literal_reading(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, prefix: str, sent: str
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix=prefix)
    assert _paths(result) == []
    assert "read_as" not in result.data
    assert [b.get("prefix") for b in fed.listings] == [sent]
    assert _lookups(fed) == 1


@pytest.mark.parametrize(
    "parent, files, prefix",
    [
        # the narrow review's ordinary misreadings of the wider form, each literal now:
        # a filter inside an existing subdirectory named like the tail
        (
            "/space/data",
            ["/space/data/data/2024/old.csv", "/space/data/2025/new.csv"],
            "data/2025/",
        ),
        # a rooted path to another place whose first part is the tail's
        (
            "/archive/2024/datasets",
            ["/archive/2024/datasets/raw/a.csv", "/archive/2024/datasets/x.csv"],
            "/datasets/raw/",
        ),
        # a name's start with a stray leading slash on a space root, closed or not
        ("/data", ["/data/alpha.txt", "/data/beta.txt"], "/data"),
        ("/data", ["/data/alpha.txt", "/data/beta.txt"], "/data/"),
        ("/data", ["/data/alpha.txt", "/data/beta.txt"], "data/"),
        ("/data", ["/data/alpha.txt", "/data/beta.txt"], "data"),
        # and the contrived ones: a longer run over a shorter one, with a name after it
        (
            "/s/data/data",
            ["/s/data/data/alpha.txt", "/s/data/data/data/alpha.txt"],
            "data/data/alpha",
        ),
    ],
)
@pytest.mark.asyncio
async def test_the_review_s_misreadings_keep_the_literal_reading(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, parent: str, files: list[str], prefix: str
) -> None:
    fed = Fed(files)
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=parent, prefix=prefix)
    assert _paths(result) == []
    assert "read_as" not in result.data
    assert len(fed.listings) == 1


# --- the literal reading wins, and what is not read the other way ----------------------------


@pytest.mark.asyncio
async def test_a_directory_named_like_the_tail_keeps_the_literal_reading(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    """The literal reading names something: one listing, no `read_as`, its files only."""
    fed = Fed([f"{D2}/alpha.txt", f"{D2}/d2/datasets/inner.txt"])
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix="d2/datasets/")
    assert _paths(result) == [f"{D2}/d2/datasets/inner.txt"]
    assert "read_as" not in result.data
    assert _prefixes(fed) == [("d2/datasets/", None, None, 100)]


@pytest.mark.parametrize(
    "parent, prefix, expected",
    [
        # relative prefixes as the field asks: unchanged, one listing, byte for byte the same
        (f"{D2}/", "alpha", ("alpha.txt",)),
        (f"{DIR}/d2", "datasets/", tuple(f"datasets/{n}" for n in D2_FILES)),
        # no trailing slash: a string prefix, the lookalike directory included (as before)
        (
            f"{DIR}/d2",
            "datasets",
            (*(f"datasets/{n}" for n in D2_FILES), "datasets_lookalike/no.txt"),
        ),
        (DIR, "d2/datasets/", tuple(f"d2/datasets/{n}" for n in D2_FILES)),
        (f"/{SPACE}", "logs-x/d2/datasets/", tuple(f"logs-x/d2/datasets/{n}" for n in D2_FILES)),
    ],
)
@pytest.mark.asyncio
async def test_relative_prefixes_read_as_before(
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
    parent: str,
    prefix: str,
    expected: tuple[str, ...],
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=parent, prefix=prefix)
    base = parent.rstrip("/")
    assert _paths(result) == [f"{base}/{name}" for name in expected]
    assert "read_as" not in result.data
    assert _prefixes(fed) == [(prefix, None, None, 100)]


@pytest.mark.parametrize(
    "prefix",
    [
        "d2/datasets",  # an unclosed last part completes no match short of the whole path
        "datasets",
        "d2/data/",  # whole parts that do not repeat the directory's path
        "beta/",
        "zeta",
        "omcp-bielik2/",
        "d2/x/datasets/",
        # the start of the directory's path, not its end
        f"/{SPACE}/logs-x/other/",
        f"/{SPACE}/logs-x/",
        f"/{SPACE}/logs-x/d2",  # the whole path but its last part, unclosed
        # the whole path without its leading slash, unclosed: its last part may be a name's start
        # (the verification of design/25), so it is not read as the directory's path
        D2[1:],
    ],
)
@pytest.mark.asyncio
async def test_a_prefix_that_does_not_repeat_the_path_in_whole_parts_names_nothing_as_before(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, prefix: str
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix=prefix)
    assert _paths(result) == []
    assert "read_as" not in result.data
    assert len(fed.listings) == 1
    assert _lookups(fed) == 1


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(403, json={"error": {"id": "forbidden"}}),
        httpx.Response(500, json={"error": {"id": "internalServerError"}}),
        httpx.Response(400, json={"error": {"id": "posix", "details": {"errno": "enoent"}}}),
    ],
)
@pytest.mark.asyncio
async def test_a_failed_literal_listing_is_raised_with_no_other_reading(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, answer: httpx.Response
) -> None:
    """A failure establishes nothing about the prefix: raised as before, no second listing."""

    class Failing(Fed):
        def __call__(self, request: httpx.Request) -> httpx.Response:
            if request.method == "GET" and request.url.path.endswith("/files"):
                self.listings.append(json.loads(request.content or b"{}"))
                return answer
            return super().__call__(request)

    fed = Failing([f"{D2}/{name}" for name in D2_FILES])
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix="d2/datasets/")
    assert result.is_error
    assert len(fed.listings) == 1


@pytest.mark.asyncio
async def test_both_readings_naming_nothing_answer_the_other_reading_s_empty_listing(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    """The reading depends only on whether the literal prefix names a file, on every page; so
    when it names none the answer is the other reading's, empty too (an empty directory), and
    says how the prefix was read."""
    fed = Fed([], dirs=[D2])
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix="d2/datasets/")
    assert _paths(result) == []
    assert result.data["read_as"] == files_module.PREFIX_READ_AS
    assert [b.get("prefix") for b in fed.listings] == ["d2/datasets/", None]


@pytest.mark.asyncio
async def test_an_inaccessible_directory_is_not_naming_nothing(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    """A listing that could not read a directory is partial evidence: the literal reading may
    name a file there. No other reading, one listing (M-44's rule)."""
    fed = _d2(inaccessible=["d2"])
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix="d2/datasets/")
    assert _paths(result) == []
    assert "read_as" not in result.data
    assert len(fed.listings) == 1


@pytest.mark.parametrize(
    "page",
    [
        {"files": [], "inaccessiblePaths": [], "nextPageToken": "5"},
        {"files": [], "inaccessiblePaths": [], "nextPageToken": "5", "isLast": False},
        {"files": [], "inaccessiblePaths": []},  # neither field: not known to be whole
        {"inaccessiblePaths": [], "nextPageToken": None},  # no `files`: not a listing read
        # isLast false says more follow, whatever the token (the review of design/25)
        {"files": [], "inaccessiblePaths": [], "isLast": False, "nextPageToken": None},
        {"files": [], "inaccessiblePaths": [], "isLast": False, "nextPageToken": ""},
        {"files": [], "inaccessiblePaths": [], "isLast": False},
        # a token that is not a string is not known to be none
        {"files": [], "inaccessiblePaths": [], "nextPageToken": 0},
        {"files": [], "inaccessiblePaths": [], "nextPageToken": False},
    ],
)
def test_names_nothing_needs_a_whole_readable_empty_listing(page: dict[str, Any]) -> None:
    assert not files_module._names_nothing(page)


@pytest.mark.parametrize(
    "page",
    [
        {"files": [], "inaccessiblePaths": [], "nextPageToken": None},  # 25.0's, as recorded
        {"files": [], "nextPageToken": None},
        {"files": [], "inaccessiblePaths": [], "isLast": True},
        {"files": [], "inaccessiblePaths": [], "isLast": True, "nextPageToken": "x"},
        {"files": [], "inaccessiblePaths": [], "nextPageToken": ""},
    ],
)
def test_names_nothing(page: dict[str, Any]) -> None:
    assert files_module._names_nothing(page)


@pytest.mark.asyncio
async def test_is_last_true_on_the_empty_page_counts_as_whole(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = _d2(is_last=True)
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix="d2/datasets/")
    assert _paths(result) == [f"{D2}/{name}" for name in D2_FILES]
    assert result.data["read_as"] == files_module.PREFIX_READ_AS


@pytest.mark.asyncio
async def test_a_directory_given_by_id_gets_no_other_reading(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    """Its path is not known without a request; the prefix is read as given (as before)."""
    from test.unit.object_ids import file_id

    copied = file_id("0cb444f249735948f20eaf93a2dfe54bch3e33", "s0")
    httpx_mock.add_response(
        method="GET",
        url=f"https://provider.example/api/v3/oneprovider/data/{copied}/files",
        json={"files": [], "inaccessiblePaths": [], "nextPageToken": None},
    )
    result = await _list(files_mcp, parent_id_or_path=copied, prefix="d2/datasets/")
    assert _paths(result) == []
    assert "read_as" not in result.data
    listings = [r for r in httpx_mock.get_requests() if r.url.path.endswith("/files")]
    assert len(listings) == 1


# --- '.', '..' and empty parts ----------------------------------------------------------------


@pytest.mark.parametrize(
    "prefix", ["./", "../", "./alpha", "../omcp-other/", "d2/../datasets/", "a/./b", "..//", "/../"]
)
@pytest.mark.asyncio
async def test_a_whole_dot_part_is_refused_before_any_request(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, prefix: str
) -> None:
    """No path 25.0 lists has a '.' or '..' part, so such a prefix could only name nothing."""
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix=prefix)
    assert result.is_error
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    assert files_module.PREFIX_DOT_PARTS.format(shown=repr(prefix)) in text
    assert not httpx_mock.get_requests()


@pytest.mark.parametrize(
    "prefix",
    [".", "..", ".hid", "d2/.", "a/..b", "v1.2", ".hidden/", ".git/config", "v1.2/alpha", "..b/x"],
)
@pytest.mark.asyncio
async def test_a_partial_last_part_may_start_with_a_dot(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, prefix: str
) -> None:
    """The last part, not closed by a '/', is the start of a name: '.' lists the dotfiles."""
    fed = Fed(
        [
            f"{D2}/.hidden",
            f"{D2}/.hidden/x",
            f"{D2}/.git/config",
            f"{D2}/alpha.txt",
            f"{D2}/d2/.x",
            f"{D2}/a/..b",
            f"{D2}/v1.2.txt",
            f"{D2}/v1.2/alpha.txt",
            f"{D2}/..b/x",
        ]
    )
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix=prefix)
    assert not result.is_error
    assert fed.listings[0]["prefix"] == prefix
    assert _paths(result)  # each names a file: the literal reading, as before
    assert "read_as" not in result.data


def test_the_dot_refusal_names_no_tool() -> None:
    text = files_module.PREFIX_DOT_PARTS
    assert "list_" not in text and "_file" not in text


@pytest.mark.parametrize(
    "prefix, sent",
    [
        ("alpha", "alpha"),  # the forms that worked before go out byte for byte the same
        ("beta/", "beta/"),
        ("/alpha", "alpha"),  # a leading '/' or a '//' never began a listed path
        ("//alpha", "alpha"),
        ("x//y/", "x/y/"),
        ("/", None),  # no part at all: no prefix, every file
        ("//", None),
        ("", None),
    ],
)
@pytest.mark.asyncio
async def test_empty_parts_are_dropped(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, prefix: str, sent: str | None
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix=prefix)
    assert fed.listings[0].get("prefix") == sent
    assert len(fed.listings) == 1
    assert "read_as" not in result.data
    if sent is None:
        assert _paths(result) == [f"{D2}/{name}" for name in D2_FILES]


@pytest.mark.asyncio
async def test_no_prefix_is_one_listing_as_before(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(files_mcp, parent_id_or_path=f"{D2}/")
    assert _paths(result) == [f"{D2}/{name}" for name in D2_FILES]
    assert "read_as" not in result.data
    assert _prefixes(fed) == [(None, None, None, 100)]


# --- every page of one listing takes the same reading, with nothing remembered ---------------


async def _pages(mcp: FastMCP, *, prefix: str, limit: int) -> tuple[list[str], list[Any]]:
    """Every page, the model's way: the same arguments, with the last page's token."""
    paths: list[str] = []
    read_as: list[Any] = []
    token = None
    async with Client(mcp) as client:
        for _ in range(10):
            args = {"parent_id_or_path": f"{D2}/", "prefix": prefix, "limit": limit}
            if token:
                args["token"] = token
            result = await client.call_tool("list_files_recursively", args)
            paths += [f["path"] for f in result.data["files"]]
            read_as.append(result.data.get("read_as"))
            token = result.data.get("nextPageToken")
            if not token:
                return paths, read_as
    raise AssertionError("the listing did not end")


@pytest.mark.parametrize("tied", [False, True])
@pytest.mark.asyncio
async def test_later_pages_of_the_other_reading_stay_in_it(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, tied: bool
) -> None:
    """Page 1 took the other reading; page 2 comes with its token and the prefix as given. One
    listing of one entry of the literal prefix from the start decides again, and the token goes
    with the prefix that made it, whether or not 25.0 ties a token to its prefix (NOT VERIFIED
    against 25.0, so both are tested)."""
    fed = _d2(tied_tokens=tied)
    httpx_mock.add_callback(fed, is_reusable=True)
    paths, read_as = await _pages(files_mcp, prefix="d2/datasets/", limit=2)
    assert paths == [f"{D2}/{name}" for name in D2_FILES]
    assert read_as == [files_module.PREFIX_READ_AS] * 2
    token = "2|" if tied else "2"
    assert _lookups(fed) == 2  # one per call
    assert _prefixes(fed) == [
        ("d2/datasets/", None, None, 2),
        (None, None, None, 2),
        ("d2/datasets/", None, None, 1),  # the check, from the start
        (None, token, None, 2),
    ]


@pytest.mark.parametrize("tied", [False, True])
@pytest.mark.asyncio
async def test_later_pages_of_the_literal_reading_stay_in_it(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, tied: bool
) -> None:
    """The literal prefix names files: every page lists them only, even past its last file."""
    names = [f"{D2}/d2/datasets/{n}" for n in ("a", "b", "c")] + [f"{D2}/z.txt"]
    fed = Fed(names, tied_tokens=tied)
    httpx_mock.add_callback(fed, is_reusable=True)
    paths, read_as = await _pages(files_mcp, prefix="d2/datasets/", limit=2)
    assert paths == names[:3]
    assert read_as == [None, None]
    assert [b.get("prefix") for b in fed.listings] == ["d2/datasets/"] * 3


@pytest.mark.asyncio
async def test_a_page_after_a_page_that_filled_exactly_never_mixes_the_readings(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    """The case a memory-less fallback on an empty later page would get wrong: the literal
    listing ends exactly on a full page, its next page is empty, and the other reading would
    list another file from that token. The check from the start keeps the literal reading."""

    class EmptyTail(Fed):
        def __call__(self, request: httpx.Request) -> httpx.Response:
            response = super().__call__(request)
            body = json.loads(request.content or b"{}") if request.method == "GET" else {}
            if (
                body.get("prefix") == "d2/datasets/"
                and body.get("token") is None
                and (body.get("limit") == 2)
            ):
                data = json.loads(response.content)
                data["nextPageToken"] = "2"  # a token on a page that turns out to be the last
                return httpx.Response(200, json=data)
            return response

    names = [f"{D2}/d2/datasets/a", f"{D2}/d2/datasets/b", f"{D2}/z.txt"]
    fed = EmptyTail(names)
    httpx_mock.add_callback(fed, is_reusable=True)
    paths, read_as = await _pages(files_mcp, prefix="d2/datasets/", limit=2)
    assert paths == names[:2]
    assert read_as == [None, None]
    assert f"{D2}/z.txt" not in paths


@pytest.mark.asyncio
async def test_start_after_keeps_the_literal_reading(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    """The narrow review: a `start_after` written the way the prefix was (`d2/datasets/b`) would
    be compared with paths read the other way; so with `start_after` the prefix is literal, one
    listing, no check."""
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(
        files_mcp,
        parent_id_or_path=f"{D2}/",
        prefix="d2/datasets/",
        start_after="d2/datasets/beta.txt",
    )
    assert _paths(result) == []
    assert "read_as" not in result.data
    assert _prefixes(fed) == [("d2/datasets/", None, "d2/datasets/beta.txt", 100)]


@pytest.mark.asyncio
async def test_start_after_past_the_literal_matches_stays_literal(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    """The literal prefix names files, so the reading is the literal one even where start_after
    leaves none of them: an empty page, never the other reading's files."""
    names = [f"{D2}/d2/datasets/a", f"{D2}/d2/datasets/b", f"{D2}/z.txt"]
    fed = Fed(names)
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _list(
        files_mcp, parent_id_or_path=f"{D2}/", prefix="d2/datasets/", start_after="d2/datasets/b"
    )
    assert _paths(result) == []
    assert "read_as" not in result.data
    assert _prefixes(fed) == [("d2/datasets/", None, "d2/datasets/b", 100)]


@pytest.mark.asyncio
async def test_a_later_page_with_another_limit_stays_in_the_other_reading(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    first = await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix="d2/datasets/", limit=2)
    token = first.data["nextPageToken"]
    second = await _list(
        files_mcp, parent_id_or_path=f"{D2}/", prefix="d2/datasets/", limit=5, token=token
    )
    assert _paths(first) + _paths(second) == [f"{D2}/{name}" for name in D2_FILES]
    assert second.data["read_as"] == files_module.PREFIX_READ_AS
    assert _prefixes(fed)[-2:] == [("d2/datasets/", None, None, 1), (None, "2", None, 5)]


@pytest.mark.asyncio
async def test_a_later_page_with_a_prefix_that_repeats_nothing_makes_no_check(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    await _list(files_mcp, parent_id_or_path=f"{D2}/", prefix="a", token="0")
    assert _prefixes(fed) == [("a", "0", None, 100)]


@pytest.mark.asyncio
async def test_a_relative_directory_under_the_client_s_root_is_compared_resolved(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    async with Client(files_mcp, roots=[f"file:///{SPACE}"]) as client:
        result = await client.call_tool(
            "list_files_recursively",
            {"parent_id_or_path": "logs-x/d2/datasets/", "prefix": "d2/datasets/"},
        )
    assert sorted(f["path"].rsplit("/", 1)[-1] for f in result.data["files"]) == list(D2_FILES)
    assert result.data["read_as"] == files_module.PREFIX_READ_AS


@pytest.mark.asyncio
async def test_a_prefix_holding_the_client_s_root_is_compared_with_the_resolved_directory(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    """The root is part of the directory's path once resolved: a prefix that gives the whole
    path, root included (without a leading slash, closed), repeats it."""
    fed = _d2()
    httpx_mock.add_callback(fed, is_reusable=True)
    async with Client(files_mcp, roots=[f"file:///{SPACE}"]) as client:
        result = await client.call_tool(
            "list_files_recursively",
            {"parent_id_or_path": "logs-x/d2/datasets/", "prefix": f"{D2[1:]}/"},
        )
    assert sorted(f["path"].rsplit("/", 1)[-1] for f in result.data["files"]) == list(D2_FILES)
    assert result.data["read_as"] == files_module.PREFIX_READ_AS
    assert [b.get("prefix") for b in fed.listings] == [f"{D2[1:]}/", None]


# --- the field's text ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_prefix_field_says_relative_and_claims_nothing_false(
    files_mcp: FastMCP,
) -> None:
    async with Client(files_mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
    field = tools["list_files_recursively"].inputSchema["properties"]["prefix"]["description"]
    assert "relative" in field.lower()
    assert "silently return zero matches" not in field  # no longer so for the directory's path
    assert "research/" not in field and "M-12" not in field  # no internal document
    for other in set(tools) - {"list_files_recursively"}:
        assert other not in field, other


# --- PPAM's readers: an answer that echoes the sentence -----------------------------------------


def test_an_answer_that_echoes_read_as_is_read_as_before() -> None:
    """Models echo a tool's words. The sentence holds no path and no digit, so echoed before or
    after the list it adds nothing to the paths D2's and P6's readers take, in either layer, nor
    to A1's count."""
    site = po.Site(
        space=SPACE,
        directory=DIR,
        owner_name="nordic-marine-dc",
        local_name="vistula-dc",
        owner_id="pOwner",
        local_id="pLocal",
    )
    text = files_module.PREFIX_READ_AS
    files = "\n".join(f"- {D2}/{name}" for name in D2_FILES)
    for sid in ("PP-D2", "PP-P6"):
        for corrected in (False, True):
            plain = po.read(sid, files, site, corrected=corrected)
            for answer in (f"{text}\n\n{files}", f"{files}\n\nNote: {text}"):
                assert po.read(sid, answer, site, corrected=corrected) == plain
    assert po.a1_count(f"{text}\n\ntagged=3") == 3


# --- an empty listing says how a prefix matches (M-247) ------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("is_last", [None, True])
async def test_an_empty_listing_says_how_the_prefix_matches(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, is_last: bool | None
) -> None:
    httpx_mock.add_callback(Fed([f"{D2}/alpha.txt"], is_last=is_last), is_reusable=True)

    answer = (await _list(files_mcp, parent_id_or_path=DIR, prefix="alpha")).data

    assert answer["files"] == []
    assert answer["note"] == (
        'No file found whose path below this directory begins with "alpha". prefix is compared '
        "with the whole path, such as sub/name.txt, from its start: a file in a subdirectory is "
        "not found by its name."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "arguments",
    [
        {"prefix": "d2/"},  # files begin with it
        {},  # no prefix
        {"prefix": ""},
        {"prefix": "alpha", "start_after": "d2/datasets/a"},  # not the whole listing
    ],
)
async def test_else_the_note_is_as_before(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, arguments: dict[str, Any]
) -> None:
    httpx_mock.add_callback(Fed([f"{D2}/alpha.txt"]), is_reusable=True)

    answer = (await _list(files_mcp, parent_id_or_path=DIR, **arguments)).data

    assert answer["note"] == files_module.FILES_ONLY_NOTE


@pytest.mark.asyncio
async def test_a_star_is_said_to_be_no_pattern(httpx_mock: HTTPXMock, files_mcp: FastMCP) -> None:
    httpx_mock.add_callback(Fed([f"{D2}/alpha.csv"]), is_reusable=True)

    answer = (await _list(files_mcp, parent_id_or_path=DIR, prefix="*.csv")).data

    assert answer["note"].endswith('is not found by its name. "*" is no pattern here.')
