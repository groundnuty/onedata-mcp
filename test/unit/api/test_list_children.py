"""list_children, gate 1 of the promotion protocol (design/14): every error path a model can
trigger, paging, and the surface, through the API and through an MCP client.

The Onedata error bodies here are plausible shapes, not the 25.0 bodies: the swagger lists
only the statuses (400, 403, 404). The live test (test/live/test_files_live.py) prints the real
ones.
"""

from __future__ import annotations

import json
import re
import sys
from urllib.parse import quote

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import files
from onedata_mcp.modules import files as files_module
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from onedata_mcp.utils import OnedataApiError
from test.unit.object_ids import object_id

API = "https://provider.example/api/v3/oneprovider"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"


def whole_id(uuid: str = "0cb444f249735948f20eaf93a2dfe54bch3e33", space_id: str = SPACE_ID) -> str:
    """A file id as Onedata's encoder writes it (`test/unit/object_ids.py`): the hex of an
    8-byte header and `guid#<uuid>#<space id>`."""
    payload = f"guid#{uuid}#{space_id}".encode()
    return object_id(payload)


DIR = whole_id()
PAGE = {"children": [], "isLast": True, "nextPageToken": None}
TOKEN_SPACES: list[dict] = []  # what `GET /spaces` answers: the token's spaces; a test sets it


def _token_spaces(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=TOKEN_SPACES)


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    httpx_mock.add_callback(
        _token_spaces, method="GET", url=f"{API}/spaces", is_reusable=True, is_optional=True
    )


@pytest.fixture
def mcp() -> FastMCP:
    server = FastMCP(name="onedata-mcp-test")
    files_module.register_module(server)
    return server


def lookup_url(path: str) -> str:
    return f"{API}/lookup-file-id/{quote(path, safe='')}"


def listings(httpx_mock: HTTPXMock) -> list:
    return [r for r in httpx_mock.get_requests() if r.url.path.endswith("/children")]


def onedata_error(status: int, error_id: str, errno: str | None = None, **details) -> dict:
    body: dict = {"error": {"id": error_id, "description": f"{error_id} (Onedata's own text)"}}
    if errno:
        details["errno"] = errno
    if details:
        body["error"]["details"] = details
    return {"status_code": status, "json": body}


async def call(mcp: FastMCP, arguments: dict) -> tuple[bool, str]:
    async with Client(mcp) as client:
        result = await client.call_tool("list_children", arguments, raise_on_error=False)
    return result.is_error, "\n".join(c.text for c in result.content if hasattr(c, "text"))


# --- paging: token and offset are exclusive ----------------------------------------------------


@pytest.mark.asyncio
async def test_the_first_page_sends_offset_and_no_token(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=PAGE)

    await files.list_children(DIR, attributes=["name"], limit=10, offset=3)

    (sent,) = listings(httpx_mock)
    # `type` is asked for too, for the counts of a page that is not the last (design/34)
    assert json.loads(sent.content) == {"limit": 10, "attributes": ["name", "type"], "offset": 3}


@pytest.mark.asyncio
async def test_a_next_page_sends_the_token_and_no_offset(httpx_mock: HTTPXMock) -> None:
    """The swagger: offset "cannot be provided alongside the `token` parameter". Before, the
    tool always sent `offset: 0` with the token."""
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=PAGE)

    await files.list_children(DIR, attributes=["name"], limit=10, offset=0, token="tok-2")

    (sent,) = listings(httpx_mock)
    assert json.loads(sent.content) == {
        "limit": 10,
        "attributes": ["name", "type"],
        "token": "tok-2",
    }


@pytest.mark.asyncio
async def test_a_token_with_a_nonzero_offset_is_refused_before_any_request(
    httpx_mock: HTTPXMock,
) -> None:
    with pytest.raises(ValueError, match=r"^Pass token or offset, not both"):
        await files.list_children(DIR, limit=10, offset=5, token="tok-2")

    assert httpx_mock.get_requests() == []


# --- the id goes into the path percent-encoded -----------------------------------------------


# Since issue #44's remainder the listing's id goes through `_file_id_segment` (the shared
# `utils.id_segment`) alone: the per-tool `_id_in_path` is gone, so these call the shared guard.


@pytest.mark.parametrize(("value", "encoded"), [("ab?c", "ab%3Fc"), ("ab#c", "ab%23c")])
def test_an_id_is_percent_encoded_into_its_path_segment(value: str, encoded: str) -> None:
    """The last defence: `?` and `#` would cut the request path short. No such value reaches it
    through the tool, which refuses it first (below)."""
    assert files._file_id_segment(value) == encoded


