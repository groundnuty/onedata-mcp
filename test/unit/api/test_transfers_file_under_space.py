"""M-103: list_space_transfers' `file` given without the space's name is read under the space.

Phase B's round 1, eight filtered calls (every one in the evidence store): Qwen3.6 P3 #0, #1,
#4, #5, #7 and P4 #2, and Nanbeige P3 #1, gave `/logs-<dir>/p3/result.bin` (or P4's
`/logs-<dir>/p4/relocated.bin`) with `space_id` the space's name, and drew `Path "..." not
found`; Qwen3.6 P3 #5 then gave `logs-<dir>/p3/result.bin`, refused before any request ("Paths
must start with '/'"). Each next call gave the whole path. The tool now reads such a path under
the space, after the path as given names nothing, and says so (`read_as`), by the rule of
batches 2 to 5 (M-59, M-76, M-89, M-12): the value's own reading first.
"""

from __future__ import annotations

import json
import posixpath
import re
from typing import Any

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import files as files_api
from onedata_mcp.api import spaces as spaces_api
from onedata_mcp.api import transfers
from onedata_mcp.modules import transfers as transfers_module
from test.unit.object_ids import file_id

SPACE = "9742830720c0ef94496dad1d96595736ch776e"
NAME = "omcp-qwen36"
P3 = f"/{NAME}/logs-gfmmpomgaaln/p3/result.bin"
P3_ID = file_id("uuid-p3", SPACE)
P4 = f"/{NAME}/logs-opfapknakcen/p4/relocated.bin"
P4_ID = file_id("uuid-p4", SPACE)
DIR_LIKE_SPACE = f"/{NAME}/{NAME}/x.bin"  # a directory named like the space, inside it


class Fed:
    """Files by absolute path (the lookup resolves `.` and `..` as POSIX does, so a path that
    left the space would be found); the space's own record; no transfers."""

    def __init__(self) -> None:
        self.files = {P3: P3_ID, P4: P4_ID, DIR_LIKE_SPACE: file_id("uuid-dl", SPACE)}
        self.looked_up: list[str] = []
        self.space_reads = 0
        self.space_name: Any = NAME
        self.space_fails = False

    async def get_file_attributes(
        self, value: str, *, attributes: Any = None, copied_id: bool = False
    ) -> dict[str, Any]:
        if not value.startswith("/"):  # the real check's refusal, before any request
            files_api._require_complete_id(value)
            return {"fileId": value, "path": next(p for p, f in self.files.items() if f == value)}
        self.looked_up.append(value)
        resolved = posixpath.normpath(value)
        if resolved not in self.files:
            raise FileNotFoundError(f'Path "{value}" not found')
        return {"fileId": self.files[resolved], "path": resolved}

    async def get_space_providers(self, space_id: str) -> dict[str, Any]:
        assert space_id == SPACE
        self.space_reads += 1
        if self.space_fails:
            raise transfers.OnedataApiError("Onedata API request failed: GET /spaces/x", {})
        return {"name": self.space_name, "spaceId": SPACE, "providers": []}

    async def list_space_transfers(self, space_id: str, **_: Any) -> dict[str, Any]:
        return {"transfers": [], "nextPageToken": None}


@pytest.fixture
def fed(monkeypatch: pytest.MonkeyPatch) -> Fed:
    fake = Fed()
    monkeypatch.setattr(transfers, "get_file_attributes", fake.get_file_attributes)
    monkeypatch.setattr(transfers, "list_space_transfers", fake.list_space_transfers)
    monkeypatch.setattr(spaces_api, "get_space_providers", fake.get_space_providers)
    return fake


