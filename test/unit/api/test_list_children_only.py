"""list_children's `only` (M-120, design/34): the server reads the directory itself and answers
with every entry of one type; and, without it, a page that is not the last says what it holds."""

from __future__ import annotations

import json

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import files
from onedata_mcp.modules import files as files_module
from onedata_mcp.utils import OnedataApiError
from test.unit.object_ids import object_id

API = "https://provider.example/api/v3/oneprovider"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
DIR = object_id(f"guid#0cb444f249735948f20eaf93a2dfe54bch3e33#{SPACE_ID}".encode())
URL = f"{API}/data/{DIR}/children"


def entry(name: str, kind: str = "REG") -> dict:
    return {"name": name, "type": kind, "path": f"/Alpha/d/{name}", "size": 0}


def regs(n: int) -> list[dict]:
    return [entry(f"acq_{i:04d}.dat") for i in range(n)]


def dirs(*names: str) -> list[dict]:
    return [entry(name, "DIR") for name in names]


class Directory:
    """A directory served page by page: at most `page` entries a request, whatever it asks for,
    each with the attributes asked for; a token is the next entry's position. `on_page` may
    change or replace an answer."""

    def __init__(self, httpx_mock: HTTPXMock, entries: list[dict], *, page: int = 200) -> None:
        self.entries, self.page, self.sent = entries, page, []
        self.on_page = None
        httpx_mock.add_callback(self, method="GET", url=URL, is_reusable=True, is_optional=True)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.sent.append(body)
        start = int(body["token"][1:]) if "token" in body else body.get("offset", 0)
        end = start + min(body["limit"], self.page)
        answer = {
            "children": [
                {a: e[a] for a in body["attributes"] if a in e} for e in self.entries[start:end]
            ],
            "isLast": end >= len(self.entries),
            "nextPageToken": f"t{end}",
        }
        if self.on_page is not None:
            answer = self.on_page(body, answer)
        if isinstance(answer, httpx.Response):
            return answer
        return httpx.Response(200, json=answer)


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


async def only(kind: str, **arguments) -> dict:
    arguments.setdefault("limit", 100)
    return await files.list_children(DIR, offset=0, only=kind, **arguments)


def names(answer: dict) -> list[str]:
    return [c["name"] for c in answer["children"]]


async def call(mcp: FastMCP, arguments: dict) -> tuple[bool, dict | str]:
    async with Client(mcp) as client:
        result = await client.call_tool("list_children", arguments, raise_on_error=False)
    if result.is_error:
        return True, "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return False, result.structured_content


# --- every entry of one type, over as many pages as the directory takes --------------------------


@pytest.mark.asyncio
async def test_directories_on_several_pages_are_all_returned(httpx_mock: HTTPXMock) -> None:
    entries = [*dirs("a"), *regs(12), *dirs("b"), *regs(20), *dirs("c", "d")]
    directory = Directory(httpx_mock, entries, page=10)

    out = await only("directories")

    assert names(out) == ["a", "b", "c", "d"]
    assert out["count"] == 4 and out["entriesRead"] == 36 and out["allEntriesRead"] is True
    assert out["children"][0] == entry("a", "DIR")  # with the usual attributes
    assert out["note"] == (
        "Read all of this directory's entries (36). Directories among them: 4. Also in this "
        "directory, not listed here: 32 regular files."
    )
    assert set(out) == {"children", "count", "entriesRead", "allEntriesRead", "note"}
    # large pages, each after the last one's token; the usual attributes, which hold the type
    assert [b.get("token") for b in directory.sent] == [None, "t10", "t20", "t30"]
    assert {b["limit"] for b in directory.sent} == {200}
    assert not any("offset" in b for b in directory.sent)
    assert {tuple(b["attributes"]) for b in directory.sent} == {files.DEFAULT_FILE_ATTRIBUTE_KEYS}


