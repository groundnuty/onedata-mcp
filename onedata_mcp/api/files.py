import asyncio
import contextlib
import hashlib
import json
import os
import posixpath
import re
import time
from asyncio.log import logger
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Iterator
from dataclasses import replace
from typing import Any, Literal
from urllib.parse import quote

import httpx

from onedata_mcp import same_metadata, tool_call
from onedata_mcp.api import json_text, lost_writes, merge_patch
from onedata_mcp.api.names import miscopied_name
from onedata_mcp.api.spaces import _space_ids_of_provider_listing, list_user_spaces
from onedata_mcp.config import get_oneprovider_config
from onedata_mcp.inputs import call_shown
from onedata_mcp.session_memory import KEPT_S, Guard, Permit, SessionMemory
from onedata_mcp.small_model_gates import COMPLETE_OWN_FILE, gate_on
from onedata_mcp.utils import (
    OnedataApiError,
    OnedataError,
    OnedataSpaceNotSupportedError,
    decode_response_body,
    http_failure_message,
    id_segment,
    path_segments,
    read_twice_if_unanswered,
    request,
    transport_failure,
)

DEFAULT_FILE_ATTRIBUTE_KEYS = (
    # "fileId",
    "path",
    # "parentFileId",
    "name",
    "type",
    "size",
    "posixPermissions",
    # "ownerUserId",
    # "originProviderId",
    "atime",
    "mtime",
    # "ctime",
    # "hardlinkCount",
)

DEPRECATED_ATTRIBUTE_NAME_MAPPING = {
    "file_id": "fileId",
    "mode": "posixPermissions",
    "parent_id": "parentFileId",
    "storage_group_id": "displayGid",
    "storage_user_id": "displayUid",
    "is_fully_replicated": "isFullyReplicatedLocally",
    "provider_id": "originProviderId",
    "shares": "directShareIds",
    "owner_id": "ownerUserId",
    "hardlinks_count": "hardlinkCount",
}


def _reject_deprecated_attributes(attributes: Iterable[str] | None) -> None:
    if attributes is None:
        return

    deprecated = [attr for attr in attributes if attr in DEPRECATED_ATTRIBUTE_NAME_MAPPING]
    if not deprecated:
        return

    replacements = ", ".join(
        f"{old}->{DEPRECATED_ATTRIBUTE_NAME_MAPPING[old]}" for old in sorted(set(deprecated))
    )
    raise ValueError(
        f"Deprecated attribute names are not supported. Use the new names instead: {replacements}"
    )


def _strip_deprecated_fields_in_list(
    response_body: dict[str, Any], list_key: str
) -> dict[str, Any]:
    items = response_body.get(list_key)
    if not isinstance(items, list):
        return response_body

    deprecated_keys = set(DEPRECATED_ATTRIBUTE_NAME_MAPPING.keys())
    for item in items:
        if not isinstance(item, dict):
            continue
        for key in deprecated_keys:
            item.pop(key, None)

    return response_body


# --- A file id in a request path, and errors a caller can act on --------------------------------
#
# Every tool that takes a path resolves it with the one resolver, `get_file_id` (issue #33), and
# a file id or a path with `_file_id_for`; get_file_attributes, list_children and create_directory
# (design/13-15) keep their own refusals and answers on top. Every tool puts a file id into the
# path through `_file_id_segment` (`utils.id_segment`, issue #44), and nothing else: the id a path
# lookup returned included, and the type probe's (`_kind_of`). The id is encoded, and an empty id,
# `.`, `..` or a `/` is refused before any request. The copy check (`_require_complete_id`), which
# the MCP tools run on the caller's own value first, is a separate refusal with its own words.

_SHOWN_MAX = 80
_HOW_TO_NAME_A_FILE = "Give a path, /<space_name>/<path>, or a file id."
_HOW_TO_NAME_A_FILE_PATH = "Give the full path, /<space_name>/<path>."


def _file_id_segment(file_id: str) -> str:
    """A file id as one percent-encoded path segment (`utils.id_segment`), the refusal saying
    how to name a file. The id is Onedata's own when a path was resolved first, and a caller's
    otherwise."""
    return id_segment(file_id, "file id", hint=_HOW_TO_NAME_A_FILE)


def _shown(value: str) -> str:
    """The value as echoed in an error: quoted, and cut short if it is long."""
    if len(value) <= _SHOWN_MAX:
        return repr(value)
    return repr(value[:_SHOWN_MAX]) + "..."


def _target(file_id_or_path: str) -> str:
    kind = "path" if file_id_or_path.startswith("/") else "file id"
    return f"{kind} {_shown(file_id_or_path)}"


def _refuse_unusable_value(value: str) -> None:
    """For the copy check (`_require_complete_id`), which the MCP tools run on the caller's
    value before anything else: an empty value, `.` or `..` names neither a file nor a path, and
    the answer says so in those words. The request path itself is guarded by
    `_file_id_segment`."""
    if not value.strip():
        raise ValueError(f"The file id or path is empty. {_HOW_TO_NAME_A_FILE}")
    if value.strip() in {".", ".."}:
        raise ValueError(f"{_shown(value)} is not a file id or path. {_HOW_TO_NAME_A_FILE}")


# --- A complete file id, and a refusal that may only mean a bad copy ----------------------------
#
# A model copies a 180-character hex id out of an earlier answer, and sometimes drops, changes,
# doubles or splices characters (design/12-14, gate 4). Onedata answers such an id with 403,
# `spaceNotSupportedBy`, `badValueIdentifier` or a bare 400, none of which says "bad copy", or,
# for a header spliced onto another file's payload, acts on that other file. So the tools refuse,
# before any request, an id that is not one Onedata's encoder could have written. Only for an id
# the caller copied (`copied_id`, which every MCP tool that takes a file id sets; the stable ones
# since issue #33, and download_file's attributes read with them): readiness and the metadata
# query pass ids that came from Onedata and keep their own handling.

_FILE_ID_HEADER = 8  # bytes
_FILE_ID_MAX_PAYLOAD = 320  # bytes: ctool's `file_id:build_objectid/2` refuses a longer one
_UNSEEN_SPACE = " The space in the id is not one this token sees at this provider."
# After a refusal of a whole id: the id is one Onedata wrote, but perhaps another file's.
_NOT_THE_FILE = (
    "If it is not the id of the file you mean, copy that file's id exactly from the earlier "
    "answer, or give the path, /<space_name>/<path>."
)
# The payload of the id of an older Onedata: the Erlang term {guid, Uuid, SpaceId}, as
# `83 h 03 d 00 04 "guid"` and two binaries (`m`, a 4-byte length, the bytes).
_TERM_GUID = b"\x83h\x03d\x00\x04guid"

# How a file id starts, in hex (ctool `file_id:build_objectid/2`): the header's first five bytes,
# which the encoder writes as zeros, and, after the header, the start of the payload (`guid#`,
# `shareGuid#`, or the older id's Erlang term).
_ID_HEADER_ZEROS = "0" * 10
_ID_PAYLOAD_STARTS = tuple(start.hex() for start in (b"guid#", b"shareGuid#", _TERM_GUID))
# The shortest id the encoder writes: the 8-byte header and the shortest payload `pack_guid/2`
# makes, `guid#`, an empty uuid, `#` and a one-character space id: 15 bytes, 30 hex digits. A
# 25.0 id is 180. A copy a few digits short of a real id is still far above this floor; a file
# name of zeros and a counter (`0000000000000001`) is below it.
_ID_MIN_HEX = 2 * (_FILE_ID_HEADER + len(b"guid##") + 1)
# Around a copied id: whitespace and quotes or backticks, and after it a sentence's full stop,
# comma, semicolon or colon. Nothing inside the id is dropped but whitespace (M-50).
_AROUND_AN_ID = " \t\r\n'\"`"
_AFTER_AN_ID = ".,;:"


def _starts_as_file_id(value: str) -> bool:
    """Whether `value` has a file id's shape, so it is sent on as an id, to be checked as one
    (`_require_complete_id`), and not resolved under an MCP root as a name.

    The shape, once surrounding whitespace, quotes and backticks, a sentence's punctuation after
    it, and whitespace inside it (M-50) are left out: hex digits only, at least as many as the
    shortest id the encoder writes (`_ID_MIN_HEX`), that begin with the header's ten zeros or
    hold the hex of a payload's start (`guid#`, `shareGuid#`, the older id's term), so a copy
    with a digit lost from the header or without its header is still an id. A dot, a hyphen or
    any other character inside makes it a name, as does a short run of hex digits:
    `00000000000000000000.log`, `0000-0000-0000-0001.csv`, `0000000000000001`, or a name that
    merely holds `6775696423` (the hex of `guid#`). PR #55 decided by the first characters with
    all punctuation left out, which took such names for ids (the external review of 2026-12-15,
    issue #33)."""
    core = value.strip(_AROUND_AN_ID).rstrip(_AFTER_AN_ID).strip(_AROUND_AN_ID)
    core = re.sub(r"\s+", "", core)
    if len(core) < _ID_MIN_HEX or not re.fullmatch(r"[0-9A-Fa-f]+", core):
        return False
    core = core.lower()
    return core.startswith(_ID_HEADER_ZEROS) or any(start in core for start in _ID_PAYLOAD_STARTS)


# Hex digits split by whitespace (M-50: Haiku copied `00000000005 2D11F...`).
_SPACED_HEX = re.compile(r"[0-9A-Fa-f]+(?:\s+[0-9A-Fa-f]+)+")


def _is_spaced_file_id(value: str) -> bool:
    """`value` is hex digits split by whitespace and starts as a file id does
    (`_starts_as_file_id`): a copied id with spaces put into it. A name of hex-looking words
    (`beef 2020`, `2020 01 15`) does not start as one."""
    return bool(_SPACED_HEX.fullmatch(value.strip())) and _starts_as_file_id(value)


