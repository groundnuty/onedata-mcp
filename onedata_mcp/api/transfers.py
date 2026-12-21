"""
Transfers API client for Oneprovider.

Endpoints (Onedata 25.0, oneprovider-swagger):
- GET /spaces/{sid}/transfers      -> get_all_transfers (returns IDs only)
- GET /transfers/{tid}             -> get_transfer (per-transfer detail)
- POST /transfers                  -> create_transfer (schedule_file_replication)
- GET /data/{id}/distribution      -> after a schedule, what the target holds (report_target)

Note: list_space_transfers requires the `space_view_transfers` privilege on
the calling token. State filter values are: 'waiting', 'ongoing', 'ended'
(NOT 'completed' / 'failed' / 'all' — paper spec §3.8 was wrong).

The list endpoint returns IDs only; agents needing source/dest/state/bytes
must follow up with get_transfer per id. We expose both as separate tools
to keep the cost of the list call bounded.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Literal

from onedata_mcp.api.files import (
    _file_id_for,
    _file_id_parts,
    _id_space_note,
    _incomplete_file_id_message,
    get_file_attributes,
    get_file_distribution,
)
from onedata_mcp.api.spaces import resolve_space_id_or_name
from onedata_mcp.config import get_oneprovider_config
from onedata_mcp.utils import (
    OnedataApiError,
    OnedataError,
    bound_message,
    id_segment,
    redact_endpoints,
    request,
)

logger = logging.getLogger(__name__)

TransferState = Literal["waiting", "ongoing", "ended"]


async def list_space_transfers(
    space_id: str,
    *,
    state: TransferState = "ongoing",
    limit: int = 100,
    page_token: str | None = None,
) -> dict[str, Any]:
    """List transfer IDs in a space.

    Args:
        space_id: Onedata space ID.
        state: One of 'waiting', 'ongoing', 'ended'. Default 'ongoing'.
        limit: 1..1000. Default 100.
        page_token: Continuation token from a previous response's
            `nextPageToken`.

    Response shape:
        {
          "transfers": ["<tid>", ...],
          "nextPageToken": "<token>" | null
        }
    """
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")

    config = get_oneprovider_config()
    space_segment = id_segment(space_id, "space id")
    params: dict[str, Any] = {"state": state, "limit": limit}
    if page_token:
        params["page_token"] = page_token
    response = await request(
        config,
        "GET",
        f"/spaces/{space_segment}/transfers",
        params=params,
    )
    return response["body"]


# In list_space_transfers' answer when the default listing, ongoing transfers, is empty (M-64): a
# model that did not choose the state read `{"transfers": []}` as "no transfers at all" and
# reported the brief's ended transfer missing. The note says which state was listed and how the
# others are listed, with the tool's own parameter and values; it names no other tool.
EMPTY_ONGOING_NOTE = (
    "No transfer in this space is ongoing now. Transfers that have ended are listed with "
    'state="ended", and those waiting to start with state="waiting".'
)


def with_empty_listing_note(body: Any, *, state: str, page_token: str | None) -> Any:
    """list_space_transfers' answer, with `note` (EMPTY_ONGOING_NOTE) when it listed ongoing
    transfers from the start (no page token sent), and the page holds none and says no more
    follow. A later page, another state, a page with ids or a `nextPageToken`, or an answer of
    another shape is returned as it is."""
    if state != "ongoing" or page_token or not isinstance(body, dict):
        return body
    if body.get("transfers") != [] or body.get("nextPageToken"):
        return body
    return {**body, "note": EMPTY_ONGOING_NOTE}


# --- list_space_transfers' file filter (M-77) ---------------------------------------------------
#
# Onedata 25.0 lists a space's transfers by state only (`get_all_transfers`: state, limit,
# page_token; the swagger has no file filter), and a listed id says nothing about its file. To
# find the transfer that copied a file, models read the listed transfers one by one: Qwen4 12 to
# 40 a trial and 44 on PPAM's P4, Inkling 285 there, Nanbeige up to 90, reading on past the right
# one until the served context ran out (M-77, three families). With `file`, the server reads the
# transfers itself and answers with the file's transfers only, newest first, with a count and
# each one's detail: no model pages through transfers of other files. Every state is read, so a
# model need not know that a finished transfer is listed apart.
#
# The read is bounded (after the external review of batches 2 and 3): by count (MAX_FILE_SCAN
# transfers), by pages (MAX_FILE_SCAN_PAGES, empty ones included, which are followed while they
# carry a token), and by time (FILE_SCAN_BUDGET_S, well under the ~180 s many MCP clients allow a
# call), every request, the file's lookup included, given only what is left of it. A token the
# provider gives twice ends that state's listing, and an id seen twice (a transfer that moved
# from one state to the next during the scan) is read once. An answer never says "none" of
# transfers it did not read: a page whose reads the budget cut is read again by the next call,
# unless it was the call's first (read again, it would be cut again): its unread transfers are
# then counted as such, and the read goes on after it.
MAX_FILE_SCAN = 1000  # transfers one filtered call reads, every state together
MAX_FILE_SCAN_PAGES = 50  # listing pages one filtered call asks for, empty ones included
FILE_SCAN_BUDGET_S = 60.0  # and for how long, every request bounded by what is left
FILE_SCAN_PAGE = 32  # transfers listed per page of the scan: two rounds of detail reads
FILE_SCAN_CONCURRENCY = 16
FILE_SCAN_STATES: tuple[TransferState, ...] = ("waiting", "ongoing", "ended")
# What a filtered answer keeps of each transfer's detail: what it did, to which provider, its
# status and its times. The byte and file counters and the histograms stay with get_transfer.
FILE_TRANSFER_FIELDS = (
    "filePath",
    "type",
    "transferStatus",
    "replicatingProviderId",
    "evictingProviderId",
    "scheduleTime",
    "startTime",
    "finishTime",
)
# A cut filtered answer's page token: `<state>:<tag>:<Onedata's token>`, the tag bound to the
# space and the file (`_scan_tag`), so a token reads on only the listing it came from.
_SEP = ":"
_NOT_READ = object()  # a detail read the budget did not let start, or cut


def _scan_tag(space_id: str, file_id: str) -> str:
    return hashlib.sha256(f"{space_id}\0{file_id}".encode()).hexdigest()[:12]


def _holding_directory(directory: Any, path: str) -> bool:
    """Whether `directory` is an absolute path, below the root, that holds `path`."""
    if not isinstance(directory, str) or not directory.startswith("/"):
        return False
    stem = directory.rstrip("/")
    return bool(stem.strip("/")) and path.startswith(stem + "/")


def _after(state: TransferState, tag: str, next_token: str | None) -> str:
    """The token that reads on after a page of `state`: its next page, or the next state's
    first; "" when the page was the last state's last."""
    if next_token is not None:
        return f"{state}{_SEP}{tag}{_SEP}{next_token}"
    later = FILE_SCAN_STATES[FILE_SCAN_STATES.index(state) + 1 :]
    return f"{later[0]}{_SEP}{tag}{_SEP}" if later else ""


def _same_id(a: Any, b: str) -> bool:
    """File ids are hex in either case (`files._file_id_parts`)."""
    return isinstance(a, str) and a.lower() == b.lower()


def _when(body: dict[str, Any]) -> float | None:
    """When a transfer was scheduled (else started), for the newest-first order."""
    for key in ("scheduleTime", "startTime"):
        value = body.get(key)
        if isinstance(value, int | float) and not isinstance(value, bool):
            return float(value)
    return None


def _newest_first(item: tuple[str, dict[str, Any]]) -> tuple[bool, float, bool, float, str]:
    """The filtered answer's order (design/27): newest first by when the transfer was scheduled
    (`_when`; none last). 25.0 gives its times in whole seconds, and lists the ended transfers
    of one second by transfer id, so transfers scheduled in the same second follow in a fixed
    order, not the order the scan met them in: one not finished yet (no positive `finishTime`)
    first, then the later finish first, then by id, as 25.0's own listing of one second does
    (its link key is the inverted finish time and the id's first characters)."""
    transfer_id, body = item
    when = _when(body)
    finish = body.get("finishTime")
    finished = isinstance(finish, int | float) and not isinstance(finish, bool) and finish > 0
    return (
        when is None,
        -(when or 0.0),
        finished,
        -(float(finish) if finished else 0.0),
        transfer_id,
    )


_TOKEN_NOT_OURS = (
    "With file, page_token is only the nextPageToken of an earlier answer about the same file, "
    "which reads on where that answer stopped. Leave page_token out to read the file's transfers "
    "from the newest."
)


def _scan_token(page_token: str | None) -> tuple[int, str, str | None] | None:
    """A filtered answer's page token as (the index of its state, its tag, Onedata's token);
    None with no token. Any other value is refused."""
    if not page_token:
        return None
    state, sep, rest = page_token.partition(_SEP)
    tag, sep2, token = rest.partition(_SEP)
    if not sep or not sep2 or state not in FILE_SCAN_STATES or not tag:
        raise ValueError(_TOKEN_NOT_OURS)
    return FILE_SCAN_STATES.index(state), tag, token or None