@pytest.mark.asyncio
async def test_no_match_is_said_of_a_whole_read_only(httpx_mock: HTTPXMock) -> None:
    Directory(httpx_mock, regs(25), page=10)

    out = await only("directories")

    assert out["children"] == [] and out["count"] == 0
    assert out["entriesRead"] == 25 and out["allEntriesRead"] is True
    assert out["note"] == (
        "Read all of this directory's entries (25). Directories among them: none. Also in this "
        "directory, not listed here: 25 regular files."
    )


@pytest.mark.asyncio
async def test_a_directory_of_directories_only(httpx_mock: HTTPXMock) -> None:
    Directory(httpx_mock, dirs("a", "b", "c"), page=2)

    found = await only("directories")
    none = await only("files")

    assert names(found) == ["a", "b", "c"] and found["count"] == 3
    assert none["children"] == [] and none["count"] == 0 and none["allEntriesRead"] is True
    assert none["note"] == (  # M-216: "none" alone was read as "the directory is empty"
        "Read all of this directory's entries (3). Regular files among them: none. The directory "
        "is not empty: it holds 3 directories, which were not looked into."
    )


@pytest.mark.parametrize(("subdirectories", "them"), [(("a", "b"), "them"), (("a",), "it")])
@pytest.mark.asyncio
async def test_where_it_is_offered_the_call_that_looks_below_is_shown(
    httpx_mock: HTTPXMock,
    monkeypatch: pytest.MonkeyPatch,
    subdirectories: tuple[str, ...],
    them: str,
) -> None:
    """Without it Bielik made the call for the files 142 times running."""

    async def offers(tool: str) -> bool:
        return tool == "list_files_recursively"

    monkeypatch.setattr(files.tool_call, "offers", offers)
    Directory(httpx_mock, dirs(*subdirectories))
    assert (await only("files"))["note"].endswith(
        f'not looked into. list_files_recursively(parent_id_or_path="{DIR}") lists the files in '
        f"{them}."
    )
    assert "list_files" not in (await only("directories"))["note"]


@pytest.mark.parametrize(
    ("entries", "said"),
    [
        (
            dirs("a"),
            " The directory is not empty: it holds 1 directory, which was not looked into.",
        ),
        ([], ""),  # it is empty
        ([entry("l", "SYMLNK")], ""),
        ([*dirs("a"), *regs(1)], ""),  # the files are the answer
    ],
)
@pytest.mark.asyncio
async def test_not_empty_is_said_only_where_directories_are_all_there_is(
    httpx_mock: HTTPXMock, entries: list[dict], said: str
) -> None:
    Directory(httpx_mock, entries)
    note = (await only("files"))["note"]
    assert (said in note) if said else ("not empty" not in note)


@pytest.mark.asyncio
async def test_a_symbolic_link_is_neither_and_the_answer_counts_it(httpx_mock: HTTPXMock) -> None:
    """A link may point to a directory, but it is not one (`find -type d` and `-type f`)."""
    entries = [*regs(2), *dirs("a"), entry("to_a", "SYMLNK"), entry("to_f", "SYMLNK")]
    Directory(httpx_mock, entries, page=2)

    found = await only("directories")
    plain = await only("files")

    assert names(found) == ["a"] and names(plain) == ["acq_0000.dat", "acq_0001.dat"]
    assert found["note"] == (
        "Read all of this directory's entries (5). Directories among them: 1. Also in this "
        "directory, not listed here: 2 regular files. "
        "Symbolic links, counted neither as directories nor as regular files: 2."
    )
    assert plain["count"] == 2 and "regular files: 2." in plain["note"]


@pytest.mark.asyncio
async def test_an_entry_without_a_type_is_said_not_to_be_counted(httpx_mock: HTTPXMock) -> None:
    """25.0 gives every entry its type when asked; were one to come without, "none" would be
    said of an entry nobody classified."""
    Directory(httpx_mock, [*regs(2), {"name": "odd"}, {"name": "new", "type": "FIFO"}])

    out = await only("directories")

    assert out["count"] == 0 and out["entriesRead"] == 4
    assert out["note"] == (
        "Read all of this directory's entries (4). Directories among them: none. Also in this "
        "directory, not listed here: 2 regular files. No known type "
        "was given for 2 of the entries read, so directories may be among them."
    )


