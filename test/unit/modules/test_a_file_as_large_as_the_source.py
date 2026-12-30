"""copy_file on a dst_path where a file as large as the source is (M-175, M-228, design/67).

A copy whose answer was lost is one such file, and the refusal says so. Any other is none: told "if
an earlier call of yours …, tell the user that the copy is there", models took another file for the
copy. So where no call of the session can have made the file, the refusal says that, as
create_file's and move_file's do (M-177, M-185), and what the source has beside its content.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP

from onedata_mcp import tool_call
from onedata_mcp.api import files, trash
from onedata_mcp.session_memory import KEPT_S
from test.unit import test_lost_writes as lost
from test.unit.api.said_support import app_at
from test.unit.test_lost_writes import FILE, LOST, MADE, NEW, Fed

fed = lost.fed


@pytest.fixture(scope="module")
def app() -> FastMCP:
    """These refusals are those of a server with a trash; without one copy_file is as published."""
    return app_at(trash.TRASH_ONLY)


DST = "/sp/d/other.txt"
STANDS = f"'{DST}' already exists as a regular file of 5 bytes, "
THEIRS = f"{STANDS}so nothing was done, and that file is as it was. No call of yours made it."
AS_MANY = (
    f"{STANDS}as many as '{FILE}' has, so nothing was copied now, and that file is as it was. "
)
PERHAPS_YOURS = (
    f"{AS_MANY}If an earlier copy_file call of yours for these paths failed or got no answer, it "
    "made this file: tell the user that the copy is there. If not, tell the user that a file was "
    "there already."
)
METADATA = "custom metadata (get_file_metadata reads it)"
RULE = "a placement rule of its own (get_file_qos_summary reads it)"


@pytest_asyncio.fixture
async def client(fed: Fed, app: FastMCP) -> AsyncIterator[Client]:
    async with Client(app) as client:
        yield client


@pytest.fixture(autouse=True)
def every_tool_is_offered(monkeypatch: pytest.MonkeyPatch) -> None:
    async def offers(tool: str) -> bool:
        return True

    monkeypatch.setattr(tool_call, "offers", offers)


async def copy(client: Client, src: str = FILE, dst: str = DST) -> tuple[bool, str]:
    return await lost._call(client, "copy_file", {"src_path": src, "dst_path": dst})


def theirs(fed: Fed) -> str:
    """Somebody's file at DST, as large as FILE, with nothing set on it."""
    fed.nodes[fed.file].meta = None
    return fed.add_file(DST.rsplit("/", 1)[1], b"HELLO")


def rule_on(fed: Fed, file: str) -> None:
    fed.rules[f"q-{file}"] = {"fileId": file, "status": "fulfilled"}


@pytest.mark.asyncio
async def test_somebody_elses_file_is_no_copy(client: Client, fed: Fed) -> None:
    theirs(fed)
    assert await copy(client) == (True, THEIRS)
    assert await copy(client) == (True, THEIRS)  # the refused call made nothing
    assert fed.by_path(DST).data == b"HELLO" and fed.by_path(FILE).data == b"hello"
    assert fed.sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize("metadata", [True, False])
@pytest.mark.parametrize("rule", [True, False])
async def test_what_the_source_has_beside_its_content_is_said(
    client: Client, fed: Fed, metadata: bool, rule: bool
) -> None:
    theirs(fed)
    if metadata:
        fed.nodes[fed.file].meta = {"sample": "a"}
    if rule:
        rule_on(fed, fed.file)
    has = " and ".join(what for what, set_ in ((METADATA, metadata), (RULE, rule)) if set_)
    said = f" '{FILE}' has {has}, not yet on that file." if has else ""
    assert await copy(client) == (True, THEIRS + said)


