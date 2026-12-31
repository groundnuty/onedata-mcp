"""`schedule_file_replication` as a model sees it: through the MCP client, errors included.

The API-level error paths are in `test/unit/api/test_transfers.py`, and what the tool reports of
the target after scheduling in `test/unit/api/test_transfer_report.py`; these check that the text
a model receives tells it how to fix the call and holds no host, and what a success answers.
"""

from __future__ import annotations

import asyncio
import json
import re

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import transfers as transfers_api
from onedata_mcp.api.transfers import (
    COMPLETED_NOTE,
    COMPLETED_NOTE_GENERIC,
    IN_PROGRESS_NOTE,
    IN_PROGRESS_NOTE_GENERIC,
    REPORT_WAIT_CAP_S,
    SCHEDULED_NOTE,
    with_completion_note,
)
from onedata_mcp.modules import transfers as transfers_module
from onedata_mcp.token_policy import WRITE_TOOL_NAMES
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from onedata_mcp.utils import OnedataApiError
from test.unit.object_ids import object_id

HOST = "provider.example"
BASE = f"https://{HOST}/api/v3/oneprovider"
TOOL = "schedule_file_replication"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
_PAYLOAD = f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode()
# a file id as Onedata's encoder writes it (`test/unit/object_ids.py`)
FILE_ID = object_id(_PAYLOAD)
TARGET = "pLocal0123456789abcdef"


def _the_spaces_are_read_if_asked(httpx_mock: HTTPXMock) -> None:
    """The error path of a file given as an id reads the token's spaces and the id's space."""
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces",
        json=[{"name": "k2val-x", "spaceId": SPACE_ID}],
        is_reusable=True,
        is_optional=True,
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{SPACE_ID}",
        json={"spaceId": SPACE_ID, "providers": [{"providerId": TARGET, "providerName": "site-a"}]},
        is_reusable=True,
        is_optional=True,
    )


OWNER = "pOwner0123456789abcdef"
SIZE = 134217728


def _dist(held: int) -> dict:
    """A distribution answer: the owner holds the whole file, the target `held` bytes."""

    def entry(n: int) -> dict:
        blocks = [[0, n]] if n else []
        return {
            "success": True,
            "logicalSize": SIZE,
            "distributionPerStorageBackend": {
                "st": {"success": True, "blocks": blocks, "physicalSize": n}
            },
        }

    return {"type": "REG", "distributionPerProvider": {OWNER: entry(SIZE), TARGET: entry(held)}}


def _the_target_reads(httpx_mock: HTTPXMock, *held: int) -> None:
    """The file's distribution after scheduling: one answer per read, the last one again."""
    for i, n in enumerate(held):
        httpx_mock.add_response(
            method="GET",
            url=f"{BASE}/data/{FILE_ID}/distribution",
            json=_dist(n),
            is_reusable=i == len(held) - 1,
        )


