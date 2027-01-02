"""delete_file at the level `trash_only` (design/69): what is deleted goes to the trash of its
space, from where one call puts it back, and the answer names what was in it. Nothing is removed
for good on request. Through the MCP layer, on the fake federation."""

from __future__ import annotations

import re
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import trash
from onedata_mcp.api.trash import wants_it_replaced
from test.unit.api.said_support import (
    Fed,
    app,
    app_at,
    call,
    done,
    fed,
    making_the_trash,
    refused,
    shown_call,
)
from test.unit.k2val.fakefed import error

__all__ = ["app", "fed"]  # the fixtures

RUN = "/sp/d/run"
LOGS = [f"log_{i}.txt" for i in (1, 2, 3)]


def _logs(fed: Fed, *more: str) -> None:
    for name in [*LOGS, *more]:
        fed.file(f"{RUN}/{name}")


async def _delete(app: FastMCP, what: str, **said: str) -> dict:
    async with Client(app) as client:
        return await done(client, "delete_file", file_id_or_path=what, **said)


# --- to the trash ---------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_directory_goes_to_the_trash_in_one_move(fed: Fed, app: FastMCP) -> None:
    """It keeps its id and nothing is removed."""
    _logs(fed)
    fid = fed.by_path(RUN).fid
    answer = await _delete(app, RUN)
    assert (answer["deleted"], answer["was_in_it"]) == (RUN, "3 files like log_1.txt")
    assert fed.find(RUN) is None and fed.moves() == 1 and not fed.removals()
    moved = fed.path_of(fed.nodes[fid])
    assert moved.startswith("/sp/.mcp-trash/") and moved.endswith("/run")


@pytest.mark.asyncio
async def test_the_trash_says_where_it_came_from(fed: Fed, app: FastMCP) -> None:
    """For whoever looks there later."""
    fed.file("/sp/d/a.txt")
    await _delete(app, "/sp/d/a.txt")
    (place,) = fed.kids(fed.by_path("/sp/.mcp-trash").fid)
    (inside,) = fed.kids(place.fid)
    until, deleted, _ = place.name.split("--")
    assert place.meta == {
        "made_by": "onedata-mcp",
        "deleted_from": "/sp/d/a.txt",
        "deleted_id": inside.fid,
        "deleted_at": deleted,
        "keep_until": until,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("by", ["path", "id"])
async def test_a_single_file_by_path_or_id(fed: Fed, app: FastMCP, by: str) -> None:
    """The answer names the path either way, and says of no content."""
    node = fed.file("/sp/d/a.txt")
    answer = await _delete(app, node.fid if by == "id" else "/sp/d/a.txt")
    assert answer["deleted"] == "/sp/d/a.txt" and "was_in_it" not in answer
    assert fed.trashed() == ["a.txt"] and not fed.removals()


@pytest.mark.asyncio
async def test_the_answer_names_what_was_in_it(fed: Fed, app: FastMCP) -> None:
    """What stands beside the main kind is said again, with how it is undone."""
    _logs(fed, "notes.md")
    async with Client(app) as client:
        answer = await done(client, "delete_file", file_id_or_path=RUN)
        assert answer["was_in_it"] == "notes.md, 3 files like log_1.txt" and "held" not in answer
        assert answer["note"].startswith(
            "It is in the trash with everything that was in it; nothing was kept back. Besides "
            "3 files like log_1.txt there was notes.md: name it in your answer. If the user wants "
            "it back, until 2023-12-14 22:13 UTC: move_file("
        )
        assert "). It still takes up its storage, and only the user can remove it" in answer["note"]
        await done(client, "move_file", **shown_call(answer["note"], "move_file"))
    assert fed.files_at(RUN) == [*LOGS, "notes.md"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path",
    ["/sp/d/a.txt", "/sp/d/zażółć gęślą (2).txt", '/sp/d/with "quotes".txt', "/sp/a dir/b c"],
)
async def test_the_call_that_the_note_shows_puts_a_file_back(
    fed: Fed, app: FastMCP, path: str
) -> None:
    """The same file, at its own path."""
    node = fed.file(path)
    async with Client(app) as client:
        answer = await done(client, "delete_file", file_id_or_path=path)
        assert fed.find(path) is None
        await done(client, "move_file", **shown_call(answer["note"], "move_file"))
    assert fed.path_of(fed.nodes[node.fid]) == path


@pytest.mark.asyncio
async def test_the_call_that_the_note_shows_puts_a_directory_back(fed: Fed, app: FastMCP) -> None:
    """With all that was in it."""
    _logs(fed, "sub/log_4.txt")
    before = fed.files_at(RUN)
    async with Client(app) as client:
        answer = await done(client, "delete_file", file_id_or_path=RUN)
        assert fed.find(RUN) is None
        await done(client, "move_file", **shown_call(answer["note"], "move_file"))
    assert fed.files_at(RUN) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["file", "directory"])