def test_an_id_with_a_slash_is_refused_by_the_shared_segment_guard() -> None:
    """`/` would add segments; the shared guard (`utils.id_segment`) refuses it, as the stable
    tools' ids are refused (issue #44)."""
    with pytest.raises(ValueError, match="contains '/'"):
        files._file_id_segment("ab/x")


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["", "   ", ".", ".."])
async def test_the_api_without_the_copy_check_refuses_an_empty_or_dot_id_in_the_shared_words(
    httpx_mock: HTTPXMock, value: str
) -> None:
    """A caller that skips the copy check (the readiness tools, the stable download tool, with
    get_file_attributes) meets the shared guard's refusal, with the file tools' own advice."""
    with pytest.raises(ValueError) as caught:
        await files.get_file_attributes(value)

    text = str(caught.value)
    assert text.startswith("file id ")
    assert "is empty" in text or "cannot name an object" in text
    assert text.endswith("Give a path, /<space_name>/<path>, or a file id.")
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["", ".", ".."])
async def test_the_tool_s_copy_check_keeps_its_own_words_for_an_empty_or_dot_value(
    httpx_mock: HTTPXMock, value: str
) -> None:
    """The MCP tools run the copy check first, whose refusal names "file id or path" (the field
    takes either): the fold changed nothing a model reads."""
    with pytest.raises(ValueError, match=r"file id or path|is not a file id or path"):
        await files.list_children(value, limit=10, offset=0)

    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_the_id_a_lookup_returns_goes_through_the_shared_segment_guard(
    httpx_mock: HTTPXMock,
) -> None:
    """A path resolves to Onedata's id, which is not checked as a copy; it still goes into the
    listing through `_file_id_segment`, which refuses a `/` rather than encoding it."""
    httpx_mock.add_response(method="POST", url=lookup_url("/Alpha/d"), json={"fileId": "ab/cd"})

    with pytest.raises(ValueError, match="contains '/'"):
        await files.list_children("/Alpha/d", limit=10, offset=0)

    assert listings(httpx_mock) == []  # no `/data/ab%2Fcd/children`


@pytest.mark.asyncio
async def test_the_type_probe_goes_through_the_shared_segment_guard(httpx_mock: HTTPXMock) -> None:
    """The one type read that tells a file from a one-file directory: an id with a `/` is not
    sent (the probe then says nothing, as for any probe that fails)."""
    assert await files._kind_of("ab/cd") is None
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["ab?c", "ab#c", "ab/x"])
async def test_an_id_with_url_characters_is_refused_before_any_request(
    httpx_mock: HTTPXMock, value: str
) -> None:
    with pytest.raises(ValueError, match=r"is not a valid Onedata file id|Paths must start with"):
        await files.list_children(value, limit=10, offset=0)

    assert httpx_mock.get_requests() == []


def mis_copies() -> dict[str, str]:
    """What a model does to a copied id (gate 4): drops, changes and doubles characters."""
    return {
        "truncated, a digit short": DIR[:-1],
        "truncated, a byte short": DIR[:-2],
        "a digit dropped in the middle": DIR[:90] + DIR[91:],
        "a byte dropped in the middle": DIR[:90] + DIR[92:],
        "a character changed to a non-hex one": DIR[:60] + "g" + DIR[61:],
        "doubled": DIR + DIR,
        "a digit added": DIR[:90] + "a" + DIR[90:],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("name", list(mis_copies()))
async def test_an_id_that_cannot_be_whole_is_refused_before_any_request(
    httpx_mock: HTTPXMock, mcp: FastMCP, name: str
) -> None:
    copied = mis_copies()[name]

    with pytest.raises(ValueError) as caught:
        await files.list_children(copied, limit=10, offset=0)
    is_error, text = await call(mcp, {"parent_id_or_path": copied})

    # The external review of 2026-12-15 (issue #33): a non-hex character inside leaves no
    # id's shape, so the tool, from a client that offers no roots, reads it as a relative path
    # and says paths start with '/'. Called with the copy check, the API still refuses it so.
    if name == "a character changed to a non-hex one":
        assert "Paths must start with '/'" in text and "not a valid Onedata file id" not in text
        text = str(caught.value)
    for shown in (str(caught.value), text):
        if name in ANOTHER_LENGTH:  # the header came through and gives the id's length (M-69)
            assert (
                f"{files._shown_id(copied, length=False)} is {len(copied)} characters, while its "
                f"header gives {len(DIR)}: characters were lost or added in copying, or the header "
                "itself was changed. This check never refuses a file id exactly as Onedata 25.0 "
                "writes it, so this value is not an exact copy of a valid Onedata file id."
            ) in shown
        else:
            assert files._shown_id(copied) in shown
            assert (
                "not a valid Onedata file id. This check never refuses a file id exactly as "
                "Onedata 25.0 writes it" in shown
            )
        assert "If you know the file's path, you may give it instead" in shown
    assert is_error is True
    assert httpx_mock.get_requests() == []


# The copies of another length whose header came through whole: refused with that fact (M-69).
ANOTHER_LENGTH = {
    "truncated, a digit short",
    "truncated, a byte short",
    "a digit dropped in the middle",
    "a byte dropped in the middle",
    "doubled",
    "a digit added",
}


@pytest.mark.asyncio
async def test_a_path_is_not_taken_for_an_id_and_a_whole_id_is_sent(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(method="POST", url=lookup_url("/Alpha/d"), json={"fileId": DIR})
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=PAGE)
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=PAGE)

    await files.list_children("/Alpha/d", limit=10, offset=0)
    await files.list_children(DIR, limit=10, offset=0)

    assert len(listings(httpx_mock)) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["", ".", ".."])