# --- the recorded calls --------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("given", "whole"),
    [
        ("/logs-gfmmpomgaaln/p3/result.bin", P3),  # Qwen3.6 P3 #0 (and #1, #4, #5, #7)
        ("/logs-opfapknakcen/p4/relocated.bin", P4),  # Qwen3.6 P4 #2
        ("logs-gfmmpomgaaln/p3/result.bin", P3),  # Qwen3.6 P3 #5's second call
    ],
    ids=["p3-slash", "p4-slash", "p3-no-slash"],
)
async def test_a_path_without_the_space_is_read_under_it_and_said(
    fed: Fed, given: str, whole: str
) -> None:
    answer = await transfers.transfers_of_file(SPACE, given)
    assert answer["file"] == whole
    assert answer["read_as"] == transfers.FILE_READ_AS
    assert fed.space_reads == 1
    # the path as given first, when it has its slash; the path under the space after it
    assert fed.looked_up == ([given] if given.startswith("/") else []) + [whole]


@pytest.mark.asyncio
async def test_the_whole_path_reads_as_before_with_no_read_as_and_no_space_read(
    fed: Fed,
) -> None:
    answer = await transfers.transfers_of_file(SPACE, P3)
    assert "read_as" not in answer
    assert fed.looked_up == [P3]
    assert fed.space_reads == 0


@pytest.mark.asyncio
async def test_a_file_id_reads_as_before(fed: Fed) -> None:
    answer = await transfers.transfers_of_file(SPACE, P3_ID)
    assert answer["file"] == P3 and "read_as" not in answer
    assert fed.looked_up == [] and fed.space_reads == 0


@pytest.mark.asyncio
async def test_a_mis_copied_id_keeps_the_id_refusal(fed: Fed) -> None:
    """A bare token is an id: M-69's refusal, not a reading under the space."""
    with pytest.raises(ValueError) as refused:
        await transfers.transfers_of_file(SPACE, P3_ID[:-2])
    assert "Paths must start" not in str(refused.value)
    assert fed.space_reads == 0


# --- the literal reading wins whenever it names a file ---------------------------------------


@pytest.mark.asyncio
async def test_a_path_whose_first_part_is_the_space_is_never_read_again_under_it(
    fed: Fed,
) -> None:
    with pytest.raises(FileNotFoundError, match=re.escape(f'Path "/{NAME}/logs-z/a.bin"')):
        await transfers.transfers_of_file(SPACE, f"/{NAME}/logs-z/a.bin")
    assert fed.looked_up == [f"/{NAME}/logs-z/a.bin"]
    assert fed.space_reads == 1  # the name is read to tell; no second lookup


@pytest.mark.asyncio
async def test_a_directory_named_like_the_space_keeps_the_literal_reading(fed: Fed) -> None:
    answer = await transfers.transfers_of_file(SPACE, DIR_LIKE_SPACE)
    assert answer["file"] == DIR_LIKE_SPACE and "read_as" not in answer
    assert fed.space_reads == 0


@pytest.mark.asyncio
async def test_a_path_that_names_a_file_in_another_space_is_refused_as_before(
    fed: Fed,
) -> None:
    other_space = "1111111111c0ef94496dad1d96595736ch1111"
    fed.files["/omcp-other/logs-gfmmpomgaaln/p3/result.bin"] = file_id("u", other_space)
    with pytest.raises(ValueError, match="is not in the space given as space_id"):
        await transfers.transfers_of_file(SPACE, "/omcp-other/logs-gfmmpomgaaln/p3/result.bin")
    assert fed.space_reads == 0


# --- both readings naming nothing: the error the value as given got --------------------------


@pytest.mark.asyncio
async def test_both_readings_missing_raise_the_path_as_given(fed: Fed) -> None:
    with pytest.raises(FileNotFoundError) as missing:
        await transfers.transfers_of_file(SPACE, "/logs-nothing/p3/result.bin")
    assert str(missing.value) == 'Path "/logs-nothing/p3/result.bin" not found'
    assert fed.looked_up == ["/logs-nothing/p3/result.bin", f"/{NAME}/logs-nothing/p3/result.bin"]


