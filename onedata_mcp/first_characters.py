"""download_file's `first_characters`: the server cuts the text, so that no model has to count
(M-159, design/51).

The answer is the size of the whole file, exactly the characters asked for, and a note that says
what they are. A number that makes no sense is refused with the call, before any request. Characters
are Unicode's, as Python counts them; a line is counted by its line feed, and nothing else.
"""

from __future__ import annotations

import codecs
import re
from typing import Annotated, Any

from pydantic import Field, TypeAdapter, WithJsonSchema

from onedata_mcp.inputs import call_shown, no_value

# Published as it was tried on models: an integer that may be left out, with no null, default or
# bound (a default from a factory is not published). Every value is taken, so that one that is no
# such number is refused in this server's words, not the validator's.
FirstCharacters = Annotated[
    Any,
    WithJsonSchema(
        {
            "type": "integer",
            "description": (
                "(Optional) Return only this many characters from the start of the text. The "
                "server counts them, line breaks included."
            ),
        }
    ),
]
LEFT_OUT: Any = Field(default_factory=lambda: None)

_INTEGER = TypeAdapter(int)  # reads "50" and 50.0 as every other number of this server is read
_A_NUMBER_IN_IT = re.compile(r"\s*-?(\d{1,9})\s*[A-Za-z]*\s*")  # -50, "50 characters"
_VALUE_SHOWN_CHARS = 60
_MOST_BYTES_OF_ONE = 4  # the longest character in UTF-8
_LEAST_READ = 8192  # so that what is not text shows itself, and a small file is read whole


def number_of_characters(value: Any, file_id_or_path: str) -> int | None:
    """`first_characters` as a number, None where it is left out (null too, as M-134), or a
    ValueError with the call. The call never holds a number that the value does not."""
    if (value := no_value(value)) is None:
        return None
    try:
        count = None if isinstance(value, bool) else _INTEGER.validate_python(value)
    except ValueError:
        count = None
    if count is not None and count >= 1:
        return count
    shown = repr(value)
    if len(shown) > _VALUE_SHOWN_CHARS:
        shown = f"{shown[:_VALUE_SHOWN_CHARS]}..."
    message = f"first_characters must be a whole number, 1 or more (got {shown})."
    within = _A_NUMBER_IN_IT.fullmatch(str(value))
    meant = int(within[1]) if within else 0
    if meant:
        call = call_shown({"file_id_or_path": file_id_or_path, "first_characters": meant})
        raise ValueError(
            f"{message} For the first {_characters(meant)}, the call is: {call}."
            if call
            else f"{message} For the first {_characters(meant)} give {meant}."
        )
    call = call_shown({"file_id_or_path": file_id_or_path})
    raise ValueError(f"{message} For the whole text leave it out{f': {call}' if call else ''}.")


def bytes_needed(first: int) -> int:
    """How much of a file holds its first `first` characters, whatever they are."""
    return max(first * _MOST_BYTES_OF_ONE, _LEAST_READ)


def start_of_text(raw: bytes, size: int, first: int) -> tuple[dict[str, Any], bool]:
    """The answer from `raw`, the first bytes of a file of `size` bytes or all of them, and whether
    its content is the whole file. What is not text is said to be none, as far as it was read."""
    whole = len(raw) == size
    text = _text(raw, whole=whole)
    shown = raw.decode("utf-8", errors="replace") if text is None else text
    all_given = whole and len(shown) <= first
    content = shown[:first]
    if text is None:
        note = (
            f"The file is not text, or not in UTF-8, so its first {_characters(first)} cannot be "
            "told. content shows its bytes from the start as if they were UTF-8 text: do not give "
            "it as the file's text."
        )
    else:
        note = _all_of_it(content, first) if all_given else _the_first(content)
    return {"size_bytes": size, "content": content, "note": note}, all_given


def _text(raw: bytes, *, whole: bool) -> str | None:
    """None for bytes that are not UTF-8, or hold a NUL. In a part of a file (`whole` False) a
    character that the end of the part cuts in two is left out."""
    try:
        text = codecs.getincrementaldecoder("utf-8")().decode(raw, final=whole)
    except UnicodeDecodeError:
        return None
    return None if "\0" in text else text


def _the_first(content: str) -> str:
    if len(content) == 1:
        its_kind = ", a line break" if content == "\n" else ""
        return f"content is exactly the first character of the text{its_kind}."
    return (
        f"content is exactly the first {len(content)} characters of the text{_lines(content)}. "
        "Give all of it."
    )


def _all_of_it(content: str, first: int) -> str:
    if not content:
        return "The file is empty: it has no characters."
    length = f"The text has {'only' if len(content) < first else 'exactly'} "
    if len(content) == 1:
        its_kind = ", a line break" if content == "\n" else ""
        return f"{length}1 character{its_kind}; content is all of it."
    # that it be given whole is said where a model may stop at a line's end
    whole = " Give all of it." if _number_of_lines(content) > 1 else ""
    return f"{length}{len(content)} characters; content is all of it{_lines(content)}.{whole}"


def _number_of_lines(content: str) -> int:
    return content.count("\n") + (not content.endswith("\n"))


def _lines(content: str) -> str:
    """How many lines, when more than one; and a line break at the end, which begins no line."""
    lines = _number_of_lines(content)
    return (f", in {lines} lines" if lines > 1 else "") + (
        ", the line break at the end included" if content.endswith("\n") else ""
    )


def _characters(n: int) -> str:
    return "character" if n == 1 else f"{n} characters"