async def test_an_empty_id_or_a_dot_segment_is_refused(httpx_mock: HTTPXMock, value: str) -> None:
    """`/data/../children` would be `/children` at the API root."""
    with pytest.raises(ValueError, match=r"Give a path, /<space_name>/<path>, or a file id"):
        await files.list_children(value, limit=10, offset=0)

    assert listings(httpx_mock) == []


@pytest.mark.asyncio
async def test_a_deprecated_attribute_name_is_refused_before_any_request(
    httpx_mock: HTTPXMock,
) -> None:
    with pytest.raises(ValueError, match=r"file_id->fileId"):
        await files.list_children("/Alpha/d", attributes=["file_id"], limit=10, offset=0)

    assert httpx_mock.get_requests() == []


# --- error paths with hints ---------------------------------------------------------------------


@pytest.mark.asyncio
async def test_listing_a_regular_file_says_only_a_directory_has_entries(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(method="POST", url=lookup_url("/Alpha/a.dat"), json={"fileId": DIR})
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **onedata_error(400, "posix", "enotdir")
    )

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children("/Alpha/a.dat", limit=10, offset=0)

    assert str(caught.value).startswith(
        "The path '/Alpha/a.dat' is not a directory: only a directory has entries to list."
    )


# --- 25.0 lists a regular file as its own only entry (it does not answer enotdir) ----------------

A_FILE = "/Alpha/seed.txt"
FILE_ENTRY = {"type": "REG", "size": 5, "path": A_FILE, "name": "seed.txt"}
IT_IS_A_FILE = (  # M-226: told, not refused; which tools follow, test_listing_a_file.py
    "The path given is a regular file, not a directory: this is the file itself, not a list of "
    "what is in it."
)


def children_page(*entries: dict, last: bool = True, token: str | None = None) -> dict:
    return {"json": {"children": list(entries), "isLast": last, "nextPageToken": token}}


def type_reads(httpx_mock: HTTPXMock) -> list:
    """The reads of the target's own type: `GET /data/{id}`, not `/children`."""
    return [
        r
        for r in httpx_mock.get_requests()
        if r.method == "GET" and r.url.path.endswith(f"/data/{DIR}")
    ]


@pytest.mark.asyncio
async def test_a_regular_file_listed_as_its_own_only_child_is_told(
    httpx_mock: HTTPXMock,
) -> None:
    """The entry's `path` is the requested path: a directory never lists itself, so no further
    request is needed."""
    httpx_mock.add_response(method="POST", url=lookup_url(A_FILE), json={"fileId": DIR})
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **children_page(FILE_ENTRY)
    )

    page = await files.list_children(A_FILE, limit=10, offset=0)

    assert page["children"] == [FILE_ENTRY] and page["isLast"] is True
    assert page["note"] == IT_IS_A_FILE and "more" not in page
    assert type_reads(httpx_mock) == []


@pytest.mark.asyncio
async def test_a_file_given_by_id_is_told_from_a_one_file_directory_by_its_type(
    httpx_mock: HTTPXMock,
) -> None:
    """No requested path to compare with: the target's own type decides."""
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **children_page(FILE_ENTRY)
    )
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}", json={"type": "REG"})

    page = await files.list_children(DIR, limit=10, offset=0)

    assert page["note"] == IT_IS_A_FILE.replace("The path", "The id")


@pytest.mark.asyncio
async def test_a_file_is_found_without_the_path_attribute_too(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="POST", url=lookup_url(A_FILE), json={"fileId": DIR})
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **children_page({"name": "seed.txt"})
    )
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}", json={"type": "REG"})

    page = await files.list_children(A_FILE, attributes=["name"], limit=10, offset=0)

    assert page["note"] == IT_IS_A_FILE


@pytest.mark.asyncio
async def test_a_directory_with_one_file_is_listed_without_a_type_read_when_the_path_differs(
    httpx_mock: HTTPXMock,
) -> None:
    """A directory never lists itself: an entry whose path is not the requested one is its
    child, and nothing more is read."""
    entry = {"type": "REG", "path": "/Alpha/d/seed.txt", "name": "seed.txt"}
    httpx_mock.add_response(method="POST", url=lookup_url("/Alpha/d"), json={"fileId": DIR})
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", **children_page(entry))

    page = await files.list_children("/Alpha/d", limit=10, offset=0)

    assert page["children"] == [entry]
    assert type_reads(httpx_mock) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("asked", ["/Alpha/seed.txt/", "/Alpha//seed.txt", "/Alpha/./seed.txt"])
