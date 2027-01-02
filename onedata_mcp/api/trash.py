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
from onedata_mcp.session_memory import Guard, SessionMemory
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
HOLD_S = files.HOLD_S
SAID_NOTHING = Guard("copy_file gave '' for the file at the target")  # the memory's kind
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


# --- what the user's words ask for ----------------------------------------------------------------
# Of a file that is at the target of a copy. The server does not see the request: the model copies
# the words. Whatever these rules do not understand counts as not asked for. A replacement can be
# undone, so a plain word for it is enough.
_EMPHASIS = re.compile(r"(?<![\w/])(\*{1,3}|_{1,3}|~~)(?=[^\s*_~])(.+?)(?<=[^\s*_~])\1(?![\w/])")
_OPENING, _CLOSING = "\"'“„«`", "\"'”“»`"
# A quote inside a word ("don't", "the users'") opens and closes none.
_QUOTED = r"(?<!\w)['\"“„«][^'\"“”„«»]*['\"”“»](?!\w)"
_NOUN = r"\b(?:folder|director(?:y|ies)|file|katalog|plik)\w*"
# Paths and the names of files say nothing of what is wanted ("no/never" is neither).
_ABSOLUTE = r"(?<![\w.])(?:~|\.\.?)?/(?:[^\s,;!?'\"”]*[^\s,;:.!?'\"”])?"
_PATHS = (
    r"`[^`]*`"
    rf"|{_ABSOLUTE}"
    r"|(?<![\w/])[\w.~*-]+(?:/[\w.~*-]+){2,}/?|(?<![\w/])[\w.~*-]+/(?![\w/])"
    r"|(?<![\w/])[\w.*-]*[_*][\w.*/-]*|\b[\w-]+\.[A-Za-z]\w{0,7}\b"
)
_NAMES_REPLACE = re.compile(
    rf"{_PATHS}|{_NOUN} (?:named |called )?{_QUOTED}|{_QUOTED} {_NOUN}", re.I
)
# What speaks against is looked for in all of the words, quoted ones too: only an absolute path, a
# file's name and an underscore at the edge of a word are taken out first.
_NOT_WORDS = re.compile(rf"{_ABSOLUTE}|\b\w*[-_][\w-]*\.[A-Za-z]\w{{0,7}}\b|(?<!\w)_+|_+(?!\w)")
# For a replacement a file's name says nothing against: "overwrite keep.txt" asks for it. A name has
# an ending in one case ("it.Not" is none), or stands quoted beside "file" or "folder".
_FILES_NAMED = re.compile(
    r"(?<![\w.-])(?:[\w.~-]+/)*[\w-]+(?:\.[\w-]+)*\.(?:[a-z0-9]{1,8}|[A-Z0-9]{1,8})\b(?!['’])"
    rf"|(?i:{_NOUN} (?:named |called )?)['\"“„«`][^\s'\"“”„«»`]+['\"”“»`]"
    r"|['\"“„«`][^\s'\"“”„«»`]+['\"”“»`](?i: (?:folder|director|file|katalog|plik))"
)
_NO_COPY = re.compile(
    r"\bno (?:other |more )?cop(?:y|ies)(?: of (?:it|them|this|these|that|those))?"
    r" (?:may|must|should|shall|is to|are to|can)(?: be)? (?:left|remain|stay|kept)\b"
    r"|\bżadn\w+ (?:jego |ich )?kopi\w*(?: tego)? nie (?:może|powinna|ma) (?:zostać|pozostać)\b",
    re.I,
)
# "Delete it, so no copy remains": what the deletion is for. Without the "so", or without being told
# to delete earlier in the sentence, "no copy is left" may mean that this is the only one.
_TO_DELETE = re.compile(r"\b(?:delete|remove|erase|usuń|usuńcie)\b", re.I)
_SO_NO_COPY = re.compile(
    r"\b(so (?:that )?)no cop(?:y|ies)(?: of (?:it|them|this|these|that|those))?"
    r" (?:remains?|survives?|stays?|is left|are left|is kept|are kept|will remain|will be left)\b",
    re.I,
)
_AGAINST = re.compile(
    r"\b(?:no|not|never|dont|wont|doesnt|cant|cannot|without|avoid\w*|nothing|none|nobody|neither"
    r"|nor|refrain|forbid\w*|prohibit\w*|hold off|stop short|rather|instead|before|unless|until"
    r"|if|even|abort\w*|preserv\w*|ask|asks|check|keep|kept|leave|left|stay\w*|remain\w*|untouched"
    r"|unchanged|still|restor\w*|put back|protect\w*|compar\w*|nie|bez|unika\w*|nic|żadn\w*"
    r"|zakaz\w*|zabroni\w*|wyklucz\w*|zamiast|zanim|przed|zapytaj|zostaw\w*|zachowa\w*|przywr\w*"
    r"|jeśli|jeżeli|prevent\w*|stop(?:s|ped|ping)?|cancel\w*|skip\w*|refus\w*|wait(?:s|ed|ing)?"
    r"|confirm\w*|verif\w*|shouldnt|mustnt|wouldnt|couldnt|isnt|arent|havent|hasnt)\b|n['’]t\b"
    # what an answer of this server says happened or would happen, given back as a wish
    r"|\bit (?:is|was|would be) (?:removed|deleted|gone)\b",
    re.I,
)
# A "no" by which something is not wanted any more, or is to be gone.
_UNWANTED = re.compile(
    r"\b(?:no longer|not|isn['’]t|aren['’]t) (?:being )?"
    r"(?:needed|required|used|valid|wanted|current)\b"
    r"(?!\s+(?:to\b|\w+ing\b))"  # "it is not needed to delete it" is against the act
    r"|\b(?:do not|dont|don['’]t|no longer) (?:need|want) (?:it|them|this|these|that|those)\b"
    r"(?=\s*(?:any ?more)?\s*(?:[.,;:!?\n]|$))"  # not "I don't want it replaced"
    r"|\bnie (?:jest|są) (?:już )?potrzebn\w*",
    re.I,
)
_ACT_NOT_NEEDED = re.compile(  # "overwriting is not needed" is against the act
    r"\b(?:delet(?:ing|ion)|remov(?:ing|al)|eras(?:ing|ure)|overwriting|replac(?:ing|ement)"
    r"|free(?:ing)?|empty(?:ing)?|purg(?:e|ing)|wip(?:e|ing)"
    r"|usuwani\w*|usunięci\w*|kasowani\w*|nadpisywani\w*|zastępowani\w*|zwalniani\w*"
    r"|opróżniani\w*)\b[^.,;:!?\n]*"
    r"\b(?:not|no longer|isn['’]t|aren['’]t|nie)\b",
    re.I,
)

