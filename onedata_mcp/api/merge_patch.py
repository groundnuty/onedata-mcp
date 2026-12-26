"""JSON metadata set key by key: JSON Merge Patch (RFC 7396) and what the answer says of it (M-183,
design/61).

Onedata's own `PUT …/metadata/json` replaces everything a file has. A caller that had not read it
first took away what others had set, without a word."""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

# What one answer shows, since a model reads it again in every round: longer metadata is left out
# of it, and longer values and lists of keys are cut.
SHOWN_CHARS = 1000
VALUE_CHARS = 200
KEYS_SHOWN_MAX = 20


def merged(old: Any, patch: Any) -> Any:
    """`patch` merged into `old` as RFC 7396 (section 2) has it: a key given is set, objects are
    merged into objects, `null` removes, and what is not named stays."""
    if not isinstance(patch, dict):
        return patch
    result = dict(old) if isinstance(old, dict) else {}
    for key, value in patch.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = merged(result.get(key), value)
    return result


def _text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _names(keys: Iterable[str]) -> str:
    """The keys on one line, printable, the first `KEYS_SHOWN_MAX` of them."""
    listed = ["".join(c for c in key if c.isprintable())[:VALUE_CHARS] for key in keys]
    more = len(listed) - KEYS_SHOWN_MAX
    return ", ".join(listed[:KEYS_SHOWN_MAX]) + (f", and {more} more" if more > 0 else "")


def _were(keys: list[str], what: str) -> list[str]:
    return [f"{_names(keys)} {'was' if len(keys) == 1 else 'were'} {what}."] if keys else []


def _changed(key: str, before: Any, after: Any) -> str:
    old, new = _text(before), _text(after)
    if max(len(old), len(new)) > VALUE_CHARS:
        return f"{_names([key])} was changed."
    return f"{_names([key])} was changed from {old} to {new}."


def answer(old: dict[str, Any], patch: dict[str, Any], now: dict[str, Any]) -> dict[str, Any]:
    """The answer to a write that left the file with `now`: its metadata, and a note of what became
    of each key, with the call that leaves only the given ones where others stayed. That call is
    named because two models read that the others stayed, and took "replace it with exactly …" as
    done."""
    removed = [key for key in patch if key in old and key not in now]
    absent = [key for key in patch if key not in old and key not in now]
    changed = [key for key in patch if key in old and key in now and old[key] != now[key]]
    was_set = [key for key in patch if key in now and key not in changed]
    said = _were(was_set, "set") + [_changed(key, old[key], now[key]) for key in changed]
    said += _were(removed, "removed") + _were(absent, "not there")
    others = [key for key in old if key not in patch]
    if stay := [key for key in others if key in now]:
        said.append(f"The file's other JSON metadata stays: {_names(stay)}.")
        if patch and not removed and not absent:
            said.append(f"To leave only {_names(patch)}, make the same call with replace=true.")
    elif others:
        said.append(f"The file's other JSON metadata was removed: {_names(others)}.")
    if not said:
        said.append("Nothing was changed.")
    size = len(_text(now))
    if size <= SHOWN_CHARS:
        return {"json": now, "note": " ".join(said)}
    keys = "1 key" if len(now) == 1 else f"{len(now)} keys"
    said.append(f"The file's JSON metadata now has {keys} and {size} characters; it is left out.")
    return {"note": " ".join(said)}
