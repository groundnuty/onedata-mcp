"""An id that a model miscopied, put right where that is certain (M-Y1, design/45).

A small model drops, doubles or changes a character of a 180-character file id, is told so, and
does not copy it right the second time either. Where the id itself says what it was, and that names
something this token sees, a tool that reads uses it and says so (`read_as`); a tool that writes
does nothing and gives the call. Everything here runs after a tool has refused the id, so an id
that is whole never comes here, and a refusal that cannot be improved is raised as it was."""

from __future__ import annotations

import functools
import inspect
from collections.abc import Awaitable, Callable
from typing import Any

from onedata_mcp.api.files import MiscopiedFileId, _file_id_parts
from onedata_mcp.api.id_slips import ids_one_slip_away, is_plain_key
from onedata_mcp.config import get_oneprovider_config
from onedata_mcp.utils import request

Tool = Callable[..., Awaitable[Any]]

# --- a file id -----------------------------------------------------------------------------------

FILE_ID_READ_AS = (
    "{field} was not a valid file id: a character was lost, added or changed in copying it. It was "
    "read as the only valid file id that close to it, '{id}', which is \"{path}\"."
)
FILE_ID_MEANT = (
    "Nothing was changed: {field} is not a valid file id: a character was lost, added or changed "
    'in copying it. Only one valid file id is that close to it, the id of "{path}". If that is '
    'what you mean, the call is: {field}="{id}".'
)


def whole_file_ids_near(copied: str) -> list[str]:
    """The file ids one slip away from `copied`: whole, and of keys as Onedata makes them."""
    return [
        near
        for near in ids_one_slip_away(copied)
        if (parts := _file_id_parts(near)) and all(is_plain_key(part) for part in parts)
    ]


async def _file_meant(copied: Any) -> dict[str, str] | None:
    """The id and the path of the one file `copied` can be the id of, by one request; None when
    there is no such id or more than one, and when this provider does not show the token the file,
    for whatever reason: a file it may not see is not told from one that is not there."""
    near = whole_file_ids_near(copied.strip()) if isinstance(copied, str) else []
    if len(near) != 1:
        return None
    try:
        answer = await request(
            get_oneprovider_config(), "GET", f"/data/{near[0]}", json_body={"attributes": ["path"]}
        )
        path = answer["body"]["path"]
    except Exception:  # noqa: BLE001 - then the refusal stays as it is
        return None
    return {"id": near[0], "path": path} if isinstance(path, str) and path else None


def _given(tool: Tool, field: str, args: Any, kwargs: Any) -> inspect.BoundArguments:
    bound = inspect.signature(tool).bind(*args, **kwargs)
    bound.arguments.setdefault(field, None)
    return bound


def reads_file_id(field: str) -> Callable[[Tool], Tool]:
    """For a tool that only reads and answers with an object: an id in `field` that the tool
    refused as miscopied is read as the file it can only be, and the answer says so."""

    def wrap(tool: Tool) -> Tool:
        @functools.wraps(tool)
        async def reading(*args: Any, **kwargs: Any) -> Any:
            try:
                return await tool(*args, **kwargs)
            except MiscopiedFileId:
                bound = _given(tool, field, args, kwargs)
                meant = await _file_meant(bound.arguments[field])
                if meant is None:
                    raise
            bound.arguments[field] = meant["id"]
            answer = await tool(*bound.args, **bound.kwargs)
            said = FILE_ID_READ_AS.format(field=field, **meant)
            if other := answer.get("read_as"):  # another input was read another way too
                said = f"{said} {other}"
            return {**answer, "read_as": said}

        return reading

    return wrap


def writes_file_id(field: str) -> Callable[[Tool], Tool]:
    """For a tool that writes: the refusal of a miscopied id names the file it can only be, and
    the call for it. Nothing is written."""

    def wrap(tool: Tool) -> Tool:
        @functools.wraps(tool)
        async def writing(*args: Any, **kwargs: Any) -> Any:
            try:
                return await tool(*args, **kwargs)
            except MiscopiedFileId as refusal:
                meant = await _file_meant(_given(tool, field, args, kwargs).arguments[field])
                if meant is None:
                    raise
                raise ValueError(FILE_ID_MEANT.format(field=field, **meant)) from refusal

        return writing

    return wrap