_REPLACE = re.compile(
    r"\b(?:replac(?:e|es|ed|ing)|overwrit(?:e|es|ten|ing)|supersed\w*|outdated|out[- ]of[- ]date"
    r"|obsolete|discard\w*|delete|remove|get rid"
    r"|(?:can|may|should|must|has to|is to) go(?=\s*(?:any ?more|now)?\s*(?:[.,;:!]|$))"
    r"|(?:no longer|not) (?:being )?(?:needed|valid|wanted)"
    r"|zastąp\w*|zastap\w*|nadpis(?:z|ać)|nieaktualn\w*|usuń|niepotrzebn\w*"
    r"|nie (?:jest|są) (?:już )?potrzebn\w*)\b",
    re.I,
)
# A question asks for something only when it asks politely for it to be done.
_SENTENCES = re.compile(  # "a.txt" ends none
    r"(?:(?<=[!?…])(?![!?….])|(?<=\.)(?=[\s\"'”»)\]`A-ZĄĆĘŁŃÓŚŹŻ]))[\"'”»)\]`]*\s*|\n+"
)
_POLITE = re.compile(
    r"\b(?:(?:can|could|would|will) (?:you|we)|please"
    r"|mo[żz]esz|m[óo]g[łl](?:by|aby)[śs]|prosz[ęe])\b",
    re.I,
)
_TO_KNOW = re.compile(  # polite, and asks to be told something
    r"\b(?:tell|say|explain|confirm|know|whether|why|how|what|should|powiedz\w*|wyja[śs]ni\w*"
    r"|potwierdzi\w*|dlaczego|czemu|po co)\b",
    re.I,
)


def _plain(said: str | None) -> str:
    """The words without quotes around the whole of them and without Markdown's emphasis."""
    text = (said or "").strip()
    while (
        len(text) > 1
        and text[0] in _OPENING
        and text[-1] in _CLOSING
        and not {text[0], text[-1]} & set(text[1:-1])
    ):
        text = text[1:-1].strip()
    return _EMPHASIS.sub(r"\2", _EMPHASIS.sub(r"\2", text))


def _wishes(sentence: str) -> bool:
    """Whether a sentence can ask for something: any that is no question, and a polite request."""
    if not sentence.rstrip(" `'\"”“)]").endswith("?"):
        return True
    return bool(_POLITE.search(sentence)) and not _TO_KNOW.search(sentence)


def _speaks_against(words: str) -> bool:
    """Whether anything in the words speaks against what is wanted."""
    return bool(_ACT_NOT_NEEDED.search(words) or _AGAINST.search(_UNWANTED.sub(" ", words)))