@pytest.mark.asyncio
async def test_a_path_without_its_slash_naming_nothing_keeps_its_refusal(fed: Fed) -> None:
    with pytest.raises(ValueError, match=re.escape("Paths must start with '/'")):
        await transfers.transfers_of_file(SPACE, "logs-nothing/p3/result.bin")


@pytest.mark.asyncio
async def test_a_path_without_its_slash_starting_with_the_space_keeps_its_refusal(
    fed: Fed,
) -> None:
    """Not seen; its refusal already says what to add (the leading '/')."""
    with pytest.raises(ValueError, match=re.escape("Paths must start with '/'")):
        await transfers.transfers_of_file(SPACE, P3.lstrip("/"))
    assert fed.looked_up == []


@pytest.mark.asyncio
@pytest.mark.parametrize("name", [None, "", 7, "a/b", ".."])
async def test_a_space_name_that_cannot_be_used_gives_no_second_reading(
    fed: Fed, name: Any
) -> None:
    fed.space_name = name
    with pytest.raises(FileNotFoundError, match=re.escape('Path "/logs-gfmmpomgaaln/')):
        await transfers.transfers_of_file(SPACE, "/logs-gfmmpomgaaln/p3/result.bin")
    assert fed.looked_up == ["/logs-gfmmpomgaaln/p3/result.bin"]


@pytest.mark.asyncio
async def test_a_failed_space_read_gives_no_second_reading(fed: Fed) -> None:
    fed.space_fails = True
    with pytest.raises(FileNotFoundError, match=re.escape('Path "/logs-gfmmpomgaaln/')):
        await transfers.transfers_of_file(SPACE, "/logs-gfmmpomgaaln/p3/result.bin")
    with pytest.raises(ValueError, match=re.escape("Paths must start with '/'")):
        await transfers.transfers_of_file(SPACE, "logs-gfmmpomgaaln/p3/result.bin")


@pytest.mark.asyncio
async def test_another_failure_of_the_path_as_given_raises_as_before(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def forbidden(value: str, **_: Any) -> dict[str, Any]:
        raise transfers.OnedataApiError("Not allowed", {"status_code": 403})

    monkeypatch.setattr(transfers, "get_file_attributes", forbidden)
    with pytest.raises(transfers.OnedataApiError, match="Not allowed"):
        await transfers.transfers_of_file(SPACE, "/logs-gfmmpomgaaln/p3/result.bin")
    assert fed.space_reads == 0


@pytest.mark.asyncio
async def test_a_failure_of_the_reading_under_the_space_raises_the_first_error(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def lookup(value: str, **_: Any) -> dict[str, Any]:
        if value.startswith(f"/{NAME}/"):
            raise transfers.OnedataApiError("Not allowed", {"status_code": 403})
        raise FileNotFoundError(f'Path "{value}" not found')

    monkeypatch.setattr(transfers, "get_file_attributes", lookup)
    with pytest.raises(FileNotFoundError, match=re.escape('Path "/logs-gfmmpomgaaln/')):
        await transfers.transfers_of_file(SPACE, "/logs-gfmmpomgaaln/p3/result.bin")


# --- '.', '..' and empty parts -----------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "given",
    [
        "/logs-gfmmpomgaaln/../logs-gfmmpomgaaln/p3/result.bin",
        f"/{NAME}/logs-x/../logs-gfmmpomgaaln/p3/result.bin",
        "/./logs-gfmmpomgaaln/p3/result.bin",
        "../omcp-other/x.bin",
        "logs-gfmmpomgaaln/./p3/result.bin",
        "/..",
    ],
)
async def test_a_dot_part_is_refused_before_any_request(fed: Fed, given: str) -> None:
    with pytest.raises(ValueError, match=re.escape("has a '.' or '..' part")):
        await transfers.transfers_of_file(SPACE, given)
    assert fed.looked_up == [] and fed.space_reads == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "given",
    ["//logs-gfmmpomgaaln//p3/result.bin", "logs-gfmmpomgaaln//p3/result.bin"],
)
async def test_empty_parts_are_dropped(fed: Fed, given: str) -> None:
    answer = await transfers.transfers_of_file(SPACE, given)
    assert answer["file"] == P3 and answer["read_as"] == transfers.FILE_READ_AS
    assert all("//" not in p for p in fed.looked_up)


