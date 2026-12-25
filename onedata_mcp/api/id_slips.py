"""The whole file ids that are one copying slip away from a value that is none (M-143, design/45).

A file id carries its own length and a CRC-16 (`files._object_id_payload`), so a slip can be
undone: the ids tried differ from the value in one place, and the checksum says which of them
Onedata's encoder could have written. Nothing here makes a request or knows what exists.

The search takes about a millisecond, not one checksum for each of about 46,000 ways to put two
digits back. A CRC-16 leaves exactly one value for any two bytes in a row when the rest is known,
so for each place the two bytes there are computed, and kept if the copy is a slip of them.
"""

from __future__ import annotations

import re

_HEADER = 8  # bytes: five zeros, the payload's length, the checksum
_LOST_APART = 4  # two digits lost at once lie within this many


def _table() -> list[int]:
    table = []
    for crc in range(256):
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
        table.append(crc)
    return table


_CRC = _table()
_CRC_BY_HIGH = {crc >> 8: index for index, crc in enumerate(_CRC)}  # each high byte occurs once


def _after(state: int, byte: int) -> int:
    return (state >> 8) ^ _CRC[(state ^ byte) & 0xFF]


def _before(state: int, byte: int) -> int:
    """The state from which `byte` leads to `state`."""
    index = _CRC_BY_HIGH[state >> 8]
    return ((state ^ _CRC[index]) & 0xFF) << 8 | (index ^ byte)


def _two_bytes(start: int, end: int) -> bytes:
    """The only two bytes that lead from the state `start` to the state `end`."""
    last = _CRC_BY_HIGH[end >> 8]
    first = _CRC_BY_HIGH[(end ^ _CRC[last]) & 0xFF] ^ (start & 0xFF)
    return bytes((first, last ^ (_after(start, first) & 0xFF)))


def is_one_slip(copied: str, whole: str) -> bool:
    """Whether the two differ in one place only: a character lost, added or changed; two side by
    side lost, added or swapped; or two lost with one or two kept between them. Two side by side
    changed otherwise is none: no stored copy has it, and it lets other ids in (design/45)."""
    if copied == whole:
        return False
    shorter = min(len(copied), len(whole))
    start = 0
    while start < shorter and copied[start] == whole[start]:
        start += 1
    end = 0
    while end < shorter - start and copied[-1 - end] == whole[-1 - end]:
        end += 1
    was, now = whole[start : len(whole) - end], copied[start : len(copied) - end]
    if not was or not now:
        return len(was) + len(now) <= 2
    if len(was) == len(now):
        return len(was) == 1 or (len(was) == 2 and now == was[::-1])
    return len(was) <= _LOST_APART and now == was[1:-1]


# A key of Onedata's, as both parts of an id are: hex digits with "ch" and four more at the end
# where it has a routing label, after a word or two for a space's own directories (`space_`,
# `trash_`, `archives_root_`). Asked of a repaired id only: the checksum alone lets a few through
# that decode to other characters, while all 261 whole ids of the count in design/45 have it.
_KEY = re.compile(r"(?:[a-z]+_)*[0-9a-f]+(?:ch[0-9a-f]{4})?")


def is_plain_key(key: str) -> bool:
    return bool(_KEY.fullmatch(key))


def _with_header(payload: bytes) -> str:
    head = bytes(5) + bytes([len(payload) % 256])
    state = 0
    for byte in head + b"\0\0" + payload:
        state = _after(state, byte)
    return (head + state.to_bytes(2, "big") + payload).hex().upper()


def ids_one_slip_away(copied: str) -> list[str]:
    """Every string with the encoder's length and checksum that is one slip from `copied`, in
    upper case, as Onedata writes ids. Whether one is a file id at all is the caller's to check.
    A slip that reaches over three bytes, or over the header's end, is not looked for."""
    text = copied.upper()
    size = len(text)
    if size <= 2 * _HEADER + 4 or not re.fullmatch(r"[0-9A-F]+", text):
        return []
    # The checksum's state before each byte, read from the start; and, read from the end (where a
    # copy of odd length has its bytes elsewhere), the state that the bytes after a place need.
    from_start = bytes.fromhex(text[: size - size % 2])
    from_end = bytes.fromhex(text[size % 2 :])
    states = [0]
    for index, byte in enumerate(from_start):
        states.append(_after(states[-1], 0 if index in (6, 7) else byte))
    needed = [int.from_bytes(from_start[6:8], "big")]
    for byte in reversed(from_end):
        needed.append(_before(needed[-1], byte))

    found = set()
    for whole in (n for n in range(size - 2, size + 3) if n % 2 == 0):
        # a slip in the header, which follows from the payload
        found.add(_with_header(bytes.fromhex(text[size - (whole - 2 * _HEADER) :])))
        for at in range(_HEADER, min(whole // 2 - 1, len(states))):  # two bytes of the payload
            rest = whole // 2 - at - 2
            pair = _two_bytes(states[at], needed[rest]).hex().upper()
            found.add(text[: 2 * at] + pair + text[size - 2 * rest :])
    return sorted(
        one
        for one in found
        if int(one[10:12], 16) == (len(one) // 2 - _HEADER) % 256 and is_one_slip(text, one)
    )