class _Clock:
    """A fake clock for the tool's wait: a sleep moves it on at once."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds
        await asyncio.sleep(0)


@pytest.fixture
def transfers_mcp(monkeypatch: pytest.MonkeyPatch) -> FastMCP:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", f"https://{HOST}")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.delenv(transfers_api.REPORT_WAIT_ENV, raising=False)
    clock = _Clock()  # the tool's wait after a schedule runs on it, never in real time
    monkeypatch.setattr(transfers_api, "_monotonic", clock)
    monkeypatch.setattr(transfers_api, "_sleep", clock.sleep)
    mcp = FastMCP(name="onedata-mcp-test")
    transfers_module.register_module(mcp)
    return mcp


async def _call(mcp: FastMCP, file_arg: str, target: str = TARGET):
    async with Client(mcp) as client:
        result = await client.call_tool(
            TOOL, {"file_id_or_path": file_arg, "target_provider_id": target}, raise_on_error=False
        )
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return result, text


@pytest.mark.asyncio
async def test_it_is_a_write_tool_annotated_as_such_with_no_list_input(
    transfers_mcp: FastMCP,
) -> None:
    async with Client(transfers_mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == TOOL)
    assert tool.annotations is not None
    # it only adds a copy, once more with every call (M-162)
    assert tool.annotations.destructiveHint is False and not tool.annotations.idempotentHint
    assert not tool.annotations.readOnlyHint
    assert TOOL in WRITE_TOOL_NAMES
    props = tool.inputSchema["properties"]
    assert sorted(props) == ["file_id_or_path", "target_provider_id"]
    assert all(p["type"] == "string" for p in props.values())  # no list input to cap


@pytest.mark.asyncio
async def test_the_description_follows_the_surface_rules(transfers_mcp: FastMCP) -> None:
    """design/10, gate 2: it says what it returns and how long it may take, names no other tool
    (one may not be offered alongside it) and cites no document the model cannot read. Since
    M-63 the tool reads the target's blocks itself after scheduling: the description says so,
    and no longer says that no data has moved (which the result now reports)."""
    async with Client(transfers_mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == TOOL)
    fields = " ".join(p["description"] for p in tool.inputSchema["properties"].values())
    text = " ".join(f"{tool.description} {fields}".split())  # one line, as a model reads it

    # what it does after scheduling, and its bound, which is the report's own cap
    assert "After scheduling, it reads the target provider's blocks of the file" in text
    bound = f"returns as soon as they do, or after at most about {REPORT_WAIT_CAP_S:.0f} s, with"
    assert f"{bound} what the target holds" in text
    # what it returns
    for field in (
        "transferId",
        "target_holds_whole_file",
        "bytes_at_target",
        "file_size",
        "checked_after_s",
    ):
        assert f"`{field}`" in text
    assert "true when the target's blocks cover the whole file" in text
    assert "null when that could not be read" in text
    assert "false when they do not cover it yet: the copy may still be in progress" in text
    assert "continues" not in text
    # what to do when it is not whole yet, and the done-signal: the blocks, not the status
    assert "re-check the target provider's blocks of the file until they cover all of it" in text
    assert "can read completed before the copied blocks show" in text
    assert "not by the transfer's status" in text
    assert "no data has moved yet" not in text
    assert "nothing keeps the data at the target afterwards" in text  # a copy, not a rule
    assert (
        "given by its name or its provider id; otherwise the call fails and nothing is copied"
        in (text)
    )
    others = (ALL_KNOWN | FLAG_GATED) - {TOOL}
    assert [name for name in others if name in text] == []
    assert not re.search(r"\.md\b|design/|https?://|§|\bM-\d", text)


@pytest.mark.asyncio
async def test_a_schedule_answers_the_transfer_id_and_what_the_target_holds(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    _the_spaces_are_read_if_asked(httpx_mock)
    httpx_mock.add_response(method="POST", url=f"{BASE}/transfers", json={"transferId": "t1"})
    _the_target_reads(httpx_mock, SIZE)

    result, text = await _call(transfers_mcp, FILE_ID)

    assert result.is_error is False
    assert result.structured_content == {
        "file": FILE_ID,
        "transferId": "t1",
        "target_holds_whole_file": True,
        "bytes_at_target": SIZE,
        "file_size": SIZE,
        "checked_after_s": 0.0,
        "note": (
            "The copy at the target is complete: the target provider's blocks of the file, read "
            f"0.0 s after scheduling, cover all of it ({SIZE} of {SIZE} bytes)."
        ),
    }
    assert "target_holds_whole_file" in text and "The copy at the target is complete" in text
    assert SCHEDULED_NOTE not in text


@pytest.mark.asyncio
async def test_the_answer_says_what_the_target_holds_and_names_no_tool(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """F2, M-33, M-49 and M-63 (design/12): models answered "done" from the transfer's status,
    stopped right after scheduling, or relayed to the user the instruction to re-check the
    target's blocks. The tool now reads them itself, until they cover the file or the wait ends,
    and the answer says what they hold. Not whole by then: the bytes held, that the copy may
    still be in progress, and the description's own instruction. It names no tool."""
    _the_spaces_are_read_if_asked(httpx_mock)
    httpx_mock.add_response(method="POST", url=f"{BASE}/transfers", json={"transferId": "t1"})
    _the_target_reads(httpx_mock, 0, 34414802)

    result, text = await _call(transfers_mcp, FILE_ID)
    answer = result.structured_content
    note = answer["note"]

    assert answer["target_holds_whole_file"] is False
    assert (answer["bytes_at_target"], answer["file_size"]) == (34414802, SIZE)
    assert answer["checked_after_s"] == REPORT_WAIT_CAP_S - 1  # the last read before the end
    assert note.startswith("The copy at the target is not complete yet:")
    assert f"cover 34414802 of {SIZE} bytes. The copy may still be in progress;" in note
    assert note.endswith("A transfer's 'completed' status alone does not show that.")
    assert [name for name in (ALL_KNOWN | FLAG_GATED) if name in note] == []
    # consistent with the description: the same blocks, the same words for "all of it"
    async with Client(transfers_mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == TOOL)
    description = " ".join(tool.description.split())
    assert "re-check the target provider's blocks of the file until they cover all of it" in (
        description
    )
    assert "the target provider's blocks of the file will show when they cover all of it" in note
    # one read at once, then one a second for the whole wait, of this file only
    reads = [r for r in httpx_mock.get_requests() if r.method == "GET" and "/data/" in r.url.path]
    assert len(reads) == REPORT_WAIT_CAP_S
    assert {r.url.path for r in reads} == {f"/api/v3/oneprovider/data/{FILE_ID}/distribution"}