@pytest.mark.asyncio
async def test_a_whole_path_with_empty_parts_is_looked_up_canonical(fed: Fed) -> None:
    answer = await transfers.transfers_of_file(SPACE, f"/{NAME}//logs-gfmmpomgaaln/p3/result.bin")
    assert answer["file"] == P3 and "read_as" not in answer
    assert fed.looked_up == [P3]


# --- the sentence, and the answer's read_as with the space's ----------------------------------


def test_the_sentence_names_no_path_no_tool_no_digit_and_no_p3_word() -> None:
    from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED

    s = transfers.FILE_READ_AS
    assert "/" not in s and not re.search(r"\d", s)
    assert not any(name in s for name in ALL_KNOWN | FLAG_GATED)
    assert "transfer" not in s.lower() and "fulfilled" not in s.lower()


def test_a_space_read_from_a_path_keeps_the_files_read_as_before_it() -> None:
    space = (
        "space_id '/omcp-qwen36/logs-x' was read as the space 'omcp-qwen36', its path's first part."
    )
    answer = spaces_api.with_space_read_as({"count": 0, "read_as": transfers.FILE_READ_AS}, space)
    # the space's sentence stays the reading's end (the harness reads it so; the review)
    assert answer["read_as"] == f"{transfers.FILE_READ_AS} {space}"
    assert spaces_api.with_space_read_as({"count": 0}, space)["read_as"] == space
    assert spaces_api.with_space_read_as({"read_as": "x"}, None) == {"read_as": "x"}


@pytest.mark.asyncio
async def test_a_later_page_takes_the_same_reading(fed: Fed) -> None:
    """Nothing is remembered: a page token from the reading under the space reads on there."""
    first = await transfers.transfers_of_file(SPACE, "/logs-gfmmpomgaaln/p3/result.bin")
    tag = transfers._scan_tag(SPACE, P3_ID)
    again = await transfers.transfers_of_file(
        SPACE, "/logs-gfmmpomgaaln/p3/result.bin", page_token=f"ended:{tag}:"
    )
    assert first["read_as"] == again["read_as"] == transfers.FILE_READ_AS


# --- through MCP and the real resolver ---------------------------------------------------------

HOST = "oneprovider.example"
API = f"https://{HOST}/api/v3/oneprovider"


@pytest.mark.asyncio
async def test_the_tool_reads_the_recorded_call_under_the_space(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Qwen3.6 P3 #0's call, end to end: the provider's structured not-found for the path as
    given (as 25.0 answered it), the space's record, the lookup under the space."""
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", f"https://{HOST}")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    from urllib.parse import quote

    httpx_mock.add_response(
        method="GET",
        url=f"{API}/spaces",
        json=[{"name": NAME, "spaceId": SPACE, "providers": []}],
    )
    given = "/logs-gfmmpomgaaln/p3/result.bin"
    httpx_mock.add_response(
        method="POST",
        url=f"{API}/lookup-file-id/{quote(given, safe='')}",
        status_code=400,
        json={"error": {"id": "posix", "details": {"errno": "enoent"}, "description": "x"}},
    )
    httpx_mock.add_response(
        method="GET", url=f"{API}/spaces/{SPACE}", json={"name": NAME, "spaceId": SPACE}
    )
    httpx_mock.add_response(
        method="POST", url=f"{API}/lookup-file-id/{quote(P3, safe='')}", json={"fileId": P3_ID}
    )
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{P3_ID}", json={"fileId": P3_ID, "path": P3}
    )
    for _ in range(3):  # the three states' listings, empty
        httpx_mock.add_response(
            method="GET",
            url=re.compile(rf"{re.escape(API)}/spaces/{SPACE}/transfers\?.*"),
            json={"transfers": [], "nextPageToken": None},
        )
    mcp = FastMCP(name="t")
    transfers_module.register_module(mcp)
    async with Client(mcp) as client:
        result = await client.call_tool("list_space_transfers", {"space_id": NAME, "file": given})
    answer = json.loads(result.content[0].text)
    assert answer["file"] == P3
    assert answer["read_as"] == transfers.FILE_READ_AS
    assert answer["count"] == 0


