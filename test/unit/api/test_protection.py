"""The levels of delete protection (design/69): what each level offers and answers, what a folder of
the trash is, and what a server removes from there. The tests that nothing of a user is ever emptied
come first. Through the MCP layer, on the fake federation, whose times are set here."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.utils import formatdate
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import trash
from test.unit.api.said_support import (
    Fed,
    app_at,
    call,
    done,
    fed,
    making_the_trash,
    refused,
)
from test.unit.k2val.fakefed import Node, error

__all__ = ["fed"]  # the fixtures

DAY = 86400
NOW = 1_800_000_000  # Onedata's time: 2027-01-15 08:00:00 UTC
IN_30_DAYS = "2027-02-14 08:00 UTC"
TRASH = "/sp/.mcp-trash"
W1 = (
    "(Optional) true: removed for good, at every site, with no way back. Left out or false: moved "
    "to the trash."
)


def stamp(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime("%Y%m%d-%H%M%S")


class Onedata:
    """The federation's clock and times: a folder of the trash is made at `now`, a move changes what
    is moved at `now` (its ctime), and a test sets any other time by hand."""

    def __init__(self) -> None:
        self.now = NOW
        self.times: dict[str, dict[str, float]] = {}


@pytest.fixture
def onedata(fed: Fed, monkeypatch: pytest.MonkeyPatch) -> Onedata:
    clocked = Onedata()
    real_attr, real_move = Fed._attr, Fed._cdmi_move

    def attr(self: Fed, node: Node, name: str) -> Any:
        if name in ("mtime", "ctime"):
            if name in clocked.times.get(node.fid, {}):
                return clocked.times[node.fid][name]
            if node.name.startswith((".new-", ".now-")):
                return clocked.now
        return real_attr(self, node, name)

    def move(self: Fed, target: str, body: dict) -> httpx.Response:
        source = self.find("/" + body["move"])
        answer = real_move(self, target, body)
        if source is not None and answer.status_code == 201:
            clocked.times.setdefault(source.fid, {})["ctime"] = clocked.now
        return answer

    monkeypatch.setattr(Fed, "_attr", attr)
    monkeypatch.setattr(Fed, "_cdmi_move", move)
    return clocked


def entry(
    fed: Fed,
    onedata: Onedata,
    *,
    until: float | str = NOW - DAY,
    deleted: float = NOW - 31 * DAY,
    holds: tuple[str, ...] = ("a.txt",),
    record: bool = True,
    suffix: str = "0a0a0a0a",
    **said: Any,
) -> Node:
    """A folder of the trash as this server makes one, past its end date unless said otherwise;
    `said` changes what its record says."""
    end = until if isinstance(until, str) else stamp(until)
    path = f"{TRASH}/{end}--{stamp(deleted)}--{suffix}"
    folder = fed.folder(path)
    nodes = [fed.file(f"{path}/{name}") for name in holds]
    for node in nodes:
        onedata.times[node.fid] = {"mtime": deleted - DAY, "ctime": deleted}
    if record:
        folder.meta = {
            "made_by": "onedata-mcp",
            "deleted_from": "/sp/data/a.txt",
            "deleted_id": nodes[0].fid if nodes else "gone",
            "deleted_at": stamp(deleted),
            "keep_until": end,
            **said,
        }
    return folder


def contents(fed: Fed) -> set[str]:
    return {n.fid for n in fed.nodes.values()}


async def delete(app: FastMCP, what: str, **more: Any) -> dict:
    async with Client(app) as client:
        return await done(client, "delete_file", file_id_or_path=what, **more)


async def delete_one(
    fed: Fed, level: str = trash.TRASH_ONLY, keep: str | None = None, **more: Any
) -> dict:
    """A deletion of a file of its own, after which the server empties the trash."""
    fed.file("/sp/d/other.txt")
    return await delete(app_at(level, keep), "/sp/d/other.txt", **more)


async def definitions(level: str) -> dict[str, Any]:
    async with Client(app_at(level)) as client:
        return {t.name: t for t in await client.list_tools()}


# --- nothing of a user is ever emptied ------------------------------------------------------------


def _a_folder_a_user_made(fed: Fed, onedata: Onedata) -> list[Node]:
    return [fed.file(f"{TRASH}/keep me/a.txt"), fed.folder(f"{TRASH}/20000101")]


def _a_file_named_like_a_folder_of_the_trash(fed: Fed, onedata: Onedata) -> list[Node]:
    return [fed.file(f"{TRASH}/20000101-000000--19990101-000000--0a0a0a0a")]


def _a_file_that_carries_a_record(fed: Fed, onedata: Onedata) -> list[Node]:
    """Every word of it fits, also what a listing of the file itself gives."""
    end, deleted = stamp(NOW - DAY), stamp(NOW - 31 * DAY)
    node = fed.file(f"{TRASH}/{end}--{deleted}--0a0a0a0a")
    onedata.times[node.fid] = {"mtime": NOW - 40 * DAY, "ctime": NOW - 40 * DAY}
    node.meta = {
        "made_by": "onedata-mcp",
        "deleted_from": f"/sp/data/{node.name}",
        "deleted_id": node.fid,
        "deleted_at": deleted,
        "keep_until": end,
    }
    return [node]


def _a_record_that_is_no_object(fed: Fed, onedata: Onedata) -> list[Node]:
    folder = entry(fed, onedata)
    folder.meta = ["onedata-mcp"]
    return [folder, *fed.kids(folder.fid)]


def _with(**how: Any) -> Callable[[Fed, Onedata], list[Node]]:
    def make(fed: Fed, onedata: Onedata) -> list[Node]:
        folder = entry(fed, onedata, **how)
        return [folder, *fed.kids(folder.fid)]

    return make


def _changed(name: str, after: float) -> Callable[[Fed, Onedata], list[Node]]:
    def make(fed: Fed, onedata: Onedata) -> list[Node]:
        folder = entry(fed, onedata)
        (held,) = fed.kids(folder.fid)
        onedata.times[held.fid][name] = NOW - 31 * DAY + after
        return [folder, held]

    return make


STAYS = {
    "a folder that a user made": _a_folder_a_user_made,
    "a file with the name of a folder of ours": _a_file_named_like_a_folder_of_the_trash,
    "a file that carries a record of ours": _a_file_that_carries_a_record,
    "our name and no record": _with(record=False),
    "a record of another maker": _with(made_by="someone"),
    "a record that is no object": _a_record_that_is_no_object,
    "a record that says another end": _with(keep_until=stamp(NOW + DAY)),
    "a record of another deletion": _with(deleted_at=stamp(NOW - 40 * DAY)),
    "deleted from another space": _with(deleted_from="/other/data/a.txt"),
    "a second file beside the deleted one": _with(holds=("a.txt", "mine.txt")),
    "another file in its place": _with(deleted_id="0" * 40),
    "the file renamed": _with(deleted_from="/sp/data/b.txt"),
    "written to after it was deleted": _changed("mtime", 3600),
    "changed two minutes after it was deleted": _changed("ctime", 120),
    "within the hour of grace": _with(until=NOW - 1800),
    "not over": _with(until=NOW + DAY),
    "kept for ever": _with(until="never"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", STAYS)
async def test_what_is_not_surely_over_stays(fed: Fed, onedata: Onedata, case: str) -> None:
    kept = STAYS[case](fed, onedata)
    await delete_one(fed)
    assert all(node.fid in contents(fed) for node in kept)
    assert not fed.removals()


@pytest.mark.asyncio
async def test_a_host_whose_clock_is_years_ahead_empties_nothing(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every time is Onedata's."""

    class Ahead(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:
            return datetime(2040, 1, 1, tzinfo=tz)

    monkeypatch.setattr(trash, "datetime", Ahead)
    monkeypatch.setattr(time, "time", lambda: 2_300_000_000.0)
    kept = entry(fed, onedata, until=NOW + DAY)
    await delete_one(fed)
    assert kept.fid in contents(fed) and not fed.removals()
    (made,) = [n for n in fed.kids(fed.by_path(TRASH).fid) if n.fid != kept.fid]
    assert made.name.startswith(f"{stamp(NOW + 30 * DAY)}--{stamp(NOW)}--")


@pytest.mark.asyncio
async def test_after_a_deletion_for_good_no_time_of_what_was_there_is_taken(
    fed: Fed, onedata: Onedata
) -> None:
    """A directory can be dated years ahead: the time is that of a folder made for it."""
    live = entry(fed, onedata, until=NOW + DAY, suffix="11111111")
    over = entry(fed, onedata)
    fed.file("/sp/d/a.txt")
    for path in ("/sp/d", TRASH):
        onedata.times[fed.by_path(path).fid] = {
            "mtime": NOW + 3650 * DAY,
            "ctime": NOW + 3650 * DAY,
        }
    await delete(app_at(trash.TRASH_LEVEL), "/sp/d/a.txt", forever=True)
    assert live.fid in contents(fed) and over.fid not in contents(fed)
    assert [n.name for n in fed.kids(fed.by_path(TRASH).fid)] == [live.name]  # that folder is gone


@pytest.mark.asyncio
async def test_a_deletion_for_good_makes_no_trash_to_empty(fed: Fed, onedata: Onedata) -> None:
    fed.file("/sp/d/a.txt")
    await delete(app_at(trash.TRASH_LEVEL), "/sp/d/a.txt", forever=True)
    assert fed.find(TRASH) is None and len(fed.removals()) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("level", "keep", "more"),
    [
        (trash.OFF, None, {}),
        (trash.TRASH_ONLY, "never", {}),
        (trash.TRASH_LEVEL, "never", {"forever": True}),
    ],
    ids=["no trash", "kept for ever", "kept for ever, with forever"],
)
async def test_without_a_time_to_keep_nothing_is_emptied(
    fed: Fed, onedata: Onedata, level: str, keep: str | None, more: dict
) -> None:
    over = entry(fed, onedata)
    await delete_one(fed, level, keep, **more)
    assert over.fid in contents(fed)


