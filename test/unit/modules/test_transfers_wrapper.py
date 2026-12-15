"""`schedule_file_replication` as a model sees it: through the MCP client, errors included.

The API-level error paths are in `test/unit/api/test_transfers.py`; these check that the text a
model receives tells it how to fix the call and holds no host, and what a success answers.
"""

from __future__ import annotations

import re

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api.transfers import (
    COMPLETED_NOTE,
    COMPLETED_NOTE_GENERIC,
    SCHEDULED_NOTE,
    with_completion_note,
)
from onedata_mcp.modules import transfers as transfers_module
from onedata_mcp.token_policy import WRITE_TOOL_NAMES
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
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


@pytest.fixture
def transfers_mcp(monkeypatch: pytest.MonkeyPatch) -> FastMCP:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", f"https://{HOST}")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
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
    assert tool.annotations.destructiveHint is True and not tool.annotations.readOnlyHint
    assert TOOL in WRITE_TOOL_NAMES
    props = tool.inputSchema["properties"]
    assert sorted(props) == ["file_id_or_path", "target_provider_id"]
    assert all(p["type"] == "string" for p in props.values())  # no list input to cap


@pytest.mark.asyncio
async def test_the_description_follows_the_surface_rules(transfers_mcp: FastMCP) -> None:
    """design/10, gate 2: it says what it returns and what "scheduled" does not mean, names no
    other tool (one may not be offered alongside it) and cites no document the model cannot
    read."""
    async with Client(transfers_mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == TOOL)
    fields = " ".join(p["description"] for p in tool.inputSchema["properties"].values())
    text = " ".join(f"{tool.description} {fields}".split())  # one line, as a model reads it

    assert '`{"transferId": "<id>"}`' in text  # what it returns
    assert "Scheduled does not mean copied" in text and "the data arrive later" in text
    # the done-signal: the blocks at the target, not the transfer's status
    assert "can read completed before the copied blocks show" in text
    assert "re-check the target provider's blocks of the file until they cover all of it" in text
    assert "not by the transfer's status" in text
    assert "nothing keeps the data at the target afterwards" in text  # a copy, not a rule
    assert "given by its provider id, not its name" in text
    others = (ALL_KNOWN | FLAG_GATED) - {TOOL}
    assert [name for name in others if name in text] == []
    assert not re.search(r"\.md\b|design/|https?://|§|\bM-\d", text)


@pytest.mark.asyncio
async def test_a_schedule_answers_the_transfer_id(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    _the_spaces_are_read_if_asked(httpx_mock)
    httpx_mock.add_response(method="POST", url=f"{BASE}/transfers", json={"transferId": "t1"})

    result, text = await _call(transfers_mcp, FILE_ID)

    assert result.is_error is False
    assert result.structured_content == {"transferId": "t1", "note": SCHEDULED_NOTE}


@pytest.mark.asyncio
async def test_the_schedule_answer_says_how_to_tell_the_copy_is_complete_and_names_no_tool(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """F2, M-33 and M-49 (design/12): models answered "done" from the transfer's status, stopped
    right after scheduling, or handed the waiting back to the user. The result says what to do
    next (re-check the target's blocks) and when the copy is complete (they cover all of the
    file), where the model reads it at the moment it acts. It does not say the copy has not
    happened, which can be false (the target may already hold every block). It names no tool,
    as the description does not: the one that reads the blocks may not be offered."""
    _the_spaces_are_read_if_asked(httpx_mock)
    httpx_mock.add_response(method="POST", url=f"{BASE}/transfers", json={"transferId": "t1"})

    result, text = await _call(transfers_mcp, FILE_ID)
    note = result.structured_content["note"]

    # neutral: the copy may or may not be complete by the time the reply is read
    assert note.startswith("Replication scheduled; the copy may not be complete yet.")
    assert "not yet copied" not in note
    # what to do next, and when to stop
    assert "re-check the target provider's blocks of the file until they cover all of it" in note
    # the transfer's status alone is not the signal
    assert "a transfer's 'completed' status alone does not show that" in note
    assert "note" in text and "Replication scheduled;" in text  # in the text a client shows too
    assert [name for name in (ALL_KNOWN | FLAG_GATED) if name in note] == []
    # consistent with the description: the same instruction, in the same words, and the same
    # reason that a transfer's status is not the signal
    async with Client(transfers_mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == TOOL)
    description = " ".join(tool.description.split())
    instruction = "re-check the target provider's blocks of the file until they cover all of it"
    assert instruction in description and instruction in note
    assert "can read completed before the copied blocks show" in description


@pytest.mark.asyncio
async def test_a_providers_name_is_refused_before_any_transfer_and_without_onedatas_text(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """M-46 (design/12): the tool checks the target against the space's providers. Onedata
    answers a name with a message that says the space is not supported by that "provider",
    the opposite of the hint, and a model believed it. The refusal is made before any transfer
    is requested, and the model reads none of Onedata's text."""
    _the_spaces_are_read_if_asked(httpx_mock)

    result, text = await _call(transfers_mcp, FILE_ID, "site-a")

    assert result.is_error is True
    assert f"Pass its id '{TARGET}', not its name: 'site-a' is the name of a provider" in text
    assert f"site-a (id '{TARGET}')" in text and text.endswith("No replication was scheduled.")
    assert "not supported by provider" not in text and "Onedata" not in text
    assert HOST not in text
    assert [r for r in httpx_mock.get_requests() if r.method == "POST"] == []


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
        (500, {"error": {"id": "internalServerError"}}, "status=500"),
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

TRANSFER_ID = "t0123456789abcdef"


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
        {"transferStatus": "replicating", "replicationStatus": "active"},
        {"transferStatus": "enqueued", "replicationStatus": "enqueued"},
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
        "replicating",
        "enqueued",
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
async def test_a_transfer_that_is_not_a_completed_replication_has_no_note(
    transfers_mcp: FastMCP, httpx_mock: HTTPXMock, fields: dict
) -> None:
    body = _transfer(**fields)

    answer = await _get_transfer(transfers_mcp, httpx_mock, body)

    assert answer == body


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
