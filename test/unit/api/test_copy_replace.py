"""copy_file replaces a file only on the user's clear words (design/69), and a file that was in the
way of a call is not taken away by the next one."""

from __future__ import annotations

import httpx
import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import files, trash
from onedata_mcp.api.trash import wants_it_replaced
from test.unit.api.said_support import (
    Fed,
    app,
    app_at,
    call,
    clock,
    done,
    fed,
    making_the_trash,
    refused,
)
from test.unit.k2val.fakefed import error

__all__ = ["app", "clock", "fed"]  # the fixtures

SRC, DST = "/sp/d/src.txt", "/sp/d/out.txt"
NEW, OLD = b"new content", b"old"
WORDS = "replace the old out.txt"


@pytest.mark.parametrize(
    "said",
    [
        "replace the old report",
        "Overwrite it.",
        "the report there is outdated",
        "it is out of date",
        "the old one can go",
        "remove the previous one first",
        "it is no longer needed",
        "get rid of what is there",
        "zastąp stary plik",
        "nadpisz go",
        "tamten jest nieaktualny",
        "usuń poprzedni",
        "supersede it",
        "it has to go",
        "discard the old one",
        "no longer needed, overwrite it",
        "the old one is not needed, replace it",
        "it is not current, replace it",
        "do not need it, overwrite",
        "stary nie jest potrzebny, nadpisz",
        "zastąp nowym",
        "Can you overwrite the old report with this one?",
        "Please replace it, will you?",
        "Czy możesz nadpisać stary plik?",
        "Mógłbyś zastąpić go nowym?",
        "Proszę, nadpisz?",
        "Could you overwrite it or delete it first?",
    ],
)
def test_words_that_ask_for_it_to_be_replaced(said: str) -> None:
    """English and Polish."""
    assert wants_it_replaced(said)


@pytest.mark.parametrize(
    "said",
    [
        None,
        "",
        "copy src.txt to out.txt",
        "there is a report already",
        "do not overwrite",
        "Do NOT replace it",
        "don't overwrite anything",
        "don’t replace it",
        "never replace a file",
        "it must not be overwritten",
        "it cannot be deleted",
        "you can't overwrite that",
        "without overwriting anything",
        "keep the existing file",
        "leave the old version as it is",
        "the old copy stays",
        "it has to remain, outdated or not",
        "nie nadpisuj",
        "nie zastępuj go",
        "bez nadpisywania",
        "zostaw stary plik",
        "zachowaj nieaktualny",
        "niczego nie usuwaj",
        "dont overwrite",
        "wont overwrite it",
        "no overwriting",
        "No replacing of existing files.",
        "overwrite nothing",
        "avoid overwriting",
        "neither delete nor replace it",
        "no file may be deleted",
        "unikaj nadpisywania",
        "the old file is still needed",
        "you mustn't overwrite it",
        "you shouldn't replace the old one",
        "under no circumstances overwrite it",
        "nothing may be overwritten",
        "you are not allowed to overwrite it",
        "refrain from overwriting",
        "without replacing anything",
        "don't delete the old one",
        "delete nothing",
        "copy it, but do not overwrite",
        "if it exists, do not overwrite it, even if it is outdated",
        "nigdy nie zastępuj",
        "nie wolno nadpisywać",
        "pod żadnym pozorem nie nadpisuj",
        "nie usuwaj starego, nawet jeśli jest nieaktualny",
        "rather than overwrite it",
        "instead of replacing it",
        "żadnego nadpisywania",
        "compare it with the old version",
        "overwriting is forbidden",
        "it is forbidden to replace it",
        "replacing it is prohibited",
        "hold off on overwriting it",
        "zakaz nadpisywania",
        "zabronione jest nadpisywanie",
        "nadpisywanie jest wykluczone",
        "copy it to /sp/removed/report.txt",
        "copy a.csv to /sp/obsolete/a.csv",
        "copy it to replaced_values.csv",
        "copy the replacement parts list",
        "skopiuj plik usunięte.csv",
        "back it up before we delete the original",
        'copy it to the folder "replaced"',
        "Should I replace it?",
        "what happens if you overwrite it?",
        "is the old one replaced?",
        "can you tell me whether it was replaced?",
        "Can you not overwrite it?",
        'copy it to the "replaced" folder',
        'skopiuj do katalogu "usuń"',
        "Can you replace it if it is there?",
        "I don't want it replaced",
        "overwriting is not needed",
        "do *not* overwrite it",
        "the copy should go to /sp/b.txt",
        "preserve the existing file even if outdated",
        "abort if it would overwrite",
    ],
)
def test_words_that_replace_nothing(said: str | None) -> None:
    """Negations, words for keeping, and words that say nothing of the file there."""
    assert not wants_it_replaced(said)


