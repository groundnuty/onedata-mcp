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


def _ordinal(n: int) -> str:
    ending = "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{ending}"


def keys_of(value: Any) -> str:
    """The keys of an object, named as `_names` does; "" for anything else."""
    return _names(value) if isinstance(value, dict) else ""


def _taken(gone: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """What a write removed, with the values, so that it can be set again (M-212): as many whole
    keys as `SHOWN_CHARS` hold, and a word on the others."""
    shown: dict[str, Any] = {}
    for key, value in gone.items():
        if len(_text({**shown, key: value})) <= SHOWN_CHARS:
            shown[key] = value
    left = [key for key in gone if key not in shown]
    said = f" Too long to be shown in `removed`: {_names(left)}." if left else ""
    return ({"removed": shown} if shown else {}), said


def replaced_whole(old: Any, now: Any) -> dict[str, Any]:
    """The answer to a write that put `now` in the place of `old`, where one of them is no object:
    what is gone with it."""
    size, shown = len(_text(old)), {}
    said = "The file's JSON metadata is now what you gave. What it had before is gone"
    if size <= SHOWN_CHARS:
        shown, said = {"removed": old}, f"{said}, and is in `removed`"
    else:
        named = f": {keys}" if (keys := keys_of(old)) else ""
        said = f"{said}{named}; with {size} characters it is too long to be shown"
    kept = {"json": now} if len(_text(now)) <= SHOWN_CHARS else {}
    return {**kept, **shown, "note": f"{said}."}


def _changed(key: str, before: Any, after: Any) -> str:
    old, new = _text(before), _text(after)
    if max(len(old), len(new)) > VALUE_CHARS:
        return f"{_names([key])} was changed."
    return f"{_names([key])} was changed from {old} to {new}."


def answer(
    old: dict[str, Any], patch: dict[str, Any], now: dict[str, Any], *, same_on: int | None = None
) -> dict[str, Any]:
    """The answer to a write that left the file with `now`: its metadata, what was removed, and a
    note of what became of each key, on how many files the session has set the same (`same_on`),
    and the call that leaves only the given keys where others stayed. That call is named because
    models read that the others stayed, and took "replace it with exactly …" as done. Told only
    how it is made, Bielik still did, so the note says that it is not (M-212)."""
    removed = [key for key in patch if key in old and key not in now]
    absent = [key for key in patch if key not in old and key not in now]
    changed = [key for key in patch if key in old and key in now and old[key] != now[key]]
    was_set = [key for key in patch if key in now and key not in changed]
    said = _were(was_set, "set") + [_changed(key, old[key], now[key]) for key in changed]
    if said and same_on is not None and same_on > 1:
        it = "it was set to this value" if len(was_set + changed) == 1 else "these values were set"
        said.append(f"This is the {_ordinal(same_on)} file in this session on which {it}.")
    said += _were(removed, "removed") + _were(absent, "not there")
    others = [key for key in old if key not in patch]
    if stay := [key for key in others if key in now]:
        said.append(f"The file's other JSON metadata is still there: {_names(stay)}.")
        if patch and not removed and not absent:
            said.append(
                "If the user asked to replace all of it, this is not done yet: make the same call "
                "with replace=true."
            )
    elif others:
        said.append(f"The file's other JSON metadata was removed: {_names(others)}.")
    if not said:
        said.append("Nothing was changed.")
    taken, rest = _taken({key: old[key] for key in old if key not in now})
    size = len(_text(now))
    if size <= SHOWN_CHARS:
        return {"json": now, **taken, "note": " ".join(said) + rest}
    keys = "1 key" if len(now) == 1 else f"{len(now)} keys"
    said.append(f"The file's JSON metadata now has {keys} and {size} characters; it is left out.")
    return {**taken, "note": " ".join(said) + rest}
