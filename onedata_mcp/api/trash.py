"""delete_file and its trash (design/69). How much is kept is for whoever runs the server to set, by
ONEDATA_MCP_DELETE_PROTECTION: how far a model is trusted differs from user to user.

- `off` (the default): delete_file deletes for good. There is no trash.
- `trash`: what is deleted is moved to the trash of its space; `forever` removes it for good.
- `trash_only`: it is moved to the trash, and no call removes it on request.

In the trash each deletion has a folder of its own,
`/<space>/.mcp-trash/<until>--<deleted>--<8 hex>`, with the thing in it and, as JSON metadata, where
it came from. ONEDATA_MCP_TRASH_KEEP says how long it is kept; a server with a trash removes such
folders that are past their date when it deletes something (`empty_expired`). Every time is
Onedata's, never this host's. Onedata makes the move in one step at every site: the id, the
metadata, the shares and the rules set on what is moved stay with it.

The protection is a setting of this server, not of the space: another server on the same space, or
one with `off`, deletes whatever its token allows."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import secrets
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any

from onedata_mcp import tool_call
from onedata_mcp.api import files, lost_writes
from onedata_mcp.session_memory import SessionMemory
from onedata_mcp.utils import OnedataApiError, OnedataError

logger = logging.getLogger(__name__)

TRASH = files.TRASH
LEVEL_ENV = "ONEDATA_MCP_DELETE_PROTECTION"
KEEP_ENV = "ONEDATA_MCP_TRASH_KEEP"
OFF, TRASH_LEVEL, TRASH_ONLY = "off", "trash", "trash_only"
LEVELS = (OFF, TRASH_LEVEL, TRASH_ONLY)
DEFAULT_LEVEL, DEFAULT_KEEP = OFF, "30d"
MOST_KEEP = timedelta(days=36500)
MADE_BY = "onedata-mcp"  # in the record of a folder of the trash
NEVER = "never"  # in place of the end date of what is kept until a user removes it
MOST_EMPTIED, EMPTY_S = 10, 5.0  # folders that one call removes at most, and the time it may take
GRACE_S = 3600  # a folder goes only when its end date is this long past
CHANGED_S = 60  # what was changed later than this after its deletion stays
PAGE, MOST_LISTED = 200, 1000  # what is read to say what a directory holds
LISTING_S, LISTING_OFF_S = 10.0, 5.0  # and for how long; with no trash the deletion waits less
MOST_NAMED = 8  # kinds of files that an answer names
METADATA_SHOWN = 200  # characters
_READS = ("fileId", "type", "path", "size", "hasCustomMetadata", "effQosInheritancePath")


def delete_protection(environ: Mapping[str, str] | None = None) -> str:
    """The level that ONEDATA_MCP_DELETE_PROTECTION sets; ValueError for any other value."""
    env = os.environ if environ is None else environ
    level = env.get(LEVEL_ENV, "").strip().lower() or DEFAULT_LEVEL
    if level not in LEVELS:
        raise ValueError(f"{LEVEL_ENV} must be off, trash or trash_only; it is {env[LEVEL_ENV]!r}.")
    return level


@dataclass(frozen=True)
class Protection:
    """What a server does with what is deleted, read when its tools are registered."""

    level: str = DEFAULT_LEVEL
    keep: timedelta | None = timedelta(days=30)  # in the trash; None: nothing is ever emptied


def protection(environ: Mapping[str, str] | None = None) -> Protection:
    """The settings; ValueError with what a value may be."""
    env = os.environ if environ is None else environ
    level = delete_protection(env)
    text = env.get(KEEP_ENV, "").strip().lower() or DEFAULT_KEEP
    if text == NEVER:
        return Protection(level, None)
    found = re.fullmatch(r"([1-9][0-9]{0,6})([hd])", text)
    keep = found and timedelta(**{{"h": "hours", "d": "days"}[found[2]]: int(found[1])})
    if not keep or keep > MOST_KEEP:
        raise ValueError(
            f"{KEEP_ENV} must be hours or days, such as 12h or 30d, from 1h to "
            f"{MOST_KEEP.days}d, or never; it is {env[KEEP_ENV]!r}."
        )
    return Protection(level, keep)


def in_trash(path: str) -> bool:
    parts = path.strip("/").split("/")
    return len(parts) > 1 and parts[1] == TRASH


def _of_no_weight(name: str) -> bool:
    last = name.rsplit("/", 1)[-1].lower()
    return last.startswith((".", "readme")) or last in ("thumbs.db", "desktop.ini")


@dataclass
class Held:
    """The files of a directory by the pattern of their names, numbers aside."""

    kinds: list[list[str]] = field(default_factory=list)  # the largest first
    whole: bool = True  # False: the directory holds more than was read

    @classmethod
    def of(cls, names: list[str], whole: bool = True) -> Held:
        alike: dict[str, list[str]] = defaultdict(list)
        for name in names:
            alike[re.sub(r"\d+", "#", name)].append(name)
        return cls(sorted(alike.values(), key=lambda k: (-len(k), k[0])), whole)

    @property
    def names(self) -> list[str]:
        return [n for k in self.kinds for n in k]

    def beside_the_main(self) -> list[str]:
        """The files beside the main kind, which is what a user's words are taken to be for: the
        largest by name or, where the names are all different, by extension."""
        names = [n for n in self.names if not _of_no_weight(n)]
        if not names:
            return []
        main = next(k for k in self.kinds if not _of_no_weight(k[0]))
        if 2 * len(main) < len(names):
            types: dict[str, list[str]] = defaultdict(list)
            for name in names:
                types[os.path.splitext(name)[1].lower()].append(name)
            main = max(types.values(), key=len)
        return [n for n in names if n not in main]

    def said(self) -> str:
        """In words, what stands alone first: a model that read it last did not pass it on."""
        shown = sorted(self.kinds, key=lambda k: (len(k) > 1, k[0]))
        words = [f"{len(k)} files like {k[0]}" if len(k) > 1 else k[0] for k in shown[:MOST_NAMED]]
        more = sum(len(k) for k in shown[MOST_NAMED:])
        words += [f"{more} more"] if more else []
        return ", ".join(words) + ("" if self.whole else ", and more that were not read")


async def _held_by(directory: str, file_id: str, seconds: float) -> Held | None:
    """What a directory holds, as far as it could be read within `seconds`; None when not at all."""
    names: list[str] = []
    token, began, under = None, files._monotonic(), directory.rstrip("/") + "/"
    while True:
        try:
            page = await asyncio.wait_for(
                files.list_files_recursively(
                    directory,
                    attributes=("path", "type"),
                    limit=PAGE,
                    token=token,
                    parent_id=file_id,
                ),
                max(seconds - (files._monotonic() - began), 0.001),
            )
        except (OnedataError, TimeoutError):
            return Held.of(names, False) if names else None
        found = [f for f in page.get("files") or [] if f.get("type") != "DIR"]
        names += [str(f["path"]).removeprefix(under) for f in found]
        token = page.get("nextPageToken")
        if not token:
            return Held.of(names, True)
        if len(names) >= MOST_LISTED or files._monotonic() - began > seconds:
            return Held.of(names, False)


async def _what_goes_with_it(entry: dict[str, Any]) -> str:
    """The metadata and the rule that are set on what is deleted itself."""
    said: list[str] = []
    if entry.get("hasCustomMetadata"):
        shown = ""
        with contextlib.suppress(Exception):
            read = await files.get_file_metadata(entry["fileId"], ["json"])
            text = json.dumps(read["json"], ensure_ascii=False)
            shown = f" {text}" if read["json"] is not None and len(text) <= METADATA_SHOWN else ""
        said.append(f"custom metadata{shown}")
    if str(entry.get("effQosInheritancePath") or "").startswith("direct"):
        said.append("a placement rule of its own")
    return f"It had {' and '.join(said)}. " if said else ""


def _whole(path: str) -> str:
    """A path as an answer says it: never cut short, however long."""
    return json.dumps(path, ensure_ascii=False)


# --- the place in the trash -----------------------------------------------------------------------
# A folder's name: the date until which it is kept (or `never`), the time of the deletion, and
# random digits. Both in UTC, so that a listing, which Onedata sorts by name, shows the oldest end
# first.
_STAMP = "%Y%m%d-%H%M%S"
_DATED = re.compile(r"[0-9]{8}-[0-9]{6}")
_ENTRY = re.compile(r"([0-9]{8}-[0-9]{6}|never)--([0-9]{8}-[0-9]{6})--[0-9a-f]{8}")


def _stamp(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime(_STAMP)


def _epoch(stamp: str) -> float:
    return datetime.strptime(stamp, _STAMP).replace(tzinfo=UTC).timestamp()


def _date(stamp: str) -> str:
    """A stamp as an answer says it."""
    return datetime.strptime(stamp, _STAMP).strftime("%Y-%m-%d %H:%M UTC")


def kept_until(path: str) -> str | None:
    """The date until which what lies at a path of the trash is kept, as its folder's name says;
    None where it says none."""
    parts = path.strip("/").split("/")
    found = _ENTRY.fullmatch(parts[2]) if len(parts) > 2 and parts[1] == TRASH else None
    if not found or found[1] == NEVER:
        return None
    try:
        return _date(found[1])
    except ValueError:
        return None


class NoPlace(Exception):
    """Why something cannot be put in the trash, in a few words. `storage`: for lack of it, and then
    `now` is Onedata's time, where it told one."""

    def __init__(self, why: str, *, storage: bool = False, now: float | None = None) -> None:
        super().__init__(why)
        self.storage, self.now = storage, now