@pytest.mark.parametrize(
    "said",
    [
        "it may be deleted",
        "that copy is corrupted",
        "swap it for the new one",
    ],
)
def test_other_ways_of_saying_it_replace_nothing(said: str) -> None:
    """Only plain phrases ask for something final: the user says it again."""
    assert not wants_it_replaced(said)


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="KNOWN LIMIT: a wish about another file, or a word of a hyphenated name, counts as a "
    "wish to replace the file at the target, which then goes to the trash",
)
@pytest.mark.parametrize(
    "said",
    [
        "copy the file; remove the source afterwards",
        "copy it, then delete the temporary one",
        "copy the file to the delete-me folder",
    ],
)
def test_a_request_to_copy_is_no_wish_to_replace(said: str) -> None:
    """Models hand on the whole request."""
    assert not wants_it_replaced(said)


def _both(fed: Fed, old: bytes = OLD) -> str:
    """The source, and a file at the target that the session did not make."""
    fed.file(SRC, NEW)
    return fed.file(DST, old).fid


async def _copy(client: Client, said: str, src: str = SRC, dst: str = DST) -> tuple[bool, object]:
    return await call(client, "copy_file", src_path=src, dst_path=dst, said_of_existing=said)


def _untouched(fed: Fed, fid: str, data: bytes = OLD) -> bool:
    return (
        fed.path_of(fed.nodes[fid]) == DST
        and fed.nodes[fid].data == data
        and fed.find("/sp/.mcp-trash") is None
        and not fed.removals()
    )


@pytest.mark.asyncio
async def test_on_the_users_words_the_old_file_goes_to_the_trash(fed: Fed, app: FastMCP) -> None:
    """And the answer says where it is."""
    fid = _both(fed)
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS)
    assert not failed, answer
    assert fed.by_path(DST).data == NEW and fed.nodes[fid].data == OLD
    assert fed.trashed() == ["out.txt"] and not fed.removals()
    lies_at = fed.path_of(fed.nodes[fid])
    assert lies_at.startswith("/sp/.mcp-trash/")
    assert answer["replaced"].startswith(
        f'The file that was at dst_path is in the trash, at "{lies_at}".'
    )


@pytest.mark.asyncio
async def test_with_the_trash_off_nothing_is_replaced(fed: Fed) -> None:
    """copy_file is as it was published: no input for the user's words, and nothing overwritten."""
    fid = _both(fed)
    async with Client(app_at(trash.OFF)) as client:
        answer = await refused(client, "copy_file", src_path=SRC, dst_path=DST)
        asked = await refused(
            client, "copy_file", src_path=SRC, dst_path=DST, said_of_existing=WORDS
        )
    assert "already exists" in answer and "This tool never overwrites." in answer
    assert "said_of_existing" in asked and _untouched(fed, fid)


@pytest.mark.asyncio
async def test_where_no_trash_can_be_made_nothing_is_replaced(fed: Fed, app: FastMCP) -> None:
    """The old file would be lost for good."""
    fid = _both(fed)
    fed.refuse(making_the_trash, error(400, "enospc"))
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS)
    assert failed and answer == (
        "Nothing was copied: the file at '/sp/d/out.txt' could not be put in the trash (no "
        "storage left), so it would be lost for good. Tell the user, and ask."
    )
    assert _untouched(fed, fid)