@pytest.mark.asyncio
@pytest.mark.parametrize("what", ["a space itself", "the trash itself", "refused by Onedata"])
async def test_a_deletion_that_is_not_made_empties_nothing(
    fed: Fed, onedata: Onedata, what: str
) -> None:
    over = entry(fed, onedata)
    node = fed.file("/sp/d/a.txt")
    target = {"a space itself": "/sp", "the trash itself": TRASH}.get(what, "/sp/d/a.txt")
    if what == "refused by Onedata":
        fed.refuse(lambda r: r.method == "DELETE" and r.url.path.endswith(node.fid))
    more = {"forever": True} if what == "refused by Onedata" else {}
    async with Client(app_at(trash.TRASH_LEVEL)) as client:
        await refused(client, "delete_file", file_id_or_path=target, **more)
    assert {over.fid, node.fid} <= contents(fed)


@pytest.mark.asyncio
async def test_only_the_trash_of_the_same_space_is_emptied(fed: Fed, onedata: Onedata) -> None:
    fed.space_ids["other"] = fed.space_ids["sp"][:-1] + "0"
    fed.add_space("other")
    there = entry(fed, onedata)
    elsewhere = fed.folder(f"/other/.mcp-trash/{there.name}")
    elsewhere.meta = {**there.meta, "deleted_from": "/other/data/a.txt"}
    held = fed.file(f"/other/.mcp-trash/{there.name}/a.txt")
    onedata.times[held.fid] = {"mtime": NOW - 40 * DAY, "ctime": NOW - 31 * DAY}
    elsewhere.meta["deleted_id"] = held.fid
    await delete_one(fed)
    assert there.fid not in contents(fed) and {elsewhere.fid, held.fid} <= contents(fed)