@dataclass
class Place:
    """A folder of the trash, made and recorded, with nothing in it yet."""

    path: str
    until: str | None  # a stamp; None: never emptied
    now: float  # Onedata's time when the folder was made
    emptied: bool = False  # the trash was emptied to make it


def _no_storage(error: Exception) -> bool:
    return isinstance(error, OnedataApiError) and error.errno in ("enospc", "edquot")


def _answered_at(error: BaseException | None) -> float | None:
    """Onedata's time, from the answer that a request failed with."""
    while error is not None:
        if said := getattr(error, "date", None):
            with contextlib.suppress(TypeError, ValueError):
                when = parsedate_to_datetime(said)
                return (when if when.tzinfo else when.replace(tzinfo=UTC)).timestamp()
        error = error.__cause__
    return None


async def _why_no_place(space: str, error: Exception, now: float | None) -> NoPlace:
    """`now`: Onedata's time, if a folder of this call was made."""
    with contextlib.suppress(Exception):
        there = await files._entry_at(f"/{space}/{TRASH}")
        if there is not None and there["type"] != "DIR":
            return NoPlace(f"a file named {TRASH} is in its place")
    if _no_storage(error):
        return NoPlace("no storage left", storage=True, now=now or _answered_at(error))
    if isinstance(error, OnedataApiError):
        if files._is_forbidden(error):
            return NoPlace("not allowed")
        if error.errno == "erofs":
            return NoPlace("the storage is read-only")
    return NoPlace("its directory could not be made")


