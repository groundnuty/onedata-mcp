"""An id that a model miscopied, put right where that is certain (M-143, M-145, design/45).

A small model drops, doubles or changes a character of a 180-character file id, is told so, and
does not copy it right the second time either. Where the id itself says what it was, and that names
something this token sees, a tool that reads uses it and says so (`read_as`); a tool that writes
does nothing and gives the call. Everything here runs after a tool has refused the id, so an id
that is whole never comes here, and a refusal that cannot be improved is raised as it was."""

from __future__ import annotations

import asyncio
import functools
import inspect
import re
from collections.abc import Awaitable, Callable
from typing import Any

from onedata_mcp.api.files import MiscopiedFileId, _file_id_parts
from onedata_mcp.api.id_slips import ids_one_slip_away, is_plain_key
from onedata_mcp.api.qos import get_qos_requirement
from onedata_mcp.api.spaces import _space_ids_of_provider_listing
from onedata_mcp.config import get_oneprovider_config
from onedata_mcp.utils import OnedataApiError, request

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


# --- a QoS requirement's id without its ending ---------------------------------------------------
#
# Ministral copied a requirement's id without its last six characters ("ch" and four hex digits, its
# routing label) and did not mend it when told. The label is the space's own: the two were the same
# in every stored answer that shows both (design/45). So the user's spaces give the few endings it
# can have.

_CUT_QOS_ID = re.compile(r"([0-9a-f]{32})(c(?:h[0-9a-f]{0,3})?)?")
_ENDING = re.compile(r"ch[0-9a-f]{4}$")
MAX_ENDINGS = 32  # requirements asked for at once; with more endings none is
QOS_ID_READ_AS = (
    "qos_id was cut short: its last characters were missing. It was read as '{id}', the only "
    "requirement in your spaces whose id begins with it."
)
QOS_ID_MEANT = (
    "Nothing was removed: qos_id is cut short: its last characters are missing. Only one "
    'requirement in your spaces has an id that begins with it: "{expression}", {copies}. If that '
    'is the one you mean, the call is: qos_id="{id}".'
)


async def requirement_begun(qos_id: str, error: OnedataApiError) -> tuple[str, Any] | None:
    """After a `404 notFound` for `qos_id`: the id and detail of the one requirement in the user's
    spaces whose id is `qos_id` and the rest of its ending; None when the id is not cut there, when
    none or more than one exists, or when that could not be established."""
    cut = _CUT_QOS_ID.fullmatch(qos_id.strip())
    status = (error.response or {}).get("status_code")
    if cut is None or status != 404 or error.error_id != "notFound":  # as M-108: said, not guessed
        return None
    try:
        spaces = await request(get_oneprovider_config(), "GET", "/spaces")
        ends = [_ENDING.search(space) for space in _space_ids_of_provider_listing(spaces["body"])]
    except Exception:  # noqa: BLE001 - then the refusal stays as it is
        return None
    endings = sorted({end.group() for end in ends if end and end.group().startswith(cut[2] or "")})
    if not 1 <= len(endings) <= MAX_ENDINGS:
        return None
    ids = [cut[1] + ending for ending in endings]
    found = await asyncio.gather(*map(get_qos_requirement, ids), return_exceptions=True)
    there = [(one, body) for one, body in zip(ids, found, strict=True) if isinstance(body, dict)]
    # each of the others must be said not to be there (or not to be seen), not merely unread
    unread = [
        body
        for body in found
        if not isinstance(body, dict)
        and not (
            isinstance(body, OnedataApiError)
            and (body.response or {}).get("status_code") in (400, 403, 404)
        )
    ]
    return there[0] if len(there) == 1 and not unread else None


def requirement_meant(qos_id: str, detail: dict[str, Any]) -> str:
    """remove_qos_requirement's refusal of an id cut short (`requirement_begun`)."""
    copies = detail.get("replicasNum")
    return QOS_ID_MEANT.format(
        id=qos_id,
        expression=detail.get("expression"),
        copies="1 copy" if copies == 1 else f"{copies} copies",
    )
