"""What lets a call through after it was refused lasts ten minutes at most, whatever the memory is
set to (design/70): a longer `ONEDATA_MCP_MEMORY` does not lengthen it, a shorter one shortens it,
and with `off` no refusal asks for a second call."""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import qos
from onedata_mcp.session_memory import KEPT_S
from test.unit.api.said_support import Fed, app, call, clock, done, fed, refused

__all__ = ["app", "clock", "fed"]  # the fixtures

HERE, THERE = "vistula-dc", "nordic-marine-dc"
PATH, DIR = "/sp/d/a.dat", "/sp/d"
AFTER = int(KEPT_S) + 1
NO_MEMORY = "This server's memory is switched off"
AGAIN = "make the same call again"


def _set(monkeypatch: pytest.MonkeyPatch, to: str | None) -> None:
    if to:
        monkeypatch.setenv("ONEDATA_MCP_MEMORY", to)


# --- the question of the sites that metadata name -------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("set_to", "after", "goes"),
    [
        (None, AFTER - 2, True),
        (None, AFTER, False),
        ("4h", AFTER, False),
        ("session", AFTER, False),
        ("session", 3600, False),
        ("1m", 59, True),
        ("1m", 61, False),
    ],
)
async def test_the_same_copy_goes_through_for_ten_minutes_at_most(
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
        if goes:
            await done(client, "schedule_file_replication", **to_there)
        else:
            assert AGAIN in await refused(client, "schedule_file_replication", **to_there)
    assert len(fed.transfers) == int(goes)


@pytest.mark.asyncio
async def test_with_no_memory_the_site_question_asks_for_no_second_call(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set(monkeypatch, "off")
    fed.file(PATH, meta={"sites": HERE})
    to_there = {"file_id_or_path": PATH, "target_provider_id": THERE}
    async with Client(app) as client:
        for _ in range(2):
            said = await refused(client, "schedule_file_replication", **to_there)
            assert AGAIN not in said and NO_MEMORY in said
    assert not fed.transfers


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
        (None, AFTER - 2, True),
        ("4h", AFTER - 2, True),
        ("4h", AFTER, False),
        ("session", AFTER, False),
        ("session", 3600, False),
        ("1m", 59, True),
        ("1m", 61, False),
    ],
)
async def test_the_same_delete_goes_through_for_ten_minutes_at_most(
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
async def test_a_new_refusal_for_the_file_takes_the_leave_away(
    fed: Fed, app: FastMCP, clock: list[float]
) -> None:
    fed.file(PATH, b"theirs")
    async with Client(app) as client:
        await _in_the_way(client, *IN_THE_WAY[0])
        await refused(client, "create_file", path=PATH, content="x")
        assert (await refused(client, "delete_file", file_id_or_path=PATH)).endswith(f"{AGAIN}.")


@pytest.mark.asyncio
async def test_with_no_memory_the_refused_delete_asks_for_no_second_call(
    fed: Fed, app: FastMCP, clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The guard is kept in mind all the same, for the ten minutes of the default."""
    _set(monkeypatch, "off")
    fed.file(PATH, b"theirs")
    async with Client(app) as client:
        await refused(client, "create_file", path=PATH, content="x")
        for _ in range(2):
            said = await refused(client, "delete_file", file_id_or_path=PATH)
            assert AGAIN not in said and NO_MEMORY in said
        clock[0] += AFTER
        await done(client, "delete_file", file_id_or_path=PATH)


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
        ("off", 0, False),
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
            failed, said = await call(client, "remove_qos_requirement", **words)
            assert failed and (NO_MEMORY in said) == (set_to == "off")
    assert (on_dir not in fed.rules) == goes