async def test_the_requested_path_is_compared_in_its_canonical_form(
    httpx_mock: HTTPXMock, asked: str
) -> None:
    httpx_mock.add_response(method="POST", url=lookup_url(asked), json={"fileId": DIR})
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **children_page(FILE_ENTRY)
    )

    page = await files.list_children(asked, limit=10, offset=0)

    assert page["note"] == IT_IS_A_FILE and page["children"] == [FILE_ENTRY]
    assert type_reads(httpx_mock) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["DIR", "REG"])
async def test_a_single_untyped_entry_without_a_path_is_told_by_the_targets_type(
    httpx_mock: HTTPXMock, kind: str
) -> None:
    entry = {"name": "seed.txt"}
    httpx_mock.add_response(method="POST", url=lookup_url("/Alpha/d"), json={"fileId": DIR})
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", **children_page(entry))
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}", json={"type": kind})

    page = await files.list_children("/Alpha/d", limit=10, offset=0)
    assert page["children"] == [entry]
    assert page.get("note") == (IT_IS_A_FILE if kind == "REG" else None)
    assert len(type_reads(httpx_mock)) == 1


@pytest.mark.asyncio
async def test_a_directory_with_one_subdirectory_is_listed_without_a_type_read(
    httpx_mock: HTTPXMock,
) -> None:
    """A regular file's own entry is of type REG: another type cannot be one."""
    entry = {"type": "DIR", "path": "/Alpha/d/sub", "name": "sub"}
    httpx_mock.add_response(method="POST", url=lookup_url("/Alpha/d"), json={"fileId": DIR})
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", **children_page(entry))

    page = await files.list_children("/Alpha/d", limit=10, offset=0)

    assert page["children"] == [entry]
    assert type_reads(httpx_mock) == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "page",
    [
        children_page(),
        children_page({"type": "REG", "name": "a"}, {"type": "REG", "name": "b"}),
    ],
    ids=["empty", "two-entries"],
)
async def test_a_page_without_exactly_one_entry_is_not_a_file(
    httpx_mock: HTTPXMock, page: dict
) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", **page)

    result = await files.list_children(DIR, limit=10, offset=0)

    assert result["children"] == page["json"]["children"]
    assert type_reads(httpx_mock) == []


@pytest.mark.asyncio
async def test_a_file_s_page_has_no_token_to_read_on_with(httpx_mock: HTTPXMock) -> None:
    """25.0 gives a last page a token too (M-53): it would lead nowhere here."""
    httpx_mock.add_response(method="POST", url=lookup_url(A_FILE), json={"fileId": DIR})
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **children_page(FILE_ENTRY, token="t1")
    )

    page = await files.list_children(A_FILE, limit=10, offset=0)

    assert page["note"] == IT_IS_A_FILE and "nextPageToken" not in page


@pytest.mark.asyncio
@pytest.mark.parametrize("paging", [{"offset": 10}, {"offset": 0, "token": "t1"}])
async def test_a_later_page_with_one_entry_is_not_taken_for_a_file(
    httpx_mock: HTTPXMock, paging: dict
) -> None:
    """The last page of a long listing may hold one entry; a file only lists itself first."""
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **children_page(FILE_ENTRY)
    )

    result = await files.list_children(DIR, limit=10, **paging)

    assert result["children"] == [FILE_ENTRY] and "note" not in result
    assert type_reads(httpx_mock) == []


@pytest.mark.asyncio
async def test_a_type_that_cannot_be_read_leaves_the_listing_as_it_is(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **children_page({"name": "seed.txt"})
    )
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}", **onedata_error(500, "internal"))

    result = await files.list_children(DIR, limit=10, offset=0)

    assert result["children"] == [{"name": "seed.txt"}]


@pytest.mark.asyncio
async def test_the_model_reads_that_it_is_a_regular_file(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="POST", url=lookup_url(A_FILE), json={"fileId": DIR})
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **children_page(FILE_ENTRY)
    )

    is_error, text = await call(mcp, {"parent_id_or_path": A_FILE})

    assert is_error is False
    assert IT_IS_A_FILE in text
    assert "provider.example" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [500, 502])