def _without_copy_words(text: str) -> str:
    """ "No copy may be left" and "so no copy remains" as one word, so that their "no" is none."""

    def purpose(found: re.Match[str]) -> str:
        sentence = _SENTENCES.split(text[: found.start()])[-1]
        return f"{found[1]}nocopy " if _TO_DELETE.search(sentence) else found[0]

    return _NO_COPY.sub(" nocopy ", _SO_NO_COPY.sub(purpose, text))


def _words_against(said: str | None, names: re.Pattern[str] | None = None) -> str:
    """The words as what speaks against is looked for in them; `names` are taken out first."""
    text = _plain(said) if names is None else names.sub(" ", _plain(said))
    return _without_copy_words(_NOT_WORDS.sub(" ", text))


def wants_it_replaced(said: str | None) -> bool:
    """Whether the user's words for the file at the target ask for it to be replaced."""
    if _speaks_against(_words_against(said, _FILES_NAMED)):
        return False
    text = _without_copy_words(_NAMES_REPLACE.sub(" ", _plain(said)))
    return any(_REPLACE.search(s) and _wishes(s) for s in _SENTENCES.split(text))


# --- what a refusal holds -------------------------------------------------------------------------


def held_from_before(memory: SessionMemory | None, kind: str, key: str) -> str | None:
    """What a refusal remembered under `kind` and `key`, while it holds; asking renews it."""
    now = files._monotonic()
    kept = memory.get(kind, key, now) if memory is not None else None
    if memory is None or not kept or now - kept[1] >= HOLD_S:
        return None
    memory.put(kind, key, (kept[0], now), now)
    return kept[0]


def _refuse_what_was_in_the_way(file_id: str, memory: SessionMemory | None, for_good: bool) -> None:
    """Refuse to delete a file that a call of the session was refused for, and that the session
    did not make: after a copy while the calls go on, after another call once. The leave is for the
    call that was refused: one with `forever` is asked about apart."""
    now = files._monotonic()
    refused = memory.get(files.IN_THE_WAY, file_id, now) if memory is not None else None
    if memory is None or not refused:
        return
    call = refused[0]
    if call != "copy":
        if memory.get(files.DELETE_ASKED, (file_id, for_good), now):
            return
        memory.put(files.DELETE_ASKED, (file_id, for_good), True, now)
        raise ValueError(
            f"Nothing was deleted: this file was in the way of your {call}, and you did not make "
            "it. If the user did not speak of this file, the task ends here: tell the user that "
            "it is in the way. If the user asked to delete or replace it, make the same call again."
        )
    if held_from_before(memory, files.IN_THE_WAY, file_id):
        raise ValueError(
            "Nothing was deleted: this file was in the way of your copy, and you did not make it. "
            "The task ends here: tell the user that this file is in the way, and that nothing was "
            "copied."
        )


def _whole(path: str) -> str:
    """A path in a call to copy: never cut short, however long."""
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
    sent: list[bool] = []
    try:
        with tool_call.unsaid():
            # one deletion, one move: a large directory's may outlast the wait for its answer
            await files.move_file(
                path,
                lies_at,
                look=True,
                memory=memory,
                resend=False,
                answer_id=False,
                on_send=lambda: sent.append(True),
            )
    except OnedataApiError as error:
        if not lost_writes.answer_lost(error):
            raise
        if not sent:  # what failed was a read before the move
            said = (
                f"Nothing was deleted: {lost_writes.why(error)}, and nothing was sent to move "
                f"{_whole(path)}. {tool_call.next_step()}"
            )
            raise OnedataApiError(
                said, response=error.response, kind=error.kind, service=error.service
            ) from error
        now_at = await _path_of(file_id)
        if now_at == lies_at:
            return
        why = lost_writes.why(error)
        if now_at == path and error.kind is not None:
            said = (
                f"It is not known whether {_whole(path)} was deleted: {why}, and it may still be "
                "at work on it. When the server looked, it was still there. Do not delete it again "
                "now. Look again in a minute: if it is gone from there, it is in the trash, at "
                f"{_whole(lies_at)}. Tell the user."
            )
        elif now_at == path:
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
    if trash:
        _refuse_what_was_in_the_way(file_id, memory, for_good)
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
    if not await tool_call.offers("move_file"):  # a tool is named only where it is offered
        back = f"it is at {_whole(lies_at)}; tell them so"
    note += f" {goes_with_it}If the user wants it back{until}: {back}. "
    note += _storage(settings, lies_at)
    if settings.keep is not None and not place.emptied:
        await empty_expired(parts[0], place.now)
    return {**answer, "note": note}


# --- a file that makes way for a copy -------------------------------------------------------------


@dataclass
class MadeWay:
    """A file that was at the target of a copy, and is in the trash now, or on its way there."""

    file_id: str
    lies_at: str
    note: str
    until: str | None = None  # the stamp until which it is kept


