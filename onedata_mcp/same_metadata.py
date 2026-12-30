"""On how many files a session set the same JSON metadata (M-208, design/66).

Small models miscount the files that they have given metadata. The server saw every call: it counts,
and says the number in the answer.

`ONEDATA_MCP_COUNT_MARKED=off` turns it off: the number is of the whole session, so in a long job
over one connection it may be taken for the count of the task at hand (design/70).

A file counts once, by its id, for as long as every key given still has the value that this session
gave it. The same keys with another value are another job, and are counted apart. A number is said
only when nothing can have been forgotten: a wrong one would be worse than none."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Mapping
from typing import Any

from onedata_mcp.session_memory import SessionMemory

_SET = "metadata set"  # the session memory's kind, with one key
MOST_KEPT = 10_000  # files, or the memory's items if more; past it nothing more is counted

COUNT_ENV = "ONEDATA_MCP_COUNT_MARKED"  # on (unset) or off

_monotonic = time.monotonic


def count_marked(environ: Mapping[str, str] | None = None) -> bool:
    """Whether the files marked alike are counted; ValueError with what a value may be."""
    env = os.environ if environ is None else environ
    text = env.get(COUNT_ENV, "").strip().lower()
    if text not in ("", "on", "off"):
        raise ValueError(f"{COUNT_ENV} must be on or off; it is {env[COUNT_ENV]!r}.")
    return text != "off"


def counted(
    memory: SessionMemory | None, file_id: str, patch: dict[str, Any], *, replace: bool = False
) -> int | None:
    """Remember that `patch` was set on the file, and answer on how many different files this
    session has set the same; None when that is not known, or the count is turned off."""
    if memory is None or not count_marked():
        return None
    now = _monotonic()
    kept = memory.get(_SET, "json", now)
    if kept is None:  # the first in the session, or forgotten
        kept = {} if memory.whole(now, told=True) else "unknown"
    if kept != "unknown":
        has = {} if replace else dict(kept.get(file_id, {}))
        for key, value in patch.items():
            has.pop(key, None)
            if value is not None:
                has[key] = json.dumps(value, sort_keys=True)
        kept = {**kept, file_id: has}
        if len(kept) > max(MOST_KEPT, memory.settings.items or 0):
            kept = "unknown"
    memory.put(_SET, "json", kept, now)
    if kept == "unknown":
        return None
    asked = {k: json.dumps(v, sort_keys=True) for k, v in patch.items() if v is not None}
    if not asked:
        return None
    return sum(asked.items() <= has.items() for has in kept.values())
