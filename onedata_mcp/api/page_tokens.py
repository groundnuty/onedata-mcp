"""Whether a directory listing's page token is incomplete, read from the token alone (M-110).

Onedata 25.0 writes a directory listing's `nextPageToken` (`GET /data/{id}/children`) as
`mochiweb_base64url:encode(term_to_binary(PaginationToken))` (op-worker 25.0,
`file_listing:encode_pagination_token/1`): base64url without padding, of an Erlang term in the
external term format, the record `{pagination_token, LastIndex, DatastoreToken, ProgressMarker}`.
A term in that format is self-delimiting: each tag gives the size of what follows it. So the
first characters of a whole token decode to the first bytes of a term, which end before the term
does, and that can be told from the token itself, with nothing remembered between calls.

Only that is claimed. A token whose bytes do not start a term this module reads (another
version's form, a tag it does not know, a changed character that breaks the structure) is not
judged at all, and neither is one that holds a whole term. The recursive listing's tokens
(`GET /data/{id}/files`) are another form (base64url of a JSON object,
`recursive_listing:pack_pagination_token/2`) and are not read here.
"""

from __future__ import annotations

import base64
import binascii
import re

_BASE64URL = re.compile(r"[A-Za-z0-9_-]+")
_VERSION = 131  # the external term format's version byte
_MAX_DEPTH = 64  # nesting deeper than any pagination token's; deeper input is not judged
_MAX_TOKEN = 4096  # characters; a longer value is not judged


class _Short(Exception):
    """The bytes ended inside a term."""


class _Unread(Exception):
    """The bytes are not a term this module reads."""


def _need(data: bytes, at: int, size: int) -> None:
    if at + size > len(data):
        raise _Short


# A size or a count larger than any token this module judges could hold (3 bytes per 4
# characters) is no size a whole token gave: a changed character, not lost ones (Gemma changed
# one character of a binary's length to give 1 GiB, `smoke-last-1` LCp #0). Such a token is not
# judged, so "incomplete" is said only where every size read is one a token could have.
_MAX_SIZE = _MAX_TOKEN * 3 // 4


def _uint(data: bytes, at: int, size: int) -> int:
    _need(data, at, size)
    value = int.from_bytes(data[at : at + size], "big")
    if value > _MAX_SIZE:
        raise _Unread
    return value


def _term_end(data: bytes, at: int, depth: int = 0) -> int:
    """Where the term that starts at `at` ends. `_Short` when the bytes end inside it, `_Unread`
    for a tag this reader does not know. The tags are those of the external term format
    (erts's `external_term_format`) that `term_to_binary` writes for atoms, integers, floats,
    binaries, tuples, lists, strings and maps."""
    if depth > _MAX_DEPTH:
        raise _Unread
    _need(data, at, 1)
    tag = data[at]
    at += 1
    if tag == 97:  # SMALL_INTEGER_EXT
        _need(data, at, 1)
        return at + 1
    if tag == 98:  # INTEGER_EXT
        _need(data, at, 4)
        return at + 4
    if tag == 70:  # NEW_FLOAT_EXT
        _need(data, at, 8)
        return at + 8
    if tag in (100, 118, 107):  # ATOM_EXT, ATOM_UTF8_EXT, STRING_EXT: a 2-byte length
        size = _uint(data, at, 2)
        _need(data, at + 2, size)
        return at + 2 + size
    if tag in (115, 119):  # SMALL_ATOM_EXT, SMALL_ATOM_UTF8_EXT: a 1-byte length
        size = _uint(data, at, 1)
        _need(data, at + 1, size)
        return at + 1 + size
    if tag == 109:  # BINARY_EXT
        size = _uint(data, at, 4)
        _need(data, at + 4, size)
        return at + 4 + size
    if tag == 77:  # BIT_BINARY_EXT: a 4-byte length, the bits in the last byte, the bytes
        size = _uint(data, at, 4)
        _need(data, at + 5, size)
        return at + 5 + size
    if tag == 110:  # SMALL_BIG_EXT: n, a sign byte, n bytes
        size = _uint(data, at, 1)
        _need(data, at + 2, size)
        return at + 2 + size
    if tag == 111:  # LARGE_BIG_EXT
        size = _uint(data, at, 4)
        _need(data, at + 5, size)
        return at + 5 + size
    if tag == 106:  # NIL_EXT
        return at
    if tag in (104, 105):  # SMALL_TUPLE_EXT, LARGE_TUPLE_EXT
        width = 1 if tag == 104 else 4
        arity = _uint(data, at, width)
        at += width
        for _ in range(arity):
            at = _term_end(data, at, depth + 1)
        return at
    if tag == 108:  # LIST_EXT: the elements, then the tail
        count = _uint(data, at, 4)
        at += 4
        for _ in range(count + 1):
            at = _term_end(data, at, depth + 1)
        return at
    if tag == 116:  # MAP_EXT: arity pairs
        arity = _uint(data, at, 4)
        at += 4
        for _ in range(2 * arity):
            at = _term_end(data, at, depth + 1)
        return at
    raise _Unread


def _decoded(token: str) -> bytes | None:
    """The bytes of a base64url value written without padding, as mochiweb writes it; None for
    anything else. A length of 4n+1 is no encoder's: its last character, which holds no whole
    byte, is left out, so a token cut there reads as the one a character shorter."""
    if len(token) > _MAX_TOKEN or not _BASE64URL.fullmatch(token):
        return None
    usable = token[: len(token) - 1] if len(token) % 4 == 1 else token
    try:
        return base64.urlsafe_b64decode(usable + "=" * (-len(usable) % 4))
    except (binascii.Error, ValueError):
        return None


def listing_token_is_incomplete(token: str) -> bool:
    """True only when `token`, decoded as a directory listing's page token is written, starts an
    Erlang term that its bytes end inside, every size read on the way being one a token could
    hold: the first characters of a token the provider wrote, or one that lost characters. False
    for a whole term, and for anything not read as one.

    Checked over the evidence store (2026-12-21): every one of the 1,850 tokens in the provider's
    parsed results reads whole; of the 1,064 tokens sent back, Granite's 16, each the first 72
    characters of one it was given, read incomplete, and the 4 other inexact ones do not."""
    data = _decoded(token)
    if not data or data[0] != _VERSION:
        return False
    try:
        _term_end(data, 1)
    except _Short:
        return True
    except (_Unread, RecursionError):
        return False
    return False
