"""What the server remembers of one client session between two calls (design/42): when
ensure_readiness was at work and for which files (M-71), which files create_file made (M-130), and
which contents download_file gave (M-86), by their size and hash alone.

A session is told by its own object, never by an id that a client sends: the MCP session a call came
in on. There is one per connection over stdio, SSE and streamable HTTP; what is remembered goes with
it, and nothing is shared between two. A server started without sessions (stateless HTTP) makes a
new one for every request, which no client ever opened: a call there has no memory, as one made
outside an MCP request has none, unless its host gives it one (`SESSION_MEMORY`)."""

from __future__ import annotations

from collections.abc import Hashable
from contextvars import ContextVar
from typing import Any
from weakref import WeakKeyDictionary

from fastmcp import Context

# How long a thing is remembered after it was put. The longest wait before a second write to one's
# own file was 265 s in the stored trials. A session can outlive its conversation, and one
# connection can serve several (agents side by side, a proxy), so nothing is remembered for long,
# and nothing that is done from memory may cost another caller of the session its data.
KEPT_S = 600.0
MAX_KEPT = 1000  # things of one kind remembered in one session; past it the oldest goes


class SessionMemory:
    """Values by kind and key, each for KEPT_S after it was put. Many things of one kind never push
    out another kind's. `at` is the caller's monotonic time."""

    def __init__(self) -> None:
        self._kept: dict[str, dict[Hashable, tuple[float, Any]]] = {}
        self._began: float | None = None
        self._full = False  # something was dropped to make room

    def begin(self, at: float) -> None:
        """A tool is called in the session, for the first time or again (`tool_call.ToolCalls`)."""
        if self._began is None:
            self._began = at

    def whole(self, at: float) -> bool:
        """Whether nothing of the session can have been forgotten: what is not remembered then was
        not done in it."""
        return self._began is not None and at - self._began <= KEPT_S and not self._full

    def get(self, kind: str, key: Hashable, at: float) -> Any | None:
        put_at, value = self._kept.get(kind, {}).get(key, (at, None))
        return value if at - put_at <= KEPT_S else None

    def put(self, kind: str, key: Hashable, value: Any, at: float) -> None:
        kept = self._kept.get(kind, {})
        kept = {k: v for k, v in kept.items() if k != key and at - v[0] <= KEPT_S}
        kept[key] = (at, value)
        if len(kept) > MAX_KEPT:
            del kept[next(iter(kept))]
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
    return _of_session.setdefault(request.session, SessionMemory())