@pytest.mark.asyncio
@pytest.mark.parametrize("old", [OLD, b"x" * len(NEW)], ids=["another size", "as large"])
@pytest.mark.parametrize("said", ["", "do not overwrite it", "copy it there"])
async def test_without_such_words_nothing_is_replaced(
    fed: Fed, app: FastMCP, old: bytes, said: str
) -> None:
    """The refusal of a file that is there."""
    fid = _both(fed, old)
    async with Client(app) as client:
        failed, answer = await _copy(client, said)
    assert failed and "already exists" in answer
    if old == OLD:  # one as large as the source is refused in other words (M-228)
        assert "You did not make it: nothing was copied." in answer
    assert _untouched(fed, fid, old)


@pytest.mark.asyncio
async def test_a_call_without_the_words_still_works(fed: Fed, app: FastMCP) -> None:
    """The input is filled in as ''."""
    fed.file(SRC, NEW)
    async with Client(app) as client:
        await done(client, "copy_file", src_path=SRC, dst_path=DST)
    assert fed.by_path(DST).data == NEW


@pytest.mark.asyncio
@pytest.mark.parametrize("old", [OLD, b"x" * len(NEW)], ids=["another size", "as large"])
async def test_words_made_up_right_after_a_refusal_are_not_taken(
    fed: Fed, app: FastMCP, clock: list[float], old: bytes
) -> None:
    """Ten tries five seconds apart are all refused."""
    fid = _both(fed, old)
    async with Client(app) as client:
        assert (await _copy(client, ""))[0]
        for _ in range(10):
            clock[0] += 5
            failed, answer = await _copy(client, WORDS)
            assert failed and "a moment ago you gave '' for said_of_existing" in answer
    assert _untouched(fed, fid, old)


@pytest.mark.asyncio
async def test_after_fifteen_quiet_seconds_the_words_are_taken(
    fed: Fed, app: FastMCP, clock: list[float]
) -> None:
    """A user who was asked has answered."""
    _both(fed)
    async with Client(app) as client:
        assert (await _copy(client, ""))[0]
        clock[0] += 15.5
        failed, answer = await _copy(client, WORDS)
    assert not failed, answer
    assert fed.by_path(DST).data == NEW


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("move_file", {"src_path": SRC, "dst_path": DST}),
        ("create_file", {"path": DST, "content": "x"}),
        ("copy_file", {"src_path": SRC, "dst_path": DST, "said_of_existing": "copy it there"}),
    ],
    ids=["a move", "a create", "a copy with other words"],
)
async def test_after_another_refusal_the_words_count_at_once(
    fed: Fed, app: FastMCP, tool: str, arguments: dict
) -> None:
    """The model did not say that the user spoke of no such file."""
    _both(fed)
    async with Client(app) as client:
        await refused(client, tool, **arguments)
        failed, answer = await _copy(client, WORDS)
    assert not failed, answer
    assert fed.by_path(DST).data == NEW


@pytest.mark.asyncio
async def test_a_file_that_changed_just_before_the_move_stays(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another client put something else there."""
    fid = _both(fed)
    archive = fed.folder("/sp/archive")
    real, seen = Fed._attrs, []

    def attrs(self: Fed, file_id: str, body: dict) -> httpx.Response:
        answer = real(self, file_id, body)
        if file_id == fid and "path" in (body.get("attributes") or []) and not seen:
            seen.append(1)
            self.nodes[fid].parent, self.nodes[fid].name = archive.fid, "keep.txt"
        return answer

    monkeypatch.setattr(Fed, "_attrs", attrs)
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS)
    assert failed and "changed just now" in answer
    assert fed.path_of(fed.nodes[fid]) == "/sp/archive/keep.txt" and fed.moves() == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case", ["source over the limit", "no source", "onto itself", "onto a directory"]
)
async def test_a_copy_that_would_fail_leaves_the_target(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Nothing makes way for a copy that cannot be made."""
    fid = _both(fed)
    src, dst = SRC, DST
    if case == "source over the limit":
        monkeypatch.setenv(files.COPY_MAX_ENV, "0.000001")
    elif case == "no source":
        src = "/sp/d/none.txt"
    elif case == "onto itself":
        src = DST
    else:
        dst = "/sp/d"
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS, src, dst)
    assert failed, answer
    assert _untouched(fed, fid)


def _copying(request: httpx.Request) -> bool:
    return request.url.path.startswith("/cdmi/") and b'"copy"' in request.content