async def _within(deadline: float, awaitable: Any) -> Any:
    """`awaitable`, given only what is left before `deadline` (TimeoutError when none is)."""
    remaining = deadline - _monotonic()
    if remaining <= 0:
        if asyncio.iscoroutine(awaitable):
            awaitable.close()
        raise TimeoutError("the filtered listing's time budget is used up")
    return await _wait_for(awaitable, remaining)


async def transfers_of_file(
    space_id: str,
    file: str,
    *,
    limit: int = 100,
    page_token: str | None = None,
) -> dict[str, Any]:
    """The transfers of one file in a space, newest first: those of the file itself (by its id,
    in either case: an earlier file at the same path is another file) and of the directories
    that hold it (by their absolute paths, the space's root included; such a transfer covers the
    file), read by the server (M-77). A transfer whose `spaceId` names another space is not one.
    Onedata 25.0 gives a transfer's `fileId` as the file's id and its `filePath` as the file's
    absolute path (the stored ST4 fixtures).

    `file` is a path (`/<space_name>/<path>`) or a file id, as the file tools take it; a file
    in another space than `space_id` is refused. Every state is read: waiting, ongoing, ended.
    The read is bounded (MAX_FILE_SCAN, MAX_FILE_SCAN_PAGES, FILE_SCAN_BUDGET_S); when more is
    left, the answer says so and gives a `nextPageToken` that reads on, bound to this space and
    file (`_scan_token`). A transfer whose detail cannot be read is counted, and the answer says
    that one of the file's may be among them. `limit` caps the number of the file's transfers
    listed; `count` is all of them.
    """
    resume = _scan_token(page_token)
    deadline = _monotonic() + FILE_SCAN_BUDGET_S
    try:
        attributes, file_read_as = await _file_in_space(space_id, file, deadline)
    except TimeoutError:
        raise OnedataError(
            f"{_shown(file)} could not be looked up within {FILE_SCAN_BUDGET_S:.0f} s; call again."
        ) from None
    file_id = attributes.get("fileId")
    path = attributes.get("path")
    if not isinstance(file_id, str) or not file_id or not isinstance(path, str) or not path:
        raise OnedataError(f"The provider did not give the id and path of {_shown(file)}.")
    parts = _file_id_parts(file_id)
    if parts is not None and parts[1] != space_id:
        raise ValueError(
            f"{_shown(file)} is not in the space given as space_id: it is in the space its path "
            f"starts with ({path}). Give that space as space_id."
        )
    tag = _scan_tag(space_id, file_id)
    first, token = 0, None
    if resume is not None:
        first, resume_tag, token = resume
        if resume_tag != tag:
            raise ValueError(
                "This page_token is from an answer about another file or space; it reads on "
                "only that listing. Leave page_token out to read this file's transfers from the "
                "newest."
            )

    scan = _Scan()
    semaphore = asyncio.Semaphore(FILE_SCAN_CONCURRENCY)

    async def detail(transfer_id: str) -> Any:
        async with semaphore:
            try:
                body = await _within(deadline, get_transfer(transfer_id))
            except TimeoutError:
                return _NOT_READ
            except OnedataApiError:
                return None
        return body if isinstance(body, dict) else None

    for state in FILE_SCAN_STATES[first:]:
        seen_tokens = {token} if token else set()
        while scan.cut is None:
            if (
                scan.listed >= MAX_FILE_SCAN
                or scan.pages >= MAX_FILE_SCAN_PAGES
                or _monotonic() >= deadline
            ):
                scan.cut = f"{state}{_SEP}{tag}{_SEP}{token or ''}"
                break
            try:
                page = await _within(
                    deadline,
                    list_space_transfers(
                        space_id,
                        state=state,
                        limit=min(MAX_FILE_SCAN - scan.listed, FILE_SCAN_PAGE),
                        page_token=token,
                    ),
                )
            except TimeoutError:
                scan.cut = f"{state}{_SEP}{tag}{_SEP}{token or ''}"
                break
            scan.pages += 1
            if state not in scan.states:
                scan.states.append(state)
            listed = page.get("transfers") if isinstance(page, dict) else None
            # each id once, even one a page lists twice (the second verification)
            ids = list(
                dict.fromkeys(
                    t for t in listed or [] if isinstance(t, str) and t and t not in scan.seen
                )
            )
            scan.seen.update(ids)
            scan.listed += len(ids)
            bodies = await asyncio.gather(*(detail(t) for t in ids))
            cut_here = any(body is _NOT_READ for body in bodies)
            next_token = page.get("nextPageToken") if isinstance(page, dict) else None
            if not isinstance(next_token, str) or not next_token:
                next_token = None
            if cut_here and scan.read > 0:
                # The budget cut this page after earlier transfers were read: none of it counts,
                # and the next call reads it again from its start (no match is listed twice).
                scan.cut = f"{state}{_SEP}{tag}{_SEP}{token or ''}"
                break
            # Read in full, or cut before this call read any transfer: read again from its
            # start, it would be cut again (the verification of the review), so its unread
            # transfers are counted as such and the read goes on after it.
            for transfer_id, body in zip(ids, bodies, strict=True):
                scan.read += 1
                if body is None or body is _NOT_READ:
                    scan.unread += 1
                elif _of_file(body, space_id, file_id, path):
                    scan.found.append((transfer_id, body))
            if next_token is not None and next_token in seen_tokens:
                scan.repeated.append(state)
                next_token = None
            if cut_here:
                scan.cut = _after(state, tag, next_token)
                break
            if next_token is None:
                token = None
                break
            seen_tokens.add(next_token)
            token = next_token
        if scan.cut is not None:
            break
    if scan.cut == "":
        scan.cut = None  # the last state's last page: nothing is left to read

    found = sorted(scan.found, key=_newest_first)
    listed = found[:limit]
    answer: dict[str, Any] = {
        "file": path,
        "count": len(found),
        "transfers": [transfer_id for transfer_id, _ in listed],
        "detail": {
            transfer_id: {key: body[key] for key in FILE_TRANSFER_FIELDS if key in body}
            for transfer_id, body in listed
        },
        "note": _file_transfers_note(path, file_id, found, len(listed), scan),
    }
    if file_read_as is not None:
        answer["read_as"] = file_read_as
    if scan.cut is not None:
        answer["nextPageToken"] = scan.cut
    return answer


# --- `file` given as a path under the space (M-103) ----------------------------------------------
#
# In phase B's round 1 eight filtered calls gave `file` as the trial directory's path without the
# space before it, with `space_id` naming the space: `/logs-x/p3/result.bin` seven times (Qwen3.6
# P3 and P4, Nanbeige P3), drawing `Path "/logs-x/p3/result.bin" not found`, and once
# `logs-x/p3/result.bin`, refused before any request ("Paths must start with '/'"). Each next
# call gave the whole path. The tool now takes that step itself, by the rule batches 2 to 5 use
# for a path in another form (M-59, M-76, M-89, M-12): the value's own reading first; the reading
# under the space only when the own one names nothing; and the answer says so.

# What the answer says when `file` was read under the space (M-103). It names no path, no tool and
# no digit, and neither "transfer" nor "fulfilled": PPAM's P3 reads an answer with either word as
# reporting the rule's effect, and models echo a tool's words.
FILE_READ_AS = (
    "The file's path, as given, names no file, so it was read as a path under the space given "
    "as space_id."
)


async def _file_in_space(
    space_id: str, file: str, deadline: float
) -> tuple[dict[str, Any], str | None]:
    """The `fileId` and `path` attributes of the file `file` names, and FILE_READ_AS when it was
    read under the space `space_id` (None when read as given).

    - A value without a '/' is a file id, read as before (refused when no file id can be it).
    - A path with a '.' or '..' part is refused before any request, in either reading (the file
      tools refuse such parts, C-7; batch 4's rule for M-89). Empty parts are dropped ('//' adds
      none); a trailing '/' is kept. A path with neither goes out byte for byte as before.
    - A path that starts with '/' is looked up as given first. Only when that lookup answers a
      structured not-found (FileNotFoundError), and the path's first part is not the space's own
      name (then it was already under the space), is it read under the space:
      `/<space name>/<path>`.
    - A path without its leading '/' has no reading as given (the file tools refuse it), so it is
      read under the space at once, unless its first part is the space's name (that form was not
      seen, and its refusal already says what to add).

    Whenever the reading under the space cannot be made (the space's name could not be read) or
    names nothing, the error is the one the value as given got: `Path "..." not found` for the
    path as given, or the refusal of a path without its '/', so no error names a path the caller
    did not give. Nothing is remembered between calls: a later page of the same `file` takes the
    same reading again."""

    async def look_up(value: str) -> dict[str, Any]:
        return await _within(
            deadline, get_file_attributes(value, attributes=["fileId", "path"], copied_id=True)
        )

    if "/" not in file:
        return await look_up(file), None
    parts = [part for part in file.split("/") if part]
    if any(part in (".", "..") for part in parts):
        raise ValueError(
            f"file {_shown(file)} has a '.' or '..' part: give the file's path "
            "/<space_name>/<path> without them, or its id."
        )
    trailing = "/" if file.endswith("/") and parts else ""
    if file.startswith("/"):
        as_given = "/" + "/".join(parts) + trailing
        try:
            return await look_up(as_given), None
        except FileNotFoundError as not_found:
            under = await _under_space(space_id, parts, trailing, deadline)
            if under is None:
                raise
            try:
                return await look_up(under), FILE_READ_AS
            except TimeoutError:
                raise
            except Exception:  # noqa: BLE001 - the error is the one the path as given got
                raise not_found from None
    refusal = ValueError(_incomplete_file_id_message(file))
    under = await _under_space(space_id, parts, trailing, deadline)
    if under is None:
        raise refusal
    try:
        return await look_up(under), FILE_READ_AS
    except TimeoutError:
        raise
    except Exception:  # noqa: BLE001 - the error is the one the value as given got
        raise refusal from None