@pytest.mark.asyncio
async def test_what_the_other_file_has_too_is_not_said(client: Client, fed: Fed) -> None:
    """Nor a rule of a directory above both: it holds for both."""
    file = theirs(fed)
    fed.nodes[fed.file].meta, fed.nodes[file].meta = {"sample": "a"}, {"sample": "b"}
    rule_on(fed, fed.file)
    rule_on(fed, file)
    assert await copy(client) == (True, THEIRS)
    fed.rules.clear()
    rule_on(fed, fed.by_path("/sp/d").fid)
    assert await copy(client) == (True, THEIRS)


@pytest.mark.asyncio
async def test_a_tool_that_is_not_offered_is_not_named(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def offers(tool: str) -> bool:
        return tool == "get_file_metadata"

    monkeypatch.setattr(tool_call, "offers", offers)
    theirs(fed)
    fed.nodes[fed.file].meta = {"sample": "a"}
    rule_on(fed, fed.file)
    _, text = await copy(client)
    has = f"{METADATA} and a placement rule of its own"
    assert text == f"{THEIRS} '{FILE}' has {has}, not yet on that file."


@pytest.mark.asyncio
async def test_a_rule_that_cannot_be_read_is_not_spoken_of(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    theirs(fed)
    fed.nodes[fed.file].meta = {"sample": "a"}
    real = files.get_file_attributes

    async def refuses_the_rule(file: str, attributes=None, **kwargs):  # noqa: ANN001, ANN003, ANN202
        if list(attributes or []) == ["effQosInheritancePath"]:
            raise httpx.ReadTimeout("no answer")
        return await real(file, attributes=attributes, **kwargs)

    monkeypatch.setattr(files, "get_file_attributes", refuses_the_rule)
    assert await copy(client) == (True, f"{THEIRS} '{FILE}' has {METADATA}, not yet on that file.")


@pytest.mark.asyncio
async def test_the_copy_that_a_lost_answer_hid_is_the_sessions(client: Client, fed: Fed) -> None:
    """M-175's case, told as before; the first answer said what the copy may lack."""
    fed.faults = [(MADE, LOST["502"]())]
    is_error, first = await copy(client)
    assert is_error and "A file with all 5 bytes was left at" in first
    assert await copy(client) == (True, PERHAPS_YOURS)


@pytest.mark.asyncio
async def test_a_copy_that_was_answered_is_not_called_somebody_elses(client: Client) -> None:
    is_error, text = await copy(client)
    assert not is_error, text
    assert await copy(client) == (True, PERHAPS_YOURS)


@pytest.mark.asyncio
async def test_what_the_session_put_there_otherwise_is_not_called_the_users(
    client: Client, fed: Fed
) -> None:
    """Here by create_file."""
    await lost._call(client, "create_file", {"path": NEW, "content": "x\n"})
    other = fed.add_file("two.txt", b"y\n")
    assert other
    assert await copy(client, "/sp/d/two.txt", NEW) == (
        True,
        PERHAPS_YOURS.replace(DST, NEW)
        .replace(FILE, "/sp/d/two.txt")
        .replace("5 bytes", "2 bytes"),
    )


@pytest.mark.asyncio
async def test_a_session_older_than_its_memory_keeps_the_if(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    theirs(fed)
    await copy(client)  # the session begins
    now = files._monotonic() + KEPT_S + 1
    monkeypatch.setattr(files, "_monotonic", lambda: now)
    assert await copy(client) == (True, PERHAPS_YOURS)


@pytest.mark.asyncio
async def test_without_a_session_nobody_knows(fed: Fed) -> None:
    theirs(fed)
    with pytest.raises(FileExistsError) as refused:
        await files.copy_file(FILE, DST)
    assert str(refused.value) == PERHAPS_YOURS


@pytest.mark.asyncio
async def test_the_refusal_costs_one_request_more(client: Client, fed: Fed) -> None:
    theirs(fed)
    before = len(fed.requests)
    await copy(client)
    asked = [request for request in fed.requests[before:] if "/data/" in request[2]]
    assert len(asked) == 3, asked  # the source, the target, the source's rule