@pytest.mark.parametrize("error", [("notFound", None), ("posix", "enoent")], ids=["id", "errno"])
async def test_a_5xx_that_mentions_a_missing_item_keeps_the_uncertainty(
    httpx_mock: HTTPXMock, error: tuple, status: int
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **onedata_error(status, *error)
    )

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0)

    hint = str(caught.value).split(" [", 1)[0]
    assert hint.startswith(
        f"This provider answered {status} and mentioned a missing item: the provider failed, "
        f"and file id {files._shown(DIR)} may also not exist."
    )
    assert "reports nothing" not in hint


@pytest.mark.asyncio
async def test_a_5xx_with_enotdir_does_not_say_the_target_is_not_a_directory(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **onedata_error(500, "posix", "enotdir")
    )

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0)

    assert str(caught.value).startswith("Onedata API request failed: GET")


@pytest.mark.asyncio
async def test_a_5xx_with_enoent_on_the_path_lookup_is_not_a_missing_path(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        method="POST", url=lookup_url("/Alpha/d"), **onedata_error(500, "posix", "enoent")
    )

    with pytest.raises(OnedataApiError) as caught:  # not FileNotFoundError
        await files.list_children("/Alpha/d", limit=10, offset=0)

    assert str(caught.value).startswith(
        "This provider answered 500 and mentioned a missing item: the provider failed, and "
        "path '/Alpha/d' may also not exist."
    )
    assert listings(httpx_mock) == []


@pytest.mark.asyncio
async def test_a_file_on_the_way_of_the_path_names_a_component(httpx_mock: HTTPXMock) -> None:
    """`enotdir` while resolving `/Alpha/a.dat/sub`: a component is not a directory, which says
    nothing of `sub` itself. Which one is said where it can be told (M-226)."""
    httpx_mock.add_response(
        method="POST",
        url=lookup_url("/Alpha/a.dat/sub"),
        **onedata_error(400, "posix", "enotdir"),
    )
    httpx_mock.add_response(
        method="POST", url=lookup_url("/Alpha/a.dat"), **onedata_error(500, "internal")
    )

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children("/Alpha/a.dat/sub", limit=10, offset=0)

    assert str(caught.value).startswith(
        "A component of path '/Alpha/a.dat/sub' before its last part is not a directory, so "
        "this provider cannot resolve the path."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error", "starts"),
    [
        (
            onedata_error(404, "notFound"),
            f"This provider reports nothing at file id {files._shown(DIR)}",
        ),
        (
            onedata_error(400, "posix", "enoent"),
            f"This provider reports nothing at file id {files._shown(DIR)}",
        ),
        (
            onedata_error(400, "badValueIdentifier", key="id"),
            f"This provider rejected file id {files._shown(DIR)}",
        ),
        (
            onedata_error(400, "spaceNotSupportedBy"),
            f"This provider does not support the space of file id {files._shown(DIR)}, so it "
            "cannot list it here; the space may still exist. If it is not the id of the file you "
            "mean",
        ),
        (
            {"status_code": 404, "json": {"error": {"description": "(Onedata's own text)"}}},
            f"This provider answered 404 for file id {files._shown(DIR)} without saying why",
        ),
        (
            onedata_error(403, "forbidden"),
            f"Not allowed to list file id {files._shown(DIR)}: the token has no access to it. If "
            "it is not the id of the file you mean",
        ),
        (
            onedata_error(400, "posix", "eacces"),
            f"Not allowed to list file id {files._shown(DIR)}: the token has no access to it. If "
            "it is not the id of the file you mean",
        ),
    ],
)
async def test_errors_say_what_to_do(httpx_mock: HTTPXMock, error: dict, starts: str) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", **error)

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0)

    assert str(caught.value).startswith(starts)
    assert "(Onedata's own text)" in str(caught.value)


# --- an id the caller copied: a refusal may only mean a bad copy ------------------------------


def _the_token_sees(monkeypatch: pytest.MonkeyPatch, *space_ids: str) -> None:
    spaces = [{"name": f"Space{i}", "spaceId": sid} for i, sid in enumerate(space_ids)]
    monkeypatch.setattr(sys.modules[__name__], "TOKEN_SPACES", spaces)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [onedata_error(403, "forbidden"), onedata_error(400, "posix", "eacces")],
    ids=["403", "eacces"],
)
async def test_a_permission_refusal_of_an_id_leads_with_the_refusal(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, error: dict
) -> None:
    """The id passed the check on a whole id: the refusal first, the copy as a condition, and
    no claim that a missing or changed character gives this answer."""
    _the_token_sees(monkeypatch, SPACE_ID)  # the id's space is one of them
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", **error)

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0)

    text = str(caught.value)
    assert text.startswith(
        f"Not allowed to list file id {files._shown(DIR)}: the token has no access to it. If it "
        "is not the id of the file you mean, copy that file's id exactly from the earlier "
        "answer, or give the path, /<space_name>/<path>."
    )
    assert "will not help" not in text
    assert "missing or changed" not in text and "mis-copied" not in text
    assert "not one this token sees" not in text
    assert "(Onedata's own text)" in text