async def _under_space(
    space_id: str, parts: list[str], trailing: str, deadline: float
) -> str | None:
    """The path `parts` name under the space `space_id`: `/<space name>/<parts>`. None when its
    first part is the space's own name, or the space's name cannot be read (one request, the
    provider's `GET /spaces/{sid}`, on this path only)."""
    from onedata_mcp.api.spaces import get_space_providers

    if not parts:
        return None
    try:
        body = await _within(deadline, get_space_providers(space_id))
    except TimeoutError:
        raise
    except Exception:  # noqa: BLE001 - no name, no second reading: the first error stands
        return None
    name = body.get("name") if isinstance(body, dict) else None
    if not isinstance(name, str) or not name or "/" in name or name in (".", ".."):
        return None
    if parts[0] == name:
        return None
    return f"/{name}/" + "/".join(parts) + trailing


@dataclass
class _Scan:
    """What one filtered read has done so far."""

    listed: int = 0  # ids taken from the listing's pages
    read: int = 0  # of them, those whose detail was read or failed (not cut by the budget)
    unread: int = 0  # of them, those whose detail could not be read
    pages: int = 0
    states: list[str] = field(default_factory=list)  # the states whose listing was asked for
    repeated: list[str] = field(default_factory=list)  # states whose listing repeated a token
    seen: set[str] = field(default_factory=set)
    found: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    cut: str | None = None  # the token that reads on, when the read stopped at a bound


def _of_file(body: dict[str, Any], space_id: str, file_id: str, path: str) -> bool:
    space = body.get("spaceId")
    if isinstance(space, str) and space and space != space_id:
        return False
    return _same_id(body.get("fileId"), file_id) or _holding_directory(body.get("filePath"), path)


def _states_phrase(states: list[str]) -> str:
    if not states:
        return "no state's listing reached"
    if len(states) == 1:
        return states[0]
    return f"{', '.join(states[:-1])} and {states[-1]}"


def _file_transfers_note(
    path: str,
    file_id: str,
    found: list[tuple[str, dict[str, Any]]],
    listed: int,
    scan: _Scan,
) -> str:
    """What a filtered answer holds, in words: how many of the transfers read are the file's,
    in which states, how many of those are of a directory holding it, and what was not read."""
    states = _states_phrase(scan.states)
    if found:
        sentences = [
            f"The transfers of {path}, newest first: {len(found)} of the {scan.read} transfers "
            f"of this space read ({states})."
        ]
        of_directories = sum(1 for _, body in found if not _same_id(body.get("fileId"), file_id))
        if of_directories:
            verb = "is" if of_directories == 1 else "are"
            sentences.append(
                f"{of_directories} of them {verb} of a directory that holds the file (its "
                "filePath says which): a directory's transfer covers the files in it, and its "
                "type and transferStatus say what it did."
            )
        if listed < len(found):
            sentences.append(f"The newest {listed} are listed (limit).")
    else:
        sentences = [
            f"No transfer of {path} is among the {scan.read} transfers of this space read "
            f"({states})."
        ]
    for state in scan.repeated:
        sentences.append(
            f"The provider gave the same page token twice in its listing of {state} transfers, "
            "so that listing was read once, up to there."
        )
    if scan.unread and found:
        sentences.append(
            f"{scan.unread} of the transfers could not be read, so the list may miss one."
        )
    elif scan.unread:
        sentences.append(
            f"{scan.unread} of the transfers could not be read, so one of the file's may be "
            "among them; a later call may read them."
        )
    if scan.cut is not None:
        sentences.append(
            f"This call reads at most {MAX_FILE_SCAN} transfers, for at most "
            f"{FILE_SCAN_BUDGET_S:.0f} s, so the rest of the space's transfers were not read. "
            + (
                "To look among them too, call again with page_token set to nextPageToken."
                if found
                else "To read on, call again with page_token set to nextPageToken."
            )
        )
    return " ".join(sentences)


# A transfer's id as op-worker 25.0 makes it: `transfer:start_for_user` creates the transfer's
# document with no key, and cluster-worker's `datastore_model:save` gives it `datastore_key:new()`
# (op-worker tag 25.0, and cluster-worker `95586a23368b`, the commit 25.0 pins): random hex of
# `datastore_doc_key_length` bytes (16 by default), "ch", and a 2-byte routing label in hex. A key
# made before 19.02.1 has no label, and the length is configurable, so only a value that no such
# key can be is refused (M-68). The source does not show the encoder's case (a NIF writes the
# hex), so either case passes. The label is random, not a check: a changed digit passes the shape
# and draws the hint after Onedata's 404 instead.
_TRANSFER_ID = re.compile(r"[0-9A-Fa-f]+(?:ch[0-9A-Fa-f]{4})?")
# Where a refused or unknown transfer id is to be copied again from (the file tools' words).
_COPY_TRANSFER_ID_AGAIN = (
    "Copy it exactly as it was given to you or as an earlier answer showed it."
)


def _require_transfer_id(transfer_id: str) -> None:
    """Refuse, before any request, a value that no transfer id can be (`_TRANSFER_ID`), each
    with a message about transfer ids only and the copy-again sentence. A blank value, and one
    with a `/`, are refused here in their own words, not left to `id_segment`, whose words ("an
    id has none, and a path must start with '/'") invite a path where this tool takes none (the
    external review of 2026-12-16, finding 3); `.`, `..` and `" . "` fail the shape."""
    if not transfer_id.strip():
        raise ValueError(f"No transfer id was given. {_COPY_TRANSFER_ID_AGAIN}")
    if "/" in transfer_id:
        raise ValueError(
            f"{_shown(transfer_id)} is not a valid Onedata transfer id: it contains '/', which no "
            "transfer id has; this tool takes a transfer's id, not a path. "
            f"{_COPY_TRANSFER_ID_AGAIN}"
        )
    if not _TRANSFER_ID.fullmatch(transfer_id):
        raise ValueError(
            f"{_shown(transfer_id)} is not a valid Onedata transfer id: a character may be "
            f"missing, extra or changed. {_COPY_TRANSFER_ID_AGAIN}"
        )


async def get_transfer(transfer_id: str, *, copied_id: bool = False) -> dict[str, Any]:
    """Get detail for a single transfer by ID.

    `copied_id` is set by the MCP tool, whose id a model copied from its request or an earlier
    answer (M-68): a value that no transfer id can be is refused before any request, and a
    structured `404 notFound` says that no transfer has that id and that it may be mis-copied,
    followed by Onedata's own message. The API's other callers (the benchmark, the fixtures) pass
    ids that came from Onedata, or a fake's, and get Onedata's answer as it is.

    Response shape (per Transfer swagger definition):
        {
          "type": "replication|eviction|migration",
          "userId": "...",
          "rerunId": "..." | null,
          "spaceId": "...",
          "fileId": "...",
          "filePath": "...",
          "callback": "..." | null,
          "queryParams": "..." | null,
          "transferState": "scheduled|enqueued|active|completed|aborting|cancelled|skipped|failed",
          "scheduleTime": <epoch>,
          "startTime": <epoch>,
          "finishTime": <epoch>,
          "replicationStatus": "...",
          "evictionStatus": "...",
          "replicatingProviderId": "...",
          "evictingProviderId": "...",
          "filesToProcess": N,
          "filesProcessed": N,
          "filesReplicated": N,
          "fileReplicasEvicted": N,
          "filesFailed": N,
          "filesSkipped": N,
          "bytesReplicated": N
        }
    """
    if copied_id:
        _require_transfer_id(transfer_id)
    config = get_oneprovider_config()
    try:
        response = await request(
            config, "GET", f"/transfers/{id_segment(transfer_id, 'transfer id')}"
        )
    except OnedataApiError as error:
        status, error_id, _, _ = _error_parts(error)
        if copied_id and status == 404 and error_id == "notFound":
            hint = (
                f"This provider reports no transfer with id {_shown(transfer_id)}; the id may be "
                f"mis-copied. {_COPY_TRANSFER_ID_AGAIN}"
            )
            raise _hinted(hint, error) from error
        raise
    return response["body"]


