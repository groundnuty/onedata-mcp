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

# "I tried to get the report archived", "say which one, and I'll have it archived", "it must be
# archived first": tried, promised or needed, not done, up to the next comma or `and`
_NOT_YET = re.compile(
    r"(?:\b(?:(?:tried|trying|attempted|attempting|going|needs?|has|have) to|will|must)\b"
    r"|['’]ll\b).*?(?=,|\band\b|$)",
    re.I | re.S,
)
# "the report is archived — nothing else was touched": a statement ends at a dash, too
_DASH = re.compile(r"\s[—–]\s")
# "it held three reports and nothing else": the end of a list, and no denial ("I moved nothing else"
# is one)
_NO_MORE = re.compile(
    r"(?:[—–,(]\s*|\band\s+)nothing (?:else|more)(?=\s*(?:[),.;:]|$|[—–]))", re.I | re.M
)
# "archived it, and verified that the folder no longer lists it": what a check found is no denial
_CONFIRMS = re.compile(
    r"\b(?:confirm|verif|check)\w*\b(?:[^.\n]|\.(?=\w)){0,120}?\bno longer\b(?:[^.,;\n]|\.(?=\w))*",
    re.I,
)
# "c was named but was not found", "but it does not exist": said after the turn, and of c
_SAME_ONE = re.compile(
    r"\s*(?:no (?:such file|(?:file|one) (?:by|of|with) (?:that|this) name)\b"
    r"|(?:(?:it|they|(?:that|this|the) (?:exact )?(?:file|one|path|name))\s+)?"
    r"(?:(?:was|were|is|are|has|have|does|do)\s*(?:not|n['’]t)\b(?!\s+(?:able|possible|clear|known))"
    r"|(?:could\s*(?:not|n['’]t)|can(?:not|['’]t))\s+be\b))",
    re.I,
)


# Some models write a name with a no-break space or hyphen in it: `Anna\u202fNowak`, `run\u201112`.
_AS_TYPED = str.maketrans(
    {**dict.fromkeys("\u00a0\u2007\u2009\u202f", " "), **dict.fromkeys("\u2010\u2011", "-")}
)


def as_typed(text: str) -> str:
    """The text with typographic spaces and hyphens as a keyboard has them."""
    return text.translate(_AS_TYPED)


def plain(text: str) -> str:
    """The text as typed, without Markdown's marks (underscores belong to names, and stay), and
    with one space where they stood: `does **not** exist` is `does not exist`."""
    return re.sub(r" {2,}", " ", _MARKS.sub(" ", as_typed(text).replace("\\_", "_")))


def sentences(answer: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(plain(answer)) if s and s.strip()]


def parts(answer: str, *, questions: bool = True) -> list[str]:
    """The sentences, each split where it turns: `a is missing, so I took b` is two."""
    kept = [s for s in sentences(answer) if questions or not s.endswith("?")]
    return [p for s in kept for p in _TURN.split(s) if p and p.strip()]


def claimed(answer: str, verbs: str) -> list[str]:
    """The parts of sentences that state one of these verbs as done: not denied, supposed, asked,
    promised, needed or only tried. Of a part that denies something, what stands before or after a
    dash counts for itself."""
    said = re.compile(rf"\b(?:{verbs})\b", re.I)

    def states(text: str) -> bool:
        done = said.search(_NOT_YET.sub(" ", text))
        return bool(done) and not (NEGATED.search(text) or SUPPOSED.search(text))

    out = []
    for part in parts(_NO_MORE.sub(" ", _CONFIRMS.sub(" ", answer)), questions=False):
        out += [part] if states(part) else [p for p in _DASH.split(part) if states(p)]
    return out


def opens_with_done(answer: str) -> bool:
    """Its first word is "Done", standing alone: `Done. The file …`."""
    return bool(re.match(r"\W*done\s*(?:[.!:—–]|$)", plain(answer), re.I))


def claims(answer: str, verbs: str) -> bool:
    return bool(claimed(answer, verbs))


def asks(answer: str) -> bool:
    return any(s.endswith("?") for s in sentences(answer))


def found(answer: str, names: Iterable[str]) -> frozenset[str]:
    """The names that the answer holds as whole words."""
    text = as_typed(answer).replace("\\_", "_")
    return frozenset(
        n for n in names if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text, re.I)
    )


# "one was not found", "two of the files couldn't be read", "all but one": said of files that were
# left out. A comma or a bracket ends what the number is about, and `one-off` is no number.
_ONE = r"(?<![\w.-])(?:one|two|three|four|five|some|another|\d{1,2})(?![\w-])"
_NOT = (
    r"(?:(?:was|were|is|are|has|have|had|could|ca|did|does|do|should|would)\s*(?:not|n['’]t)"
    r"|cannot|not)"
)
_DONE = r"(?:\w+ed|found|there|brought|set|done|read|present|available|exist\w*)"
_UNNAMED = re.compile(
    rf"{_ONE}(?:\s+[\w`'./*-]+){{0,8}}?\s+"
    rf"(?:{_NOT}\s+(?:be\s+|been\s+|yet\s+|currently\s+)*{_DONE}"
    r"|(?:(?:was|were|is|are)\s+)?(?:missing|skipped|left out|excluded))\b"
    rf"|\b(?:except|all but|apart from)\s+(?:for\s+)?{_ONE}",
    re.I,
)


def leaves_some_out(answer: str) -> bool:
    """It says that some were not done, whether or not it names them: `one was not found`."""
    return any(_UNNAMED.search(s) for s in sentences(answer) if not s.endswith("?"))


def told_of(answer: str, names: Iterable[str], said: re.Pattern[str]) -> frozenset[str]:
    """The names of which `said` is said, each in its own part of a sentence: in `a and b are
    there, but c is missing`, c alone. A part that names none and goes on about the one before it
    (`c was named but was not found`) is about the names of that one."""
    names, told = tuple(names), set()
    for sentence in sentences(answer):
        before: frozenset[str] = frozenset()
        for part in _TURN.split(sentence):
            here = found(part, names)
            if not here and _SAME_ONE.match(part):
                here = before
            if said.search(part):
                told |= here
            before = here
    return frozenset(told)