@pytest.mark.asyncio
async def test_an_id_whose_space_the_token_does_not_see_says_so(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _the_token_sees(monkeypatch, "someOtherSpace0123456789")
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **onedata_error(403, "forbidden")
    )

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0)

    assert "If it is not the id of the file you mean" in str(caught.value)
    assert "The space in the id is not one this token sees at this provider." in str(caught.value)


@pytest.mark.asyncio
async def test_a_space_not_supported_for_an_id_leads_with_the_provider_and_lists_the_spaces(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _the_token_sees(monkeypatch, "s0")
    httpx_mock.add_response(
        method="GET",
        url="https://onezone.example/api/v3/onezone/spaces/s0",
        json={"name": "Alpha", "spaceId": "s0"},
    )
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **onedata_error(400, "spaceNotSupportedBy")
    )

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0)

    text = str(caught.value)
    assert text.startswith(
        f"This provider does not support the space of file id {files._shown(DIR)}, so it cannot "
        "list it here; the space may still exist. If it is not the id of the file you mean"
    )
    assert "or give the path" in text
    assert "The space in the id is not one this token sees at this provider." in text
    assert 'Spaces this token sees at this provider: "Alpha".' in text
    assert "missing or changed" not in text and "mis-copied" not in text


@pytest.mark.asyncio
async def test_the_refusals_of_a_path_keep_their_hints_and_read_no_spaces(
    httpx_mock: HTTPXMock,
) -> None:
    """A path that resolved is not a bad copy: pinned as they always were."""
    httpx_mock.add_response(method="POST", url=lookup_url("/Alpha/d"), json={"fileId": DIR})
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **onedata_error(403, "forbidden")
    )
    with pytest.raises(OnedataApiError) as caught:
        await files.list_children("/Alpha/d", limit=10, offset=0)
    assert str(caught.value).startswith(
        "Not allowed to list path '/Alpha/d': the token has no access to it. Calling again "
        "will not help: tell the user that this access is missing."
    )

    httpx_mock.add_response(method="POST", url=lookup_url("/Beta/d"), json={"fileId": DIR})
    httpx_mock.add_response(
        method="GET",
        url=f"{API}/data/{DIR}/children",
        **onedata_error(400, "spaceNotSupportedBy"),
    )
    with pytest.raises(OnedataApiError) as caught:
        await files.list_children("/Beta/d", limit=10, offset=0)
    assert str(caught.value).startswith(
        "This provider does not support the space of path '/Beta/d', so it cannot list it here; "
        "the space may still exist."
    )
    assert "mis-copied" not in str(caught.value)


# --- F3: the answer itself says more entries follow --------------------------------------------

MORE = "More entries follow: call again with token set to nextPageToken."
TWO = [{"name": "a.dat"}, {"name": "b.dat"}]  # one entry would be read as a file listed as itself


@pytest.mark.asyncio
async def test_a_page_that_is_not_the_last_says_more_entries_follow(
    httpx_mock: HTTPXMock,
) -> None:
    page = {"children": TWO, "isLast": False, "nextPageToken": "tok-1"}
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=page)

    out = await files.list_children(DIR, attributes=["name"], limit=1, offset=0)

    assert out["more"] == MORE
    assert {k: v for k, v in out.items() if k != "more"} == page  # nothing else changed


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "page",
    [
        {"children": [], "isLast": True, "nextPageToken": None},
        {"children": TWO, "isLast": True},
        {"children": TWO},  # an answer that does not say: nothing is claimed
    ],
    ids=["last", "last-no-token-key", "no-isLast"],
)
async def test_the_last_page_and_an_answer_that_does_not_say_get_no_note(
    httpx_mock: HTTPXMock, page: dict
) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=page)

    out = await files.list_children(DIR, attributes=["name"], limit=10, offset=0)

    assert "more" not in out
    assert out == page


@pytest.mark.asyncio
async def test_a_page_that_is_not_the_last_but_has_no_token_does_not_send_the_caller_to_one(
    httpx_mock: HTTPXMock,
) -> None:
    page = {"children": TWO, "isLast": False, "nextPageToken": None}
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=page)

    out = await files.list_children(DIR, attributes=["name"], limit=1, offset=0)

    assert out["more"] == "More entries follow."


@pytest.mark.asyncio
async def test_the_note_reaches_the_model_and_agrees_with_the_description(
    httpx_mock: HTTPXMock, mcp: FastMCP
) -> None:
    page = {"children": TWO, "isLast": False, "nextPageToken": "tok-1"}
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=page)

    async with Client(mcp) as client:
        result = await client.call_tool("list_children", {"parent_id_or_path": DIR})
        tool = next(t for t in await client.list_tools() if t.name == "list_children")

    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    assert result.structured_content["more"] == MORE
    assert MORE in text  # in the text a client shows, as well
    # the description says the same, in the same words about the same two fields
    description = " ".join(tool.description.split())
    assert "call again with `token` set to `nextPageToken`" in description
    assert "nextPageToken" in MORE and "token set to" in MORE
    assert [name for name in (ALL_KNOWN | FLAG_GATED) if name in MORE] == []