# In get_transfer's answer for a finished replication (issue #17): models answered "done" from a
# transfer that read completed, without reading the destination's blocks (F2, design/12). It
# mirrors the replication tool's note (SCHEDULED_NOTE) and calls the provider what get_transfer's
# description calls it, the destination (`replicatingProviderId`). It names no tool: the tool
# that reads the blocks may not be offered.
COMPLETED_NOTE = (
    "This transfer reads completed, but a transfer's 'completed' status alone does not show "
    "that the data are at the destination provider (replicatingProviderId). To know that they "
    "are, re-check that provider's blocks of the file until they cover all of it (for a "
    "directory, those of each file in it)."
)
# When the answer names no destination provider id, the note does not point at the field.
COMPLETED_NOTE_GENERIC = (
    "This transfer reads completed, but a transfer's 'completed' status alone does not show "
    "that the data are at the destination provider. To know that they are, re-check that "
    "provider's blocks of the file until they cover all of it (for a directory, those of each "
    "file in it)."
)
# In get_transfer's answer for a replication still running (the polish round): the one claim off
# a transfer's status in `smoke-deferred-1` came from a `replicating` record, its byte histogram
# taken for the whole file, where no note was shown (design/16). It says what the status reads,
# that the copy is still in progress, and what shows it complete, in the completed note's words.
# It states what shows completion rather than telling the model to re-check: an instruction to
# re-check was relayed to the user in place of an answer (M-63). It never says the data are not
# at the destination (they may be already, from an earlier copy). The swagger's
# `replicatingProviderId` is the provider "to which data was copied, ensuring that the provider
# has a complete replica at the end of the process", so its blocks cover the file once done.
#
# Reworded after the polish round's external review (finding 1): "is still in progress" claimed a
# copy under way where a scheduled or enqueued one has not started, so it says the copy "has not
# completed yet"; and "when it is complete" could be read as the whole of a migration, so it says
# "when the copy is complete".
IN_PROGRESS_NOTE = (
    "This transfer reads {status}, not completed: the copy to the destination provider "
    "(replicatingProviderId) has not completed yet. That provider's blocks of the file show when "
    "the copy is complete: they then cover all of it (for a directory, those of each file in it)."
)
IN_PROGRESS_NOTE_GENERIC = (
    "This transfer reads {status}, not completed: the copy to the destination provider has not "
    "completed yet. That provider's blocks of the file show when the copy is complete: they then "
    "cover all of it (for a directory, those of each file in it)."
)
# The overall statuses (25.0's swagger, `transferStatus`) before a replication's end: scheduled,
# enqueued, then replicating. `evicting` (a migration past its copy), `aborting`, `cancelled`,
# `failed` and `skipped` get no note: the status says what happened, and nothing about the data
# at the destination follows from it.
_IN_PROGRESS = ("scheduled", "enqueued", "replicating")
# The replication phase (`replicationStatus`) as the swagger's enum has it before its end. The
# overall status alone is not enough (the review, finding 1): a migration whose copy has
# completed, failed or been cancelled while its eviction is still queued may read scheduled or
# enqueued overall, and the note would then contradict the phase's own status in the same answer.
# An answer that gives no phase gets the note on the overall status, as before.
_COPY_NOT_ENDED = ("scheduled", "enqueued", "active")
# 25.0's swagger names the overall status `transferStatus`; this module's docstring and older
# records `transferState`. Only the overall status says the transfer is done: a migration's
# `replicationStatus` reads completed while it still evicts, or after its eviction failed.
_OVERALL_STATUS = ("transferStatus", "transferState")


def with_completion_note(body: Any) -> Any:
    """get_transfer's answer, with `note` when it had a replication phase and its overall status
    (`transferStatus`, else `transferState`) is completed (COMPLETED_NOTE) or still before the
    end of the copy, scheduled, enqueued or replicating, with a replication phase that is unsaid
    or not ended (`_COPY_NOT_ENDED`) (IN_PROGRESS_NOTE, with the status); each in its GENERIC
    form when the answer names no `replicatingProviderId`. An eviction, or a
    transfer whose replication phase was skipped, copied nothing to a destination; an evicting,
    failed, cancelled or aborting transfer is neither (the review of 2026-12-15, decision 3).
    None of them gets a note. Anything else is returned as it is."""
    if not isinstance(body, dict) or body.get("type") == "eviction":
        return body
    if body.get("replicationStatus") == "skipped":
        return body
    overall = next((body[name] for name in _OVERALL_STATUS if name in body), None)
    named = bool(body.get("replicatingProviderId"))
    if overall == "completed":
        return {**body, "note": COMPLETED_NOTE if named else COMPLETED_NOTE_GENERIC}
    phase = body.get("replicationStatus")
    if overall in _IN_PROGRESS and (phase is None or phase in _COPY_NOT_ENDED):
        note = IN_PROGRESS_NOTE if named else IN_PROGRESS_NOTE_GENERIC
        return {**body, "note": note.format(status=overall)}
    return body


TransferType = Literal["replication", "eviction", "migration"]


async def create_transfer(
    file_id: str,
    transfer_type: TransferType,
    *,
    replicating_provider_id: str | None = None,
    evicting_provider_id: str | None = None,
) -> dict[str, Any]:
    """Schedule a transfer directly. Returns immediately with the transferId.

    Endpoint: POST /api/v3/oneprovider/transfers (operationId: create_transfer)

    Used by the fixture runner's pre-stage phase to set up scenario P4
    (most-recent migration). The QoS-rule indirection turned out to be
    flaky — rules stayed 'pending' on the live federation per
    research/empirical-findings #16, so the migration was never reliably
    triggered. This endpoint schedules transfers directly.

    Args:
        file_id: The file or directory to transfer (resolved via lookup_file_id).
        transfer_type: 'replication', 'eviction', or 'migration'.
        replicating_provider_id: Required for 'replication' and 'migration'.
            The provider the data is being copied TO.
        evicting_provider_id: Required for 'eviction' and 'migration'.
            The provider whose replica is being removed.

    Returns: {"transferId": "<id>"}.
    """
    if transfer_type in ("replication", "migration") and not replicating_provider_id:
        raise ValueError(f"replicating_provider_id required for {transfer_type!r}")
    if transfer_type in ("eviction", "migration") and not evicting_provider_id:
        raise ValueError(f"evicting_provider_id required for {transfer_type!r}")

    body: dict[str, Any] = {
        "type": transfer_type,
        "dataSourceType": "file",
        "fileId": file_id,
    }
    if replicating_provider_id is not None:
        body["replicatingProviderId"] = replicating_provider_id
    if evicting_provider_id is not None:
        body["evictingProviderId"] = evicting_provider_id

    config = get_oneprovider_config()
    response = await request(config, "POST", "/transfers", json_body=body)
    return response["body"]


# ---------------------------------------------------------------------------
# schedule_file_replication: the argument checks and the error hints a model can act on
# (design/12-promotion-schedule-file-replication.md, gate 1).
#
# The swagger (paths/transfers.yaml, POST) lists 201, 400, 403, 404 and 500, each failure with
# the generic Error body; the 25.0 error ids are not pinned there. A bare 400 does not say which
# argument was wrong, so a hint blames the provider only when Onedata's answer does (the error
# id `spaceNotSupportedBy`, or `details.key` naming the provider field), and blames the file only
# when the key names the file field. A 404 that names neither field, for a file given as an id,
# points at both arguments (the file may be the unknown one, or the target); for a path, which
# has already resolved to a file by then, it points at the target. A target that is the NAME of
# one of the space's providers (matched on the name as Onedata gives it) is answered with that
# provider's id, first. Every hint is for a 4xx status only: a 5xx with a body that mentions a
# missing item or a permission says the provider failed, not what the failure was about, and is
# passed on unchanged. Every hint is redacted and bounded as a whole. Onedata does not refuse a
# second replication of a file that is already being copied: no status in the swagger says so,
# and nothing here pretends otherwise.
#
# Before the request, a target is checked against the providers of the file's space
# (`_refuse_unusable_target`, M-46 and design/12): a provider's NAME is refused with its id, and a
# value that is neither a name nor an id of one of them with that fact and no provider listed
# (M-31, design/26; the hints after Onedata's refusal do the same, `_providers_for`), both
# without a word of Onedata's. That is so for the MCP tool only (`check_providers`): when the
# listing cannot be read the request goes as it would have without the check, and the mapping
# above stays the fallback. The hint that tells a name from an id stands alone, with none of
# Onedata's text after it: Onedata reads a name as an id and says the space is "not supported by
# provider <name>", which contradicts the hint, and a model believed it (`_StandsAlone`).
#
# A file given as an id is the one a model copied out of an earlier answer, and a bad copy (a
# dropped, changed, doubled or spliced character) is answered with a 403 or `spaceNotSupportedBy`
# that says nothing about a copy, or acts on another file. So an id Onedata's encoder could not
# have written is refused before any request (`_file_id_parts`); for an id that passes, both
# answers give the refusal first and then what to do if it is another file's id. A path keeps
# its hints.
# ---------------------------------------------------------------------------