# --- what is emptied ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_folder_that_is_over_goes_and_the_log_says_where_it_was_from(
    fed: Fed, onedata: Onedata, caplog: pytest.LogCaptureFixture
) -> None:
    over = entry(fed, onedata)
    (held,) = fed.kids(over.fid)
    with caplog.at_level(logging.INFO, logger=trash.__name__):
        await delete_one(fed)
    assert not {over.fid, held.fid} & contents(fed) and len(fed.removals()) == 1
    said = [r.getMessage() for r in caplog.records if r.name == trash.__name__]
    assert said == [f"Emptying from the trash: {TRASH}/{over.name} (deleted from /sp/data/a.txt)"]


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["put back", "a directory", "changed by the move itself"])
async def test_what_is_over_goes(fed: Fed, onedata: Onedata, case: str) -> None:
    if case == "put back":
        over = entry(fed, onedata, holds=())
    elif case == "a directory":
        over = entry(fed, onedata, holds=(), deleted_from="/sp/data/run")
        run = fed.folder(f"{TRASH}/{over.name}/run")
        fed.file(f"{TRASH}/{over.name}/run/x.txt")
        onedata.times[run.fid] = {"mtime": NOW - 32 * DAY, "ctime": NOW - 31 * DAY}
        over.meta["deleted_id"] = run.fid
    else:
        over = entry(fed, onedata)
        (held,) = fed.kids(over.fid)
        onedata.times[held.fid]["ctime"] = NOW - 31 * DAY + 30
    await delete_one(fed)
    assert over.fid not in contents(fed)


@pytest.mark.asyncio
@pytest.mark.parametrize("level", [trash.TRASH_LEVEL, trash.TRASH_ONLY])
async def test_its_own_folders_go_when_their_time_is_past(
    fed: Fed, onedata: Onedata, level: str
) -> None:
    """What the server makes, it knows again."""
    fed.file("/sp/d/first.txt")
    second = fed.file("/sp/d/second.txt").fid
    app = app_at(level, "1h")
    first = fed.by_path("/sp/d/first.txt").fid
    await delete(app, first)
    onedata.now += 2 * 3600 - 60  # inside the hour of grace
    fed.file("/sp/d/between.txt")
    await delete(app, "/sp/d/between.txt")
    assert first in contents(fed)
    onedata.now += 120
    await delete(app, second)
    assert first not in contents(fed) and second in contents(fed)


@pytest.mark.asyncio
async def test_the_oldest_end_first_and_at_most_ten(fed: Fed, onedata: Onedata) -> None:
    over = [entry(fed, onedata, until=NOW - (20 - i) * DAY, suffix=f"{i:08x}") for i in range(12)]
    await delete_one(fed)
    assert [f.fid in contents(fed) for f in over] == [False] * 10 + [True] * 2


@pytest.mark.asyncio
async def test_a_trash_of_several_pages_is_read_to_its_end(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(trash, "PAGE", 2)
    stays = [entry(fed, onedata, record=False, suffix=f"{i:08x}") for i in range(5)]
    over = entry(fed, onedata, suffix="ffffffff")
    await delete_one(fed)
    assert over.fid not in contents(fed) and all(f.fid in contents(fed) for f in stays)


def _without_the_folders_names(answer: dict) -> str:
    return re.sub(r"--[0-9a-f]{8}", "--x", json.dumps(answer, sort_keys=True))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("level", "more"),
    [(trash.TRASH_ONLY, {}), (trash.TRASH_LEVEL, {"forever": True})],
    ids=["into the trash", "forever"],
)
@pytest.mark.parametrize("lost", ["a removal of emptying", "the folder that tells the time"])
async def test_a_lost_answer_of_emptying_is_not_said(
    fed: Fed,
    onedata: Onedata,
    monkeypatch: pytest.MonkeyPatch,
    level: str,
    more: dict,
    lost: str,
) -> None:
    """A write that was made and got no answer is said where it is the user's, not here."""
    if lost == "the folder that tells the time" and level == trash.TRASH_ONLY:
        pytest.skip("only a deletion that makes no folder needs one for the time")
    fed.file("/sp/d/first.txt")
    fed.file("/sp/d/other.txt")
    app = app_at(level)
    plain = await delete(app, "/sp/d/first.txt", **more)
    fed.folder(TRASH)
    over = entry(fed, onedata)
    real, lose = Fed.__call__, []

    def of_emptying(request: httpx.Request) -> bool:
        if lost == "a removal of emptying":
            return request.method == "DELETE" and request.url.path.endswith(over.fid)
        return request.method == "PUT" and "/.now-" in request.url.path

    async def made_and_unanswered(self: Fed, request: httpx.Request) -> httpx.Response:
        answer = await real(self, request)
        if of_emptying(request):
            lose.append(1)
            return error(502, "")
        return answer

    monkeypatch.setattr(Fed, "__call__", made_and_unanswered)
    answer = await delete(app, "/sp/d/other.txt", **more)
    said = _without_the_folders_names(answer)
    assert lose and said == _without_the_folders_names(plain).replace("first.txt", "other.txt")


