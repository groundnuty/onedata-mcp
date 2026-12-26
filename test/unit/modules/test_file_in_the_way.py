"""create_file on a path that exists (M-177, design/60): the refusal says who made the file there.

Told only "File … already exists", models set the metadata of their task on somebody else's file:
Bielik in 8 of 8 next messages, Ministral in 6 of 6. "You did not make it" is said only where the
server knows it.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP

from onedata_mcp import session_memory, tool_call
from onedata_mcp.api import files
from onedata_mcp.session_memory import KEPT_S, SessionMemory
from test.unit import test_lost_writes as lost
from test.unit.test_lost_writes import FILE, MADE, MOVED, NEW, NOT, Fed

fed = lost.fed
app = lost.app

EXISTS = "File {path} already exists, so nothing was written; this tool never overwrites. "
SAME = f"{EXISTS}You made it earlier with this tool, with exactly this content. Go on."
OTHER = (
    f"{EXISTS}You made it earlier with this tool, with other content, and it stays as it is. If it "
    "is not what was asked for, tell the user what differs."
)
THEIRS = (
    "File {path} already exists, and you did not make it: nothing was written. Leave that file as "
    "it is, its metadata too. The task cannot go on: tell the user that this file is in the way."
)
NOT_KNOWN = (
    "File {path} already exists, and this server has no record that you made it: nothing was "
    "written. If you did not make it, leave that file as it is, its metadata too: the task cannot "
    "go on, so tell the user that this file is in the way."
)
PUT_THERE = (
    f"{EXISTS}An earlier call of yours put it there. If it is not what was asked for, tell the "
    "user what differs."
)
MOST_LIKELY = (
    f"{EXISTS}It holds exactly this content: an earlier call of yours most likely made it. Go on."
)


@pytest_asyncio.fixture
async def client(fed: Fed, app: FastMCP) -> AsyncIterator[Client]:
    async with Client(app) as client:
        yield client


async def create(client: Client, path: str, content: str = "x\n") -> str:
    _, text = await lost._call(client, "create_file", {"path": path, "content": content})
    return text


@pytest.mark.asyncio
async def test_somebody_elses_file(client: Client) -> None:
    assert await create(client, FILE) == THEIRS.format(path=FILE)
    # the refused call made nothing, so the next one is told the same
    assert await create(client, FILE, "hello") == THEIRS.format(path=FILE)


@pytest.mark.asyncio
async def test_the_sessions_own(client: Client) -> None:
    await create(client, NEW)
    assert await create(client, NEW) == SAME.format(path=NEW)
    assert await create(client, NEW, "y\n") == OTHER.format(path=NEW)


@pytest.mark.asyncio
async def test_one_that_took_the_place_of_its_own(client: Client, fed: Fed) -> None:
    await create(client, NEW)
    del fed.nodes[fed.by_path(NEW).fid]
    fed.add_file("new.txt", b"theirs")
    assert await create(client, NEW) == NOT_KNOWN.format(path=NEW)


@pytest.mark.asyncio
async def test_one_that_was_copied_or_moved_there(client: Client) -> None:
    copied = "/sp/d/c.txt"
    await client.call_tool("copy_file", {"src_path": FILE, "dst_path": copied})
    await client.call_tool("move_file", {"src_path": FILE, "dst_path": MOVED})
    for path in (copied, MOVED):
        assert await create(client, path) == PUT_THERE.format(path=path)


@pytest.mark.asyncio
async def test_one_in_a_directory_that_was_moved_there(client: Client) -> None:
    await client.call_tool("move_file", {"src_path": "/sp/d", "dst_path": "/sp/e"})
    assert await create(client, "/sp/e/a.txt") == NOT_KNOWN.format(path="/sp/e/a.txt")


@pytest.mark.asyncio
@pytest.mark.parametrize("makes", [MADE, NOT])
async def test_after_a_call_whose_answer_was_lost(client: Client, fed: Fed, makes: bool) -> None:
    fed.faults, fed.blind = [(makes, httpx.ReadTimeout("slow"))], True
    assert (await create(client, NEW)).startswith("It is not known whether the file was created")
    fed.blind = False
    if not makes:
        fed.add_file("new.txt", b"theirs")
    expected = MOST_LIKELY if makes else NOT_KNOWN
    assert await create(client, NEW) == expected.format(path=NEW)


@pytest.mark.asyncio
async def test_a_session_older_than_its_memory_does_not_say_whose(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert await create(client, FILE) == THEIRS.format(path=FILE)
    now = files._monotonic
    monkeypatch.setattr(files, "_monotonic", lambda: now() + KEPT_S + 1)
    assert await create(client, FILE) == NOT_KNOWN.format(path=FILE)


@pytest.mark.asyncio
async def test_without_a_session_nobody_knows(fed: Fed, app: FastMCP) -> None:
    for _ in range(2):
        with pytest.raises(Exception, match="no record that you made it") as refused:
            await app.call_tool("create_file", {"path": FILE, "content": "x"})
        assert NOT_KNOWN.format(path=FILE) in str(refused.value)


@pytest.mark.asyncio
async def test_a_file_that_cannot_be_looked_up_is_nobodys(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    fed.faults = [(MADE, None)]

    async def fails(*args: Any) -> Any:
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(files, "_id_at", fails)
    assert await create(client, FILE) == NOT_KNOWN.format(path=FILE)


def test_the_memory_says_when_it_may_have_forgotten(monkeypatch: pytest.MonkeyPatch) -> None:
    memory = SessionMemory()
    assert not memory.whole(1.0)  # no call of a tool began it: nothing is known of the session
    memory.begin(100.0)
    memory.begin(500.0)
    assert memory.whole(100.0 + KEPT_S) and not memory.whole(100.1 + KEPT_S)

    monkeypatch.setattr(session_memory, "MAX_KEPT", 2)
    for key in range(2):
        memory.put("made", key, True, 101.0)
    assert memory.whole(102.0)
    memory.put("made", 2, True, 101.0)
    assert not memory.whole(102.0)


@pytest.mark.asyncio
async def test_the_call_middleware_begins_the_memory(app: FastMCP, fed: Fed) -> None:
    memory = SessionMemory()
    token = session_memory.SESSION_MEMORY.set(memory)
    try:
        with pytest.raises(Exception, match="you did not make it"):
            await app.call_tool("create_file", {"path": FILE, "content": "x"})
    finally:
        session_memory.SESSION_MEMORY.reset(token)
    assert memory.whole(tool_call._monotonic())
