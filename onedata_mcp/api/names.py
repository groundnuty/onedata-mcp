"""A name not found, compared with the names that exist: the readiness tools' near hint (M-67) and
the path lookups' (M-125). Text only: a name is ever named, never taken."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable

_DIGIT_RUNS = re.compile(r"\d+")
_LETTER_RUNS = re.compile(r"[^\W\d_]+")
NEAR_CHECK_EVERY = 64  # candidates compared between two checks of the deadline


def _edit_distance(a: str, b: str, limit: int) -> int:
    """Levenshtein distance of `a` and `b`, or `limit + 1` when it exceeds `limit`. Banded: only
    the cells within `limit` of the diagonal are counted (O(limit x length))."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    big = limit + 1
    previous = {j: j for j in range(min(len(b), limit) + 1)}
    for i in range(1, len(a) + 1):
        lo, hi = max(0, i - limit), min(len(b), i + limit)
        current: dict[int, int] = {}
        for j in range(lo, hi + 1):
            if j == 0:
                current[j] = i
                continue
            cost = 0 if a[i - 1] == b[j - 1] else 1
            current[j] = min(
                previous.get(j, big) + 1,
                current.get(j - 1, big) + 1,
                previous.get(j - 1, big) + cost,
            )
        if min(current.values()) > limit:
            return big
        previous = current
    return min(previous.get(len(b), big), big)


def _bag_distance(a: Counter[str], b: Counter[str]) -> int:
    """A lower bound of the edit distance of two names from their letters alone: cheap, so most
    candidates are dropped before the distance itself is counted."""
    return max(sum((a - b).values()), sum((b - a).values()))


def nearest_name(
    missing: str, candidates: Iterable[str], out_of_time: Callable[[], bool] | None = None
) -> str | None:
    """The one entry of `candidates` close to `missing`, a name not found, or None. Close: at
    most 2 edits, and at most one per 8 characters of the longer name (so short names, which a
    letter tells apart, get none). Never an entry whose runs of digits differ from the name's in
    any way: another day's or another run's file is no slip of the name. Not when two entries
    are as close: nothing is guessed. `out_of_time` (the call's deadline), checked every
    NEAR_CHECK_EVERY candidates: once true, None (a hint is never worth the time)."""
    digits = _DIGIT_RUNS.findall(missing)
    letters = Counter(missing)
    best: str | None = None
    best_distance = 3
    tied = False
    for i, candidate in enumerate(candidates):
        if out_of_time is not None and i % NEAR_CHECK_EVERY == 0 and out_of_time():
            return None
        if candidate == missing or abs(len(candidate) - len(missing)) > 2:
            continue
        allowed = min(2, max(len(missing), len(candidate)) // 8)
        if allowed == 0 or _DIGIT_RUNS.findall(candidate) != digits:
            continue
        if _bag_distance(letters, Counter(candidate)) > allowed:
            continue
        distance = _edit_distance(missing, candidate, allowed)
        if distance > allowed:
            continue
        if distance < best_distance:
            best, best_distance, tied = candidate, distance, False
        elif distance == best_distance:
            tied = True
    return None if tied else best


def miscopied_name(missing: str, candidates: Iterable[str]) -> str | None:
    """`nearest_name`, held to slips inside a long run of letters: everything else in the two
    names is the same, and a run that differs has at least 8 letters for one edit, 12 for two.
    Every recorded slip of a path was made in a run of 12 random letters. A shorter part is what
    tells names apart (`run-a` and `run-b`, `station_north` and `station_south`), and a model
    follows whatever name it is shown (design/40)."""
    near = nearest_name(missing, candidates)
    if near is None or _LETTER_RUNS.sub("a", near) != _LETTER_RUNS.sub("a", missing):
        return None
    for ours, theirs in zip(_LETTER_RUNS.findall(missing), _LETTER_RUNS.findall(near), strict=True):
        length = max(len(ours), len(theirs))
        if _edit_distance(ours, theirs, 2) > (length >= 8) + (length >= 12):
            return None
    return near