@pytest.mark.asyncio
async def test_emptying_takes_no_more_than_its_time(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch
) -> None:
    over = entry(fed, onedata)
    real = Fed.__call__

    async def slow(self: Fed, request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path.endswith("/metadata/json"):
            await asyncio.sleep(1)
        return await real(self, request)

    monkeypatch.setattr(Fed, "__call__", slow)
    monkeypatch.setattr(trash, "EMPTY_S", 0.1)
    began = time.monotonic()
    answer = await delete_one(fed)
    assert answer["note"].startswith("It is in the trash") and over.fid in contents(fed)
    assert time.monotonic() - began < 1


@pytest.mark.asyncio
@pytest.mark.parametrize("what", ["the listing", "a record", "a removal"])
async def test_a_failure_of_emptying_is_not_part_of_the_answer(
    fed: Fed, onedata: Onedata, what: str, caplog: pytest.LogCaptureFixture
) -> None:
    first = entry(fed, onedata, until=NOW - 3 * DAY, suffix="11111111")
    second = entry(fed, onedata, until=NOW - 2 * DAY, suffix="22222222")
    trash_dir = fed.folder(TRASH).fid
    if what == "the listing":
        fed.refuse(
            lambda r: r.method == "GET" and r.url.path.endswith(f"/data/{trash_dir}/children"),
            error(500, "eio"),
        )
    elif what == "a record":
        fed.refuse(
            lambda r: r.method == "GET" and r.url.path.endswith(f"{first.fid}/metadata/json"),
            error(500, "eio"),
        )
    else:
        fed.refuse(lambda r: r.method == "DELETE" and r.url.path.endswith(first.fid))
    answer = await delete_one(fed)
    assert "Emptying" not in json.dumps(answer) and answer["note"].startswith("It is in the trash")
    assert first.fid in contents(fed)
    assert (second.fid in contents(fed)) is (what == "the listing")
    assert any(r.levelno >= logging.WARNING for r in caplog.records if r.name == trash.__name__)


def _full_once(fed: Fed, *, date: bool) -> list[int]:
    """The first folder of the trash is refused for lack of storage, with or without a `Date`."""
    hits: list[int] = []
    answer = httpx.Response(
        400,
        headers={"date": formatdate(NOW, usegmt=True)} if date else {},
        json={"error": {"id": "posix", "details": {"errno": "enospc"}, "description": "enospc"}},
    )
    fed.refuse(lambda r: making_the_trash(r) and not hits and not hits.append(1), answer)
    return hits


@pytest.mark.asyncio
async def test_with_no_storage_left_it_is_emptied_once_and_tried_again(
    fed: Fed, onedata: Onedata
) -> None:
    over = [entry(fed, onedata, until=NOW - (20 - i) * DAY, suffix=f"{i:08x}") for i in range(12)]
    hits = _full_once(fed, date=True)
    answer = await delete_one(fed)
    assert hits == [1] and answer["note"].startswith("It is in the trash")
    # once in this call, not once more after the deletion
    assert [f.fid in contents(fed) for f in over] == [False] * 10 + [True] * 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("date", "keep"), [(False, None), (True, "never")], ids=["no time told", "kept for ever"]
)
async def test_with_no_storage_left_and_nothing_to_empty_by_nothing_is_deleted(
    fed: Fed, onedata: Onedata, date: bool, keep: str | None
) -> None:
    over = entry(fed, onedata)
    node = fed.file("/sp/d/a.txt")
    _full_once(fed, date=date)
    async with Client(app_at(trash.TRASH_ONLY, keep)) as client:
        answer = await refused(client, "delete_file", file_id_or_path="/sp/d/a.txt")
    assert "(no storage left)" in answer
    assert {over.fid, node.fid} <= contents(fed) and not fed.removals() and not fed.moves()


@pytest.mark.asyncio
@pytest.mark.parametrize("level", [trash.TRASH_LEVEL, trash.TRASH_ONLY])
@pytest.mark.parametrize("what", ["its name", "its record"])
async def test_a_folder_that_cannot_be_made_whole_takes_nothing(
    fed: Fed, onedata: Onedata, what: str, level: str
) -> None:
    """The record is written before the move: without it nothing is moved and nothing removed."""
    node = fed.file("/sp/d/a.txt")
    if what == "its name":
        fed.refuse(lambda r: b'"move"' in r.content and b".new-" in r.content)
    else:
        fed.refuse(lambda r: r.method == "PUT" and r.url.path.endswith("/metadata/json"))
    async with Client(app_at(level)) as client:
        answer = await refused(client, "delete_file", file_id_or_path="/sp/d/a.txt")
    why = "not allowed" if what == "its name" else "its record could not be written"
    assert answer.startswith(f"Nothing was deleted: it could not be put in the trash ({why}), and ")
    assert "forever" not in answer
    assert fed.path_of(fed.nodes[node.fid]) == "/sp/d/a.txt" and not fed.removals()


# --- the folder of a deletion ---------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("keep", "until"),
    [(None, stamp(NOW + 30 * DAY)), ("12h", stamp(NOW + 12 * 3600)), ("never", "never")],
)
async def test_its_name_and_its_record(
    fed: Fed, onedata: Onedata, keep: str | None, until: str
) -> None:
    node = fed.file("/sp/d/a.txt")
    answer = await delete(app_at(trash.TRASH_ONLY, keep), "/sp/d/a.txt")
    (folder,) = fed.kids(fed.by_path(TRASH).fid)
    assert re.fullmatch(f"{until}--{stamp(NOW)}--[0-9a-f]{{8}}", folder.name)
    assert folder.meta == {
        "made_by": "onedata-mcp",
        "deleted_from": "/sp/d/a.txt",
        "deleted_id": node.fid,
        "deleted_at": stamp(NOW),
        "keep_until": until,
    }
    assert fed.path_of(fed.nodes[node.fid]) == f"{TRASH}/{folder.name}/a.txt"
    assert ("UTC" in answer["note"]) is (keep != "never")