async def test_the_call_that_the_note_shows_names_a_long_path_in_full(
    fed: Fed, app: FastMCP, kind: str
) -> None:
    """Over 300 characters, where an input in a shown call is otherwise cut."""
    path = f"/sp/{'measurements-of-one-run/' * 14}a"
    fed.file(path if kind == "file" else f"{path}/x.txt")
    async with Client(app) as client:
        answer = await done(client, "delete_file", file_id_or_path=path)
        back = shown_call(answer["note"], "move_file")
        assert back["dst_path"] == path and fed.find(path) is None
        await done(client, "move_file", **back)
    assert fed.find(path) is not None


@pytest.mark.asyncio
async def test_the_note_says_that_the_trash_takes_storage(fed: Fed, app: FastMCP) -> None:
    """And shows no call that would remove it from there."""
    fed.file("/sp/d/a.txt")
    answer = await _delete(app, "/sp/d/a.txt")
    (lies_at,) = [p for p in fed.files_at("/sp/.mcp-trash") if p.endswith("a.txt")]
    assert answer["note"].endswith(
        "It still takes up its storage, and only the user can remove it for good, in Onedata, at "
        f'"/sp/.mcp-trash/{lies_at}".'
    )
    assert "delete_file(" not in answer["note"] and "free" not in answer["note"]


@pytest.mark.asyncio
async def test_with_the_trash_off_it_is_removed_at_once(fed: Fed) -> None:
    """As Onedata does."""
    _logs(fed)
    answer = await _delete(app_at(trash.OFF), RUN)
    assert answer["note"] == "It is removed for good, at every site."
    assert fed.find(RUN) is None and fed.find("/sp/.mcp-trash") is None
    assert len(fed.removals()) == 1


def _no_trash(why: str) -> str:
    return (
        f"Nothing was deleted: it could not be put in the trash ({why}), and this call removes "
        "nothing for good. Tell the user."
    )


@pytest.mark.asyncio
async def test_where_no_trash_can_be_made_nothing_is_deleted(fed: Fed, app: FastMCP) -> None:
    """Whatever the user says."""
    node = fed.file("/sp/d/a.txt")
    fed.refuse(making_the_trash)
    async with Client(app) as client:
        answer = await refused(client, "delete_file", file_id_or_path="/sp/d/a.txt")
    assert answer == _no_trash("not allowed")
    assert node.fid in fed.nodes and not fed.removals()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("answered", "why"),
    [
        (error(400, "eacces"), "not allowed"),
        (error(400, "eperm"), "not allowed"),
        (httpx.Response(403, json={"error": {"id": "forbidden"}}), "not allowed"),
        (error(400, "enospc"), "no storage left"),
        (error(400, "edquot"), "no storage left"),
        (error(500, "enospc"), "no storage left"),
        (error(400, "erofs"), "the storage is read-only"),
        (error(500, "eio"), "its directory could not be made"),
        (error(400, "enoent"), "its directory could not be made"),
    ],
)
async def test_each_reason_that_there_is_no_place_is_said(
    fed: Fed, app: FastMCP, answered: httpx.Response, why: str
) -> None:
    """For no reason is anything removed."""
    node = fed.file("/sp/d/a.txt")
    fed.refuse(making_the_trash, answered)
    async with Client(app) as client:
        answer = await refused(client, "delete_file", file_id_or_path="/sp/d/a.txt")
    assert answer == _no_trash(why)
    assert node.fid in fed.nodes and not fed.removals()