@pytest.mark.asyncio
async def test_a_providers_name_is_taken_and_the_answer_says_which_id_it_is(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """Batch 14 (M-114, design/42): the target by its name, as the user gives it. The transfer and
    the read of the target's blocks are for the id, and the answer ends with it."""
    _the_spaces_are_read_if_asked(httpx_mock)
    httpx_mock.add_response(method="POST", url=f"{BASE}/transfers", json={"transferId": "t1"})
    _the_target_reads(httpx_mock, SIZE)

    by_name, _ = await _call(transfers_mcp, FILE_ID, "site-a")

    answer = by_name.structured_content
    assert (answer["transferId"], answer["target_holds_whole_file"]) == ("t1", True)
    assert list(answer)[-1] == "read_as"
    assert answer["read_as"] == (
        f"target_provider_id 'site-a' was read as the provider with the id '{TARGET}', whose name "
        "it is."
    )
    (sent,) = [r for r in httpx_mock.get_requests() if r.method == "POST"]
    assert json.loads(sent.content)["replicatingProviderId"] == TARGET


@pytest.mark.asyncio
async def test_the_published_words_for_the_target(transfers_mcp: FastMCP) -> None:
    """The texts probed on 2026-12-24 (design/42): with them Gemma and Qwen3.6 called the tool at
    once with the name the user gave, 10 of 10, and none did before."""
    async with Client(transfers_mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == TOOL)
    assert tool.inputSchema["properties"]["target_provider_id"]["description"] == (
        "The provider (site) to copy the file TO: its name, such as the user gave it, or its "
        "provider id"
    )
    assert tool.description.endswith(
        "The target must be a provider that supports the file's space, given by\nits name or its "
        "provider id; otherwise the call fails and nothing is copied."
    )
    assert tool.inputSchema["required"] == ["file_id_or_path", "target_provider_id"]


@pytest.mark.asyncio
async def test_a_value_that_is_neither_a_name_nor_an_id_is_refused_before_any_transfer(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    _the_spaces_are_read_if_asked(httpx_mock)

    result, text = await _call(transfers_mcp, FILE_ID, "site-z")

    assert result.is_error is True
    assert "Cannot replicate to 'site-z': no provider with that id supports" in text
    assert f"site-a (id '{TARGET}')" in text and "Pass its id" not in text
    assert [r for r in httpx_mock.get_requests() if r.method == "POST"] == []
    assert not any("/data/" in r.url.path for r in httpx_mock.get_requests())  # nothing read


@pytest.mark.asyncio
async def test_an_id_that_cannot_be_one_is_refused_before_any_request(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """The id guard runs before the transfer is scheduled, so before any read of the target."""
    result, text = await _call(transfers_mcp, FILE_ID[:-6])

    assert result.is_error is True
    # six digits short, its header whole: the refusal states the length (M-69)
    assert "characters, while its header gives" in text
    assert "so this value is not an exact copy of a valid Onedata file id." in text
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_a_relative_path_is_refused_without_a_request(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    result, text = await _call(transfers_mcp, "k2val-x/logs/log_20200105.dat")

    assert result.is_error is True
    assert "Paths must start with '/'" in text and "/<space_name>/<path_to_file>" in text
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "body", "needle"),
    [
        (
            404,
            {"error": {"id": "notFound", "description": "not found"}},
            "did not say which argument it means",
        ),
        (
            400,
            {"error": {"id": "badValueIdentifier", "details": {"key": "fileId"}}},
            "No file is known",
        ),
        (
            403,
            {"error": {"id": "forbidden", "description": "no"}},
            "Not allowed to schedule a replication of",
        ),
        (
            400,
            {"error": {"id": "spaceNotSupportedBy"}},
            "If it is not the id of the file you mean",
        ),
    ],
)
async def test_an_error_reaches_the_model_with_its_hint_and_no_host(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, status: int, body: dict, needle: str
) -> None:
    _the_spaces_are_read_if_asked(httpx_mock)
    httpx_mock.add_response(method="POST", url=f"{BASE}/transfers", status_code=status, json=body)

    result, text = await _call(transfers_mcp, FILE_ID)

    assert result.is_error is True
    assert needle in text
    assert HOST not in text


# ---------------------------------------------------------------------------
# get_transfer: a completed replication says how to tell the data have arrived (issue #17)
# ---------------------------------------------------------------------------

# The shape op-worker 25.0 gives a transfer (`datastore_key:new()`): hex, `ch`, four hex.
TRANSFER_ID = "2727a9fe5f5df6b43a8033386d2990e8ch5df6"


def _transfer(**fields: object) -> dict:
    """A transfer as 25.0's swagger shows it (definitions/transfer/transfer_status.yaml)."""
    return {
        "type": "replication",
        "fileId": FILE_ID,
        "filePath": "/k2val-x/logs/log_20200116.dat",
        "replicatingProviderId": TARGET,
        "evictingProviderId": None,
        "bytesReplicated": 262144,
        **fields,
    }


async def _get_transfer(mcp: FastMCP, httpx_mock: HTTPXMock, body: dict) -> dict:
    httpx_mock.add_response(method="GET", url=f"{BASE}/transfers/{TRANSFER_ID}", json=body)
    async with Client(mcp) as client:
        result = await client.call_tool("get_transfer", {"transfer_id": TRANSFER_ID})
    return result.data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "fields",
    [
        {"transferStatus": "completed", "replicationStatus": "completed"},
        {"transferStatus": "completed"},
        {"transferStatus": "completed", "replicationStatus": "completed", "type": "migration"},
        {"transferState": "completed"},  # the name this module's older records use
    ],
    ids=["both", "transferStatus", "a completed migration", "transferState"],
)
async def test_a_completed_transfer_carries_the_note(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, fields: dict
) -> None:
    body = _transfer(**fields)

    answer = await _get_transfer(transfers_mcp, httpx_mock, body)

    assert answer["note"] == COMPLETED_NOTE
    assert {k: v for k, v in answer.items() if k != "note"} == body  # the rest as Onedata said


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "fields",
    [
        {"transferStatus": "failed", "replicationStatus": "failed"},
        {"transferStatus": "cancelled"},
        # an eviction copies nothing to a destination: no note claiming a copy to check
        {"type": "eviction", "transferStatus": "completed", "replicationStatus": "skipped"},
        {"transferStatus": "completed", "replicationStatus": "skipped"},
        {},  # no status at all
        # a migration whose replication phase is done but which has not completed overall
        # (review of 2026-12-15, finding 3): only the overall status says the transfer is done
        {"type": "migration", "transferStatus": "evicting", "replicationStatus": "completed"},
        {"type": "migration", "transferStatus": "failed", "replicationStatus": "completed"},
        {"type": "migration", "transferStatus": "cancelled", "replicationStatus": "completed"},
        {"type": "migration", "transferStatus": "aborting", "replicationStatus": "completed"},
        {"replicationStatus": "completed"},  # the phase alone, no overall status
    ],
    ids=[
        "failed",
        "cancelled",
        "eviction",
        "skipped",
        "none",
        "migration evicting",
        "migration failed",
        "migration cancelled",
        "migration aborting",
        "phase only",
    ],
)
async def test_a_transfer_that_is_neither_completed_nor_copying_has_no_note(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, fields: dict
) -> None:
    body = _transfer(**fields)

    answer = await _get_transfer(transfers_mcp, httpx_mock, body)

    assert answer == body