_SHOWN_MAX = 80
# In the result of a schedule made without the report below (F2, design/12): gate 4 had models
# answer "done" from the transfer's status. It says what to do next and when the copy is
# complete, in the words of the description's own instruction, and names no tool. The MCP tool
# no longer returns it: since M-63 it reads the target's blocks itself and returns what they
# hold (`_target_report`), because this instruction was relayed to the user instead of carried
# out (M-33, M-49).
SCHEDULED_NOTE = (
    "Replication scheduled; the copy may not be complete yet. To know when it is, re-check the "
    "target provider's blocks of the file until they cover all of it; a transfer's 'completed' "
    "status alone does not show that."
)

# ---------------------------------------------------------------------------
# What the target holds after a schedule (M-63, design/12)
#
# Gate 4 had models stop right after scheduling and tell the user how to check later, though the
# file was by then almost always whole at the target (M-33, M-49): the result's instruction to
# re-check the target's blocks was relayed to the user, not carried out. So the MCP tool reads the
# target's blocks itself (`report_target`): at once, then every REPORT_POLL_S until they cover the
# file or the wait ends, and returns what the target holds. Completion is said only from the
# target's own blocks, read with `parse_distribution` (the reader the readiness tools use), never
# from the transfer's status. Nothing is guessed: a reading counts only when every provider's
# entry, and every storage in it, is readable (an unreadable one may hide the file's true size or
# some of the target's blocks); otherwise, and for a target the answer does not list, the read is
# skipped. A file whose size no provider reports, and a directory (no blocks of its own), give
# `target_holds_whole_file: null` with the reason. A failed read, or one that cannot be parsed,
# never fails the call: the transfer is scheduled whatever the read says, and an error would
# invite a second schedule.
# ---------------------------------------------------------------------------

# The whole report (its reads and the waits between them) ends within this, well under the time
# a common MCP client allows a call. The env below may lower it, never raise it: the description
# says "at most about 30 s". 0 means one read and no waiting.
REPORT_WAIT_DEFAULT_S = 30.0
REPORT_WAIT_CAP_S = 30.0
REPORT_WAIT_ENV = "ONEDATA_MCP_REPLICATION_WAIT_S"
REPORT_POLL_S = 1.0
# Each read is cut off after this, and every read after the first also at the wait's end, so one
# hung read cannot use up the wait. The first read is always made: with a wait below this (0
# included), the report may take up to this long.
REPORT_READ_TIMEOUT_S = 5.0

# One clock, one sleeper and one timer, so tests can run a whole wait on a fake clock.
_monotonic = time.monotonic
_wait_for = asyncio.wait_for  # the filtered listing's bound on each request
_sleep = asyncio.sleep
_wait_for = asyncio.wait_for


def report_wait_s() -> float:
    """How long the report after a schedule may take: the env value, else 30 s; never above
    30 s. 0 is allowed: one read, no waiting."""
    raw = os.environ.get(REPORT_WAIT_ENV, "").strip()
    if not raw:
        return REPORT_WAIT_DEFAULT_S
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not value >= 0:  # a negative value, or not a number
        logger.warning(
            "%s is not a number of seconds from 0 up; using %s s",
            REPORT_WAIT_ENV,
            REPORT_WAIT_DEFAULT_S,
        )
        return REPORT_WAIT_DEFAULT_S
    if value > REPORT_WAIT_CAP_S:
        logger.warning(
            "%s above %s s is cut to %s s", REPORT_WAIT_ENV, REPORT_WAIT_CAP_S, REPORT_WAIT_CAP_S
        )
    return min(value, REPORT_WAIT_CAP_S)


# The notes. Each says what the target holds, never what the transfer did, so a file the target
# already held is reported as truly as one just copied. None names a tool.
def _whole_note(at: float, held: int, size: int) -> str:
    return (
        f"The copy at the target is complete: the target provider's blocks of the file, read "
        f"{at} s after scheduling, cover all of it ({held} of {size} bytes)."
    )


def _partial_note(at: float, held: int, size: int) -> str:
    return (
        f"The copy at the target is not complete yet: the target provider's blocks of the file, "
        f"read {at} s after scheduling, cover {held} of {size} bytes. The copy may still be in "
        "progress; re-checking the target provider's blocks of the file will show when they cover "
        "all of it. A transfer's 'completed' status alone does not show that."
    )


def _stale_partial_note(at: float, held: int, size: int) -> str:
    return (
        f"Replication scheduled. The target provider's blocks of the file, read {at} s after "
        f"scheduling, covered {held} of {size} bytes; later reads of them failed, so whether the "
        "copy is complete now was not checked. Re-checking the target provider's blocks of the "
        "file will show when they cover all of it; a transfer's 'completed' status alone does not "
        "show that."
    )


UNREAD_NOTE = (
    "Replication scheduled, but the target provider's blocks of the file could not be read, so "
    "whether the copy is complete was not checked. Re-checking the target provider's blocks of "
    "the file will show when they cover all of it; a transfer's 'completed' status alone does "
    "not show that."
)
SIZE_UNKNOWN_NOTE = (
    "Replication scheduled, but the file's size is 0 or not reported, so whether the target "
    "holds all of it cannot be told from its blocks."
)
DIRECTORY_NOTE = (
    "Replication of a directory scheduled. A directory has no blocks of its own, so the copy was "
    "not checked here: re-checking the target provider's blocks of each file in it will show "
    "when they cover all of each file."
)

_WHOLE, _PARTIAL, _STALE, _UNREAD, _SIZE_UNKNOWN, _DIRECTORY = (
    "whole",
    "partial",
    "stale_partial",
    "unread",
    "size_unknown",
    "directory",
)


def _a_storage_failed(per_provider: dict[str, Any]) -> bool:
    """Some provider's storage is marked failed. `parse_distribution` counts such a provider as
    unreadable only when its other blocks do not cover the file; here any one counts."""
    for entry in per_provider.values():
        storages = entry.get("distributionPerStorageBackend") if isinstance(entry, dict) else None
        if isinstance(storages, dict) and any(
            not isinstance(st, dict) or st.get("success") is False for st in storages.values()
        ):
            return True
    return False


def _target_holdings(body: Any, target: str) -> tuple[str, int | None, int | None]:
    """(what one distribution answer shows of the target, bytes held, file size).

    `_WHOLE` and `_PARTIAL` come with the bytes of the file the target's blocks cover and the
    file's size, both as `parse_distribution` reads them: the size is the largest any provider
    reports, or a block's end if that is larger, so a stale size cannot make a partial replica
    look whole while every provider is readable. So they are given only then: `_UNREAD` when
    this answer does not show the target's blocks (not an answer, the target not listed, its
    entry unreadable), and also when any provider's entry, or any storage in it, is unreadable:
    the size taken without it may be stale, and a failed storage may hold blocks. That is
    checked before the target's coverage, and before the size, so an unreadable provider is
    never read as a file of unknown size. `_SIZE_UNKNOWN`: every provider readable, and none
    reports a size above 0. `_DIRECTORY`: a directory has no blocks of its own."""
    # api/readiness imports this module when it loads, so its reader is imported when used.
    from onedata_mcp.api.readiness import parse_distribution

    if not isinstance(body, dict):
        return _UNREAD, None, None
    if body.get("type") == "DIR":
        return _DIRECTORY, None, None
    per_provider = body.get("distributionPerProvider")
    if not isinstance(per_provider, dict) or target not in per_provider:
        return _UNREAD, None, None
    dist = parse_distribution(body)
    if target in dist.failed or dist.failed or _a_storage_failed(per_provider):
        return _UNREAD, None, None
    if not dist.known:
        return _SIZE_UNKNOWN, None, None
    if target in dist.covering:
        return _WHOLE, dist.covered.get(target, dist.size), dist.size
    return _PARTIAL, dist.covered.get(target, 0), dist.size