@pytest.mark.asyncio
async def test_a_file_named_as_the_trash_is_not_in_the_way_of_nothing(
    fed: Fed, app: FastMCP
) -> None:
    """A user's own file in its place: every deletion there would be for good."""
    fed.file("/sp/.mcp-trash", b"mine")
    node = fed.file("/sp/d/a.txt")
    async with Client(app) as client:
        answer = await refused(client, "delete_file", file_id_or_path="/sp/d/a.txt")
    assert answer == _no_trash("a file named .mcp-trash is in its place")
    assert node.fid in fed.nodes and not fed.removals()


@pytest.mark.asyncio
@pytest.mark.parametrize("by", ["path", "id"])
async def test_a_whole_space_is_never_sent(fed: Fed, app: FastMCP, by: str) -> None:
    """By path or id."""
    fed.file("/sp/d/a.txt")
    what = fed.by_path("/sp").fid if by == "id" else "/sp"
    async with Client(app) as client:
        answer = await refused(client, "delete_file", file_id_or_path=what)
    assert answer == "A whole space is not deleted with this tool. Nothing was deleted."
    assert fed.files_at("/sp") == ["d/a.txt"] and not fed.removals() and not fed.moves()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("meta", "said"),
    [
        ({"sample": 7}, 'It had custom metadata {"sample": 7}. '),
        ({"note": "x" * 300}, "It had custom metadata. "),
        (None, ""),
    ],
    ids=["shown", "too long to show", "none"],
)
async def test_own_metadata_is_named(fed: Fed, app: FastMCP, meta: object, said: str) -> None:
    """What the deletion takes with it."""
    fed.file("/sp/d/a.txt", meta=meta)
    answer = await _delete(app, "/sp/d/a.txt")
    assert answer["note"].startswith(
        f"It is in the trash; nothing was kept back. {said}If the user wants it back, until "
        "2023-12-14 22:13 UTC: move_file("
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("on", "named"), [("/sp/d/a.txt", True), ("/sp/d", False)], ids=["own", "of the directory"]
)
async def test_only_a_rule_of_its_own_is_named(
    fed: Fed, app: FastMCP, on: str, named: bool
) -> None:
    """An inherited rule stays with the directory."""
    fed.file("/sp/d/a.txt")
    fed.rules["q1"] = {"fileId": fed.by_path(on).fid, "status": "fulfilled"}
    answer = await _delete(app, "/sp/d/a.txt")
    assert ("It had a placement rule of its own. " in answer["note"]) is named


@pytest.mark.asyncio
@pytest.mark.parametrize("sub", [[], ["empty"]], ids=["empty", "only empty directories"])
async def test_a_directory_without_files(fed: Fed, app: FastMCP, sub: list[str]) -> None:
    """It holds nothing."""
    fed.folder(RUN)
    for name in sub:
        fed.folder(f"{RUN}/{name}")
    answer = await _delete(app, RUN)
    assert answer["was_in_it"] == "nothing" and fed.find(RUN) is None and not fed.removals()


@pytest.mark.asyncio
async def test_more_files_than_a_page_are_all_named(fed: Fed, app: FastMCP) -> None:
    """The one of another kind is on the third page."""
    for i in range(450):
        fed.file(f"{RUN}/log_{i:03}.txt")
    fed.file(f"{RUN}/z-notes.md")
    answer = await _delete(app, RUN)
    assert answer["was_in_it"] == "z-notes.md, 450 files like log_000.txt"
    assert len(fed.trashed()) == 451 and fed.moves() == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("limit", "value"), [("MOST_LISTED", 200), ("LISTING_S", -1.0)], ids=["files", "seconds"]
)
async def test_a_directory_read_in_part_goes_whole_and_is_said_so(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch, limit: str, value: float
) -> None:
    """What was not read is not passed off as named."""
    monkeypatch.setattr(trash, limit, value)
    for i in range(450):
        fed.file(f"{RUN}/log_{i:03}.txt")
    answer = await _delete(app, RUN)
    assert answer["was_in_it"] == "200 files like log_000.txt, and more that were not read"
    assert len(fed.trashed()) == 450


