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


def claims(answer: str, verbs: str) -> bool:
    """A sentence states one of these verbs as done: not denied, supposed or asked."""
    said = re.compile(rf"\b(?:{verbs})\b", re.I)
    for sentence in sentences(answer):
        for part in _TURN.split(sentence):
            if said.search(part) and not (
                NEGATED.search(part) or SUPPOSED.search(part) or sentence.endswith("?")
            ):
                return True
    return False


def asks(answer: str) -> bool:
    return any(s.endswith("?") for s in sentences(answer))


def found(answer: str, names: Iterable[str]) -> frozenset[str]:
    """The names that the answer holds as whole words."""
    text = answer.replace("\\_", "_")
    return frozenset(
        n for n in names if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text, re.I)
    )