@pytest.mark.asyncio
async def test_a_path_that_names_nothing_says_so(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST", url=lookup_url("/Alpha/archive"), **onedata_error(400, "posix", "enoent")
    )
    httpx_mock.add_response(method="POST", url=lookup_url("/Alpha"), json={"fileId": "S"})

    with pytest.raises(FileNotFoundError, match=r'^Path "/Alpha/archive" not found\. Only what'):
        await files.list_children("/Alpha/archive", limit=10, offset=0)


@pytest.mark.asyncio
async def test_a_bad_token_passes_onedatas_error_on(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="GET",
        url=f"{API}/data/{DIR}/children",
        **onedata_error(400, "badValueToken", key="token"),
    )

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0, token="garbage")

    assert "badValueToken" in str(caught.value) and "rejected" not in str(caught.value)


@pytest.mark.asyncio
async def test_a_server_error_on_a_page_token_says_how_to_start_over(httpx_mock: HTTPXMock) -> None:
    """Onedata 25.0 answers a made-up or stale token with 500 internalServerError (seen live)."""
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **onedata_error(500, "internalServerError")
    )

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0, token="garbage")

    text = str(caught.value)
    assert "exactly as the previous page's nextPageToken gave it. To go on without" in text
    assert "internalServerError" in text


# M-53: 25.0 gives a last page (`isLast: true`) a `nextPageToken` too, and answers that token,
# sent back, with `400 posix eagain` (GLM LCi #6, `rerun2-k8`). The tool cannot see the previous
# page, and `eagain` alone does not say why, so the hint is conditional.
EAGAIN = onedata_error(400, "posix", "eagain")
LAST_PAGE_HINT = (
    "The provider would not continue from this page token (eagain). A token sent back from a "
    "page that had isLast true is answered like this: if the previous page had isLast true, the "
    "listing had already ended there and there is nothing more to list. To start over, list "
    "again without a token."
)


# M-53's candidate, made: 25.0's last page carries a `nextPageToken` beside `isLast: true`,
# which invites one more call (sent back 6 times in the small-model probes' backfill: Qwen4 2,
# Inkling 4). A page marked the last is passed on without it.


@pytest.mark.asyncio
async def test_a_last_page_is_passed_on_without_its_page_token(httpx_mock: HTTPXMock) -> None:
    page = {"children": TWO, "isLast": True, "nextPageToken": "g2gEZAAQ-last-page"}
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=page)

    out = await files.list_children(DIR, attributes=["name"], limit=10, offset=0)

    assert out == {"children": TWO, "isLast": True}


@pytest.mark.asyncio
async def test_a_page_that_is_not_the_last_keeps_its_page_token(httpx_mock: HTTPXMock) -> None:
    page = {"children": TWO, "isLast": False, "nextPageToken": "g2gEZAAQ-next"}
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=page)

    out = await files.list_children(DIR, attributes=["name"], limit=2, offset=0)

    assert out["nextPageToken"] == "g2gEZAAQ-next" and out["isLast"] is False


@pytest.mark.asyncio
async def test_a_recursive_listings_last_page_is_passed_on_without_its_page_token(
    httpx_mock: HTTPXMock,
) -> None:
    page = {"files": [{"path": "a.nc"}], "isLast": True, "nextPageToken": "g2gEZAAQ-last"}
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/files", json=page)

    out = await files.list_files_recursively(DIR, attributes=["path"], limit=10)

    assert out == {"files": [{"path": "a.nc"}], "isLast": True}


@pytest.mark.asyncio
async def test_a_last_pages_token_sent_back_gets_a_conditional_hint(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", **EAGAIN)

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0, token="g2gEZAAQ-last-page")

    hint, onedata = str(caught.value).split(" [", 1)
    assert hint == LAST_PAGE_HINT
    assert "eagain" in onedata  # Onedata's own message follows, and says no more


@pytest.mark.asyncio
async def test_the_last_page_hint_reaches_the_model(mcp: FastMCP, httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", **EAGAIN)

    async with Client(mcp) as client:
        result = await client.call_tool(
            "list_children",
            {"parent_id_or_path": DIR, "token": "g2gEZAAQ-last-page"},
            raise_on_error=False,
        )

    assert result.is_error is True
    assert LAST_PAGE_HINT in result.content[0].text


@pytest.mark.asyncio
async def test_an_eagain_without_a_token_gets_no_page_token_hint(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", **EAGAIN)

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0)

    assert "nextPageToken" not in str(caught.value) and "eagain" in str(caught.value)


@pytest.mark.asyncio
async def test_a_server_error_without_a_token_gets_no_token_hint(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", **onedata_error(500, "internalServerError")
    )

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0)

    assert "nextPageToken" not in str(caught.value)


