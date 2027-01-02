"""Freeing the storage that files take up at one site (design/64): a transfer of type `eviction`.

What Onedata 25.0 does with one (finding 31) decides how this is built:

- The transfer ends `completed` when nothing was removed, without a word: the site's copy is the
  only complete one, a placement rule holds it, or it was copied less than some 8 s before. It can
  end `failed` when the copy is gone. So only the blocks at the site are believed.
- Onedata takes a copy when another site holds the same blocks, though no site holds all of the
  file. Here another site must hold all of it, for every file, before anything is asked for.
- One that works takes 8 to 21 s. One that does nothing ends within about 1 s, so it is asked for
  again, one at a time (of two at once the second fails), while a last try still fits the call.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from onedata_mcp import tool_call
from onedata_mcp.api import lost_writes
from onedata_mcp.api.files import (
    _file_id_for,
    _file_id_parts,
    get_file_attributes,
    get_file_distribution,
    list_files_recursively,
)
from onedata_mcp.api.names import nearest_name
from onedata_mcp.api.qos import get_file_qos_summary, get_qos_requirement, providers_matching
from onedata_mcp.api.readiness import parse_distribution
from onedata_mcp.api.transfers import (
    _permission_refused,
    _providers_of_space,
    _shown,
    create_transfer,
    get_transfer,
)
from onedata_mcp.config import get_oneprovider_config
from onedata_mcp.limits import FREE_ENV, limit_of
from onedata_mcp.utils import OnedataApiError, OnedataError, bound_message, redact_endpoints

TOOL = "free_storage_at_site"
CALL_S = lost_writes.CALL_S  # a call is over within this: clients give one 60 s and more (M-40)
CHECK_S = 15.0  # for the check of every file before anything is asked for
# Files of one directory in one call: each costs a request before and one after, 40 ms as measured
# with 16 at once. So 200 take 16 s of the call beside an eviction's 21.
MAX_FILES = 200  # in one call; FREE_ENV sets it, and CHECK_S still bounds the check of them
LIST_PAGE = 200
CONCURRENCY = 16
POLL_S = 1.0
FEW = 8  # so many files are read at every poll; more only once the transfer has ended
RETRY_S = 3.0
LONGEST_S = 21.0  # an eviction took: no other try is begun when less than this is left
MAX_SHOWN = 10  # files that an answer or a refusal names
MAX_RULED = 20  # files whose rules are read
ENDED = frozenset({"completed", "failed", "cancelled", "skipped"})
NOTHING = "Nothing was removed: "
AGAIN = "Make the same call again in a minute: it does no harm twice, and says what is left."

_monotonic = time.monotonic
_sleep = asyncio.sleep


@dataclass(frozen=True)
class _Site:
    id: str
    names: dict[str, str]  # of every site of the space, by id

    def name(self, provider_id: str | None = None) -> str:
        provider_id = provider_id or self.id
        return self.names.get(provider_id, provider_id)

    @property
    def others(self) -> list[str]:
        return sorted(self.name(p) for p in self.names if p != self.id)


@dataclass(frozen=True)
class _File:
    id: str
    path: str
    size: int | None


@dataclass(frozen=True)
class _Copy:
    """What the site holds of a file, and who holds all of it."""

    file: _File
    bytes: int
    size: int
    whole_at: frozenset[str]  # the other sites with a complete copy
    unread: frozenset[str]  # sites whose blocks could not be read


@dataclass(frozen=True)
class _Rule:
    id: str
    expression: str
    copies: int
    needs: bool  # no other storage could meet it


async def free_storage_at_site(
    file_id_or_path: str, site: str, *, said_to_stay: str = ""
) -> dict[str, Any]:
    """Remove the site's copy of a file, or of all files in a directory, and wait until it is gone.

    Every file is checked first: where one that the site holds has no complete copy at another
    site, nothing is asked for. The answer counts what the site no longer holds, by its blocks,
    and says what is still there and why."""
    started = _monotonic()
    file_arg, site_arg = file_id_or_path.strip(), site.strip()
    _check_inputs(file_arg, site_arg)
    file_id = await _file_id_for(file_arg, "free the storage of", copied_id=True, near=False)
    here = await _site(file_arg, file_id, site_arg)
    _refuse_the_site_that_keeps(here, said_to_stay)
    found = await get_file_attributes(file_id, attributes=["path", "type", "size"])
    path, kind = str(found.get("path") or file_arg), found.get("type")
    if kind not in ("REG", "DIR"):
        raise _refused(f"{_shown(path)} is neither a file nor a directory. Give the file itself.")
    try:
        async with asyncio.timeout(CHECK_S):
            files = (
                [_File(file_id, path, found.get("size"))]
                if kind == "REG"
                else await _files_in(path, file_id, here)
            )
            checked = _monotonic()
            copies = await _copies(files, here)
            reading = _monotonic() - checked  # as long again at the end
    except TimeoutError:
        raise _refused(
            f"the files in {_shown(path)} could not all be checked within {CHECK_S:.0f} s. "
            "Make the call for a part of them, one subdirectory or file at a time."
        ) from None
    there = [c for c in copies if c.bytes or here.id in c.unread]
    await _refuse_a_loss(there, copies, path, here, directory=kind == "DIR")
    if not there:
        return _nothing_there(copies, here, directory=kind == "DIR")

    end = started + CALL_S - reading - POLL_S
    left, at_work, tries, failed = there, False, 0, ""
    rules: dict[str, _Rule] = {}
    while left:
        try:
            transfer = await _evict(file_id, left, here)
        except (OnedataError, ValueError) as error:
            if len(left) == len(there):
                raise  # its error says that nothing was removed, and nothing was
            failed = str(error).removeprefix(NOTHING)
            break  # an earlier try took some: the answer counts them, and what is left
        tries += 1
        left, at_work = await _until_ended(transfer, left, here, end)
        if not left or at_work:
            break
        rules = rules or await _rules(left, here)
        held = [rules.get(c.file.id) for c in left]
        if all(rule is not None and rule.needs for rule in held):
            break  # waiting does not help
        if _monotonic() + RETRY_S + LONGEST_S > end:
            break
        await _sleep(RETRY_S)
    if len(left) == len(there) and not at_work:
        raise _nothing_went(left, rules, path, here, tries, _monotonic() - started)
    spent = _monotonic() - started
    return await _answer(there, left, rules, here, at_work=at_work, failed=failed, spent=spent)


# --- the inputs ----------------------------------------------------------------------------------


def _refused(why: str) -> ValueError:
    """The refusal of a call that changed nothing; no configured host in it."""
    text = redact_endpoints(f"{NOTHING}{why}", get_oneprovider_config())
    return ValueError(bound_message(text))


def _check_inputs(file_arg: str, site_arg: str) -> None:
    if not file_arg:
        raise _refused("file_id_or_path is empty. Give a path, /<space_name>/<path>, or a file id.")
    if "/" in file_arg and not file_arg.startswith("/"):
        raise _refused(f"Paths must start with '/': /<space_name>/<path> (got {_shown(file_arg)}).")
    if file_arg.startswith("/") and len([part for part in file_arg.split("/") if part]) < 2:
        raise _refused(
            f"{_shown(file_arg)} is a whole space. Give a file or a directory in it, "
            "/<space_name>/<path>."
        )
    if not site_arg:
        raise _refused("site is empty. Give the name or the id of the site to free storage at.")


def _refuse_the_site_that_keeps(here: _Site, said: str) -> None:
    """Refuse to free a site when it is the only one that the user's words for the copies that
    have to stay name (design/69): of two sites in one request, small models freed the last."""
    text = said.lower()
    named = set()
    # the longest first, so that krakow is not read in krakow-2
    for pid, name in sorted(here.names.items(), key=lambda site: -len(site[1])):
        for word in (name.lower(), pid.lower()):
            text, times = re.subn(rf"(?<![\w-]){re.escape(word)}(?![\w-])", " ", text)
            named |= {pid} if times else set()
    if named != {here.id}:
        return
    this = here.names[here.id]
    others = [name for pid, name in here.names.items() if pid != here.id]
    only = f" The other site is {others[0]}." if len(others) == 1 else ""
    raise _refused(
        f"the copies at {this} have to stay, by the user's words that you gave "
        f"({json.dumps(said.strip(), ensure_ascii=False)}), and site is {this}. Read the request "
        f"again: site is where the user wants the space back.{only}"
    )


async def _site(file_arg: str, file_id: str, asked: str) -> _Site:
    """The site by its id or its exact name, among those of the file's space. No other name is
    taken for one: where one is close, the call for it is shown."""
    parts = _file_id_parts(file_id)
    listed = await _providers_of_space(parts[1]) if parts else None
    if listed is None:
        return _Site(asked, {})  # its id, or no site of the distribution: `_refuse_a_loss`
    names = {pid: name or pid for name, pid in listed}
    if asked in names:
        return _Site(asked, names)
    ids = [pid for pid, name in names.items() if name == asked]
    if len(ids) == 1:
        return _Site(ids[0], names)
    sites = ", ".join(f"{name} (id {pid})" for pid, name in names.items())
    if ids:
        raise _refused(f"{len(ids)} sites have the name {_shown(asked)}. Give the id: {sites}.")
    same = [name for name in names.values() if name.casefold() == asked.casefold()]
    close = same[0] if len(same) == 1 else nearest_name(asked, names.values())
    call = f" If {close} is meant, the call is {_call(file_arg, close)}." if close else ""
    raise _refused(f"{_shown(asked)} is not a site of this space. Its sites: {sites}.{call}")


def _call(file_arg: str, site: str) -> str:
    quoted = lost_writes.quoted
    return f"{TOOL}(file_id_or_path={quoted(file_arg)}, site={quoted(site)})"


# --- what is there, and where else ---------------------------------------------------------------


async def _files_in(path: str, directory_id: str, here: _Site) -> list[_File]:
    """Every regular file under the directory, at any depth; refused when there are more than
    MAX_FILES (or what FREE_ENV says), or when some cannot be seen: Onedata would try those
    too."""
    files: list[_File] = []
    token: str | None = None
    most = limit_of(FREE_ENV, MAX_FILES)
    while True:
        page = await list_files_recursively(
            path,
            attributes=["fileId", "path", "type", "size"],
            limit=min(LIST_PAGE, most + 1 - len(files)),
            token=token,
            parent_id=directory_id,
        )
        if hidden := page.get("inaccessiblePaths"):
            raise _refused(
                f"a part of {_shown(path)} cannot be read, so its files cannot be checked: "
                f"{_shown(str(hidden[0]))}."
            )
        files += [
            _File(f["fileId"], f"{path.rstrip('/')}/{str(f['path']).lstrip('/')}", f.get("size"))
            for f in page.get("files") or []
            if f.get("type", "REG") == "REG"
        ]
        if len(files) > most:
            raise _refused(_too_many(path, files, here))
        token = page.get("nextPageToken")
        if not token or page.get("isLast"):
            return files


def _too_many(path: str, files: Sequence[_File], here: _Site) -> str:
    inside = [f.path.removeprefix(path.rstrip("/") + "/").split("/") for f in files]
    first = next((parts[0] for parts in inside if len(parts) > 1), None)
    way = (
        "one subdirectory at a time, beginning with "
        + _call(f"{path.rstrip('/')}/{first}", here.name())
        if first
        else "one file at a time: it has no subdirectory among them"
    )
    return (
        f"{_shown(path)} holds more than {limit_of(FREE_ENV, MAX_FILES)} files, the most that "
        "one call can check. "
        f"Make the call for {way}."
    )


async def _copies(files: Iterable[_File], here: _Site) -> list[_Copy]:
    limit = asyncio.Semaphore(CONCURRENCY)

    async def one(file: _File) -> _Copy:
        async with limit:
            body = await get_file_distribution(file.id)
        dist = parse_distribution(body, file.size)
        listed = body.get("distributionPerProvider") if isinstance(body, dict) else None
        unread = set(dist.failed)
        if here.id not in (listed or {}):
            unread.add(here.id)
        whole = dist.covering - {here.id}
        held = dist.covered.get(here.id, 0)
        return _Copy(file, held, dist.size, whole, frozenset(unread))

    return list(await asyncio.gather(*map(one, files)))


async def _refuse_a_loss(
    there: Sequence[_Copy], copies: Sequence[_Copy], path: str, here: _Site, *, directory: bool
) -> None:
    """Refuse the whole call when one of the files would be lost, or that cannot be told."""
    unread = [c for c in there if here.id in c.unread or (not c.whole_at and c.unread)]
    if unread:
        first = unread[0]
        which = here.id if here.id in first.unread else sorted(first.unread)[0]
        raise _refused(
            f"what {here.name(which)} holds of {_shown(first.file.path)} is not known: "
            f"{here.name(which)} could not be read. {tool_call.next_step()}"
        )
    alone = [c for c in there if not c.whole_at]
    if not alone:
        return
    first = alone[0]
    if first.bytes < first.size:
        raise _refused(
            f"no site has a complete copy of {_shown(first.file.path)}: {here.name()} holds "
            f"{first.bytes} of {first.size} bytes, and removing them could lose data. Tell the "
            "user that."
        )
    what = _shown(path)
    if directory:
        names = [c.file.path.removeprefix(path.rstrip("/") + "/") for c in alone[:MAX_SHOWN]]
        more = f" and {len(alone) - len(names)} more" if len(alone) > len(names) else ""
        some = f"{len(alone)} of the {len(copies)} files"
        if len(alone) == len(copies):
            some = "the only file" if len(alone) == 1 else f"all {len(alone)} files"
        what = f"{some} in {what} ({', '.join(names)}{more})"
    them, they = ("them", "They") if len(alone) > 1 else ("it", "It")
    target = here.others[0] if here.others else None
    move = ""
    one = len(here.others) == 1
    if target and one and await tool_call.offers("schedule_file_replication"):
        quoted = lost_writes.quoted
        move = (
            f" If they want the data at {target} instead, copy {them} there first, "
            f"schedule_file_replication(file_id_or_path={quoted(first.file.path)}, "
            f"target_provider_id={quoted(target)}), then make this call again."
        )
    elif target:
        sites = ", ".join(here.others)
        move = f" {they} must first be copied to another site ({sites}); then make this call again."
    raise _refused(
        f"{here.name()} has the only complete copy of {what}, so removing it would lose the data. "
        f"Tell the user that.{move} If they asked for the files to be gone at every site, that is "
        "a deletion, which this tool does not do."
    )


# --- the eviction --------------------------------------------------------------------------------


async def _evict(file_id: str, left: Sequence[_Copy], here: _Site) -> str | None:
    """The new transfer's id; None when its answer was lost and the copies are gone already.
    Asked for twice, an eviction does no harm: so it is sent once more after a lost answer."""

    async def send() -> Any:
        answer = await create_transfer(file_id, "eviction", evicting_provider_id=here.id, look=True)
        return answer["transferId"]

    async def gone() -> Any:
        return lost_writes.NOT_MADE if await _still(left, here) else True

    try:
        return await send()
    except OnedataApiError as error:
        if _permission_refused(error):
            raise _refused(
                "this server's user may not free storage in this space: the space privilege "
                "space_schedule_eviction is missing, or the token is read-only. Calling again "
                "will not help: tell the user so. An administrator of the space can give the "
                "privilege."
            ) from error
        if not lost_writes.answer_lost(error):
            raise
        asked = lost_writes.Write(
            nothing="Nothing was removed",
            seen=f"{here.name()} still held the data",
            what=f"the storage at {here.name()} is being freed",
            then=AGAIN,
        )
        found = await lost_writes.settle(error, asked, gone, send)
        if isinstance(found, lost_writes.Repeated):
            return found.answer
        lost_writes.made(error, "the storage is free, so do not make this call again.")
        return None


async def _still(copies: Sequence[_Copy], here: _Site) -> list[_Copy]:
    """Those of which the site still holds something, or that could not be read."""
    limit = asyncio.Semaphore(CONCURRENCY)

    async def one(copy: _Copy) -> bool:
        async with limit:
            try:
                dist = parse_distribution(await get_file_distribution(copy.file.id), copy.size)
            except Exception:  # noqa: BLE001 - not seen to be gone
                return True
        return here.id not in dist.covered or dist.covered[here.id] > 0 or here.id in dist.failed

    there = await asyncio.gather(*map(one, copies))
    return [copy for copy, still in zip(copies, there, strict=True) if still]


async def _until_ended(
    transfer: str | None, left: Sequence[_Copy], here: _Site, deadline: float
) -> tuple[list[_Copy], bool]:
    """What is left of the copies once the transfer has ended, they are gone or the time is up;
    and whether it is still at work. Its status says no more than that."""
    if transfer is None:
        return await _still(left, here), False
    while True:
        try:
            status = (await get_transfer(transfer)).get("transferStatus")
        except (OnedataError, AttributeError):  # read again at the next poll
            status = None
        ended = status in ENDED
        last = _monotonic() + POLL_S >= deadline
        if ended or last or len(left) <= FEW:
            left = await _still(left, here)
        if ended or last or not left:
            return list(left), bool(left) and not ended
        await _sleep(POLL_S)


async def _rules(left: Sequence[_Copy], here: _Site) -> dict[str, _Rule]:
    """By file id, a placement rule that may hold the file's copy at the site: one whose expression
    a storage there meets. Best effort: a rule that cannot be read is not named."""
    read: dict[str, _Rule | None] = {}

    async def rule(file: _File, rule_id: str) -> _Rule | None:
        body = await get_qos_requirement(rule_id)
        expression, copies = str(body.get("expression")), body.get("replicasNum") or 1
        matching = await providers_matching(file.id, expression)
        if matching is None or here.id not in matching:
            return None
        needs = copies >= len(matching) or set(matching) == {here.id}
        return _Rule(rule_id, expression, copies, needs)

    out: dict[str, _Rule] = {}
    for copy in left[:MAX_RULED]:
        try:
            summary = await get_file_qos_summary(copy.file.id)
            for rule_id in summary.get("requirements") or {}:
                if rule_id not in read:
                    read[rule_id] = await rule(copy.file, rule_id)
                found = read[rule_id]
                if found and (copy.file.id not in out or found.needs):
                    out[copy.file.id] = found
        except (OnedataError, AttributeError):
            continue
    return out


# --- the answers ---------------------------------------------------------------------------------


def _count(n: int, one: str, many: str | None = None) -> str:
    return f"1 {one}" if n == 1 else f"{n} {many or one + 's'}"


def _complete_at(copies: Sequence[_Copy], here: _Site) -> tuple[list[str], str]:
    """The sites that hold every one of these files in full, and how a sentence names them; where
    none holds them all, the sites that hold some, said so."""
    seen = Counter(pid for c in copies for pid in c.whole_at)
    every = sorted(here.name(p) for p, n in seen.items() if n == len(copies))
    if every:
        return every, " and ".join(every)
    some = sorted(here.name(p) for p in seen)
    return some, f"one of these sites: {', '.join(some)}"


def _nothing_there(copies: Sequence[_Copy], here: _Site, *, directory: bool) -> dict[str, Any]:
    sites, said = _complete_at(copies, here) if copies else ([], "")
    if not copies:
        note = "The directory holds no files, so there was nothing to free."
    else:
        what = "these files" if directory else "this file"
        note = f"{here.name()} holds no data of {what}, so there was nothing to free."
        note += f" {'Each' if directory else 'It'} is complete at {said}." if sites else ""
    return {
        "site": here.name(),
        "freed_files": 0,
        "freed_bytes": 0,
        "complete_copies_at": sites,
        "note": note,
    }


def _rule_said(rule: _Rule) -> str:
    copies = _count(rule.copies, "copy", "copies")
    return f"requirement {rule.id} ({rule.expression!r}, {copies})"


LEAVE_THE_RULE = (
    "Onedata keeps a copy that a rule holds. Tell the user that, and which rule it is. Leave the "
    "rule as it is unless the user asks for its removal."
)


def _nothing_went(
    left: Sequence[_Copy],
    rules: dict[str, _Rule],
    path: str,
    here: _Site,
    tries: int,
    spent: float,
) -> OnedataError | ValueError:
    held = [rules[c.file.id] for c in left if c.file.id in rules]
    if len(held) == len(left) or (held and len(left) > MAX_RULED):
        which = " and ".join(dict.fromkeys(map(_rule_said, held)))
        whose = "copy" if len(left) == 1 else "copies"
        return _refused(
            f"a placement rule holds the {whose} at {here.name()}, {which}. {LEAVE_THE_RULE}"
        )
    text = (
        f"Nothing was removed yet: asked {_count(tries, 'time')} in {spent:.0f} s, Onedata left "
        f"the data of {_shown(path)} at {here.name()} and gave no reason. It does so when the copy "
        f"was made only just now, or a file is open. {AGAIN} If it is no different then, tell the "
        "user that the storage was not freed."
    )
    return OnedataError(bound_message(redact_endpoints(text, get_oneprovider_config())))


async def _answer(
    there: Sequence[_Copy],
    left: Sequence[_Copy],
    rules: dict[str, _Rule],
    here: _Site,
    *,
    at_work: bool,
    failed: str,
    spent: float,
) -> dict[str, Any]:
    kept = {c.file.id for c in left}
    freed = [c for c in there if c.file.id not in kept]
    sites, said = _complete_at(freed or there, here)
    notes = []
    if freed:
        notes.append(
            f"{here.name()} no longer holds data of "
            + (
                f"this file. The file itself stays: it is complete at {said}."
                if len(there) == 1
                else f"{'this file' if len(freed) == 1 else f'these {len(freed)} files'}. "
                f"The files themselves stay: each is complete at {said}."
            )
        )
    answer: dict[str, Any] = {
        "site": here.name(),
        "freed_files": len(freed),
        "freed_bytes": sum(c.bytes for c in freed),
        "complete_copies_at": sites,
    }
    if left:
        answer["still_at_site"] = {
            "files": len(left),
            "bytes": sum(c.bytes for c in left),
            "examples": [
                {"path": c.file.path, "bytes": c.bytes}
                | ({"held_by_rule": rules[c.file.id].id} if c.file.id in rules else {})
                for c in left[:MAX_SHOWN]
            ],
        }
        are = "is" if len(left) == 1 else "are"
        notes.append(f"{_count(len(left), 'file')} {are} still at {here.name()}.")
        held = list(dict.fromkeys(_rule_said(r) for r in rules.values()))
        if at_work:
            notes.append(f"After {spent:.0f} s Onedata is still at work on it. {AGAIN}")
        elif failed:
            notes.append(f"Another try failed: {failed}")
        elif held:
            notes.append(f"A placement rule holds a copy there: {'; '.join(held)}.")
            notes.append(LEAVE_THE_RULE)
        else:
            notes.append(f"Onedata gave no reason. {AGAIN}")
    if freed:
        reading = f"Reading a file's content at {here.name()} copies it back there"
        look = "; get_file_distribution shows where its data are without that"
        offered = await tool_call.offers("get_file_distribution")
        notes.append(f"{reading}{look if offered else ''}.")
    return {**answer, "note": " ".join(notes)}