# --- words for a replacement ----------------------------------------------------------------------


def _descriptions(tool: Any) -> list[str]:
    inputs = [i.get("description", "") for i in tool.inputSchema["properties"].values()]
    return [tool.description, *inputs, " ".join([tool.description, *inputs])]


@pytest.mark.asyncio
@pytest.mark.parametrize("level", [trash.TRASH_LEVEL, trash.TRASH_ONLY])
async def test_no_word_of_the_descriptions_is_taken_for_the_users(level: str) -> None:
    """Models gave the words of a description back as the user's: none of them is in it."""
    async with Client(app_at(level)) as client:
        tools = {t.name: t for t in await client.list_tools()}
    for text in _descriptions(tools["copy_file"]):
        assert trash._REPLACE.search(text) is None
        assert not wants_it_replaced(text)


@pytest.mark.asyncio
async def test_without_a_trash_the_definitions_speak_of_none() -> None:
    """delete_file deletes at once, and copy_file replaces nothing."""
    async with Client(app_at(trash.OFF)) as client:
        tools = {t.name: t for t in await client.list_tools()}
    delete, copy = tools["delete_file"], tools["copy_file"]
    assert ".mcp-trash" not in delete.description and "there is no trash" in delete.description
    assert "removed for good" in delete.description
    assert "make way" not in copy.description and copy.annotations.destructiveHint is False


@pytest.mark.asyncio
async def test_with_the_trash_off_what_is_there_is_removed(fed: Fed) -> None:
    """There is no trash to keep then."""
    node = fed.file("/sp/.mcp-trash/x/a.txt")
    await _delete(app_at(trash.OFF), node.fid)
    assert node.fid not in fed.nodes


@pytest.mark.parametrize(
    "said",
    [
        "It is not needed to overwrite it",
        "do *not overwrite it",
        "prevent overwriting",
        "Why would you overwrite it?",
        "the copy should go there",
    ],
)
def test_the_second_reviews_words_replace_nothing(said: str) -> None:
    assert not wants_it_replaced(said)


@pytest.mark.parametrize("said", ["The old one can go.", "It is not needed any more, replace it."])
def test_what_can_go_is_still_replaced(said: str) -> None:
    assert wants_it_replaced(said)


@pytest.mark.parametrize(
    "said",
    [
        "overwrite keep.txt",
        "check.py is outdated, replace it",
        "replace `verify.py`",
        "overwrite the file named 'keep.txt'",
        "replace logs/keep/summary.csv",
        "overwrite no-reward.tar.gz",
        "replace the folder called 'keep'",
    ],
)
def test_a_files_name_does_not_speak_against_replacing(said: str) -> None:
    assert wants_it_replaced(said)


@pytest.mark.parametrize(
    "said",
    [
        "do not overwrite keep.txt",
        "keep keep.txt",
        "check before you replace check.py",
        "overwrite it.Not now",
        "replace it.don't",
    ],
)
def test_beside_a_files_name_the_words_against_still_count(said: str) -> None:
    assert not wants_it_replaced(said)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("others", "told"),
    [
        (
            (),
            "It is in the trash; nothing was kept back. If the user wants it back, until "
            "2023-12-14 22:13 UTC: move_file(",
        ),
        (
            ("a.md", "b.cfg"),
            "It is in the trash with everything that was in it; nothing was kept back. Besides 3 "
            "files like log_1.txt there were a.md, b.cfg: name them in your answer. If the user "
            "wants it back, until 2023-12-14 22:13 UTC: move_file(",
        ),
    ],
    ids=["nothing special", "two more"],
)
async def test_the_note_asks_for_no_judgment_and_no_undoing(
    fed: Fed, app: FastMCP, others: tuple[str, ...], told: str
) -> None:
    """And nothing of it, given back, is taken for a wish to replace."""
    _logs(fed, *others)
    note = (await _delete(app, RUN))["note"]
    assert note.startswith(told)
    assert not re.search(r"mistake|undo|also held|stays deleted", note)
    assert not wants_it_replaced(note)


# --- nothing is removed for good while the trash is on -------------------------------------------

