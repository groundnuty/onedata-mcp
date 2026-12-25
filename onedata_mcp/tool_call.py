"""One tool call: when it began, whether it may have changed anything, and which of its requests got
no answer (M-141, design/44).

A read that times out is made once more: small models told of a time-out stopped, or answered
without the read. `utils.request` asks here whether it may (`may_repeat`), and `ToolCalls`, the
middleware that starts the record, ends the error of a call that changed nothing by saying so. A
request made outside a tool call has no record: it is made once, and nothing is said."""

from __future__ import annotations

import contextlib
import re
import time
from collections.abc import Iterator
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware

# The POSTs that only look something up. Any other method but GET, and any other POST, may write.
# Not here: a harvester index's query, whose own method and path the caller gives.
_READS_BY_POST = re.compile(
    r"/lookup-file-id/[^/]+|/spaces/[^/]+/evaluate_qos_expression|/spaces/marketplace/list"
)

# A read is repeated only when it failed within this time of the call's start. A try takes 5 s to
# time out, at most 10 (5 to connect, 5 for the answer), so every repeat is over within 20 s of the
# call's start, at most 25, and no call takes longer by more than that. MCP clients give a call from
# 60 s (an SDK's default) to about 180 s (M-40).
REPEAT_WITHIN_S = 15.0

NOTHING_CHANGED = "Nothing was changed; the same call can be made again."

_monotonic = time.monotonic


@dataclass
class ToolCall:
    started: float
    may_have_written: bool = False
    unanswered: list[str] = field(default_factory=list)  # the errors of requests with no answer


_CURRENT: ContextVar[ToolCall | None] = ContextVar("onedata_mcp_tool_call", default=None)
_OWN_REPEATS: ContextVar[bool] = ContextVar("onedata_mcp_own_repeats", default=False)


def only_reads(method: str, path: str) -> bool:
    return method == "GET" or (method == "POST" and _READS_BY_POST.fullmatch(path) is not None)


def note_request(method: str, path: str) -> None:
    """To be called before each request is sent: one that may write is remembered for good."""
    call = _CURRENT.get()
    if call is not None and not only_reads(method, path):
        call.may_have_written = True


def may_repeat(method: str, path: str) -> bool:
    """Whether a request that has just got no answer may be made once more."""
    call = _CURRENT.get()
    return (
        call is not None
        and only_reads(method, path)
        and not _OWN_REPEATS.get()
        and _monotonic() - call.started <= REPEAT_WITHIN_S
    )


def note_unanswered(error: str) -> None:
    if (call := _CURRENT.get()) is not None:
        call.unanswered.append(error)


@contextlib.contextmanager
def own_repeats() -> Iterator[None]:
    """For a caller that makes its failed reads once more itself: no read here is made twice."""
    token = _OWN_REPEATS.set(True)
    try:
        yield
    finally:
        _OWN_REPEATS.reset(token)


class ToolCalls(Middleware):
    """Keeps a `ToolCall` for each call of a tool. When the call ends with the error of a request
    that got no answer, and nothing that may write was sent, the error says that nothing changed."""

    async def on_call_tool(self, context: Any, call_next: Any) -> Any:
        call = ToolCall(started=_monotonic())
        token = _CURRENT.set(call)
        try:
            return await call_next(context)
        except Exception as exc:
            text = str(exc)
            if call.may_have_written or not any(error in text for error in call.unanswered):
                raise
            end = "" if text.endswith((".", "!", "?")) else "."
            raise ToolError(f"{text}{end} {NOTHING_CHANGED}") from exc
        finally:
            _CURRENT.reset(token)
