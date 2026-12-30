"""One tool call: when it began, whether it may have changed anything, and which of its requests got
no answer (M-141, design/44).

A read that times out is made once more: small models told of a time-out stopped, or answered
without the read. `utils.request` asks here whether it may (`may_repeat`), and `ToolCalls`, the
middleware that starts the record, ends the error of a call that changed nothing by saying so, and
what to do then (design/60). A request made outside a tool call has no record: it is made once, and
nothing is said.

A write is sent once more here only when it never left. When its answer was lost, the tool looks
whether it was made (`api/lost_writes.py`), and what it found goes into the answer from here
(`say`)."""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
import time
from collections.abc import Iterator
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware

from onedata_mcp.session_memory import session_memory
from onedata_mcp.tool_maturity import is_offered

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

# The sentence above ended such an error until design/60, and stored records hold it. It set no
# limit: Bielik made one call 38 times running (M-172). The same call failing again in the session
# is told to stop.
NOTHING = "Nothing was changed. "
ONCE_MORE = (
    "Make the same call once more. If it fails again, stop and tell the user that the provider "
    "does not answer."
)
FAILED_BEFORE = (
    "This call has failed before: do not make it again. Tell the user that the provider does not "
    "answer."
)
# What a write that was looked for and not found is told with (`api/lost_writes.py`).
LOOKED = "and when the server looked,"
_FAILED = "failed without an answer"  # the session memory's kind


@dataclass
class ToolCall:
    started: float
    server: Any = None
    failed_before: bool = False  # the same call of this session, its last time, for want of answer
    writes: int = 0  # requests sent that may have written
    lost: bool = False  # one of them got no answer that says whether it did
    unanswered: list[str] = field(default_factory=list)  # the errors of requests with no answer
    said: list[str] = field(default_factory=list)  # for the answer's note (`say`)


_CURRENT: ContextVar[ToolCall | None] = ContextVar("onedata_mcp_tool_call", default=None)
_OWN_REPEATS: ContextVar[bool] = ContextVar("onedata_mcp_own_repeats", default=False)


def only_reads(method: str, path: str) -> bool:
    return method == "GET" or (method == "POST" and _READS_BY_POST.fullmatch(path) is not None)


def note_request(method: str, path: str) -> None:
    """To be called before each request is sent: one that may write is counted, for good unless it
    never left (`note_never_sent`)."""
    call = _CURRENT.get()
    if call is not None and not only_reads(method, path):
        call.writes += 1


def note_never_sent(method: str, path: str) -> None:
    """The request just noted never left."""
    call = _CURRENT.get()
    if call is not None and not only_reads(method, path):
        call.writes -= 1


def may_repeat(method: str, path: str, *, sent: bool = True) -> bool:
    """Whether a request that has just got no answer may be made once more: one that only reads, or
    any that was never `sent`."""
    call = _CURRENT.get()
    return (
        call is not None
        and (only_reads(method, path) or not sent)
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


def spent() -> float:
    """For how long the call now made has run; 0 outside a tool call."""
    call = _CURRENT.get()
    return _monotonic() - call.started if call is not None else 0.0


def next_step() -> str:
    """What to do after a call that changed nothing for want of an answer: the same call once more,
    or, where that has failed too, no more."""
    call = _CURRENT.get()
    return FAILED_BEFORE if call is not None and call.failed_before else ONCE_MORE


def note_lost() -> None:
    """A write of this call got no answer, and it was not found to have been made."""
    if (call := _CURRENT.get()) is not None:
        call.lost = True


def say(note: str) -> None:
    """Put `note` into the answer of the tool now called, first in its `note`."""
    if (call := _CURRENT.get()) is not None:
        call.said.append(note)


@contextlib.contextmanager
def unsaid() -> Iterator[None]:
    """For writes that serve the server's own ends, its trash: what is found out after a lost answer
    stays out of the tool's answer. An error is raised as ever."""
    call = _CURRENT.get()
    kept = len(call.said) if call is not None else 0
    try:
        yield
    finally:
        if call is not None:
            del call.said[kept:]


async def offers(tool: str) -> bool:
    """Whether the client now calling is offered `tool`; not known, so false, outside a call."""
    call = _CURRENT.get()
    return call is not None and call.server is not None and await is_offered(call.server, tool)


def changed_nothing(error: str) -> bool:
    """Whether a tool's error says that nothing was changed though a request got no answer: none
    that may write was sent, or what it was to make was looked for and is not there."""
    ends = (NOTHING_CHANGED, NOTHING + ONCE_MORE, NOTHING + FAILED_BEFORE)
    return error.endswith(ends) or LOOKED in error


def _noted(result: Any, notes: list[str]) -> Any:
    """A tool's result with the notes first in its `note`; after a text, as a text of their own."""
    said = " ".join(notes)
    body = result.structured_content
    if body is None or (result.meta or {}).get("fastmcp", {}).get("wrap_result"):
        content = [*result.content, *type(result)(content=said).content]
        structured = None if body is None else {**body, "note": said}
        return type(result)(content=content, structured_content=structured, meta=result.meta)
    own = body.get("note")
    noted = {**body, "note": f"{said} {own}" if own else said}
    return type(result)(structured_content=noted, meta=result.meta)


def _as_key(message: Any) -> tuple[str, bytes]:
    """The call as the session remembers it: by a hash, never a file's content."""
    arguments = json.dumps(message.arguments or {}, sort_keys=True, default=str)
    return message.name, hashlib.sha256(arguments.encode("utf-8", "replace")).digest()


class ToolCalls(Middleware):
    """Keeps a `ToolCall` for each call of a tool. When the call ends with the error of a request
    that got no answer, and nothing that may write was sent, the error says that nothing changed,
    and what to do. The session remembers the calls that failed so."""

    async def on_call_tool(self, context: Any, call_next: Any) -> Any:
        ctx = context.fastmcp_context
        call = ToolCall(started=_monotonic(), server=ctx.fastmcp if ctx is not None else None)
        memory, key = session_memory(ctx), _as_key(context.message)
        if memory is not None:
            memory.begin(call.started)
            call.failed_before = memory.get(_FAILED, key, call.started) is True
        token, failed = _CURRENT.set(call), False
        try:
            result = await call_next(context)
            return _noted(result, call.said) if call.said else result
        except Exception as exc:
            text = str(exc)
            unanswered = any(error in text for error in call.unanswered)
            failed = call.lost or unanswered
            if call.writes or not unanswered:
                raise
            end = "" if text.endswith((".", "!", "?")) else "."
            raise ToolError(f"{text}{end} {NOTHING}{next_step()}") from exc
        finally:
            if memory is not None and failed is not call.failed_before:
                memory.put(_FAILED, key, failed, call.started)
            _CURRENT.reset(token)