def _crc16(data: bytes) -> int:
    """The CRC-16 of ctool's `file_id:crc16/1`: polynomial 0x8005, reflected, initial value 0,
    no final XOR (its check value, of `123456789`, is 0xBB3D)."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def _object_id_payload(value: str) -> bytes | None:
    """The payload of `value` if it is an object id as Onedata's encoder writes it; None else.

    ctool `src/utils/file_id.erl` (`build_objectid/2`) writes, in hex, an 8-byte header and the
    payload: a zero byte, the 3-byte enterprise number, a zero byte, the payload's length as one
    byte (`Length:8`, so modulo 256), and a CRC-16 of the whole id written with that field zero,
    big-endian. It refuses a payload over 320 bytes. On decode (`objectid_to_guid/1`) 25.0 checks
    only the two zero bytes, so a changed digit or a header spliced onto another file's payload
    reaches it as another, valid-looking id; the CRC is what shows them."""
    if not value or len(value) % 2 or not re.fullmatch(r"[0-9A-Fa-f]+", value):
        return None
    raw = bytes.fromhex(value)
    header, payload = raw[:_FILE_ID_HEADER], raw[_FILE_ID_HEADER:]
    if not payload or len(payload) > _FILE_ID_MAX_PAYLOAD:
        return None
    if header[0] != 0 or header[4] != 0 or header[5] != len(payload) % 256:
        return None
    if int.from_bytes(header[6:8], "big") != _crc16(header[:6] + b"\0\0" + payload):
        return None
    return payload


def _term_ids(payload: bytes) -> list[bytes] | None:
    """The uuid and space id of an older id's payload, `{guid, Uuid, SpaceId}` as an Erlang term;
    None if it is not exactly that, each binary within what is left of the payload."""
    rest, ids = payload[len(_TERM_GUID) :], []
    for _ in range(2):
        if len(rest) < 5 or rest[0] != 0x6D:
            return None
        size = int.from_bytes(rest[1:5], "big")
        if len(rest) < 5 + size:
            return None
        ids.append(rest[5 : 5 + size])
        rest = rest[5 + size :]
    return None if rest else ids


def _file_id_parts(value: str) -> tuple[str, str] | None:
    """(uuid, space id) of a whole file id; None for anything else.

    The id must be an object id as the encoder writes it (`_object_id_payload`: the zero bytes,
    the length byte, the 320-byte limit and the CRC, for every form). Its payload is one of:

    - `guid#<uuid>#<space id>`: what a 25.0 Oneprovider returns (ctool `file_id:pack_guid/2`);
    - `shareGuid#<uuid>#<space id>#<share id>`, the id of a file seen through a share
      (`pack_share_guid/3`, encoded by the same `build_objectid`);
    - the Erlang term `{guid, Uuid, SpaceId}`, the older id of the swagger README's example.
      25.0's own decoder (`unpack_share_guid/1`) reads only the two `#` forms, so it would refuse
      this one itself; it is accepted here so that no id Onedata documents is refused locally.

    The space id is not empty (`pack_guid/2` requires that). The parts have no length cap: the
    payload limit bounds them, and under a longer `datastore_doc_key_length` a trash or archives
    root's uuid is over 128 characters. All the ids a 25.0 Oneprovider returned in the
    validation runs pass (`test_file_ids.py`).
    """
    payload = _object_id_payload(value)
    if payload is None:
        return None
    ids: list[bytes] | None
    if payload.startswith(_TERM_GUID):
        ids = _term_ids(payload)
    else:
        parts = payload.split(b"#")
        if parts[0] == b"guid" and len(parts) == 3:
            ids = parts[1:]
        elif parts[0] == b"shareGuid" and len(parts) == 4:
            ids = parts[1:3]
        else:
            return None
    if ids is None or not ids[1]:
        return None
    try:
        uuid, space_id = (part.decode("ascii") for part in ids)
    except UnicodeDecodeError:  # Onedata's keys are alphanumeric (cluster-worker datastore_key)
        return None
    return uuid, space_id


_ID_ECHO_MAX = 200  # a 25.0 file id is 180 characters: echoed whole


def _shown_id(value: str, *, length: bool = True) -> str:
    """A refused copy of an id as the refusal echoes it: whole up to _ID_ECHO_MAX characters, so
    it can be compared with the id it was copied from (a 25.0 id is 180), and no "..." can be
    read as the id having been cut short (M-52). A longer value shows its start and its end, its
    length (unless `length` is false, for a refusal that states it itself), and that the echo is
    shortened."""
    if len(value) <= _ID_ECHO_MAX:
        return repr(value)
    if not length:
        return f"'{value[:40]}' ... '{value[-20:]}' (shortened in this message)"
    return (
        f"'{value[:40]}' ... '{value[-20:]}' ({len(value)} characters, shortened in this message)"
    )


def _length_in_header(value: str) -> int | None:
    """The length, in hex digits, that a refused value's header gives the id it was copied from,
    when the header kept its place in the copy; None when it did not, or gives no single length
    (M-69).

    The value is hex digits only. Its header kept its place when its first ten digits are the
    zeros the encoder writes (`_object_id_payload`) and the hex of a payload's start (`guid#`,
    `shareGuid#`, the older id's term) follows the 16 header digits, so no digit was lost from or
    added to the header. Its length byte is then read as the encoder writes it: the payload's
    length modulo 256, for a payload of 1 to 320 bytes (`_FILE_ID_MAX_PAYLOAD`). A byte of 65 to
    255 is that length, and a byte of 0 is 256; a byte of 1 to 64 fits two lengths (64 and 320,
    say) and gives none. The id is the 8-byte header and that payload, in hex.

    Nothing shows that the length byte itself came through: a digit changed or transposed in it,
    or a header spliced from an id of another length, gives a whole-length value a false length
    (the external review of 2026-12-16), so the refusal names that case beside lost or added
    characters (`_incomplete_file_id_message`). Two cases give no length at all. A payload over
    the encoder's 320 bytes is no id Onedata wrote, and its byte is that length modulo 256. And a
    value whose payload is whole and only its length byte changed: when the value is even in
    length and its CRC checks with its own payload length in that byte, the header is what
    broke."""
    if len(value) < 2 * _FILE_ID_HEADER or not re.fullmatch(r"[0-9A-Fa-f]+", value):
        return None
    text = value.lower()
    if not text.startswith(_ID_HEADER_ZEROS):
        return None
    if not any(text.startswith(start, 2 * _FILE_ID_HEADER) for start in _ID_PAYLOAD_STARTS):
        return None
    byte = int(text[10:12], 16)
    lengths = [n for n in (byte, byte + 256) if 1 <= n <= _FILE_ID_MAX_PAYLOAD]
    if len(lengths) != 1:
        return None
    if len(text) > 2 * (_FILE_ID_HEADER + _FILE_ID_MAX_PAYLOAD):  # over the encoder's limit
        return None
    if len(text) % 2 == 0:
        raw = bytes.fromhex(text)
        header, payload = raw[:_FILE_ID_HEADER], raw[_FILE_ID_HEADER:]
        own = len(payload) % 256
        if own != byte and int.from_bytes(header[6:8], "big") == _crc16(
            header[:5] + bytes([own]) + b"\0\0" + payload
        ):
            return None
    return 2 * (_FILE_ID_HEADER + lengths[0])


# M-69: what a refusal of a copied id says: it is no exact copy of a valid file id, so copy it
# again; the path only for a caller that knows it.
_NEVER_REFUSED = "This check never refuses a file id exactly as Onedata 25.0 writes it"
_NOT_A_COPY = "so this value is not an exact copy of a valid Onedata file id"
_COPY_AGAIN = "Copy the file id again from where it was given, character by character."
_PATH_IF_KNOWN = "If you know the file's path, you may give it instead: /<space_name>/<path>."


def _incomplete_file_id_message(value: str) -> str:
    """The refusal of a file id that cannot be whole: what is wrong with the value (the length its
    header gives, when that differs), and `_NEVER_REFUSED` with how to copy it again (M-69)."""
    if "/" in value:  # a relative path
        return (
            f"Paths must start with '/': use /<space_name>/<path> (got {_shown(value)}), "
            "or give a file id."
        )
    if _is_spaced_file_id(value):
        return (
            f"{_shown_id(value)} is not a valid Onedata file id; remove the spaces: an Onedata "
            f"file id has none. {_NEVER_REFUSED}. If it is still refused, "
            f"{_COPY_AGAIN[0].lower()}{_COPY_AGAIN[1:]} {_PATH_IF_KNOWN}"
        )
    expected = _length_in_header(value)
    if expected is not None and expected != len(value):
        return (
            f"{_shown_id(value, length=False)} is {len(value)} characters, while its header "
            f"gives {expected}: characters were lost or added in copying, or the header itself "
            f"was changed. {_NEVER_REFUSED}, {_NOT_A_COPY}. {_COPY_AGAIN} {_PATH_IF_KNOWN}"
        )
    return (
        f"{_shown_id(value)} is not a valid Onedata file id. {_NEVER_REFUSED}, {_NOT_A_COPY}: a "
        f"character may be missing, extra or changed in it. {_COPY_AGAIN} {_PATH_IF_KNOWN}"
    )


class MiscopiedFileId(ValueError):
    """The refusal of a file id that cannot be whole, raised before any request, so that the tool
    can say which file it must be where only one can be (`copied_ids`, M-143)."""


def _require_complete_id(value: str) -> None:
    """Refuse, before any request, an id that cannot be whole (`_file_id_parts`). A path is not
    checked."""
    _refuse_unusable_value(value)
    if _file_id_parts(value) is None:
        raise MiscopiedFileId(_incomplete_file_id_message(value))


async def _space_of_id_unseen(file_id: str) -> bool:
    """The id is whole, and its space is not among the token's spaces at this provider
    (`GET /spaces`, the ids only). False when that cannot be established: it is a hint."""
    parts = _file_id_parts(file_id)
    if parts is None:
        return False
    try:
        response = await request(get_oneprovider_config(), "GET", "/spaces")
        seen = set(_space_ids_of_provider_listing(response["body"]))
    except Exception:  # noqa: BLE001 - the hint is best effort
        return False
    return bool(seen) and parts[1] not in seen


async def _id_space_note(file_id: str, *, list_spaces: bool) -> str:
    """For a refused id: that its space is not one the token sees (when that is so), and with
    `list_spaces` the names of the spaces it does see. On the error path only."""
    note = _UNSEEN_SPACE if await _space_of_id_unseen(file_id) else ""
    return note + (await _visible_spaces() if list_spaces else "")


def _status(error: OnedataApiError) -> int | None:
    response = error.response if isinstance(error.response, dict) else {}
    status = response.get("status_code")
    return status if isinstance(status, int) else None


# A specific diagnosis needs a structured Onedata error (an error id or an errno in the body) on
# a 4xx status. The same body on a 5xx says the provider failed, not what the failure was
# about: an `enoent` in a 500 does not show that the file is missing. A 5xx therefore gets
# either no hint (the error as it is) or, for a not-found, the uncertain one
# (`_unconfirmed_hint`), and never "not found" or "missing parent".


def _is_client_error(error: OnedataApiError) -> bool:
    status = _status(error)
    return status is not None and 400 <= status < 500


def _errno_is(error: OnedataApiError, errno: str) -> bool:
    """The errno is `errno`, on a 4xx status."""
    return _is_client_error(error) and error.errno == errno


def _is_forbidden(error: OnedataApiError) -> bool:
    return _status(error) == 403 or (
        _is_client_error(error)
        and (error.error_id == "forbidden" or error.errno in {"eacces", "eperm"})
    )


def _is_not_found(error: OnedataApiError) -> bool:
    """A structured not-found on a 4xx status: an `enoent` errno or the `notFound` error id. A
    bare 404 (no such body) is not one: a provider that cannot resolve or disclose a target
    answers 404 too. A 5xx carrying one is `_is_unconfirmed_not_found`."""
    return _is_client_error(error) and (error.errno == "enoent" or error.error_id == "notFound")


def _is_unconfirmed_not_found(error: OnedataApiError) -> bool:
    """A 5xx whose body mentions a missing item: the provider failed, and what is missing is
    not established."""
    status = _status(error)
    return (
        status is not None
        and status >= 500
        and (error.errno == "enoent" or error.error_id == "notFound")
    )


def _unconfirmed_hint(
    target: str, error: OnedataApiError, *, creating: bool = False, accepts_id: bool = True
) -> str:
    """For a 5xx that mentions a missing item. It claims neither that the target is missing nor
    (when creating) that nothing was created. `accepts_id` false (a caller that takes a path or a
    space only): the advice does not mention an id."""
    status = _status(error)
    if creating:  # not from the MCP tools, which look for themselves (`lost_writes`)
        return (
            f"This provider answered {status} and mentioned a missing item: the provider "
            f"failed, and a parent of {target} may also not exist. It is not known whether "
            "anything was created; check what exists at the path before calling again."
        )
    return (
        f"This provider answered {status} and mentioned a missing item: the provider failed, and "
        f"{target} may also not exist. Check the {'path or id' if accepts_id else 'path'}, and "
        "make the same call once more. If it fails again, tell the user that the provider failed."
    )


def _is_bare_404(error: OnedataApiError) -> bool:
    return _status(error) == 404 and not _is_not_found(error)


def _rejects_the_id(error: OnedataApiError) -> bool:
    """A 400 about the id itself (`badValueIdentifier`, or a bad value whose key is `id`), not
    about another input such as an unknown attribute name, which passes on unchanged."""
    if _status(error) != 400:
        return False
    body_error = error.body.get("error")
    details = body_error.get("details") if isinstance(body_error, dict) else None
    key = details.get("key") if isinstance(details, dict) else None
    return error.error_id == "badValueIdentifier" or (
        (error.error_id or "").startswith("badValue") and key == "id"
    )


async def _visible_spaces() -> str:
    """` Spaces this token sees at this provider: "a", "b".`, or "" (best effort)."""
    try:
        names = sorted(
            {s["name"] for s in await list_user_spaces() if isinstance(s.get("name"), str)}
        )
    except Exception:  # noqa: BLE001 - the hint is best effort
        return ""
    if not names:
        return ""
    return " Spaces this token sees at this provider: " + ", ".join(f'"{n}"' for n in names) + "."


def _bare_404_hint(target: str, what: str, *, accepts_id: bool = True) -> str:
    checked = "path or id" if accepts_id else "path"
    return (
        f"This provider answered 404 for {target} without saying why: {what}, its space may not "
        f"be supported by this provider, or the token may not see it. Check the {checked}. If it "
        "is right, tell the user that this provider does not find it, or does not show it to this "
        "token."
    )


def _id_under_a_directory_hint(path: str, action: str, *, accepts_id: bool) -> str:
    """What follows `Path "<path>" not found` when the path's last part has a file id's shape
    (`_starts_as_file_id`); "" otherwise. A model given a directory and the ids of files in it
    joined them, `/<space>/<dir>/<file id>`, drew the bare not-found, and gave up on files it
    could read (findings log M-51).

    It is added only after the lookup (read-only) found nothing at the path, never before it:
    a real file or directory whose name has an id's shape, which this server's own write tools
    create when given an absolute path, resolves and is acted on as any other (the external
    review of 2026-12-16, finding 1). The shape is the one that keeps such a value from being
    looked up as a name under an MCP root, so an ordinary name (`00000000000000000000.log`,
    `0000-0000-0000-0001.csv`, an MD5 sum) gets the bare answer as before. The part "is a file
    id" when it is a whole one (`_file_id_parts`), else it "looks like" one (a copy with digits
    dropped, which passed alone then draws the copy check).

    `accepts_id` false (create_file's parent, the space root, query_by_metadata's subtree, the
    flag-gated get_file_id): the caller takes a path only, so it is never told to pass the id;
    the hint names what the caller looked up, with its action (`create a file in` names the
    parent) (the review, finding 2)."""
    last = path.rstrip("/").rsplit("/", 1)[-1]
    if not last or not _starts_as_file_id(last):
        return ""
    core = re.sub(r"\s+", "", last.strip(_AROUND_AN_ID).rstrip(_AFTER_AN_ID).strip(_AROUND_AN_ID))
    what = "is a file id" if _file_id_parts(core) else "looks like a file id"
    if accepts_id:
        return (
            f". Its last part, {_shown_id(last)}, {what}, not a name: an id is not put under a "
            "directory. Pass the id by itself in place of the path, or give the real path, "
            "/<space_name>/<path>."
        )
    return (
        f", so this provider cannot {action} it. Its last part, {_shown_id(last)}, {what}, not a "
        "name, and this tool takes a path, not an id: give the real path."
    )


async def _file_error(
    error: OnedataApiError,
    file_id_or_path: str,
    action: str,
    *,
    lookup: bool = False,
    copied_id: bool = False,
    accepts_id: bool = True,
) -> Exception:
    """What a failed call on a file or directory tells the caller, from what this provider
    established; the error itself when there is nothing to add. A hint is followed by Onedata's
    own message. Specific diagnoses need distinguishing evidence: a 403 or an access errno, a
    structured not-found, `spaceNotSupportedBy`, an `enotdir` while resolving a path, an id
    rejected as such. A bare 404 gets the possible causes, not one of them. `lookup`: the error
    came from resolving the path. `copied_id`: the caller typed the id from an earlier answer.
    Such an id passed `_require_complete_id`, so it is one Onedata wrote, but it may be another
    file's: for an id, a 403, `spaceNotSupportedBy` or a structured not-found (M-50) gives the
    provider's refusal first and then, as a condition, what to do if it is not the file meant (a
    path keeps the diagnoses above). `accepts_id` false: the caller takes a path or a space only,
    so no advice mentions an id. A failed lookup is never said to have rejected an id: it was
    given a path (the external review of 2026-12-15)."""
    target = _target(file_id_or_path)
    copied = copied_id and not lookup and not file_id_or_path.startswith("/")
    if _is_forbidden(error) and copied:
        hint = (
            f"Not allowed to {action} {target}: the token has no access to it. {_NOT_THE_FILE}"
            f"{await _id_space_note(file_id_or_path, list_spaces=False)}"
        )
    elif _is_forbidden(error):
        hint = (
            f"Not allowed to {action} {target}: the token has no access to it. Calling again "
            "will not help: tell the user that this access is missing."
        )
    elif _is_client_error(error) and error.error_id == "spaceNotSupportedBy" and copied:
        hint = (
            f"This provider does not support the space of {target}, so it cannot {action} it "
            f"here; the space may still exist. {_NOT_THE_FILE}"
            f"{await _id_space_note(file_id_or_path, list_spaces=True)}"
        )
        return _with_hint(hint, error, OnedataSpaceNotSupportedError)
    elif _is_client_error(error) and error.error_id == "spaceNotSupportedBy":
        hint = (
            f"This provider does not support the space of {target}, so it cannot {action} it "
            f"here; the space may still exist.{await _visible_spaces()}"
        )
        return _with_hint(hint, error, OnedataSpaceNotSupportedError)
    elif lookup and _errno_is(error, "enotdir"):
        hint = (
            f"A component of {target} before its last part is not a directory, so this provider "
            "cannot resolve the path."
        )
        with contextlib.suppress(Exception):  # then it is not said which
            if file := await _wait_for(_file_on_the_way(file_id_or_path), MISCOPY_TIMEOUT_S):
                hint = (
                    f"{_shown(file)} is a regular file, not a directory, so this provider cannot "
                    f"resolve {target}."
                )
    elif lookup and _is_not_found(error):
        return FileNotFoundError(
            f'Path "{file_id_or_path}" not found'
            f"{_id_under_a_directory_hint(file_id_or_path, action, accepts_id=accepts_id)}"
        )
    elif _is_not_found(error) and copied:
        # M-50: the id passed `_require_complete_id`, so it is one Onedata wrote; it is not
        # called "not a file id", and the copy is a condition after the refusal.
        hint = (
            f"This provider reports nothing at {target}: it may have been deleted. {_NOT_THE_FILE}"
        )
    elif _is_not_found(error):
        hint = (
            f"This provider reports nothing at {target}: it may have been deleted, or the value "
            f"is not a file id. {_HOW_TO_NAME_A_FILE}"
        )
    elif not lookup and _rejects_the_id(error):
        hint = f"This provider rejected {target} as a file id. {_HOW_TO_NAME_A_FILE}"
    elif _is_bare_404(error):
        hint = _bare_404_hint(target, "it may not exist", accepts_id=accepts_id)
    elif _is_unconfirmed_not_found(error):
        hint = _unconfirmed_hint(target, error, accepts_id=accepts_id)
    else:
        return error
    return _with_hint(hint, error)


MISCOPY_TIMEOUT_S = 5.0  # for all the requests of one look


async def _file_on_the_way(path: str) -> str | None:
    """The regular file that a path goes on behind, as `/s/readme.txt` in `/s/readme.txt/a.dat`
    (M-226): from the last part but one up, the first that this provider resolves. None when that is
    not a regular file, or cannot be told."""
    parts = [part for part in path.split("/") if part]
    for depth in range(len(parts) - 1, 1, -1):
        upper = "/" + "/".join(parts[:depth])
        try:
            response = await request(
                get_oneprovider_config(), "POST", f"/lookup-file-id/{quote(upper, safe='')}"
            )
        except OnedataApiError as e:
            if not _errno_is(e, "enotdir"):
                return None
        else:
            return upper if await _kind_of(response["body"]["fileId"]) == "REG" else None
    return None


async def _miscopied_directory(path: str) -> str:
    """What follows `Path "<path>" not found` when a directory on the way was miscopied by a
    letter or two (`names.miscopied_name`): the directory that exists, the part it does not have,
    and the closest name in it; "" otherwise, and when anything fails (M-125).

    Never for the path's last part: shown the name of another file, models read it or put a rule
    on it, some without a word (design/40). Looked for under the space and under the first
    directory in it, by at most two lookups and one listing, which must be the whole directory."""
    parts = [part for part in path.split("/") if part]
    for depth in (2, 1):
        if len(parts) < depth + 2:
            continue
        parent, missing = "/" + "/".join(parts[:depth]), parts[depth]
        try:
            parent_id = await get_file_id(parent)
        except FileNotFoundError:
            continue
        asked = {"limit": ONLY_PAGE, "offset": 0, "attributes": ["name", "type"]}
        page = await _children_page(parent_id, parent, asked, token=None)
        kinds = {entry["name"]: entry["type"] for entry in page["children"]}
        if page.get("isLast") is not True or missing in kinds:
            return ""
        near = miscopied_name(missing, [name for name, kind in kinds.items() if kind == "DIR"])
        if near is None:
            return ""
        return f'. "{parent}" exists and has no "{missing}"; the closest name in it is "{near}".'
    return ""


async def _only_directly_in_the_space(path: str) -> str:
    """What follows `Path "/<space>/<name>" not found`: that only the space's own entries were
    looked at, and the form of a path in a directory (M-109); "" for any other path. Ministral left
    out the directory its task named and reported that the file is not there.

    It names no file or directory: told which directory holds a file of that name, models took it
    where the user meant one that is not there (design/42). One lookup, of the space, since
    Onedata's answer is the same for a space that is not there."""
    parts = [part for part in path.split("/") if part]
    if len(parts) != 2:
        return ""
    space, name = parts
    await get_file_id(f"/{space}")
    return (
        f'. Only what is directly in "/{space}" was looked at. If your task names a directory, '
        f'give the path in it: "/{space}/<directory>/{name}".'
    )


# What a path that ends in `/*` may have meant, by what the tool was to do with it; for any other,
# that the directory is one thing.
_STAR_MEANT = {
    "free the storage of": " For every file in the directory, call again with "
    'file_id_or_path="{directory}".',
    "delete": ' Deleting "{directory}" would take the directory away too; to keep it, delete what '
    "is in it one by one.",
}


async def _no_pattern(path: str, action: str) -> str:
    """What follows `Path "<directory>/*" not found`: that a path is no pattern, and the directory
    itself; "" for a path without a star in its last part (M-211). Small models gave up at the bare
    refusal. The star is not read as the directory: with `delete_file` it may mean what is in it,
    and not itself. One lookup, of the directory."""
    directory, _, last = path.rpartition("/")
    if "*" not in last or not directory:
        return ""
    try:
        await get_file_id(directory)
    except FileNotFoundError:
        return ""
    said = '. A path names one file or one directory, and "*" is no pattern here.'
    if last != "*":  # M-217: `img_*.raw`; the listing takes the part before the star
        begins = last.partition("*")[0]
        if begins and await tool_call.offers("list_files_recursively"):
            call = f'list_files_recursively(parent_id_or_path="{directory}", prefix="{begins}")'
            return f'{said} The files whose names begin with "{begins}" are listed by {call}.'
        return f'{said} The directory is "{directory}".'
    meant = _STAR_MEANT.get(action, "").format(directory=directory)
    return f"{said}{meant}" + ("" if meant else f' The directory itself is "{directory}".')


