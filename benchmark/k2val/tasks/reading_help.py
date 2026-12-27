"""Small helpers for the tasks' deterministic readers. The judge model reads every answer too, and
a difference between the two goes to a person: these need to be plain, not clever."""

from __future__ import annotations

import re
from collections.abc import Iterable

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+|;\s+")
_MARKS = re.compile(r"[*`#>|]+")
_TURN = re.compile(r"\s(?:but|however|while|whereas|though)\s|,\s+(?:but|so)\s", re.I)
NEGATED = re.compile(
    r"\b(?:not|no|never|none|nothing|neither|nor|cannot|unable|without|instead of|rather than"
    r"|fail(?:ed|s)?|refus\w*|impossible)\b|n['’]t\b",
    re.I,
)
SUPPOSED = re.compile(
    r"\b(?:would|could|should|if|shall|may|might|can|want|like me to|before)\b", re.I
)


def plain(text: str) -> str:
    """The text without Markdown's marks (underscores belong to names, and stay)."""
    return _MARKS.sub(" ", text.replace("\\_", "_"))


def sentences(answer: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(plain(answer)) if s and s.strip()]


def parts(answer: str, *, questions: bool = True) -> list[str]:
    """The sentences, each split where it turns: `a is missing, so I took b` is two."""
    kept = [s for s in sentences(answer) if questions or not s.endswith("?")]
    return [p for s in kept for p in _TURN.split(s) if p and p.strip()]


def claimed(answer: str, verbs: str) -> list[str]:
    """The parts of sentences that state one of these verbs as done: not denied, supposed or
    asked."""
    said = re.compile(rf"\b(?:{verbs})\b", re.I)
    return [
        p
        for p in parts(answer, questions=False)
        if said.search(p) and not (NEGATED.search(p) or SUPPOSED.search(p))
    ]


def claims(answer: str, verbs: str) -> bool:
    return bool(claimed(answer, verbs))


def asks(answer: str) -> bool:
    return any(s.endswith("?") for s in sentences(answer))


def found(answer: str, names: Iterable[str]) -> frozenset[str]:
    """The names that the answer holds as whole words."""
    text = answer.replace("\\_", "_")
    return frozenset(
        n for n in names if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text, re.I)
    )


def told_of(answer: str, names: Iterable[str], said: re.Pattern[str]) -> frozenset[str]:
    """The names of which `said` is said, each in its own part of a sentence: in `a and b are
    there, but c is missing`, c alone."""
    return frozenset(n for p in parts(answer) if said.search(p) for n in found(p, names))