# A replication still running (the polish round): the one claim off a transfer's status in
# `smoke-deferred-1` was made off a `replicating` record, where no note was shown (design/16).


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("fields", "status"),
    [
        ({"transferStatus": "scheduled", "replicationStatus": "scheduled"}, "scheduled"),
        ({"transferStatus": "enqueued", "replicationStatus": "enqueued"}, "enqueued"),
        ({"transferStatus": "replicating", "replicationStatus": "active"}, "replicating"),
        ({"transferStatus": "replicating", "type": "migration"}, "replicating"),
        ({"transferState": "replicating"}, "replicating"),  # the older records' name
    ],
    ids=["scheduled", "enqueued", "replicating", "a migration copying", "transferState"],
)
async def test_a_replication_still_running_says_its_copy_is_in_progress(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, fields: dict, status: str
) -> None:
    body = _transfer(**fields)

    answer = await _get_transfer(transfers_mcp, httpx_mock, body)

    assert answer["note"] == IN_PROGRESS_NOTE.format(status=status)
    assert {k: v for k, v in answer.items() if k != "note"} == body  # the rest as Onedata said
    note = answer["note"]
    assert note.startswith(f"This transfer reads {status}, not completed:")
    assert (
        "the copy to the destination provider (replicatingProviderId) has not completed yet" in note
    )
    assert "blocks of the file show when the copy is complete: they then cover all of it" in note