async def _where_else(path: str, action: str, *, near: bool, existing: bool) -> str:
    """The one hint after `Path "<path>" not found`: M-211's, or else M-125's, or else M-109's."""
    if existing and (star := await _no_pattern(path, action)):
        return star
    closest = await _miscopied_directory(path) if near else ""
    return closest or (await _only_directly_in_the_space(path) if existing else "")


def _with_hint(
    hint: str, error: OnedataApiError, cls: type[OnedataApiError] = OnedataApiError
) -> OnedataApiError:
    """The hint first, then Onedata's own message. `cls` is OnedataSpaceNotSupportedError for a
    `spaceNotSupportedBy`, which the callers that catch an invalid space still catch."""
    return cls(f"{hint} [{error}]", response=error.response)


MOST_NAMED = 10  # of the attribute names that a refusal names


def _attribute_refusal(error: OnedataApiError, asked: Iterable[str] = ()) -> OnedataApiError | None:
    """Onedata's `400 badValueNotAllowed` about `attributes` as a short error with the names of
    `asked` that it does not allow (M-248) and its own list of the allowed ones (M-82); None for any
    other error."""
    if error.error_id != "badValueNotAllowed":
        return None
    details = error.body["error"].get("details")
    if not isinstance(details, dict) or details.get("key") != "attributes":
        return None
    allowed = details.get("allowed")
    if not isinstance(allowed, list) or not allowed or not all(isinstance(a, str) for a in allowed):
        return None
    # Onedata says which names it allows and not which it refused; `xattr.<name>` is its own form
    unknown = [a for a in dict.fromkeys(asked) if a not in allowed and not a.startswith("xattr.")]
    if not unknown:
        said = "Onedata refused an attribute name."
    else:
        shown = ", ".join(repr(a[:80]) for a in unknown[:MOST_NAMED])
        more = f" and {len(unknown) - MOST_NAMED} more" if len(unknown) > MOST_NAMED else ""
        what = "attribute" if len(unknown) == 1 else "attributes"
        said = f"Onedata knows no {what} {shown}{more}."
    message = f"{said} The names it allows are: {', '.join(allowed)}."
    return OnedataApiError(message, response=error.response)


async def get_file_id(
    path: str,
    action: str = "resolve",
    *,
    accepts_id: bool = False,
    near: bool = False,
    existing: bool = False,
) -> str:
    """The file id of `path` at this provider (`POST /lookup-file-id/{path}`): the one path
    resolver of every tool (issue #33). A path given without its leading '/' is looked up with
    one, and named with it in an error.

    A failure is mapped by `_file_error` from what this provider established, `action` saying
    what the caller meant to do with the path (`list`, `read the attributes of`): a structured
    not-found on a 4xx is `Path "..." not found` (a FileNotFoundError); `spaceNotSupportedBy` on a
    4xx says that this provider does not support the space and that the space may still exist; a
    bare 404 gets its possible causes; a 5xx that mentions a missing item gets the uncertain hint,
    never "not found". Each hint is followed by Onedata's own message. Before #33, the resolver
    the stable tools shared read `spaceNotSupportedBy` on any status as a missing space and a 5xx
    `enoent` as not found.

    `accepts_id`: the caller also takes a file id where it took this path, so the advice may
    mention one. It takes a path, so by default it does not (create_file, create_directory, the
    readiness tools, the metadata query); `_file_id_for` sets it for the tools that take either.

    `near`: a not-found may name the directory that was miscopied (`_miscopied_directory`). Set
    for a path a model gave a tool that only reads (its `readOnlyHint`): a hint must not move a
    write into another directory (design/40; a test holds every tool to its annotation).

    `existing`: a model's path to something that should be there, not to what a call is about to
    make, for a tool that reads or writes: a not-found directly under a space says that only the
    space's own entries were looked at (`_only_directly_in_the_space`), and one that ends in `/*`
    that it is no pattern (`_no_pattern`)."""
    normalized = path if path.startswith("/") else f"/{path}"
    try:
        response = await request(
            get_oneprovider_config(), "POST", f"/lookup-file-id/{quote(normalized, safe='')}"
        )
    except OnedataApiError as e:
        logger.debug(f"Error getting file id for path {path}: {e}")
        replacement = await _file_error(e, normalized, action, lookup=True, accepts_id=accepts_id)
        if replacement is e:
            raise
        bare = str(replacement) == f'Path "{normalized}" not found'  # no hint of its own
        if bare and (near or existing):
            with contextlib.suppress(Exception):  # then the answer stays as it is
                hint = _where_else(normalized, action, near=near, existing=existing)
                replacement = FileNotFoundError(
                    f"{replacement}{await _wait_for(hint, MISCOPY_TIMEOUT_S)}"
                )
        raise replacement from e
    return response["body"]["fileId"]


async def _file_id_for(
    file_id_or_path: str,
    action: str,
    *,
    copied_id: bool = False,
    accepts_id: bool = True,
    near: bool = True,
) -> str:
    """The file id to act on: a path resolved with `get_file_id`; an id as given, refused first
    when `copied_id` and it cannot be whole (`_require_complete_id`). `copied_id` is set by the
    MCP tools, whose id a model copied from an earlier answer; the API functions' other callers
    (readiness, metadata queries, the benchmark) pass ids that came from Onedata. `accepts_id`
    false: the caller takes a path (`get_file_id`). A path is a model's own copy too, so with
    `copied_id` a not-found may name the directory it miscopied; a tool that writes sets `near`
    false."""
    if file_id_or_path.startswith("/"):
        return await get_file_id(
            file_id_or_path,
            action,
            accepts_id=accepts_id,
            near=near and copied_id,
            existing=copied_id,
        )
    if copied_id:
        _require_complete_id(file_id_or_path)
    return file_id_or_path


async def get_file_attributes(
    file_id_or_path: str,
    *,
    attributes: Iterable[str] | None = DEFAULT_FILE_ATTRIBUTE_KEYS,
    copied_id: bool = False,
) -> dict[str, Any]:
    """The attributes of a file or directory, given by path or id.

    Without `attributes` (or with an empty list), the default set is asked for. A deprecated
    attribute name is refused with its new name; a failure is raised with what this provider
    established about it (`_file_error`), followed by Onedata's own message.

    `copied_id` is set by the MCP tool, whose id a model copied from an earlier answer: an id
    that Onedata's encoder could not have written is then refused before any request, and a
    refusal of an id says what to do if it is not the file meant. A path's id, from the lookup,
    is not checked as a copy. download_file passes its own MCP tool's `copied_id` on; readiness
    passes ids that came from Onedata and keeps its handling."""
    config = get_oneprovider_config()
    requested_attributes = tuple[str, ...](attributes or DEFAULT_FILE_ATTRIBUTE_KEYS)
    _reject_deprecated_attributes(requested_attributes)

    action = "read the attributes of"
    file_id = await _file_id_for(file_id_or_path, action, copied_id=copied_id)
    try:
        response = await request(
            config,
            "GET",
            f"/data/{_file_id_segment(file_id)}",
            json_body={"attributes": list(requested_attributes)},
        )
    except OnedataApiError as e:
        if refused := _attribute_refusal(e, requested_attributes):
            raise refused from e
        replacement = await _file_error(e, file_id_or_path, action, copied_id=copied_id)
        if replacement is e:
            raise
        raise replacement from e
    logger.debug(f"Fetched file attributes for file {file_id_or_path}: {response['body']}")
    return response["body"]


# --- list_children's `only` (M-120, design/34) --------------------------------------------------
# The server reads the directory's pages itself and answers with the entries of one type, so that a
# long directory takes one call. Bounded by count and time, and "none" is never said of entries it
# did not read (as list_space_transfers' `file`, M-77).
Only = Literal["directories", "files"]
_ONLY_TYPES = {"directories": "DIR", "files": "REG"}
_ONLY_NAMES = {"directories": "Directories", "files": "Regular files"}
_KINDS = ("DIR", "REG", "SYMLNK")  # the types 25.0 gives an entry
ONLY_MAX_ENTRIES = 10_000  # entries one call reads
ONLY_BUDGET_S = 30.0  # and for how long, every page request bounded by what is left
# 25.0 took 7 to 9 s for a page of 1,000 on a loaded host, 0.9 s for 100: the client gives up at 5 s
ONLY_PAGE = 200
_ONLY_FROM_THE_START = (
    "With only, leave token and offset out: the directory is read from its start."
)

# One clock and one timer, so tests can run a whole read on a fake clock.
_monotonic = time.monotonic
_wait_for = asyncio.wait_for


async def list_children(
    parent_id_or_path: str,
    *,
    attributes: Iterable[str] | None = DEFAULT_FILE_ATTRIBUTE_KEYS,
    limit: int,
    offset: int,
    token: str | None = None,
    only: Only | None = None,
) -> dict[str, Any]:
    """One page of a directory's entries, given by path or id.

    `token` (a previous page's `nextPageToken`) and `offset` are exclusive: the swagger says
    `offset` "cannot be provided alongside the `token` parameter", so with a token no offset is
    sent, and a non-zero offset with a token is refused. A failure is raised with what this
    provider established about it (`_file_error`; not a directory), followed by Onedata's own
    message. 25.0 lists a regular file as its own only entry instead of failing, as `ls` does; that
    first page says so (`_lists_itself`, M-226). An id that Onedata's encoder could not have written
    is refused before any request, and a 403 or `spaceNotSupportedBy` for an id says what to do
    if it is not the directory meant. When `isLast` is false the answer says so in `more`, with
    what the page holds (`_more_note`).

    With `only`, the server reads the directory itself and answers with the entries of that type
    (`_entries_of_type`): `limit` caps the list, and no `token` or `offset` is taken."""
    requested_attributes = tuple[str, ...](attributes or DEFAULT_FILE_ATTRIBUTE_KEYS)
    _reject_deprecated_attributes(requested_attributes)
    if only is not None:
        if only not in _ONLY_TYPES:
            raise ValueError(f'only must be "directories" or "files", not {_shown(only)}.')
        if token is not None or offset:
            raise ValueError(_ONLY_FROM_THE_START)
    elif token is not None and offset:
        raise ValueError(
            "Pass token or offset, not both: token continues after the page it came with, "
            "offset counts entries from the start of the directory."
        )
    # `only` and a page's counts go by the type: always asked for, and given back, since names
    # alone do not say which are directories (M-146), as get_file_attributes gives the name (M-33).
    # So is the name: without it an entry does not say which one it is (M-158)
    added = [key for key in ("type", "name") if key not in requested_attributes]
    request_body: dict[str, Any] = {
        "limit": limit,
        "attributes": [*requested_attributes, *added],
    }
    if token is not None:
        request_body["token"] = token
    elif only is None:
        request_body["offset"] = offset

    parent_id = await _file_id_for(parent_id_or_path, "list", copied_id=True)
    if only is None:
        body = await _children_page(parent_id, parent_id_or_path, request_body, token=token)
        body = last_page_without_token(body)
        first = token is None and not offset
        if first and await _lists_itself(body, parent_id, parent_id_or_path):
            body["note"] = await _the_file_itself(parent_id_or_path)
        else:
            body = _more_note(body)
    else:
        body = await _entries_of_type(
            only, parent_id, parent_id_or_path, request_body["attributes"], limit
        )
    return _strip_deprecated_fields_in_list(body, "children")


async def _children_page(
    parent_id: str,
    parent_id_or_path: str,
    request_body: dict[str, Any],
    *,
    token: str | None,
) -> Any:
    """One listing request of `list_children`, its errors mapped. `token` is the caller's own: a
    failure on a token of `only`'s read draws no hint about page tokens."""
    try:
        response = await request(
            get_oneprovider_config(),
            "GET",
            f"/data/{_file_id_segment(parent_id)}/children",
            json_body=request_body,
        )
    except OnedataApiError as e:
        if _errno_is(e, "enotdir"):  # the target itself resolved, and is not a directory
            hint = (
                f"The {_target(parent_id_or_path)} is not a directory: only a directory has "
                "entries to list."
            )
            raise _with_hint(hint, e) from e
        if token is not None and _errno_is(e, "eagain"):
            # 25.0 gives a last page a nextPageToken beside `isLast: true`, and answers that
            # token, sent back, with 400 eagain (M-53; GLM LCi #6). This call cannot see the
            # previous page, and eagain alone does not say why, so the hint is conditional.
            raise _with_hint(_LAST_PAGE_TOKEN, e) from e
        status = (e.response or {}).get("status_code") if isinstance(e.response, dict) else None
        if token is not None and isinstance(status, int) and status >= 500:
            # Onedata 25.0 answers a made-up, cut or stale page token with a 500.
            raise _with_hint(failed_on_token(request_body["limit"], LISTING_MOST), e) from e
        if refused := _attribute_refusal(e, request_body.get("attributes") or ()):
            raise refused from e
        replacement = await _file_error(e, parent_id_or_path, "list", copied_id=True)
        if replacement is e:
            raise
        raise replacement from e
    return response["body"]


_NOT_WHAT_IS_IN_IT = ": this is the file itself, not a list of what is in it"


async def _the_file_itself(file_id_or_path: str) -> str:
    """The note on the listing of a regular file, which is the file itself (M-226).

    Told and not refused, as `ls` does: to a refusal, in four wordings, Ministral answered "is there
    such a file?" with "No. It is a file, not a directory", and so did Gemma E4B to three of them
    (design/67)."""
    given = "path" if file_id_or_path.startswith("/") else "id"
    return (
        f"The {given} given is a regular file, not a directory{_NOT_WHAT_IS_IN_IT}."
        f"{await _how_to_read(file_id_or_path)}"
    )


async def _how_to_read(file_id_or_path: str) -> str:
    """What is said of a regular file given where a directory has to be (M-226), with a space before
    it: the call for its content, and the tool for its size and times; each where it is offered."""
    call = call_shown({"file_id_or_path": file_id_or_path})
    said = []
    if call and await tool_call.offers("download_file"):
        said.append(f"download_file({call}) gives its content")
    if await tool_call.offers("get_file_attributes"):
        said.append("get_file_attributes gives its size and times")
    return f" {', and '.join(said)}." if said else ""


async def told_as_a_file(listed: Any, parent_id_or_path: str) -> bool:
    """Whether a recursive listing is that of a regular file, which it then says (M-226). Onedata
    25.0 lists the file itself, with the path ".", which became ".../readme.txt/." once the target
    stood before it, a path that no tool takes. No file under a directory has the path "."."""
    files = listed.get("files") if isinstance(listed, dict) else None
    if not isinstance(files, list) or len(files) != 1 or not isinstance(files[0], dict):
        return False
    if files[0].get("path") != ".":
        return False
    by_path = parent_id_or_path.startswith("/")
    files[0]["path"] = parent_id_or_path.rstrip("/") if by_path else files[0].get("name", ".")
    listed["note"] = await _the_file_itself(parent_id_or_path)
    return True


async def _entries_of_type(
    only: Only,
    parent_id: str,
    parent_id_or_path: str,
    attributes: list[str],
    limit: int,
) -> dict[str, Any]:
    """`list_children`'s `only`: the directory read page by page, within ONLY_MAX_ENTRIES and
    ONLY_BUDGET_S, and the entries of that type among those read, at most `limit` of them. A read
    that stops early says so (`allEntriesRead`, and the `note`); a page that fails is an error
    that says how far the read got. A regular file, which lists itself, is a file and no directory,
    and the note says what it is (M-226)."""

    async def first_page(body: dict[str, Any]) -> tuple[Any, bool]:
        page = await _children_page(parent_id, parent_id_or_path, body, token=None)
        return page, await _lists_itself(page, parent_id, parent_id_or_path)

    deadline = _monotonic() + ONLY_BUDGET_S
    kinds: Counter[Any] = Counter()  # the type of every entry read
    matches: list[Any] = []
    token: str | None = None
    seen_tokens: set[str] = set()
    whole = False
    while (read := kinds.total()) < ONLY_MAX_ENTRIES and (left := deadline - _monotonic()) > 0:
        request_body: dict[str, Any] = {
            "limit": min(ONLY_PAGE, ONLY_MAX_ENTRIES - read),
            "attributes": attributes,
        }
        if token is not None:
            request_body["token"] = token
        try:
            if read:
                listed = _children_page(parent_id, parent_id_or_path, request_body, token=None)
                page, is_a_file = await _wait_for(listed, left), False
            else:
                page, is_a_file = await _wait_for(first_page(request_body), left)
        except TimeoutError:
            break
        except OnedataApiError as e:
            if not read:
                raise
            raise _with_hint(f"Reading the directory failed after {read} entries.", e) from e
        children = page.get("children") if isinstance(page, dict) else None
        if not isinstance(children, list):
            break
        if is_a_file:
            note = await _the_file_itself(parent_id_or_path)
            if only == "directories":
                note = note.replace(_NOT_WHAT_IS_IN_IT, " and has no directories in it")
                children = []
            return {
                "children": children,
                "count": len(children),
                "entriesRead": 1,
                "allEntriesRead": True,
                "note": note,
            }
        for child in children:
            kind = child.get("type") if isinstance(child, dict) else None
            kinds[kind] += 1
            if kind == _ONLY_TYPES[only] and len(matches) < limit:
                matches.append(child)
        if page.get("isLast") is True:
            whole = True
            break
        token = page.get("nextPageToken")
        if not token or token in seen_tokens:  # no way to read on
            break
        seen_tokens.add(token)
    note = _only_note(only, kinds, len(matches), whole)
    if whole and not matches and only == "files" and kinds["DIR"]:
        note += await _files_below(parent_id_or_path, kinds["DIR"])
    return {
        "children": matches,
        "count": kinds[_ONLY_TYPES[only]],
        "entriesRead": kinds.total(),
        "allEntriesRead": whole,
        "note": note,
    }


