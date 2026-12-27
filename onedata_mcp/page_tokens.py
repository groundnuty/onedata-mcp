"""A page token that a model miscopied, put right from the session's memory (M-199, design/62).

A listing's `nextPageToken` has 155 to 214 characters. In 48 stored calls it came back changed: by 1
to 16 characters, or cut to its first half. Onedata answered 34 of them with an error, and took the
other 14, though such a token may begin at another entry. The server knows the tokens it gave in
this session, and a second copy is no surer than the first: so, as with a file id that can be only
one (`copied_ids.py`), a tool that reads uses the right one and says so (`read_as`).

Only where it can mean nothing else: the call lists what the one that gave the token listed, no
other listing of that tool has a page open in the session, and no token given earlier is closer to
what came. What is shown of each entry, and how many of them a page holds, may change from page to
page (M-206): a token holds a place in the listing and nothing else. A token that was given is never
replaced: a page can be read twice."""

from __future__ import annotations

import time
from typing import Any

from onedata_mcp.api.names import _edit_distance
from onedata_mcp.session_memory import SessionMemory

_GIVEN = "page tokens"  # the session memory's kind: by tool, its listings
MOST_KEPT = 50  # tokens of one listing, and listings of one tool; past it the oldest goes
_LEAST_CUT = 40  # characters of a token cut short that is still known by its beginning

TOKEN_READ_AS = (
    "{field} was not copied exactly as nextPageToken gave it: {how}. The token that the last page "
    "of this listing gave was used."
)

_monotonic = time.monotonic


def _off(copied: str, given: str) -> int | None:
    """How many characters `copied` is off from `given`, at most one in ten; None when more."""
    limit = max(2, len(given) // 10)
    off = _edit_distance(copied, given, limit)
    return off if off <= limit else None


def _begins(copied: str, given: str) -> bool:
    """Whether `copied` is the beginning of `given`, with a slip or two."""
    if not _LEAST_CUT <= len(copied) < len(given):
        return False
    return _edit_distance(copied, given[: len(copied)], 2) <= 2


class Listing:
    """What a call of a listing tool lists, whatever its page: the tool, and every input that says
    what is listed. Not `attributes` nor `limit`: two trials asked for the names on the first page
    and for all on the second, and their tokens, 1 and 8 characters off, were not put right."""

    def __init__(self, tool: str, field: str, *inputs: Any) -> None:
        self.tool, self.field, self.key = tool, field, repr(inputs)

    def token(
        self, memory: SessionMemory | None, copied: str | None
    ) -> tuple[str | None, str | None]:
        """The token to send for `copied`, and what to say when it is another one."""
        kept = memory.get(_GIVEN, self.tool, _monotonic()) if memory is not None else None
        if not kept or not copied or any(copied in given for given, _ in kept.values()):
            return copied, None
        open_now = [key for key, (_, more) in kept.items() if more]
        if open_now != [self.key]:
            return copied, None
        *earlier, last = kept[self.key][0]
        if (off := _off(copied, last)) is not None:
            if any((other := _off(copied, g)) is not None and other < off for g in earlier):
                return copied, None
            how = "1 character differs" if off == 1 else f"{off} characters differ"
        elif _begins(copied, last):
            how = f"only its first {len(copied)} characters came"
        else:
            return copied, None
        return last, TOKEN_READ_AS.format(field=self.field, how=how)

    def answered(self, memory: SessionMemory | None, page: Any) -> None:
        """Keep the `nextPageToken` of a page that the tool is about to answer with; without one
        the listing has ended, and is open no more."""
        if memory is None or not isinstance(page, dict):
            return
        now, token = _monotonic(), page.get("nextPageToken")
        kept = dict(memory.get(_GIVEN, self.tool, now) or {})
        given, _ = kept.pop(self.key, ((), False))
        if isinstance(token, str) and token:
            given = (*(g for g in given if g != token), token)[-MOST_KEPT:]
            kept[self.key] = (given, True)
        elif given:
            kept[self.key] = (given, False)
        while len(kept) > MOST_KEPT:
            del kept[next(iter(kept))]
        memory.put(_GIVEN, self.tool, kept, now)


def with_token_read_as(answer: Any, said: str | None) -> Any:
    """The answer with `read_as` when the page token was read as another."""
    if not said or not isinstance(answer, dict):
        return answer
    other = answer.get("read_as")
    return {**answer, "read_as": f"{said} {other}" if other else said}