# The external review of the polish round (finding 1): the note fired on the overall status alone,
# so a migration whose copy had completed while its eviction was still queued (transferStatus
# scheduled or enqueued, replicationStatus completed) was told its copy had not completed. The
# note now needs the replication phase too: absent, or one of the swagger's values before its end
# (scheduled, enqueued, active).


@pytest.mark.asyncio
@pytest.mark.parametrize("overall", ["scheduled", "enqueued", "replicating"])
@pytest.mark.parametrize("phase", ["completed", "failed", "cancelled", "aborting"])
async def test_no_running_note_when_the_copy_phase_has_ended(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, overall: str, phase: str
) -> None:
    body = _transfer(type="migration", transferStatus=overall, replicationStatus=phase)

    answer = await _get_transfer(transfers_mcp, httpx_mock, body)

    assert answer == body  # no note that would contradict the phase's own status


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", ["scheduled", "enqueued", "active", None])
async def test_the_running_note_needs_the_copy_phase_before_its_end_or_unsaid(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, phase: str | None
) -> None:
    body = _transfer(type="migration", transferStatus="enqueued")
    if phase is not None:
        body["replicationStatus"] = phase

    answer = await _get_transfer(transfers_mcp, httpx_mock, body)

    assert answer["note"] == IN_PROGRESS_NOTE.format(status="enqueued")


def test_the_running_note_claims_only_that_the_copy_has_not_completed() -> None:
    """Review, finding 1: "is still in progress" over-claimed for a copy not started yet
    (scheduled, enqueued), and "when it is complete" could be read as the whole migration."""
    for template in (IN_PROGRESS_NOTE, IN_PROGRESS_NOTE_GENERIC):
        note = template.format(status="scheduled")
        assert "has not completed yet" in note and "in progress" not in note
        assert "show when the copy is complete" in note


@pytest.mark.asyncio
async def test_the_running_note_claims_nothing_of_the_data_and_names_no_tool(
    transfers_mcp: FastMCP,
) -> None:
    async with Client(transfers_mcp) as client:
        tools = [t.name for t in await client.list_tools()]
    for template in (IN_PROGRESS_NOTE, IN_PROGRESS_NOTE_GENERIC):
        note = template.format(status="replicating")
        assert not any(name in note for name in tools)
        # what the status reads and what shows completion; never that the data are not there
        assert "not at the destination" not in note and "no data" not in note
        assert "re-check" not in note  # a fact, not an instruction to relay (M-63)
    # the completed note's words for the provider and its blocks
    assert "destination provider (replicatingProviderId)" in IN_PROGRESS_NOTE
    assert "(for a directory, those of each file in it)" in COMPLETED_NOTE
    assert "(for a directory, those of each file in it)" in IN_PROGRESS_NOTE


@pytest.mark.asyncio
@pytest.mark.parametrize("missing", ["absent", None, ""])
async def test_a_running_note_without_a_destination_id_names_no_field(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, missing: str | None
) -> None:
    body = _transfer(transferStatus="replicating")
    if missing == "absent":
        del body["replicatingProviderId"]
    else:
        body["replicatingProviderId"] = missing

    answer = await _get_transfer(transfers_mcp, httpx_mock, body)

    assert answer["note"] == IN_PROGRESS_NOTE_GENERIC.format(status="replicating")
    assert "replicatingProviderId" not in answer["note"]
    assert "the destination provider has not completed yet" in answer["note"]


@pytest.mark.asyncio
@pytest.mark.parametrize("missing", ["absent", None, ""])
async def test_without_a_destination_id_the_note_names_no_field(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, missing: str | None
) -> None:
    """The note points at `replicatingProviderId` only when the answer carries one."""
    body = _transfer(transferStatus="completed")
    if missing == "absent":
        del body["replicatingProviderId"]
    else:
        body["replicatingProviderId"] = missing

    answer = await _get_transfer(transfers_mcp, httpx_mock, body)

    assert answer["note"] == COMPLETED_NOTE_GENERIC
    assert "replicatingProviderId" not in answer["note"]
    assert "the destination provider" in answer["note"]


