"""A path or a directory's name given where a space is asked (M-76), as a model sees it.

Nanbeige passed a directory's name (33 calls) or a path (31: `/omcp-nanbeige/logs-x`,
`/omcp-nanbeige/`, `omcp-nanbeige/logs-x`) as `space_id` to list_space_providers and
list_space_transfers, 67 refused calls in 66 trials; Inkling 10. The refusal listed every space's
name and did not say where the space is in what the model held. Now a path whose first part names
a space is read as that space, and the answer says so; anything else is refused with where a
space is in a path. A bare directory name is never searched for.
"""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api.spaces import SPACE_IS_FIRST_PART
from onedata_mcp.api.transfers import EMPTY_ONGOING_NOTE
from onedata_mcp.modules import spaces as spaces_module
from onedata_mcp.modules import transfers as transfers_module

BASE = "https://provider.example/api/v3/oneprovider"
MINE = "sp-nanbeige"
LISTING = [
    {"spaceId": MINE, "name": "omcp-nanbeige"},
    {"spaceId": "sp-other", "name": "omcp-other"},
]
PROVIDERS = {
    "name": "omcp-nanbeige",
    "spaceId": MINE,
    "providers": [{"providerId": "p1", "providerName": "vistula-dc"}],
}


@pytest.fixture
def mcp(monkeypatch: pytest.MonkeyPatch) -> FastMCP:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://zone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    app = FastMCP(name="onedata-mcp-test")
    spaces_module.register_module(app)
    transfers_module.register_module(app)
    return app


async def _call(app: FastMCP, tool: str, space_id: str, **more: str) -> tuple[bool, object]:
    async with Client(app) as client:
        arguments = {"space_id": space_id, **more}
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    if result.is_error:
        return False, result.content[0].text
    return True, result.data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "given",
    ["/omcp-nanbeige/logs-x", "omcp-nanbeige/logs-x", "/omcp-nanbeige/", "/omcp-nanbeige"],
)
async def test_a_path_is_read_as_its_first_part_and_the_answer_says_so(
    mcp: FastMCP, httpx_mock: HTTPXMock, given: str
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces/{MINE}", json=PROVIDERS)

    ok, answer = await _call(mcp, "list_space_providers", given)

    assert ok, answer
    assert answer["providers"] == PROVIDERS["providers"]
    assert answer["read_as"] == (
        f"space_id {given!r} was read as the space 'omcp-nanbeige', its path's first part."
    )


@pytest.mark.asyncio
async def test_the_transfer_listing_reads_a_path_as_its_space_too(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{MINE}/transfers?state=ongoing&limit=100",
        json={"transfers": ["t1"], "nextPageToken": None},
    )

    _is_a(httpx_mock, "/omcp-nanbeige/logs-x", "DIR")

    ok, answer = await _call(mcp, "list_space_transfers", "/omcp-nanbeige/logs-x")

    assert ok, answer
    assert answer["transfers"] == ["t1"]
    assert "'omcp-nanbeige', its path's first part" in answer["read_as"]


@pytest.mark.asyncio
async def test_a_space_given_by_its_name_has_no_reading_to_report(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces/{MINE}", json=PROVIDERS)

    ok, answer = await _call(mcp, "list_space_providers", "omcp-nanbeige")

    assert ok and "read_as" not in answer


@pytest.mark.asyncio
async def test_a_directory_name_is_refused_with_where_a_space_is_in_a_path(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)

    ok, text = await _call(mcp, "list_space_providers", "logs-lcnhkcodpnia")

    assert not ok
    assert "Space 'logs-lcnhkcodpnia' not found." in text
    assert SPACE_IS_FIRST_PART in text
    assert "Available names: ['omcp-nanbeige', 'omcp-other']" in text
    assert len(httpx_mock.get_requests()) == 1  # no space's providers were read


@pytest.mark.asyncio
async def test_a_path_whose_first_part_is_no_space_says_which_part_was_tried(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)

    ok, text = await _call(mcp, "list_space_transfers", "/logs-x/data.nc")

    assert not ok
    assert "nor a space named 'logs-x', its first part" in text
    assert SPACE_IS_FIRST_PART in text
    assert len(httpx_mock.get_requests()) == 1  # no space's transfers were listed


# --- after the external review of batches 2 and 3 ------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "given", ["/omcp-other/../omcp-nanbeige/f.dat", "/omcp-nanbeige/./logs", "omcp-nanbeige/.."]
)
async def test_a_path_with_dot_parts_is_refused_not_read_as_its_first_part(
    mcp: FastMCP, httpx_mock: HTTPXMock, given: str
) -> None:
    """'/omcp-a/../omcp-b/f' leaves omcp-a: read as omcp-a it would act on a space the path
    does not end in. A path with '.' or '..' parts is refused, and nothing is listed."""
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)

    ok, text = await _call(mcp, "list_space_providers", given)

    assert not ok
    assert "'.' or '..'" in text
    assert len(httpx_mock.get_requests()) == 1  # no space's providers were read