# --- every level ----------------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("by", ["path", "id"])
@pytest.mark.parametrize("what", ["/sp", TRASH])
@pytest.mark.parametrize(
    ("level", "more"),
    [(trash.OFF, {}), (trash.TRASH_LEVEL, {}), (trash.TRASH_LEVEL, {"forever": True})]
    + [(trash.TRASH_ONLY, {})],
    ids=["off", "trash", "trash, forever", "trash_only"],
)
async def test_a_space_and_the_trash_itself_are_never_deleted(
    fed: Fed, level: str, more: dict, what: str, by: str
) -> None:
    node = fed.file(f"{TRASH}/x/a.txt")
    who = "A whole space" if what == "/sp" else "The trash itself"
    async with Client(app_at(level)) as client:
        answer = await refused(
            client,
            "delete_file",
            file_id_or_path=fed.by_path(what).fid if by == "id" else what,
            **more,
        )
    assert answer == f"{who} is not deleted with this tool. Nothing was deleted."
    assert node.fid in contents(fed) and not fed.removals() and not fed.moves()


@pytest.mark.asyncio
@pytest.mark.parametrize("level", trash.LEVELS)
async def test_the_definitions_of_a_level(level: str) -> None:
    tools = await definitions(level)
    delete_file, copy_file = tools["delete_file"], tools["copy_file"]
    inputs = delete_file.inputSchema["properties"]
    said_of_existing = "said_of_existing" in copy_file.inputSchema["properties"]
    if level == trash.OFF:
        assert delete_file.description == (
            "Delete a given file or directory (recursively) by id or path: every copy of it, at "
            "every site. It is removed for good: there is no trash, and it cannot be brought back."
        )
        assert not said_of_existing and copy_file.annotations.destructiveHint is False
        assert "Nothing is\noverwritten: an existing `dst_path` is refused" in copy_file.description
    else:
        assert delete_file.description == (
            "Delete a given file or directory (recursively) by id or path: every copy of it, at "
            "every site. It goes to /<space_name>/.mcp-trash, from where it can be put back."
        )
        assert said_of_existing and copy_file.annotations.destructiveHint is True
    assert delete_file.annotations.destructiveHint is True
    if level == trash.TRASH_LEVEL:
        assert list(inputs) == ["file_id_or_path", "forever"]
        assert inputs["forever"] == {"type": "boolean", "description": W1}
        assert delete_file.inputSchema["required"] == ["file_id_or_path"]
    else:
        assert list(inputs) == ["file_id_or_path"]


@pytest.mark.asyncio
@pytest.mark.parametrize("level", [trash.OFF, trash.TRASH_ONLY])
async def test_only_the_level_trash_has_forever(fed: Fed, level: str) -> None:
    node = fed.file("/sp/d/a.txt")
    async with Client(app_at(level)) as client:
        answer = await refused(client, "delete_file", file_id_or_path="/sp/d/a.txt", forever=True)
    assert "forever" in answer and node.fid in contents(fed)
    assert not fed.removals() and not fed.moves()


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["recursive", "force", "said_to_stay", "permanent"])
async def test_a_refusal_of_another_input_does_not_name_forever(fed: Fed, name: str) -> None:
    node = fed.file("/sp/d/a.txt")
    async with Client(app_at(trash.TRASH_LEVEL)) as client:
        answer = await refused(client, "delete_file", file_id_or_path="/sp/d/a.txt", **{name: True})
    assert answer == f"delete_file has no input {name}. What it needs is: file_id_or_path."
    assert node.fid in contents(fed) and not fed.removals() and not fed.moves()


# --- the level `trash`: forever -------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("given", [False, None, "false", "False", "", "null", "no", "0", 0])
async def test_only_a_clear_true_removes_for_good(fed: Fed, onedata: Onedata, given: Any) -> None:
    node = fed.file("/sp/d/a.txt")
    async with Client(app_at(trash.TRASH_LEVEL)) as client:
        failed, answer = await call(
            client, "delete_file", file_id_or_path="/sp/d/a.txt", forever=given
        )
    assert node.fid in contents(fed) and not fed.removals()
    assert not failed and trash.in_trash(answer["note"].split('src_path="')[1].split('"')[0])


@pytest.mark.asyncio
@pytest.mark.parametrize("what", ["/sp/d/run", f"{TRASH}/x/run", f"{TRASH}/x"])
async def test_forever_removes_for_good_in_the_trash_too(
    fed: Fed, onedata: Onedata, what: str
) -> None:
    for name in ("log_1.txt", "log_2.txt", "notes.md"):
        fed.file(f"{what}/{name}")
    fid = fed.by_path(what).fid
    answer = await delete(app_at(trash.TRASH_LEVEL), what, forever=True)
    assert fid not in contents(fed) and not fed.moves()
    assert answer["note"] == (
        "It is removed for good, at every site. Besides 2 files like log_1.txt there was "
        "notes.md: name it in your answer."
    )