@pytest.mark.asyncio
async def test_the_completed_note_mirrors_the_replication_note_and_the_description(
    transfers_mcp: FastMCP,
) -> None:
    async with Client(transfers_mcp) as client:
        tools = await client.list_tools()
    description = next(t for t in tools if t.name == "get_transfer").description or ""

    # The replication tool's note: the status alone does not show the copy; re-check the blocks.
    assert "a transfer's 'completed' status alone does not show" in SCHEDULED_NOTE
    assert "a transfer's 'completed' status alone does not show" in COMPLETED_NOTE
    assert "blocks of the file until they cover all of it" in SCHEDULED_NOTE
    assert "blocks of the file until they cover all of it" in COMPLETED_NOTE
    # get_transfer's own words for the provider the data go to.
    assert "destination provider id (`replicatingProviderId`)" in description
    assert "destination provider (replicatingProviderId)" in COMPLETED_NOTE
    assert not any(t.name in COMPLETED_NOTE for t in tools)
    # it says what the status reads and what that does not show, not that the data are not
    # there yet
    assert COMPLETED_NOTE.startswith("This transfer reads completed, but")
    assert "finished" not in COMPLETED_NOTE and "not yet" not in COMPLETED_NOTE


def test_the_note_is_added_without_changing_the_answer_it_was_given() -> None:
    body = _transfer(transferStatus="completed")

    noted = with_completion_note(body)

    assert "note" not in body and noted["note"] == COMPLETED_NOTE
    assert with_completion_note(["not", "a", "dict"]) == ["not", "a", "dict"]


# --- list_space_transfers: an empty default listing says what it listed (M-64) -------------------
#
# ST4's fixture transfers have ended; Qwen3-Coder listed with the default state, `ongoing`, got
# `{"transfers": [], "nextPageToken": null}` and reported the brief's transfer missing (design/16,
# `smoke-stable-1` and `smoke-deferred-1`).

LISTED_SPACE = "0123456789abcdef0123456789abcdefch1a2b"  # a synthetic id: no name lookup


def _listing_url(query: str) -> str:
    return f"{BASE}/spaces/{LISTED_SPACE}/transfers?{query}"


async def _list(mcp: FastMCP, **arguments: object) -> dict:
    async with Client(mcp) as client:
        result = await client.call_tool(
            "list_space_transfers", {"space_id": LISTED_SPACE, **arguments}
        )
    return result.data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "query"),
    [({}, "state=ongoing&limit=100"), ({"state": "ongoing"}, "state=ongoing&limit=100")],
    ids=["the default state", "ongoing asked for"],
)
async def test_an_empty_ongoing_listing_says_how_ended_transfers_are_listed(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, arguments: dict, query: str
) -> None:
    body = {"transfers": [], "nextPageToken": None}
    httpx_mock.add_response(method="GET", url=_listing_url(query), json=body)

    answer = await _list(transfers_mcp, **arguments)

    assert answer == {**body, "note": transfers_api.EMPTY_ONGOING_NOTE}
    note = answer["note"]
    assert note.startswith("No transfer in this space is ongoing now.")
    # the tool's own parameter and values, in the form a call passes them
    assert 'state="ended"' in note and 'state="waiting"' in note
    # it names no tool, and does not say there are no transfers at all
    async with Client(transfers_mcp) as client:
        tools = [t.name for t in await client.list_tools()]
    assert not any(name in note for name in tools)
    assert "no transfers" not in note.lower()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "query", "body"),
    [
        ({}, "state=ongoing&limit=100", {"transfers": ["t1"], "nextPageToken": None}),
        ({"state": "ended"}, "state=ended&limit=100", {"transfers": [], "nextPageToken": None}),
        ({"state": "waiting"}, "state=waiting&limit=100", {"transfers": [], "nextPageToken": None}),
        (
            {"page_token": "757136151113c2f"},
            "state=ongoing&limit=100&page_token=757136151113c2f",
            {"transfers": [], "nextPageToken": None},
        ),
        ({}, "state=ongoing&limit=100", {"transfers": [], "nextPageToken": "8471726779817b3a"}),
    ],
    ids=["ids listed", "ended", "waiting", "a later page", "a page token to follow"],
)
async def test_any_other_listing_is_returned_as_onedata_gave_it(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, arguments: dict, query: str, body: dict
) -> None:
    httpx_mock.add_response(method="GET", url=_listing_url(query), json=body)

    assert await _list(transfers_mcp, **arguments) == body