@pytest.mark.asyncio
async def test_an_empty_directory(httpx_mock: HTTPXMock) -> None:
    Directory(httpx_mock, [])

    out = await only("directories")

    assert out["children"] == [] and out["count"] == 0
    assert out["entriesRead"] == 0 and out["allEntriesRead"] is True
    assert out["note"] == "Read all of this directory's entries (0). Directories among them: none."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("asked", "count", "said"),
    [
        ("directories", 0, " and has no directories in it."),
        ("files", 1, ": this is the file itself, not a list of what is in it."),
    ],
)
async def test_a_regular_file_is_told(
    httpx_mock: HTTPXMock, asked: str, count: int, said: str
) -> None:
    """25.0 lists a regular file as its own only entry: neither "a directory with no
    subdirectories" nor "a directory with one file" (M-226)."""
    Directory(httpx_mock, [entry("seed.txt")])
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}", json={"type": "REG"})

    out = await only(asked, attributes=["name"])

    assert [child["name"] for child in out["children"]] == ["seed.txt"] * count
    assert (out["count"], out["entriesRead"], out["allEntriesRead"]) == (count, 1, True)
    assert out["note"].startswith("The ") and "this directory" not in out["note"]
    assert f" given is a regular file, not a directory{said}" in out["note"]


# --- what comes back ----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_more_matches_than_limit_are_counted_and_cut(httpx_mock: HTTPXMock) -> None:
    Directory(httpx_mock, [*dirs(*(f"d{i:02d}" for i in range(25))), *regs(3)], page=10)

    out = await only("directories", limit=5)

    assert names(out) == ["d00", "d01", "d02", "d03", "d04"]
    assert out["count"] == 25 and out["entriesRead"] == 28 and out["allEntriesRead"] is True
    assert out["note"] == (
        "Read all of this directory's entries (28). Directories among them: 25. Only the first "
        "5 are listed (`limit`); list without `only` to page through them all. Also in this "
        "directory, not listed here: 3 regular files."
    )


