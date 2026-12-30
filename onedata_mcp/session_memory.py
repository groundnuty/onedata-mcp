"""What the server remembers of one client session between two calls (design/42): when
ensure_readiness was at work and for which files (M-71), which files create_file made (M-130), and
which contents download_file gave (M-86), by their size and hash alone.

A session is told by its own object, never by an id that a client sends: the MCP session a call came
in on. There is one per connection over stdio, SSE and streamable HTTP; what is remembered goes with
it, and nothing is shared between two. A server started without sessions (stateless HTTP) makes a
new one for every request, which no client ever opened: a call there has no memory, as one made
outside an MCP request has none, unless its host gives it one (`SESSION_MEMORY`).

How long and how many are settings (`ONEDATA_MCP_MEMORY`, `ONEDATA_MCP_MEMORY_ITEMS`,
design/70). What only informs follows them. One rule holds whatever is set: no value shortens a
guard or lengthens a permit. A `Guard` kind, what a refusal rests on, is kept at least as long and
as many as by default. A `Permit` kind, the answer to a question of the server's own, which lets the
call through, is kept for a minute (`PERMIT_S`) at most; a `Step` that a refusal asked for, done,
for ten. Neither is kept longer or in greater number than that, both less where less is set, and
`off` keeps them as by default, since a question that cannot be answered locks the user out."""

from __future__ import annotations

import math
import os
import re
from collections.abc import Hashable, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any
from weakref import WeakKeyDictionary

from fastmcp import Context

# How long a thing is remembered after it was put, by default. The longest wait before a second
# write to one's own file was 265 s in the stored trials. A session can outlive its conversation,
# and one connection can serve several (agents side by side, a proxy), so by default nothing is
# remembered for long, and nothing that is done from memory may cost another caller of the session
# its data.
KEPT_S = 600.0
MAX_KEPT = 1000  # things of one kind remembered in one session by default; past it the oldest goes
MEMORY_ENV, ITEMS_ENV = "ONEDATA_MCP_MEMORY", "ONEDATA_MCP_MEMORY_ITEMS"
SESSION, OFF = "session", "off"
MOST_ITEMS = 100_000  # a kind's things are gone through whenever one is put: 100,000 take some ms


class Guard(str):
    """A kind of memory that a refusal rests on."""


# What answers a question of the server's own, so that the same call goes through, is kept so long.
# A model repeats a call within seconds (9 in 10 within 9 s, `trash.HOLD_S`), and a leave kept
# longer reached another conversation of the connection: in a scripted long run the same call was
# let through unasked 173 s after the question. A user who answers later is asked once more.
PERMIT_S = 60.0


class Permit(str):
    """A kind of memory that answers a question of the server's: it lets a refused call through."""

    at_most = PERMIT_S


class Step(Permit):
    """A step that a refusal asked for, done: a rule added. It counts from the last one, for as long
    as anything is kept by default: an agent may wait for the new copies before it goes on."""

    at_most = KEPT_S


@dataclass(frozen=True)
class Settings:
    seconds: float | None = None  # of what is only told from memory; None: KEPT_S
    items: int | None = None  # None: MAX_KEPT


def settings(environ: Mapping[str, str] | None = None) -> Settings:
    """The settings; ValueError with what a value may be."""
    env = os.environ if environ is None else environ
    seconds, items = None, None
    if text := env.get(MEMORY_ENV, "").strip().lower():
        found = re.fullmatch(r"([1-9][0-9]{0,5})([mh])", text)
        if found:
            seconds = int(found[1]) * {"m": 60.0, "h": 3600.0}[found[2]]
        elif text in (SESSION, OFF):
            seconds = math.inf if text == SESSION else 0.0
        else:
            raise ValueError(
                f"{MEMORY_ENV} must be minutes or hours, such as 10m or 4h, or {SESSION}, or "
                f"{OFF}; it is {env[MEMORY_ENV]!r}."
            )
    if text := env.get(ITEMS_ENV, "").strip():
        if not re.fullmatch(r"[1-9][0-9]{0,5}", text) or int(text) > MOST_ITEMS:
            raise ValueError(
                f"{ITEMS_ENV} must be a number from 1 to {MOST_ITEMS}; it is {env[ITEMS_ENV]!r}."
            )
        items = int(text)
    return Settings(seconds, items)


