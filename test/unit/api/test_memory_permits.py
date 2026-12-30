"""The answer to a question of the server's own, which lets a refused call through, lasts a minute
at most, and the rules added before a directory's rule goes count for ten, whatever the memory is
set to (design/70): a longer `ONEDATA_MCP_MEMORY` lengthens neither, and `off` keeps both as unset,
so that a user who allowed a call is not locked out."""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import qos, trash
from onedata_mcp.session_memory import KEPT_S, PERMIT_S
from test.unit.api.said_support import Fed, app, app_at, clock, done, fed, refused

__all__ = ["app", "clock", "fed"]  # the fixtures

HERE, THERE = "vistula-dc", "nordic-marine-dc"
PATH, DIR = "/sp/d/a.dat", "/sp/d"
AFTER = int(KEPT_S) + 1
LATE = int(PERMIT_S) + 1
AGAIN = "make the same call again"


def _set(monkeypatch: pytest.MonkeyPatch, to: str | None) -> None:
    if to:
        monkeypatch.setenv("ONEDATA_MCP_MEMORY", to)


# --- the question of the sites that metadata name -------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("set_to", "after", "goes"),
    [
        (None, LATE - 2, True),
        (None, LATE, False),
        (None, 173, False),
        ("4h", LATE, False),
        ("session", LATE, False),
        ("session", 3600, False),
        ("1m", LATE - 2, True),
        ("1m", LATE, False),
        ("off", LATE - 2, True),
        ("off", LATE, False),
    ],
)
async def test_the_same_copy_goes_through_for_a_minute_at_most(
    fed: Fed,
    app: FastMCP,
    clock: list[float],
    monkeypatch: pytest.MonkeyPatch,
    set_to: str | None,
    after: int,
    goes: bool,
) -> None:
    _set(monkeypatch, set_to)
    fed.file(PATH, meta={"sites": HERE})
    to_there = {"file_id_or_path": PATH, "target_provider_id": THERE}
    async with Client(app) as client:
        await refused(client, "schedule_file_replication", **to_there)
        clock[0] += after
        if not goes:  # asked once more, and the next call goes through
            assert AGAIN in await refused(client, "schedule_file_replication", **to_there)
        await done(client, "schedule_file_replication", **to_there)
    assert len(fed.transfers) == 1


# --- delete_file of a file that was in the way ----------------------------------------------------

IN_THE_WAY = [
    ("create_file", {"path": PATH, "content": "x"}),
    ("move_file", {"src_path": "/sp/d/src.dat", "dst_path": PATH}),
]


async def _in_the_way(client: Client, tool: str, arguments: dict) -> str:
    """The call that the file stands in the way of, then the delete that is refused."""
    await refused(client, tool, **arguments)
    said = await refused(client, "delete_file", file_id_or_path=PATH)
    assert said.startswith("Nothing was deleted: this file was in the way of your")
    return said


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "arguments"), IN_THE_WAY, ids=["create", "move"])
@pytest.mark.parametrize(
    ("set_to", "after", "goes"),
    [
        (None, LATE - 2, True),
        (None, LATE, False),
        ("4h", LATE - 2, True),
        ("4h", LATE, False),
        ("session", LATE, False),
        ("session", 3600, False),
        ("1m", LATE, False),
        ("off", LATE - 2, True),
        ("off", LATE, False),
    ],
)
async def test_the_same_delete_goes_through_for_a_minute_at_most(
    fed: Fed,
    app: FastMCP,
    clock: list[float],
    monkeypatch: pytest.MonkeyPatch,
    tool: str,
    arguments: dict,
    set_to: str | None,
    after: int,
    goes: bool,
) -> None:
    _set(monkeypatch, set_to)
    fid = fed.file(PATH, b"theirs").fid
    fed.file("/sp/d/src.dat", b"mine")
    async with Client(app) as client:
        assert (await _in_the_way(client, tool, arguments)).endswith(f"{AGAIN}.")
        clock[0] += after
        if goes:
            await done(client, "delete_file", file_id_or_path=PATH)
        else:  # asked again, and the next call goes through
            said = await refused(client, "delete_file", file_id_or_path=PATH)
            assert said.endswith(f"{AGAIN}.") and fed.path_of(fed.nodes[fid]) == PATH
            await done(client, "delete_file", file_id_or_path=PATH)
    assert fed.find(PATH) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("set_to", [None, "off"])
async def test_after_ten_minutes_the_default_and_off_have_forgotten_the_file(
    fed: Fed,
    app: FastMCP,
    clock: list[float],
    monkeypatch: pytest.MonkeyPatch,
    set_to: str | None,
) -> None:
    """What stood in the way is kept for ten minutes there: after them nothing is asked, and it
    takes a new refusal to ask again."""
    _set(monkeypatch, set_to)
    fed.file(PATH, b"theirs")
    async with Client(app) as client:
        await _in_the_way(client, *IN_THE_WAY[0])
        clock[0] += AFTER
        await done(client, "delete_file", file_id_or_path=PATH)
    assert fed.find(PATH) is None


@pytest.mark.asyncio
async def test_a_new_refusal_for_the_file_takes_the_leave_away(
    fed: Fed, app: FastMCP, clock: list[float]
) -> None:
    fed.file(PATH, b"theirs")
    async with Client(app) as client:
        await _in_the_way(client, *IN_THE_WAY[0])
        await refused(client, "create_file", path=PATH, content="x")
        assert (await refused(client, "delete_file", file_id_or_path=PATH)).endswith(f"{AGAIN}.")