# --- a file's path given as the space of a transfer listing (M-193, design/62) --------------------
#
# With all 23 tools on offer, Bielik gave `space_id="/omcp-bielik/…/p4/relocated.bin"` and no `file`
# in 3 of 4 trials that ask for the file's latest transfer. Read as the space, the answer was "No
# transfer in this space is ongoing now", and the model reported that the file has no transfers.

FILE = "/omcp-nanbeige/logs-x/relocated.bin"


def _is_a(httpx_mock: HTTPXMock, path: str, kind: str, *, fid: str = "id0") -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/lookup-file-id/{path.replace('/', '%2F')}",
        json={"fileId": fid},
        is_reusable=True,
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/data/{fid}",
        json={"type": kind, "fileId": fid, "path": path},
        is_reusable=True,
    )


def _two_ended_transfers(httpx_mock: HTTPXMock) -> None:
    for state in ("waiting", "ongoing", "ended"):
        listed = ["tOther", "tOld", "tNew"] if state == "ended" else []
        httpx_mock.add_response(
            method="GET",
            url=f"{BASE}/spaces/{MINE}/transfers?state={state}&limit=32",
            json={"transfers": listed, "nextPageToken": None},
        )
    for tid, fid, at in (("tOther", "id9", 300), ("tOld", "id0", 100), ("tNew", "id0", 200)):
        httpx_mock.add_response(
            method="GET",
            url=f"{BASE}/transfers/{tid}",
            json={"fileId": fid, "scheduleTime": at, "transferStatus": "completed"},
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("given", [FILE, FILE + "/", FILE.lstrip("/")])
@pytest.mark.parametrize("state", [None, "ongoing", "ended"])
async def test_a_file_s_path_as_the_space_lists_the_file_s_transfers(
    mcp: FastMCP, httpx_mock: HTTPXMock, given: str, state: str | None
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    _is_a(httpx_mock, FILE, "REG")
    _two_ended_transfers(httpx_mock)

    more = {"state": state} if state else {}
    ok, answer = await _call(mcp, "list_space_transfers", given, **more)

    assert ok, answer
    assert answer["file"] == FILE
    assert answer["transfers"] == ["tNew", "tOld"]  # the file's own, newest first
    assert "the newest is tNew" in answer["note"]
    assert answer["read_as"] == (
        f"space_id {given!r} names a file, so it was read as file: its transfers, in every state."
    )


@pytest.mark.asyncio
async def test_a_path_that_is_not_there_is_read_as_its_space_as_before(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/lookup-file-id/{FILE.replace('/', '%2F')}",
        status_code=400,
        json={"error": {"id": "posix", "details": {"errno": "enoent"}}},
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{MINE}/transfers?state=ongoing&limit=100",
        json={"transfers": [], "nextPageToken": None},
    )

    ok, answer = await _call(mcp, "list_space_transfers", FILE)

    assert ok, answer
    assert answer["note"] == EMPTY_ONGOING_NOTE
    assert "its path's first part" in answer["read_as"]


@pytest.mark.asyncio
async def test_a_later_page_stays_a_page_of_the_space_s_listing(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """The token is from a listing of the space; nothing is looked up."""
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{MINE}/transfers?state=ongoing&limit=100&page_token=p2",
        json={"transfers": ["t1"], "nextPageToken": None},
    )

    ok, answer = await _call(mcp, "list_space_transfers", FILE, page_token="p2")

    assert ok and answer["transfers"] == ["t1"], answer


@pytest.mark.asyncio
async def test_the_file_given_beside_a_path_as_the_space_is_the_one_listed(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    _is_a(httpx_mock, FILE, "REG")
    _two_ended_transfers(httpx_mock)

    ok, answer = await _call(mcp, "list_space_transfers", "/omcp-nanbeige/logs-x", file=FILE)

    assert ok and answer["transfers"] == ["tNew", "tOld"], answer
    assert "its path's first part" in answer["read_as"]


@pytest.mark.asyncio
async def test_a_space_by_its_name_costs_no_look_at_a_file(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{MINE}/transfers?state=ongoing&limit=100",
        json={"transfers": [], "nextPageToken": None},
    )

    ok, answer = await _call(mcp, "list_space_transfers", "/omcp-nanbeige/")

    assert ok, answer
    assert len(httpx_mock.get_requests()) == 2