@pytest.mark.asyncio
async def test_no_note_and_no_refusal_speaks_of_forever(fed: Fed, onedata: Onedata) -> None:
    fed.file("/sp/d/a.txt")
    async with Client(app_at(trash.TRASH_LEVEL)) as client:
        answer = await done(client, "delete_file", file_id_or_path="/sp/d/a.txt")
        lies_at = answer["note"].split('src_path="')[1].split('"')[0]
        again = await refused(client, "delete_file", file_id_or_path=lies_at)
    assert f"If the user wants it back, until {IN_30_DAYS}: move_file(" in answer["note"]
    assert answer["note"].endswith("It still takes up its storage there.")
    assert again == (
        "Nothing was changed: this is deleted already and lies in the trash, from where it can be "
        f"put back; it is kept at least until {IN_30_DAYS}."
    )
    assert "forever" not in answer["note"] + again and "for good" not in answer["note"] + again


@pytest.mark.asyncio
async def test_at_trash_only_what_lies_there_keeps_its_date(fed: Fed, onedata: Onedata) -> None:
    fed.file("/sp/d/a.txt")
    async with Client(app_at(trash.TRASH_ONLY)) as client:
        answer = await done(client, "delete_file", file_id_or_path="/sp/d/a.txt")
        lies_at = answer["note"].split('src_path="')[1].split('"')[0]
        again = await refused(client, "delete_file", file_id_or_path=lies_at)
    assert f"If the user wants it back, until {IN_30_DAYS}: move_file(" in answer["note"]
    assert answer["note"].endswith(
        "It still takes up its storage, and only the user can remove it for good, in Onedata, at "
        f'"{lies_at}".'
    )
    assert again == (
        "Nothing was changed: this is deleted already and lies in the trash, from where it can be "
        f"put back; it is kept at least until {IN_30_DAYS}. This call removes nothing for good: "
        "the user can do that in Onedata, by deleting it there."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("level", [trash.TRASH_LEVEL, trash.TRASH_ONLY])
async def test_what_is_kept_for_ever_names_no_date(fed: Fed, onedata: Onedata, level: str) -> None:
    fed.file("/sp/d/a.txt")
    async with Client(app_at(level, "never")) as client:
        answer = await done(client, "delete_file", file_id_or_path="/sp/d/a.txt")
        lies_at = answer["note"].split('src_path="')[1].split('"')[0]
        again = await refused(client, "delete_file", file_id_or_path=lies_at)
    assert "If the user wants it back: move_file(" in answer["note"]
    assert again.startswith(
        "Nothing was changed: this is deleted already and lies in the trash, from where it can be "
        "put back."
    )
    assert "UTC" not in answer["note"] + again


# --- a write of the trash that gets no answer -----------------------------------------------------
# A long path: what is said of it must be whole.
LONG = "/sp/d/" + "a-directory-with-a-long-name/" * 3 + "results.txt"


def _the_write(which: str) -> Callable[[httpx.Request], bool]:
    """One of the four writes of a deletion into the trash, or of a file that makes way."""

    def of(request: httpx.Request) -> bool:
        if which == "the folder":
            return request.method == "PUT" and "/.new-" in request.url.path
        if which == "its name":
            return b'"move"' in request.content and b".new-" in request.content
        if which == "its record":
            return request.method == "PUT" and request.url.path.endswith("/metadata/json")
        return b'"move"' in request.content and b".new-" not in request.content

    return of


def _unanswered(
    monkeypatch: pytest.MonkeyPatch,
    which: Callable[[httpx.Request], bool],
    *,
    made: bool = True,
    then: Callable[[httpx.Request], bool] | None = None,
) -> list[int]:
    """Answer the writes that `which` picks with 502, made or not; after the first, answer what
    `then` picks with 500."""
    real, lost = Fed.__call__, []

    async def call(self: Fed, request: httpx.Request) -> httpx.Response:
        if lost and then is not None and then(request):
            return error(500, "eio")
        if not which(request):
            return await real(self, request)
        lost.append(1)
        if made:
            await real(self, request)
        return error(502, "")

    monkeypatch.setattr(Fed, "__call__", call)
    return lost


WRITES = ["the folder", "its name", "its record", "the move"]


@pytest.mark.asyncio
@pytest.mark.parametrize("which", WRITES)
@pytest.mark.parametrize("tool", ["delete_file", "copy_file"])
async def test_no_note_of_the_trashs_own_writes(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch, tool: str, which: str
) -> None:
    node = fed.file(LONG, b"old")
    fed.file("/sp/d/new.txt", b"new content")
    lost = _unanswered(monkeypatch, _the_write(which))
    async with Client(app_at(trash.TRASH_ONLY)) as client:
        if tool == "delete_file":
            answer = await done(client, tool, file_id_or_path=LONG)
        else:
            answer = await done(
                client,
                tool,
                src_path="/sp/d/new.txt",
                dst_path=LONG,
                said_of_existing="replace results.txt",
            )
    said = json.dumps(answer)
    assert lost and "the server" not in said and "It was moved" not in said
    assert trash.in_trash(fed.path_of(fed.nodes[node.fid]))


@pytest.mark.asyncio
async def test_a_move_that_was_not_made_is_said_as_no_deletion(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch
) -> None:
    node = fed.file(LONG)
    lost = _unanswered(monkeypatch, _the_write("the move"), made=False)
    async with Client(app_at(trash.TRASH_ONLY)) as client:
        answer = await refused(client, "delete_file", file_id_or_path=LONG)
    assert answer.startswith(
        "Nothing was deleted: the provider failed (status 502), and it is still at "
        f'"{LONG}". Make the same call once more.'
    )
    assert len(lost) == 2 and "src_path" not in answer and "moved" not in answer
    assert fed.path_of(fed.nodes[node.fid]) == LONG and not fed.removals()


def _silent(monkeypatch: pytest.MonkeyPatch, *, made: bool) -> list[int]:
    """The move of the user's thing gets no answer, made or not."""
    real, lost, which = Fed.__call__, [], _the_write("the move")

    async def call(self: Fed, request: httpx.Request) -> httpx.Response:
        if not which(request):
            return await real(self, request)
        lost.append(1)
        if made:
            await real(self, request)
        raise httpx.ReadTimeout("no answer", request=request)

    monkeypatch.setattr(Fed, "__call__", call)
    return lost


@pytest.mark.asyncio
@pytest.mark.parametrize("level", [trash.TRASH_LEVEL, trash.TRASH_ONLY])
async def test_a_move_that_got_no_answer_and_is_not_seen_made_is_sent_once(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch, level: str
) -> None:
    """The provider may still be at work on it, as on a large directory: no second move, and no
    word that nothing was deleted."""
    node = fed.file(LONG)
    lost = _silent(monkeypatch, made=False)
    async with Client(app_at(level)) as client:
        answer = await refused(client, "delete_file", file_id_or_path=LONG)
    assert len(lost) == 1 and not fed.removals()
    assert answer.startswith(
        f'It is not known whether "{LONG}" was deleted: the provider did not answer, and it may '
        "still be at work on it. When the server looked, it was still there. Do not delete it "
        "again now."
    )
    assert f'it is in the trash, at "/sp/{trash.TRASH}/' in answer
    assert "Nothing was deleted" not in answer and "call once more" not in answer
    assert fed.path_of(fed.nodes[node.fid]) == LONG


@pytest.mark.asyncio
async def test_a_move_that_got_no_answer_and_is_seen_made_is_answered_as_any(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch
) -> None:
    node = fed.file(LONG)
    lost = _silent(monkeypatch, made=True)
    answer = await delete(app_at(trash.TRASH_ONLY), LONG)
    assert len(lost) == 1 and answer["note"].startswith(
        "It is in the trash; nothing was kept back."
    )
    assert trash.in_trash(fed.path_of(fed.nodes[node.fid]))


def _looked_up(monkeypatch: pytest.MonkeyPatch, *, after_the_move: bool) -> list[int]:
    """The lookup of the place in the trash that the move is to fill gets no answer, before the
    move is sent or after it was accepted."""
    real, lost, move, sent = Fed.__call__, [], _the_write("the move"), []

    async def call(self: Fed, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if move(request):
            sent.append(1)
        elif (
            "/lookup-file-id/" in path
            and f"/{trash.TRASH}/" in path
            and path.endswith(LONG.rsplit("/", 1)[1])
            and bool(sent) == after_the_move
        ):
            lost.append(1)
            raise httpx.ReadTimeout("no answer", request=request)
        return await real(self, request)

    monkeypatch.setattr(Fed, "__call__", call)
    return sent


@pytest.mark.asyncio
async def test_a_look_that_gets_no_answer_before_the_move_is_no_move_at_work(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch
) -> None:
    node = fed.file(LONG)
    sent = _looked_up(monkeypatch, after_the_move=False)
    async with Client(app_at(trash.TRASH_ONLY)) as client:
        answer = await refused(client, "delete_file", file_id_or_path=LONG)
    assert not sent and fed.path_of(fed.nodes[node.fid]) == LONG
    assert answer.startswith(
        f'Nothing was deleted: the provider did not answer, and nothing was sent to move "{LONG}".'
    )
    assert "at work" not in answer


@pytest.mark.asyncio
async def test_an_accepted_move_needs_no_look_to_be_told(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch
) -> None:
    node = fed.file(LONG)
    sent = _looked_up(monkeypatch, after_the_move=True)
    answer = await delete(app_at(trash.TRASH_ONLY), LONG)
    assert sent and answer["note"].startswith("It is in the trash;")
    assert trash.in_trash(fed.path_of(fed.nodes[node.fid]))


@pytest.mark.asyncio
async def test_a_move_that_is_found_made_after_all_is_answered_as_any(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first look at the two paths fails; the look by the id does not."""
    node = fed.file(LONG)
    _unanswered(
        monkeypatch,
        _the_write("the move"),
        then=lambda r: "/lookup-file-id/" in r.url.raw_path.decode(),
    )
    answer = await delete(app_at(trash.TRASH_ONLY), LONG)
    assert answer["note"].startswith("It is in the trash; nothing was kept back.")
    assert trash.in_trash(fed.path_of(fed.nodes[node.fid]))


@pytest.mark.asyncio
async def test_where_nothing_can_be_read_after_a_move_both_places_are_named_in_full(
    fed: Fed, onedata: Onedata, monkeypatch: pytest.MonkeyPatch
) -> None:
    node = fed.file(LONG)
    _unanswered(monkeypatch, _the_write("the move"), then=lambda r: True)
    async with Client(app_at(trash.TRASH_ONLY)) as client:
        answer = await refused(client, "delete_file", file_id_or_path=LONG)
    lies_at = fed.path_of(fed.nodes[node.fid])
    assert answer == (
        f'It is not known whether "{LONG}" was deleted: the provider failed (status 502), and the '
        f'server could not find out. If it was, it is in the trash, at "{lies_at}". Look at both '
        "places before another call, and tell the user."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("level", [trash.TRASH_LEVEL, trash.TRASH_ONLY])
async def test_a_replaced_file_is_kept_as_long(fed: Fed, onedata: Onedata, level: str) -> None:
    fed.file("/sp/d/new.txt", b"new content")
    old = fed.file("/sp/d/old.txt", b"old").fid
    async with Client(app_at(level)) as client:
        answer = await done(
            client,
            "copy_file",
            src_path="/sp/d/new.txt",
            dst_path="/sp/d/old.txt",
            said_of_existing="replace old.txt",
        )
    assert (
        f"once nothing is at dst_path, and is kept at least until {IN_30_DAYS}."
        in (answer["replaced"])
    )
    (folder,) = fed.kids(fed.by_path(TRASH).fid)
    assert folder.meta["deleted_from"] == "/sp/d/old.txt" and folder.meta["deleted_id"] == old


# --- the level `off` ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_off_says_what_was_in_it(fed: Fed) -> None:
    for name in ("log_1.txt", "log_2.txt", "notes.md"):
        fed.file(f"/sp/d/run/{name}")
    answer = await delete(app_at(trash.OFF), "/sp/d/run")
    assert answer == {
        "deleted": "/sp/d/run",
        "was_in_it": "notes.md, 2 files like log_1.txt",
        "note": "It is removed for good, at every site. Besides 2 files like log_1.txt there was "
        "notes.md: name it in your answer.",
    }
    assert fed.find("/sp/d/run") is None and fed.find(TRASH) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["refused", "slow"])
async def test_off_says_when_it_could_not_be_told_what_was_in_it(
    fed: Fed, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    """And deletes all the same, without waiting long."""
    fed.file("/sp/d/run/a.txt")
    listing = fed.by_path("/sp/d/run").fid
    real = Fed.__call__

    async def held_up(self: Fed, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(f"/data/{listing}/files"):
            if how == "refused":
                return error(500, "eio")
            await asyncio.sleep(1)
        return await real(self, request)

    monkeypatch.setattr(Fed, "__call__", held_up)
    monkeypatch.setattr(trash, "LISTING_OFF_S", 0.1)
    answer = await delete(app_at(trash.OFF), "/sp/d/run")
    assert answer == {
        "deleted": "/sp/d/run",
        "note": "It is removed for good, at every site. It could not be told what was in it.",
    }
    assert fed.find("/sp/d/run") is None


def test_off_waits_five_seconds_for_the_listing() -> None:
    assert trash.LISTING_OFF_S == 5.0


@pytest.mark.asyncio
async def test_off_a_target_that_appears_during_the_copy_is_refused_as_published(fed: Fed) -> None:
    fed.file("/sp/d/a.txt")
    fed.refuse(
        lambda r: r.url.path.startswith("/cdmi/") and b'"copy"' in r.content, error(400, "eexist")
    )
    async with Client(app_at(trash.OFF)) as client:
        answer = await refused(client, "copy_file", src_path="/sp/d/a.txt", dst_path="/sp/d/b.txt")
    assert "so nothing was copied. This tool never overwrites." in answer


# --- the settings ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("given", "level"),
    [(None, "off"), ("", "off"), ("off", "off"), (" Trash ", "trash"), ("trash_only",) * 2],
)
def test_the_level(given: str | None, level: str) -> None:
    env = {} if given is None else {trash.LEVEL_ENV: given}
    assert trash.delete_protection(env) == level


@pytest.mark.parametrize("given", ["1", "0", "on", "trashonly", "trash-only", "forever"])
def test_an_unknown_level_is_refused(given: str) -> None:
    with pytest.raises(ValueError) as refusal:
        trash.delete_protection({trash.LEVEL_ENV: given})
    assert str(refusal.value) == (
        f"ONEDATA_MCP_DELETE_PROTECTION must be off, trash or trash_only; it is {given!r}."
    )


@pytest.mark.parametrize(
    ("given", "keep"),
    [
        (None, timedelta(days=30)),
        ("", timedelta(days=30)),
        ("1h", timedelta(hours=1)),
        ("12H", timedelta(hours=12)),
        ("7d", timedelta(days=7)),
        ("36500d", timedelta(days=36500)),
        ("never", None),
    ],
)
def test_how_long_it_is_kept(given: str | None, keep: timedelta | None) -> None:
    env = {} if given is None else {trash.KEEP_ENV: given}
    assert trash.protection(env).keep == keep


@pytest.mark.parametrize(
    "given", ["0h", "0d", "30", "1w", "-1d", "1.5d", "30 d", "36501d", "999999999d", "forever"]
)
def test_an_unknown_time_is_refused(given: str) -> None:
    with pytest.raises(ValueError, match="ONEDATA_MCP_TRASH_KEEP must be hours or days"):
        trash.protection({trash.KEEP_ENV: given})


def test_unset_is_off() -> None:
    assert trash.protection({}) == trash.Protection(trash.OFF, timedelta(days=30))


@pytest.mark.parametrize("name", [trash.LEVEL_ENV, trash.KEEP_ENV])
def test_the_server_does_not_start_with_an_unknown_value(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    from onedata_mcp import main

    monkeypatch.setenv(name, "sometimes")
    with pytest.raises(ValueError, match=name):
        main._create_onedata_mcp_server()


@pytest.mark.parametrize(
    ("level", "keep", "warned"),
    [("off", "7d", True), ("off", None, False), ("trash", "7d", False)],
)
def test_a_time_to_keep_without_a_trash_is_warned_of(
    caplog: pytest.LogCaptureFixture, level: str, keep: str | None, warned: bool
) -> None:
    with caplog.at_level(logging.WARNING):
        app_at(level, keep)
    said = [r.getMessage() for r in caplog.records if trash.KEEP_ENV in r.getMessage()]
    assert bool(said) is warned