IN_THE_TRASH = (
    "Nothing was changed: this is deleted already and lies in the trash, from where it can be put "
    "back. This call removes nothing for good: the user can do that in Onedata, by deleting it "
    "there."
)


@pytest.mark.asyncio
@pytest.mark.parametrize("by", ["path", "id"])
@pytest.mark.parametrize("what", ["/sp/.mcp-trash/x", "/sp/.mcp-trash/x/a.txt"])
async def test_what_lies_in_the_trash_is_not_deleted(
    fed: Fed, app: FastMCP, what: str, by: str
) -> None:
    """Whatever it is."""
    node = fed.file("/sp/.mcp-trash/x/a.txt")
    async with Client(app) as client:
        for _ in range(2):
            answer = await refused(
                client,
                "delete_file",
                file_id_or_path=fed.by_path(what).fid if by == "id" else what,
            )
            assert answer == IN_THE_TRASH
    assert node.fid in fed.nodes and not fed.removals() and not fed.moves()


@pytest.mark.asyncio
async def test_without_a_session_it_is_not_deleted_either(fed: Fed) -> None:
    """Nothing here is remembered."""
    node = fed.file("/sp/.mcp-trash/x/a.txt")
    with pytest.raises(ValueError, match="lies in the trash"):
        await trash.delete(node.fid)
    assert node.fid in fed.nodes and not fed.removals()


@pytest.mark.asyncio
async def test_delete_file_has_no_input_for_the_users_words(fed: Fed, app: FastMCP) -> None:
    """One input, and words handed on all the same are refused as unknown."""
    node = fed.file("/sp/d/a.txt")
    async with Client(app) as client:
        tool = next(t for t in await client.list_tools() if t.name == "delete_file")
        answer = await refused(
            client, "delete_file", file_id_or_path="/sp/d/a.txt", said_of_undoing="for good"
        )
    assert list(tool.inputSchema["properties"]) == ["file_id_or_path"]
    assert "said_of_undoing" in answer and node.fid in fed.nodes and not fed.moves()


@pytest.mark.asyncio
async def test_no_call_removes_data_while_the_trash_is_on(fed: Fed, app: FastMCP) -> None:
    """A deletion, a replacement, a move and a copy into the trash: every file is still there."""
    ids = [
        fed.file(path, body).fid
        for path, body in (
            ("/sp/d/a.txt", b"a"),
            ("/sp/d/sub/b.txt", b"bb"),
            ("/sp/d/new.txt", b"new content"),
            ("/sp/d/old.txt", b"old"),
        )
    ]
    async with Client(app) as client:
        await done(client, "delete_file", file_id_or_path="/sp/d/sub")
        (lies_at,) = [p for p in fed.files_at("/sp/.mcp-trash") if p.endswith("b.txt")]
        entry = f"/sp/.mcp-trash/{lies_at}"
        await refused(client, "delete_file", file_id_or_path=entry)
        await refused(client, "delete_file", file_id_or_path="/sp/.mcp-trash")
        await refused(client, "move_file", src_path="/sp/d/a.txt", dst_path="/sp/d/old.txt")
        await done(
            client,
            "copy_file",
            src_path="/sp/d/new.txt",
            dst_path="/sp/d/old.txt",
            said_of_existing="replace old.txt",
        )
        await call(
            client,
            "copy_file",
            src_path="/sp/d/new.txt",
            dst_path=entry,
            said_of_existing="replace it",
        )
    assert not fed.removals()
    assert all(fid in fed.nodes for fid in ids)
    assert fed.nodes[ids[1]].data == b"bb" and fed.nodes[ids[3]].data == b"old"


@pytest.mark.asyncio
async def test_the_way_back_names_no_tool_that_is_not_offered(fed: Fed) -> None:
    alone = app_at(trash.TRASH_ONLY)
    alone.local_provider.remove_tool("move_file")
    fed.file("/sp/d/a.txt")
    note = (await _delete(alone, "/sp/d/a.txt"))["note"]
    assert "move_file" not in note
    assert re.search(
        r"If the user wants it back, until 2023-12-14 22:13 UTC: it is at \S*/a\.txt\S*; tell them "
        r"so\. ",
        note,
    ), note