async def _made_at(folder_id: str) -> float:
    """Onedata's time, which a folder of this call's own was made at."""
    made = await files.get_file_attributes(folder_id, attributes=("mtime", "ctime"))
    return float(max(made["mtime"], made["ctime"]))


async def _make_place(space: str, origin: str, file_id: str, keep: timedelta | None) -> Place:
    """A new folder in the trash for what is at `origin`, with its record written, before anything
    is moved into it. Its name and record take the time from the folder as Onedata made it."""
    suffix = secrets.token_hex(4)
    first = f"/{space}/{TRASH}/.new-{suffix}"
    now = None
    try:
        with tool_call.unsaid():
            folder = (await files.create_directory(first, look=True))["fileId"]
        now = await _made_at(folder)
        deleted = _stamp(now)
        until = NEVER if keep is None else _stamp(now + keep.total_seconds())
        path = f"/{space}/{TRASH}/{until}--{deleted}--{suffix}"
        with tool_call.unsaid():
            await files.move_file(first, path, look=True)
    except (OnedataError, OSError, ValueError, KeyError, TypeError) as error:
        raise await _why_no_place(space, error, now) from error
    record = {
        "made_by": MADE_BY,
        "deleted_from": origin,
        "deleted_id": file_id,
        "deleted_at": deleted,
        "keep_until": until,
    }
    try:
        told = json.dumps(record, ensure_ascii=False)
        with tool_call.unsaid():
            await files.set_file_metadata(folder, "json", told, look=True)
    except (OnedataError, OSError, ValueError) as error:
        why = "its record could not be written"
        raise NoPlace(why, storage=_no_storage(error), now=now) from error
    return Place(path, None if keep is None else until, now)