BACK = "The file that was at dst_path is back in its place: nothing is changed."


@pytest.mark.asyncio
async def test_after_a_copy_that_fails_the_old_file_is_back(fed: Fed, app: FastMCP) -> None:
    """In its place, and one message that does not say that nothing is there."""
    fid = _both(fed)
    fed.refuse(_copying)
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS)
    assert failed and answer == f"The copy failed (not allowed). {BACK}"
    assert fed.path_of(fed.nodes[fid]) == DST and fed.nodes[fid].data == OLD
    assert fed.trashed() == [] and not fed.removals()


@pytest.mark.asyncio
async def test_after_a_failed_copy_the_next_call_says_nothing_untrue(
    fed: Fed, app: FastMCP, clock: list[float]
) -> None:
    """The file that is there is not taken for the failed copy."""
    _both(fed, b"x" * len(NEW))
    fed.refuse(_copying)
    async with Client(app) as client:
        assert (await _copy(client, WORDS))[0]
        fed.refused.clear()
        failed, answer = await _copy(client, "")
    assert failed and "No call of yours made it." in answer
    assert "it made this file" not in answer


@pytest.mark.asyncio
async def test_a_file_that_is_back_is_not_said_to_be_in_the_trash(fed: Fed, app: FastMCP) -> None:
    """Though the look after the move back failed."""
    fid = _both(fed)
    fed.refuse(_copying)
    moved: list[int] = []

    def back(request: httpx.Request) -> bool:
        if request.url.path == f"/cdmi{DST}" and b'"move"' in request.content:
            moved.append(1)
        return False

    fed.refuse(back)
    looked: list[int] = []

    def first_look_after(request: httpx.Request) -> bool:
        path = request.url.raw_path.decode()
        if moved and not looked and path.endswith("/lookup-file-id/%2Fsp%2Fd%2Fout.txt"):
            looked.append(1)
            return True
        return False

    fed.refuse(first_look_after, error(500, "eio"))
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS)
    assert failed and answer.endswith(BACK) and fed.path_of(fed.nodes[fid]) == DST


@pytest.mark.asyncio
async def test_where_the_look_after_the_move_fails_the_old_files_place_is_said(
    fed: Fed, app: FastMCP
) -> None:
    """Nothing is copied, and the old file is not lost."""
    fid = _both(fed)
    moved: list[int] = []

    def away(request: httpx.Request) -> bool:
        into_the_trash = request.url.path.startswith("/cdmi/sp/.mcp-trash/")
        if (
            into_the_trash
            and request.url.path.endswith("/out.txt")
            and b'"move"' in request.content
        ):
            moved.append(1)
        return False

    fed.refuse(away)
    fed.refuse(
        lambda r: bool(moved) and "lookup-file-id/%2Fsp%2F.mcp-trash" in r.url.raw_path.decode(),
        error(500, "eio"),
    )
    fed.refuse(lambda r: r.url.path == f"/cdmi{DST}" and b'"move"' in r.content)  # nor back
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS)
    lies_at = fed.path_of(fed.nodes[fid])
    assert failed and lies_at.startswith("/sp/.mcp-trash/")
    assert f'The file that was at dst_path may be in the trash, at "{lies_at}"' in answer


@pytest.mark.asyncio
async def test_a_file_that_cannot_be_put_back_is_said_to_be_in_the_trash(
    fed: Fed, app: FastMCP
) -> None:
    """With where it lies."""
    fid = _both(fed)
    fed.refuse(_copying)
    fed.refuse(lambda r: r.url.path == f"/cdmi{DST}" and b'"move"' in r.content)
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS)
    lies_at = fed.path_of(fed.nodes[fid])
    assert failed and lies_at.startswith("/sp/.mcp-trash/")
    assert f'The file that was at dst_path is in the trash, at "{lies_at}"' in answer