@pytest.mark.asyncio
async def test_without_limit_only_and_a_page_return_a_hundred(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    directory = Directory(httpx_mock, regs(150))

    is_error, out = await call(mcp, {"parent_id_or_path": DIR, "only": "files"})
    assert is_error is False, out
    assert len(out["children"]) == 100 and out["count"] == 150
    is_error, out = await call(mcp, {"parent_id_or_path": DIR, "only": "files", "limit": 3})
    assert is_error is False and len(out["children"]) == 3
    is_error, out = await call(mcp, {"parent_id_or_path": DIR})
    assert is_error is False and len(out["children"]) == 100  # ten until M-210
    assert directory.sent[-1]["limit"] == 100


@pytest.mark.asyncio
async def test_the_type_is_asked_for_and_given_back_when_left_out(
    httpx_mock: HTTPXMock,
) -> None:
    directory = Directory(httpx_mock, [*regs(2), *dirs("a")])

    out = await only("directories", attributes=["name"])

    assert out["children"] == [{"name": "a", "type": "DIR"}]
    assert directory.sent[0]["attributes"] == ["name", "type"]


# --- bounds: what was not read is said, and nothing is claimed of it -----------------------------


def test_the_bounds() -> None:
    assert (files.ONLY_MAX_ENTRIES, files.ONLY_BUDGET_S, files.ONLY_PAGE) == (10_000, 30.0, 200)


@pytest.mark.asyncio
async def test_the_read_is_bounded_by_count(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(files, "ONLY_MAX_ENTRIES", 25)
    directory = Directory(httpx_mock, [*regs(40), *dirs("late")], page=10)

    out = await only("directories")

    assert [b["limit"] for b in directory.sent] == [25, 15, 5]
    assert out["children"] == [] and out["count"] == 0
    assert out["entriesRead"] == 25 and out["allEntriesRead"] is False
    assert "nextPageToken" not in out and "isLast" not in out and "more" not in out
    assert out["note"] == (
        "Read 25 entries of the directory. Directories among those: none. The rest were not "
        "read (a call reads at most 25 entries, for at most 30 s), so there may be directories "
        "among them. Also among the entries read, not listed here: 25 regular files."
    )


@pytest.mark.asyncio
async def test_a_directory_exactly_at_the_count_bound_is_read_whole(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(files, "ONLY_MAX_ENTRIES", 20)
    Directory(httpx_mock, regs(20), page=10)

    assert (await only("files"))["allEntriesRead"] is True


def _fake_clock(monkeypatch: pytest.MonkeyPatch) -> tuple[list[float], list[float]]:
    """`files`' clock and `asyncio.wait_for` on a fake clock: a request that took longer than
    its timeout is cut there. Also every request's end of time."""
    now: list[float] = [0.0]
    deadlines: list[float] = []

    async def wait_for(aw, timeout):
        began = now[0]
        deadlines.append(began + timeout)
        result = await aw
        if now[0] - began > timeout:
            now[0] = began + timeout
            raise TimeoutError
        return result

    monkeypatch.setattr(files, "_monotonic", lambda: now[0])
    monkeypatch.setattr(files, "_wait_for", wait_for)
    return now, deadlines


@pytest.mark.asyncio
@pytest.mark.parametrize(("seconds", "read"), [(20.0, 10), (15.0, 20), (40.0, 0)])
async def test_the_read_is_bounded_in_time(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, seconds: float, read: int
) -> None:
    now, deadlines = _fake_clock(monkeypatch)
    directory = Directory(httpx_mock, [*dirs("a"), *regs(50)], page=10)

    def slow(body, answer):
        now[0] += seconds
        return answer

    directory.on_page = slow

    out = await only("directories")

    assert max(deadlines) <= files.ONLY_BUDGET_S and now[0] <= files.ONLY_BUDGET_S
    assert out["entriesRead"] == read and out["allEntriesRead"] is False
    assert out["count"] == (1 if read else 0)
    assert f"Read {read} entries of the directory." in out["note"]
    assert "for at most 30 s), so there may be directories among them." in out["note"]


@pytest.mark.asyncio
@pytest.mark.parametrize("token", [None, "t0"], ids=["no-token", "repeated-token"])
async def test_a_listing_that_cannot_be_continued_is_not_read_whole(
    httpx_mock: HTTPXMock, token: str | None
) -> None:
    directory = Directory(httpx_mock, regs(30), page=10)
    directory.on_page = lambda body, answer: {**answer, "isLast": False, "nextPageToken": token}

    out = await only("directories")

    assert out["allEntriesRead"] is False and "may be directories among them" in out["note"]
    assert len(directory.sent) <= 2


@pytest.mark.asyncio
async def test_an_answer_without_a_list_of_entries_is_not_read_as_empty(
    httpx_mock: HTTPXMock,
) -> None:
    directory = Directory(httpx_mock, regs(30), page=10)
    directory.on_page = lambda body, answer: {"isLast": True}

    out = await only("directories")

    assert out["entriesRead"] == 0 and out["allEntriesRead"] is False


@pytest.mark.asyncio
async def test_a_failing_page_in_the_middle_is_an_error_that_says_how_far_it_read(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    directory = Directory(httpx_mock, regs(30), page=10)

    def fail(body, answer):
        if body.get("token") != "t10":
            return answer
        return httpx.Response(500, json={"error": {"id": "internalServerError"}})

    directory.on_page = fail

    is_error, text = await call(mcp, {"parent_id_or_path": DIR, "only": "directories"})

    assert is_error is True
    assert "Reading the directory failed after 10 entries. [" in text
    assert "internalServerError" in text
    # the token was the server's own: nothing about sending one back
    assert "page token" not in text and "nextPageToken" not in text


@pytest.mark.asyncio
async def test_a_failing_first_page_gets_the_listings_own_hint(httpx_mock: HTTPXMock) -> None:
    directory = Directory(httpx_mock, [])
    directory.on_page = lambda body, answer: httpx.Response(
        400, json={"error": {"id": "posix", "details": {"errno": "enotdir"}}}
    )

    with pytest.raises(OnedataApiError, match="is not a directory"):
        await only("directories")


# --- what is refused ----------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "needle"),
    [
        ({"only": "dirs"}, "'directories' or 'files'"),
        ({"only": "directories", "token": "tok-1"}, "leave token and offset out"),
        ({"only": "files", "offset": 10}, "leave token and offset out"),
    ],
)
async def test_bad_arguments_are_refused_before_any_request(
    mcp: FastMCP, httpx_mock: HTTPXMock, arguments: dict, needle: str
) -> None:
    directory = Directory(httpx_mock, regs(3))

    is_error, text = await call(mcp, {"parent_id_or_path": DIR, **arguments})

    assert is_error is True and needle in text
    assert directory.sent == []


@pytest.mark.asyncio
async def test_the_api_refuses_a_wrong_value_too(httpx_mock: HTTPXMock) -> None:
    with pytest.raises(ValueError, match='only must be "directories" or "files"'):
        await only("folders")


# --- without `only`: a page that is not the last says what it holds ------------------------------

MORE = "More entries follow: call again with token set to nextPageToken."


@pytest.mark.asyncio
async def test_a_page_that_is_not_the_last_says_what_it_holds(httpx_mock: HTTPXMock) -> None:
    Directory(httpx_mock, [*regs(10), *dirs("a")])

    out = await files.list_children(DIR, limit=10, offset=0)

    assert out["more"] == f"{MORE} This page holds 0 directories and 10 files."
    assert set(out) == {"children", "isLast", "nextPageToken", "more"}
    assert out["children"] == regs(10) and out["nextPageToken"] == "t10"


@pytest.mark.asyncio
async def test_the_counts_take_one_and_name_symbolic_links(httpx_mock: HTTPXMock) -> None:
    Directory(httpx_mock, [*dirs("a"), *regs(1), entry("l", "SYMLNK"), *regs(1)])

    out = await files.list_children(DIR, limit=3, offset=0)

    assert out["more"] == f"{MORE} This page holds 1 directory, 1 file and 1 symbolic link."


@pytest.mark.asyncio
async def test_a_page_of_names_alone_says_which_are_directories(
    httpx_mock: HTTPXMock,
) -> None:
    """M-146: Gemma E4B asked for the names only, got five of them, files and directories alike,
    and guessed two of the three subdirectories. The type is read in any case."""
    directory = Directory(httpx_mock, [*dirs("a", "b"), *regs(10)])

    out = await files.list_children(DIR, attributes=["name"], limit=3, offset=0)

    assert out["more"].endswith(" This page holds 2 directories and 1 file.")
    assert out["children"] == [
        {"name": "a", "type": "DIR"},
        {"name": "b", "type": "DIR"},
        {"name": "acq_0000.dat", "type": "REG"},
    ]
    assert directory.sent == [{"limit": 3, "offset": 0, "attributes": ["name", "type"]}]


@pytest.mark.asyncio
async def test_without_only_a_last_page_is_as_it_was(httpx_mock: HTTPXMock) -> None:
    Directory(httpx_mock, [*regs(2), *dirs("a")])

    out = await files.list_children(DIR, limit=10, offset=0)

    assert out == {"children": [*regs(2), *dirs("a")], "isLast": True}


# --- the surface --------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_surface_says_when_to_use_only(mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == "list_children")
    props = tool.inputSchema["properties"]
    description = " ".join(tool.description.split())

    assert 'set `only` to "directories" (or "files")' in description
    assert "Without `only`, it returns one page" in description
    assert {"enum": ["directories", "files"], "type": "string"} in props["only"]["anyOf"]
    assert "10,000 entries" in props["only"]["description"]
    assert "symbolic links are neither" in props["only"]["description"]
    assert {k: v for k, v in props["limit"].items() if k != "description"} == {
        "type": "integer",
        "default": 100,
        "minimum": 1,
        "maximum": 100,
    }
    for name in ("offset", "token"):
        assert "`only`" in props[name]["description"]