# --- the removal of a directory's rule after a rule was added under it ----------------------------


def _directory_rule(fed: Fed) -> str:
    fed.file(PATH)
    fed.rules["q-dir"] = {
        "fileId": fed.by_path(DIR).fid,
        "expression": "anyStorage",
        "replicasNum": 1,
        "status": "fulfilled",
        "ticks": 0,
    }
    return "q-dir"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("set_to", "after", "goes"),
    [
        (None, AFTER - 2, True),
        (None, AFTER, False),
        ("4h", AFTER, False),
        ("session", AFTER, False),
        ("1m", 61, False),
        ("off", AFTER - 2, True),
        ("off", AFTER, False),
    ],
)
async def test_an_added_rule_lets_the_directorys_go_for_ten_minutes_at_most(
    fed: Fed,
    app: FastMCP,
    monkeypatch: pytest.MonkeyPatch,
    set_to: str | None,
    after: int,
    goes: bool,
) -> None:
    """Nor does a rule added elsewhere renew it."""
    _set(monkeypatch, set_to)
    on_dir = _directory_rule(fed)
    fed.file("/sp/other/x.dat")
    words = {"qos_id": on_dir, "said_to_stay": "the file a.dat"}
    add = {"expression": "anyStorage"}
    now = [qos._monotonic()]
    monkeypatch.setattr(qos, "_monotonic", lambda: now[0])
    async with Client(app) as client:
        await done(client, "add_file_qos_requirement", file_id_or_path=PATH, **add)
        now[0] += after
        await done(client, "add_file_qos_requirement", file_id_or_path="/sp/other/x.dat", **add)
        if goes:
            await done(client, "remove_qos_requirement", **words)
        else:
            await refused(client, "remove_qos_requirement", **words)
    assert (on_dir not in fed.rules) == goes


@pytest.mark.asyncio
async def test_the_time_counts_from_the_last_rule_added_under_the_directory(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A model may add rules to many files before it removes the directory's."""
    on_dir = _directory_rule(fed)
    fed.file("/sp/d/b.dat")
    add = {"expression": "anyStorage"}
    now = [qos._monotonic()]
    monkeypatch.setattr(qos, "_monotonic", lambda: now[0])
    async with Client(app) as client:
        await done(client, "add_file_qos_requirement", file_id_or_path=PATH, **add)
        now[0] += AFTER - 100
        await done(client, "add_file_qos_requirement", file_id_or_path="/sp/d/b.dat", **add)
        now[0] += AFTER - 100
        words = {"qos_id": on_dir, "said_to_stay": "the file a.dat"}
        await done(client, "remove_qos_requirement", **words)
    assert on_dir not in fed.rules


# --- what an outside review found (design/70) -----------------------------------------------------


@pytest.mark.asyncio
async def test_without_a_session_a_directorys_rule_is_not_held(fed: Fed, app: FastMCP) -> None:
    """The rule added first could not be seen by the call that follows: nothing is refused, as with
    the server's other questions."""
    on_dir = _directory_rule(fed)
    await app.call_tool("remove_qos_requirement", {"qos_id": on_dir, "said_to_stay": "a.dat"})
    assert on_dir not in fed.rules


@pytest.mark.asyncio
async def test_the_rules_added_last_are_looked_at_first(fed: Fed, app: FastMCP) -> None:
    on_dir = _directory_rule(fed)
    others = [fed.file(f"/sp/other/{n}.dat").fid for n in range(5)]
    words = {"qos_id": on_dir, "said_to_stay": "the file a.dat"}
    add = {"expression": "anyStorage"}
    async with Client(app) as client:
        for n in range(5):
            await done(
                client, "add_file_qos_requirement", file_id_or_path=f"/sp/other/{n}.dat", **add
            )
        await done(client, "add_file_qos_requirement", file_id_or_path=PATH, **add)
        fed.requests.clear()
        await done(client, "remove_qos_requirement", **words)
    assert not [p for _, _, p in fed.requests if any(fid in p for fid in others)]


@pytest.mark.asyncio
async def test_a_leave_to_delete_is_for_the_call_that_was_refused(
    fed: Fed, clock: list[float]
) -> None:
    """A refused delete into the trash gives no leave to delete for good."""
    fid = fed.file(PATH, b"theirs").fid
    async with Client(app_at(trash.TRASH_LEVEL)) as client:
        await _in_the_way(client, *IN_THE_WAY[0])
        for_good = {"file_id_or_path": PATH, "forever": True}
        said = await refused(client, "delete_file", **for_good)
        assert said.endswith(f"{AGAIN}.") and fed.path_of(fed.nodes[fid]) == PATH
        await done(client, "delete_file", **for_good)
    assert fed.find(PATH) is None


@pytest.mark.asyncio
async def test_a_copys_mark_that_has_lapsed_is_not_blamed_for_a_later_call(
    fed: Fed, app: FastMCP, clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ONEDATA_MCP_MEMORY", "session")
    fed.file(PATH, b"theirs")
    fed.file("/sp/d/src.dat", b"mine")
    async with Client(app) as client:
        await refused(client, "copy_file", src_path="/sp/d/src.dat", dst_path=PATH)
        clock[0] += 3600
        said = await _in_the_way(client, *IN_THE_WAY[0])
        assert "in the way of your create_file call" in said
