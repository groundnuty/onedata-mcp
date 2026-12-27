"""Metadata that a model gave as JSON and that is not JSON (M-209, design/66).

Onedata answers it with a bare `badValueJSON`, once for every file: LFM3 sent `key=value` 68 times
in two trials, and no answer said what the right form is. The mistake is named
before any request. Where the text can mean one object only, it is read as that, and the answer says
so (`read_as`); where two readings are left, both are shown and nothing is written."""

from __future__ import annotations

import json
import re
from typing import Any

_PAIR = re.compile(r"\s*([A-Za-z_][\w.-]*)\s*(?:=|:(?=\s))\s*(.*?)\s*", re.DOTALL)
_BETWEEN = re.compile(r"\s*[,\n]\s*")
# a value that may be meant otherwise than as the text it is
_NOT_PLAIN = re.compile(r"[\"'`{}\[\]\\<>=]|:(?=\s)|^$|^-?(?i:nan|inf|infinity)$")
_ANOTHER = re.compile(r"[\s,;][\w.-]+\s*[=:]")  # where a second pair may begin in a value
_NUMBER = re.compile(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?")
_WORDS = {"true": True, "false": False, "yes": True, "no": False, "null": None, "none": None}
SHOWN_CHARS = 120
# JSON's `null`, and how a model writes the same in other languages (M-212)
NULLS = frozenset({"null", "none", "undefined", "nil"})

READ_AS = "metadata was not JSON: it was read as {read}."
NOT_AN_OBJECT = "Nothing was changed: metadata must be a JSON object, and {given} is not one."


def _text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def shown(text: str) -> str:
    return text if len(text) <= SHOWN_CHARS else text[:SHOWN_CHARS] + "…"


def _json(text: str) -> Any:
    """The value of a JSON text; the text itself when it is none."""
    try:
        return json.loads(text)
    except ValueError:
        return text


def _otherwise(value: str) -> Any:
    """What a plain text may mean besides itself: a number, also where JSON would not have it so
    (`.5`, `007`), true, false or null; the text itself when nothing else."""
    if value.lower() in _WORDS:
        return _WORDS[value.lower()]
    if _NUMBER.fullmatch(value):
        return int(value) if value.lstrip("+-").isdigit() else float(value)
    return _json(value)


def _pairs(text: str) -> dict[str, str]:
    """`key=value` or `key: value`, alone or several divided by commas or lines; empty for any
    other text, and where a key comes twice."""
    found = [_PAIR.fullmatch(piece) for piece in _BETWEEN.split(text.strip())]
    pairs = [(m[1], m[2]) for m in found if m is not None]
    return dict(pairs) if len(pairs) == len(found) == len({key for key, _ in pairs}) else {}


def read(text: str) -> tuple[str, str | None]:
    """The JSON to set for `text`, and what to say when that is another text; any JSON is returned
    as it is, and `None` or `undefined` as `null`. A ValueError with the right form where the text
    is no JSON and may mean two things."""
    if text.strip().lower() in NULLS:
        return "null", None
    try:
        json.loads(text)
        return text, None
    except ValueError as e:
        refusal = _refusal(text, e)
    pairs = _pairs(text)
    if not pairs or any(_NOT_PLAIN.search(value) for value in pairs.values()):
        raise ValueError(refusal)
    # a number, true, false or null may be meant as such or as a text
    otherwise = {key: _otherwise(value) for key, value in pairs.items()}
    if otherwise != pairs:
        refused = NOT_AN_OBJECT.format(given=_text(shown(text)))
        raise ValueError(
            f"{refused} Give '{_text(otherwise)}', or '{_text(pairs)}' if a text is meant."
        )
    return _text(pairs), READ_AS.format(read=_text(pairs))


def _refusal(text: str, broken: ValueError) -> str:
    """What is wrong with a text that is no JSON, and the right form, in the caller's own words."""
    closed, braced = _json(text + "}"), _json("{" + text + "}")
    if isinstance(closed, dict):
        return (
            "Nothing was changed: metadata ends before its closing brace. If nothing else is "
            f"missing, give '{_text(closed)}'."
        )
    if text.lstrip()[:1] in ("{", "["):
        return (
            f"Nothing was changed: metadata is not valid JSON: {broken}. Keys and texts stand in "
            "double quotes."
        )
    refused = NOT_AN_OBJECT.format(given=_text(shown(text)))
    if isinstance(braced, dict) and braced:
        return f"{refused} Give '{_text(braced)}'."
    if (pair := _PAIR.fullmatch(text)) is None:
        return f"{refused} A JSON object is, for example, '{_text({'note': shown(text)})}'."
    key, value = pair[1], pair[2]
    if not value or _ANOTHER.search(value):
        return f"{refused} Its form is '{_text({key: '…'})}', with every text in double quotes."
    unquoted = _json(value)
    meant = _text({key: unquoted if isinstance(unquoted, str) else value})
    return f"{refused} Give '{meant}' if that is meant."
