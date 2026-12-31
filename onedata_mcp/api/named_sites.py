"""Before data go to another site: the sites that the files' own metadata name (design/69).

Data that were where they must not be cannot be taken back, and models read `"sites": ["a"]` on a
file and copied it to b. The server cannot know what a key means, so it says once what it says, and
the same call made again goes through."""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Collection, Mapping
from typing import Any

from onedata_mcp.api import files, transfers
from onedata_mcp.limits import SITE_CHECK_ENV, limit_of
from onedata_mcp.session_memory import Permit, SessionMemory

_ASKED = Permit("told of the sites that metadata name")  # the session memory's kind
MOST_FILES = 50  # of a directory; SITE_CHECK_ENV sets it
LIST_PAGE = 200  # of one request: a longer listing may not be answered in time
AT_ONCE = 8


async def _named(file_id: str, sites: dict[str, str]) -> dict[str, tuple[Any, set[str]]]:
    """The keys of a file's JSON metadata that hold nothing but names or ids of sites: the value,
    and the ids of the sites it names."""
    metadata = (await files.get_file_metadata(file_id, ["json"]))["json"]
    found = {}
    for key, value in metadata.items() if isinstance(metadata, dict) else ():
        named = value if isinstance(value, list) else [value]
        if named and all(isinstance(v, str) and v.strip().lower() in sites for v in named):
            found[key] = value, {sites[v.strip().lower()] for v in named}
    return found


async def _files_at(file_id: str) -> tuple[list[tuple[str, str]], bool, int]:
    """(name, id) of the file; of a directory, of itself and of its files with metadata. Whether
    that is all of them, and how many entries of the directory were looked at."""
    entry = await files.get_file_attributes(
        file_id, attributes=("type", "name", "hasCustomMetadata")
    )
    if entry.get("type") != "DIR":
        return [(str(entry.get("name")), file_id)], True, 1
    itself = [(str(entry.get("name")), file_id)] if entry.get("hasCustomMetadata") else []
    most = limit_of(SITE_CHECK_ENV, MOST_FILES)
    listed: list[dict[str, Any]] = []
    token: str | None = None
    while len(listed) < most:
        try:
            page = await files.list_files_recursively(
                file_id,
                attributes=("fileId", "path", "type", "hasCustomMetadata"),
                limit=min(LIST_PAGE, most - len(listed)),
                token=token,
                parent_id=file_id,
            )
        except Exception:
            if not listed:
                raise
            break  # what was listed is looked at, and said to be a part
        listed += page.get("files") or []
        if not (token := page.get("nextPageToken")):
            break
    named = [
        (str(f["path"]), f["fileId"])
        for f in listed
        if f.get("type") == "REG" and f.get("hasCustomMetadata") is not False
    ]
    return itself + named, not token, len(listed)


QUESTION_ENV = "ONEDATA_MCP_SITE_QUESTION"  # on (unset) or off


def asked(environ: Mapping[str, str] | None = None) -> bool:
    """Whether the question is asked at all (M-249); ValueError with what a value may be. Off for a
    server whose data may go to any site: nothing of the files' metadata is read for it, and no
    answer speaks of it."""
    env = os.environ if environ is None else environ
    text = env.get(QUESTION_ENV, "").strip().lower()
    if text not in ("", "on", "off"):
        raise ValueError(f"{QUESTION_ENV} must be on or off; it is {env[QUESTION_ENV]!r}.")
    return text != "off"


async def refuse_once(
    file_id: str,
    targets: Collection[str],
    memory: SessionMemory | None,
    *,
    done: str,
    copies: int = 1,
) -> str | None:
    """Refuse, the first time, to bring a file, or the files of a directory, to the sites with the
    ids `targets` (`copies` of them are enough) when a key of a file's metadata names sites and too
    few of these. `done`: what was not done, for the message. Without a session's memory the same
    call could not go through later, and nothing is refused; nor is it when this cannot be told.
    Says in a few words what could not be checked, for the answer, or None."""
    parts, now = files._file_id_parts(file_id), files._monotonic()
    about = (file_id, frozenset(targets))
    if not asked() or memory is None or parts is None or not targets:
        return None
    if memory.get(_ASKED, about, now):
        return None
    try:
        providers = await transfers._providers_of_space(parts[1]) or []
        sites = {n.lower(): pid for name, pid in providers for n in (name, pid) if n}
        if len({*sites.values()}) < 2:
            return None
        gate = asyncio.Semaphore(AT_ONCE)

        async def read(name: str, fid: str) -> tuple[str, dict[str, tuple[Any, set[str]]]]:
            async with gate:
                return name, await _named(fid, sites)

        found, whole, looked = await _files_at(file_id)
        answers = await asyncio.gather(*(read(n, f) for n, f in found), return_exceptions=True)
    except Exception:  # noqa: BLE001 - a check that cannot be made refuses nothing
        return "The metadata of the files could not be checked for names of sites."
    read_now = [a for a in answers if not isinstance(a, BaseException)]
    against = [
        (name, key, value, named)
        for name, keys in read_now
        for key, (value, named) in keys.items()
        # too few of the storages that may be used are at the sites named, and some are not
        if sum(t in named for t in targets) < copies and set(targets) - named
    ]
    if not against:
        unread = len(answers) - len(read_now)
        missed = [f"{unread} could not be read"] if unread else []
        missed += [] if whole else [f"only the first {looked} files were looked at"]
        if not missed:
            return None
        return f"Not all metadata were checked for names of sites: {', and '.join(missed)}."
    memory.put(_ASKED, about, True, files._monotonic())  # from the question, not the check
    name, key, value, named = against[0]
    shown = " and ".join(n or pid for n, pid in providers if pid in set(targets) - named)
    whose = f"the metadata of {name}"
    if len({n for n, *_ in against}) > 1:
        whose = f"the metadata of {len({n for n, *_ in against})} files, such as {name},"
    raise ValueError(
        f"{done} yet: {whose} say {key} = {json.dumps(value, ensure_ascii=False)}, and {shown} is "
        "not among them. If that is the list of sites allowed for this file, do not bring it "
        "there, and tell the user. If the user has told you that it is allowed all the same, make "
        "the same call again, and leave the metadata as they are."
    )