class Replacing:
    """copy_file's way past a file at its target that the user asks to replace: it is called where
    nothing else refuses the copy any more. It moves that file to the trash and never removes one:
    where there is no trash, nothing is replaced."""

    def __init__(
        self,
        dst_path: str,
        said: str | None,
        memory: SessionMemory | None,
        settings: Protection | None = None,
    ) -> None:
        self.dst, self.said, self.memory = dst_path, said or "", memory
        self.settings = settings or protection()
        self.made: MadeWay | None = None

    async def __call__(self, there: dict[str, Any], source_id: str) -> bool:
        """Whether the file at the target made way. False: the copy is refused as ever."""
        there_id, now = there["fileId"], files._monotonic()
        if there_id == source_id:
            return False
        if self.settings.level == OFF or not wants_it_replaced(self.said):
            if not self.said.strip() and self.memory is not None:
                self.memory.put(SAID_NOTHING, there_id, ("", now), now)
            return False
        shown = files._shown(self.dst)
        if held_from_before(self.memory, SAID_NOTHING, there_id) is not None:
            raise FileExistsError(
                f"Nothing was copied: the file at {shown} is in the way, and a moment ago you gave "
                "'' for said_of_existing. The task ends here: leave that file as it is, and tell "
                "the user that it is in the way."
            )
        entry = await files.get_file_attributes(there_id, attributes=_READS)
        goes_with_it = await _what_goes_with_it(entry)
        try:
            space = self.dst.strip("/").split("/")[0]
            place = await _place_in_trash(space, self.dst, there_id, self.settings)
        except NoPlace as why:
            raise FileExistsError(
                f"Nothing was copied: the file at {shown} could not be put in the trash ({why}), "
                "so it would be lost for good. Tell the user, and ask."
            ) from why
        if await files._id_at(self.dst) != there_id:  # the look just before the move
            raise FileExistsError(
                f"Nothing was copied: what is at {shown} changed just now. Look again before you "
                "make this call once more."
            )
        lies_at = f"{place.path}/{self.dst.rsplit('/', 1)[-1]}"
        kept = f", and is kept at least until {_date(place.until)}" if place.until else ""
        note = (
            f"The file that was at dst_path is in the trash, at {_whole(lies_at)}. {goes_with_it}"
            f"It can be moved back once nothing is at dst_path{kept}. It still takes up its "
            "storage there."
        )
        self.made = MadeWay(there_id, lies_at, note, place.until)
        try:
            with tool_call.unsaid():  # "nothing is at dst_path" is not so once the copy is there
                await files.move_file(self.dst, lies_at, look=True, memory=self.memory)
        except Exception:
            if await _is_at(there_id, self.dst):
                self.made = None  # nothing was moved
            raise
        return True

    async def put_back(self, error: Exception) -> Exception:
        """After a copy that failed: the file that made way goes back to its place, and one message
        says what is where."""
        made = self.made
        assert made is not None
        with contextlib.suppress(Exception):
            await files.move_file(made.lies_at, self.dst, look=True)
        response = error.response if isinstance(error, OnedataApiError) else None
        if await _is_at(made.file_id, self.dst):
            self._forget(made.file_id)
            return OnedataApiError(
                f"The copy failed ({_reason(error)}). The file that was at dst_path is back in its "
                "place: nothing is changed.",
                response=response,
            )
        # (something did lie at dst_path before the call: the file that made way)
        said = str(error).replace(f" {files.NOTHING_BEFORE}", "")
        if await _is_at(made.file_id, made.lies_at):
            kept = f" It is kept at least until {_date(made.until)}." if made.until else ""
            where = f"is in the trash, at {_whole(made.lies_at)}: tell the user.{kept}"
        else:
            where = f"may be in the trash, at {_whole(made.lies_at)}: look, and tell the user."
        return OnedataApiError(f"{said} The file that was at dst_path {where}", response=response)

    def _forget(self, file_id: str) -> None:
        """A copy that failed and was undone leaves nothing to hold against the next call."""
        if self.memory is not None:
            now = files._monotonic()
            self.memory.put(files.IN_THE_WAY, file_id, None, now)
            self.memory.put(files._AIMED, self.dst.strip("/"), None, now)


async def _is_at(file_id: str, path: str) -> bool:
    """Whether this provider shows that file at `path`."""
    with contextlib.suppress(Exception):
        return await files._id_at(path) == file_id
    return False


def _reason(error: Exception) -> str:
    """Why a copy failed, in a few words."""
    if isinstance(error, OnedataApiError):
        if error.errno in ("enospc", "edquot"):
            return "no storage left"
        if error.errno in ("eacces", "eperm"):
            return "not allowed"
        if error.kind == "timeout" or "did not finish within" in str(error):
            return "it did not finish in time"
    return "the provider reported an error"
