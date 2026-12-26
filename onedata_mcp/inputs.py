"""Inputs that are not as published but mean something clear (design/43).

- A page token given as the text `null`, `None` or nothing is no token (M-134).
- An input the tool does not have (M-133). The answer was the validator's own text: two errors, a
  type name and a web address, and no word of what the tool's inputs are. Now it names them, the
  closest one, and the call with it where that is certain. The call is never sent for the caller.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from difflib import SequenceMatcher
from typing import Annotated, Any

from fastmcp.exceptions import ToolError
from fastmcp.exceptions import ValidationError as ArgumentsRefused
from fastmcp.server.middleware import Middleware
from jsonschema import Draft202012Validator
from pydantic import BeforeValidator, Field, ValidationError

from onedata_mcp.utils import bound_message


def no_value(value: Any) -> Any:
    """None for `null`, `None` or nothing given as a text. A real token is an opaque text, 16
    characters or more in every stored answer."""
    return (
        None if isinstance(value, str) and value.strip().lower() in ("", "null", "none") else value
    )


# A listing's page token. The validator adds nothing to the published schema.
PageToken = Annotated[str | None, BeforeValidator(no_value)]

# The default of an optional input that is published with neither a default nor null, as it was
# tried on models (M-159, M-160): one from a factory is not published.
LEFT_OUT: Any = Field(default_factory=lambda: None)

_ALIKE = 0.8  # `replicates_num` and `replicas_num`: 0.92; `space_name` and `space_id`: 0.67
_CALL_SHOWN_CHARS = 600  # a longer call (a file's content) is not repeated
_NO_VALUE = object()
# a tool may take its inputs by keyword only (ensure_readiness: M-140)
_MISSING = ("missing_argument", "missing_keyword_only_argument")


def _closest(given: str, free: list[str], lacking: list[str]) -> str | None:
    """The one of `free`, the inputs the call left out, that `given` stands for by its name: all
    the words of one are among the other's, or the two are spelled nearly alike; else the one
    required input the call lacks (`lacking`), when they share a word. None when it is not one."""
    words = set(given.lower().split("_"))
    close = [
        name
        for name in free
        if words <= (own := set(name.split("_")))
        or own <= words
        or SequenceMatcher(None, given.lower(), name).ratio() >= _ALIKE
    ]
    if not close and len(lacking) == 1 and words & set(lacking[0].split("_")):
        close = lacking
    return close[0] if len(close) == 1 else None


def _as_taken(value: Any, schema: Mapping[str, Any], parameters: Mapping[str, Any]) -> Any:
    """The value as the input's schema takes it (a number sent as text becomes the number), or
    `_NO_VALUE`."""
    valid = Draft202012Validator({**schema, "$defs": parameters.get("$defs", {})}).is_valid
    if valid(value):
        return value
    try:
        read = json.loads(value) if isinstance(value, str) else _NO_VALUE
    except ValueError:
        return _NO_VALUE
    return read if read is not _NO_VALUE and valid(read) else _NO_VALUE


def call_shown(arguments: Mapping[str, Any]) -> str | None:
    """The call as a refusal shows it, None when it is too long to repeat."""
    call = ", ".join(f"{name}={json.dumps(v, ensure_ascii=False)}" for name, v in arguments.items())
    return call if len(call) <= _CALL_SHOWN_CHARS else None


def unknown_input_message(
    tool: str, parameters: Mapping[str, Any], arguments: Mapping[str, Any], error: ValidationError
) -> str | None:
    """What to say of a call refused for an input the tool does not have; None for any other
    refusal. `parameters` is the tool's published input schema."""
    found = [(e["type"], str(e["loc"][0])) for e in error.errors() if len(e["loc"]) == 1]
    unknown = [name for kind, name in found if kind == "unexpected_keyword_argument"]
    if not unknown or not error.title.startswith("call["):
        return None
    inputs = parameters.get("properties", {})
    if not inputs:
        return f"{tool} takes no input: call it without {', '.join(unknown)}."
    free = [name for name in inputs if name not in arguments]
    lacking = [name for name in parameters.get("required", []) if name in free]
    others = [
        f" {name}: {e['msg']}."
        for e in error.errors()
        if (name := str(e["loc"][0])) in inputs and e["type"] not in _MISSING
    ]
    message = f"{tool} has no input {' or '.join(unknown)}. Its inputs are: {', '.join(inputs)}."
    message += "".join(others)
    closest = _closest(unknown[0], free, lacking) if len(unknown) == 1 else None
    if closest is None:
        return message + (f" The call lacks {', '.join(lacking)}." if lacking else "")
    message += f" The closest is {closest}."
    value = _as_taken(arguments[unknown[0]], inputs[closest], parameters)
    # the call is shown when nothing else is wrong with it
    if value is _NO_VALUE or lacking not in ([], [closest]) or others:
        return message
    renamed = {
        **{closest if name == unknown[0] else name: v for name, v in arguments.items()},
        closest: value,
    }
    call = call_shown(renamed)
    return message + (f" Corrected, the call is: {call}." if call else "")


class InputNames(Middleware):
    """Puts `unknown_input_message` in the place of the validator's text, for every tool."""

    async def on_call_tool(self, context: Any, call_next: Any) -> Any:
        try:
            return await call_next(context)
        except ArgumentsRefused as refused:
            error = refused.__cause__  # the validator's own, since FastMCP 3.4 (M-161)
            call = context.message
            tool = await context.fastmcp_context.fastmcp.get_tool(call.name)
            message = (
                tool
                and isinstance(error, ValidationError)
                and unknown_input_message(call.name, tool.parameters, call.arguments or {}, error)
            )
            if not message:
                raise
            raise ToolError(bound_message(message)) from error