async def _files_below(directory: str, subdirectories: int) -> str:
    """What follows "Regular files …: none" where a directory holds only directories (M-216), with
    a space before it. "None" was read as "the directory is empty", also with the directories
    counted beside it; and Bielik made the call 142 times running, until it was shown the one that
    looks below."""
    held = _counted(subdirectories, "directory", "directories")
    were, them = ("was", "it") if subdirectories == 1 else ("were", "them")
    said = f" The directory is not empty: it holds {held}, which {were} not looked into."
    if await tool_call.offers("list_files_recursively"):
        call = f'list_files_recursively(parent_id_or_path="{directory}")'
        said += f" {call} lists the files in {them}."
    return said


def _counted(n: int, one: str, several: str) -> str:
    return f"{n} {one if n == 1 else several}"


# What an `only` listing leaves out: type, one, several. "Regular files among them: 3" of 4 entries
# was read as "the folder has no subdirectories".
_NOT_LISTED: dict[Only, tuple[str, str, str]] = {
    "files": ("DIR", "directory", "directories"),
    "directories": ("REG", "regular file", "regular files"),
}


def _only_note(only: Only, kinds: Counter[Any], shown: int, whole: bool) -> str:
    """What an `only` answer holds, in words: how much of the directory was read, how many
    entries of the type are among what was read, and what is not listed or not read."""
    count = kinds[_ONLY_TYPES[only]]
    if whole:
        sentences = [
            f"Read all of this directory's entries ({kinds.total()}). {_ONLY_NAMES[only]} among "
            f"them: {count or 'none'}."
        ]
    else:
        sentences = [
            f"Read {_counted(kinds.total(), 'entry', 'entries')} of the directory. "
            f"{_ONLY_NAMES[only]} among those: {count or 'none'}. The rest were not read (a call "
            f"reads at most {ONLY_MAX_ENTRIES} entries, for at most {ONLY_BUDGET_S:.0f} s), so "
            f"there may be {only} among them."
        ]
    if shown < count:
        sentences.append(
            f"Only the first {shown} are listed (`limit`); list without `only` to page through "
            "them all."
        )
    other, one, several = _NOT_LISTED[only]
    # not where `_files_below` says it: whole, only directories there, files asked for
    if kinds[other] and (count or not whole or only == "directories"):
        hidden = _counted(kinds[other], one, several)
        where = "in this directory" if whole else "among the entries read"
        sentences.append(f"Also {where}, not listed here: {hidden}.")
    if links := kinds["SYMLNK"]:
        sentences.append(
            f"Symbolic links, counted neither as directories nor as regular files: {links}."
        )
    if untyped := kinds.total() - sum(kinds[kind] for kind in _KINDS):
        sentences.append(
            f"No known type was given for {untyped} of the entries read, so {only} may be among "
            "them."
        )
    return " ".join(sentences)


LISTING_MOST = 100  # the largest `limit` of both listing tools
_MORE = "More entries follow: call again with token set to nextPageToken."
_FAILED_ON_TOKEN = (
    "The provider failed on this page token: it must be sent back exactly as the previous page's "
    "nextPageToken gave it"
)


def failed_on_token(limit: int, most: int) -> str:
    """What to do after a refused page token. M-206: told to start again without it, Ministral
    listed the subdirectories one by one, read the first page of each, and left the rest. A page as
    large as it may be (`most`) needs no token, or fewer."""
    if limit >= most:
        return f"{_FAILED_ON_TOKEN}, or left out to start again."
    return (
        f"{_FAILED_ON_TOKEN}. To go on without a token, make the same call without it and with "
        f"limit={most}: one page then holds up to {most}."
    )


# 25.0 answers a last page's token, sent back, with `400 posix eagain` (M-53).
_LAST_PAGE_TOKEN = (
    "The provider would not continue from this page token (eagain). A token sent back from a "
    "page that had isLast true is answered like this: if the previous page had isLast true, the "
    "listing had already ended there and there is nothing more to list. To start over, list "
    "again without a token."
)


def refused_the_token(error: OnedataApiError) -> bool:
    """Whether a listing that was sent a page token failed as on one it cannot read: 25.0 answers
    the recursive listing's with `400 einval`, another listing's with a 500."""
    status = (error.response or {}).get("status_code") if isinstance(error.response, dict) else None
    return _errno_is(error, "einval") or (isinstance(status, int) and status >= 500)


def last_page_without_token(body: Any) -> Any:
    """A last page (`isLast: true`) without its `nextPageToken`: 25.0 gives it one too, and
    models sent it back (M-53)."""
    if isinstance(body, dict) and body.get("isLast") is True and body.get("nextPageToken"):
        del body["nextPageToken"]
    return body


def _more_note(body: Any) -> Any:
    """While `isLast` is false, say it in the answer itself (`more`), where a model reads the
    page, not only in the tool's description: gate 4 had models stop at a page that said
    `isLast: false` and answer for the whole directory. Then what the page holds (M-120: the ten
    files of a first page were given as the subdirectories). Nothing is added to a last page, or
    to an answer that does not say."""
    if isinstance(body, dict) and body.get("isLast") is False:
        body["more"] = _MORE if body.get("nextPageToken") else "More entries follow."
        if holds := _page_holds(body.get("children")):
            body["more"] += f" {holds}"
    return body


def _page_holds(children: Any) -> str | None:
    """How many directories and files (and symbolic links, if any) a page's entries are; None
    unless every entry says its type, so that no count is of entries it does not know."""
    if not isinstance(children, list):
        return None
    kinds = Counter(c.get("type") if isinstance(c, dict) else None for c in children)
    if not kinds or not set(kinds) <= set(_KINDS):
        return None
    parts = [
        _counted(kinds["DIR"], "directory", "directories"),
        _counted(kinds["REG"], "file", "files"),
    ]
    if links := kinds["SYMLNK"]:
        parts.append(_counted(links, "symbolic link", "symbolic links"))
    return f"This page holds {', '.join(parts[:-1])} and {parts[-1]}."


async def _kind_of(file_id: str) -> str | None:
    """The `type` of the file with this id (REG, DIR or SYMLNK); None if it cannot be read, or
    if the id cannot be one path segment (`_file_id_segment`)."""
    try:
        response = await request(
            get_oneprovider_config(),
            "GET",
            f"/data/{_file_id_segment(file_id)}",
            json_body={"attributes": ["type"]},
        )
    except Exception:  # noqa: BLE001 - then nothing is said about what the target is
        return None
    body = response["body"]
    kind = body.get("type") if isinstance(body, dict) else None
    return kind if isinstance(kind, str) else None


def _canonical_path(path: str) -> str:
    """`path` without empty components, with `.` and `..` resolved: `/a//b/` is `/a/b`."""
    return posixpath.normpath("/" + "/".join(part for part in path.split("/") if part))


async def _lists_itself(body: Any, file_id: str, file_id_or_path: str) -> bool:
    """Onedata 25.0 does not refuse to list a regular file: it answers with the file itself as
    the only entry (measured live), which reads as "the directory holds a file of this name".
    True when this first page is that: exactly one entry, which is the target.

    A directory never lists itself, so when the target was given as a path and the entry has a
    `path`, the two decide it with no further request: equal, it is the file; different, it is a
    directory's own entry. Otherwise (the target was given as an id, or `path` was not asked
    for) a single entry of type REG is confirmed by reading the target's own type, one request;
    an entry of another type cannot be a regular file's own."""
    children = body.get("children") if isinstance(body, dict) else None
    if not isinstance(children, list) or len(children) != 1 or not isinstance(children[0], dict):
        return False
    entry = children[0]
    kind = entry.get("type")
    if isinstance(kind, str) and kind != "REG":
        return False
    path = entry.get("path")
    if file_id_or_path.startswith("/") and isinstance(path, str):
        return _canonical_path(path) == _canonical_path(file_id_or_path)
    return await _kind_of(file_id) == "REG"


async def list_files_recursively(
    parent_id_or_path: str,
    *,
    attributes: Iterable[str] | None = DEFAULT_FILE_ATTRIBUTE_KEYS,
    limit: int,
    token: str | None = None,
    prefix: str | None = None,
    start_after: str | None = None,
    copied_id: bool = False,
    accepts_id: bool = True,
    parent_id: str | None = None,
) -> dict[str, Any]:
    """One page of the files under a directory, at any depth (`_recursive_page`). Of a space's own
    listing, what lies in the trash is left out; a page of nothing else is passed over."""
    asked: dict[str, Any] = {
        "attributes": attributes,
        "limit": limit,
        "prefix": prefix,
        "copied_id": copied_id,
        "accepts_id": accepts_id,
        "parent_id": parent_id,
    }
    page = await _recursive_page(parent_id_or_path, token=token, start_after=start_after, **asked)
    of_a_space: bool | None = None
    seen = {token}
    while isinstance(page, dict) and any(map(_in_the_trash, page.get("files") or ())):
        if of_a_space is None:
            of_a_space = await _is_a_spaces_own(parent_id_or_path)
        if not of_a_space:
            break
        page["files"] = [f for f in page["files"] if not _in_the_trash(f)]
        following = page.get("nextPageToken")
        if page["files"] or not following or following in seen:
            break
        seen.add(following)
        page = await _recursive_page(parent_id_or_path, token=following, **asked)
    return page


async def _recursive_page(
    parent_id_or_path: str,
    *,
    attributes: Iterable[str] | None = DEFAULT_FILE_ATTRIBUTE_KEYS,
    limit: int,
    token: str | None = None,
    start_after: str | None = None,
    prefix: str | None = None,
    copied_id: bool = False,
    accepts_id: bool = True,
    parent_id: str | None = None,
) -> dict[str, Any]:
    """One page of the files under a directory, at any depth, given by path or id.

    A path is resolved by `get_file_id`; `copied_id` (set by the MCP tool) refuses first an id
    that Onedata's encoder could not have written (`_require_complete_id`). A
    `spaceNotSupportedBy` of the listing itself says that this provider does not support the
    space, which may still exist (`_file_error`); every other failure of the listing passes on
    as Onedata gave it. `accepts_id` false: the caller took a path only (the metadata query), so
    no advice mentions an id. `parent_id`: the directory's id, when the caller has resolved it
    already (`listing_parent_id`), so that several listings of one call list one directory with
    one lookup; errors still name `parent_id_or_path`."""
    config = get_oneprovider_config()
    # deprecated names are refused before any request, the path's lookup included
    requested_attributes = tuple[str, ...](attributes or DEFAULT_FILE_ATTRIBUTE_KEYS)
    _reject_deprecated_attributes(requested_attributes)
    if parent_id is None:
        parent_id = await _file_id_for(
            parent_id_or_path, "list", copied_id=copied_id, accepts_id=accepts_id
        )
    parent_segment = _file_id_segment(parent_id)
    request_body: dict[str, Any] = {"limit": limit}
    if token is not None:
        request_body["token"] = token
    if start_after is not None:
        request_body["start_after"] = start_after
    if prefix is not None:
        request_body["prefix"] = prefix
    if requested_attributes:
        request_body["attributes"] = list(requested_attributes)

    try:
        response = await request(
            config,
            "GET",
            f"/data/{parent_segment}/files",
            json_body=request_body,
        )
    except OnedataApiError as e:
        if refused := _attribute_refusal(e, requested_attributes):
            raise refused from e
        if _is_client_error(e) and e.error_id == "spaceNotSupportedBy":
            # Read as the file tools read it, not as a missing space (issue #33).
            raise await _file_error(
                e, parent_id_or_path, "list", copied_id=copied_id, accepts_id=accepts_id
            ) from e
        if token is not None and refused_the_token(e):  # M-199: Onedata's JSON alone, before
            raise _with_hint(failed_on_token(limit, LISTING_MOST), e) from e
        raise
    # a last page without its token (M-53), as list_children's
    return last_page_without_token(_strip_deprecated_fields_in_list(response["body"], "files"))


TRASH = ".mcp-trash"  # delete_file's, at the root of each space (`trash`, design/69)


def _in_the_trash(entry: Any) -> bool:
    """Whether an entry of a space's own listing, whose paths are relative, lies in the trash."""
    return isinstance(entry, dict) and str(entry.get("path")).lstrip("/").startswith(f"{TRASH}/")


async def _is_a_spaces_own(file_id_or_path: str) -> bool:
    """Whether what is listed is a space's own directory; False when that cannot be told."""
    path = file_id_or_path
    if not path.startswith("/"):
        try:
            path = str((await get_file_attributes(path, attributes=("path",))).get("path"))
        except Exception:  # noqa: BLE001 - then nothing is left out
            return False
    return "/" not in path.strip("/")


async def listing_parent_id(
    parent_id_or_path: str,
    *,
    attributes: Iterable[str] | None = DEFAULT_FILE_ATTRIBUTE_KEYS,
    copied_id: bool = False,
) -> str:
    """The id of the directory `list_files_recursively` would list, its attribute names checked
    first as the listing checks them (before any request): for a caller that lists one directory
    more than once in one call (the `prefix` of M-12, design/25), one lookup for every listing,
    so that they cannot list two directories if the path changes between them."""
    requested_attributes = tuple[str, ...](attributes or DEFAULT_FILE_ATTRIBUTE_KEYS)
    _reject_deprecated_attributes(requested_attributes)
    return await _file_id_for(parent_id_or_path, "list", copied_id=copied_id)


async def download_file(file_id_or_path: str, *, copied_id: bool = False) -> bytes:
    """Return raw file content as bytes (legacy single-return form)."""
    content, _ = await download_file_with_meta(file_id_or_path, copied_id=copied_id)
    return content


async def download_file_with_meta(
    file_id_or_path: str, *, copied_id: bool = False, about: dict[str, str] | None = None
) -> tuple[bytes, str | None]:
    """Return ``(raw_bytes, content_type_or_None)``.

    Used by the MCP wrapper (M-10) to surface ``content_type`` alongside
    the body without forcing every caller of ``download_file`` to handle
    the tuple form. ``content_type`` is the upstream HTTP
    ``Content-Type`` header verbatim, or ``None`` if absent.

    A path is resolved by `get_file_id`, and again by the attributes read below; `copied_id`
    (set by the MCP tool) refuses first an id that cannot be whole (`_require_complete_id`), and
    the attributes read gets it too, so its errors for an id read the id as the copy check did
    (M-50): never "not a file id" for an id the check let through. `about`, where given, gets the
    file's `path` as that read has it.
    """
    response = await _content(file_id_or_path, copied_id=copied_id, about=about)
    return response.content, response.headers.get("Content-Type")


async def read_start_of_file(
    file_id_or_path: str,
    first_bytes: int,
    *,
    copied_id: bool = False,
    about: dict[str, str] | None = None,
) -> tuple[bytes, int]:
    """The first `first_bytes` bytes of a file, or more, and how many it has in all (M-159). A file
    with no more than that is read whole. The refusals are download_file's, its 5 MB among them."""
    response = await _content(
        file_id_or_path, copied_id=copied_id, first_bytes=first_bytes, about=about
    )
    return response.content, _size_told(response) or len(response.content)


DOWNLOAD_MAX_BYTES = 5 * 1024 * 1024
_FROM_THE_START = re.compile(r"bytes 0-(\d+)/(\d+)")


def _size_told(response: httpx.Response) -> int | None:
    """The size of the whole file as an answer with its first bytes tells it, None where the answer
    is not such a part, or does not tell."""
    told = _FROM_THE_START.fullmatch(response.headers.get("Content-Range", ""))
    if response.status_code != 206 or told is None or int(told[1]) + 1 != len(response.content):
        return None
    return int(told[2])