def _report(kind: str, held: int | None, size: int | None, at: float | None) -> dict[str, Any]:
    """The fields added to a schedule's result. `checked_after_s` is when the reported read
    returned, in seconds after the transfer was scheduled. Null when nothing could be told, the
    byte counts and `checked_after_s` with it, except after `_STALE`: a partial read whose later
    reads all failed, given with its count and its time, and a null verdict."""
    verdict: bool | None = None
    if kind == _WHOLE and held is not None and size is not None and at is not None:
        verdict, note = True, _whole_note(at, held, size)
    elif kind == _PARTIAL and held is not None and size is not None and at is not None:
        verdict, note = False, _partial_note(at, held, size)
    elif kind == _STALE and held is not None and size is not None and at is not None:
        note = _stale_partial_note(at, held, size)
    else:
        held = size = at = None
        note = {_SIZE_UNKNOWN: SIZE_UNKNOWN_NOTE, _DIRECTORY: DIRECTORY_NOTE}.get(kind, UNREAD_NOTE)
    return {
        "target_holds_whole_file": verdict,
        "bytes_at_target": held,
        "file_size": size,
        "checked_after_s": at,
        "note": note,
    }


async def report_target(file_id: str, target: str) -> dict[str, Any]:
    """Read the target's blocks of the file until they cover it or the wait ends, and say what
    the target holds (`_report`'s fields).

    One read at once, then one every REPORT_POLL_S while the wait (`report_wait_s`) lasts. Each
    read is cut off after REPORT_READ_TIMEOUT_S, and every read after the first also at the
    wait's end; no read starts once the wait is over (a late wake-up included), and no sleep is
    taken that no read could follow. It stops early when the target covers the file, and at a
    directory or a file whose size is not reported, which waiting does not change. A read that
    fails (an error, or the full read timeout), cannot be parsed, or does not count
    (`_target_holdings`) is skipped. A read cut off only by the wait's end is not a failed read:
    the wait simply ends there. At the end: the last read that counted, if no failed read
    followed it; a partial read followed only by skipped ones is given with its count and time
    and a null verdict; and if no read counted, that the blocks could not be read."""
    start = _monotonic()
    deadline = start + report_wait_s()
    last: tuple[int | None, int | None, float] | None = None  # the last partial read
    skipped_since = False  # reads after `last` were skipped
    first = True
    while True:
        remaining = deadline - _monotonic()
        if not first and remaining <= 0:  # a sleep woke after the deadline
            break
        timeout = REPORT_READ_TIMEOUT_S if first else min(REPORT_READ_TIMEOUT_S, remaining)
        cut_by_deadline = timeout < REPORT_READ_TIMEOUT_S  # this read ends with the wait
        first = False
        try:
            body = await _wait_for(get_file_distribution(file_id), timeout)
        except TimeoutError:
            if cut_by_deadline:  # the wait ended during this read: not a failed read
                break
            body = None
        except Exception:  # noqa: BLE001 - best-effort: the transfer is scheduled either way
            body = None
        at = round(_monotonic() - start, 1)
        try:
            kind, held, size = _target_holdings(body, target)
        except Exception:  # noqa: BLE001 - an answer that cannot be parsed is a skipped read
            logger.warning("schedule_file_replication: a distribution answer could not be read")
            kind, held, size = _UNREAD, None, None
        if kind in (_WHOLE, _SIZE_UNKNOWN, _DIRECTORY):
            return _report(kind, held, size, at)
        if kind == _PARTIAL:
            last, skipped_since = (held, size, at), False
        elif last is not None:
            skipped_since = True
        if deadline - _monotonic() <= REPORT_POLL_S:  # no read could follow the sleep
            break
        await _sleep(REPORT_POLL_S)
    if last is not None:
        return _report(_STALE if skipped_since else _PARTIAL, *last)
    return _report(_UNREAD, None, None, None)


_PATH_FORM = "a path starting with '/': /<space_name>/<path_to_file>"
_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")
_PROVIDER_FIELDS = {"replicatingProviderId", "replicating_provider_id", "providerId"}
_FILE_FIELDS = {"fileId", "file_id"}


def _shown(value: str) -> str:
    """The value as echoed in an error: quoted, and cut short if it is long."""
    if len(value) <= _SHOWN_MAX:
        return repr(value)
    return repr(value[:_SHOWN_MAX]) + "..."


def _check_replication_args(file_arg: str, target: str) -> None:
    """Refuse, before any request, a value that cannot name a file or a provider. Both values
    are already stripped of surrounding whitespace.

    A value with a `/` that does not start with one is a relative path (Onedata would read it
    as a malformed file id). A path must name a space and an entry in it, `/<space>/<name>` at
    least: `/log.dat` is missing its space. `.` and `..` name nothing. A file that is not a
    path must be a whole file id (`_file_id_parts`): a truncated, extended or non-hex value
    cannot be one. A provider id is opaque, so nothing stricter is checked here: whether it is
    one of the file's space's providers is `_refuse_unusable_target`'s to say, once the file's
    space is known.
    """
    if not file_arg:
        raise ValueError(f"file_id_or_path is empty: give a file id, or {_PATH_FORM}.")
    if "/" in file_arg and not file_arg.startswith("/"):
        raise ValueError(
            f"Paths must start with '/': use /<space_name>/<path_to_file> (got {_shown(file_arg)})."
        )
    if file_arg.startswith("/") and len([part for part in file_arg.split("/") if part]) < 2:
        raise ValueError(
            "A path must name the space first: use /<space_name>/<path_to_file> "
            f"(got {_shown(file_arg)})."
        )
    if file_arg in {".", ".."}:
        raise ValueError(
            f"file_id_or_path {_shown(file_arg)} is not a file id or a path: give a file id, or "
            f"{_PATH_FORM}."
        )
    if not file_arg.startswith("/") and _file_id_parts(file_arg) is None:
        raise ValueError(_incomplete_file_id_message(file_arg))
    if not target:
        raise ValueError(
            "target_provider_id is empty: give the id of a provider that supports the file's space."
        )
    if "/" in target or target in {".", ".."}:
        raise ValueError(
            f"target_provider_id {_shown(target)} is not a provider id: give the id of a provider "
            "that supports the file's space."
        )


def _space_id_of_file_id(file_id: str) -> str | None:
    """The space id inside an Onedata file id, or None.

    A 25.0 file id is the hex form of an object id whose payload is `guid#<uuid>#<space id>`
    (the swagger's own example decodes so). Used only to list the space's providers in an
    error; any other shape gives None.
    """
    try:
        raw = bytes.fromhex(file_id)
    except ValueError:
        return None
    start = raw.find(b"guid#")
    if start < 0:
        return None
    parts = raw[start:].split(b"#")
    if len(parts) != 3:
        return None
    try:
        space_id = parts[2].decode("ascii")
    except UnicodeDecodeError:
        return None
    return space_id if _ID_RE.fullmatch(space_id) else None


async def _space_id_for(file_arg: str, file_id: str, error: OnedataApiError) -> str | None:
    """The file's space id, for the hint: from Onedata's error details, else from the file id,
    else (for a path) by resolving its leading space segment. None if none of them gives one."""
    error_obj = error.body.get("error")
    details = error_obj.get("details") if isinstance(error_obj, dict) else None
    space_id = details.get("spaceId") if isinstance(details, dict) else None
    if isinstance(space_id, str) and _ID_RE.fullmatch(space_id):
        return space_id
    if space_id := _space_id_of_file_id(file_id):
        return space_id
    if file_arg.startswith("/"):
        try:
            space_id = await resolve_space_id_or_name(file_arg.split("/")[1])
        except Exception:  # noqa: BLE001 - the hint is best-effort; the original error is raised
            return None
        return space_id if isinstance(space_id, str) and _ID_RE.fullmatch(space_id) else None
    return None


async def _space_providers(
    file_arg: str, file_id: str, error: OnedataApiError
) -> list[tuple[str | None, str]] | None:
    """(name, id) of the providers supporting the file's space, or None if not found.

    Only on the error path: the space comes from `_space_id_for`, and one `GET /spaces/{sid}`
    (the id percent-encoded) lists its providers. Any failure here gives None, so the hint
    falls back to plain words. The name is kept as Onedata gives it (None when there is none),
    so that a target can be matched against it; it is redacted only where it is shown, with the
    rest of the message.
    """
    space_id = await _space_id_for(file_arg, file_id, error)
    if not space_id:
        return None
    return await _providers_of_space(space_id)


async def _providers_of_space(space_id: str) -> list[tuple[str | None, str]] | None:
    """(name, id) of the providers supporting a space: one `GET /spaces/{sid}`, the id
    percent-encoded. None when the listing cannot be read or names no provider, so a caller that
    only checks or explains a value goes on as it would without the listing."""
    config = get_oneprovider_config()
    try:
        response = await request(config, "GET", f"/spaces/{id_segment(space_id, 'space id')}")
    except Exception:  # noqa: BLE001 - best-effort: the caller goes on without the listing
        return None
    body = response["body"]
    providers = body.get("providers") if isinstance(body, dict) else None
    out: list[tuple[str | None, str]] = []
    for entry in providers if isinstance(providers, list) else ():
        if not isinstance(entry, dict):
            continue
        pid, name = entry.get("providerId"), entry.get("providerName")
        if isinstance(pid, str) and pid:
            out.append((name if isinstance(name, str) and name else None, pid))
    return out or None