async def _place_in_trash(space: str, origin: str, file_id: str, settings: Protection) -> Place:
    """`_make_place`; where there is no storage left for it, once more after emptying."""
    try:
        return await _make_place(space, origin, file_id, settings.keep)
    except NoPlace as why:
        if not why.storage or why.now is None or settings.keep is None:
            raise
        await empty_expired(space, why.now)
    place = await _make_place(space, origin, file_id, settings.keep)
    place.emptied = True
    return place


async def _time_from_a_folder(space: str) -> float | None:
    """Onedata's time for a call that has made no folder: one is made in the trash for that and
    removed again. The times of what was there before are not taken: a client can set them. None
    where there is no trash yet."""
    if await files._entry_at(f"/{space}/{TRASH}") is None:
        return None
    probe = f"/{space}/{TRASH}/.now-{secrets.token_hex(4)}"
    folder = (await files.create_directory(probe))["fileId"]
    try:
        return await _made_at(folder)
    finally:
        await files.delete_file(folder)


async def empty_expired(space: str, now: float | None) -> None:
    """Remove from the trash of a space what was kept long enough (`_may_go`). `now` is Onedata's
    time, None where the call has none yet. Nothing of it is part of an answer: what fails is
    logged, and no write here looks after a lost answer, which would say so in the answer."""
    try:
        await asyncio.wait_for(_empty(space, now), EMPTY_S)
    except TimeoutError:
        logger.info("The trash of %s was not emptied to its end in %g s", space, EMPTY_S)
    except Exception:  # noqa: BLE001 - never in the way of the deletion that was asked for
        logger.warning("The trash of %s could not be emptied", space, exc_info=True)


async def _empty(space: str, now: float | None) -> None:
    if now is None:
        now = await _time_from_a_folder(space)
    if now is None:
        return
    trash, cutoff = f"/{space}/{TRASH}", _stamp(now - GRACE_S)
    removed, token = 0, None
    while True:
        page = await files.list_children(
            trash, attributes=("fileId", "name", "type"), limit=PAGE, offset=0, token=token
        )
        for child in page.get("children") or []:
            name = str(child.get("name"))
            if (dated := _DATED.match(name)) and dated[0] >= cutoff:
                return  # listed by name: every dated name after this one ends later still
            found = _ENTRY.fullmatch(name)
            if not found or found[1] == NEVER or found[1] >= cutoff or child.get("type") != "DIR":
                continue
            try:
                origin = await _may_go(space, child["fileId"], found[1], found[2])
                if origin is None:
                    continue
                # said before it is done: a deletion that is cut off is not left unsaid
                logger.info("Emptying from the trash: %s/%s (deleted from %s)", trash, name, origin)
                await files.delete_file(child["fileId"])
            except Exception:  # noqa: BLE001 - the next one may go
                logger.warning("Could not empty %s/%s", trash, name, exc_info=True)
                continue
            removed += 1
            if removed >= MOST_EMPTIED:
                return
        if not (token := page.get("nextPageToken")):
            return


