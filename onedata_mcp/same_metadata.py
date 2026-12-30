"""On how many files a session set the same JSON metadata (M-208, design/66).

Small models miscount the files that they have given metadata. The server saw every call: it counts,
and says the number in the answer.

A file counts once, by its id, for as long as every key given still has the value that this session
gave it. The same keys with another value are another job, and are counted apart. A number is said
only when nothing can have been forgotten: a wrong one would be worse than none."""

from __future__ import annotations

import json
import time
from typing import Any

from onedata_mcp.session_memory import SessionMemory

_SET = "metadata set"  # the session memory's kind, with one key
MOST_KEPT = 10_000  # files, or the memory's items if more; past it nothing more is counted

_monotonic = time.monotonic


def counted(
    memory: SessionMemory | None, file_id: str, patch: dict[str, Any], *, replace: bool = False
) -> int | None:
    """Remember that `patch` was set on the file, and answer on how many different files this
    session has set the same; None when that is not known."""
    if memory is None:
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