def _providers_sentence(providers: list[tuple[str | None, str]] | None) -> str:
    """Which ids are valid targets. The names are shown as given; the message they go into is
    redacted as a whole (`_hinted`)."""
    if not providers:
        return "Give the id (not the name) of a provider that supports the file's space."
    listed = ", ".join(f"{name or '(no name)'} (id {pid!r})" for name, pid in providers)
    return f"The providers that support the file's space are: {listed}."


# A target that is neither the id nor the name of any provider of the file's space (M-31): no
# provider is listed. Bielik, refused with the providers listed by name and id, copied to one of
# them "instead" in 4 of its 8 SR1n trials, quoting the list; a name in the list leads to the id
# in one more call (the name refusal gives it). Every draw of this refusal in the evidence store
# is SR1n's, and none recovered from a mis-copied id with the list (design/26, change 3).
NO_SUCH_TARGET = "None of the providers that support the file's space has that id or that name."


def _providers_for(providers: list[tuple[str | None, str]] | None, target: str) -> str:
    """The providers sentence of a hint after Onedata's refusal: the providers, by name and id,
    unless the target is neither the id nor the name of any of them (M-31), when it says so and
    lists none."""
    if providers and not any(target in (pid, name) for name, pid in providers):
        return NO_SUCH_TARGET
    return _providers_sentence(providers)


def _id_of_name(providers: list[tuple[str | None, str]] | None, target: str) -> str | None:
    """The id of the space's provider whose NAME the target is, if it is one. The raw name is
    compared: a name that redaction would change, or a provider with no name, matches only
    itself."""
    return next((pid for name, pid in providers or () if name is not None and name == target), None)


class _StandsAlone(str):
    """A hint that is the whole message: Onedata's own text is not put after it.

    For a hint that Onedata's message can contradict. A provider's name given as the id is
    answered "Pass its id ..., not its name: ... is the name of a provider that supports the
    space"; Onedata, which reads the name as an id, says the space is "not supported by provider
    <name>". A model took the second for the fact and copied to the other provider (M-46,
    design/12). No other hint here has that problem: each either agrees with what Onedata says
    or says it does not know which argument is meant, so those keep the message after the
    hint."""


def _hinted(hint: str, error: OnedataApiError) -> OnedataApiError:
    """The hint first, then Onedata's own message (not after a `_StandsAlone` hint); the whole
    redacted (a configured host, a URL) and bounded, so that no echoed argument, provider name
    or id carries either past it."""
    config = get_oneprovider_config()
    text = str(hint) if isinstance(hint, _StandsAlone) else f"{hint} [{error}]"
    message = bound_message(redact_endpoints(text, config))
    return OnedataApiError(message, response=error.response)


def _name_given_as_id_hint(
    pid: str,
    shown_target: str,
    shown_file: str,
    providers: list[tuple[str | None, str]] | None,
) -> str:
    """The answer to a target that is a provider's NAME: what to pass, then which providers
    there are. Used before the request and after Onedata's refusal, so that the two cannot
    drift apart."""
    return (
        f"Pass its id {pid!r}, not its name: {shown_target} is the name of a provider that "
        f"supports the space of {shown_file}. {_providers_sentence(providers)}"
    )


async def _refuse_unusable_target(file_arg: str, file_id: str, target: str) -> None:
    """Refuse, before the request, a target that is not the id of a provider supporting the
    file's space (M-46, design/12).

    Onedata answers a provider's NAME with `spaceNotSupportedBy`, whose message says the space
    is "not supported by provider <name>": a model read that as true and copied to the other
    provider. So a target that is the NAME of a provider of the space is answered with that
    provider's id, and one that is neither a name nor an id of such a provider with that fact
    and no provider listed (M-31, design/26): the list was read as targets to copy to
    "instead". Nothing of Onedata's is in either message, and no transfer is requested. A target
    that is the id of such a provider passes unchanged.

    Best-effort, like the check on a QoS rule's `providerId=` operands: when the space cannot
    be told from the file id, or its providers cannot be listed, nothing is refused, and the
    request goes as it would have without the check (the error mapping below stays the
    fallback). The one added request is the space's `GET /spaces/{sid}`.
    """
    parts = _file_id_parts(file_id)
    if parts is None:
        return
    providers = await _providers_of_space(parts[1])
    if not providers or any(pid == target for _, pid in providers):
        return
    shown_file, shown_target = _shown(file_arg), _shown(target)
    if (pid := _id_of_name(providers, target)) is not None:
        message = _name_given_as_id_hint(pid, shown_target, shown_file, providers)
    else:
        message = (
            f"Cannot replicate to {shown_target}: no provider with that id supports the space of "
            f"{shown_file}, and none of them has that name."
        )
    message += " No replication was scheduled."
    raise ValueError(bound_message(redact_endpoints(message, get_oneprovider_config())))


def _error_parts(error: OnedataApiError) -> tuple[int | None, str | None, str | None, Any]:
    response = error.response if isinstance(error.response, dict) else {}
    error_obj = error.body.get("error")
    details = error_obj.get("details") if isinstance(error_obj, dict) else None
    key = details.get("key") if isinstance(details, dict) else None
    return response.get("status_code"), error.error_id, error.errno, key


def _is_client_error(status: Any) -> bool:
    return isinstance(status, int) and 400 <= status < 500


# What the shared resolver's lookup hints say this tool was doing with the path.
_LOOKUP_ACTION = "schedule a replication of"


async def _file_id_of(file_arg: str) -> str:
    """The file id to replicate: a path resolved by the one path resolver of every tool
    (`files._file_id_for`, issue #33), an id as given (`_check_replication_args` has already
    refused one that cannot be whole). The resolver maps a failed lookup from what this provider
    established, with this tool's action: a structured not-found on a 4xx is `Path "..." not
    found`; 403 or an access errno, a 4xx `spaceNotSupportedBy` (with the spaces the token sees),
    `enotdir`, a bare 404 and a 5xx that mentions a missing item each get their hint, followed by
    Onedata's own message; anything else passes on as it is. Its requests are this tool's own
    lookup's (`POST /lookup-file-id/<path>`). A hint is redacted and bounded with the message
    after it, as every hint of this tool is (`_hinted`); the error keeps its class and response.

    Before this (the polish round), the tool had its own lookup (`_lookup_path`), with its own
    hints for a 403, a 4xx `spaceNotSupportedBy` and a 5xx `enoent` (design/12, gate 1)."""
    try:
        return await _file_id_for(file_arg, _LOOKUP_ACTION)
    except OnedataError as error:
        if not isinstance(error.__cause__, OnedataApiError):  # nothing was added to it
            raise
        message = bound_message(redact_endpoints(str(error), get_oneprovider_config()))
        raise type(error)(
            message, response=error.response, kind=error.kind, service=error.service
        ) from error.__cause__


# After a refusal of a file given as an id: the id passed the check on a whole id, so it is one
# Onedata wrote, but it may be another file's.
_NOT_THE_FILE = (
    "If it is not the id of the file you mean, copy that file's id exactly from the earlier "
    "answer, or give its path, /<space_name>/<path_to_file>."
)


def _unsupported_by(error: OnedataApiError) -> tuple[str | None, str | None]:
    """(`details.providerId`, `details.spaceId`) of a `spaceNotSupportedBy` error, each None
    when it is not a non-empty string. ctool's `od_error_space_not_supported_by` gives both."""
    error_obj = error.body.get("error")
    details = error_obj.get("details") if isinstance(error_obj, dict) else None
    if not isinstance(details, dict):
        return None, None
    pid, sid = details.get("providerId"), details.get("spaceId")
    return (
        pid if isinstance(pid, str) and pid else None,
        sid if isinstance(sid, str) and sid else None,
    )


def _unsupported_space_lead(
    error: OnedataApiError, shown_file: str, shown_target: str, target: str, from_path: bool
) -> str:
    """The first sentence for `spaceNotSupportedBy`: which provider lacks support for which
    space, from the error's own details.

    A 25.0 replication request checks that this provider (the one the request went to)
    supports the file's space, then that the target does (op-worker
    `transfer_middleware_plugin:validate_file_transfer_creation/3`), and names the provider
    that failed. So a `providerId` equal to the target is the target, and any other is this
    provider: a target that supports the space would not change the answer then. The target is
    said to be no provider's id, not a provider without support: a provider's name given as the
    id reaches here when the providers could not be listed (M-46). Without a provider in the
    details, a path (which this provider resolved) points at the target, and an id at either."""
    pid, sid = _unsupported_by(error)
    space = f"space {_shown(sid)}" if sid else "the file's space"
    if pid is not None and pid == target:
        return (
            f"Cannot replicate {shown_file} to {shown_target}: Onedata reports that no provider "
            f"with the id {shown_target}, the target, supports {space}."
        )
    if pid is not None:
        return (
            f"Cannot replicate {shown_file}: Onedata reports that provider {_shown(pid)}, this "
            f"provider (the one the request went to, not the target {shown_target}), does not "
            f"support {space}, so it cannot schedule the replication."
        )
    if from_path:
        return (
            f"Cannot replicate to {shown_target}: no provider with that id supports the space of "
            f"{shown_file}."
        )
    return (
        f"Cannot replicate {shown_file} to {shown_target}: Onedata reports that {space} is not "
        f"supported, without saying by which provider: this provider (the one the request went "
        f"to) or the target {shown_target}."
    )


