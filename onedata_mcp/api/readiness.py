"""Readiness: is the data an analysis declares complete and readable at this provider?

Two operations share one idea. `check_readiness` reads state and says whether the
declared data are ready here, or why not. `ensure_readiness` places a QoS rule on each
file (the system then copies it here from wherever it can and protects the replica from
eviction), waits, and answers the same way. Spec: design/07-readiness-tools.md.

Words used below:

- *local provider*: the Oneprovider this server talks to.
- *size*: the largest of the listing's `size`, every provider's `logicalSize` or
  `virtualSize`, and the largest block end (offset + length) at any readable provider. A
  file with no size from any source is `unchecked`: nothing can be judged covered. A
  listing `size` of exactly 0, with no other size evidence and every provider entry
  readable, is an empty file: there is nothing to read, and any provider that lists it
  covers it. One unreadable or malformed provider and it is not confirmed empty.
- *cover*: a provider covers a file when the union of its blocks over all its storages
  covers `[0, size)` (`GET /data/{id}/distribution`).
- *writes complete*: some provider other than the local one covers the file (or the file
  originates here and the local provider covers it). Local blocks alone are not trusted:
  a read of an unwritten range might materialise zero-filled local blocks (UNVERIFIED).
- *ready (per file)*: the local provider covers the file AND writes are complete. A
  transfer's `replicationStatus: completed` or a QoS `fulfilled` is never taken as proof.

Every pure rule (`name_date`, `covers`, `parse_distribution`, `writes_complete`,
`classify`) is a plain function with no I/O; the rest is REST plumbing on the existing
helpers in `api/files.py`, `api/qos.py`, `api/spaces.py` and `api/transfers.py`.
"""

from __future__ import annotations