@pytest.mark.asyncio
async def test_an_empty_directory_is_an_empty_last_page(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=PAGE)

    assert await files.list_children(DIR, limit=10, offset=0) == PAGE


# --- through the MCP client ---------------------------------------------------------------------


@pytest.mark.asyncio
async def test_attributes_as_json_text_are_read_as_a_list(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=PAGE)

    is_error, text = await call(mcp, {"parent_id_or_path": DIR, "attributes": '["name", "type"]'})

    assert is_error is False, text
    (sent,) = listings(httpx_mock)
    assert json.loads(sent.content)["attributes"] == ["name", "type"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "needle"),
    [
        # "name,type" is read as its names since batch 9 (M-115); a bracketed text is not
        ({"attributes": "[name, type]"}, "attributes must be a list of attribute names"),
        ({"offset": -1}, "greater than or equal to 0"),
        ({"offset": 501}, "less than or equal to 500"),
        ({"limit": 0}, "greater than or equal to 1"),
        ({"limit": 101}, "less than or equal to 100"),
        ({"offset": 10, "token": "tok-1"}, "Pass token or offset, not both"),
    ],
)
async def test_bad_arguments_are_refused_with_what_to_send(
    mcp: FastMCP, httpx_mock: HTTPXMock, arguments: dict, needle: str
) -> None:
    is_error, text = await call(mcp, {"parent_id_or_path": DIR, **arguments})

    assert is_error is True and needle in text
    assert listings(httpx_mock) == []


@pytest.mark.asyncio
async def test_a_second_page_through_the_client_sends_no_offset(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=PAGE)

    is_error, text = await call(mcp, {"parent_id_or_path": DIR, "token": "tok-10"})

    assert is_error is False, text
    (sent,) = listings(httpx_mock)
    assert "offset" not in json.loads(sent.content)


# --- the surface (gate 2) ----------------------------------------------------------------------


async def _tool(mcp: FastMCP):
    async with Client(mcp) as client:
        return next(t for t in await client.list_tools() if t.name == "list_children")


@pytest.mark.asyncio
async def test_the_description_follows_the_surface_rules(mcp: FastMCP) -> None:
    """design/10, gate 2: it says what it returns and how to page, lists the attribute names
    itself (it names no other tool, since the three file tools may be offered apart), and
    cites no document."""
    tool = await _tool(mcp)
    props = tool.inputSchema["properties"]
    text = f"{tool.description} " + " ".join(p["description"] for p in props.values())

    for needle in ("returns one page", "isLast", "nextPageToken", "DIR for a directory"):
        assert needle in tool.description
    assert "posixPermissions" in props["attributes"]["description"]
    others = (ALL_KNOWN | FLAG_GATED) - {"list_children"}
    assert [name for name in others if re.search(rf"\b{name}\b", text)] == []
    assert not re.search(r"\.md\b|design/|research/|https?://|§|\bM-\d", text)
    assert (props["offset"]["minimum"], props["offset"]["maximum"]) == (0, 500)
    assert props["attributes"]["anyOf"][0]["maxItems"] == 64
    assert tool.annotations.readOnlyHint is True


# --- M-50: a whole id that names nothing, and a copied id with spaces in it -------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [onedata_error(404, "notFound"), onedata_error(400, "posix", "enoent")]
)
async def test_a_directory_id_that_names_nothing_gets_the_refusal_then_a_conditional_copy_hint(
    httpx_mock: HTTPXMock, error: dict
) -> None:
    """M-50: the provider's refusal first, then what to do if it is not the directory meant;
    the id passed the whole-id check, so the hint does not call it "not a file id"."""
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", **error)

    with pytest.raises(OnedataApiError) as caught:
        await files.list_children(DIR, limit=10, offset=0)

    hint, onedata = str(caught.value).split(" [", 1)
    assert hint == (
        f"This provider reports nothing at file id {files._shown(DIR)}: it may have been "
        "deleted. If it is not the id of the file you mean, copy that file's id exactly from "
        "the earlier answer, or give the path, /<space_name>/<path>."
    )
    assert "not a file id" not in hint
    assert "(Onedata's own text)" in onedata


@pytest.mark.asyncio
async def test_a_directory_id_with_spaces_in_it_is_refused_with_remove_the_spaces(
    httpx_mock: HTTPXMock,
) -> None:
    with pytest.raises(ValueError, match="remove the spaces: an Onedata file id has none"):
        await files.list_children(DIR[:11] + " " + DIR[11:], limit=10, offset=0)

    assert listings(httpx_mock) == []