async def _may_go(space: str, folder_id: str, until: str, deleted: str) -> str | None:
    """Where the content of a folder of the trash was deleted from, when the folder may be removed:
    its record is one of this server's and says what its name says, and it holds nothing (it was put
    back), or only the one thing that was deleted, not changed since. None otherwise. A change deep
    inside a directory is not seen."""
    record = (await files.get_file_metadata(folder_id, ["json"])).get("json")
    if not isinstance(record, dict):
        return None
    said = record.get("made_by"), record.get("keep_until"), record.get("deleted_at")
    origin = record.get("deleted_from")
    if said != (MADE_BY, until, deleted) or not str(origin).startswith(f"/{space}/"):
        return None
    page = await files.list_children(
        folder_id, attributes=("fileId", "name", "mtime", "ctime"), limit=2, offset=0
    )
    held = page.get("children") or []
    if page.get("isLast") is not True or len(held) > 1:
        return None
    for child in held:
        if child.get("fileId") != record.get("deleted_id"):
            return None
        if child.get("name") != str(origin).rsplit("/", 1)[-1]:
            return None
        if max(child["mtime"], child["ctime"]) > _epoch(deleted) + CHANGED_S:
            return None
    return str(origin)


# --- delete_file ----------------------------------------------------------------------------------


def _beside(held: Held, beside: list[str]) -> str:
    """What stands beside the largest kind, to be named to the user."""
    others = Held.of(beside).said()
    rest = Held.of([n for n in held.names if n not in beside]).said()
    was, them = ("was", "it") if len(beside) == 1 else ("were", "them")
    return f"Besides {rest} there {was} {others}: name {them} in your answer."


def _removed(held: Held | None, a_directory: bool, goes_with_it: str) -> str:
    """The note after a deletion for good."""
    note = "It is removed for good, at every site."
    if held is not None and (beside := held.beside_the_main()):
        note += f" {_beside(held, beside)}"
    if a_directory and held is None:
        note += " It could not be told what was in it."
    elif held is not None and not held.whole:
        note += " Not all that was in it could be read."
    return f"{note} {goes_with_it}".rstrip()


def _storage(settings: Protection, lies_at: str) -> str:
    """The note's end: the storage that what lies in the trash takes."""
    if settings.level == TRASH_ONLY:
        return (
            "It still takes up its storage, and only the user can remove it for good, in Onedata, "
            f"at {_whole(lies_at)}."
        )
    return "It still takes up its storage there."


def _lies_in_the_trash(path: str, settings: Protection) -> str:
    said = (
        "Nothing was changed: this is deleted already and lies in the trash, from where it can be "
        "put back"
    )
    # "at least": what was changed, or has no record, stays past the date
    if date := kept_until(path):
        said += f"; it is kept at least until {date}"
    if settings.level == TRASH_ONLY:
        said += (
            ". This call removes nothing for good: the user can do that in Onedata, by deleting it "
            "there"
        )
    return f"{said}."


async def _move_to_the_trash(
    file_id: str, path: str, lies_at: str, memory: SessionMemory | None
) -> None:
    """`move_file` speaks of its own inputs, and cuts paths short: where its write got no answer,
    what became of the thing is looked for by its id and said as delete_file's."""
    try:
        with tool_call.unsaid():
            await files.move_file(path, lies_at, look=True, memory=memory)
    except OnedataApiError as error:
        if not lost_writes.answer_lost(error):
            raise
        now_at = await _path_of(file_id)
        if now_at == lies_at:
            return
        why = lost_writes.why(error)
        if now_at == path:
            said = (
                f"Nothing was deleted: {why}, and it is still at {_whole(path)}. "
                f"{tool_call.next_step()}"
            )
        else:
            said = (
                f"It is not known whether {_whole(path)} was deleted: {why}, and the server could "
                f"not find out. If it was, it is in the trash, at {_whole(lies_at)}. Look at both "
                "places before another call, and tell the user."
            )
        raise OnedataApiError(
            said, response=error.response, kind=error.kind, service=error.service
        ) from error