class SessionMemory:
    """Values by kind and key, each for a time after it was put (above). Many things of one kind
    never push out another kind's. `at` is the caller's monotonic time."""

    def __init__(self, given: Settings | None = None) -> None:
        self.settings = given or settings()
        self._kept: dict[str, dict[Hashable, tuple[float, Any]]] = {}
        self._began: float | None = None
        self._full = False  # something was dropped to make room

    def _seconds(self, kind: str) -> float:
        told = KEPT_S if self.settings.seconds is None else self.settings.seconds
        if isinstance(kind, Permit):
            return min(told or kind.at_most, kind.at_most)  # `off`: it is still answered
        return max(told, KEPT_S) if isinstance(kind, Guard) else told

    def _items(self, kind: str) -> int:
        given = self.settings.items or MAX_KEPT
        if isinstance(kind, Permit):
            return MAX_KEPT  # a question's answer is not crowded out by a lower setting
        return max(given, MAX_KEPT) if isinstance(kind, Guard) else given

    def begin(self, at: float) -> None:
        """A tool is called in the session, for the first time or again (`tool_call.ToolCalls`)."""
        if self._began is None:
            self._began = at

    def whole(self, at: float, *, told: bool = False) -> bool:
        """Whether nothing of the session can have been forgotten: what is not remembered then was
        not done in it. Asked for a guard or, with `told`, for what is only said."""
        seconds = self._seconds("" if told else Guard())
        if self._began is None or self._full or not seconds:
            return False
        return at - self._began <= seconds

    def get(self, kind: str, key: Hashable, at: float, *, within: float = math.inf) -> Any | None:
        """What was put there, if that was not longer ago than the kind is kept, nor than
        `within`."""
        put_at, value = self._kept.get(kind, {}).get(key, (at, None))
        return value if at - put_at <= min(self._seconds(kind), within) else None

    def live(self, kind: str, at: float) -> list[Hashable]:
        """The keys of a kind that are still remembered."""
        seconds = self._seconds(kind)
        return [k for k, (put_at, _) in self._kept.get(kind, {}).items() if at - put_at <= seconds]

    def put(self, kind: str, key: Hashable, value: Any, at: float) -> None:
        seconds, items = self._seconds(kind), self._items(kind)
        if not seconds:
            return
        kept = self._kept.get(kind, {})
        kept = {k: v for k, v in kept.items() if k != key and at - v[0] <= seconds}
        kept[key] = (at, value)
        if len(kept) > items:
            del kept[next(iter(kept))]
            # What `whole` speaks of: not the permits, and not what was set to be fewer than by
            # default, of which no guard is made.
            if items >= MAX_KEPT and not isinstance(kind, Permit):
                self._full = True
        self._kept[kind] = kept


# The memory of the session a host calls for, where it calls the tools with no MCP session: the
# validation panel's in-process host gives each trial its own (`benchmark/k2val/recording.py`).
SESSION_MEMORY: ContextVar[SessionMemory | None] = ContextVar(
    "onedata_mcp_session_memory", default=None
)
_of_session: WeakKeyDictionary[Any, SessionMemory] = WeakKeyDictionary()


def session_memory(ctx: Context | None) -> SessionMemory | None:
    """The memory of the client session calling now, or None when there is none to tell."""
    if (given := SESSION_MEMORY.get()) is not None:
        return given
    request = ctx.request_context if ctx is not None else None
    # `client_params` are what the client opened the session with (`initialize`)
    if request is None or request.session.client_params is None:
        return None
    if (memory := _of_session.get(request.session)) is None:
        memory = _of_session[request.session] = SessionMemory()
    return memory