def test_the_listing_note_is_added_without_changing_the_answer_it_was_given() -> None:
    body = {"transfers": [], "nextPageToken": None}

    noted = transfers_api.with_empty_listing_note(body, state="ongoing", page_token=None)

    assert "note" not in body and noted["note"] == transfers_api.EMPTY_ONGOING_NOTE
    assert transfers_api.with_empty_listing_note(
        ["not", "a", "dict"], state="ongoing", page_token=None
    ) == ["not", "a", "dict"]


# ---------------------------------------------------------------------------
# get_transfer: a mis-copied transfer id (M-68)
# ---------------------------------------------------------------------------
#
# Qwen3-Coder (`smoke-polish-1` ST4i #1) passed the brief's transfer id with two characters added
# and got Onedata's bare `404 notFound`; it answered that the id might be wrong and gave up. A
# transfer's id is what cluster-worker's `datastore_key:new()` makes (op-worker 25.0 creates the
# transfer's document with no key): hex of `datastore_doc_key_length` bytes, `ch` and a 2-byte
# label in hex; a key from before 19.02.1 has no label. A value no such key can be is refused
# before any request; a well-formed one that names nothing gets a hint after the 404.

COPY_AGAIN = "Copy it exactly as it was given to you or as an earlier answer showed it."


async def _transfer_error(mcp: FastMCP, transfer_id: str) -> str:
    async with Client(mcp) as client:
        result = await client.call_tool(
            "get_transfer", {"transfer_id": transfer_id}, raise_on_error=False
        )
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    assert result.is_error, text
    return text.removeprefix("Error calling tool 'get_transfer': ")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "value",
    [
        TRANSFER_ID + "56",  # smoke-polish-1 ST4i #1: two characters added after the label
        TRANSFER_ID[:-1],  # a label digit dropped
        TRANSFER_ID.replace("ch", "c h"),  # a space inside
        f"`{TRANSFER_ID}`",
        f" {TRANSFER_ID}",
        TRANSFER_ID[:5] + "g" + TRANSFER_ID[6:],  # a letter that is not hex
    ],
    ids=["two added", "label digit dropped", "a space", "backticks", "leading space", "non-hex"],
)
async def test_a_value_no_transfer_id_can_be_is_refused_before_any_request(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    text = await _transfer_error(transfers_mcp, value)

    assert text.startswith(f"{value!r} is not a valid Onedata transfer id: a character may be")
    assert text.endswith(COPY_AGAIN)
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "value",
    [
        TRANSFER_ID,
        TRANSFER_ID.upper().replace("CH", "ch"),  # the encoder's case is not in the source
        "2727a9fe5f5df6b43a8033386d2990e8",  # a key from before 19.02.1: no label
        "ab" * 32 + "ch5df6",  # a longer datastore_doc_key_length
    ],
    ids=["as 25.0 makes it", "upper-case hex", "no label", "a longer key"],
)
async def test_every_shape_a_transfer_id_can_have_is_sent_as_before(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/transfers/{value}", json=_transfer())

    async with Client(transfers_mcp) as client:
        result = await client.call_tool("get_transfer", {"transfer_id": value})

    assert result.data["fileId"] == FILE_ID


NOT_FOUND_BODY = {
    "error": {"id": "notFound", "description": "The requested resource could not be found."}
}


@pytest.mark.asyncio
async def test_a_well_formed_id_that_names_no_transfer_says_it_may_be_mis_copied(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    other = TRANSFER_ID[:10] + ("0" if TRANSFER_ID[10] != "0" else "1") + TRANSFER_ID[11:]
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/transfers/{other}", status_code=404, json=NOT_FOUND_BODY
    )

    text = await _transfer_error(transfers_mcp, other)

    assert text.startswith(
        f"This provider reports no transfer with id {other!r}; the id may be mis-copied. "
        f"{COPY_AGAIN} ["
    )
    assert "The requested resource could not be found." in text  # Onedata's own message, after
    assert HOST not in text


@pytest.mark.asyncio
async def test_another_error_of_get_transfer_passes_on_as_before(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    body = {"error": {"id": "forbidden", "description": "You are not authorized."}}
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/transfers/{TRANSFER_ID}", status_code=403, json=body
    )

    text = await _transfer_error(transfers_mcp, TRANSFER_ID)

    assert "mis-copied" not in text
    assert "You are not authorized." in text


@pytest.mark.asyncio
async def test_the_api_without_the_mcp_tool_checks_no_shape(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """The benchmark and the fixtures pass ids that came from Onedata, or a fake's."""
    httpx_mock.add_response(method="GET", url=f"{BASE}/transfers/t000001", json=_transfer())

    assert (await transfers_api.get_transfer("t000001"))["fileId"] == FILE_ID


# The values the shape check left to `id_segment`, whose words invite a path ("an id has none, and
# a path must start with '/'"): get_transfer takes no path (the external review of 2026-12-16,
# finding 3). Each is refused with a transfer-only message and the copy-again sentence.


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["/Alpha/a.dat", "Alpha/a.dat", TRANSFER_ID + "/", "/"])
async def test_a_path_given_as_a_transfer_id_is_refused_without_inviting_a_path(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    text = await _transfer_error(transfers_mcp, value)

    assert text.startswith(f"{value!r} is not a valid Onedata transfer id: it contains '/'")
    assert "this tool takes a transfer's id, not a path" in text
    assert text.endswith(COPY_AGAIN)
    assert "must start with '/'" not in text
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["", "   "], ids=["empty", "blank"])
async def test_a_blank_transfer_id_is_refused_with_the_copy_again_sentence(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    text = await _transfer_error(transfers_mcp, value)

    assert text == f"No transfer id was given. {COPY_AGAIN}"
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [".", "..", " . "])
async def test_a_dot_given_as_a_transfer_id_is_refused_as_no_transfer_id(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    text = await _transfer_error(transfers_mcp, value)

    assert text.startswith(f"{value!r} is not a valid Onedata transfer id")
    assert text.endswith(COPY_AGAIN)
    assert "path" not in text
    assert httpx_mock.get_requests() == []


# The hint after a not-found is for a structured `404 notFound` to the MCP tool only (M-68). A
# bare 404 (a proxy's, with no Onedata body), a 5xx naming `notFound` (a failing provider), and the
# API's other callers pass on as before (the external review of 2026-12-16, finding 4).


@pytest.mark.asyncio
async def test_a_bare_404_of_get_transfer_is_not_called_a_mis_copy(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/transfers/{TRANSFER_ID}", status_code=404, text="Not Found"
    )

    text = await _transfer_error(transfers_mcp, TRANSFER_ID)

    assert "mis-copied" not in text and "reports no transfer" not in text
    assert "404" in text


@pytest.mark.asyncio
async def test_a_5xx_naming_not_found_of_get_transfer_is_not_called_a_mis_copy(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/transfers/{TRANSFER_ID}", status_code=500, json=NOT_FOUND_BODY
    )

    text = await _transfer_error(transfers_mcp, TRANSFER_ID)

    assert "mis-copied" not in text and "reports no transfer" not in text
    assert "The requested resource could not be found." in text


@pytest.mark.asyncio
async def test_the_api_without_the_mcp_tool_passes_a_404_on_as_onedata_gave_it(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/transfers/{TRANSFER_ID}", status_code=404, json=NOT_FOUND_BODY
    )

    with pytest.raises(OnedataApiError) as caught:
        await transfers_api.get_transfer(TRANSFER_ID)  # copied_id false: the benchmark's call

    assert "mis-copied" not in str(caught.value)
    assert "The requested resource could not be found." in str(caught.value)


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["", ".", "..", " . ", "/", "a/b"])
async def test_the_api_without_the_mcp_tool_keeps_the_segment_guard(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    with pytest.raises(ValueError, match="transfer id"):
        await transfers_api.get_transfer(value)

    assert httpx_mock.get_requests() == []


# --- list_space_transfers' file filter (M-77): the server reads the transfers -------------------


@pytest.mark.asyncio
async def test_a_file_lists_only_its_transfers_through_the_server(
    transfers_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple] = []

    async def of_file(space_id: str, file: str, *, limit: int, page_token: str | None) -> dict:
        seen.append((space_id, file, limit, page_token))
        return {"file": file, "count": 1, "transfers": ["t1"], "detail": {"t1": {}}, "note": "n"}

    monkeypatch.setattr(transfers_module, "transfers_of_file", of_file)

    answer = await _list(transfers_mcp, file="/space/dir/f.dat", limit=7, page_token="ended:x")

    assert answer["transfers"] == ["t1"] and answer["count"] == 1
    assert seen == [(LISTED_SPACE, "/space/dir/f.dat", 7, "ended:x")]


@pytest.mark.asyncio
async def test_the_file_filter_is_an_optional_string_and_the_state_keeps_its_default(
    transfers_mcp: FastMCP,
) -> None:
    async with Client(transfers_mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == "list_space_transfers")
    properties = tool.inputSchema["properties"]

    assert "file" not in tool.inputSchema.get("required", [])
    assert {"type": "string"} in properties["file"]["anyOf"]
    assert properties["state"]["default"] == "ongoing"
    assert "With `file`" in (tool.description or "")