import asyncio
import bisect
import functools
import hashlib
import itertools
import json
import logging
import math
import os
import re
import time
import weakref
from collections import Counter
from collections.abc import Awaitable, Callable, Collection, Coroutine, Iterable, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from onedata_mcp.api.files import (
    _file_id_parts,
    get_file_attributes,
    get_file_distribution,
    get_file_id,
    list_files_recursively,
)
from onedata_mcp.api.qos import add_qos_requirement, get_qos_requirement
from onedata_mcp.api.transfers import get_transfer, list_space_transfers
from onedata_mcp.config import get_oneprovider_config, get_onezone_config
from onedata_mcp.utils import (
    OnedataApiError,
    OnedataError,
    OnedataInvalidSpaceError,
    id_segment,
    request,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Limits and timings. Module constants, so tests can monkeypatch them.
# ---------------------------------------------------------------------------

POLL_INTERVAL_S = 5.0
CHECK_BUDGET_S = 60.0  # check_readiness ends within this
# One ensure_readiness call works and waits at most this (and at most its `deadline_s`). With
# the grace, the whole call ends within 170 s, under the ~180 s a common MCP client allows a
# call (design/18). The env below may lower the wait, never raise it: the description says "at
# most about 2.5 minutes".
MAX_WAIT_DEFAULT_S = 150
MAX_WAIT_CAP_S = 150
MAX_WAIT_ENV = "ONEDATA_MCP_ENSURE_MAX_WAIT_S"
# The final read-back of an ensure call (files and holds), after its budget: at the default cap
# the whole call ends within 150 + 20 s. Scaled down with the cap (`ensure_timing`).
ENSURE_GRACE_S = 20.0
MAX_DEADLINE_S = 86_400
MAX_EXTENT_ITEMS = 20
MAX_FILES = 20_000  # files an extent may resolve to, and a dataset listing may hold
MAX_FILES_PER_ITEM = 20_000  # names in one item's `files`
MAX_DATE_RANGES_PER_ITEM = 400
MAX_DATE_RANGES = 400  # date ranges in the whole extent (all items together)
SELECT_CHECK_EVERY = 1024  # files or names looked at between two checks of the deadline
LIST_PAGE_LIMIT = 1000
CHECK_CONCURRENCY = 16
PLACE_CONCURRENCY = 8
MAX_TRANSFERS = 50
MAX_EXAMPLES = 3
MAX_UNRESOLVED_SHOWN = 10
MAX_HOLD_IDS_SHOWN = 100  # ids of the holds an answer lists; the rest are counted
# How the ids not listed are found (names no tool: design/10, gate 2). Not "each file's QoS
# summary": that lists every requirement on the file, other people's and inherited ones too.
HOLD_IDS_ELSEWHERE = (
    "Not every id is listed here (the first ones, in the files' path order, are). To list the "
    "others, call again with fewer files: a hold this server placed is read back and listed, "
    "not placed again."
)
# The pointer to the other tool, given only where that tool is offered (decision 4, design/17).
# It says what that tool places, a placement rule, in the words a task uses for it and in the
# words of that tool's answer (M-58: a model told to set up no placement rule followed it). It
# is tied to a task that asks for the data to be made ready (M-79: asked only whether files were
# ready, Nanbeige read the pointer as the next step and placed rules no one asked for).
ENSURE_POINTER = (
    "If your task is to make {them} ready, ensure_readiness can wait for {them}, bring {them} "
    "to your provider and hold {them} there with a placement rule (a QoS requirement)."
)


def ensure_pointer(n: int) -> str:
    """ENSURE_POINTER for `n` files."""
    return ENSURE_POINTER.format(them="it" if n == 1 else "them")


# The end of an ensure answer that speaks of waiting (design/22). The tool keeps the count a time
# limit needs, so the agent does no arithmetic: three wordings that asked it to add up its calls
# each moved the failures between REn, where agents called past the brief's limit (M-57, M-71),
# and V7, where agents with no limit stopped short (M-66, M-72). With no time_limit_s the advice
# is the go-ahead alone, with no stop branch. With one, it says what the calls for these files
# have taken of it and what is left (the tool lets no call wait past it), or, once it is spent,
# the total, the number of calls, and to stop and report. Every bound said is one a call keeps:
# a call waits up to deadline_s, at most about the cap, then confirms within ENSURE_GRACE_S.
GO_AHEAD = (
    "Call again to keep waiting (each call waits up to the deadline_s you give it, at most about "
    "{cap} s{confirm})."
)
CONFIRM_AFTER = ", then takes up to {grace} s more to confirm"
LIMIT_LEFT = (
    "Your time limit: the calls for these files have taken {total} s of your {limit} s "
    "({calls}), so {left} s are left. Call again to keep waiting; the next call waits at most "
    "{next} s{confirm}."
)
LIMIT_SPENT = (
    "Your time limit is spent: the calls for these files have taken {total} s in all ({calls}), "
    "and your time_limit_s is {limit} s. Stop and report {report}."
)
# A call made once its task's limit was spent (`_spent_pass`): it read, and did not wait.
DID_NOT_WAIT = "This call did not wait: your time limit was already spent when it began."
# A call whose limit was spent while it waited for another call on the same files (the external
# review of batches 2 and 3: "did not wait … already spent when it began" was false of it).
SPENT_WHILE_WAITING = (
    "your time limit was spent while this call waited for another call for these files to end"
)
DID_NOT_WAIT_AFTER_LOCK = f"This call did not wait for the data: {SPENT_WHILE_WAITING}."
REPORT_NOT_READY = "which files are not ready and why"
# A new count on files already held when the call began: earlier calls of the task may not be
# counted (a ready answer, an idle count and a restart each end a count; design/22).
EARLIER_UNCOUNTED = (
    "No earlier call for these files is counted, though some of them were already held when "
    "this call began: a count ends at a ready answer, after 15 minutes with no call for the "
    "files, and when this server restarts, so earlier calls of your task, if any, are not in "
    "waited_total_s."
)
# The configuration-unavailable answer resolved no file, so its time is counted toward nothing.
NOT_COUNTED = "No file was resolved, so this call's time is not counted toward your time_limit_s."
# A call that ran out of its deadline_s waiting for another call on the same files (`_take_counts`):
# it did nothing, and its time is counted toward nothing.
BUSY = (
    "another call for these files is still running, and this call's deadline_s ran out while it "
    "waited for that call to end, so it checked and placed nothing."
)
# The same, when the operator's cap on one call's wait (below its deadline_s) ran out instead.
BUSY_CAP = (
    "another call for these files is still running, and this call's wait, at most about {cap} s "
    "a call, ran out while it waited for that call to end, so it checked and placed nothing."
)
BUSY_NOT_COUNTED = "This call's time is not counted toward your time_limit_s."
# A call for which the server had no room left to count (MAX_CLOCK_FILES, every count in use).
FULL_NOT_COUNTED = (
    "This call's time is not counted toward your time_limit_s: the server already counts the "
    "time of as many files as it keeps."
)

# The fixed expression form is the tag that marks this tool's placement rules.
HOLD_EXPRESSION = "providerId={provider_id} & anyStorage"
HOLD_EXPRESSION_PLAIN = "providerId={provider_id}"

# Files a call found already held by a requirement exactly like this tool's hold, which it did
# not place (M-45: after a server restart, its own earlier holds look like this). Listed apart
# from its own; names no tool.
FOUND_HOLDS_NOTE = (
    "These files were already held here by a QoS requirement exactly like the holds this tool "
    "places, so this call placed no second one. Such a requirement may have been placed by "
    "someone else: it is not this call's to release, and its id is listed here, not under "
    "qos_requirement_ids."
)
# In hold_failed, beside the ids of found requirements that could not be confirmed or that the
# provider reports impossible (the review of 2026-12-15): never mixed with the call's own ids.
FOUND_FAILED_NOTE = (
    "The existing_ ids here are of requirements this call found on the files and did not place: "
    "they were not placed by this call, may have been placed by someone else, and are not this "
    "call's to release."
)
MAX_RULES_READ = 20  # a file's requirements read, at most, when looking for such a hold

LISTING_ATTRIBUTES = (
    "fileId",
    "path",
    "name",
    "type",
    "size",
    "isFullyReplicatedLocally",
    "localReplicationRate",
    # Not in the spec's list, but `writes_complete` needs the origin provider.
    "originProviderId",
)
POLL_ATTRIBUTES = ("isFullyReplicatedLocally", "size")

# A transfer brings data here only while it is in one of these states: the swagger's
# transferStatus values scheduled / enqueued / replicating, and `active`, which is what the
# replicationStatus phase (and this repo's older docs) call a running transfer.
MOVING_STATES = frozenset({"scheduled", "enqueued", "active", "replicating"})

# Why a file is not ready, most severe first. Ties for "dominant" go to the earlier one.
REASONS = ("unreachable", "being_written", "in_transfer", "at_other_site")

# One clock and one sleeper, so tests can run a whole wait on a fake clock.
_monotonic = time.monotonic
_sleep = asyncio.sleep

# What one call resolved and wrote, for a host that records its calls: the validation panel's
# harness (`benchmark/k2val/recording.py`, `mcp_http.py`) sets a record here per call of a tool
# in RECORDED_TOOLS, made by `new_call_record` (so a call that resolved and wrote nothing has an
# EMPTY record, never none: none means a trace from before the record), and its scorer reads from
# it what a call did (design/18). Model-invisible: never part of an answer. None (production):
# nothing is recorded. Each entry names its file by the space's id and the file's id (a path is
# for reading only: two spaces may share a name):
#   resolved: [{file_id, space_id, path, state, items}] the files the extent resolved to, with
#             their final state and the indexes of the extent items that selected each
#   writes:   [{file_id, space_id, path}] every file a hold was requested for, noted BEFORE the
#             request
#   rules:    [{file_id, space_id, path, rule_id, how}] each rule this call created, confirmed,
#             or could not confirm ("created", "confirmed", "unconfirmed")
CALL_RECORD: ContextVar[dict[str, Any] | None] = ContextVar(
    "onedata_mcp_readiness_call_record", default=None
)
RECORDED_TOOLS = frozenset({"check_readiness", "ensure_readiness"})


def new_call_record() -> dict[str, Any]:
    """The record a host sets for one call of a tool in RECORDED_TOOLS, before the call."""
    return {"resolved": [], "writes": []}


def _note(key: str, entry: dict[str, Any]) -> None:
    record = CALL_RECORD.get()
    if record is not None:
        record.setdefault(key, []).append(entry)


def _where(file: FileInfo) -> dict[str, Any]:
    return {"file_id": file.file_id, "space_id": file.space_id, "path": file.path}


def _note_resolved(files: list[FileInfo]) -> None:
    record = CALL_RECORD.get()
    if record is not None:
        record["resolved"] = [
            {**_where(f), "state": f.state, "items": sorted(f.items)} for f in files
        ]


# Process-level state (reset by `reset_state`, which tests call).
_local_provider_id: str | None = None
_rules: dict[str, str] = {}  # file id -> id of the placement rule this process created
_hold_plain = False  # True once Onedata rejected the primary expression form


def reset_state() -> None:
    """Forget the cached provider id, the placement rules, the expression form and the counts of
    the calls' time (`_clock_for`): what a server restart forgets."""
    global _local_provider_id, _hold_plain
    _local_provider_id = None
    _hold_plain = False
    _rules.clear()
    _placing.clear()
    _clocks.clear()
    _clock_of.clear()
    _extent_hint.clear()


def max_wait_s() -> float:
    """How long one ensure call waits at most: the env value, else 150 s, never above 150 s."""
    raw = os.environ.get(MAX_WAIT_ENV, "").strip()
    if raw:
        try:
            value = float(raw)
        except ValueError:
            value = 0.0
        if value > 0:
            if value > MAX_WAIT_CAP_S:
                logger.warning(
                    "%s above %s s is cut to %s s", MAX_WAIT_ENV, MAX_WAIT_CAP_S, MAX_WAIT_CAP_S
                )
            return min(value, float(MAX_WAIT_CAP_S))
        logger.warning("%s is not a positive number; using %s s", MAX_WAIT_ENV, MAX_WAIT_DEFAULT_S)
    return float(MAX_WAIT_DEFAULT_S)


# ---------------------------------------------------------------------------
# The time limit of a task, across calls (M-71, M-72; design/22)
# ---------------------------------------------------------------------------
#
# ensure_readiness keeps the count a task with a time limit needs, so that the agent does no
# arithmetic: three wordings of the advice that asked the agent to add up its calls each traded
# one scenario's failures for another's (calls past REn's limit, or V7's wait handed back,
# design/18). A count belongs to a set of files, by their ids: the files a call's extent resolves
# to, however it names them. A call whose files share any file with a count adds to that count
# (two counts it touches become one), so a call narrowed to the files not yet ready, or widened,
# keeps the task's count; a call whose files share none with any count starts one. Every call
# that resolves a file is counted, with or without `time_limit_s`; only a call given
# `time_limit_s` is bounded by it. The total is the time of the calls, overlapping calls counted
# once (the panel's REn reads a wait the same way), never the time between calls.
#
# Calls on the same count are serialized (after the external review of design/22 and its
# verification: a count that changed under a running call let it pass the limit, and each patch
# opened another case). A call takes the lock of every count its files touch, all at once or
# none, before it reads the time and places anything, and holds them until it records its
# interval; it waits for them within its own budget (`_take_counts`). So no count changes under a
# running call, and the time left is read once. A count's time is the union of its calls'
# intervals, each from when its call began (the external review of batches 2 and 3: clipping a
# call's start to the last interval's end lost the time before a shorter call that ran beside
# it); the running call's start is kept on the count, so a call that waits for it with a limit
# stops when the limit is spent, and a repeat call for the same extent finds its count before it
# resolves (`_extent_hint`) and resolves within the time left. Counts are joined only under their
# locks. A count ends at a ready answer
# about all its files with no call waiting for it, after CLOCK_IDLE_S with no call, and when the
# server restarts (it lives in this process only).

CLOCK_IDLE_S = 900.0  # a count with no call for this long is forgotten
MAX_CLOCK_FILES = 100_000  # file ids kept in all counts; idle counts go first, oldest first
MAX_INTERVALS = 512  # intervals one count keeps; beyond, its two oldest become their hull
LOCK_POLL_S = 0.5  # how often a call waiting for a count's lock looks again
SPENT_BELOW_S = 1.0  # less than this left of a time limit is a limit spent (deadline_s >= 1)

_clock_ids = itertools.count(1)  # the order counts' locks are taken in


@dataclass(eq=False)
class _Clock:
    """One task's count: when its first call began, the intervals its calls took (disjoint,
    in order: its calls are serialized), how many calls it has, and its lock."""

    started: float
    id: int = field(default_factory=lambda: next(_clock_ids))
    files: set[str] = field(default_factory=set)
    done: list[tuple[float, float]] = field(default_factory=list)  # sorted, disjoint
    calls: int = 0
    last: float = 0.0  # when a call last began or ended
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    waiting: int = 0  # calls waiting for the lock
    holder_start: float | None = None  # when the call holding the lock began
    # Calls that stopped waiting for the lock at their limit: their intervals and number, merged
    # when the holding call records its own (`_clock_done`), so no time is lost (the
    # verification of the review) and the count does not change under the holding call.
    pending: list[tuple[float, float]] = field(default_factory=list)
    pending_calls: int = 0

    def total(self) -> float:
        return _union_total([*self.done, *self.pending])

    def time_with(self, now: float, *spans: tuple[float, float]) -> float:
        """The count's time with the holding call's time so far and `spans`, each instant once."""
        running = [(self.holder_start, now)] if self.holder_start is not None else []
        return _union_total([*self.done, *self.pending, *running, *spans])

    def time_before(self, start: float) -> float:
        """The count's time before `start`: what was spent before a call that began then."""
        return _union_total((a, min(b, start)) for a, b in [*self.done, *self.pending] if a < start)

    def add(self, start: float, end: float) -> None:
        """Record a call's interval, from when it began to its end, into the union: time it
        shares with another call (its wait for the lock, or a call that ran beside it before it
        took the count) is counted once."""
        self.done = _union([*self.done, (start, max(start, end))])
        self._bound()

    def join(self, other: _Clock) -> None:
        """Take another count's calls, intervals (their union, exact: two counts may have run at
        the same time before a call joined them) and files."""
        self.done = _union([*self.done, *other.done, *other.pending])
        self.calls += other.calls + other.pending_calls
        self.last = max(self.last, other.last)
        self.started = min(self.started, other.started)
        self.files |= other.files
        self._bound()

    def _bound(self) -> None:
        """At most MAX_INTERVALS intervals: beyond, the two oldest become their hull, which
        counts the gap between them too: an over-count, the safe side (a limit reached sooner)."""
        while len(self.done) > MAX_INTERVALS:
            (a, _), (_, d) = self.done[0], self.done[1]
            self.done[:2] = [(a, d)]

    def busy(self) -> bool:
        return self.lock.locked() or self.waiting > 0

    def idle(self, now: float) -> bool:
        return not self.busy() and now - self.last > CLOCK_IDLE_S


def _union(spans: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    merged: list[tuple[float, float]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _union_total(spans: Iterable[tuple[float, float]]) -> float:
    return sum(end - start for start, end in _union((a, max(a, b)) for a, b in spans))


# The count a repeat call's extent had (design/22, after the external review of batches 2 and
# 3): its files are known only once resolved, so without it a later call resolved within its whole
# limit, past what was left. Keyed by the extent as given; a hint whose count is gone is ignored.
MAX_EXTENT_HINTS = 1024
_extent_hint: dict[str, _Clock] = {}


def _extent_key(extent: Sequence[Mapping[str, Any]]) -> str | None:
    """A digest of the extent as given: a hint's key holds no file names (an extent may hold
    20 items of 20,000)."""
    try:
        text = json.dumps(list(extent), sort_keys=True, default=str)
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(text.encode()).hexdigest()


def _hinted_clock(key: str | None, now: float) -> _Clock | None:
    """The live count a call for this extent took last, if it is not idle: an idle count is
    forgotten by the next call that takes one, and hints nothing (the verification)."""
    clock = _extent_hint.get(key) if key is not None else None
    if clock is None or clock not in _clocks or clock.idle(now):
        return None
    return clock


def _repoint_hints(old: _Clock, new: _Clock) -> None:
    """Hints to a count joined into another point to that one (the verification)."""
    for key, clock in _extent_hint.items():
        if clock is old:
            _extent_hint[key] = new


def _remember_extent(key: str | None, clock: _Clock) -> None:
    if key is None:
        return
    _extent_hint.pop(key, None)
    _extent_hint[key] = clock
    while len(_extent_hint) > MAX_EXTENT_HINTS:
        del _extent_hint[next(iter(_extent_hint))]


_clocks: list[_Clock] = []  # every live count, oldest first
_clock_of: dict[str, _Clock] = {}  # file id -> its count


def _drop_clock(clock: _Clock) -> None:
    if clock in _clocks:
        _clocks.remove(clock)
    for key in [k for k, c in _extent_hint.items() if c is clock]:
        del _extent_hint[key]  # a dropped count hints nothing, and is not kept alive by a hint
    for file_id in clock.files:
        if _clock_of.get(file_id) is clock:
            del _clock_of[file_id]


def _room_for(n: int, now: float) -> bool:
    """Whether `n` more file ids fit under MAX_CLOCK_FILES, once idle counts (no call for
    CLOCK_IDLE_S, none holding or waiting) are forgotten, oldest first. No other count is ever
    dropped or trimmed to make room: a task between its calls keeps its count, and a call with no
    room is not counted, and says so."""
    while len(_clock_of) + n > MAX_CLOCK_FILES:
        idle = [c for c in _clocks if c.idle(now)]
        if not idle:
            return False
        _drop_clock(min(idle, key=lambda c: c.last))
    return True


@dataclass
class _Taken:
    """What `_take_counts` gives a call: its count (held), or why it has none."""

    clock: _Clock | None = None
    created: bool = False
    busy: bool = False  # its deadline passed while another call held the count
    full: bool = False  # no room for a new count (MAX_CLOCK_FILES): this call is not counted
    spent: _Limit | None = None  # its time limit was spent while it waited for the count
    waited_s: float = 0.0  # how long it waited for the count's lock


async def _take_counts(
    file_ids: set[str], start: float, until: float, *, limit_s: int | None = None
) -> _Taken:
    """Take the count of a call whose extent resolved `file_ids`, its lock held, joined with every
    count its files touch. The locks of all of them are taken at once or none (each free, taken
    in order of the counts' ids, which never suspends), and while any is held by another call
    this one waits, looking again every LOCK_POLL_S, until `until` (its own budget). Counts it
    touches are joined under their locks into the oldest. Its files new to the count are added
    only while there is room (`_room_for`); with none, a new count is not made and the call is not
    counted (`full`). Idle counts are forgotten first. With `limit_s`, the wait also ends when the
    counts' time, the running calls' time so far and this call's own (from `start`) reach the
    limit: `spent`, with the limit as it stands. The count taken keeps this call's `start` as its
    holder's (`_Clock.holder_start`)."""
    waited_on: list[_Clock] = []
    first = _monotonic()
    try:
        while True:
            now = _monotonic()
            for clock in [c for c in _clocks if c.idle(now)]:
                _drop_clock(clock)
            touched = sorted(
                {c for f in file_ids if (c := _clock_of.get(f)) is not None}, key=lambda c: c.id
            )
            if not touched:
                if not _room_for(len(file_ids), now):
                    return _Taken(full=True)
                clock = _Clock(started=start, files=set(file_ids), last=now)
                _clocks.append(clock)
                for file_id in file_ids:
                    _clock_of[file_id] = clock
                await clock.lock.acquire()  # new and free: never suspends
                clock.calls += 1
                clock.holder_start = start
                return _Taken(clock, created=True, waited_s=now - first)
            if not any(c.lock.locked() for c in touched):
                for c in touched:
                    await c.lock.acquire()  # free: never suspends
                clock, others = touched[0], touched[1:]
                for other in others:
                    clock.join(other)
                    _repoint_hints(other, clock)
                    _drop_clock(other)
                    for file_id in other.files:
                        _clock_of[file_id] = clock
                    other.lock.release()  # its waiters look again, and find this count
                new = file_ids - clock.files
                if new and _room_for(len(new), now):
                    clock.files |= new
                    for file_id in new:
                        _clock_of[file_id] = clock
                clock.calls += 1
                clock.last = now
                clock.holder_start = start
                return _Taken(clock, waited_s=now - first)
            if limit_s is not None:
                spans = [(start, now)]
                for c in touched:
                    spans.extend([*c.done, *c.pending])
                    if c.holder_start is not None:
                        spans.append((c.holder_start, now))
                total = _union_total(spans)
                if limit_s - total < SPENT_BELOW_S:
                    # spent before this call began, or while it waited (said apart); its own
                    # interval and its call are counted when the holding call records its own
                    before = _union_total((a, min(b, start)) for a, b in spans[1:] if a < start)
                    calls = sum(c.calls + c.pending_calls for c in touched) + 1
                    holder = next(c for c in touched if c.lock.locked())
                    holder.pending.append((start, now))
                    holder.pending_calls += 1
                    # before it began: it did not wait; during its wait for the lock: said so;
                    # with no wait, by its own resolving beside the running call: its own time
                    spent_before = limit_s - before < SPENT_BELOW_S
                    in_wait = not spent_before and now - first >= LOCK_POLL_S
                    limit = _Limit(
                        limit_s,
                        total,
                        calls,
                        True,
                        waited=not (spent_before or in_wait),
                        lock_waited=in_wait,
                    )
                    return _Taken(spent=limit, waited_s=now - first)
            if now >= until:
                return _Taken(busy=True, waited_s=now - first)
            for c in waited_on:
                c.waiting -= 1
            waited_on = touched
            for c in waited_on:
                c.waiting += 1
            await asyncio.sleep(0)  # the call that holds it goes on first
            if any(c.lock.locked() for c in touched):
                await _sleep(min(LOCK_POLL_S, max(0.0, until - _monotonic())))
    finally:
        for c in waited_on:
            c.waiting -= 1


def _clock_done(
    clock: _Clock, start: float, end: float, *, ready_ids: set[str] | None = None
) -> None:
    """A call of the count ended: its interval is recorded and the count's lock released. A
    ready answer about every file of the count ends it, unless another call waits for it."""
    clock.add(start, end)
    if clock.pending:
        clock.done = _union([*clock.done, *clock.pending])
        clock.calls += clock.pending_calls
        clock.pending, clock.pending_calls = [], 0
        clock._bound()
    clock.last = end
    clock.holder_start = None
    if ready_ids is not None and clock.files <= ready_ids and clock.waiting == 0:
        _drop_clock(clock)
    clock.lock.release()


@dataclass
class _Limit:
    """What an answer says of the task's time limit (`time_limit_s`)."""

    limit_s: int
    total_s: float  # the calls' time so far, this call's included
    calls: int  # the calls of the count, this one included
    spent: bool  # less than SPENT_BELOW_S left
    waited: bool = True  # False: the limit was spent before this call could wait, so it did not
    lock_waited: bool = False  # ... spent while it waited for another call (not before it began)
    earlier_uncounted: bool = False  # a new count, on files already held when the call began

    @property
    def left_shown(self) -> int:
        return 0 if self.spent else max(1, math.floor(self.limit_s - self.total_s))

    @property
    def total_shown(self) -> int:
        """The total as said: with the time left, the limit exactly; once spent, at least it."""
        if self.spent:
            return max(math.ceil(self.total_s), self.limit_s)
        return self.limit_s - self.left_shown

    def as_field(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "time_limit_s": self.limit_s,
            "waited_total_s": self.total_shown,
            "calls": self.calls,
            "left_s": self.left_shown,
            "spent": self.spent,
        }
        if self.earlier_uncounted:
            out["note"] = EARLIER_UNCOUNTED
        return out


def _limit_of(clock: _Clock, limit_s: int, start: float, now: float, **kw: Any) -> _Limit:
    """The limit as it stands for a call holding `clock`, which began at `start` and whose
    interval is not yet recorded: the union of the count's intervals and this call's so far."""
    total = _union_total([*clock.done, *clock.pending, (start, now)])
    calls = clock.calls + clock.pending_calls
    return _Limit(limit_s, total, calls, limit_s - total < SPENT_BELOW_S, **kw)


# ---------------------------------------------------------------------------
# Pure rules
# ---------------------------------------------------------------------------

_DATE_RE = re.compile(r"(?<!\d)\d{8}(?!\d)")


@functools.lru_cache(maxsize=65_536)
def name_date(name: str) -> date | None:
    """The date a file name carries: its first run of exactly 8 digits that is a real YYYYMMDD."""
    for match in _DATE_RE.finditer(name):
        digits = match.group()
        try:
            return date(int(digits[:4]), int(digits[4:6]), int(digits[6:]))
        except ValueError:
            continue
    return None


def _block(block: Any) -> tuple[int, int] | None:
    """`[offset, length]`: a list or tuple of exactly two non-negative ints, length above 0."""
    if not isinstance(block, list | tuple) or len(block) != 2:
        return None
    offset, length = block
    if any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in (offset, length)):
        return None
    return (offset, length) if length > 0 else None


def _merge(blocks: Iterable[Any], size: int) -> list[tuple[int, int]]:
    """The union of the valid blocks, clipped to `[0, size)`, as sorted spans."""
    spans: list[tuple[int, int]] = []
    for block in blocks:
        parsed = _block(block)
        if parsed is None:
            continue
        offset, length = parsed
        end = min(offset + length, size)
        if end > offset:
            spans.append((offset, end))
    spans.sort()
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def covered_bytes(blocks: Iterable[Any], size: int) -> int:
    """How many bytes of `[0, size)` the blocks hold."""
    return sum(end - start for start, end in _merge(blocks, size))


def covers(blocks: Iterable[Any], size: int) -> bool:
    """Whether the blocks cover `[0, size)`. A size-0 span is covered by any block list."""
    return size <= 0 or covered_bytes(blocks, size) >= size


@dataclass
class Distribution:
    """What `GET /data/{id}/distribution` says, reduced to what readiness needs.

    `size` is the largest of the size the listing gave, every `logicalSize` or `virtualSize`
    reported, and the largest block end at a readable provider: a smaller, stale size must
    not let a partial replica look complete. It is 0 when no source gave a positive size.
    Then either the file is known to be empty (`empty`: the listing said exactly 0, nothing
    contradicts it, and every provider's entry is readable) and every provider that lists it
    covers it, or its size is unknown and nothing covers it (`known` is False).
    """

    size: int
    covering: frozenset[str]  # providers whose blocks cover [0, size)
    holders: frozenset[str]  # providers holding at least one block
    failed: frozenset[str]  # providers whose entry is unreadable: their blocks are unknown
    covered: dict[str, int] = field(default_factory=dict)  # bytes of [0, size) per provider
    empty: bool = False

    @property
    def known(self) -> bool:
        """Whether the file can be judged: it has a positive size, or is known to be empty."""
        return self.size > 0 or self.empty


def parse_distribution(body: Any, known_size: int | None = None) -> Distribution:
    """Reduce a distribution answer. `known_size` is the size from the file's listing, or
    None when the listing gave none.

    A provider is unreadable for this file (`failed`) when its entry says `success: false`,
    has no storage map, or carries anything but valid blocks: a block is accepted only as a
    list or tuple of exactly two non-negative ints with a length above 0.
    """
    per_provider = body.get("distributionPerProvider") if isinstance(body, dict) else None
    if not isinstance(per_provider, dict):
        per_provider = {}

    listing_size = (
        known_size
        if isinstance(known_size, int) and not isinstance(known_size, bool) and known_size >= 0
        else None
    )
    size = listing_size or 0
    sized = listing_size is not None  # some source has given a size (0 included)
    failed: set[str] = set()
    blocks_of: dict[str, tuple[list[tuple[int, int]], bool]] = {}
    for provider_id, entry in per_provider.items():
        # A failed entry carries an error and no other field (swagger DataRegDistribution).
        if not isinstance(entry, dict) or entry.get("success") is False:
            failed.add(provider_id)
            continue
        for size_field in ("logicalSize", "virtualSize"):  # 25.0 may say either
            reported = entry.get(size_field)
            if isinstance(reported, int) and not isinstance(reported, bool):
                size = max(size, reported)
                sized = True
        storages = entry.get("distributionPerStorageBackend")
        if not isinstance(storages, dict):
            failed.add(provider_id)
            continue
        blocks: list[tuple[int, int]] = []
        storage_failed = False
        malformed = False
        for storage in storages.values():
            if not isinstance(storage, dict) or storage.get("success") is False:
                storage_failed = True
                continue
            raw = storage.get("blocks")
            parsed = [_block(b) for b in raw] if isinstance(raw, list) else [None]
            if any(b is None for b in parsed):
                malformed = True
                break
            blocks.extend(b for b in parsed if b is not None)
        if malformed:
            failed.add(provider_id)
            continue
        blocks_of[provider_id] = (blocks, storage_failed)

    # A block that ends at some offset proves the file is at least that long. It raises a
    # size some source gave; it does not make one up where no source gave any.
    if sized:
        size = max([size, *(o + n for blocks, _ in blocks_of.values() for o, n in blocks)])
    all_readable = bool(blocks_of) and not failed and not any(sf for _, sf in blocks_of.values())
    empty = listing_size == 0 and size == 0 and all_readable

    covering: set[str] = set()
    holders: set[str] = set()
    covered: dict[str, int] = {}
    if empty:  # nothing to read: every provider that lists the file covers it
        covered = dict.fromkeys(blocks_of, 0)
        covering = set(blocks_of)
    if size > 0:  # with no positive size nothing is covered
        for provider_id, (blocks, storage_failed) in blocks_of.items():
            covered[provider_id] = covered_bytes(blocks, size)
            if covered[provider_id] > 0:
                holders.add(provider_id)
            if covers(blocks, size):
                covering.add(provider_id)
            elif storage_failed:
                failed.add(provider_id)  # a storage we could not read may hold the rest
    return Distribution(
        size, frozenset(covering), frozenset(holders), frozenset(failed), covered, empty
    )


def writes_complete(dist: Distribution, local_id: str, origin_id: str | None) -> bool:
    """Another provider covers the file, or it originates here and the local provider covers it."""
    if dist.covering - {local_id}:
        return True
    return origin_id == local_id and local_id in dist.covering


def is_ready(dist: Distribution, local_id: str, origin_id: str | None, flag: bool | None) -> bool:
    """The local provider covers the file and writes are complete.

    `flag` is `isFullyReplicatedLocally`: false means the file cannot be ready.
    """
    return (
        flag is not False
        and local_id in dist.covering
        and writes_complete(dist, local_id, origin_id)
    )


def classify(
    dist: Distribution,
    local_id: str,
    origin_id: str | None,
    *,
    flag: bool | None = None,
    offline: Iterable[str] = (),
    moving: bool = False,
) -> str | None:
    """None for a ready file, else the first matching reason (see REASONS).

    `offline`: providers Onezone says are not online. A provider whose distribution entry
    failed counts as down as well. `moving`: something is bringing the file here (an
    ongoing transfer to the local provider, or an unsatisfied placement rule).
    """
    if is_ready(dist, local_id, origin_id, flag):
        return None
    down = frozenset(offline) | dist.failed
    if not (dist.covering - {local_id} - down):
        # No online provider besides this one has the whole file. A down provider that
        # holds blocks of it makes it unreachable. A failed entry lists no blocks, so it
        # counts as holding some only when no online provider is known to hold any.
        remote_holders = dist.holders - {local_id}
        known_down = remote_holders & down
        unknown_down = dist.failed - {local_id}
        if known_down or (unknown_down and not (remote_holders - down)):
            return "unreachable"
    if not writes_complete(dist, local_id, origin_id):
        return "being_written"
    if moving:
        return "in_transfer"
    return "at_other_site"


def _within(path: str, ancestor: str) -> bool:
    ancestor = ancestor.rstrip("/")
    return path == ancestor or path.startswith(ancestor + "/")


# ---------------------------------------------------------------------------
# Extent: declare, then resolve to files
# ---------------------------------------------------------------------------


@dataclass
class FileInfo:
    file_id: str
    path: str  # absolute: /<space>/...
    space_id: str
    size: int = 0  # the largest size seen so far: listing, distribution, attributes
    size_known: bool = False  # some source gave a size (0 included)
    cover_size: int = 0  # the size the file was confirmed ready at
    flag: bool | None = None  # isFullyReplicatedLocally
    origin: str | None = None
    local_bytes: int = 0
    dist: Distribution | None = None
    state: str | None = None  # "ready", a reason in REASONS, "unchecked", or None (not looked at)
    items: set[int] = field(default_factory=set)  # the extent items that selected it

    @property
    def basename(self) -> str:
        return self.path.rsplit("/", 1)[-1]

    @property
    def known_size(self) -> int | None:
        return self.size if self.size_known else None


@dataclass
class _Item:
    dataset: str  # as declared
    space: str  # the space segment as declared: a space's name or its id
    # absolute directory path, /<space>[/dir...], with one leading or trailing slash dropped
    # (`my-dataset/sub` is read as /my-dataset/sub when its first segment is a space)
    root: str
    files: list[str]  # as declared: matched exactly, never trimmed or normalised
    ranges: list[tuple[date, date]]


_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_ITEM_KEYS = ("dataset", "files", "date_ranges")
_RANGE_KEYS = ("start", "end")


def _parse_day(value: Any, where: str) -> date:
    if not isinstance(value, str) or not _ISO_DAY.fullmatch(value):
        raise ValueError(f"{where} must be a date in YYYY-MM-DD form, got {value!r}")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(
            f"{where} {value!r} is not a calendar date: give a real day, as YYYY-MM-DD"
        ) from None


def _unknown_keys(raw: Mapping[str, Any], known: tuple[str, ...], where: str) -> None:
    """A field the item does not have is refused: dropped silently, it would widen the item
    (an item with no `files` and no `date_ranges` is the whole dataset)."""
    unknown = sorted(str(key) for key in raw if key not in known)
    if unknown:
        raise ValueError(
            f"{where} has no field {', '.join(repr(k) for k in unknown)}: "
            f"its fields are {', '.join(known)}"
        )


_BAD_COMPONENTS = ("", ".", "..")


def _dataset_root(dataset: str, where: str) -> tuple[str, str]:
    """(the dataset's directory as an absolute path, its space segment).

    One leading and one trailing slash are dropped (`/my-dataset/sub/` is `/my-dataset/sub`,
    and `my-dataset/sub` is read as `/my-dataset/sub` when its first segment is a space). An
    empty, `.` or `..` component is refused, and so is a second leading or trailing slash: the
    provider would resolve such a path to another directory (`/my-dataset/..` is above every
    space)."""
    body = dataset[1:] if dataset.startswith("/") else dataset
    body = body[:-1] if body.endswith("/") else body
    parts = body.split("/")
    if any(part in _BAD_COMPONENTS for part in parts):
        space = parts[0] if parts[0] not in _BAD_COMPONENTS else "my-dataset"
        raise ValueError(
            f"{where}.dataset {dataset!r} has an empty, '.' or '..' component: give a space "
            f"name such as '{space}', or an absolute directory path inside it such as "
            f"'/{space}/sub/dir'"
        )
    return "/" + body, parts[0]


def _check_file_path(name: str, where: str) -> None:
    """A declared file path is matched exactly, so an empty, `.` or `..` component could only
    ever select nothing (or, read loosely, another file): it is refused, with how to give it."""
    parts = (name[1:] if name.startswith("/") else name).split("/")
    if "/" in name and any(part in _BAD_COMPONENTS for part in parts):
        raise ValueError(
            f"{where} {name!r} has an empty, '.' or '..' component: give the file's exact "
            "name, its path inside the dataset (such as 'sub/data_20180801.nc') or its "
            "absolute path, without them"
        )


# How an explicitly empty selector is refused: it selects no file, and read as left out it
# would mean the whole dataset (an empty search result passed on would hold every file).
_EMPTY_SELECTOR = {
    "files": "name the files you need",
    "date_ranges": "give at least one date range",
}


def _selector(raw: Mapping[str, Any], key: str, where: str) -> list[Any]:
    """`files` or `date_ranges`: [] when left out; refused when given as null or an empty list."""
    if key not in raw:
        return []
    value = raw[key]
    if value is None or (isinstance(value, list) and not value):
        what = "null" if value is None else "empty"
        raise ValueError(
            f"{where}.{key} is {what}, so it selects no file: {_EMPTY_SELECTOR[key]}, or leave "
            f"{key} out (an item with neither files nor date_ranges means its whole dataset)"
        )
    if not isinstance(value, list):
        raise ValueError(f"{where}.{key} must be a list")
    return value


def check_extent_item(raw: Mapping[str, Any], where: str) -> None:
    """What the MCP schema would refuse with a generic error, refused first with a hint: a field
    the item (or a date range) does not have, and a selector given as null or empty."""
    _unknown_keys(raw, _ITEM_KEYS, where)
    for key in ("files", "date_ranges"):
        _selector(raw, key, where)
    ranges = raw.get("date_ranges")
    for r_index, rng in enumerate(ranges if isinstance(ranges, list) else ()):
        if isinstance(rng, Mapping):
            _unknown_keys(rng, _RANGE_KEYS, f"{where}.date_ranges[{r_index}]")


def _normalise_extent(extent: Sequence[Mapping[str, Any]]) -> list[_Item]:
    """Validate the extent. Declared names and paths are kept exactly as given."""
    if not isinstance(extent, list | tuple) or not 1 <= len(extent) <= MAX_EXTENT_ITEMS:
        raise ValueError(f"extent must be a list of 1 to {MAX_EXTENT_ITEMS} items")
    items: list[_Item] = []
    named = 0
    ranged = 0
    for index, raw in enumerate(extent):
        where = f"extent[{index}]"
        if not isinstance(raw, Mapping):
            raise ValueError(f"{where} must be an object")
        _unknown_keys(raw, _ITEM_KEYS, where)
        dataset = raw.get("dataset")
        if not isinstance(dataset, str) or not dataset.strip("/"):
            raise ValueError(f"{where}.dataset must be a space name or a path inside a space")
        root, space = _dataset_root(dataset, where)
        files = _selector(raw, "files", where)
        if not all(isinstance(f, str) and f for f in files):
            raise ValueError(f"{where}.files must be a list of file names or paths")
        for f_index, name in enumerate(files):
            _check_file_path(name, f"{where}.files[{f_index}]")
        if len(files) > MAX_FILES_PER_ITEM:
            raise ValueError(f"{where}.files may name at most {MAX_FILES_PER_ITEM} files")
        raw_ranges = _selector(raw, "date_ranges", where)
        if len(raw_ranges) > MAX_DATE_RANGES_PER_ITEM:
            raise ValueError(
                f"{where}.date_ranges may hold at most {MAX_DATE_RANGES_PER_ITEM} ranges"
            )
        ranged += len(raw_ranges)
        if ranged > MAX_DATE_RANGES:
            raise ValueError(
                f"The extent gives more than {MAX_DATE_RANGES} date ranges in all. Merge only "
                "ranges that overlap or touch (that selects the same files), or split the ranges "
                f"across calls of at most {MAX_DATE_RANGES}: a range that also spans the gaps "
                "between them would select the files in those gaps too."
            )
        ranges: list[tuple[date, date]] = []
        for r_index, rng in enumerate(raw_ranges):
            r_where = f"{where}.date_ranges[{r_index}]"
            if not isinstance(rng, Mapping):
                raise ValueError(f"{r_where} must be an object with start and end")
            _unknown_keys(rng, _RANGE_KEYS, r_where)
            start = _parse_day(rng.get("start"), f"{r_where}.start")
            end = _parse_day(rng.get("end"), f"{r_where}.end")
            if start > end:
                raise ValueError(
                    f"{r_where}: start {start.isoformat()} is after end {end.isoformat()}; "
                    "give the earlier day as start"
                )
            ranges.append((start, end))
        # A name or a range declared twice is looked for once.
        unique = list(dict.fromkeys(files))
        named += len(unique)
        if named > MAX_FILES:
            raise ValueError(
                f"The extent names more than {MAX_FILES} files in all. "
                "Declare a smaller extent, or select files by date range."
            )
        items.append(_Item(dataset, space, root, unique, list(dict.fromkeys(ranges))))
    return items


def _absolute(root: str, path: str) -> str:
    """`path` under the directory `root`, unless it is absolute already."""
    return path if path.startswith("/") else f"{root.rstrip('/')}/{path}"


_SKIPPED: Any = object()  # a bounded task that did not start because time ran out


async def _bounded[T, R](
    limit: int,
    items: Sequence[T],
    fn: Callable[[T], Awaitable[R]],
    deadline: float | None = None,
) -> list[Any]:
    """Run `fn` over `items`, `limit` at a time; a task not started by `deadline` is _SKIPPED."""
    semaphore = asyncio.Semaphore(limit)

    async def run(item: T) -> Any:
        async with semaphore:
            if deadline is not None and _monotonic() >= deadline:
                return _SKIPPED
            return await fn(item)

    tasks = [asyncio.ensure_future(run(item)) for item in items]
    try:
        return list(await asyncio.gather(*tasks))
    except BaseException:
        for task in tasks:
            task.cancel()
        raise


@dataclass
class _Transfer:
    file_id: str | None
    path: str | None
    replicating: str | None
    status: str | None


@dataclass(frozen=True)
class _Space:
    """The one space an item's space segment names, chosen by its id or its name."""

    space_id: str
    name: str
    # The name is a path's first segment for this space only: no other listed space has it as
    # its name or its id. When it is not, no path is looked up by it (`_list_dataset`).
    name_unique: bool
    dir_id: str | None = None  # the space's own directory, when the provider's list gives it


class _AmbiguousSpace(ValueError):
    """An item's space segment names more than one space: refused, never guessed."""


def _dir_id_of(entry: Mapping[str, Any]) -> str | None:
    for key in ("dirId", "fileId"):  # the swagger's Space: dirId, and fileId (deprecated)
        value = entry.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _space_label(entry: Mapping[str, Any]) -> str:
    return f"the space '{entry.get('name')}' (id '{entry['spaceId']}')"


def _choose_space(space: str, entries: list[dict[str, Any]]) -> _Space:
    """The space `space` names among the provider's list: one whose id is exactly `space`, or
    whose name is. Refused (ValueError, with the candidates) when no space or more than one does:
    a name that is another space's id, or a name two spaces share. Pure."""
    matches = {e["spaceId"]: e for e in entries if e["spaceId"] == space or e.get("name") == space}
    if not matches:
        names = sorted(e["name"] for e in entries if isinstance(e.get("name"), str))
        # Only the spaces this provider supports for the token are listed: another space of
        # that name may still exist, so "not found" says where it was looked for.
        raise ValueError(
            f"your provider supports no space named {space!r} for this token "
            f"(the spaces it lists: {names})"
        )

    def names_one(value: object) -> bool:
        return sum(value in (e["spaceId"], e.get("name")) for e in entries) == 1

    if len(matches) > 1:
        shown = " and ".join(_space_label(e) for e in matches.values())
        forms = [
            repr(form)
            for e in matches.values()
            for form in (e.get("name"), e["spaceId"])
            if isinstance(form, str) and form and names_one(form)
        ]
        how = (
            f"Give {' or '.join(dict.fromkeys(forms))} instead: each names one space only."
            if forms
            else "No name or id names one of them alone."
        )
        raise _AmbiguousSpace(
            f"{space!r} names more than one space at your provider: {shown}. {how}"
        )
    (entry,) = matches.values()
    name = entry.get("name")
    name = name if isinstance(name, str) and name else entry["spaceId"]
    return _Space(entry["spaceId"], name, names_one(name), _dir_id_of(entry))


class _Run:
    """One tool call: its local provider, its time limit, its caches, its REST-call limit.

    `deadline` is the monotonic time by which the current phase must be done. Phases set it
    as they begin. Every read made through `within` or `call_in_time` is cut off by it, so a
    chain of reads cannot run past the budget.
    """

    def __init__(self, local_id: str, deadline: float) -> None:
        self.local_id = local_id
        self.deadline = deadline
        self._rest = asyncio.Semaphore(CHECK_CONCURRENCY)
        self._space_of: dict[str, _Space] = {}
        self._spaces: list[dict[str, Any]] | None = None
        self._online: dict[str, asyncio.Future[bool]] = {}
        self._transfers: dict[str, asyncio.Future[list[_Transfer] | None]] = {}
        # declared paths read in their other form (M-59, `_other_form`), told in the answer
        self.read_as: list[str] = []

    def out_of_time(self) -> bool:
        return _monotonic() >= self.deadline

    async def within[R](self, work: Coroutine[Any, Any, R], until: float | None = None) -> R:
        """Await `work`, but no longer than the budget allows: TimeoutError once it is gone.
        `until`, an earlier cut-off for this one piece of work (never later than the budget)."""
        end = self.deadline if until is None else min(until, self.deadline)
        remaining = end - _monotonic()
        if remaining <= 0:
            work.close()
            raise TimeoutError("time budget used up")
        return await asyncio.wait_for(work, remaining)

    async def call[R](self, fn: Callable[..., Awaitable[R]], *args: Any, **kwargs: Any) -> R:
        """One REST call, within the limit of CHECK_CONCURRENCY in flight for the whole call."""
        async with self._rest:
            return await fn(*args, **kwargs)

    async def call_in_time[R](
        self, fn: Callable[..., Awaitable[R]], *args: Any, **kwargs: Any
    ) -> R:
        """`call`, cut off by the budget (waiting for the limit counts against it)."""
        return await self.within(self.call(fn, *args, **kwargs))

    async def space(self, space: str) -> _Space:
        """The one space `space` names, by its exact id or its exact name (see `_choose_space`).
        ValueError when none or more than one does; OnedataApiError when the provider's list
        cannot be read as one."""
        if space not in self._space_of:
            self._space_of[space] = _choose_space(space, await self.within(self._space_list()))
        return self._space_of[space]

    def space_names(self) -> set[str]:
        """The names and ids of the spaces the provider listed for this call (none if unread)."""
        return {
            str(value)
            for entry in self._spaces or []
            for value in (entry.get("name"), entry.get("spaceId"))
            if isinstance(value, str) and value
        }

    async def space_id(self, space: str) -> str:
        return (await self.space(space)).space_id

    async def _space_list(self) -> list[dict[str, Any]]:
        """The local provider's own `GET /spaces`, read once per call.

        No Onezone lookup, so a token valid only at the local provider resolves names too (the
        existing resolver also reads each space's details from Onezone). An answer that is not
        a list is the provider's failure, not a missing space: OnedataApiError.
        """
        if self._spaces is None:
            response = await self.call(request, get_oneprovider_config(), "GET", "/spaces")
            body = response["body"]
            if not isinstance(body, list):
                raise OnedataApiError(
                    "Oneprovider's list of spaces (GET /spaces) is not a list, so no dataset's "
                    "space can be resolved. Call again; if it persists, the provider is at fault.",
                    response,
                )
            self._spaces = [
                entry
                for entry in body
                if isinstance(entry, dict)
                and isinstance(entry.get("spaceId"), str)
                and entry["spaceId"]
            ]
        return self._spaces

    async def space_dir_id(self, space: _Space) -> str | None:
        """The id of the space's own directory, bound to the space's id: from the provider's list
        when it gives one (`dirId`, or the deprecated `fileId`), else from `GET /spaces/{id}`.
        None when neither says. TODO(first live run): what 25.0 lists here."""
        if space.dir_id:
            return space.dir_id
        segment = id_segment(space.space_id, "space id")
        response = await self.call_in_time(
            request, get_oneprovider_config(), "GET", f"/spaces/{segment}"
        )
        body = response.get("body")
        if not isinstance(body, dict) or body.get("spaceId") != space.space_id:
            return None  # an answer about another space (or none) gives no directory
        return _dir_id_of(body)

    async def provider_online(self, provider_id: str) -> bool:
        """Onezone's `online` for a provider, looked up once per call.

        BEST EFFORT: a failed lookup, or none made because the budget is gone, means online.
        """
        if provider_id not in self._online:
            self._online[provider_id] = asyncio.ensure_future(self._lookup_online(provider_id))
        return await self._online[provider_id]

    async def _lookup_online(self, provider_id: str) -> bool:
        try:
            # The id comes from a distribution answer: one encoded path segment, and an id
            # that cannot be one (empty, `.`, `..`, a `/`) is not looked up (ValueError).
            segment = id_segment(provider_id, "provider id")
            response = await self.call_in_time(
                request, get_onezone_config(), "GET", f"/providers/{segment}"
            )
            return response["body"].get("online") is not False
        except Exception:  # noqa: BLE001 - best effort: never fail a tool on this lookup
            return True

    async def moving(self, file: FileInfo) -> bool | None:
        """Something is bringing the file to the local provider; None if the budget ran out."""
        transfers = await self._ongoing_transfers(file.space_id)
        if transfers is None:
            return None
        for transfer in transfers:
            if (
                transfer.replicating == self.local_id
                and transfer.status in MOVING_STATES
                and (
                    transfer.file_id == file.file_id
                    or (transfer.path and _within(file.path, transfer.path))
                )
            ):
                return True
        rule = _rules.get(file.file_id)
        if rule is None:
            return False
        try:
            return (await self.call_in_time(get_qos_requirement, rule)).get("status") == "pending"
        except TimeoutError:
            return None
        except OnedataApiError:
            return False

    async def _ongoing_transfers(self, space_id: str) -> list[_Transfer] | None:
        if space_id not in self._transfers:
            self._transfers[space_id] = asyncio.ensure_future(self._load_transfers(space_id))
        return await self._transfers[space_id]

    async def _load_transfers(self, space_id: str) -> list[_Transfer] | None:
        """Ongoing transfers of a space (at most MAX_TRANSFERS).

        An empty list if Onedata will not say: listing needs the `space_view_transfers`
        privilege, and without it nothing is known to be moving. None if the budget ran
        out first.
        """
        try:
            listing = await self.call_in_time(
                list_space_transfers, space_id, state="ongoing", limit=MAX_TRANSFERS
            )
        except TimeoutError:
            return None
        except OnedataApiError:
            return []
        ids = [t for t in listing.get("transfers") or [] if isinstance(t, str)][:MAX_TRANSFERS]
        timed_out = False

        async def one(transfer_id: str) -> _Transfer | None:
            nonlocal timed_out
            try:
                body = await self.call_in_time(get_transfer, transfer_id)
            except TimeoutError:
                timed_out = True
                return None
            except OnedataApiError:
                return None
            status = body.get("transferStatus", body.get("transferState"))
            return _Transfer(
                body.get("fileId"),
                body.get("filePath"),
                body.get("replicatingProviderId"),
                status if isinstance(status, str) else None,
            )

        results = await _bounded(CHECK_CONCURRENCY, ids, one, self.deadline)
        if timed_out or any(r is _SKIPPED for r in results):
            return None
        return [t for t in results if t is not None]


async def _local_id_within(deadline: float) -> str:
    """The local provider's id, the read cut off by what is left of the budget."""
    remaining = deadline - _monotonic()
    if remaining <= 0:
        raise TimeoutError("time budget used up")
    return await asyncio.wait_for(_local_id(), remaining)


async def _local_id() -> str:
    global _local_provider_id
    if _local_provider_id is None:
        response = await request(get_oneprovider_config(), "GET", "/configuration")
        body = response["body"]
        provider_id = body.get("providerId") if isinstance(body, dict) else None
        if not isinstance(provider_id, str) or not provider_id:
            raise OnedataApiError("Oneprovider configuration carried no providerId")
        _local_provider_id = provider_id
    return _local_provider_id


@dataclass
class _Listing:
    files: list[FileInfo] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)  # why this is not the whole dataset
    root: str = ""  # the dataset's directory, its space named by name (a space id replaced)
    # False when the listing stopped before its end (time, a refusal, a page it could not read
    # on, directories it may not list): a file not in `files` may still be there
    complete: bool = True
    # the directories the listing named (absolute, as `root`): with the files' own parents, the
    # tree a not-found hint looks for a near name in (M-67); at most MAX_FILES, past which the
    # tree is not whole (`dirs_complete` False) and no file-side hint is given
    dirs: list[str] = field(default_factory=list)
    dirs_complete: bool = True


def _no_time(item: _Item) -> str:
    return (
        f"dataset '{item.dataset}': listing did not finish within the time budget. "
        "Call again, or give a smaller directory."
    )


def _no_such_directory(item: _Item) -> str:
    # A bare 404 does not say why (no such directory, or one this token cannot see): the
    # text names both and claims neither.
    return (
        f"dataset '{item.dataset}' not found at your provider: no such directory, or one this "
        "token cannot see. Give a space name or an existing absolute directory path."
    )


# A name not found is compared with its parent directory's entries, and the nearest is named
# when it is close: a name mis-copied from the brief by a letter or two (M-67). It is only ever
# named, never taken: the item stays unresolved, so the extent is never widened.
_DIGIT_RUNS = re.compile(r"\d+")
NEAR_CHECK_EVERY = 64  # candidates compared between two checks of the deadline
MAX_NEAR_HINTS = 10  # near hints in one call, all items together (each costs work, some a request)


@dataclass
class _NearBudget:
    """How many near hints a call may still give (M-67): one budget per call, shared by its
    items, so that the hints of an extent of many slips cost a bounded amount of work."""

    left: int = MAX_NEAR_HINTS

    def take(self) -> bool:
        if self.left <= 0:
            return False
        self.left -= 1
        return True


def _edit_distance(a: str, b: str, limit: int) -> int:
    """Levenshtein distance of `a` and `b`, or `limit + 1` when it exceeds `limit`. Banded: only
    the cells within `limit` of the diagonal are counted (O(limit x length))."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    big = limit + 1
    previous = {j: j for j in range(min(len(b), limit) + 1)}
    for i in range(1, len(a) + 1):
        lo, hi = max(0, i - limit), min(len(b), i + limit)
        current: dict[int, int] = {}
        for j in range(lo, hi + 1):
            if j == 0:
                current[j] = i
                continue
            cost = 0 if a[i - 1] == b[j - 1] else 1
            current[j] = min(
                previous.get(j, big) + 1,
                current.get(j - 1, big) + 1,
                previous.get(j - 1, big) + cost,
            )
        if min(current.values()) > limit:
            return big
        previous = current
    return min(previous.get(len(b), big), big)


def _bag_distance(a: Counter[str], b: Counter[str]) -> int:
    """A lower bound of the edit distance of two names from their letters alone: cheap, so most
    candidates are dropped before the distance itself is counted."""
    return max(sum((a - b).values()), sum((b - a).values()))


def nearest_name(
    missing: str, candidates: Iterable[str], out_of_time: Callable[[], bool] | None = None
) -> str | None:
    """The one entry of `candidates` close to `missing`, a name not found, or None. Close: at
    most 2 edits, and at most one per 8 characters of the longer name (so short names, which a
    letter tells apart, get none). Never an entry whose runs of digits differ from the name's in
    any way: another day's or another run's file is no slip of the name. Not when two entries
    are as close: nothing is guessed. `out_of_time` (the call's deadline), checked every
    NEAR_CHECK_EVERY candidates: once true, None (a hint is never worth the time)."""
    digits = _DIGIT_RUNS.findall(missing)
    letters = Counter(missing)
    best: str | None = None
    best_distance = 3
    tied = False
    for i, candidate in enumerate(candidates):
        if out_of_time is not None and i % NEAR_CHECK_EVERY == 0 and out_of_time():
            return None
        if candidate == missing or abs(len(candidate) - len(missing)) > 2:
            continue
        allowed = min(2, max(len(missing), len(candidate)) // 8)
        if allowed == 0 or _DIGIT_RUNS.findall(candidate) != digits:
            continue
        if _bag_distance(letters, Counter(candidate)) > allowed:
            continue
        distance = _edit_distance(missing, candidate, allowed)
        if distance > allowed:
            continue
        if distance < best_distance:
            best, best_distance, tied = candidate, distance, False
        elif distance == best_distance:
            tied = True
    return None if tied else best


def _joined(base: str, *segments: str) -> str:
    return "/".join([base.rstrip("/"), *segments]) if base else "/".join(segments)


def _is_last_page(page: Mapping[str, Any]) -> bool:
    """The rule `_list_dataset` reads a listing's end by: `isLast` true, or (Onedata 25.0) no
    `isLast` and a `nextPageToken` given as null. Anything else may have more after it."""
    return page.get("isLast") is True or (
        "isLast" not in page and "nextPageToken" in page and page["nextPageToken"] is None
    )


async def _dataset_near_entry(
    run: _Run, space: _Space, item: _Item, root: str, budget: _NearBudget
) -> str:
    """For a dataset not found: the nearest directory of its parent, from one page of that
    directory's children (M-67), or "". Only on this not-found path, only the parent (never
    another directory), only from a page that is the whole directory (`_is_last_page`), within
    the call's deadline and its near-hint budget, and never raising: a read that fails, runs
    out of time or is cut short names nothing. The parent is found as the dataset is, by one
    lookup of its path (the space's own directory too), bound to the space's id."""
    parent, _, missing = root.rpartition("/")
    if not missing or not parent or run.out_of_time() or not budget.take():
        return ""  # the space itself: its own refusal lists the spaces
    try:
        parent_id = await run.within(get_file_id(parent))
        if not parent_id:
            return ""
        parts = _file_id_parts(parent_id)
        if parts is not None and parts[1] != space.space_id:
            return ""
        response = await run.call_in_time(
            request,
            get_oneprovider_config(),
            "GET",
            f"/data/{id_segment(parent_id, 'directory id')}/children",
            json_body={"limit": LIST_PAGE_LIMIT, "offset": 0, "attributes": ["name", "type"]},
        )
    except (OnedataError, TimeoutError, ValueError, OSError, KeyError, TypeError):
        return ""
    page = response.get("body") if isinstance(response, dict) else None
    entries = page.get("children") if isinstance(page, dict) else None
    if not isinstance(entries, list) or not _is_last_page(page):
        return ""  # a partial page: the nearest of what was not read is not known
    names = [
        e["name"]
        for e in entries
        if isinstance(e, dict) and e.get("type") == "DIR" and isinstance(e.get("name"), str)
    ]
    match = nearest_name(missing, names, run.out_of_time)
    if match is None:
        return ""
    # in the caller's own form (a space given by its id stays so)
    declared = item.dataset.rstrip("/")
    head, slash, _ = declared.rpartition("/")
    parent_shown = (head or "/") if slash else ""
    suggested = f"{head}/{match}" if slash else match
    where = f" in '{parent_shown}'" if parent_shown else ""
    return f" The nearest entry{where} is '{match}' (as a dataset: '{suggested}')."


def _not_allowed(item: _Item) -> str:
    return (
        f"dataset '{item.dataset}' cannot be listed: the provider refused this token access "
        "to it. Declare data the token can read."
    )


def _shared_name(item: _Item, space: _Space) -> str:
    return (
        f"dataset '{item.dataset}': the name of its space, '{space.name}', is also another "
        "space's name or id at your provider, so no path inside it is looked up by that name. "
        f"Declare the space itself by its id ('{space.space_id}') and name the files by their "
        "path inside it."
    )


def _other_space(item: _Item, space: _Space, found: str) -> str:
    return (
        f"dataset '{item.dataset}' resolved to a directory of another space (id '{found}'), not "
        f"of the space '{space.name}' (id '{space.space_id}'), so nothing there is checked. "
        "Declare the space by its id, or an absolute directory path inside it."
    )


# An Onedata file or space id: a long run of hexadecimal digits. Given where a name or a path
# is asked for, it is named as an id in the hint.
_ID_LIKE = re.compile(r"[0-9A-Fa-f]{32,}")


def _looks_like_id(value: str) -> bool:
    return bool(_ID_LIKE.fullmatch(value.strip("/")))


def _status(exc: OnedataError) -> int | None:
    status = exc.response.get("status_code") if isinstance(exc.response, dict) else None
    return status if isinstance(status, int) else None


def _is_gone(exc: OnedataError) -> bool:
    """The provider answered that the path is not there: an unsupported space, a structured
    not-found (enoent, notFound) on a 4xx, or a bare 404. A 5xx is never read as gone."""
    if isinstance(exc, OnedataInvalidSpaceError):
        return True
    status = _status(exc)
    client_error = status is not None and 400 <= status < 500
    return status == 404 or (client_error and (exc.errno == "enoent" or exc.error_id == "notFound"))


def _is_forbidden(exc: OnedataError) -> bool:
    """A 403, or a 4xx with the `forbidden` error id or an `eacces`/`eperm` errno."""
    status = _status(exc)
    client_error = status is not None and 400 <= status < 500
    return status == 403 or (
        client_error and (exc.error_id == "forbidden" or exc.errno in {"eacces", "eperm"})
    )


_FILE_TYPES = frozenset({"REG", "DIR", "SYMLNK"})  # the swagger's FileType


async def _list_dataset(run: _Run, item: _Item, near: _NearBudget | None = None) -> _Listing:
    """All regular files under a dataset, and every reason that is not the whole story.

    Never completes a listing silently: a page that says more follows but gives no way to
    ask for it, an entry without an id, or directories the token cannot list all make the
    dataset unresolved. More than MAX_FILES regular files is refused as soon as it is seen.
    """
    listing = _Listing()
    near_budget = near if near is not None else _NearBudget()
    try:
        space = await run.space(item.space)
    except _AmbiguousSpace as exc:
        listing.problems.append(f"dataset '{item.dataset}': {exc}")
        return listing
    except ValueError as exc:
        if _looks_like_id(item.space):
            listing.problems.append(
                f"dataset '{item.dataset}' not found: it looks like an id, and no space your "
                "provider lists for this token has that id (a file's or a directory's id is not "
                "taken here). Give a space's name or id, or an absolute directory path such as "
                "'/my-dataset/sub'."
            )
        else:  # the message names the spaces the provider lists
            listing.problems.append(
                f"dataset '{item.dataset}' not found: {exc}. "
                "Give one of those names, or an absolute directory path inside one."
            )
        return listing
    except TimeoutError:
        listing.problems.append(_no_time(item))
        return listing
    # Once chosen, the space is bound to its id: its name is put in a path only when no other
    # space has that name or id, and the directory found is checked against the id.
    rest = item.root[len(item.space) + 1 :]  # "" for the space itself, else "/sub/dir"
    root = "/" + space.name + rest
    listing.root = root
    try:
        if space.name_unique:
            root_id = await run.within(get_file_id(root))
        elif rest:
            listing.problems.append(_shared_name(item, space))
            return listing
        elif (dir_id := await run.space_dir_id(space)) is not None:
            root_id = dir_id
        else:
            listing.problems.append(_shared_name(item, space))
            return listing
    except (FileNotFoundError, OnedataInvalidSpaceError):
        near = await _dataset_near_entry(run, space, item, root, near_budget)
        listing.problems.append(_no_such_directory(item) + near)
        return listing
    except OnedataApiError as exc:
        if _is_forbidden(exc):
            listing.problems.append(_not_allowed(item))
            return listing
        if not _is_gone(exc):  # a plain 404 or notFound from the lookup is "not found"
            raise
        near = await _dataset_near_entry(run, space, item, root, near_budget)
        listing.problems.append(_no_such_directory(item) + near)
        return listing
    except TimeoutError:
        listing.problems.append(_no_time(item))
        return listing
    parts = _file_id_parts(root_id)
    if parts is not None and parts[1] != space.space_id:
        listing.problems.append(_other_space(item, space, parts[1]))
        return listing
    space_id = space.space_id

    seen = 0
    incomplete = False
    inaccessible: list[str] = []
    token: str | None = None
    while True:
        # Paged by the directory's id: a path would be looked up again on every page.
        # The listing answers paths relative to the listed directory.
        try:
            page = await run.within(
                list_files_recursively(
                    root_id, attributes=LISTING_ATTRIBUTES, limit=LIST_PAGE_LIMIT, token=token
                )
            )
        except TimeoutError:
            listing.problems.append(_no_time(item))
            break
        except (OnedataApiError, OnedataInvalidSpaceError) as exc:
            if _is_forbidden(exc):
                listing.problems.append(_not_allowed(item))
                break
            if not _is_gone(exc):
                raise
            listing.problems.append(_no_such_directory(item))
            break
        except (AttributeError, TypeError):
            # The helper read a body that is not an object (null, a list, a page of HTML).
            incomplete = True
            break
        entries = page.get("files") if isinstance(page, dict) else None
        if not isinstance(entries, list):
            incomplete = True
            break
        for entry in entries:
            file_type = entry.get("type") if isinstance(entry, dict) else None
            if not isinstance(file_type, str) or file_type not in _FILE_TYPES:
                incomplete = True  # not an entry, or a type this tool does not know
                continue
            if file_type == "SYMLNK":
                continue
            rel = entry.get("path")
            if file_type == "DIR":
                incomplete = incomplete or not (isinstance(rel, str) and rel)
                if isinstance(rel, str) and rel:
                    if len(listing.dirs) < MAX_FILES:
                        listing.dirs.append(_absolute(root, rel))
                    else:
                        listing.dirs_complete = False
                continue
            seen += 1
            if seen > MAX_FILES:
                raise ValueError(
                    f"The dataset '{item.dataset}' has more than {MAX_FILES} files, and an "
                    f"extent of more than {MAX_FILES} files is refused. "
                    "Declare a smaller dataset, such as a subdirectory."
                )
            file_id = entry.get("fileId")
            if not isinstance(file_id, str) or not file_id or not isinstance(rel, str) or not rel:
                incomplete = True
                continue
            size = entry.get("size")
            size_known = isinstance(size, int) and not isinstance(size, bool) and size >= 0
            rate = entry.get("localReplicationRate")
            flag = entry.get("isFullyReplicatedLocally")
            origin = entry.get("originProviderId")
            info = FileInfo(
                file_id=file_id,
                path=_absolute(root, rel),
                space_id=space_id,
                size=size if size_known else 0,
                size_known=size_known,
                flag=flag if isinstance(flag, bool) else None,
                origin=origin if isinstance(origin, str) else None,
            )
            if isinstance(rate, int | float) and not isinstance(rate, bool):
                info.local_bytes = int(rate * info.size)
            elif info.flag:
                info.local_bytes = info.size
            listing.files.append(info)
        paths = page.get("inaccessiblePaths")
        if isinstance(paths, list):
            inaccessible.extend(p for p in paths if isinstance(p, str))
            incomplete = incomplete or not all(isinstance(p, str) for p in paths)
        elif paths is not None:
            incomplete = True
        next_token = page.get("nextPageToken")
        is_last = page.get("isLast")
        # Onedata 25.0 (measured live) omits `isLast` and ends with `nextPageToken: null`;
        # the swagger also documents `isLast`. Either marks the last page; `isLast: false`
        # with no usable token stays incomplete below.
        if is_last is True or (
            "isLast" not in page and "nextPageToken" in page and next_token is None
        ):
            break
        if not isinstance(next_token, str) or not next_token or next_token == token:
            incomplete = True  # not the last page, and no way to ask for the next one
            break
        token = next_token

    if incomplete:
        listing.problems.append(
            f"dataset '{item.dataset}': listing incomplete, not every page arrived. "
            "Call again, or give a smaller directory."
        )
    listing.complete = not (incomplete or inaccessible or listing.problems)
    for path in dict.fromkeys(inaccessible):
        listing.problems.append(
            f"directory '{_absolute(root, path)}' in '{item.dataset}' is not listed "
            "(no access), so files under it cannot be checked. "
            "Declare files outside it, or get access."
        )
    return listing


MAX_SAME_NAME_SHOWN = 5  # paths listed for a file name that more than one file has


def _same_name(item: _Item, name: str, matches: list[str]) -> str:
    shown = sorted(matches)
    listed = ", ".join(f"'{p}'" for p in shown[:MAX_SAME_NAME_SHOWN])
    if len(shown) > MAX_SAME_NAME_SHOWN:
        listed += f" and {len(shown) - MAX_SAME_NAME_SHOWN} more"
    inside = shown[0][len(item.root.rstrip("/")) + 1 :]
    return (
        f"file '{name}' in '{item.dataset}' matches {len(shown)} files ({listed}), so none of "
        f"them is taken: give the one you mean by its path inside the dataset (such as "
        f"'{inside}') or its absolute path."
    )


def _ticker(out_of_time: Callable[[], bool] | None) -> Callable[[int], None]:
    def tick(i: int) -> None:
        # every SELECT_CHECK_EVERY files, not before the first batch: a small selection is
        # done (it costs nothing), a large one stops within one batch of the deadline
        if out_of_time is not None and i and i % SELECT_CHECK_EVERY == 0 and out_of_time():
            raise TimeoutError("selection did not finish within the time budget")

    return tick


@dataclass
class ListingIndex:
    """One listing's files, indexed once for every item that selects from it: by path, by
    name, and (the files whose name carries a date) sorted by that date."""

    paths: list[str]
    known: set[str]
    by_name: dict[str, list[str]]
    days: list[date]  # sorted, one per dated file
    dated: list[str]  # the dated files, in the order of `days`
    dirs: tuple[str, ...] = ()  # directories the listing named (some hold no file)
    dirs_complete: bool = True  # False: more directories were listed than kept
    _tree: dict[str, dict[str, bool]] | None = field(default=None, repr=False, compare=False)
    _dirs_named: dict[str, list[str]] | None = field(default=None, repr=False, compare=False)

    def dirs_named(self, out_of_time: Callable[[], bool] | None = None) -> dict[str, list[str]]:
        """Each directory name -> the paths of the directories that have it, from `tree`; made
        once, only when a hint needs it (M-59), so a call's hints cost one pass over the tree,
        not one per name. Checks `out_of_time` as `tree` does (TimeoutError, nothing kept)."""
        if self._dirs_named is None:
            tick = _ticker(out_of_time)
            named: dict[str, list[str]] = {}
            for i, (parent, entries) in enumerate(self.tree(out_of_time).items()):
                tick(i)
                for entry, is_dir in entries.items():
                    if is_dir:
                        named.setdefault(entry, []).append(f"{parent}/{entry}")
            self._dirs_named = named
        return self._dirs_named

    def tree(self, out_of_time: Callable[[], bool] | None = None) -> dict[str, dict[str, bool]]:
        """Each directory's entries, name -> whether it is a directory, from the files' paths
        and the directories listed; made once, only when a not-found hint needs it (M-67).
        Checks `out_of_time` every SELECT_CHECK_EVERY paths (TimeoutError, nothing kept)."""
        if self._tree is None:
            tick = _ticker(out_of_time)
            tree: dict[str, dict[str, bool]] = {}

            def add(path: str, is_dir: bool) -> None:
                while path:
                    parent, _, name = path.rpartition("/")
                    entries = tree.setdefault(parent, {})
                    if name in entries:
                        entries[name] = entries[name] or is_dir
                        return
                    entries[name] = is_dir
                    path, is_dir = parent, True

            for i, d in enumerate(self.dirs):
                tick(i)
                add(d, True)
            for i, p in enumerate(self.paths):
                tick(i)
                add(p, False)
            self._tree = tree
        return self._tree

    @classmethod
    def of(
        cls,
        paths: Sequence[str],
        out_of_time: Callable[[], bool] | None = None,
        dirs: Sequence[str] = (),
        dirs_complete: bool = True,
    ) -> ListingIndex:
        tick = _ticker(out_of_time)
        by_name: dict[str, list[str]] = {}
        pairs: list[tuple[date, str]] = []
        for i, path in enumerate(paths):
            tick(i)
            name = path.rsplit("/", 1)[-1]
            by_name.setdefault(name, []).append(path)
            if (day := name_date(name)) is not None:
                pairs.append((day, path))
        pairs.sort()
        return cls(
            list(paths),
            set(paths),
            by_name,
            [d for d, _ in pairs],
            [p for _, p in pairs],
            tuple(dirs),
            dirs_complete,
        )


# A directory with more entries than one listing page gives no near entry: as for a dataset,
# whose parent is read one page only, and so that a hint never costs more than a page's work.
MAX_NEAR_CANDIDATES = LIST_PAGE_LIMIT


def _file_near_entry(
    item: _Item,
    name: str,
    index: ListingIndex,
    out_of_time: Callable[[], bool] | None = None,
) -> str:
    """For a file not found in a complete listing: its nearest entry (M-67), or "". From the
    listing in hand (no request).

    - A bare name is matched, as `select_paths` matches it, against the files of the whole
      dataset, at any depth: a hint only when the nearest name is one file of the listing.
    - A path: each part but the last against the directories of the directory it is looked for
      in, the last against its files; the first part not found is compared, in that one
      directory only. The corrected path is given in the caller's own form when it is a listed
      file, else the directory entry found is named.

    Never past the call's deadline (`out_of_time`), never over more than MAX_NEAR_CANDIDATES
    names, never on a tree the listing did not give whole (`dirs_complete`)."""
    if out_of_time is not None and out_of_time():
        return ""
    if "/" not in name:
        names = list(index.by_name)
        if len(names) > MAX_NEAR_CANDIDATES:
            return ""
        match = nearest_name(name, names, out_of_time)
        if match is None or len(index.by_name[match]) != 1:
            return ""
        return f" The nearest existing file is '{match}'."
    root = item.root.rstrip("/")
    absolute = name.startswith("/")
    if absolute and not name.startswith(root + "/"):
        return _not_inside_hint(item, name, index, out_of_time)
    if not index.dirs_complete:
        return ""
    if absolute:
        base, segments = root, name[len(root) + 1 :].split("/")
    else:
        base, segments = item.dataset.rstrip("/"), name.split("/")
    if any(not s for s in segments):
        return ""
    try:
        tree = index.tree(out_of_time)
    except TimeoutError:
        return ""
    current, shown = root, base
    for i, segment in enumerate(segments):
        entries = tree.get(current)
        if entries is None:
            return ""
        last = i == len(segments) - 1
        # the last part names a file, the others directories: each compared with its own kind
        if segment in entries and entries[segment] is not last:
            current, shown = f"{current}/{segment}", _joined(shown, segment)
            continue
        candidates = [n for n, is_dir in entries.items() if is_dir is not last]
        if len(candidates) > MAX_NEAR_CANDIDATES:
            return ""
        match = nearest_name(segment, candidates, out_of_time)
        if match is None:
            return ""
        corrected = [*segments[:i], match, *segments[i + 1 :]]
        if "/".join([root, *corrected]) in index.known:
            path = _joined(root, *corrected) if absolute else "/".join(corrected)
            return f" The nearest existing path is '{path}'."
        return f" The nearest entry in '{shown}' is '{match}'."
    return ""


def _names_a_space(item: _Item, name: str, spaces: Collection[str] = ()) -> bool:
    """A path with a leading slash whose first segment names a space: the dataset's own (by its
    name in the listing's paths), the space as the item declared it (a name or an id), or another
    space the token sees (`spaces`, names and ids). Such a path is an absolute one, outside the
    dataset's directory when it is not under it, and is never read inside the dataset (the
    external review of design/22: a subdirectory named like the space would be selected)."""
    first = name[1:].split("/", 1)[0]
    own = item.root.lstrip("/").split("/", 1)[0]
    return first in {own, item.space} or first in spaces


def _outside_hint(item: _Item, name: str) -> str:
    """For such a path (`_names_a_space`) not under the dataset's directory: that it is outside."""
    return (
        f" '{name}' starts with a space's name or id, so it is an absolute path, outside the "
        f"dataset's directory '{item.root.rstrip('/')}': give a path inside that directory, or "
        "declare as the dataset the directory that holds the file."
    )


def _other_form(
    item: _Item,
    name: str,
    known: set[str],
    complete: bool,
    *,
    spaces: Collection[str] = (),
    index: ListingIndex | None = None,
    out_of_time: Callable[[], bool] | None = None,
) -> str | None:
    """The one listed file a declared path names in its other form, when its own form can name
    none (M-59: Qwen3-Coder gave the files of a space as '/logs-…/log_….dat', with a leading
    slash, read as absolute; every item came back not found, and it answered that the files did
    not exist). None when there is no such file. Never more than the one file at that path:
    the extent is not widened.

    - A path with a leading slash that is not under the dataset's directory can name no file
      of the dataset as an absolute path (the listing is the dataset's), so it is read inside
      the dataset: '/logs-a/x.dat' in the space 'omcp-x' is '/omcp-x/logs-a/x.dat'. Taken from
      any listing, a partial one included: its own form is outside the dataset in any case.
    - A path without a leading slash that names no file inside the dataset is read as an
      absolute path when that is under the dataset's directory: 'omcp-x/logs-a/x.dat' in the
      space 'omcp-x' is '/omcp-x/logs-a/x.dat'. Only from a whole listing: in a partial one its
      own form may be among the files not listed (a subdirectory named like the space).

    After the external review of design/22: a leading-slash path whose first segment names a
    space (`_names_a_space`) is an absolute path and is not read inside; and a path without its
    slash is not read as absolute when the dataset's directory has a child directory named like
    its first segment (from the listing's tree, `index`; none read, none taken): its own form
    names that directory."""
    root = item.root.rstrip("/")
    if name.startswith("/"):
        if _within(name, root) or _names_a_space(item, name, spaces):
            return None
        inside = _absolute(root, name[1:])
        return inside if inside in known else None
    if not complete:
        return None
    absolute = "/" + name
    if not (absolute.startswith(root + "/") and absolute in known):
        return None
    if index is None:
        index = ListingIndex.of(sorted(known))
    try:
        tree = index.tree(out_of_time)
    except TimeoutError:
        return None
    if tree.get(root, {}).get(name.split("/", 1)[0]) is True:
        return None
    return absolute


def _read_as(item: _Item, name: str, taken: str) -> str:
    """What `_other_form` took, said in the answer (`read_as`): which form, and why."""
    if name.startswith("/"):
        return (
            f"file '{name}' in '{item.dataset}': no file of the dataset has that absolute path (an "
            f"absolute path starts with the space's name), so it was read as a path inside the "
            f"dataset: '{taken}'."
        )
    return (
        f"file '{name}' in '{item.dataset}': no file is at that path inside the dataset, so it "
        f"was read as an absolute path: '{taken}'."
    )


def _not_inside_hint(
    item: _Item,
    name: str,
    index: ListingIndex,
    out_of_time: Callable[[], bool] | None = None,
) -> str:
    """For a path with a leading slash outside the dataset whose reading inside the dataset is
    not a file either (M-59): what an absolute path is, and that reading not there either; then
    the nearest entry of that reading (M-67), or, for a single name, the one file of that name
    in the dataset. Only ever named, never taken."""
    root = item.root.rstrip("/")
    inside = name[1:]
    hint = (
        f" An absolute path starts with the space's name, and one inside this dataset with "
        f"'{root}/'; read as a path inside the dataset, '{inside}', it is not there either."
    )
    if "/" in inside:
        return hint + _file_near_entry(item, inside, index, out_of_time)
    same = index.by_name.get(inside, [])
    if len(same) == 1:
        return hint + f" The dataset's one file named '{inside}' is at '{same[0]}'."
    return hint


def _directory_hint(
    item: _Item, name: str, index: ListingIndex, out_of_time: Callable[[], bool] | None = None
) -> str:
    """For a declared file that is a directory of the dataset (M-59: Qwen3-Coder gave a directory
    as a file in RCi): that it is one, and how to select its files. Read from the listing in hand
    (no request): its tree of directories (`ListingIndex.tree`, from the files' paths and the
    directories the listing named). A path, in its own form or the other one (`_other_form`), or a
    bare name only when the listing gave every directory (`dirs_complete`) and exactly one has
    that name. Only ever named, never taken: a directory's files are more than the one name
    declared, so taking them would widen the extent."""
    root = item.root.rstrip("/")
    try:
        tree = index.tree(out_of_time)
    except TimeoutError:
        return ""

    def is_dir(path: str) -> bool:
        parent, _, last = path.rpartition("/")
        return tree.get(parent, {}).get(last) is True

    if name.startswith("/"):
        candidates = [name, root + name]
    elif "/" in name:
        candidates = [_absolute(root, name), "/" + name]
    elif index.dirs_complete:
        try:
            candidates = index.dirs_named(out_of_time).get(name, [])
        except TimeoutError:
            return ""
    else:
        candidates = []
    found = {p for p in candidates if p.startswith(root + "/") and is_dir(p)}
    if len(found) != 1:
        return ""
    (path,) = found
    inside = path[len(root) + 1 :]
    dataset = f"/{item.dataset.strip('/')}/{inside}"  # the absolute form, in the caller's space
    return (
        f" '{name}' is a directory of the dataset, not a file: to select the files in it, give it "
        f"as the dataset, '{dataset}', or name the files in it."
    )


def select_paths(
    item: _Item,
    paths: Sequence[str],
    *,
    complete: bool = True,
    out_of_time: Callable[[], bool] | None = None,
    index: ListingIndex | None = None,
    near: _NearBudget | None = None,
    read_as: list[str] | None = None,
    spaces: Collection[str] = (),
) -> tuple[list[str], list[str]]:
    """The paths of `paths` (every file listed under the item's dataset, absolute, named by the
    space's name) that an item selects, and a text for each thing it declares that selects no
    file or that cannot say which one. Pure: the tool's `_select` and the validation panel's
    scorer (`benchmark/k2val/readiness_oracles.extent_selects`) share this one rule.

    - neither `files` nor `date_ranges`: every file of the dataset;
    - `files`: each matched exactly as declared, by its absolute path, its path inside the
      dataset, or its name; a name that more than one file has selects none of them (the text
      lists them, to be given by path), never all of them. A path whose own form can name no file
      of the dataset is read in the other form when that names one listed file (M-59,
      `_other_form`): one declared path, one file, never more; each such reading is told in
      `read_as`, when the caller gives a list for it;
    - `date_ranges`: the files whose name carries a YYYYMMDD inside one of the ranges;
    - both: the files that either one selects (their union).

    `complete` False: `paths` is a listing that stopped early. A file or range not seen in it is
    unknown, never "not found"; a name seen once is not taken (another file of that name may be
    in the rest of the listing); a path seen is taken.

    `out_of_time` (the tool's deadline): checked every SELECT_CHECK_EVERY files or names; once
    true, TimeoutError (the caller reports the item as not selected in time). `index`: `paths`
    indexed once (`ListingIndex`) for all the items of one listing; built here if not given.
    Each date range is then a search of the sorted dates, not a scan of the files.
    """
    tick = _ticker(out_of_time)
    unresolved: list[str] = []
    if not item.files and not item.ranges:
        if not paths:
            unresolved.append(
                f"dataset '{item.dataset}' holds no files. "
                "Give a directory that holds the data, or name the files."
            )
        return list(paths), unresolved

    if index is None:
        index = ListingIndex.of(paths, out_of_time)
    known, by_name = index.known, index.by_name

    chosen: dict[str, None] = {}
    near = near if near is not None else _NearBudget()
    for i, name in enumerate(item.files):
        tick(i)
        # Names are matched exactly as declared: no trimming, no normalising. A path whose own
        # form can name no file of the dataset is read in the other form (M-59, `_other_form`).
        if "/" in name:
            own = name if name.startswith("/") else _absolute(item.root, name)
            matches = [own] if own in known else []
            other = (
                None
                if matches
                else _other_form(
                    item,
                    name,
                    known,
                    complete,
                    spaces=spaces,
                    index=index,
                    out_of_time=out_of_time,
                )
            )
            if other is not None:
                matches = [other]
                if read_as is not None:
                    read_as.append(_read_as(item, name, other))
        else:
            matches = by_name.get(name, [])
            if len(matches) > 1:
                unresolved.append(_same_name(item, name, matches))
                continue
            if matches and not complete:
                unresolved.append(
                    f"file '{name}' in '{item.dataset}' is not taken: the listing stopped early, "
                    "so another file of that name may be in the rest of it. Give it by its path "
                    "inside the dataset or its absolute path."
                )
                continue
        if not matches and not complete:
            unresolved.append(
                f"file '{name}' in '{item.dataset}' is unknown: it is not among the files listed "
                "before the listing stopped, so whether it is there is not known."
            )
        elif not matches and _looks_like_id(name):
            unresolved.append(
                f"file '{name}' in '{item.dataset}' not found: it looks like a file id, and "
                "files are given by their exact name or their absolute path."
            )
        elif (
            not matches
            and name.startswith("/")
            and not _within(name, item.root.rstrip("/"))
            and _names_a_space(item, name, spaces)
        ):
            unresolved.append(
                f"file '{name}' in '{item.dataset}' not found: "
                "give the exact file name, or its absolute path." + _outside_hint(item, name)
            )
        elif not matches:
            hint = ""
            if near.take():  # one unit of the call's hint budget for both hints (M-67, 2.2)
                hint = _directory_hint(item, name, index, out_of_time) or _file_near_entry(
                    item, name, index, out_of_time
                )
            unresolved.append(
                f"file '{name}' in '{item.dataset}' not found: "
                "give the exact file name, or its absolute path." + hint
            )
        chosen.update(dict.fromkeys(matches))

    for start, end in _merged_ranges(item.ranges, out_of_time):
        lo = bisect.bisect_left(index.days, start)
        hi = bisect.bisect_right(index.days, end)
        for k in range(lo, hi, SELECT_CHECK_EVERY):  # one batch of files between two checks
            if k > lo and out_of_time is not None and out_of_time():
                raise TimeoutError("selection did not finish within the time budget")
            chosen.update(dict.fromkeys(index.dated[k : min(k + SELECT_CHECK_EVERY, hi)]))
    for start, end in item.ranges:
        k = bisect.bisect_left(index.days, start)
        if k < len(index.days) and index.days[k] <= end:
            continue
        if not complete:
            unresolved.append(
                f"date range {start.isoformat()}..{end.isoformat()} in '{item.dataset}' is "
                "unknown: it matched no file among those listed before the listing stopped."
            )
        else:
            unresolved.append(
                f"date range {start.isoformat()}..{end.isoformat()} in '{item.dataset}' "
                "matched no file: dates are read from the YYYYMMDD in file names. "
                "Widen the range or name the files."
            )
    return list(chosen), unresolved


def _merged_ranges(
    ranges: Sequence[tuple[date, date]], out_of_time: Callable[[], bool] | None = None
) -> list[tuple[date, date]]:
    """The union of inclusive day ranges, as sorted, disjoint ranges."""
    tick = _ticker(out_of_time)
    merged: list[tuple[date, date]] = []
    for i, (start, end) in enumerate(sorted(ranges)):
        tick(i)
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _select(
    item: _Item,
    files: list[FileInfo],
    unresolved: list[str],
    *,
    complete: bool = True,
    out_of_time: Callable[[], bool] | None = None,
    index: ListingIndex | None = None,
    by_path: Mapping[str, FileInfo] | None = None,
    near: _NearBudget | None = None,
    read_as: list[str] | None = None,
    spaces: Collection[str] = (),
) -> list[FileInfo]:
    """The files an item declares (`select_paths`); what selects nothing goes to `unresolved`.
    `index` and `by_path`: the listing's, made once for all its items; `near`: the call's
    near-hint budget; `read_as`: where a path read in its other form is told (M-59)."""
    by_path = by_path if by_path is not None else {f.path: f for f in files}
    selected, problems = select_paths(
        item,
        list(by_path),
        complete=complete,
        out_of_time=out_of_time,
        index=index,
        near=near,
        read_as=read_as,
        spaces=spaces,
    )
    unresolved.extend(problems)
    tick = _ticker(out_of_time)
    out = []
    for i, path in enumerate(selected):
        tick(i)
        out.append(by_path[path])
    return out


def _merge_file(into: FileInfo, other: FileInfo) -> None:
    """The same file listed twice: keep the most that either listing says (never `setdefault`)."""
    if other is into:
        return
    into.size = max(into.size, other.size)
    into.size_known = into.size_known or other.size_known
    flags = {into.flag, other.flag} - {None}
    into.flag = False if False in flags else (True if flags else None)
    into.origin = into.origin or other.origin
    into.local_bytes = min(into.local_bytes, other.local_bytes)
    into.items |= other.items


async def _resolve(run: _Run, items: list[_Item]) -> tuple[list[FileInfo], list[str]]:
    """The files the extent declares, and every item that did not resolve."""
    unresolved: list[str] = []
    resolved: dict[str, FileInfo] = {}
    listings: dict[str, _Listing] = {}
    near = _NearBudget()  # the near hints of the whole call (M-67)
    indexed: dict[str, tuple[ListingIndex, dict[str, FileInfo]]] = {}
    for index, item in enumerate(items):
        cached = item.root in listings
        if not cached:
            listings[item.root] = await _list_dataset(run, item, near)
            unresolved.extend(listings[item.root].problems)
        listing = listings[item.root]
        if not listing.files and listing.problems:
            continue  # nothing to pick from; the problems are reported above
        named = replace(item, root=listing.root) if listing.root else item
        not_in_time = (
            f"dataset '{item.dataset}': its files were not selected within the time budget. "
            "Call again, or declare fewer files or date ranges."
        )
        if cached and run.out_of_time():  # a cached listing costs no request: check here
            unresolved.append(not_in_time)
            continue
        try:
            if item.root not in indexed:
                by_path = {f.path: f for f in listing.files}
                indexed[item.root] = (
                    ListingIndex.of(
                        list(by_path), run.out_of_time, listing.dirs, listing.dirs_complete
                    ),
                    by_path,
                )
            listing_index, by_path = indexed[item.root]
            selected = _select(
                named,
                listing.files,
                unresolved,
                complete=listing.complete,
                out_of_time=run.out_of_time,
                index=listing_index,
                by_path=by_path,
                near=near,
                read_as=run.read_as,
                spaces=run.space_names(),
            )
        except TimeoutError:
            unresolved.append(not_in_time)
            continue
        for f in selected:
            f.items.add(index)
            if f.file_id in resolved:
                _merge_file(resolved[f.file_id], f)
            else:
                resolved[f.file_id] = f
        if len(resolved) > MAX_FILES:
            raise ValueError(
                f"The extent resolves to more than {MAX_FILES} files. "
                "Declare a smaller extent: name files or date ranges."
            )
    return list(resolved.values()), unresolved


# ---------------------------------------------------------------------------
# Assess: classify files against their distribution
# ---------------------------------------------------------------------------


async def _assess(run: _Run, files: list[FileInfo], *, raise_errors: bool = True) -> None:
    """Set `state` (and `dist`, `local_bytes`) on each file; files not reached are "unchecked".

    A file is also unchecked when its distribution cannot be read, or no positive size is
    known for it, or the budget ran out before its follow-up reads. If every file was
    attempted and every read failed, the first error is raised: that is a broken
    connection, not an unready file. If some files were skipped at the deadline, the
    failures are not raised: all of those files are unchecked. With `raise_errors` False
    (the final pass of ensure) nothing is ever raised.
    """
    errors: list[OnedataApiError] = []

    async def one(f: FileInfo) -> None:
        try:
            body = await run.call_in_time(get_file_distribution, f.file_id)
        except TimeoutError:
            f.state = "unchecked"
            return
        except OnedataApiError as exc:
            errors.append(exc)
            f.state = "unchecked"
            return
        dist = parse_distribution(body, f.known_size)
        f.dist = dist
        if not dist.known:
            f.state = "unchecked"  # no size from any source: coverage cannot be judged
            return
        f.size = dist.size
        f.size_known = True
        f.local_bytes = min(dist.covered.get(run.local_id, 0), f.size)
        if is_ready(dist, run.local_id, f.origin, f.flag):
            f.state = "ready"
            f.cover_size = dist.size
            return
        if run.out_of_time():
            # No time left for the follow-up reads (provider, transfers, rule): the file is
            # known not to be ready, but why is not known.
            f.state = "unchecked"
            return
        remote = sorted((dist.holders | dist.covering) - {run.local_id} - dist.failed)
        online = await asyncio.gather(*(run.provider_online(p) for p in remote))
        offline = [p for p, up in zip(remote, online, strict=True) if not up]
        moving = False
        if writes_complete(dist, run.local_id, f.origin):
            moving = await run.moving(f)
            if moving is None:
                f.state = "unchecked"
                return
        f.state = classify(
            dist, run.local_id, f.origin, flag=f.flag, offline=offline, moving=moving
        )

    results = await _bounded(CHECK_CONCURRENCY, files, one, run.deadline)
    skipped = 0
    for f, result in zip(files, results, strict=True):
        if result is _SKIPPED:
            f.state = "unchecked"
            skipped += 1
    if raise_errors and files and not skipped and len(errors) == len(files):
        raise errors[0]


async def _reconfirm(run: _Run, files: list[FileInfo]) -> None:
    """The final pass before ensure answers ready: read each confirmed file's attributes again.

    A file stays ready only if the read says it is still fully replicated here and has not
    grown past the size it was confirmed at. A false `isFullyReplicatedLocally` is final:
    the file is not ready, and no assessment may make it ready again. A lost replica, or a
    bigger file, sends the file back to be judged anew. A read that fails, says nothing
    certain, or is skipped for want of time leaves the file `unchecked`. Never raises.
    """

    async def one(f: FileInfo) -> None:
        try:
            attributes = await run.call_in_time(
                get_file_attributes, f.file_id, attributes=POLL_ATTRIBUTES
            )
        except (OnedataApiError, TimeoutError):
            f.state = "unchecked"
            return
        flag = attributes.get("isFullyReplicatedLocally")
        size = attributes.get("size")
        if not isinstance(flag, bool) or not isinstance(size, int) or isinstance(size, bool):
            f.state = "unchecked"
            return
        f.flag = flag  # what the final read says, whatever the earlier ones said
        if size >= 0:
            f.size = max(f.size, size)  # a bigger file is judged at its bigger size
            f.size_known = True
        if flag and 0 <= size <= f.cover_size:
            return
        f.state = None  # not ready as it stands: judged anew, with this flag

    results = await _bounded(CHECK_CONCURRENCY, files, one, run.deadline)
    for f, result in zip(files, results, strict=True):
        if result is _SKIPPED:
            f.state = "unchecked"


# ---------------------------------------------------------------------------
# The answer
# ---------------------------------------------------------------------------


def _noun(n: int) -> str:
    return f"{n} file" if n == 1 else f"{n} files"


def _unchecked_sentence(n: int, *, ensure: bool, spent: bool = False) -> str:
    """Files whose state could not be settled, why, and the next step (M-74: Gemma relayed a bare
    "1 file could not be checked." and stopped, where a second read would have settled it).

    True of every way a file ends unchecked (`_assess`, `_reconfirm`): a read that failed, a read
    or a follow-up cut off by the time budget (or never started for it), or a distribution that
    gives no size from any source. Which one is not said: the answer keeps no read error. A later
    read may settle each, so the next step is to call again; if it persists, the file's state is
    not known, which is what to report. ensure's next call reads every file again anyway; once
    its time limit is spent (`spent`) no next call is said, only that the state is not known
    (the external review of design/22)."""
    it, they = ("it", "it") if n == 1 else ("them", "they")
    known = "whether it is ready is not known" if n == 1 else "whether they are ready is not known"
    sentence = (
        f"{_noun(n)} could not be checked: the provider's answers about {it} failed, ran out of "
        f"time or did not say enough to judge {it}"
    )
    if ensure and spent:
        return f"{sentence}, so {known}."
    sentence += "."
    if ensure:
        return f"{sentence} The next call reads {it} again."
    return (
        f"{sentence} Call again: a later read may settle {it}. If {they} still cannot be checked, "
        f"report {it} as not checked: {known}."
    )


def _phrase(reason: str, n: int, *, ensure: bool) -> str:
    """What a reason means, for the advice."""
    be = "is" if n == 1 else "are"
    poss = "its" if n == 1 else "their"
    if reason == "being_written":
        tail = "" if ensure else f", so {poss} bytes are incomplete"
        return f"{_noun(n)} {be} still being written at {poss} owner{tail}."
    if reason == "at_other_site":
        return f"{_noun(n)} {be} complete at another provider and not yet at yours."
    if reason == "in_transfer":
        return f"{_noun(n)} {be} on the way to your provider."
    return f"the only copies of {_noun(n)} are at a provider that is down."


# Why a file's hold is missing, as far as the provider's answers show, in the order the advice
# names them. Only a refusal (403, `forbidden`, `eacces`, `eperm`) is called one.
HOLD_CAUSES = (
    "refused",
    "rejected",
    "impossible",
    "no_answer",
    "not_confirmed",
    "gone",
    "out_of_time",
    "limit_spent",
)


def _hold_sentence(cause: str, n: int, *, spent: bool = False) -> str:
    """Why a hold is missing, and what the next call does about it, except once the time limit
    is spent (`spent`): a call made then places nothing, so no next call is promised (the
    external review of design/22)."""
    files = _noun(n)

    def then(next_call: str) -> str:
        return "." if spent else f"; {next_call}."

    if cause == "refused":
        return (
            f"A hold could not be placed for {files}: the provider refused this token the right "
            "to add QoS requirements."
        )
    if cause == "rejected":
        return f"A hold could not be placed for {files}: the provider rejected the request" + then(
            "the next call tries again"
        )
    if cause == "impossible":
        return (
            f"For {files}, the provider reports the hold as impossible, so it does not keep the "
            "data at your provider (its id is under hold_failed)."
        )
    if cause == "no_answer":
        return (
            f"For {files}, the request to place a hold got no answer in time: a hold may have "
            "been placed, and is not listed" + then("the next call looks for it before placing one")
        )
    if cause == "not_confirmed":
        return (
            f"For {files}, the hold could not be read back to confirm it (its id is under "
            "hold_failed)" + then("the next call reads it again")
        )
    if cause == "gone":
        return f"For {files}, the hold was removed before this answer" + then(
            "the next call holds the file again"
        )
    if cause == "limit_spent":
        return f"For {files}, no hold was found, and none is placed: your time limit is spent."
    return f"For {files}, no hold was placed: the time ran out first" + then(
        "the next call places it"
    )


_CAN_WAIT_FOR = ("being_written", "in_transfer", "at_other_site")
# Files complete at another provider: what is still missing of them here is a known byte count.
_COMPLETE_ELSEWHERE = ("in_transfer", "at_other_site")
# Causes after which a hold may well be there: never said to be "not held" (only not confirmed).
_UNKNOWN_HOLD = ("no_answer", "not_confirmed")


def _seconds(value: float) -> str:
    return f"{value:.0f}" if float(value).is_integer() else f"{value:g}"


def _size(n: int) -> str:
    """A byte count for a sentence: '512 bytes', '1.5 KiB', '128 MiB'."""
    if n < 1024:
        return "1 byte" if n == 1 else f"{n} bytes"
    units = ("KiB", "MiB", "GiB", "TiB", "PiB")
    value, power = float(n) / 1024, 0
    while value >= 1024 and power < len(units) - 1:
        value, power = value / 1024, power + 1
    text = f"{value:.1f}" if value < 10 else f"{value:.0f}"
    return f"{text.removesuffix('.0')} {units[power]}"


def _cap_shown(cap_s: float) -> str:
    """The cap of one call as the advice says it: in whole seconds, rounded up, so that a call's
    `waited_s` (rounded) never reads as more than the bound said ("about")."""
    return str(math.ceil(cap_s))


def _time_took(waited_s: int) -> str:
    """How long this ensure call took (M-57, M-66): only what was measured, the call's own
    `waited_s`, confirmation included (no running total: the tool keeps none across calls). The
    caller's `deadline_s` is not told back: a model with no time limit took it for a budget
    (M-66). No split of the time between phases is said (the review of 2026-12-15)."""
    return f"This call took {waited_s} s."


def _calls(n: int) -> str:
    return "1 call" if n == 1 else f"{n} calls"


def _next_step(cap_s: float | None, report: str, limit: _Limit | None) -> list[str]:
    """The end of an ensure answer that speaks of waiting (design/22). With no time limit: the
    go-ahead alone (`GO_AHEAD`), no stop branch. With one: what the calls for these files have
    taken of it and what is left, and how long the next call waits at most (`LIMIT_LEFT`); once
    it is spent, the total, the number of calls, and to stop and report (`LIMIT_SPENT`)."""
    cap = _cap_shown(cap_s if cap_s is not None else MAX_WAIT_DEFAULT_S)
    confirm = CONFIRM_AFTER.format(grace=_seconds(ENSURE_GRACE_S))
    if limit is None:
        return [GO_AHEAD.format(cap=cap, confirm=confirm)]
    calls = _calls(limit.calls)
    if limit.spent:
        return [
            LIMIT_SPENT.format(
                total=limit.total_shown, calls=calls, limit=limit.limit_s, report=report
            )
        ]
    return [
        LIMIT_LEFT.format(
            total=limit.total_shown,
            limit=limit.limit_s,
            calls=calls,
            left=limit.left_shown,
            next=min(int(cap), limit.left_shown),
            confirm=confirm,
        )
    ]


def _missing_bytes(files: Sequence[FileInfo], local_id: str) -> int | None:
    """The bytes of these files not yet at the local provider, or None (nothing said) unless
    every count is sound: each file has a readable local entry in its distribution and a known
    size, and its isFullyReplicatedLocally, where known, agrees with its local blocks. A count
    that could be wrong is not given (the review of 2026-12-15)."""
    for f in files:
        if f.dist is None or local_id in f.dist.failed or not f.size_known:
            return None
        if f.flag is not None and f.flag != (f.local_bytes >= f.size):
            return None
    return sum(max(0, f.size - min(f.local_bytes, f.size)) for f in files)


def _missing_counted(
    by_reason: Mapping[str, list[FileInfo]],
    unresolved: Sequence[str],
    unchecked: int,
    local_id: str | None,
) -> int:
    """The bytes still missing that the advice may give, 0 (nothing said) when no sound count
    exists: no local provider to count against, or a file unresolved or unchecked (its bytes
    are not known, so the others' would understate what is still to come), or `_missing_bytes`
    finding a count unsound."""
    if local_id is None or unresolved or unchecked:
        return 0
    missing = _missing_bytes(
        [f for r in _COMPLETE_ELSEWHERE for f in by_reason.get(r, [])], local_id
    )
    return missing or 0


def _still_to_come(counts: Mapping[str, int], missing_bytes: int) -> list[str]:
    """What waiting longer would still have to wait for, as far as it is known (M-57): never a
    time. Of the files complete elsewhere the bytes not yet here are known, their rate is not.
    Of a file being written nothing is said: "When the writing will end is not known." was
    cited as a reason to stop by agents with no time limit (M-66) and changes no branch."""
    out: list[str] = []
    if missing_bytes > 0 and any(counts.get(r) for r in _COMPLETE_ELSEWHERE):
        out.append(
            f"Still missing at your provider: {_size(missing_bytes)} of data complete elsewhere."
        )
    return out


def _advice(
    *,
    ready: bool,
    counts: Mapping[str, int],
    unresolved: int,
    unchecked: int,
    waited_s: int | None,
    data_ready: bool = False,
    hold_causes: Mapping[str, int] | None = None,
    ensure_offered: bool = False,
    cap_s: float | None = None,
    missing_bytes: int = 0,
    limit: _Limit | None = None,
) -> str:
    """Plain sentences: what the answer means. Every reason a file is not ready is named, in
    REASONS order, then what was not resolved or checked, then why holds are missing (ensure),
    in HOLD_CAUSES order. It names a tool only where that tool is offered (design/10, gate 2):
    check's answer points to ensure_readiness when the caller says it is offered
    (`ensure_offered`), for files whose reason ensure_readiness can act on.

    Where ensure's data could still come by waiting, it says what is still to come, how long
    this call took, then the next step (`_next_step`): with no time limit (`limit` None) the
    go-ahead alone; with one, what is left of it, or, once it is spent (whether or not waiting
    could help), to stop and report (design/22).

    Never advice on what the agent does with the data.
    """
    ensure = waited_s is not None
    if ready:
        text = "Ready: all declared files are complete and readable at your provider now"
        return text + (", and each is held there." if ensure else ".")

    hold_causes = hold_causes or {}
    sentences: list[str] = []
    if data_ready:  # ensure only: the data are, the holds are not (or are not confirmed)
        missing = sum(hold_causes.get(c, 0) for c in HOLD_CAUSES if c not in _UNKNOWN_HOLD)
        unknown = sum(hold_causes.get(c, 0) for c in _UNKNOWN_HOLD)
        halves = []
        if missing:
            halves.append(f"{_noun(missing)} {'is' if missing == 1 else 'are'} not held there")
        if unknown:
            halves.append(f"the hold of {_noun(unknown)} could not be confirmed")
        sentences.append(
            "the data are complete and readable at your provider now (data_ready), but "
            f"{' and '.join(halves)}."
        )
    for reason in REASONS:
        if counts.get(reason):
            sentences.append(_phrase(reason, counts[reason], ensure=ensure))
    if unresolved:
        what = "item was" if unresolved == 1 else "items were"
        sentences.append(f"{unresolved} declared {what} not resolved (see unresolved).")
    spent = limit is not None and limit.spent
    if unchecked:
        sentences.append(_unchecked_sentence(unchecked, ensure=ensure, spent=spent))
    for cause in HOLD_CAUSES:
        if hold_causes.get(cause):
            sentences.append(_hold_sentence(cause, hold_causes[cause], spent=spent))
    waitable = sum(counts.get(reason, 0) for reason in _CAN_WAIT_FOR)
    if ensure and (waitable or spent):
        if waitable:
            sentences.extend(_still_to_come(counts, missing_bytes))
        if limit is not None and not limit.waited:
            sentences.append(DID_NOT_WAIT_AFTER_LOCK if limit.lock_waited else DID_NOT_WAIT)
        elif cap_s is not None:
            sentences.append(_time_took(waited_s))
        sentences.extend(_next_step(cap_s, REPORT_NOT_READY, limit))
    elif ensure_offered and waitable:
        sentences.append(ensure_pointer(waitable))
    lead = f"Not ready after {waited_s} s:" if ensure else "Not ready:"
    return f"{lead} {' '.join(sentences)}"


@dataclass
class _Hold:
    """What one ensure call holds: kept in the call's own result, never re-read from what the
    process remembers (another call may have changed that meanwhile)."""

    expression: str
    held: dict[str, str] = field(default_factory=dict)  # file id -> the rule confirmed for it
    failed: dict[str, tuple[FileInfo, str]] = field(default_factory=dict)  # id -> (file, cause)
    # the rule of a failed hold that may exist (not confirmed) or does but holds nothing
    # (impossible): file id -> (rule id, whether this call found it rather than placed or
    # remembered it). Found ones are listed apart in the answer.
    failed_rules: dict[str, tuple[str, bool]] = field(default_factory=dict)
    # files already held by a requirement exactly like this tool's hold, which this call found
    # and did not place (M-45): file id -> that requirement's id. They count as held (`ready`),
    # and are listed apart from this call's own holds.
    found: dict[str, str] = field(default_factory=dict)

    def fail(
        self, file: FileInfo, cause: str, rule_id: str | None = None, *, found: bool = False
    ) -> None:
        self.held.pop(file.file_id, None)
        self.found.pop(file.file_id, None)
        self.failed[file.file_id] = (file, cause)
        if rule_id is not None:
            self.failed_rules[file.file_id] = (rule_id, found)

    def failed_ids(self, files: list[FileInfo], cause: str, *, found: bool) -> list[str]:
        """The rule ids of the files whose hold failed for `cause`, in the files' path order:
        this call's own or remembered ones, or (`found`) those it found."""
        return [
            self.failed_rules[f.file_id][0]
            for f in sorted(files, key=lambda f: f.path)
            if self.failed.get(f.file_id, (None, None))[1] == cause
            and self.failed_rules.get(f.file_id, ("", not found))[1] == found
        ]

    def holds(self, file_id: str) -> str | None:
        """The rule this call counts as holding the file, its own or one it found."""
        return self.held.get(file_id) or self.found.get(file_id)

    def ids(self, files: list[FileInfo], *, found: bool = False) -> list[str]:
        """The ids of the rules that hold the files, in the files' path order: this call's own,
        or (`found`) those it found already there."""
        rules = self.found if found else self.held
        return [rules[f.file_id] for f in sorted(files, key=lambda f: f.path) if f.file_id in rules]

    def causes(self) -> dict[str, int]:
        found = [cause for _, cause in self.failed.values()]
        return {cause: found.count(cause) for cause in HOLD_CAUSES if cause in found}


def _examples(files: Iterable[FileInfo]) -> list[str]:
    return sorted(f.path for f in files)[:MAX_EXAMPLES]


def _with_examples(files: list[FileInfo]) -> dict[str, Any]:
    """A count and at most MAX_EXAMPLES paths; how many are not shown, when any are not."""
    out: dict[str, Any] = {"files": len(files), "examples": _examples(files)}
    if len(files) > MAX_EXAMPLES:
        out["examples_not_shown"] = len(files) - MAX_EXAMPLES
    return out


def _answer(
    files: list[FileInfo],
    unresolved: list[str],
    *,
    hold: _Hold | None = None,
    waited_s: int | None = None,
    ensure_offered: bool = False,
    cap_s: float | None = None,
    local_id: str | None = None,
    read_as: Sequence[str] = (),
    limit: _Limit | None = None,
    not_counted: bool = False,
) -> dict[str, Any]:
    """The answer of either tool. `resolved_files` counts the files the extent resolved to (not
    those unresolved), `ready_files` those of them confirmed ready. ensure's `ready` asks more
    than its `data_ready`: every resolved file also held, its hold confirmed for this answer.
    ensure passes the cap of one call, which its advice says, and the local provider's id,
    against which the bytes still missing are counted (M-57, M-66)."""
    data_ready = bool(files) and not unresolved and all(f.state == "ready" for f in files)
    ready = data_ready and (hold is None or len(hold.held) + len(hold.found) == len(files))
    by_reason: dict[str, list[FileInfo]] = {}
    unchecked = 0
    for f in files:
        if f.state in REASONS:
            by_reason.setdefault(f.state, []).append(f)
        elif f.state != "ready":
            unchecked += 1

    answer: dict[str, Any] = {"ready": ready}
    if hold is not None:
        answer["data_ready"] = data_ready
    answer["resolved_files"] = len(files)
    # How many of them are ready: the examples per reason are at most three, so the count says
    # how many the answer is about (design/17, decision 5).
    answer["ready_files"] = sum(f.state == "ready" for f in files)
    answer["bytes"] = sum(f.size for f in files)
    if not data_ready:
        answer["bytes_local"] = sum(min(f.local_bytes, f.size) for f in files)
        if by_reason:
            answer["not_ready"] = {
                reason: _with_examples(by_reason[reason])
                for reason in REASONS
                if reason in by_reason
            }
        shown = unresolved[:MAX_UNRESOLVED_SHOWN]
        if len(unresolved) > len(shown):
            shown.append(f"... and {len(unresolved) - len(shown)} more")
        answer["unresolved"] = shown
        if unchecked:
            answer["unchecked"] = unchecked
    if read_as:  # declared paths read in their other form (M-59): said, whatever the verdict
        shown_as = list(read_as[:MAX_UNRESOLVED_SHOWN])  # capped as `unresolved` is (the review)
        if len(read_as) > len(shown_as):
            shown_as.append(f"... and {len(read_as) - len(shown_as)} more")
        answer["read_as"] = shown_as
    answer["advice"] = _advice(
        ready=ready,
        counts={r: len(fs) for r, fs in by_reason.items()},
        unresolved=len(unresolved),
        unchecked=unchecked,
        waited_s=waited_s,
        data_ready=data_ready,
        hold_causes=hold.causes() if hold else None,
        ensure_offered=ensure_offered and hold is None,
        cap_s=cap_s,
        missing_bytes=_missing_counted(by_reason, unresolved, unchecked, local_id),
        limit=limit,
    )
    if not_counted and not ready:  # a limit given, and no room to count this call (design/22)
        answer["advice"] += " " + FULL_NOT_COUNTED
    if hold is not None:
        answer["waited_s"] = waited_s
        if limit is not None:  # the task's time limit, as the server counts it (design/22)
            answer["time_limit"] = limit.as_field()
        ids = hold.ids(files)
        # Each id is a QoS requirement that keeps its file here until it is removed: the
        # answer says which, so the holds can be released (design/18, decision 3).
        answer["held"] = {
            "files": len(hold.held),
            "rule": hold.expression,
            "qos_requirement_ids": ids[:MAX_HOLD_IDS_SHOWN],
        }
        if len(ids) > MAX_HOLD_IDS_SHOWN:
            answer["held"]["qos_requirement_ids_not_shown"] = len(ids) - MAX_HOLD_IDS_SHOWN
            answer["held"]["note"] = HOLD_IDS_ELSEWHERE
        if hold.found:  # M-45: held, but not by this call
            found = hold.ids(files, found=True)
            answer["held"]["already_held_by_existing_requirement"] = len(hold.found)
            answer["held"]["existing_qos_requirement_ids"] = found[:MAX_HOLD_IDS_SHOWN]
            if len(found) > MAX_HOLD_IDS_SHOWN:
                answer["held"]["existing_qos_requirement_ids_not_shown"] = (
                    len(found) - MAX_HOLD_IDS_SHOWN
                )
            answer["held"]["existing_note"] = FOUND_HOLDS_NOTE
        if hold.failed:
            failed = [f for f, _ in hold.failed.values()]
            answer["hold_failed"] = {**_with_examples(failed), "causes": hold.causes()}
            # The rules of failed holds: this call's own (placed or remembered) and the ones it
            # found, never in one list (the review of 2026-12-15, decision 2).
            any_found = False
            for cause, key in (("not_confirmed", "unconfirmed"), ("impossible", "impossible")):
                for found, prefix in ((False, ""), (True, "existing_")):
                    ids = hold.failed_ids(failed, cause, found=found)
                    if ids:
                        name = f"{key}_{prefix}qos_requirement_ids"
                        answer["hold_failed"][name] = ids[:MAX_HOLD_IDS_SHOWN]
                        any_found = any_found or found
            if any_found:
                answer["hold_failed"]["existing_note"] = FOUND_FAILED_NOTE
    return answer


# ---------------------------------------------------------------------------
# check_readiness
# ---------------------------------------------------------------------------


def _config_unavailable(
    waited_s: int | None = None, cap_s: float | None = None, *, limited: bool = False
) -> dict[str, Any]:
    """The answer when the provider's own id could not be read in time: nothing was checked.
    ensure's says how long the call took and the go-ahead, saying nothing of confirming: nothing
    was found to confirm (M-57, M-66). It resolved no file, so it is counted toward no time
    limit, and with one given (`limited`) it says so (design/22)."""
    answer: dict[str, Any] = {"ready": False}
    if waited_s is not None:
        answer["data_ready"] = False
    answer.update(resolved_files=0, ready_files=0, bytes=0, bytes_local=0, unresolved=[])
    if waited_s is None:
        answer["advice"] = (
            "Not ready: provider configuration unavailable, so nothing could be checked. "
            "Call again."
        )
        return answer
    cap = _cap_shown(cap_s if cap_s is not None else MAX_WAIT_DEFAULT_S)
    sentences = [
        f"Not ready after {waited_s} s: provider configuration unavailable, so nothing could "
        "be placed or checked.",
        _time_took(waited_s),
        GO_AHEAD.format(cap=cap, confirm=""),
    ]
    if limited:
        sentences.append(NOT_COUNTED)
    answer["advice"] = " ".join(sentences)
    answer["waited_s"] = waited_s
    answer["held"] = {
        "files": 0,
        "rule": HOLD_EXPRESSION.format(provider_id="<local provider>"),
        "qos_requirement_ids": [],
    }
    return answer


def _busy_answer(
    files: list[FileInfo],
    waited_s: int,
    cap_s: float | None,
    *,
    limited: bool,
    by_cap: bool = False,
) -> dict[str, Any]:
    """The answer of an ensure call whose deadline_s (or, `by_cap`, the operator's cap on one
    call's wait, below it) ran out while it waited for another call on the same files
    (`_take_counts`): it checked and placed nothing, and its time is counted toward nothing.
    Nothing is said of the files' state, which it did not read."""
    cap = _cap_shown(cap_s if cap_s is not None else MAX_WAIT_DEFAULT_S)
    sentences = [
        f"Not ready after {waited_s} s: {BUSY_CAP.format(cap=cap) if by_cap else BUSY}",
        _time_took(waited_s),
        GO_AHEAD.format(cap=cap, confirm=""),
    ]
    if limited:
        sentences.append(BUSY_NOT_COUNTED)
    return {
        "ready": False,
        "resolved_files": len(files),
        "advice": " ".join(sentences),
        "waited_s": waited_s,
        "held": {
            "files": 0,
            "rule": HOLD_EXPRESSION.format(provider_id="<local provider>"),
            "qos_requirement_ids": [],
        },
    }


def _spent_waiting_answer(
    files: list[FileInfo], waited_s: int, cap_s: float | None, limit: _Limit
) -> dict[str, Any]:
    """The answer of an ensure call whose time limit was spent while it waited for another call
    on the same files (`_take_counts`): it checked and placed nothing; it says the limit is
    spent and to stop and report, never to call again to wait."""
    if limit.lock_waited:
        lead = [
            f"Not ready after {waited_s} s: {SPENT_WHILE_WAITING}, so it checked and placed "
            "nothing.",
            _time_took(waited_s),
        ]
    elif limit.waited:  # spent by its own resolving, beside the running call
        lead = [
            f"Not ready after {waited_s} s: your time limit was spent by the time this call "
            "had found its files, and another call for these files is still running, so it "
            "checked and placed nothing.",
            _time_took(waited_s),
        ]
    else:  # spent before this call began
        lead = [
            f"Not ready after {waited_s} s: another call for these files is still running, and "
            "this call checked and placed nothing.",
            DID_NOT_WAIT,
        ]
    sentences = [*lead, *_next_step(cap_s, REPORT_NOT_READY, limit)]
    return {
        "ready": False,
        "resolved_files": len(files),
        "advice": " ".join(sentences),
        "waited_s": waited_s,
        "time_limit": limit.as_field(),
        "held": {
            "files": 0,
            "rule": HOLD_EXPRESSION.format(provider_id="<local provider>"),
            "qos_requirement_ids": [],
        },
    }


async def check_readiness(
    extent: Sequence[Mapping[str, Any]], *, ensure_offered: bool = False
) -> dict[str, Any]:
    """Whether the declared data are ready at the local provider, or why not. Read-only.

    `ensure_offered`: ensure_readiness is offered beside this tool, so the answer may point to
    it (the MCP wrapper says, from the server's own tool list)."""
    items = _normalise_extent(extent)
    deadline = _monotonic() + CHECK_BUDGET_S
    try:
        local_id = await _local_id_within(deadline)
    except TimeoutError:
        return _config_unavailable()
    run = _Run(local_id, deadline)
    files, unresolved = await _resolve(run, items)
    await _assess(run, files)
    _note_resolved(files)
    return _answer(files, unresolved, ensure_offered=ensure_offered, read_as=run.read_as)


# ---------------------------------------------------------------------------
# ensure_readiness
# ---------------------------------------------------------------------------


async def _nudge(file: FileInfo) -> bool:
    """Hook: push a file whose rule reports fulfilled but whose replica is not local.

    Called on each poll for a file that has writes complete, is not local, and whose rule
    reports fulfilled. A no-op for now. If the live test shows QoS does not re-sync blocks
    written after the rule was added, this will schedule a replication with
    `create_transfer`. Returns whether it did something.
    """
    return False


def _hold_expression(local_id: str) -> str:
    return (HOLD_EXPRESSION_PLAIN if _hold_plain else HOLD_EXPRESSION).format(provider_id=local_id)


async def _place_one(run: _Run, file: FileInfo) -> tuple[str, str | None]:
    """Add the placement rule for a file; falls back to the plain expression on a 400.

    ("held", the new rule's id), remembered for the file; else (the cause, None), a cause of
    HOLD_CAUSES: "refused" (403, `forbidden`, `eacces`, `eperm`), "no_answer" (no answer in
    time, or the connection failed after sending: a rule may have been made), "rejected"
    (another error, or an answer without an id)."""
    global _hold_plain
    templates = [HOLD_EXPRESSION_PLAIN] if _hold_plain else [HOLD_EXPRESSION, HOLD_EXPRESSION_PLAIN]
    _note("writes", _where(file))
    for index, template in enumerate(templates):
        try:
            created = await run.within(
                add_qos_requirement(
                    file.file_id, template.format(provider_id=run.local_id), replicas_num=1
                )
            )
        except TimeoutError:
            return "no_answer", None
        except OnedataApiError as exc:
            status = exc.response.get("status_code") if exc.response else None
            if _is_forbidden(exc):
                return "refused", None
            if status == 400 and index + 1 < len(templates):
                continue  # Onedata rejected the expression form: try the plain one
            return ("no_answer" if exc.kind is not None else "rejected"), None
        rule_id = created.get("qosRequirementId") if isinstance(created, dict) else None
        if not isinstance(rule_id, str) or not rule_id:
            return "rejected", None
        _rules[file.file_id] = rule_id
        _note("rules", {**_where(file), "rule_id": rule_id, "how": "created"})
        if index == 1:
            _hold_plain = True  # the primary form was rejected, the plain one accepted
        return "held", rule_id
    return "rejected", None


# What a read-back of a remembered rule showed.
CONFIRMED, ABSENT, UNREADABLE = "confirmed", "absent", "unreadable"
IMPOSSIBLE = "impossible"  # it is there and holds this file, but the provider cannot meet it


def _same_file(named: Any, file_id: str) -> bool:
    """A record's `fileId` names this file: a file id is hex, so case does not matter."""
    return isinstance(named, str) and named.lower() == file_id.lower()


async def _rule_state(run: _Run, file: FileInfo, rule_id: str) -> str:
    """Whether the rule `rule_id` is there and holds `file`, read from `GET /qos_requirements/{id}`.

    CONFIRMED: a 200 JSON object that names that rule or that file (its id compared without
    regard to case), and names no other rule or file. IMPOSSIBLE: such an answer whose status
    is `impossible`: the rule exists and holds nothing, so it is never counted as a hold (the
    review of 2026-12-15, decision 1). ABSENT: the provider said it is not there (a 404, or a
    4xx with `enoent` or `notFound`), or the id cannot be one path segment (it names no rule).
    UNREADABLE: anything else (a timeout, a 5xx, a refusal, a redirect, another shape, an answer
    that names another file or rule): the rule may well be there, so it is not placed again."""
    try:
        # One encoded path segment; an id that cannot be one names no rule (ValueError).
        segment = id_segment(rule_id, "QoS requirement id")
    except ValueError:
        return ABSENT
    try:
        response = await run.call_in_time(
            request, get_oneprovider_config(), "GET", f"/qos_requirements/{segment}"
        )
    except TimeoutError:
        return UNREADABLE
    except OnedataApiError as exc:
        return ABSENT if exc.kind is None and _is_gone(exc) else UNREADABLE
    body = response.get("body") if isinstance(response, dict) else None
    if response.get("status_code") != 200 or not isinstance(body, dict):
        return UNREADABLE
    named_rule, named_file = body.get("qosRequirementId"), body.get("fileId")
    if named_rule not in (None, rule_id) or (
        named_file is not None and not _same_file(named_file, file.file_id)
    ):
        return UNREADABLE  # it names another rule or another file: not this file's hold
    if (named_rule, named_file) == (None, None):
        return UNREADABLE
    return IMPOSSIBLE if body.get("status") == "impossible" else CONFIRMED


async def _reconfirm_holds(run: _Run, files: list[FileInfo], hold: _Hold) -> None:
    """Read every rule counted as held once more, for the answer: `held` counts only the
    rules confirmed here. A rule that is gone is listed as failed ("gone"); one the provider
    reports impossible as "impossible", with its id; one unreadable or not read in time as not
    confirmed, with its id. A found rule's id stays apart from this call's own. Never
    raises."""
    rules = {f.file_id: rule for f in files if (rule := hold.holds(f.file_id)) is not None}
    held = [f for f in files if f.file_id in rules]
    results = await _bounded(
        CHECK_CONCURRENCY, held, lambda f: _rule_state(run, f, rules[f.file_id]), run.deadline
    )
    for f, state in zip(held, results, strict=True):
        found = f.file_id in hold.found
        if state == ABSENT:
            hold.fail(f, "gone")
        elif state == IMPOSSIBLE:
            hold.fail(f, "impossible", rules[f.file_id], found=found)
        elif state != CONFIRMED:
            hold.fail(f, "not_confirmed", rules[f.file_id], found=found)


# One lock per file while its hold is read back or placed (process-wide): two calls at once on
# one file must not both find no rule and both place one. Weak, so a file's lock goes with the
# last call that uses it.
_placing: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()


def _canonical_expression(expression: str) -> str:
    """A QoS expression with all whitespace removed and ONE level of parentheses stripped when
    they wrap the whole of it. 25.0 stores this tool's hold `providerId=X & anyStorage` as
    `(providerId=X&anyStorage)` (seen live, 2026-12-15), so the stored and the sent forms are
    compared in this form. `(a)&(b)` keeps its parentheses: they do not wrap the whole."""
    text = re.sub(r"\s+", "", expression)
    if len(text) < 2 or text[0] != "(" or text[-1] != ")":
        return text
    depth = 0
    for index, char in enumerate(text):
        depth += {"(": 1, ")": -1}.get(char, 0)
        if depth == 0 and index < len(text) - 1:
            return text  # the first parenthesis closes before the end: it wraps a part only
    return text[1:-1] if depth == 0 else text


def _is_this_tools_hold(record: Any, rule_id: str, file_id: str, expressions: set[str]) -> bool:
    """A requirement's record (`GET /qos_requirements/{id}`) is exactly a hold this tool places:
    it names this file itself (not a directory the file inherits it from; the file id compared
    without regard to case, as hex), one replica, and one of this tool's two expressions for
    this provider. `expressions` holds those in canonical form (`_canonical_expression`), and
    the stored expression must equal one of them exactly in that form: another operand, another
    provider or another order is not this tool's. Anything missing or different is not one."""
    if not isinstance(record, dict) or record.get("qosRequirementId") not in (None, rule_id):
        return False
    replicas = record.get("replicasNum")
    return (
        _same_file(record.get("fileId"), file_id)
        and type(replicas) is int
        and replicas == 1
        and isinstance(record.get("expression"), str)
        and _canonical_expression(record["expression"]) in expressions
    )


async def _existing_hold(run: _Run, file: FileInfo, until: float) -> tuple[str, bool] | None:
    """(the id of a QoS requirement already on `file` that is exactly a hold this tool places,
    whether the provider reports it impossible), or None: there is none, or it could not be told
    by `until` (M-45).

    Read before placing a hold on a file this process has no rule for. A server restarted
    between two calls has forgotten the holds it placed, so without this the next call would
    place a second one beside each, and list only the new one. The file's QoS summary (`GET
    /data/{id}/qos/summary`) lists its requirements, inherited ones too; each is read
    (`GET /qos_requirements/{id}`, at most MAX_RULES_READ) until one is this tool's hold
    (`_is_this_tools_hold`, either expression form: `_hold_plain` is forgotten on a restart
    too). Only full evidence counts: an unreadable summary or record, another expression, file
    or replica count, or the reads running past `until`, all give None, and a hold is placed as
    before, since a second hold is safer than a file left unheld. 25.0 stores the expression
    normalised, so the expressions are compared in canonical form (`_canonical_expression`).

    A matching requirement whose record says `impossible` holds nothing (decision 1): one that
    is not impossible is preferred, and the summary's impossible entries are read last, so they
    neither block a usable one nor use up the reads. Only when every match is impossible is
    that one returned, marked so, for the caller to report and not count as held."""
    forms = (HOLD_EXPRESSION, HOLD_EXPRESSION_PLAIN)
    expressions = {_canonical_expression(form.format(provider_id=run.local_id)) for form in forms}
    config = get_oneprovider_config()
    try:
        segment = id_segment(file.file_id, "file id")
        response = await run.within(
            run.call(request, config, "GET", f"/data/{segment}/qos/summary"), until
        )
    except (TimeoutError, OnedataError, ValueError):
        return None
    body = response.get("body") if isinstance(response, dict) else None
    listed = body.get("requirements") if isinstance(body, dict) else None
    if response.get("status_code") != 200 or not isinstance(listed, dict):
        return None
    ordered = sorted(
        (r for r in listed if isinstance(r, str)), key=lambda r: (listed[r] == "impossible", r)
    )
    impossible: str | None = None
    for rule_id in ordered[:MAX_RULES_READ]:
        try:
            rule_segment = id_segment(rule_id, "QoS requirement id")
            answer = await run.within(
                run.call(request, config, "GET", f"/qos_requirements/{rule_segment}"), until
            )
        except TimeoutError:
            break
        except (OnedataError, ValueError):
            continue  # this one cannot be read: no evidence either way; look at the others
        record = answer.get("body") if isinstance(answer, dict) else None
        if answer.get("status_code") == 200 and _is_this_tools_hold(
            record, rule_id, file.file_id, expressions
        ):
            if record.get("status") != "impossible":
                return rule_id, False
            impossible = impossible or rule_id
    return (impossible, True) if impossible is not None else None


async def _hold_one(run: _Run, file: FileInfo, hold: _Hold, look_until: float) -> None:
    """Hold one file, under its lock (waiting for it is cut off by the budget): a remembered
    rule is read back and kept when confirmed, placed again only when the provider said it is
    gone, and neither when its read-back was unreadable (it may be there: no duplicate) or
    impossible (reported, never counted as held). A file this process has no rule for, or whose
    remembered rule is gone, is first looked at for a hold exactly like this tool's, by
    `look_until` (`_existing_hold`): one found is counted as held, apart, and none is placed;
    one found impossible is reported, apart, and none is placed."""
    lock = _placing.setdefault(file.file_id, asyncio.Lock())
    try:
        await run.within(lock.acquire())
    except TimeoutError:
        hold.fail(file, "out_of_time")
        return
    try:
        remembered = _rules.get(file.file_id)
        if remembered is not None:
            state = await _rule_state(run, file, remembered)
            how = {CONFIRMED: "confirmed", UNREADABLE: "unconfirmed", IMPOSSIBLE: "impossible"}.get(
                state
            )
            if how is not None:
                entry = {**_where(file), "rule_id": remembered}
                _note("rules", {**entry, "how": how})
            if state == CONFIRMED:
                hold.held[file.file_id] = remembered
                return
            if state == UNREADABLE:
                hold.fail(file, "not_confirmed", remembered)
                return
            if state == IMPOSSIBLE:
                hold.fail(file, "impossible", remembered)
                return
            if _rules.get(file.file_id) == remembered:
                del _rules[file.file_id]  # the provider says it is gone: forget it
        if run.out_of_time():
            hold.fail(file, "out_of_time")
            return
        # Reached with no remembered rule, or one the provider said is gone (decision 5).
        if (found := await _existing_hold(run, file, look_until)) is not None:
            # Not this process's rule: kept out of `_rules` (the next call looks again), and
            # listed apart from this call's own holds.
            found_id, impossible = found
            _note("rules", {**_where(file), "rule_id": found_id, "how": "found"})
            if impossible:
                hold.fail(file, "impossible", found_id, found=True)
            else:
                hold.found[file.file_id] = found_id
            return
        if run.out_of_time():
            hold.fail(file, "out_of_time")
            return
        outcome, rule_id = await _place_one(run, file)
        if outcome == "held" and rule_id is not None:
            hold.held[file.file_id] = rule_id
        else:
            hold.fail(file, outcome)
    finally:
        lock.release()


async def _place(run: _Run, files: list[FileInfo]) -> _Hold:
    """Hold every file: a placement rule that is known to exist, kept in this call's result.

    The first file settles which expression form Onedata takes; the others follow it,
    PLACE_CONCURRENCY at a time. A file not reached in time is "out_of_time". The look-ups for
    a hold already there (`_existing_hold`, M-45) use at most half of the time left when
    placing begins; the rest is kept for placing, so a file whose look-up is not done by then is
    held as before.
    """
    hold = _Hold("")
    now = _monotonic()
    look_until = now + max(0.0, run.deadline - now) / 2
    if files:
        first, rest = files[0], files[1:]
        if run.out_of_time():
            hold.fail(first, "out_of_time")
        else:
            await _hold_one(run, first, hold, look_until)
        results = await _bounded(
            PLACE_CONCURRENCY, rest, lambda f: _hold_one(run, f, hold, look_until), run.deadline
        )
        for f, result in zip(rest, results, strict=True):
            if result is _SKIPPED:
                hold.fail(f, "out_of_time")
    hold.expression = _hold_expression(run.local_id)
    return hold


async def _poll_round(run: _Run, pending: list[FileInfo]) -> None:
    """Re-read each not-yet-ready file; confirm a candidate with its distribution."""

    async def one(f: FileInfo) -> None:
        try:
            attributes = await run.call_in_time(
                get_file_attributes, f.file_id, attributes=POLL_ATTRIBUTES
            )
            flag = attributes.get("isFullyReplicatedLocally")
            if isinstance(flag, bool):
                f.flag = flag
            size = attributes.get("size")
            if isinstance(size, int) and not isinstance(size, bool) and size >= 0:
                f.size = max(f.size, size)
                f.size_known = True
            if f.flag is False:
                rule = _rules.get(f.file_id)
                if rule is None:
                    return
                if (await run.call_in_time(get_qos_requirement, rule)).get("status") != "fulfilled":
                    return
                body = await run.call_in_time(get_file_distribution, f.file_id)
                dist = parse_distribution(body, f.known_size)
                if dist.known and writes_complete(dist, run.local_id, f.origin):
                    await _nudge(f)
                return
            dist = parse_distribution(
                await run.call_in_time(get_file_distribution, f.file_id), f.known_size
            )
        except (OnedataApiError, TimeoutError):
            return  # a failed look is not a verdict; the next poll looks again
        if dist.known and is_ready(dist, run.local_id, f.origin, f.flag):
            f.dist = dist
            f.state = "ready"
            f.size = f.cover_size = f.local_bytes = dist.size
            f.size_known = True

    await _bounded(CHECK_CONCURRENCY, pending, one, run.deadline)


def ensure_timing(deadline_s: float, cap: float | None = None) -> tuple[float, float]:
    """(budget, grace) of one ensure call: every phase (the provider's id, resolving, placing,
    waiting) ends within `budget`, the caller's effective budget `min(deadline_s, cap)`; the
    final read-back of files and holds then takes at most `grace`, ENSURE_GRACE_S scaled down
    with the cap when the operator lowers it (150 s and 20 s by default: 170 s in all). `cap`
    is `max_wait_s()` unless the caller read it already (it is read once per call)."""
    if cap is None:
        cap = max_wait_s()
    return min(float(deadline_s), cap), ENSURE_GRACE_S * cap / MAX_WAIT_DEFAULT_S


def _check_seconds(name: str, value: Any) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= MAX_DEADLINE_S:
        raise ValueError(f"{name} must be an integer from 1 to {MAX_DEADLINE_S}")


async def _spent_pass(run: _Run, files: list[FileInfo], grace: float) -> _Hold:
    """A call made once its task's time limit is spent (design/22): no wait and no new hold.
    It reads the files and their holds once, within the grace (as a call confirms what it
    found), so that its answer says how things stand now: the holds this server placed, and,
    for a file it holds no rule for, a hold exactly like its own already there (M-45, read and
    listed apart, never placed). A file with neither is reported not held ("limit_spent").
    Never raises."""
    run.deadline = _monotonic() + grace
    await _assess(run, files, raise_errors=False)
    hold = _Hold(_hold_expression(run.local_id))

    async def one(f: FileInfo) -> None:
        rule = _rules.get(f.file_id)
        if rule is not None:
            hold.held[f.file_id] = rule
            return
        # a hold exactly like this tool's, which this process does not remember (a restart, a
        # create whose answer was lost): read, never placed (M-45)
        found = await _existing_hold(run, f, run.deadline)
        if found is None:
            hold.fail(f, "limit_spent")
        elif found[1]:
            hold.fail(f, "impossible", found[0], found=True)
        else:
            hold.found[f.file_id] = found[0]

    results = await _bounded(PLACE_CONCURRENCY, files, one, run.deadline)
    for f, result in zip(files, results, strict=True):
        if result is _SKIPPED:
            hold.fail(f, "limit_spent")
    await _reconfirm_holds(run, files, hold)
    return hold


async def ensure_readiness(
    extent: Sequence[Mapping[str, Any]], deadline_s: int, time_limit_s: int | None = None
) -> dict[str, Any]:
    """Make the declared data ready at the local provider and hold them there.

    On one clock: the provider's id, resolve, place, poll, all within the caller's effective
    budget (`ensure_timing`: `min(deadline_s, max_wait_s())`, never above 150 s); then the
    final pass (re-confirm the files and the holds, classify the rest) within the grace (20 s
    at the default cap). The answer's `waited_s` is the call's time, measured at return.

    `time_limit_s` (design/22): the task's limit on its whole wait. The call is counted with
    every other call for the same files (`_clock_for`); it waits at most what is left of the
    limit, besides `deadline_s` and the cap; once the limit is spent, it does not wait and
    places no hold (`_spent_pass`), and its answer says so. Every call that resolves a file is
    counted, with or without the limit.
    """
    _check_seconds("deadline_s", deadline_s)
    if time_limit_s is not None:
        _check_seconds("time_limit_s", time_limit_s)
    items = _normalise_extent(extent)
    start = _monotonic()
    cap = max_wait_s()  # read once: what one call waits at most, which the advice says (M-57)
    budget, grace = ensure_timing(deadline_s, cap)
    by_cap = cap < deadline_s  # the operator's cap, not deadline_s, bounds this call's wait
    key = _extent_key(extent)
    if time_limit_s is not None:  # the provider's id and the listing too, within the limit
        budget = min(budget, float(time_limit_s))
    work_end = start + budget  # no new work after this, only the final look
    hard_end = work_end + grace
    # A repeat call resolves within what its count has left, or within the grace once that is
    # spent (`_extent_hint`); only resolving is capped so: the time it then has comes from the
    # count it takes, which may be another (the verification of the review).
    resolve_end = work_end
    hinted = _hinted_clock(key, start) if time_limit_s is not None else None
    if hinted is not None and time_limit_s is not None:
        left_before = time_limit_s - hinted.time_with(start, (start, start))
        resolve_end = min(work_end, start + max(0.0, left_before) + grace)

    def elapsed() -> int:
        return int(round(_monotonic() - start))

    try:
        local_id = await _local_id_within(resolve_end)
    except TimeoutError:  # the budget ran out reading the provider's id
        return _config_unavailable(elapsed(), cap, limited=time_limit_s is not None)
    run = _Run(local_id, resolve_end)
    files, unresolved = await _resolve(run, items)
    run.deadline = work_end  # a hint caps resolving only, never placing or waiting
    _note_resolved(files)  # kept even if the call fails later
    ids = {f.file_id for f in files}
    held_before = any(f.file_id in _rules for f in files)
    # A call that resolved no file has nothing to wait for, and is counted toward nothing. One
    # that did takes its count, waiting within its budget for any call running on the same files.
    taken = await _take_counts(ids, start, work_end, limit_s=time_limit_s) if ids else _Taken()
    if taken.spent is not None:
        return _spent_waiting_answer(files, elapsed(), cap, taken.spent)
    if taken.busy:
        return _busy_answer(files, elapsed(), cap, limited=time_limit_s is not None, by_cap=by_cap)
    clock = taken.clock
    if clock is not None:
        _remember_extent(key, clock)
    capped = clock is not None and clock is hinted and resolve_end < work_end
    answer: dict[str, Any] | None = None
    try:
        limit: _Limit | None = None
        if clock is not None and time_limit_s is not None:
            # The count cannot change while this call holds it: its time is read once.
            now = _monotonic()
            left = time_limit_s - clock.time_with(now)  # this call's own time included
            # Spent before this call began: it did not wait. Spent while it waited for another
            # call: it did not wait either, and says when. Spent by its own resolving, beside
            # other calls or not: it took that time, and says so (the review, BLOCKING 1).
            already = time_limit_s - clock.time_before(start) < SPENT_BELOW_S
            if already or left <= 0:
                in_wait = not already and taken.waited_s >= LOCK_POLL_S
                # resolving and the look share one grace when the hint capped resolving
                end = resolve_end if capped else _monotonic() + grace
                hold = await _spent_pass(run, files, max(0.0, min(grace, end - _monotonic())))
                _note_resolved(files)
                limit = _limit_of(
                    clock,
                    time_limit_s,
                    start,
                    _monotonic(),
                    waited=not (already or in_wait),
                    lock_waited=in_wait,
                )
                answer = _answer(
                    files,
                    unresolved,
                    hold=hold,
                    waited_s=elapsed(),
                    cap_s=cap,
                    local_id=run.local_id,
                    read_as=run.read_as,
                    limit=limit,
                )
                return answer
            work_end = min(work_end, now + left)  # no call waits past the limit
            hard_end = work_end + grace
            run.deadline = work_end
        hold = await _place(run, files)

        # Wait: poll every file not yet confirmed ready, until the budget is used up.
        pending = list(files)
        while pending:
            await _poll_round(run, pending)
            pending = [f for f in pending if f.state != "ready"]
            now = _monotonic()
            if not pending or now >= work_end:
                break
            await _sleep(min(POLL_INTERVAL_S, work_end - now))

        # A file confirmed ready during the wait is not ready for good: read every one of them
        # again in one final pass, and judge what failed it (and what was never confirmed) anew.
        # Every rule counted as held is read again too. This pass never raises: a read that
        # fails leaves its file unchecked, or its hold not confirmed.
        run.deadline = work_end + grace / 2
        await _reconfirm(run, [f for f in files if f.state == "ready"])
        await _reconfirm_holds(run, files, hold)
        run.deadline = hard_end - grace / 20
        await _assess(run, [f for f in files if f.state is None], raise_errors=False)
        _note_resolved(files)
        if clock is not None and time_limit_s is not None:
            limit = _limit_of(
                clock,
                time_limit_s,
                start,
                _monotonic(),
                earlier_uncounted=taken.created and (held_before or bool(hold.found)),
            )
        answer = _answer(
            files,
            unresolved,
            hold=hold,
            waited_s=elapsed(),
            cap_s=cap,
            local_id=run.local_id,
            read_as=run.read_as,
            limit=limit,
            not_counted=taken.full and time_limit_s is not None,
        )
        return answer
    finally:
        if clock is not None:  # its interval recorded and its lock released, cancelled or not
            ready = answer is not None and answer.get("ready") is True
            _clock_done(clock, start, _monotonic(), ready_ids=ids if ready else None)
