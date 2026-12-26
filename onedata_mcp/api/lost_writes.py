"""A write whose answer is lost: the tool looks, once, whether it was made (design/60).

A write that times out, whose connection breaks after it was sent, or that a gateway answers with a
5xx may have been made. The tool reads what is there and says one of three things: it was made (the
normal answer, with a note), it was not made and the same call can be made once more, or it cannot
be told, with the call that finds out.

Where the same write does no harm if it is made twice, the server makes it once more itself when the
look finds it not made (`send`): told to call again, Gemma 4 E4B reported a change that was not
there, whatever the words. Never a placement rule or a replication: the first request may still
arrive, Onedata takes both a second time, and two stay. Each tool asks for it by its `send`.

A write that never left is none of these: it is sent once more for every tool
(`utils.read_twice_if_unanswered`). If it does not leave then either, nothing was changed, and the
tool-call middleware says so (`tool_call.ToolCalls`). The API functions look only when asked
(`look=True`, as the MCP tools do), so the readiness tools and the fixtures get the error as it was.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx

from onedata_mcp import tool_call
from onedata_mcp.utils import OnedataApiError, bound_message

# A look, its pause included. A write just made, or cut short, may not show at once (COPY_SETTLE_S).
LOOK_S = 8.0
SETTLE_S = 2.0
# How long a write may take to answer, where a lost answer is looked for: a write that is slow is
# then mostly answered, and one still at work when the look finds nothing is rarer. The connection
# has 5 s, as every request.
WRITE_TIMEOUT = httpx.Timeout(5.0, read=15.0)
# Clients give a call 60 s and more (M-40): no look goes on after this, and no write is made once
# more so late that its answer could come after it.
CALL_S = 50.0
REPEAT_WITHIN_S = 30.0

NOT_MADE: Any = object()  # what `read` gives when the change is not there
UNKNOWN: Any = object()  # and when that cannot be told

_INPUT_SHOWN = 300  # characters of one input in a call that is shown

Step = Callable[[], Awaitable[Any]]


@dataclass(frozen=True)
class Write:
    """What is said of a write whose answer was lost. Two sentences are made of it: "No file was
    created: the provider did not answer, and when the server looked, nothing was at '/s/f'." and
    "It is not known whether the file was created: …", which `then` follows."""

    nothing: str  # "No file was created"
    seen: str  # "nothing was at '/s/f'"
    what: str  # "the file was created"
    then: str  # the call that finds out, and what it shows


@dataclass(frozen=True)
class Repeated:
    """What the service answered to the same write, made once more."""

    answer: Any


def patience(look: bool) -> dict[str, Any]:
    """The time a write is given to answer, as `request` takes it."""
    return {"timeout": WRITE_TIMEOUT} if look else {}


def answer_lost(error: OnedataApiError) -> bool:
    """The write went out, and what came back does not say whether it was made: no answer, or a
    5xx, which a gateway gives too when the service has done its work."""
    status = (error.response or {}).get("status_code")
    return error.sent and (error.kind is not None or (isinstance(status, int) and status >= 500))


async def settle(lost: OnedataApiError, write: Write, read: Step, send: Step | None = None) -> Any:
    """What `read` finds of the change, when it was made: the caller says so (`made`) and goes on.
    `Repeated`, when it was not and `send`, the same write, was answered now. Else the error that
    says what is known of it."""
    found, twice = await _look(read), False
    if found is NOT_MADE and send is not None and tool_call.spent() <= REPEAT_WITHIN_S:
        try:
            answer = await send()
        except OnedataApiError as second:
            # the first may have arrived meanwhile: the second is then refused for what it made
            found, twice = await _look(read), True
            if answer_lost(second):
                lost = second
            elif found is NOT_MADE and second.sent:
                raise
        else:
            tool_call.say(
                f"{_sentence(why(lost))}, {tool_call.LOOKED} {write.seen}. So the server sent the "
                "same request once more, and it was made."
            )
            return Repeated(answer)
    if found is NOT_MADE:
        then = "Stop, and tell the user that the provider does not answer."
        raise told(
            lost,
            f"{write.nothing}: {why(lost)}, {'twice, ' if twice else ''}{tool_call.LOOKED} "
            f"{write.seen}. {then if twice else tool_call.next_step()}",
        ) from lost
    if found is UNKNOWN:
        raise told(
            lost,
            f"It is not known whether {write.what}: {why(lost)}, and the server could not look. "
            f"{write.then}",
        ) from lost
    return found


async def _look(read: Step) -> Any:
    """What `read` finds; UNKNOWN when it fails or takes too long. `read` sends reads only."""

    async def settled() -> Any:
        await asyncio.sleep(SETTLE_S)
        return await read()

    try:
        return await asyncio.wait_for(settled(), min(LOOK_S, CALL_S - tool_call.spent()))
    except Exception:  # noqa: BLE001 - not found out: the lost answer is what is told
        return UNKNOWN


def _sentence(text: str) -> str:
    return text[0].upper() + text[1:]


def why(error: OnedataApiError) -> str:
    if error.kind is not None:
        return "the provider did not answer"
    return f"the provider failed (status {(error.response or {}).get('status_code')})"


def made(lost: OnedataApiError, seen: str) -> None:
    """The change is there: `seen` goes into the note of the tool's normal answer."""
    tool_call.say(f"{_sentence(why(lost))}, so the server looked: {seen}")


def told(lost: OnedataApiError, text: str) -> OnedataApiError:
    """The error to raise in place of a lost answer's: `text`, then the message it had."""
    tool_call.note_lost()
    return OnedataApiError(
        bound_message(f"{text} [{lost}]"),
        response=lost.response,
        kind=lost.kind,
        service=lost.service,
    )


def quoted(value: str) -> str:
    """An input as a call shows it, cut short when it is long."""
    return json.dumps(bound_message(value, _INPUT_SHOWN), ensure_ascii=False)