async def _content(
    file_id_or_path: str,
    *,
    copied_id: bool,
    first_bytes: int | None = None,
    about: dict[str, str] | None = None,
) -> httpx.Response:
    """The answer with a file's content, or, given `first_bytes`, with that many bytes from its
    start where it is larger. A provider may send the whole file all the same."""
    config = get_oneprovider_config()
    file_id = await _file_id_for(file_id_or_path, "download", copied_id=copied_id)
    file_segment = _file_id_segment(file_id)  # before the attributes request below

    file_attributes = await get_file_attributes(file_id_or_path, copied_id=copied_id)
    if about is not None and (path := file_attributes.get("path")):
        about["path"] = str(path)  # asked for with the rest: no request of its own (M-239)
    if file_attributes["type"] == "DIR":
        raise ValueError(
            f"{_shown(file_id_or_path)} is a directory, and this tool reads one file. Give the "
            "path of a file in it."
        )

    if file_attributes["size"] > DOWNLOAD_MAX_BYTES:
        # Without the last two sentences: copy_file's bare refusal had models write a stand-in for
        # the file (design/39).
        raise ValueError(
            f"{_shown(file_id_or_path)} is {file_attributes['size']} bytes, over this tool's limit "
            f"of {DOWNLOAD_MAX_BYTES}, so its content was not read. Tell the user so. Do not write "
            "another file in its place."
        )

    headers = dict(config.auth_headers)
    headers["Accept"] = "*/*"
    headers.pop("Content-Type", None)

    content_path = f"/data/{file_segment}/content"

    async def read(part: dict[str, str]) -> httpx.Response:
        async with httpx.AsyncClient(
            base_url=config.base_url, headers={**headers, **part}, verify=config.verify_ssl
        ) as client:
            return await client.get(content_path)

    in_part = first_bytes is not None and file_attributes["size"] > first_bytes
    try:
        part = {"Range": f"bytes=0-{first_bytes - 1}"} if in_part else {}
        response = await read_twice_if_unanswered("GET", content_path, lambda: read(part))
        # no such part (the file has shrunk), or one that does not say of how much: all of it
        if in_part and (
            response.status_code == 416
            or (response.status_code == 206 and _size_told(response) is None)
        ):
            response = await read_twice_if_unanswered("GET", content_path, lambda: read({}))
    except Exception as exc:
        # Same host-free answer as `request()`: no URL, address, port or library text.
        raise transport_failure(exc, config, "GET", content_path) from None

    if not 200 <= response.status_code < 300:  # a redirect is not file data either
        raise OnedataApiError(
            http_failure_message(
                config, "GET", content_path, response.status_code, decode_response_body(response)
            ),
            response={"status_code": response.status_code, "body": response.text},
        )
    return response


async def grep_file_content(
    file_id_or_path: str,
    pattern: str,
    *,
    copied_id: bool = False,
) -> str:

    content = await download_file(file_id_or_path, copied_id=copied_id)
    content_str = content.decode("utf-8", errors="replace")
    return "\n".join(line for line in content_str.splitlines() if pattern in line)


def _file_exists(path: str) -> str:
    return f"File {path} already exists, so nothing was written; this tool never overwrites."


# --- what is there after a lost answer (M-173, M-174, design/60) ---------------------------------


async def _id_at(path: str) -> str | None:
    """The file id of what is at `path`; None when this provider says that nothing is."""
    try:
        return await get_file_id(path)
    except FileNotFoundError:
        return None


async def _entry_with_content(path: str, data: bytes) -> Any:
    """What is at `path`: its id, type and size, and the content of a regular file of as many
    bytes as `data`: False where the provider asked does not hold it whole, since a read would bring
    it there; None where it is not read for its size. None in place of all four when nothing is."""
    file_id = await _id_at(path)
    if file_id is None:
        return None
    asked = ["type", "size", "isFullyReplicatedLocally"]
    there = await get_file_attributes(file_id, attributes=asked)
    size, held = there["size"], None
    if there["type"] == "REG" and size == len(data):
        if not data:
            held = data  # nothing to read
        elif there.get("isFullyReplicatedLocally") is not True:
            held = False
        elif size <= OWN_FILE_MAX_BYTES:
            held = await download_file(file_id)
    return file_id, there["type"], size, held


async def _file_after_lost_answer(
    error: OnedataApiError, path: str, data: bytes, send: lost_writes.Step
) -> str:
    """The new file's id, as an answered creation gives it, when the file is there with this
    content or was made now; else the error that says what was found."""
    shown = _shown(path)
    creating = lost_writes.Write(
        nothing="No file was created",
        seen=f"nothing was at {shown}",
        what="the file was created",
        then="Make the same call once more: this tool never overwrites. If it then says that the "
        "file already exists, this call most likely made it.",
    )

    async def there() -> Any:
        if not path.startswith("/"):  # `<directory id>/<name>`, which no lookup takes
            return lost_writes.UNKNOWN
        return await _entry_with_content(path, data) or lost_writes.NOT_MADE

    found = await lost_writes.settle(error, creating, there, send)
    if isinstance(found, lost_writes.Repeated):
        return found.answer
    file_id, kind, size, held = found
    if kind == "REG" and size == len(data) and held in (None, data):
        same = "exactly this content" if held is not None else "as many bytes as this content"
        lost_writes.made(error, f"the file is there, with {same}. Do not create it again.")
        return file_id
    what = _KINDS_SHOWN.get(kind, kind) if kind != "REG" else f"a file of {byte_count(size)}"
    if held is False:  # not compared: neither this call's file nor another's can be claimed
        raise lost_writes.told(
            error,
            f"It is not known whether this call created the file: {lost_writes.why(error)}. There "
            f"is {what} at {shown}; this provider does not hold it whole, so its content was not "
            "compared. This tool never overwrites: tell the user what is there.",
        ) from error
    raise lost_writes.told(
        error,
        f"The file was not created as asked: {lost_writes.why(error)}, and the server found "
        f"{what} at {shown} that does not hold this content ({byte_count(len(data))}). It was "
        "there before, or this call was cut short. This tool never overwrites: tell the user what "
        "is there.",
    ) from error


async def create_file(
    path: str, content: str, *, create_parents: bool = False, look: bool = False
) -> str:
    """Create a regular file; its id. A path that exists is a FileExistsError. `look`: after a lost
    answer, look whether the file is there (the MCP tool's)."""
    config = get_oneprovider_config()
    normalized = path.strip("/")
    params: dict[str, Any]

    if create_parents:
        if "/" not in normalized:
            raise ValueError(
                "path must be /<space_name>/<path_to_file> when create_parents is true"
            )
        space_name, relative_path = normalized.split("/", 1)
        if not relative_path:
            raise ValueError("path must include a file path under the space")
        # Refused before the lookup below: the HTTP client resolves `a/../b` to `b`.
        encoded_path = path_segments(relative_path, "path", hint=_HOW_TO_NAME_A_FILE_PATH)
        root_id = await get_file_id(f"/{space_name}", "create a file in")
        method, where = "PUT", f"/data/{_file_id_segment(root_id)}/path/{encoded_path}"
        params = {"create_parents": True}
    else:
        if "/" not in path:  # neither a path nor `<directory id>/<name>`: nothing to split
            raise ValueError(
                f"Paths must start with '/': use /<space_name>/<path_to_file> (got {_shown(path)})."
            )
        parent_path, file_name = path.rsplit("/", 1)
        parent_id = await _file_id_for(parent_path, "create a file in", accepts_id=False)
        method, where = "POST", f"/data/{_file_id_segment(parent_id)}/children"
        params = {"name": file_name, "type": "REG"}
    data = content.encode("utf-8")

    async def send() -> str:
        response = await request(
            config,
            method,
            where,
            params=params,
            body=data,
            additional_headers={"Content-Type": "application/octet-stream"},
            **lost_writes.patience(look),
        )
        return response["body"]["fileId"]

    try:
        return await send()
    except OnedataApiError as e:
        if e.errno == "eexist":
            raise FileExistsError(_file_exists(path)) from e
        if look and lost_writes.answer_lost(e):
            return await _file_after_lost_answer(e, path, data, send)
        logger.error(f"Error creating file {path}: {e}")
        raise


# --- create_file again, for a file that the same session has just made (M-130, design/42) --------
#
# A model that sees that its copy lost the last newline calls create_file again with the whole
# content, and Onedata refuses: the path exists. No other tool writes content. So the missing end is
# added, and nothing is ever replaced: only a file that this session made at this path with this
# tool, and only when all that it holds now is the beginning of the content sent. What is added goes
# behind it, by `PUT /data/{id}/content` with an offset, which does not truncate. So nothing that
# anybody wrote is lost, whoever made the second call: one connection can serve several callers. A
# write cut short leaves a beginning again, and the same call adds the rest.
#
# An input that allowed replacing was probed first: models set it unasked, for other people's files.
# Then the whole content was replaced where it was the session's own (the external review): two
# callers of one connection overwrote each other, and a write cut short left an empty file for good.
#
# All of it only with the small-model gate CompleteOwnFile on (design/49). Off, the default, a path
# that exists is refused whoever wrote the file, and nothing is ever written to a file that exists.
OWN_FILE_MAX_BYTES = 1_000_000  # read back and compared; the longest second write stored has 516
COMPLETE_TIMEOUT_S = 30.0
_MADE, _READ, _READ_BUT_NEWLINE = "made", "read", "read, but its last newline"  # memory's kinds
_WRITTEN = "written"  # by a made file's id, the hash of the content written
_AIMED = Guard("aimed at")  # a path, or the id there, that a call was to make, copy or move to
_being_completed: set[str] = set()  # ids of the files that a call is adding to now


def remember_made(memory: SessionMemory | None, path: str, file_id: str) -> None:
    """This session made the file at `path` with create_file, just now."""
    if memory is not None:
        memory.put(_MADE, path.strip("/"), file_id, _monotonic())


def remember_written(memory: SessionMemory | None, file_id: str, data: bytes) -> None:
    """A file that this session made holds `data` since its last create_file."""
    if memory is not None:
        memory.put(_WRITTEN, file_id, hashlib.sha256(data).digest(), _monotonic())


# --- create_file on a path that exists (M-177, design/60) ----------------------------------------
#
# Told only that the file exists, models went on with somebody else's file: they set the metadata of
# their task on it. Told that it is not theirs and to leave it, most stop and tell the user. So who
# made it has to be known: the session remembers what it made, and what its calls aimed at whatever
# came of them, since a call without an answer may have made it, and copy_file and move_file put
# files at paths too.


@contextlib.contextmanager
def aims_at(memory: SessionMemory | None, path: str) -> Iterator[Callable[[str], None]]:
    """For a call that puts something at `path`: it is remembered, unless the call was refused
    before it sent anything or because something is there already. Gives a function that also
    remembers the id of what was put there."""

    def remember(key: str) -> None:
        if memory is not None:
            memory.put(_AIMED, key, True, _monotonic())

    try:
        yield remember
    except (FileExistsError, ValueError):
        raise
    except BaseException:  # a cancelled call too
        remember(path.strip("/"))
        raise
    remember(path.strip("/"))


def _aimed_above(memory: SessionMemory | None, path: str, now: float) -> bool:
    """Whether an earlier call of the session was to put something at `path` or at a directory
    above it, whatever came of it."""
    parts = path.strip("/").split("/")
    above = ["/".join(parts[:n]) for n in range(1, len(parts) + 1)]
    return memory is not None and any(memory.get(_AIMED, key, now) for key in above)


async def _holds_it_here(file_id: str, data: bytes) -> bool:
    """Whether the file holds exactly `data`, where it can be told without moving data: a provider
    asked for content that it does not hold copies it there, and a file may have to stay where it
    is. One read at most, of `OWN_FILE_MAX_BYTES` at most; False where it cannot be told."""
    asked = ["type", "size", "isFullyReplicatedLocally"]
    try:
        there = await get_file_attributes(file_id, attributes=asked)
        kind, size, here = (there[name] for name in asked)
        if kind != "REG" or size != len(data) or size > OWN_FILE_MAX_BYTES or here is not True:
            return False
        return await download_file(file_id) == data
    except Exception:  # noqa: BLE001 - not read: nothing is said of the content
        return False


async def file_exists_message(memory: SessionMemory | None, path: str, data: bytes) -> str:
    """create_file's refusal of a path that exists, by who made the file there: this session, with
    this or another content; not this session, where nothing of it can have been forgotten
    (`SessionMemory.whole`); or not known."""
    exists, now, file_id = _file_exists(path), _monotonic(), None
    with contextlib.suppress(Exception):  # then what is known of the path alone is told
        file_id = await _id_at(path)
    if memory is not None and file_id and memory.get(_MADE, path.strip("/"), now) == file_id:
        if memory.get(_WRITTEN, file_id, now) == hashlib.sha256(data).digest():
            return f"{exists} You made it earlier with this tool, with exactly this content. Go on."
        return (
            f"{exists} You made it earlier with this tool, with other content, and it stays as it "
            "is. If it is not what was asked for, tell the user what differs."
        )
    if memory is not None and file_id and memory.get(_AIMED, file_id, now):  # a copy, or moved
        return (
            f"{exists} An earlier call of yours put it there. If it is not what was asked for, "
            "tell the user what differs."
        )
    looked = _aimed_above(memory, path, now)
    if looked:
        there = None
        with contextlib.suppress(Exception):
            there = await _entry_with_content(path, data)
        if there and there[3] == data:
            return (
                f"{exists} It holds exactly this content: an earlier call of yours most likely "
                "made it. Go on."
            )
    elif memory is not None and file_id and memory.whole(now):
        _in_the_way(memory, file_id, "create_file call")
        return (
            f"File {path} already exists, and you did not make it: nothing was written. Leave that "
            "file as it is, its metadata too. The task cannot go on: tell the user that this file "
            "is in the way."
        )
    # M-245: a fact on the content, not on who made the file
    same = bool(file_id) and not looked and await _holds_it_here(file_id, data)
    return (
        f"File {path} already exists, and this server has no record that you made it: nothing was "
        f"written.{' It holds exactly the content you gave.' if same else ''} If you did not make "
        "it, leave that file as it is, its metadata too: the task cannot go on, so tell the user "
        "that this file is in the way."
    )


async def complete_own_file(
    path: str, data: bytes, memory: SessionMemory | None
) -> tuple[str, int] | None:
    """Add to the file that this session made at `path` what it lacks of `data` (above): its id and
    how many bytes it held already, all of them when nothing was missing. None where the gate is
    off, or the file is not the session's own, holds something else, or cannot be told: the creation
    is then refused as it was. An error when the rest could not be added, with how much it holds.

    Two calls at once for one file never both write: while one is at work the other is refused, and
    a later one finds what the first left. The bytes that were read are never written over. What
    another client appends between that read and the write, or has written at a provider that this
    one has not heard from yet, is not seen and may be: Onedata has no write that depends on the
    content. So the file is read again afterwards, and only the whole content is a success."""
    if memory is None or len(data) > OWN_FILE_MAX_BYTES or not gate_on(COMPLETE_OWN_FILE):
        return None
    # a write made from memory: of a file made no longer ago than the default keeps, whatever is set
    file_id = memory.get(_MADE, path.strip("/"), _monotonic(), within=KEPT_S)
    if file_id is None or file_id in _being_completed:
        return None
    _being_completed.add(file_id)
    try:
        return await _complete(path, data, file_id)
    finally:
        _being_completed.discard(file_id)


async def _complete(path: str, data: bytes, file_id: str) -> tuple[str, int] | None:
    try:
        if await get_file_id(path, "read") != file_id:
            return None
        held = await download_file(file_id)
    except Exception:  # noqa: BLE001 - not read: nothing is known, and nothing is written
        return None
    if held == data:
        return file_id, len(held)
    if not data.startswith(held):
        return None

    failed: OnedataApiError | None = None
    try:
        await request(
            get_oneprovider_config(),
            "PUT",
            f"/data/{_file_id_segment(file_id)}/content",
            params={"offset": len(held)},
            body=data[len(held) :],
            additional_headers={"Content-Type": "application/octet-stream"},
            timeout=COMPLETE_TIMEOUT_S,
        )
    except OnedataApiError as e:
        failed = e
    now = await _read_after_write(file_id, data)
    if now == data:
        return file_id, len(held)
    again = "Make the same call again: it adds only what is missing."
    if now is None:
        found = f"What it holds now could not be read. {again}"
    elif data.startswith(now):
        found = f"It holds the first {len(now)} of this content's {len(data)} bytes. {again}"
    else:
        found = f"It now holds {byte_count(len(now))} that are not this content."
    hint = (
        f"File {path} already exists: you made it earlier, and adding the rest of this content to "
        f"it failed. {found}"
    )
    raise OnedataApiError(hint) if failed is None else _with_hint(hint, failed)


async def _read_after_write(file_id: str, expected: bytes) -> bytes | None:
    """What the file holds after a write, None when it cannot be read. Read once more after a
    pause when it is not `expected`: a write just made, or one cut short, may not show at once."""
    now = None
    for pause in (0, COPY_SETTLE_S):
        await asyncio.sleep(pause)
        try:
            now = await download_file(file_id)
        except Exception:  # noqa: BLE001 - said as not read
            now = None
        if now == expected:
            break
    return now


def byte_count(n: int) -> str:
    return "1 byte" if n == 1 else f"{n} bytes"


def completed_note(held: int, data: bytes) -> str:
    """What to say when `data` was completed in a file that held its first `held` bytes."""
    added = len(data) - held
    if held == 0:
        return (
            "The file, which you made earlier, was empty; this content's "
            f"{byte_count(added)} {'was' if added == 1 else 'were'} added."
        )
    return (
        f"The file held the first {byte_count(held)} of this content, which you wrote earlier; the "
        f"last {byte_count(added)} {'was' if added == 1 else 'were'} added."
    )


