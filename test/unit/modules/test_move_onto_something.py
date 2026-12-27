"""move_file on a dst_path where something is: nothing is moved (M-185, design/61).

Onedata deletes the file that is there, with its metadata, and answers as for any move (seen live).
LFM3 moved a file onto one that the user already had, once after create_file had refused that path.
The refusal says who made the file, as create_file's does (M-177, test_file_in_the_way.py).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP

from onedata_mcp import tool_call
from onedata_mcp.api import files, lost_writes
from onedata_mcp.session_memory import KEPT_S
from test.unit import test_lost_writes as lost
from test.unit.k2val.fakefed import Node
from test.unit.test_lost_writes import FILE, LOST, MADE, MOVED, NEW, NOT, Fed

fed = lost.fed
app = lost.app

THEIRS = (
    f"Nothing was moved: a file is already at '{MOVED}', and you did not make it. Leave that file "
    "as it is, its metadata too. The task cannot go on: tell the user that this file is in the way."
)
NOT_KNOWN = (
    f"Nothing was moved: a file is already at '{MOVED}', and this server has no record that you "
    "made it. If you did not make it, leave that file as it is, its metadata too: the task cannot "
    "go on, so tell the user that this file is in the way."
)
PUT_THERE = (
    "Nothing was moved: a file is already at '{path}'. An earlier call of yours put it there. If "
    "it is not what was asked for, tell the user what differs."
)


@pytest_asyncio.fixture
async def client(fed: Fed, app: FastMCP) -> AsyncIterator[Client]:
    async with Client(app) as client:
        yield client


async def move(client: Client, src: str, dst: str) -> tuple[bool, str]:
    return await lost._call(client, "move_file", {"src_path": src, "dst_path": dst})


def theirs(fed: Fed) -> str:
    """The user's own file at MOVED."""
    file = fed.add_file(MOVED.rsplit("/", 1)[1], b"the user's own")
    fed.nodes[file].meta = {"note": "keep"}
    return file


def untouched(fed: Fed, file: str) -> bool:
    there = fed.by_path(MOVED)
    return (
        (there.fid, there.data, there.meta) == (file, b"the user's own", {"note": "keep"})
        and fed.by_path(FILE).fid == fed.file
        and fed.sent == []
    )


@pytest.mark.asyncio
async def test_somebody_elses_file_stays(client: Client, fed: Fed) -> None:
    file = theirs(fed)
    assert await move(client, FILE, MOVED) == (True, THEIRS)
    assert await move(client, FILE, MOVED) == (True, THEIRS)  # the refused call made nothing
    assert untouched(fed, file)


@pytest.mark.asyncio
async def test_after_create_file_refused_the_path(client: Client, fed: Fed) -> None:
    """LFM3's way round it."""
    file = theirs(fed)
    is_error, _ = await lost._call(client, "create_file", {"path": MOVED, "content": "x\n"})
    fed.sent.clear()
    assert is_error and await move(client, FILE, MOVED) == (True, THEIRS)
    assert untouched(fed, file)


@pytest.mark.asyncio
async def test_the_sessions_own_file_stays_too(client: Client, fed: Fed) -> None:
    await lost._call(client, "create_file", {"path": NEW, "content": "x\n"})
    assert await move(client, FILE, NEW) == (True, PUT_THERE.format(path=NEW))
    await move(client, FILE, MOVED)
    assert await move(client, NEW, MOVED) == (True, PUT_THERE.format(path=MOVED))
    assert fed.by_path(NEW).data == b"x\n" and fed.by_path(MOVED).data == b"hello"


