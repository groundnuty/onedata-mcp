"""What the server remembers of one client session between two calls (design/42): how long
ensure_readiness has waited for a set of files (M-71), and which files create_file wrote (M-86).

A session is told by its own object, never by an id that a client sends: the MCP session a call came
in on. There is one per connection over stdio, SSE and streamable HTTP; what is remembered goes with
it, and nothing is shared between two. A server started without sessions (stateless HTTP) makes a
new one for every request, so nothing is ever remembered there. A call made outside an MCP request
has no session and no memory, unless its host gives it one (`SESSION_MEMORY`)."""

from __future__ import annotations

from collections.abc import Hashable
from contextvars import ContextVar
from typing import Any
from weakref import WeakKeyDictionary

from fastmcp import Context

# How long a thing is remembered after it was last put. The longest pause between two waits for the
# same data was 157 s in 1,042 stored pairs (a small model on a slow server); ten minutes is almost
# four times that. A session can outlive its conversation (one stdio server serves a client's next
# ones too), and what an earlier one did is not to be told, or replaced, as this one's.
KEPT_S = 600.0
MAX_KEPT = 1000  # things remembered in one session; past it the oldest goes


class SessionMemory:
    """Values by key, each for KEPT_S after it was last put. `at` is the caller's monotonic time."""

    def __init__(self) -> None:
        self._kept: dict[Hashable, tuple[float, Any]] = {}

    def get(self, key: Hashable, at: float) -> Any | None:
        put_at, value = self._kept.get(key, (at, None))
        return value if at - put_at <= KEPT_S else None

    def put(self, key: Hashable, value: Any, at: float) -> None:
        self._kept.pop(key, None)  # put again, it is the newest
        self._kept = {k: v for k, v in self._kept.items() if at - v[0] <= KEPT_S}
        self._kept[key] = (at, value)
        if len(self._kept) > MAX_KEPT:
            del self._kept[next(iter(self._kept))]

    def forget(self, key: Hashable) -> None:
        self._kept.pop(key, None)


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
    if request is None:
        return None
    return _of_session.setdefault(request.session, SessionMemory())