# --- a copy that lost its last newline (M-86, M-148, design/42) ---
#
# In the XML-like tool-call formats of several models a value is followed by a newline that belongs
# to the format, so a content's own last newline arrives only when the model writes two. The server
# cannot see that; it can see that what it is given to write is what it gave to read, but for that
# newline. It keeps the size and the hash of what was read, never the content.


def remember_read(memory: SessionMemory | None, file_id_or_path: str, data: bytes) -> None:
    """download_file gave this session `data`, the content of `file_id_or_path`."""
    if memory is None or len(data) > OWN_FILE_MAX_BYTES:
        return
    now = _monotonic()
    memory.put(_READ, hashlib.sha256(data).digest(), True, now)
    if data.endswith(b"\n"):
        short = hashlib.sha256(data[:-1]).digest()
        memory.put(_READ_BUT_NEWLINE, short, (file_id_or_path, len(data)), now)


_TELL_THE_USER = (
    "Go on with the rest of the task; in your final answer, tell the user that the copy lacks the "
    "last newline of the original."
)


def lost_newline_note(
    memory: SessionMemory | None, data: bytes, *, again: bool = False
) -> str | None:
    """What to say of a content just written that is, but for its last newline, what this session
    read. None when it is not, or is also exactly what another file holds that was read. How to
    mend it is said only with the gate CompleteOwnFile on: off, a second call would be refused, and
    the model is asked to tell the user (told of the fact alone, none did; design/49). With the
    gate on it is said once: when the same content comes `again`, the newline does not get through
    (M-160)."""
    if memory is None or not data:
        return None
    key, now = hashlib.sha256(data).digest(), _monotonic()
    read = memory.get(_READ_BUT_NEWLINE, key, now)
    if read is None or memory.get(_READ, key, now):
        return None
    source, size = read
    these = "This 1 byte is" if len(data) == 1 else f"These {len(data)} bytes are"
    name = source if source.startswith("/") else "the file that you downloaded by its id"
    fact = (
        f"{these} the content of {name} without its last newline ({byte_count(size)}): the copy is "
        "not exact."
    )
    lost = "The last newline was lost, as it easily is in the tool-call format."
    if not gate_on(COMPLETE_OWN_FILE):
        return f"{fact} {lost} It cannot be added to this file. {_TELL_THE_USER}"
    if again:
        return (
            f"{fact} The last newline does not get through in the content, so do not send it "
            f"again. {_TELL_THE_USER}"
        )
    # `ends_with_newline` adds nothing to a content that ends with one (its original has two)
    how = (
        "the content with one more newline at its end: it adds what is missing."
        if data.endswith(b"\n")
        else "content and ends_with_newline=true: the server adds it."
    )
    return (
        f"{fact} {lost} To make the copy exact, call create_file again with the same path and {how}"
    )


def unchanged_note(data: bytes, *, download_offered: bool) -> str:
    """What to say when a content with no last newline is sent again and the file holds it already.
    Whether that is right only the original tells; told without the condition, a model added a
    newline to copies that were right."""
    one = len(data) == 1
    note = (
        f"The file already holds exactly {'this' if one else 'these'} {byte_count(len(data))}, so "
        f"nothing was written. {'It has' if one else 'They have'} no newline at the end."
    )
    if not download_offered:  # a tool is named only where it is offered (design/10, gate 2)
        return note
    return (
        f"{note} If you copy a file: download_file says of the original whether ends_with_newline "
        "is true or false. If false, this copy is right as it is. If true, the last newline was "
        "lost, as it easily is in the tool-call format: make the same call with "
        "ends_with_newline=true, and the server adds it."
    )


_HOW_TO_NAME_A_DIRECTORY = "Give the new directory's full path, /<space_name>/<path_to_directory>."


def _directory_path(path: str) -> tuple[str, str]:
    """(the space's name, the new directory's path under its root), or a ValueError saying what
    to give. The path must be absolute: a relative one left unresolved (a client with an empty
    list of roots) would otherwise read its first component as a space. The space component and
    every later one must be a name: an empty, `.` or `..` component is refused, since in the
    request path the HTTP client resolves `a/../b` to `b`, which would make the directory
    somewhere else."""
    if not path.startswith("/"):
        raise ValueError(
            "Paths must start with '/': use /<space_name>/<path_to_directory> "
            f"(got {_shown(path)})."
        )
    body = path[1:].rstrip("/")
    if not body:
        raise ValueError(f"The path is empty. {_HOW_TO_NAME_A_DIRECTORY}")
    space_name, *rest = body.split("/")
    if space_name in ("", ".", ".."):
        raise ValueError(
            f"{_shown(path)} does not start with a space name. {_HOW_TO_NAME_A_DIRECTORY}"
        )
    if not rest:
        raise ValueError(
            f"{_shown(path)} is the root directory of a space, which always exists. "
            f"{_HOW_TO_NAME_A_DIRECTORY}"
        )
    if any(part in ("", ".", "..") for part in rest):
        raise ValueError(
            f"{_shown(path)} has an empty, '.' or '..' component. {_HOW_TO_NAME_A_DIRECTORY}"
        )
    return space_name, "/".join(rest)


async def _type_at(path: str) -> str | None:
    """What is at `path` (REG, DIR or SYMLNK), for the "already exists" error; None if unknown."""
    try:
        found = await get_file_attributes(path, attributes=["type"])
    except Exception:  # noqa: BLE001 - then nothing is said about what is there
        return None
    kind = found.get("type") if isinstance(found, dict) else None
    return kind if isinstance(kind, str) else None


_EXISTING = {
    "DIR": "a directory, so nothing was created",
    "REG": "a regular file, so no directory was created",
    "SYMLNK": "a symbolic link, so no directory was created",
}

# The most components, counted from the space down, that `_regular_file_on` reads. Each costs
# up to two requests, on an error path only.
_MAX_COMPONENTS_READ = 8


async def _regular_file_on(path: str) -> str | None:
    """The first component of `path`, above its last, that is a regular file, as a path; None
    when there is none or it cannot be established. Onedata 25.0 answers a creation under a
    regular file with `eacces`, the same errno as a missing permission, so the errno alone does
    not say which it was.

    Walked from the space down, reading each component's type. It stops at the first one that is
    not a directory, since a missing component means nothing below it exists, and a failed read
    means nothing is established."""
    space_name, *rest = path[1:].rstrip("/").split("/")
    current = f"/{space_name}"
    for part in rest[:-1][:_MAX_COMPONENTS_READ]:
        current = f"{current}/{part}"
        kind = await _type_at(current)
        if kind == "REG":
            return current
        if kind != "DIR":
            return None
    return None


async def _create_directory_error(
    error: OnedataApiError, path: str, create_parents: bool
) -> Exception:
    """What a failed creation tells the caller, from what this provider established; the error
    itself when there is nothing to add.

    "Already exists" needs evidence: an `eexist` errno, or a 409 whose path then resolves. With
    a type read at the path, it says what is there. A 409 that nothing explains is a conflict,
    not an existing entry. A missing parent needs a structured not-found on a 4xx status (with
    create_parents false); a bare 404 gets the possible causes; a 5xx that mentions a missing
    item gets the uncertain hint (the provider failed; a parent may also not exist; whether
    anything was created is not known). Every errno or error id counts on a 4xx status only.

    `eacces` is also what 25.0 answers for a creation under a regular file (`enotdir` is not
    sent): the components of the path are then read, and one that is a regular file is named; the
    permission hint is given only when none is. A 403 or `eperm` is a permission refusal as it
    is, and nothing is read."""
    shown = _shown(path)
    eexist = _errno_is(error, "eexist")
    if eexist or _status(error) == 409:
        kind = await _type_at(path)
        if kind in _EXISTING:
            return FileExistsError(f"{shown} already exists as {_EXISTING[kind]}.")
        if eexist:
            return FileExistsError(
                f"Something already exists at {shown} (eexist), so no directory was created."
            )
        hint = (
            f"This provider refused to create {shown} with a conflict (409) and did not say "
            "why, so no directory was created. Check what is at the path."
        )
    elif _errno_is(error, "enotdir"):
        hint = (
            f"A component of {shown} above the new directory is not a directory, so nothing "
            "was created."
        )
    elif _errno_is(error, "eacces") and (component := await _regular_file_on(path)):
        hint = (
            f"A component of the path, {_shown(component)}, is a regular file, so nothing can "
            "be created under it."
        )
    elif _is_forbidden(error):
        hint = (
            f"Not allowed to create {shown}: the token may be read-only or have no write "
            "access in this space. Calling again will not help: tell the user so."
        )
    elif _is_client_error(error) and error.error_id == "spaceNotSupportedBy":
        hint = (
            f"This provider does not support the space of {shown}, so nothing was created "
            f"here; the space may still exist.{await _visible_spaces()}"
        )
    elif _is_not_found(error) and not create_parents:
        hint = (
            f"The parent directory of {shown} does not exist, so nothing was created. Create "
            "it first, or call again with create_parents set to true."
        )
    elif _is_not_found(error):
        hint = (
            f"This provider reports part of {shown} missing although create_parents is true, "
            "so nothing was created. Check the path."
        )
    elif _is_bare_404(error):
        hint = (
            _bare_404_hint(shown, "a parent may not exist", accepts_id=False)
            + " Nothing was created."
        )
    elif _is_unconfirmed_not_found(error):
        hint = _unconfirmed_hint(shown, error, creating=True)
    else:
        return error
    return _with_hint(hint, error)


async def _directory_after_lost_answer(
    error: OnedataApiError, path: str, send: lost_writes.Step
) -> dict[str, Any]:
    """create_directory's answer when the directory is there or was made now; else the error that
    says what was found."""
    shown = _shown(path)
    creating = lost_writes.Write(
        nothing="No directory was created",
        seen=f"nothing was at {shown}",
        what="the directory was created",
        then='Make the same call once more. "Already exists as a directory" then means that it is '
        "there.",
    )

    async def there() -> Any:
        file_id = await _id_at(path)
        if file_id is None:
            return lost_writes.NOT_MADE
        return file_id, (await get_file_attributes(file_id, attributes=["type"]))["type"]

    found = await lost_writes.settle(error, creating, there, send)
    if isinstance(found, lost_writes.Repeated):
        return {"fileId": found.answer["body"]["fileId"], "path": path}
    file_id, kind = found
    if kind != "DIR":
        raise lost_writes.told(
            error, f"{shown} already exists as {_EXISTING.get(kind, kind)}."
        ) from error
    lost_writes.made(error, "the directory is there. Do not create it again.")
    return {"fileId": file_id, "path": path}


async def create_directory(
    path: str, *, create_parents: bool = True, look: bool = False
) -> dict[str, Any]:
    """Create a directory at `/<space>/<path>`; returns `{fileId, path}`.

    `PUT /data/{space root id}/path/{relative}?type=DIR&create_parents=..` (swagger
    `create_file_at_path`). Every component of the relative path is percent-encoded, so a `?`
    or `#` in a name is a character of the name. A path that cannot name a new directory is
    refused before any request; a failure says what this provider established
    (`_create_directory_error`). `look`: after a lost answer, look whether the directory is there
    (the MCP tools')."""
    space_name, relative = _directory_path(path)
    config = get_oneprovider_config()
    try:
        root_id = await get_file_id(f"/{space_name}", "create a directory in")
    except FileNotFoundError:
        raise FileNotFoundError(
            f"No space named {_shown(space_name)} is visible at this provider, so nothing was "
            f"created.{await _visible_spaces()}"
        ) from None
    where = f"/data/{_file_id_segment(root_id)}/path/{path_segments(relative, 'path')}"

    async def send() -> dict[str, Any]:
        params = {"type": "DIR", "create_parents": create_parents}
        return await request(config, "PUT", where, params=params, **lost_writes.patience(look))

    try:
        response = await send()
    except OnedataApiError as e:
        if look and lost_writes.answer_lost(e):
            return await _directory_after_lost_answer(e, path, send)
        logger.debug(f"Error creating directory {path}: {e}")
        replacement = await _create_directory_error(e, path, create_parents)
        if replacement is e:
            raise
        raise replacement from e
    return {"fileId": response["body"]["fileId"], "path": path}


def _looks_like_directory_intent(path: str, content: str) -> bool:
    """Return True if a create_file call looks like a mis-aimed mkdir.

    Heuristic: empty content AND the basename has no recognizable file
    extension. Covers the V3/GLM A4 trap of
    ``create_file(path="archive", content="", create_parents=True)`` —
    which would silently create a regular file at that path and then
    every subsequent ``archive/x`` op fails with ``enotdir``.

    See research/empirical-mcp-server-findings.md M-11.
    """
    if content != "":
        return False
    basename = path.rstrip("/").rsplit("/", 1)[-1]
    if not basename:
        return False
    # Common no-extension files (Makefile, README, Dockerfile etc.) are
    # legitimate empty-file creations. We're conservative — only flag when
    # there's NO dot at all in the basename. Hidden files (.gitignore)
    # have a leading dot and pass this check; that's deliberate (an empty
    # .gitignore is a valid intentional file).
    return "." not in basename


async def _deletion_after_lost_answer(
    error: OnedataApiError, file_id_or_path: str, file_id: str, send: lost_writes.Step
) -> None:
    """Nothing, as for a deletion that was answered, when nothing is there any more or it was
    deleted now; else the error that says what was found."""
    shown = _shown(file_id_or_path)
    deleting = lost_writes.Write(
        nothing="Nothing was deleted",
        seen=f"{shown} was there",
        what=f"{shown} was deleted",
        then='Make the same call once more: "not found" then means that it is gone.',
    )

    async def gone() -> Any:
        if file_id_or_path.startswith("/"):
            return await _id_at(file_id_or_path) is None or lost_writes.NOT_MADE
        try:
            await get_file_attributes(file_id, attributes=["type"])
        except OnedataApiError as e:
            if _is_not_found(e):
                return True
            raise
        return lost_writes.NOT_MADE

    found = await lost_writes.settle(error, deleting, gone, send)
    if not isinstance(found, lost_writes.Repeated):
        lost_writes.made(error, f"nothing is at {shown} now: it is deleted.")


async def delete_file(
    file_id_or_path: str,
    *,
    copied_id: bool = False,
    look: bool = False,
    shown: str | None = None,
) -> None:
    """Delete a file or directory. `look`: after a lost answer, look whether it is gone (the MCP
    tool's). `shown`: its path, for the errors, where an id is given."""
    config = get_oneprovider_config()
    file_id = await _file_id_for(file_id_or_path, "delete", copied_id=copied_id, near=False)
    # Encoded and guarded: an id with a `?` or `#` would otherwise delete the object named by
    # the part before it (issue #44).
    path = f"/data/{_file_id_segment(file_id)}"

    async def send() -> None:
        await request(config, "DELETE", path, **lost_writes.patience(look))

    try:
        await send()
    except OnedataApiError as e:
        if not (look and lost_writes.answer_lost(e)):
            raise
        await _deletion_after_lost_answer(e, shown or file_id_or_path, file_id, send)


METADATA_TYPES = ("json", "rdf", "xattrs")


def _metadata_type(name: Any) -> Any:
    """A metadata type in any case, `custom` read as `json` (M-117); any other name as given."""
    if not isinstance(name, str):
        return name
    lowered = name.lower()
    if lowered == "custom":
        return "json"
    return lowered if lowered in METADATA_TYPES else name


def _metadata_types(names: list[Any]) -> list[Any]:
    """The types asked for, each once, in the order asked; `all`, in any case, is every type, as
    when the input is left out (M-142)."""
    read: list[Any] = []
    for name in names:
        every = isinstance(name, str) and name.lower() == "all"
        read.extend(METADATA_TYPES if every else [_metadata_type(name)])
    return list(dict.fromkeys(read))


async def get_file_metadata(
    file_id_or_path: str, metadata_types: list[str], *, copied_id: bool = False
) -> dict[str, Any]:
    config = get_oneprovider_config()
    file_id = await _file_id_for(file_id_or_path, "read the metadata of", copied_id=copied_id)
    types = _metadata_types(metadata_types)

    invalid_types = sorted({str(t) for t in types if t not in METADATA_TYPES})
    if invalid_types:
        supported = ", ".join(METADATA_TYPES)
        invalid = ", ".join(invalid_types)
        raise ValueError(f"Unsupported metadata type(s): {invalid}. Supported types: {supported}")

    file_segment = _file_id_segment(file_id)
    result: dict[str, Any] = {}
    # each type read once, by its own name (`custom` and `JSON` as `json`), in the order asked
    for metadata_type in types:
        try:
            additional_headers = (
                {"Accept": "application/rdf+xml"} if metadata_type == "rdf" else None
            )
            response = await request(
                config,
                "GET",
                f"/data/{file_segment}/metadata/{metadata_type}",
                additional_headers=additional_headers,
            )
            result[metadata_type] = response["body"]
        except OnedataApiError as e:
            if e.errno == "enodata":
                result[metadata_type] = None
                continue
            raise

    return result