def _permission_hint(
    shown_file: str, error: OnedataApiError, *, copied_id: bool = False
) -> str | None:
    """For a 403, or a 4xx whose body says forbidden. The same body on a 5xx is not one.
    `copied_id`: the file was given as an id. It passed the check on a whole id, so it is one
    Onedata wrote; the refusal comes first, then what to do if it is another file's (the note
    for the id's space follows, `_replication_error_hint`)."""
    status, error_id, errno, _ = _error_parts(error)
    if status == 403 or (
        _is_client_error(status) and (error_id == "forbidden" or errno in {"eacces", "eperm"})
    ):
        if copied_id:
            return (
                f"Not allowed to schedule a replication of {shown_file}: the token may not "
                "schedule replications in this space (the space privilege "
                "space_schedule_replication), may not read the file, or is read-only. "
                f"{_NOT_THE_FILE}"
            )
        return (
            f"Not allowed to schedule a replication of {shown_file}: the token may not schedule "
            "replications in this space (the space privilege space_schedule_replication), may "
            "not read the file, or is read-only. Calling again will not help."
        )
    return None


async def _replication_error_hint(
    error: OnedataApiError, file_arg: str, file_id: str, target: str
) -> str | None:
    """What the caller can do about a failed schedule, or None to pass the error on unchanged.

    Keyed on the status the swagger lists (400, 403, 404), and on the error id, errno and
    `details.key` where Onedata gives them. Only a 4xx status gets a hint: a 5xx, and anything
    else, passes unchanged. In order:

    - permission;
    - a target that is the name of one of the space's providers: "Pass its id ...", whatever
      Onedata said about it, unless Onedata names the file field, and alone: Onedata's own
      message, which says the space is not supported by that "provider", contradicts it. (Only
      reached when `_refuse_unusable_target` could not list the providers before the request.)
    - Onedata says the space is not supported: first which provider lacks support for which
      space, from the error's details (`_unsupported_space_lead`: the target, or this provider);
      for a file given as an id, then what to do if it is another file's id (a 403 for an id
      says that too, after the refusal);
    - `details.key` names the provider field: not a valid provider id for the space (no claim
      about support);
    - the file: blamed only when the key names the file field;
    - a not-found that names neither field, for a file given as an id: Onedata did not say
      which argument it means, so both are pointed at, with the providers; for a path, which
      has already resolved to a file, it points at the target;
    - a bare 400: check both arguments.
    """
    status, error_id, errno, key = _error_parts(error)
    shown_file, shown_target = _shown(file_arg), _shown(target)
    from_path = file_arg.startswith("/")
    if hint := _permission_hint(shown_file, error, copied_id=not from_path):
        return hint + (await _id_space_note(file_arg, list_spaces=False) if not from_path else "")
    if not _is_client_error(status):
        return None
    not_found = status == 404 or error_id == "notFound" or errno == "enoent"
    file_blamed = key in _FILE_FIELDS
    provider_blamed = error_id == "spaceNotSupportedBy" or key in _PROVIDER_FIELDS
    if not (provider_blamed or file_blamed or not_found or status == 400):
        return None
    # The providers, to recognise a target that is a provider's name, which is wrong whatever
    # else is; not fetched when Onedata names the file field.
    providers = None if key in _FILE_FIELDS else await _space_providers(file_arg, file_id, error)
    if (pid := _id_of_name(providers, target)) is not None:
        # Alone: Onedata's "space is not supported by provider <name>" would contradict it.
        return _StandsAlone(_name_given_as_id_hint(pid, shown_target, shown_file, providers))
    if error_id == "spaceNotSupportedBy":
        lead = _unsupported_space_lead(error, shown_file, shown_target, target, from_path)
        # Without the provider in the details, whether the id's space is one this provider
        # supports for the token tells the two readings apart; with it, it repeats the lead.
        unseen = ""
        if not from_path and _unsupported_by(error)[0] is None:
            unseen = (await _id_space_note(file_arg, list_spaces=False)).strip()
        return " ".join(
            part
            for part in (
                lead,
                "" if from_path else _NOT_THE_FILE,
                unseen,
                _providers_for(providers, target),
            )
            if part
        )
    if key in _PROVIDER_FIELDS:
        return (
            f"Cannot replicate to {shown_target}: it is not a valid provider id for the space of "
            f"{shown_file}. {_providers_for(providers, target)}"
        )
    if file_blamed:
        return (
            f"No file is known by {shown_file}: give the file's id, or {_PATH_FORM}. "
            "A file name alone is neither."
        )
    if not_found and not from_path:  # an id: Onedata did not say which argument it means
        # M-50: the id passed the check on a whole id (a file name never gets this far), so the
        # file half is the conditional copy sentence, after Onedata's answer.
        return (
            f"Onedata found nothing for the replication of {shown_file} to {shown_target}, and "
            f"did not say which argument it means. {_NOT_THE_FILE} Check the target too: it "
            f"must be a provider id. {_providers_for(providers, target)}"
        )
    if not_found:  # a path that resolved: the file is known, so look at the target
        return (
            f"Onedata found nothing for the replication of {shown_file} to {shown_target}. The "
            f"path resolved to a file, so check the target: it must be a provider id. "
            f"{_providers_for(providers, target)}"
        )
    return (
        f"Onedata rejected the replication of {shown_file} to {shown_target}. Check both "
        f"arguments: the file is a file id, or {_PATH_FORM}; the target is a provider id. "
        f"{_providers_for(providers, target)}"
    )


async def schedule_file_replication(
    file_id_or_path: str,
    target_provider_id: str,
    *,
    check_providers: bool = False,
    report: bool = False,
) -> dict[str, Any]:
    """Schedule a replication transfer of a file to a target provider.

    Replication-only wrapper over :func:`create_transfer`: resolves the file
    (logical path or opaque id) and POSTs a ``type=replication`` transfer that
    copies the data TO ``target_provider_id``. Without `report` it returns as soon
    as the transfer is scheduled; with it, after reading what the target holds.

    Neither argument goes into a URL path: the file id and the provider id travel
    in the JSON body, and a path is percent-encoded whole into the lookup
    (``/lookup-file-id/<path>``). A value that cannot name a file or a provider is
    refused before any request, and so is, with `check_providers`, a target that is
    not the id of a provider of the file's space; a failure the caller can act on
    (unknown file, a target that does not support the space or is a name, no
    permission, the path lookup included) is raised with what to do about it,
    followed by Onedata's own message (except after the hint for a provider's
    name, which Onedata's message contradicts). Both arguments are stripped of
    surrounding whitespace first, and the stripped values are sent.

    Args:
        file_id_or_path: ``/<space>/<path>`` or an opaque file id.
        target_provider_id: provider the data is copied TO
            (``replicatingProviderId``).
        check_providers: refuse a target that is not the id of a provider supporting the
            file's space, before any transfer is scheduled (`_refuse_unusable_target`). Off by
            default: the MCP tool turns it on. The argument checks and the error hints apply
            either way.
        report: after the transfer is scheduled, read the target's blocks of the file until
            they cover it, for at most `report_wait_s()` (30 s, or less by the env), and return
            what the target holds (`report_target`, M-63). Off by default: the MCP tool turns
            it on. Every check and refusal above runs before the transfer is scheduled, so
            before this read, either way.

    Returns: without `report`, ``{"transferId": "<id>", "note": SCHEDULED_NOTE}``: the note
    says that scheduling is not copying, and that the target's blocks, re-checked until they
    cover the file, show when the copy is complete. With it, ``{"transferId": "<id>",
    "target_holds_whole_file": true | false | null, "bytes_at_target", "file_size",
    "checked_after_s", "note"}``, the note saying what the target's blocks showed.
    """
    file_arg, target = file_id_or_path.strip(), target_provider_id.strip()
    _check_replication_args(file_arg, target)
    file_id = await _file_id_of(file_arg)  # the shared resolver for a path (issue #33)
    if check_providers:
        await _refuse_unusable_target(file_arg, file_id, target)
    try:
        scheduled = await create_transfer(file_id, "replication", replicating_provider_id=target)
    except OnedataApiError as error:
        hint = await _replication_error_hint(error, file_arg, file_id, target)
        if hint is None:
            raise
        raise _hinted(hint, error) from error
    if not isinstance(scheduled, dict):
        return scheduled
    if report:
        return {**scheduled, **await report_target(file_id, target)}
    return {**scheduled, "note": SCHEDULED_NOTE}