@pytest.mark.asyncio
async def test_a_session_older_than_its_memory_does_not_say_whose(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = theirs(fed)
    await move(client, FILE, MOVED)  # the session begins
    now = files._monotonic() + KEPT_S + 1
    monkeypatch.setattr(files, "_monotonic", lambda: now)
    assert await move(client, FILE, MOVED) == (True, NOT_KNOWN)
    assert untouched(fed, file)


@pytest.mark.asyncio
async def test_without_a_session_nobody_knows(fed: Fed) -> None:
    file = theirs(fed)
    with pytest.raises(FileExistsError) as refused:
        await files.move_file(FILE, MOVED, look=True)
    assert str(refused.value) == NOT_KNOWN and untouched(fed, file)


@pytest.mark.parametrize("slash", ["", "/"])
@pytest.mark.parametrize("empty", [True, False])
@pytest.mark.asyncio
async def test_a_directory_gets_the_path_inside_it(
    client: Client, fed: Fed, empty: bool, slash: str
) -> None:
    """As `mv` reads it. Onedata refuses a file there, and puts a directory in the place of an
    empty one."""
    folder = fed.put(Node(fed.new_id("dir"), "archive", fed.dir, "DIR"))
    if not empty:
        fed.nodes[fed.add_file("x.txt", b"x")].parent = folder
    for src, name in ((FILE, "a.txt"), ("/sp/d/run", "run")):
        if name == "run":
            fed.put(Node(fed.new_id("dir"), "run", fed.dir, "DIR"))
        assert await move(client, src, f"/sp/d/archive{slash}") == (
            True,
            f"Nothing was moved: a directory is already at '/sp/d/archive{slash}'. To move "
            f"'{name}' into that directory, give dst_path=\"/sp/d/archive/{name}\".",
        )
    assert fed.sent == [] and fed.by_path("/sp/d/archive").fid == folder


@pytest.mark.asyncio
async def test_a_directory_onto_a_file_is_refused_like_a_file(client: Client, fed: Fed) -> None:
    file = theirs(fed)
    fed.put(Node(fed.new_id("dir"), "run", fed.dir, "DIR"))
    assert await move(client, "/sp/d/run", MOVED) == (True, THEIRS)
    assert untouched(fed, file)


@pytest.mark.asyncio
async def test_what_cannot_be_told_is_something(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = theirs(fed)

    async def unread(file_id: str) -> None:
        return None

    monkeypatch.setattr(files, "_kind_of", unread)
    assert await move(client, FILE, MOVED) == (
        True,
        f"Nothing was moved: something is already at '{MOVED}', and you did not make it. Leave it "
        "as it is, its metadata too. The task cannot go on: tell the user that it is in the way.",
    )
    assert untouched(fed, file)


# --- what is no replacement ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_same_path_is_left_to_onedata_which_does_nothing(
    client: Client, fed: Fed
) -> None:
    is_error, text = await move(client, FILE, FILE)
    assert not is_error and fed.file in text and fed.by_path(FILE).data == b"hello"


@pytest.mark.asyncio
async def test_another_case_of_letters_is_another_name(client: Client, fed: Fed) -> None:
    """As in Onedata (seen live)."""
    is_error, _ = await move(client, FILE, "/sp/d/A.txt")
    assert not is_error and fed.by_path("/sp/d/A.txt").fid == fed.file


@pytest.mark.asyncio
async def test_the_look_costs_one_read(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    reads: list[str] = []
    real = files._id_at

    async def counted(path: str) -> Any:
        reads.append(path)
        return await real(path)

    monkeypatch.setattr(files, "_id_at", counted)
    is_error, _ = await move(client, FILE, MOVED)
    assert not is_error and reads == [MOVED]


@pytest.mark.asyncio
async def test_a_look_with_no_answer_moves_nothing(client: Client, fed: Fed) -> None:
    fed.blind = fed.lost = True
    is_error, text = await move(client, FILE, MOVED)
    assert is_error and text.endswith(tool_call.NOTHING + tool_call.ONCE_MORE)
    assert fed.sent == [] and fed.by_path(FILE).fid == fed.file


@pytest.mark.asyncio
async def test_the_apis_other_callers_move_as_before(fed: Fed) -> None:
    """The harness's fixtures: Onedata replaces the file that is there."""
    file = theirs(fed)
    assert await files.move_file(FILE, MOVED) == fed.file
    assert file not in {n.fid for n in fed.nodes.values() if fed.path_of(n) == MOVED}


# --- after a lost answer: nothing was at dst_path before ------------------------------------------


@pytest.mark.asyncio
async def test_a_move_made_twice_is_told_so_not_that_a_file_is_in_the_way(
    client: Client, fed: Fed
) -> None:
    fed.faults, fed.blind = [(MADE, LOST["timeout"]())], True
    await move(client, FILE, MOVED)
    fed.blind, fed.lost = False, False
    fed.sent.clear()
    assert await move(client, FILE, MOVED) == (
        True,
        f"Nothing was moved: nothing is at '{FILE}'. Something is at '{MOVED}': if an earlier call "
        "of yours to move it there got no answer, that call moved it.",
    )
    assert fed.sent == []


@pytest.mark.asyncio
async def test_what_came_there_meanwhile_is_not_taken_for_the_moved_file(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Between the lost request, which moved nothing, and the look."""
    fed.faults = [(NOT, LOST["timeout"]())]

    look = lost_writes._look

    async def meanwhile(read: Any) -> Any:
        theirs(fed)
        return await look(read)

    monkeypatch.setattr(lost_writes, "_look", meanwhile)
    is_error, text = await move(client, FILE, MOVED)
    assert is_error and "It is not known whether anything was moved" in text
    assert "something is at both paths" in text and fed.by_path(MOVED).data == b"the user's own"
    assert len(fed.sent) == 1  # the server does not make the move again


def test_the_texts_name_no_way_to_replace_the_file() -> None:
    for text in (THEIRS, NOT_KNOWN, PUT_THERE):
        assert "delete" not in text and "replace" not in text and "_file(" not in text