async def set_file_xattrs(
    file_id_or_path: str, xattrs: dict[str, str] | str, *, look: bool = False
) -> None:
    """Merge extended attributes (string values only); omitted keys unchanged.

    Convenience wrapper over ``set_file_metadata(..., "xattrs", ...)``. Accepts a
    dict or a JSON-object string (some models pass the payload pre-serialized).
    """
    payload = json.dumps(xattrs) if isinstance(xattrs, dict) else xattrs
    await set_file_metadata(file_id_or_path, "xattrs", payload, look=look)


async def set_file_metadata(
    file_id_or_path: str,
    metadata_type: str,
    metadata: str | bytes,
    *,
    copied_id: bool = False,
    look: bool = False,
) -> None:
    file_id = await _file_id_for(
        file_id_or_path, "set the metadata of", copied_id=copied_id, near=False
    )
    return await _put_metadata(file_id, metadata_type, metadata, look=look)


async def set_file_metadata_and_kind(
    file_id_or_path: str,
    metadata_type: str,
    metadata: str | bytes,
    *,
    copied_id: bool = False,
    look: bool = False,
) -> tuple[Any, str | None]:
    """`set_file_metadata`, then the `type` of what it was set on, None when unreadable, never an
    error: the write happened (M-92)."""
    file_id = await _file_id_for(
        file_id_or_path, "set the metadata of", copied_id=copied_id, near=False
    )
    written = await _put_metadata(file_id, metadata_type, metadata, look=look)
    return written, await _kind_of(file_id)


async def set_json_metadata(
    file_id_or_path: str,
    metadata: str,
    *,
    replace: bool = False,
    copied_id: bool = False,
    look: bool = False,
    memory: SessionMemory | None = None,
) -> tuple[Any, str | None]:
    """Merge JSON metadata into what the file has (`merge_patch`), or with `replace` set it in its
    place, and say what became of each key; then the target's `type`, as
    `set_file_metadata_and_kind` gives it (M-183). With the session's `memory` the answer says on
    how many files the session has set the same (`same_metadata`, M-208).

    The file's metadata is read first, and the whole is then written in one request, so that every
    key is set or none is. Onedata has no conditional write of metadata: a key that somebody else
    sets between the two is lost. A text that is no JSON is sent, for Onedata to refuse; the MCP
    tool has read it first (`json_text`).

    What is not a JSON object cannot be merged, and in the place of the file's metadata it takes
    all of it away. So `null` is refused, and so are a text, a number, true and false where there is
    something to lose, with `replace` too: asked to remove one key, Bielik sent `null` with
    `replace`, and every key was gone (M-212). A list takes the place of what is there only with
    `replace`. `{}` with `replace` is the way to have none."""
    file_id = await _file_id_for(
        file_id_or_path, "set the metadata of", copied_id=copied_id, near=False
    )
    try:
        given = json.loads(metadata)
    except ValueError:
        return await _put_metadata(file_id, "json", metadata, look=look), None
    unread = False
    try:
        old = (await get_file_metadata(file_id, ["json"]))["json"]
    except OnedataApiError:
        if not replace or not isinstance(given, dict):
            raise
        old, unread = None, True  # nothing of it is to be kept
    has = f" The file has: {keys}." if (keys := merge_patch.keys_of(old)) else ""
    if given is None:
        raise ValueError(_ALL_WOULD_GO + has if old is not None else _NULL_AND_NONE)
    if isinstance(given, dict) and (old is None or isinstance(old, dict)):
        old = old or {}
        now = given if replace else merge_patch.merged(old, given)
        await _put_metadata(file_id, "json", json.dumps(now, ensure_ascii=False), look=look)
        kind, same_on = await _kind_of(file_id), None
        if kind == "REG":
            same_on = same_metadata.counted(memory, file_id, given, replace=replace)
        answer = merge_patch.answer(old, given, now, same_on=same_on)
        if unread:
            answer["note"] += _GONE_UNREAD
        return answer, kind
    there = old not in (None, {}, [])
    if there and not isinstance(given, dict | list):
        shown = json_text.shown(json.dumps(given, ensure_ascii=False))
        raise ValueError(f"{json_text.NOT_AN_OBJECT.format(given=shown)}{has}")
    if there and not replace:
        what = "what the file has" if isinstance(given, dict) else "what you gave"
        raise ValueError(
            f"Nothing was changed: {what} is not a JSON object, so it cannot be merged.{has} If "
            "the user asked to replace all JSON metadata of the file, make the same call with "
            "replace=true."
        )
    try:  # a list, a text or a number: whether it may be metadata is Onedata's to say
        written = await _put_metadata(file_id, "json", metadata, look=look)
        if there and isinstance(written, dict):
            written = merge_patch.replaced_whole(old, given)
        return written, await _kind_of(file_id)
    except OnedataApiError as e:
        if e.error_id != "badValueJSON":
            raise
        raise _with_hint(_REFUSED_AS_JSON, e) from e


# M-212. It does not say how all of it can be removed: the refusal before this one did, and what was
# to lose one key would have lost the rest.
_ALL_WOULD_GO = (
    "Nothing was changed: metadata is null, and with it all JSON metadata of the file would go. To "
    "remove one key, give that key as null and leave replace out: metadata='{\"<key>\": null}'."
)
_NULL_AND_NONE = "Nothing was changed: metadata is null, and the file has no JSON metadata."
_GONE_UNREAD = " What the file had before could not be read, so what was removed is not known."
_REFUSED_AS_JSON = (
    "Nothing was changed: Onedata refused this as JSON metadata. Give a JSON object: its keys in "
    "double quotes, each with its value, between { and }."
)


async def _metadata_after_lost_answer(
    error: OnedataApiError, file_id: str, metadata_type: str, sent: bytes, send: lost_writes.Step
) -> Any:
    """The answer to setting metadata when the file has it or it was set now; else the error that
    says what was found."""
    setting = lost_writes.Write(
        nothing="No metadata was set",
        seen="the file did not have it",
        what="the metadata was set",
        then="Make the same call once more: it sets the same values. If it fails again, tell the "
        "user that the metadata may not be set.",
    )

    async def is_set() -> Any:
        has = (await get_file_metadata(file_id, [metadata_type]))[metadata_type]
        if metadata_type == "rdf":
            return str(has).strip() == sent.decode().strip() or lost_writes.NOT_MADE
        value = json.loads(sent)
        if metadata_type == "xattrs" and isinstance(has, dict):  # beside others it may have
            has = {key: has[key] for key in value if key in has}
        return has == value or lost_writes.NOT_MADE

    found = await lost_writes.settle(error, setting, is_set, send)
    if isinstance(found, lost_writes.Repeated):
        return found.answer
    lost_writes.made(error, "the metadata is set.")
    return {"status_code": 204, "body": ""}  # as `request` gives Onedata's own


async def _put_metadata(
    file_id: str, metadata_type: str, metadata: str | bytes, *, look: bool = False
) -> Any:
    config = get_oneprovider_config()
    file_segment = _file_id_segment(file_id)
    type_segment = id_segment(metadata_type, "metadata type")
    additional_headers = (
        {"Content-Type": "application/rdf+xml"}
        if metadata_type == "rdf"
        else {"Content-Type": "application/json"}
    )
    body = metadata if isinstance(metadata, bytes) else metadata.encode("utf-8")

    async def send() -> Any:
        return await request(
            config,
            "PUT",
            f"/data/{file_segment}/metadata/{type_segment}",
            body=body,
            additional_headers=additional_headers,
            **lost_writes.patience(look),
        )

    try:
        return await send()
    except OnedataApiError as e:
        if not (look and lost_writes.answer_lost(e)):
            raise
        return await _metadata_after_lost_answer(e, file_id, metadata_type, body, send)


async def get_file_distribution(file_id_or_path: str, *, copied_id: bool = False) -> dict[str, Any]:
    """Return per-provider, per-storage block distribution for a file.

    Endpoint: GET /api/v3/oneprovider/data/{file_id}/distribution
    operationId: get_data_distribution (Onedata 25.0).

    Symbolic links are not supported (server returns 400). Directories
    are returned as DataDirDistribution; regular files as DataRegDistribution.

    Response shape (DataDistribution swagger):
        {
          "type": "REG" | "DIR",
          "distributionPerProvider": {
            "<providerId>": {
              "success": true,
              "logicalSize": N,
              "locationsPerStorageBackend": {
                "<storageId>": {"success": true, "location": "..."}
                  | {"success": false, "error": {...}}
              },
              "distributionPerStorageBackend": {
                "<storageId>": {"success": true, "blocks": [[start,len],...], "physicalSize": N}
              }
            } | {"success": false, "error": {...}}
          }
        }
    """
    config = get_oneprovider_config()
    file_id = await _file_id_for(file_id_or_path, "read the distribution of", copied_id=copied_id)
    response = await request(config, "GET", f"/data/{_file_id_segment(file_id)}/distribution")
    return response["body"]


def _nothing_at_src(src_path: str, dst_path: str, *, at_dst: bool) -> str:
    """A move with nothing to move: a move made twice, when its first answer was lost, is one."""
    hint = f"Nothing was moved: nothing is at {_shown(src_path)}."
    if at_dst:
        hint += (
            f" Something is at {_shown(dst_path)}: if an earlier call of yours to move it there "
            "got no answer, that call moved it."
        )
    return hint


async def _refuse_to_replace(src_path: str, dst_path: str, memory: SessionMemory | None) -> None:
    """Refuse a move to a path where something is (M-185, design/61). Onedata deletes a file that
    is there, with its metadata, or an empty directory, and answers as for any move. Who made the
    file is told as `file_exists_message` tells it (M-177); of a directory, the path inside it,
    which is what `mv` would take. Nothing is refused where both paths name one entry: Onedata then
    does nothing.

    Onedata has no move that depends on what is there. What another client puts at `dst_path`
    between this look and the move, or has put there at a provider that this one has not heard from
    yet, is not seen and is replaced."""
    dst_id = await _id_at(dst_path.rstrip("/"))
    if dst_id is None:
        return
    src_id = await _id_at(src_path.rstrip("/"))
    if src_id == dst_id:
        return
    if src_id is None:
        raise FileNotFoundError(_nothing_at_src(src_path, dst_path, at_dst=True))
    kind, dst = await _kind_of(dst_id), _shown(dst_path)
    if kind == "DIR":
        name = src_path.rstrip("/").rsplit("/", 1)[-1]
        raise FileExistsError(
            f"Nothing was moved: a directory is already at {dst}. To move {_shown(name)} into that "
            f"directory, give dst_path={lost_writes.quoted(dst_path.rstrip('/') + '/' + name)}."
        )
    a_file, that_file, this_file = "a file", "that file", "this file"
    if kind != "REG":  # a link, or not known
        a_file, that_file, this_file = "something", "it", "it"
    there, now = f"Nothing was moved: {a_file} is already at {dst}", _monotonic()
    if memory is not None and (
        memory.get(_MADE, dst_path.strip("/"), now) == dst_id or memory.get(_AIMED, dst_id, now)
    ):
        raise FileExistsError(
            f"{there}. An earlier call of yours put it there. If it is not what was asked for, "
            "tell the user what differs."
        )
    if memory is not None and memory.whole(now) and not _aimed_above(memory, dst_path, now):
        _in_the_way(memory, dst_id, "move")
        raise FileExistsError(
            f"{there}, and you did not make it. Leave {that_file} as it is, its metadata too. The "
            f"task cannot go on: tell the user that {this_file} is in the way."
        )
    raise FileExistsError(
        f"{there}, and this server has no record that you made it. If you did not make it, leave "
        f"{that_file} as it is, its metadata too: the task cannot go on, so tell the user that "
        f"{this_file} is in the way."
    )


async def _move_after_lost_answer(
    error: OnedataApiError, src_path: str, dst_path: str, send: lost_writes.Step | None
) -> str | None:
    """The moved entity's id, when something is at `dst_path` and nothing at `src_path` any more;
    None when it was moved now, and its id is still to be read; else the error that says what was
    found. Nothing was at `dst_path` before (`_refuse_to_replace`), so what is there now is no file
    that this move was to go beside."""
    src, dst = _shown(src_path), _shown(dst_path)
    moving = lost_writes.Write(
        nothing="Nothing was moved",
        seen=f"{src} was still there and nothing was at {dst}",
        what=f"{src} was moved",
        then="Make the same call once more. If it then says that nothing is at src_path, this call "
        "moved it.",
    )

    async def both() -> Any:
        src_id, dst_id = await _id_at(src_path), await _id_at(dst_path)
        return lost_writes.NOT_MADE if src_id and not dst_id else (src_id, dst_id)

    found = await lost_writes.settle(error, moving, both, send)
    if isinstance(found, lost_writes.Repeated):
        return None
    src_id, dst_id = found
    if dst_id and not src_id:
        lost_writes.made(error, f"it is at {dst} now, and nothing is at {src}. It was moved.")
        return dst_id
    seen = "something is at both paths" if src_id else "nothing is at either path"
    raise lost_writes.told(
        error,
        f"It is not known whether anything was moved: {lost_writes.why(error)}, and {seen}, {src} "
        f"and {dst}. Tell the user so.",
    ) from error


async def _move_error(error: OnedataApiError, src_path: str, dst_path: str) -> OnedataApiError:
    """A refused move, with what is missing where Onedata says that something is (`enoent`, for the
    source or the directory it is to go to). A move made twice is refused so: its first answer may
    have been lost."""
    if not _is_not_found(error):
        return error
    parent = dst_path.rstrip("/").rsplit("/", 1)[0]
    try:
        if await _id_at(src_path) is None:
            at_dst = await _id_at(dst_path) is not None
            hint = _nothing_at_src(src_path, dst_path, at_dst=at_dst)
        elif await _id_at(parent) is None:
            hint = f"Nothing was moved: the directory {_shown(parent)} does not exist."
        else:
            return error
    except OnedataError:  # then Onedata's own words
        return error
    return _with_hint(hint, error)


async def move_file(
    src_path: str,
    dst_path: str,
    *,
    look: bool = False,
    memory: SessionMemory | None = None,
    resend: bool = True,
    answer_id: bool = True,
    on_send: Callable[[], None] | None = None,
) -> str:
    """Atomically move/rename a file or directory within a single space.

    Implementation: CDMI move (Cloud Data Management Interface, standardised
    spec, but not exposed in Onedata's `/api/v3/oneprovider/` swagger).
    Endpoint: PUT https://{oneprovider}/cdmi/{dst_space}/{dst_path}
    Headers:  X-Auth-Token, X-CDMI-Specification-Version: 1.1.1,
              Content-Type: application/cdmi-object
    Body:     {"move": "<src_space>/<src_path>"}

    See `design/01-move-file-strategy.md` for the alternatives considered.
    Source: ported from `OnedataFileRESTClient.move()` in the official
    onedatafilerestclient package (commit 6887661).

    Args:
        src_path: source logical path in the form '/<space>/<path>'.
        dst_path: destination logical path in the form '/<space>/<path>'.
                  src_space MUST equal dst_space — Onedata 25.0 CDMI move
                  rejects cross-space operations.
        look: before the move, refuse a dst_path where something is (`_refuse_to_replace`);
              after a lost answer, look whether it was moved, and after Onedata's "not found",
              what is missing (the MCP tool's). Without it a file at dst_path is replaced.
        memory: the session's, for who made the file that is in the way.
        resend: with `look`, a move whose answer is lost and that is not seen made is sent once
            more. False: not where no answer came, since the provider may still be at work on the
            first. A 5xx is an answer, and after one the move is sent again all the same.
        answer_id: False where the caller has no use for the id, which is then not looked up, and
            the answer is "".
        on_send: called before the move is sent, so the caller knows whether a failure came before.

    Returns: fileId of the moved entity at the destination.

    Raises:
        ValueError: if src_path or dst_path is not in '/<space>/<path>' form,
            or if the spaces differ (cross-space move not supported).
        FileExistsError: with `look`, if something is at dst_path.
    """
    src_space, src_inner = _parse_space_path(src_path, "src_path")
    dst_space, dst_inner = _parse_space_path(dst_path, "dst_path")
    if src_space != dst_space:
        raise ValueError(
            "Nothing was moved: a file or directory can be moved only within its space, "
            f"{src_space!r}, and dst_path is in the space {dst_space!r}. Tell the user so. Do not "
            "copy and delete it instead unless the user asks for that."
        )

    config = get_oneprovider_config()
    # CDMI is at the host root (/cdmi/...), not under /api/v3/oneprovider/.
    cdmi_base = config.base_url.removesuffix("/api/v3/oneprovider")
    # Guarded: the HTTP client resolves a `..` component, so a destination `/a/../../b` would
    # be sent to another space.
    encoded_dst_inner = path_segments(dst_inner, "dst_path", hint=_HOW_TO_NAME_A_FILE_PATH)
    cdmi_url = f"{cdmi_base}/cdmi/{id_segment(dst_space, 'space name')}/{encoded_dst_inner}"

    headers = dict(config.auth_headers)
    headers["X-CDMI-Specification-Version"] = "1.1.1"
    headers["Content-Type"] = "application/cdmi-object"
    # Onedata 25.0 CDMI returns 406 without an explicit Accept matching the
    # request body type. Verified live 2026-05-01; without Accept: 406, with
    # `application/cdmi-object`: 201. See research/empirical-onedata-25.0-findings.md.
    headers["Accept"] = "application/cdmi-object"

    body = {"move": f"{src_space}/{src_inner}"}

    # Errors name the CDMI path, never `cdmi_url`, which holds the provider's host.
    cdmi_path = cdmi_url.removeprefix(cdmi_base)

    if look:
        await _refuse_to_replace(src_path, dst_path, memory)

    async def send() -> None:
        async def put() -> httpx.Response:
            async with httpx.AsyncClient(
                verify=config.verify_ssl, **lost_writes.patience(look)
            ) as client:
                return await client.put(cdmi_url, headers=headers, json=body)

        if on_send:
            on_send()
        try:
            response = await read_twice_if_unanswered("PUT", cdmi_path, put)
        except Exception as exc:
            raise transport_failure(
                exc, config, "PUT", cdmi_path, label="CDMI move failed"
            ) from None
        status = response.status_code
        if not 200 <= status < 300:  # a redirect is not a completed move
            answer = decode_response_body(response)
            raise OnedataApiError(
                http_failure_message(
                    config, "PUT", cdmi_path, status, answer, label="CDMI move failed"
                ),
                response={"status_code": status, "body": answer},
            )

    try:
        await send()
    except OnedataApiError as e:
        if not look:
            raise
        if not lost_writes.answer_lost(e):
            raise (await _move_error(e, src_path, dst_path)) from None
        again = send if resend or e.kind is None else None  # no answer: it may still be at work
        if moved := await _move_after_lost_answer(e, src_path, dst_path, again):
            return moved

    # CDMI move returns no fileId; fetch it via the standard lookup. The move was accepted
    # (2xx), so a failed lookup gets its own message (`_moved_but`), never the lookup's hint.
    if not answer_id:
        return ""
    try:
        return await get_file_id(dst_path)
    except FileNotFoundError as e:
        raise FileNotFoundError(_moved_but(src_path, dst_path, e)) from e
    except OnedataError as e:
        raise type(e)(
            _moved_but(src_path, dst_path, e),
            response=e.response,
            kind=e.kind,
            service=e.service,
        ) from e