# --- after the external review (design/26): finding 6's gaps ---------------------------------


@pytest.mark.asyncio
async def test_a_timeout_in_the_second_reading_names_only_the_value_given(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def lookup(value: str, **_: Any) -> dict[str, Any]:
        if value.startswith(f"/{NAME}/"):
            raise TimeoutError
        raise FileNotFoundError(f'Path "{value}" not found')

    monkeypatch.setattr(transfers, "get_file_attributes", lookup)
    with pytest.raises(transfers.OnedataError) as cut:
        await transfers.transfers_of_file(SPACE, "/logs-gfmmpomgaaln/p3/result.bin")
    assert "could not be looked up" in str(cut.value)
    assert NAME not in str(cut.value)  # the path read under the space is not named


def _mocked_federation(httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch) -> None:
    """The provider of `test_the_tool_reads_the_recorded_call_under_the_space`, for any order."""
    from urllib.parse import quote

    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", f"https://{HOST}")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    httpx_mock.add_response(
        method="GET",
        url=f"{API}/spaces",
        json=[{"name": NAME, "spaceId": SPACE, "providers": []}],
        is_reusable=True,
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{API}/spaces/{SPACE}",
        json={"name": NAME, "spaceId": SPACE},
        is_reusable=True,
    )
    httpx_mock.add_response(
        method="POST",
        url=f"{API}/lookup-file-id/{quote(P3, safe='')}",
        json={"fileId": P3_ID},
        is_reusable=True,
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{API}/data/{P3_ID}",
        json={"fileId": P3_ID, "path": P3},
        is_reusable=True,
    )
    httpx_mock.add_response(
        method="GET",
        url=re.compile(rf"{re.escape(API)}/spaces/{SPACE}/transfers\?.*"),
        json={"transfers": [], "nextPageToken": None},
        is_reusable=True,
    )


@pytest.mark.asyncio
async def test_the_tool_reads_a_slashless_path_under_the_space(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Qwen3.6 P3 #5's second call, end to end: no lookup of the value as given (it has no
    reading), the space's record, the lookup under the space."""
    _mocked_federation(httpx_mock, monkeypatch)
    mcp = FastMCP(name="t")
    transfers_module.register_module(mcp)
    async with Client(mcp) as client:
        result = await client.call_tool(
            "list_space_transfers", {"space_id": NAME, "file": "logs-gfmmpomgaaln/p3/result.bin"}
        )
    answer = json.loads(result.content[0].text)
    assert answer["file"] == P3 and answer["read_as"] == transfers.FILE_READ_AS


@pytest.mark.asyncio
async def test_the_tool_says_both_readings_when_space_and_file_were_read_so(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    from urllib.parse import quote

    _mocked_federation(httpx_mock, monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url=f"{API}/lookup-file-id/{quote('/logs-gfmmpomgaaln/p3/result.bin', safe='')}",
        status_code=400,
        json={"error": {"id": "posix", "details": {"errno": "enoent"}}},
    )
    mcp = FastMCP(name="t")
    transfers_module.register_module(mcp)
    async with Client(mcp) as client:
        result = await client.call_tool(
            "list_space_transfers",
            {"space_id": f"/{NAME}/logs-gfmmpomgaaln", "file": "/logs-gfmmpomgaaln/p3/result.bin"},
        )
    reading = json.loads(result.content[0].text)["read_as"]
    assert reading.startswith(transfers.FILE_READ_AS)
    assert reading.endswith(f"was read as the space {NAME!r}, its path's first part.")