async def _path_of(file_id: str) -> str | None:
    """Where the thing with this id is now; None when that could not be read."""
    with contextlib.suppress(Exception):
        read = files.get_file_attributes(file_id, attributes=("path",))
        return str((await asyncio.wait_for(read, lost_writes.LOOK_S))["path"])
    return None


async def delete(
    file_id_or_path: str,
    *,
    settings: Protection | None = None,
    forever: bool = False,
    copied_id: bool = False,
    memory: SessionMemory | None = None,
) -> dict[str, Any]:
    """Delete a file or directory as the level says (`settings`, by default the environment's):
    for good at `off`, and at `trash` with `forever`; else into the trash, with what was in it and
    how it is put back. At no level is a whole space deleted, or the trash itself."""
    settings = settings or protection()
    file_id = await files._file_id_for(file_id_or_path, "delete", copied_id=copied_id, near=False)
    entry = await files.get_file_attributes(file_id, attributes=_READS)
    path = str(entry.get("path") or "")
    parts = path.strip("/").split("/")
    if len(parts) < 2:
        raise ValueError("A whole space is not deleted with this tool. Nothing was deleted.")
    if parts[1:] == [TRASH]:
        raise ValueError("The trash itself is not deleted with this tool. Nothing was deleted.")
    trash = settings.level != OFF
    for_good = not trash or (forever and settings.level == TRASH_LEVEL)
    if in_trash(path) and not for_good:
        raise ValueError(_lies_in_the_trash(path, settings))
    a_directory = entry.get("type") == "DIR"
    seconds = LISTING_S if trash else LISTING_OFF_S
    held = await _held_by(path, file_id, seconds) if a_directory else None
    goes_with_it = await _what_goes_with_it(entry)
    answer: dict[str, Any] = {"deleted": path}
    if held is not None:
        answer["was_in_it"] = held.said() if held.kinds else "nothing"  # "held" read as "held back"
    if for_good:
        await files.delete_file(file_id, look=True, shown=path)
        if trash and settings.keep is not None:
            await empty_expired(parts[0], None)
        return {**answer, "note": _removed(held, a_directory, goes_with_it)}
    try:
        place = await _place_in_trash(parts[0], path, file_id, settings)
    except NoPlace as why:
        only = settings.level == TRASH_ONLY
        then = (
            "this call removes nothing for good" if only else "it is not removed for good instead"
        )
        raise ValueError(
            f"Nothing was deleted: it could not be put in the trash ({why}), and {then}. Tell the "
            "user."
        ) from why
    lies_at = f"{place.path}/{parts[-1]}"
    await _move_to_the_trash(file_id, path, lies_at, memory)
    back = f"move_file(src_path={_whole(lies_at)}, dst_path={_whole(path)})"
    # The fact first, and no sentence that asks to judge or undo: models that read one did not undo
    # where the user was mistaken, and did where the user had meant it.
    note = "It is in the trash; nothing was kept back."
    if held is not None and (beside := held.beside_the_main()):
        note = (
            "It is in the trash with everything that was in it; nothing was kept back. "
            f"{_beside(held, beside)}"
        )
    # the date belongs to the way back: said of the storage, it was taken for when it is removed
    until = f", until {_date(place.until)}" if place.until else ""
    note += f" {goes_with_it}If the user wants it back{until}: {back}. "
    note += _storage(settings, lies_at)
    if settings.keep is not None and not place.emptied:
        await empty_expired(parts[0], place.now)
    return {**answer, "note": note}