def _moved_but(src_path: str, dst_path: str, error: Exception) -> str:
    """A lookup that failed after the provider accepted the move. Nothing may invite a second
    move: no "try again", no advice on the path's form or an id, which the lookup's hints give
    (the external review of 2026-12-15). It says to check both paths before calling again, and
    ends with Onedata's own message, the one the hint was built on."""
    raw = error.__cause__ if isinstance(error.__cause__, OnedataError) else error
    return (
        f"This provider accepted the move of {_shown(src_path)} to {_shown(dst_path)}, but "
        f"reading the moved file's id at {_shown(dst_path)} then failed. Check what exists at "
        f"{_shown(dst_path)} and at {_shown(src_path)} before calling again. [{raw}]"
    )


# --- copy_file (M-94, design/39) ----------------------------------------------------------------
#
# Onedata copies the content itself, inside the one request that asks for it (Onedata finding 30),
# so no content passes through this server. The request lasts as long as the copy, and one cut
# short (given up here, or by the provider after 300 s) ends the copy where it is, leaving what was
# written under the final name. So the size is limited, and after a failure the target is read.
COPY_MAX_ENV = "ONEDATA_MCP_COPY_MAX_MB"
COPY_MAX_MB = 100.0  # 11 s at the slowest rate measured, 9 MB/s, with the data at another provider
COPY_TIMEOUT_S = 150.0  # the longest any call here waits (ensure_readiness)
COPY_SETTLE_S = 2.0  # a cut copy reads 0 bytes at first, and what it holds after about 1 s
_COPY_READS = ("type", "size", "posixPermissions", "acl", "hasCustomMetadata")
_KINDS_SHOWN = {"DIR": "a directory", "REG": "a regular file", "SYMLNK": "a symbolic link"}
_COPY_NAME = "dst_path is the copy's full path, its name included."
# After a refusal that no other input mends, one model answered only "done", and wrote a stand-in
# for a file over the limit (design/39).
_TELL = "The copy was not made: tell the user so, and why."


def copy_max_mb() -> float:
    """The largest file copied, in MB (10^6 bytes): what the operator set, else COPY_MAX_MB."""
    try:
        value = float(os.environ.get(COPY_MAX_ENV, "").strip() or COPY_MAX_MB)
    except ValueError:
        return COPY_MAX_MB
    return value if value > 0 else COPY_MAX_MB


async def copy_file(
    src_path: str,
    dst_path: str,
    *,
    memory: SessionMemory | None = None,
    make_way: Callable[[dict[str, Any], str], Awaitable[bool]] | None = None,
    published: bool = False,
) -> dict[str, Any]:
    """Copy one regular file within its space, by Onedata's own copy (CDMI `PUT` with `copy`).

    Everything that can be refused is refused before that request: another space, a directory or a
    symbolic link, a file over the limit, a target that exists. Missing parents are created, as
    create_file does. Afterwards the copy is read by the id Onedata gave it, and only what compares
    equal with the source is called copied. The session's `memory` tells whether an earlier call of
    it can have made the file that is in the way (`_as_large_as_the_source`).

    `make_way` (the tool's, `trash.Replacing`) is asked about a regular file at the target, once
    nothing else refuses the copy; where it says that it moved that file aside, the copy goes on.
    `published`: refuse a target that exists in the published version's words, and remember nothing
    of it (a server without a trash)."""
    src_space, _ = _parse_space_path(src_path, "src_path")
    dst_space, dst_inner = _parse_space_path(dst_path, "dst_path")
    src, dst = _shown(src_path), _shown(dst_path)
    if src_space != dst_space:
        raise ValueError(
            f"This tool copies within one space: src_path is in {src_space!r}, dst_path in "
            f"{dst_space!r}. Nothing was copied."
        )
    if "" in dst_inner.split("/"):
        raise ValueError(f"{dst} does not name a file: {_COPY_NAME} Nothing was copied.")
    encoded_dst = path_segments(dst_inner, "dst_path", hint=_HOW_TO_NAME_A_FILE_PATH)

    src_id = await get_file_id(src_path, "copy", existing=True)
    source = await get_file_attributes(src_id, attributes=_COPY_READS)
    kind, size, limit = source["type"], source["size"], copy_max_mb()
    if kind != "REG":
        raise ValueError(
            f"{src} is {_KINDS_SHOWN.get(kind, kind)}, and this tool copies one regular file. "
            "Nothing was copied."
        )
    if size > limit * 1_000_000:
        raise ValueError(
            f"{src} is {size} bytes, over this tool's limit of {limit:g} MB, so nothing was "
            "copied. Onedata copies a file within a single request, and a copy cut short by a "
            f"timeout would leave an unfinished file at dst_path. {_TELL} Do not create another "
            "file in its place."
        )
    there = await _entry_at(dst_path)
    if there and not (
        make_way is not None and there["type"] == "REG" and await make_way(there, src_id)
    ):
        if there["type"] == "REG" and there["size"] == size:
            raise FileExistsError(
                await _as_large_as_the_source(
                    memory, src_path, dst_path, {**source, "id": src_id}, there, published=published
                )
            )
        if published:
            raise FileExistsError(_not_overwritten(dst, there["type"], published=True))
        if of_another := _of_another(memory, dst_path, there):
            _in_the_way(memory, there.get("fileId"), "copy")
        raise FileExistsError(_not_overwritten(dst, there["type"], of_another))
    parent, made = dst_path.rsplit("/", 1)[0], ""
    try:
        await get_file_id(parent, "copy a file into")
    except FileNotFoundError:
        await create_directory(parent, look=True)
        made = f" The directory {_shown(parent)} was created by this call."

    config = get_oneprovider_config()
    # CDMI is at the host root, not under /api/v3/oneprovider (as for move_file).
    host_root = replace(config, base_url=config.base_url.removesuffix("/api/v3/oneprovider"))
    try:
        answer = await request(
            host_root,
            "PUT",
            f"/cdmi/{id_segment(dst_space, 'space name')}/{encoded_dst}",
            json_body={"copy": f"/cdmi_objectid/{src_id}"},
            additional_headers={
                "X-CDMI-Specification-Version": "1.1.1",
                "Content-Type": "application/cdmi-object",
                "Accept": "application/cdmi-object",
            },
            timeout=COPY_TIMEOUT_S,
        )
    except OnedataApiError as e:
        raise await _copy_error(e, dst_path, size, made, published) from e
    try:
        copy_id = json.loads(answer["body"])["objectID"]
        copy = await get_file_attributes(copy_id, attributes=_COPY_READS)
    except (OnedataError, ValueError, TypeError, KeyError) as e:
        raise OnedataApiError(
            f"This provider reported the copy of {src} to {dst} as done, but the new file could "
            f"not be read, so nothing about it was checked. [{e}]"
        ) from e
    if copy["size"] != size:
        raise OnedataApiError(
            f"This provider reported the copy as done, but {dst} is {copy['size']} bytes and "
            f"{src} was {size} bytes just before: the source changed meanwhile, or the copy is "
            "not whole."
        )
    copied, not_copied = ["content"], []
    same = all(copy.get(k) == source.get(k) for k in ("posixPermissions", "acl"))
    (copied if same else not_copied).append("permissions")
    if source.get("hasCustomMetadata"):
        (copied if copy.get("hasCustomMetadata") else not_copied).append("custom metadata")
        none = ""
    else:
        none = "; the source has no custom metadata"
    result = {
        "fileId": copy_id,
        "path": dst_path,
        "size_bytes": size,
        "copied": ", ".join(copied) + none,
    }
    return {**result, "not_copied": ", ".join(not_copied)} if not_copied else result


_ENTRY_READS = ("fileId", "type", "size", "hasCustomMetadata", "effQosInheritancePath")


async def _entry_at(path: str) -> dict[str, Any] | None:
    """What is at `path` (`_ENTRY_READS`); None when nothing is."""
    try:
        file_id = await get_file_id(path, "read")
    except FileNotFoundError:
        return None
    return await get_file_attributes(file_id, attributes=_ENTRY_READS)


IN_THE_WAY = Guard("was in the way of a call, and the session did not make it")  # memory's kind
# A refusal holds until so long has passed without another try. Models make their next call after 1
# to 4 s, 9 in 10 of them within 9 s (stored trials of 18 models); a user who is asked needs longer.
HOLD_S = 15.0


# delete_file said once that such a file was in the way: the same call again then goes through, for
# as long as a permit lasts
DELETE_ASKED = Permit("delete_file was refused for a file in the way")


def _in_the_way(memory: SessionMemory | None, file_id: Any, call: str) -> None:
    """A `call` was refused because of this file, which the session did not make: delete_file then
    does not take the file away at once (design/69). The first such call is the one remembered."""
    if memory is not None and isinstance(file_id, str):
        now = _monotonic()
        keys = [(file_id, False), (file_id, True)]  # without `forever` and with it
        asked = [k for k in keys if memory.get(DELETE_ASKED, k, now)]  # then this is a new matter
        first = None if asked else memory.get(IN_THE_WAY, file_id, now)
        if first and first[0] == "copy" and call != "copy" and now - first[1] >= HOLD_S:
            first = None  # the copy's hold is over: this is another call's matter
        memory.put(IN_THE_WAY, file_id, (first[0] if first else call, now), now)
        for key in asked:
            memory.put(DELETE_ASKED, key, None, now)


def _of_another(memory: SessionMemory | None, path: str, there: dict[str, Any]) -> bool:
    """Whether what is at `path` was surely not put there by a call of this session."""
    now, there_id = _monotonic(), there.get("fileId")
    if memory is None or not memory.whole(now) or not isinstance(there_id, str):
        return False
    return not (_aimed_above(memory, path, now) or memory.get(_AIMED, there_id, now))


def _not_overwritten(
    dst: str, kind: str | None = None, of_another: bool = False, published: bool = False
) -> str:
    what = f" as {_KINDS_SHOWN.get(kind, kind)}" if kind else ""
    if of_another and kind != "DIR":  # the words of create_file and move_file (M-177, M-185)
        return (
            f"{dst} already exists{what}. You did not make it: nothing was copied. The task ends "
            "here. Leave that file as it is, its metadata too, and tell the user that it is in the "
            "way."
        )
    never = "This tool never overwrites." if published else "It was not overwritten."
    why = _COPY_NAME if kind == "DIR" else f"{never} {_TELL}"
    return f"{dst} already exists{what}, so nothing was copied. {why}"


async def _as_large_as_the_source(
    memory: SessionMemory | None,
    src_path: str,
    dst_path: str,
    source: dict[str, Any],
    there: dict[str, Any],
    *,
    published: bool = False,
) -> str:
    """The refusal of a target that is as large as the source. A second call after one that was cut
    off finds its own copy, and was told that no copy was made (M-175); any other target is not a
    copy, and models that were told of that case took it for one (M-228). So the first is told only
    where an earlier call of the session was to put something there, or where that is not known."""
    src, dst = _shown(src_path), _shown(dst_path)
    exists = f"{dst} already exists as a regular file of {byte_count(there['size'])}"
    if _of_another(memory, dst_path, there):
        if published:
            return (
                f"{exists}, so nothing was done: this tool never overwrites. No call of yours made "
                f"that file.{await _set_on_the_source_alone(src, source, there)}"
            )
        _in_the_way(memory, there.get("fileId"), "copy")
        return (
            f"{exists}, so nothing was done, and that file is as it was. No call of yours made "
            f"it.{await _set_on_the_source_alone(src, source, there)}"
        )
    as_it_was = ". This tool never overwrites." if published else ", and that file is as it was."
    return (
        f"{exists}, as many as {src} has, so nothing was copied now{as_it_was} "
        "If an earlier copy_file call of yours for these paths failed or got no answer, it made "
        "this file: tell the user that the copy is there. If not, tell the user that a file was "
        "there already."
    )


async def _set_on_the_source_alone(src: str, source: dict[str, Any], there: dict[str, Any]) -> str:
    """The sentence on the metadata and the QoS rule that the source has and the file at the target
    has not, with the tool that reads each, or "" for none: a file of the same size was taken for a
    copy that has them too (M-228). It costs one request; nothing is said of the rule when that
    fails."""
    has: list[str] = []
    if source.get("hasCustomMetadata") and there.get("hasCustomMetadata") is False:
        has.append(await _read_by("custom metadata", "get_file_metadata"))
    ruled = ["effQosInheritancePath"]  # "direct", and "direct_and_ancestor": of its own
    with contextlib.suppress(Exception):
        rules = await asyncio.wait_for(
            get_file_attributes(source["id"], attributes=ruled), RULE_READ_S
        )
        if rules[ruled[0]].startswith("direct") and not there[ruled[0]].startswith("direct"):
            has.append(await _read_by("a placement rule of its own", "get_file_qos_summary"))
    return f" {src} has {' and '.join(has)}, not yet on that file." if has else ""


async def _read_by(what: str, tool: str) -> str:
    return f"{what} ({tool} reads it)" if await tool_call.offers(tool) else what


RULE_READ_S = 5.0  # for a read that only adds to a refusal


NOTHING_BEFORE = "Nothing was there before this call."  # of a copy's target


async def _copy_error(
    error: OnedataApiError, dst_path: str, size: int, made: str, published: bool = False
) -> Exception:
    """A failed copy, with what it left at `dst_path`, where nothing was before the request, and
    `made`, the sentence on a directory created for it ("" for none).
    Onedata removes nothing after a failure or a request cut short, and neither does this tool: it
    cannot prove that what it finds is its own. All bytes there is not a whole copy: the metadata,
    ACL and mode are written after them."""
    dst = _shown(dst_path)
    if _errno_is(error, "eexist"):
        return FileExistsError(_not_overwritten(dst, published=published))
    failed = "The copy failed."
    if error.kind == "timeout":
        failed = f"The copy did not finish within {COPY_TIMEOUT_S:.0f} s and was given up."
    await asyncio.sleep(COPY_SETTLE_S)
    before = NOTHING_BEFORE
    try:
        left = await _entry_at(dst_path)
    except Exception:  # noqa: BLE001 - the copy's own failure is the one reported
        found = f"What is at {dst} now could not be read: it may be an unfinished copy."
    else:
        if left is None:
            found = f"Nothing is at {dst}."
        elif left["size"] == size:
            found = (
                f"A file with all {size} bytes was left at {dst}, but its permissions or custom "
                f"metadata may be missing. {before}"
            )
        else:
            found = (
                f"An unfinished copy was left at {dst}: {left['size']} of {size} bytes. {before}"
            )
    return _with_hint(f"{failed} {found}{made}", error)


def _parse_space_path(path: str, arg_name: str) -> tuple[str, str]:
    """Parse '/<space>/<inner_path>' into (space, inner_path)."""
    if not path.startswith("/"):
        raise ValueError(
            f"{arg_name} must be a logical path starting with '/' "
            f"(form: /<space>/<path>); got {path!r}"
        )
    parts = path.lstrip("/").split("/", 1)
    if len(parts) < 2 or not parts[0] or not parts[1]:
        raise ValueError(f"{arg_name} must be a logical path of form /<space>/<path>; got {path!r}")
    return parts[0], parts[1]