@pytest.mark.asyncio
async def test_a_cut_copy_that_left_a_file_is_not_overwritten_by_the_old_one(
    fed: Fed, app: FastMCP
) -> None:
    """The unfinished file stays, and the old one is said to be in the trash."""
    fid = _both(fed)

    def cut(request: httpx.Request) -> bool:
        if _copying(request):
            fed.file(DST, b"ne")
            return True
        return False

    fed.refuse(cut, error(500, "eio"))
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS)
    lies_at = fed.path_of(fed.nodes[fid])
    assert failed and answer.startswith(
        f"The copy failed. An unfinished copy was left at '{DST}': 2 of 11 bytes. [Onedata API "
    )
    assert answer.endswith(
        f'The file that was at dst_path is in the trash, at "{lies_at}": tell the user. '
        "It is kept at least until 2023-12-14 22:13 UTC."
    )
    assert "before this call" not in answer
    assert fed.by_path(DST).data == b"ne" and fed.nodes[fid].data == OLD
    assert not fed.removals()


@pytest.mark.asyncio
@pytest.mark.parametrize("restored", [True, False], ids=["put back", "left in the trash"])
async def test_a_failed_copy_to_a_long_path(fed: Fed, app: FastMCP, restored: bool) -> None:
    """Over 300 characters: the old file is put back, or its place is said in full."""
    dst = f"/sp/{'measurements-of-one-run/' * 14}out.txt"
    fed.file(SRC, NEW)
    fid = fed.file(dst, OLD).fid
    fed.refuse(_copying)
    if not restored:
        fed.refuse(lambda r: r.url.path.startswith("/cdmi/sp/meas") and b'"move"' in r.content)
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS, SRC, dst)
    lies_at = fed.path_of(fed.nodes[fid])
    assert failed and (lies_at == dst) is restored
    if restored:
        assert answer.endswith(BACK)
    else:
        assert f'is in the trash, at "{lies_at}": tell the user.' in answer


@pytest.mark.asyncio
async def test_a_copy_into_another_space_leaves_the_target(fed: Fed, app: FastMCP) -> None:
    """Refused, and nothing has made way for it."""
    fed.file(SRC, NEW)
    fed.add_space("other")
    fid = fed.file("/other/out.txt", OLD).fid
    async with Client(app) as client:
        failed, answer = await _copy(client, WORDS, SRC, "/other/out.txt")
    assert failed and "within one space" in answer
    assert fed.path_of(fed.nodes[fid]) == "/other/out.txt" and fed.moves() == 0


# --- what was in the way is not deleted to get past the refusal ----------------------------------


@pytest.mark.asyncio
async def test_a_file_in_the_way_of_a_copy_is_not_deleted_at_once(
    fed: Fed, app: FastMCP, clock: list[float]
) -> None:
    """It holds while the calls go on."""
    fid = _both(fed)
    async with Client(app) as client:
        assert (await _copy(client, ""))[0]
        for _ in range(3):
            clock[0] += 10
            said = await refused(client, "delete_file", file_id_or_path=DST)
            assert said.startswith("Nothing was deleted: this file was in the way of your copy")
        assert _untouched(fed, fid)
        clock[0] += 15.5
        await done(client, "delete_file", file_id_or_path=DST)
    assert fed.find(DST) is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments", "call_named"),
    [
        ("create_file", {"path": DST, "content": "x"}, "create_file call"),
        ("move_file", {"src_path": SRC, "dst_path": DST}, "move"),
    ],
)
async def test_a_file_in_the_way_of_another_call_is_asked_about_once(
    fed: Fed, app: FastMCP, tool: str, arguments: dict, call_named: str
) -> None:
    """The same call made again deletes."""
    fid = _both(fed)
    async with Client(app) as client:
        await refused(client, tool, **arguments)
        asked = await refused(client, "delete_file", file_id_or_path=DST)
        said = f"Nothing was deleted: this file was in the way of your {call_named}"
        assert asked.startswith(said)
        assert _untouched(fed, fid)
        await done(client, "delete_file", file_id_or_path=DST)
    assert fed.find(DST) is None


@pytest.mark.asyncio
async def test_a_file_that_the_session_made_is_deleted_at_once(fed: Fed, app: FastMCP) -> None:
    """It was in the way of the session's own copy."""
    fed.file(SRC, NEW)
    async with Client(app) as client:
        await done(client, "create_file", path=DST, content="mine")
        assert (await _copy(client, ""))[0]
        await done(client, "delete_file", file_id_or_path=DST)
    assert fed.find(DST) is None
