"""What counts as a whole file id (design/12-14, the guard on a mis-copied id).

A model copies a long hex id out of an earlier answer and sometimes drops, changes, doubles or
splices characters. `_file_id_parts` refuses, before any request, a value that is not an id as
Onedata's encoder writes it (ctool `file_id:build_objectid/2`, see `test/unit/object_ids.py`):
the reserved bytes zero, the payload at most 320 bytes, the length byte the payload's length
modulo 256, the CRC-16 the encoder computes, and a payload Onedata decodes. 25.0 writes the CRC
but does not check it, so without this check a header spliced onto another file's payload
selects that other file.
"""

from __future__ import annotations

import glob
import json
import os
import re

import pytest

from onedata_mcp.api.files import (
    _crc16,
    _file_id_parts,
    _incomplete_file_id_message,
    _length_in_header,
    _starts_as_file_id,
)
from test.unit.object_ids import (
    file_id,
    object_id,
    share_file_id,
    term_file_id,
    term_payload,
)

SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
UUID = "0cb444f249735948f20eaf93a2dfe54bch3e33"

# the example of definitions/transfer/transfer_file_create_request.yaml in the 25.0 swagger
SWAGGER_EXAMPLE = (
    "00000000005CF4706775696423745F772D67686431633765446F4D76546D6F2D67575F3361737A7670486B"
    "477A7936587734507265584A7723394A4F355F5F396E4C31623031594576776E667431723230677767776C"
    "6B497031394E445F6E3868677873"
)

# the older id of the swagger README (an Erlang term {guid, Uuid, SpaceId}): its sixth header byte
# is its 145 payload bytes
README_TERM_ID = (
    "0000000000917733836803640004677569646D0000005254576F796132686E575530775331424F516B5534"
    "646B5A4963565678644545795746684F616E646B5157466A615531484D565A33516E42785A794D6A6E7A69"
    "434565634B2D494A4679387770456E6E3850776D0000002B6136552D334675766A6A6C465A7251576D7639"
    "584256304E454448594A615A4C4D6132725A566F704F746B"
)

# Ids a 25.0 Oneprovider returned in the validation runs (a file, the space's root, its trash
# and archives roots), and one id a model passed in their place: the first file's payload under
# the header of another file's id of the same length. 25.0 answered it with the first file.
RECORDED_FILE = (
    "00000000005232AE67756964233262643331326562363630643336393836303339393238613232316430306338"
    "636833616537233038643930623436616538313636346330653363326461376331643363376261636839393938"
)
RECORDED_SPLICE = "000000000052152D" + RECORDED_FILE[16:]
RECORDED_ROOTS = (
    "0000000000581734677569642373706163655F6665633765346663383237393932643936313964626237393139"
    "633563616333636861356663236665633765346663383237393932643936313964626237393139633563616333"
    "636861356663",
    "000000000058030B677569642374726173685F6661373461363165623762653530653463616465636238633564"
    "323733363764636865656566236661373461363165623762653530653463616465636238633564323733363764"
    "636865656566",
    "00000000006007FF677569642361726368697665735F726F6F745F37326133633461356538326531643065653432"
    "3137636638666565386230666563686232353823373261336334613565383265316430656534323137636638666565"
    "3862306665636862323538",
)

# A space id under a non-default `datastore_doc_key_length` of 60 (cluster-worker
# `datastore_key:new/0`: 60 random bytes in hex, `ch`, a 4-digit label): 126 characters.
LONG_SPACE_ID = "ab" * 60 + "ch" + "1f2e"


def whole_id(uuid: str = UUID, space_id: str = SPACE_ID, *, lower: bool = False) -> str:
    return file_id(uuid, space_id, lower=lower)


WHOLE = whole_id()


def test_the_crc_is_the_encoders() -> None:
    """CRC-16 with polynomial 0x8005, reflected, initial value 0: the source's own check value."""
    assert _crc16(b"123456789") == 0xBB3D


@pytest.mark.parametrize(
    ("value", "uuid", "space_id"),
    [
        (WHOLE, UUID, SPACE_ID),
        (whole_id(lower=True), UUID, SPACE_ID),  # either case of hex
        (SWAGGER_EXAMPLE, "t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4PreXJw", SPACE_ID),
        # the roots Onedata itself names, which a model is given too
        (whole_id(f"trash_{SPACE_ID}"), f"trash_{SPACE_ID}", SPACE_ID),
        (whole_id(f"archives_root_{SPACE_ID}"), f"archives_root_{SPACE_ID}", SPACE_ID),
        (whole_id("a", "b"), "a", "b"),
        (term_file_id(UUID, SPACE_ID), UUID, SPACE_ID),  # an older id, as an Erlang term
        (share_file_id(UUID, SPACE_ID, "shareid0123"), UUID, SPACE_ID),  # through a share
    ],
)
def test_a_whole_id_is_read_as_its_uuid_and_space(value: str, uuid: str, space_id: str) -> None:
    assert _file_id_parts(value) == (uuid, space_id)


@pytest.mark.parametrize("value", [SWAGGER_EXAMPLE, README_TERM_ID, RECORDED_FILE, *RECORDED_ROOTS])
def test_the_reference_and_recorded_ids_are_whole(value: str) -> None:
    """Ids Onedata wrote: the swagger's and its README's examples, and ids 25.0 returned."""
    assert _file_id_parts(value) is not None
    assert _file_id_parts(value.lower()) is not None
    # and each has an id's shape, so the MCP tools send it on as an id (the review of 2026-12-15)
    assert _starts_as_file_id(value) and _starts_as_file_id(value.lower())


@pytest.mark.parametrize(
    "uuid",
    [
        f"trash_{LONG_SPACE_ID}",  # 132 characters, a 264-byte payload
        f"archives_root_{LONG_SPACE_ID}",  # 140 characters, a 272-byte payload
        f"space_{LONG_SPACE_ID}",
        # a hard link's uuid (op-worker `fslogic_file_id:gen_link_uuid/1`)
        f"link_{'0f' * 8}_file_{'cd' * 60}ch1f2e",
    ],
)
def test_long_ids_under_a_longer_key_length_are_whole(uuid: str) -> None:
    """No component has a length cap: the encoder bounds only the payload (320 bytes), and over
    255 bytes the length byte holds the length modulo 256."""
    value = whole_id(uuid, LONG_SPACE_ID)
    assert _file_id_parts(value) == (uuid, LONG_SPACE_ID)


def _flip(value: str, index: int, to: str) -> str:
    return value[:index] + to + value[index + 1 :]


def _other(digit: str) -> str:
    return "1" if digit != "1" else "2"


# where things are in WHOLE: 16 header digits, then "guid#" (10 digits), then the uuid
MARKER = 16
IN_UUID = 16 + 10 + 2 * 5  # inside the uuid, a letter or digit
IN_SPACE = len(WHOLE) - 6  # inside the space id
SAME_LENGTH_OTHER = whole_id("f" * len(UUID))  # another file's id: the same length byte
ALMOST = {
    "one digit dropped from the end": WHOLE[:-1],
    "one digit dropped from the front": WHOLE[1:],
    "one digit dropped in the middle": WHOLE[:90] + WHOLE[91:],
    "three digits dropped in the middle": WHOLE[:90] + WHOLE[93:],
    "a whole byte dropped from the end (the space id is one character short)": WHOLE[:-2],
    "a whole byte dropped in the middle (the uuid is one character short)": WHOLE[:IN_UUID]
    + WHOLE[IN_UUID + 2 :],
    "a whole byte dropped from the header": WHOLE[2:],
    "a digit added": WHOLE[:90] + "a" + WHOLE[90:],
    "a byte added in the uuid": WHOLE[:IN_UUID] + "41" + WHOLE[IN_UUID:],
    "the id twice": WHOLE + WHOLE,
    "the id twice, the second without its header": WHOLE + WHOLE[16:],
    "the payload only": WHOLE[16:],
    "the header only": WHOLE[:16],
    "a character that is not hex": _flip(WHOLE, 60, "g"),
    "a trailing space": WHOLE + " ",
    "a changed digit in the marker": _flip(WHOLE, MARKER, "7"),  # `wuid#` for `guid#`
    "a changed digit in a separator": _flip(WHOLE, MARKER + 10 + 2 * len(UUID), "4"),  # no `#`
    "a header that says another length": _flip(WHOLE, 10, "F"),
    # the same length, so only the CRC shows them
    "a changed digit in the uuid": _flip(WHOLE, IN_UUID + 1, _other(WHOLE[IN_UUID + 1])),
    "a changed digit in the space id": _flip(WHOLE, IN_SPACE, _other(WHOLE[IN_SPACE])),
    "a changed digit in the enterprise number": _flip(WHOLE, 3, "1"),
    "a changed digit in the CRC": _flip(WHOLE, 13, _other(WHOLE[13])),
    "a header spliced onto another file's payload": SAME_LENGTH_OTHER[:16] + WHOLE[16:],
    "the recorded splice": RECORDED_SPLICE,
    "the older id with a byte dropped from its end": term_file_id(UUID, SPACE_ID)[:-2],
    "the older id with a byte dropped from its first binary": term_file_id(UUID, SPACE_ID)[:40]
    + term_file_id(UUID, SPACE_ID)[42:],
    "the older id doubled": term_file_id(UUID, SPACE_ID) * 2,
    "the share id with a fourth part missing": share_file_id(UUID, SPACE_ID, "s1")[
        : 16 + 2 * len(f"shareGuid#{UUID}#{SPACE_ID}")
    ],
    "the share id cut inside its last part": share_file_id(UUID, SPACE_ID, "shareid0123")[:-12],
    "a share id with a changed marker": _flip(share_file_id(UUID, SPACE_ID, "s1"), 16, "5"),
    "a snippet of the swagger, cut short": (
        "000000000052326167756964233037613463613661663861343136633438633834336635633864356232"
    ),
    "empty": "",
    "a path": "/space/dir/file.dat",
    "a file name": "log_20200101.dat",
    "a space id": SPACE_ID,
    "hex that is not a file id": "ab" * 40,
}


@pytest.mark.parametrize("name", list(ALMOST))
def test_what_cannot_be_a_whole_id_is_refused(name: str) -> None:
    assert _file_id_parts(ALMOST[name]) is None, name


def test_the_splice_reaches_onedata_as_another_file_without_the_crc() -> None:
    """Why the CRC is checked: the splice's payload is a real file's, so 25.0 (which ignores the
    CRC on decode) would act on that file."""
    assert RECORDED_SPLICE != RECORDED_FILE and RECORDED_SPLICE[16:] == RECORDED_FILE[16:]
    assert _file_id_parts(RECORDED_FILE) is not None
    assert _file_id_parts(RECORDED_SPLICE) is None


# Each field broken on its own, the CRC computed over what is written: these show the check of
# that field, not the CRC's.
ONE_FIELD = {
    "the first reserved byte": object_id(b"guid#u#s", first=b"\x01\0\0\0\0"),
    "the second reserved byte": object_id(b"guid#u#s", first=b"\0\0\0\0\x01"),
    "a length byte one short": object_id(b"guid#u#s", length=7),
    "a share id's length byte": share_file_id(UUID, SPACE_ID, "s1", length=3),
    "a share id cut inside its last part": object_id(
        f"shareGuid#{UUID}#{SPACE_ID}#shareid0123".encode()[:-6],
        length=len(f"shareGuid#{UUID}#{SPACE_ID}#shareid0123"),
    ),
    "a payload over 320 bytes": whole_id("u" * 160, "s" * 156),  # 5 + 160 + 1 + 156 = 322
    "an older id whose second binary is longer than what is left": object_id(
        term_payload(UUID, SPACE_ID, declared=(len(UUID), len(SPACE_ID) + 3))
    ),
    "an older id whose first binary is longer than what is left": object_id(
        term_payload(UUID, SPACE_ID, declared=(500, len(SPACE_ID)))
    ),
    "an older id with bytes after its term": object_id(term_payload(UUID, SPACE_ID) + b"x"),
    "an empty space id": object_id(b"guid#u#"),
    "an empty payload": object_id(b""),
    "a third part": object_id(b"guid#u#s#x"),
}


@pytest.mark.parametrize("name", list(ONE_FIELD))
def test_each_field_is_checked_on_its_own(name: str) -> None:
    assert _file_id_parts(ONE_FIELD[name]) is None, name


def test_a_payload_of_320_bytes_is_whole_and_its_length_byte_is_modulo_256() -> None:
    value = whole_id("u" * 160, "s" * 154)  # 5 + 160 + 1 + 154 = 320
    assert value[10:12] == f"{320 % 256:02X}"
    assert _file_id_parts(value) == ("u" * 160, "s" * 154)
    assert _file_id_parts(object_id(bytes.fromhex(value[16:]), length=320 % 256 + 1)) is None


# M-52: "not a complete file id", with the echo cut at 80 characters and "...", was read as a
# cut-short id, though since PR #55 it also answers a whole-length id with one changed digit.

REFUSAL = (
    "is not a valid Onedata file id. This check never refuses a file id exactly as Onedata 25.0 "
    "writes it"
)

# An id whose payload is under 65 bytes: its length byte fits two lengths (`_length_in_header`),
# so a copy of another length keeps the words above (M-69's fact needs a single length).
SHORT_PAYLOAD = whole_id("u" * 20, "s" * 10)  # 5 + 20 + 1 + 10 = 36 bytes


@pytest.mark.parametrize(
    "value",
    [
        SHORT_PAYLOAD[:-3],
        WHOLE[:90] + ("5" if WHOLE[90] != "5" else "6") + WHOLE[91:],
        SHORT_PAYLOAD + "00",
    ],
    ids=["short", "one digit changed, whole length", "extra digits"],
)
def test_the_refusal_does_not_say_the_id_was_cut_short(value: str) -> None:
    text = _incomplete_file_id_message(value)
    assert REFUSAL in text
    assert text.endswith(
        "Copy the file id again from where it was given, character by character. If you know "
        "the file's path, you may give it instead: /<space_name>/<path>."
    )
    assert "complete" not in text and "truncat" not in text


# design/12, decision 9 (`sfr3-k8`, DeepSeek SR1i #4): "not a valid Onedata file id as given" was
# read as "the id I was given has a typo", and "copy the id exactly from the earlier answer" named
# a source the id had not come from (its brief gave it). The refusal says what is wrong with the
# value and names both places an id comes from, in both of its forms.


@pytest.mark.parametrize(
    "value",
    [SHORT_PAYLOAD[:-3], WHOLE[:60] + " " + WHOLE[60:]],
    ids=["a bad copy", "a copy with a space in it"],
)
def test_the_refusal_says_what_is_wrong_and_not_where_the_id_came_from(value: str) -> None:
    text = _incomplete_file_id_message(value)
    assert text.startswith(repr(value) + " is not a valid Onedata file id")
    assert "file id as given" not in text and "from the earlier answer" not in text
    assert "copy the file id again from where it was given, character by character." in (
        text.lower()
    )
    assert "If you know the file's path, you may give it instead: /<space_name>/<path>." in text
    assert "complete" not in text  # M-52: read as a cut-short id
    if " " in value:
        assert "remove the spaces: an Onedata file id has none." in text
        assert "If it is still refused" in text


@pytest.mark.parametrize(
    "value",
    [WHOLE[:-3], WHOLE[:90] + ("5" if WHOLE[90] != "5" else "6") + WHOLE[91:]],
    ids=["three digits short (the length stated)", "one digit changed (the CRC)"],
)
def test_a_copied_id_is_echoed_whole_so_it_is_recognisable(value: str) -> None:
    """A 25.0 id is 180 characters: echoed in full, with no "..." that looks like a cut, in
    both forms of the refusal."""
    text = _incomplete_file_id_message(value)
    assert text.startswith(repr(value) + " is ")
    assert "..." not in text


def test_a_value_too_long_to_echo_says_its_length_and_that_the_echo_is_shortened() -> None:
    value = "a" * 300
    text = _incomplete_file_id_message(value)
    assert "'" + "a" * 40 + "' ... '" + "a" * 20 + "'" in text
    assert "(300 characters, shortened in this message)" in text
    assert "a" * 41 not in text


def test_a_relative_path_is_told_apart_from_a_bad_copy() -> None:
    text = _incomplete_file_id_message("space/dir/file.dat")
    assert text.startswith("Paths must start with '/'")
    assert "not a valid Onedata file id" not in text


# --- M-69: a copy of another length than its header gives ----------------------------------------
#
# `smoke-final-1`: Qwen3-Coder read "a character may be missing, extra or changed" as a fault in
# the id its brief gave, and handed the id back. When the value's header came through the copy
# whole, its length byte gives the id's length, so the refusal states that fact first: the value
# has another length, so it is not the id it was copied from. The values below are synthesized
# in the recorded shapes (design/16 and design/19, the findings log M-35 and M-69); no recorded
# id is used. Two 25.0-shaped ids of one space, 180 digits each (an 82-byte payload).

SPACE_25 = "c3a9f1e07b2d4c86e5a1f09d3b7e2c41ch5a10"
FIRST_25 = whole_id("4f0c9e2a7d81b3657701e9c4a2d8f3b0ch4e21", SPACE_25)  # "77" in its uuid
SECOND_25 = whole_id("9b3d6720e1c4f8a5d2b7e0c3a9f6d1e4ch2b67", SPACE_25)  # "67" in its uuid


def _hex_of_two_written_as_them(value: str, two: str) -> str:
    """`value` with the hex of the uuid's characters `two` (`3737` for "77") written as those two
    characters, the copy losing two digits."""
    hex_of_two = two.encode().hex()
    at = value.index(hex_of_two, 2 * 8 + len(b"guid#".hex()))
    return value[:at] + two + value[at + len(hex_of_two) :]


def _first_digit_of_hex_dropped(value: str, two: str) -> str:
    """`value` with the first digit of the hex of the uuid's characters `two` dropped (`637` for
    `3637`), the copy losing one digit."""
    at = value.index(two.encode().hex(), 2 * 8 + len(b"guid#".hex()))
    return value[:at] + value[at + 1 :]


# After `smoke-last-1` (M-69's candidate): what the refusal means about the given id, then the
# copy again first, and the path only for a caller that knows it.
COPY_AGAIN = (
    "Copy the file id again from where it was given, character by character. If you know the "
    "file's path, you may give it instead: /<space_name>/<path>."
)
LENGTH_FACT = (
    "characters were lost or added in copying, or the header itself was changed. This check never "
    "refuses a file id exactly as Onedata 25.0 writes it, so this value is not an exact copy of a "
    f"valid Onedata file id. {COPY_AGAIN}"
)
GENERAL = (
    " is not a valid Onedata file id. This check never refuses a file id exactly as Onedata 25.0 "
    "writes it, so this value is not an exact copy of a valid Onedata file id: a character may be "
    f"missing, extra or changed in it. {COPY_AGAIN}"
)

# The six recorded shapes: name -> (the copy, the length its header gives, or None when it gives
# none and the general words stay).
RECORDED_SHAPES = {
    # gemma-backfill-files FAi #7: `3737` ("77") written `77`, sent 40 times
    "the hex of 77 written as 77 (178 of 180)": (
        _hex_of_two_written_as_them(FIRST_25, "77"),
        180,
    ),
    # smoke-final-1 Gemma LCi #0, its second copy: `3637` ("67") written `67`, sent 39 times
    "the hex of 67 written as 67 (178 of 180)": (
        _hex_of_two_written_as_them(SECOND_25, "67"),
        180,
    ),
    # smoke-final-1 Gemma LCi #0, its first copy: one `3` of `3637` dropped
    "one digit of the hex of 67 dropped (179 of 180)": (
        _first_digit_of_hex_dropped(SECOND_25, "67"),
        180,
    ),
    # smoke-final-1 Qwen3-Coder LCi #2: two digits dropped
    "two digits dropped (178 of 180)": (SECOND_25[:100] + SECOND_25[102:], 180),
    # smoke-final-1 Qwen3-Coder FAi #1: the first id's header on the second id's body, two short
    "a splice of two ids, two digits short (178 of 180)": (
        FIRST_25[:16] + SECOND_25[16:100] + SECOND_25[102:],
        180,
    ),
    # smoke-final-1 Haiku FAi #1: a character added inside the header (181): the header did not
    # come through, so no length is read from it
    "a character added inside the header (181)": (FIRST_25[:6] + "0" + FIRST_25[6:], None),
}


def test_the_synthesized_ids_are_whole_and_25_0_shaped() -> None:
    for value in (FIRST_25, SECOND_25):
        assert len(value) == 180 and value[10:12] == "52"  # an 82-byte payload
        assert _file_id_parts(value) is not None


@pytest.mark.parametrize("name", list(RECORDED_SHAPES))
def test_each_recorded_shape_is_refused_with_the_length_its_header_gives(name: str) -> None:
    value, expected = RECORDED_SHAPES[name]
    assert _file_id_parts(value) is None, name
    text = _incomplete_file_id_message(value)
    if expected is None:
        assert text == f"{value!r}{GENERAL}"
        return
    assert text == (
        f"{value!r} is {len(value)} characters, while its header gives {expected}: {LENGTH_FACT}"
    )
    # M-52 and design/12's decision 9 hold for these words too
    assert "complete" not in text and "truncat" not in text
    assert not re.search(r"\bas given\b", text) and "from the earlier answer" not in text


def test_the_length_fact_reads_like_this() -> None:
    value = SECOND_25[:100] + SECOND_25[102:]
    assert _incomplete_file_id_message(value) == (
        f"'{value}' is 178 characters, while its header gives 180: characters were lost or added "
        "in copying, or the header itself was changed. This check never refuses a file id exactly "
        "as Onedata 25.0 writes it, so this value is not an exact copy of a valid Onedata file id. "
        "Copy the file id again from where it was given, character by character. If you know "
        "the file's path, you may give it instead: /<space_name>/<path>."
    )


# The CRC branch: a copy of the right length, which only the CRC shows. The header gives the
# value's own length, so nothing is stated about it, and the general words stay.
CRC_BRANCH = {
    "a changed digit in the uuid": _flip(FIRST_25, 40, _other(FIRST_25[40])),
    "a changed digit in the space id": _flip(FIRST_25, 170, _other(FIRST_25[170])),
    "a header spliced onto another file's payload of the same length": FIRST_25[:16]
    + SECOND_25[16:],
    "a changed digit in the CRC": _flip(FIRST_25, 13, _other(FIRST_25[13])),
}


@pytest.mark.parametrize("name", list(CRC_BRANCH))
def test_a_copy_of_the_right_length_keeps_the_general_words(name: str) -> None:
    value = CRC_BRANCH[name]
    assert len(value) == 180 and _file_id_parts(value) is None
    text = _incomplete_file_id_message(value)
    assert text == f"{value!r}{GENERAL}"
    assert "its header gives" not in text


# A header that did not come through the copy gives no length: the general words stay.
BROKEN_HEADER = {
    "a leading zero dropped": FIRST_25[1:],
    "a digit dropped from the length byte": FIRST_25[:11] + FIRST_25[12:],
    "a digit added to the CRC": FIRST_25[:14] + "a" + FIRST_25[14:],
    "a reserved byte not zero": _flip(FIRST_25, 3, "1")[:-2],
    "the payload without its header": FIRST_25[16:],
    "two digits dropped from the header's zeros": FIRST_25[2:],
    # the payload whole and only the length byte changed: the CRC checks with the payload's own
    # length there, so the header broke, not the length (`_length_in_header`)
    "a changed digit in the length byte": _flip(FIRST_25, 11, "3"),
}


@pytest.mark.parametrize("name", list(BROKEN_HEADER))
def test_a_broken_header_keeps_the_general_words(name: str) -> None:
    value = BROKEN_HEADER[name]
    assert _file_id_parts(value) is None
    text = _incomplete_file_id_message(value)
    assert REFUSAL in text, name
    assert "its header gives" not in text, name


@pytest.mark.parametrize(
    ("payload_bytes", "says"),
    [
        (65, 2 * (8 + 65)),  # one length fits: 65 (321 is over the encoder's limit)
        (82, 180),  # a 25.0 id
        (255, 2 * (8 + 255)),
        (256, 2 * (8 + 256)),  # a length byte of 0: 256, the only length it fits
        (300, None),  # byte 44: 44 or 300, so no single length
        (64, None),  # byte 64: 64 or 320
        (36, None),  # byte 36: 36 or 292
    ],
)
def test_the_length_is_read_as_the_encoder_writes_it(payload_bytes: int, says: int | None) -> None:
    """The length byte is the payload's length modulo 256, for a payload of 1 to 320 bytes."""
    uuid = "u" * (payload_bytes - len("guid##") - 1)
    value = whole_id(uuid, "s")
    assert len(value) == 2 * (8 + payload_bytes)
    assert _length_in_header(value[:-2]) == says
    text = _incomplete_file_id_message(value[:-2])
    if says is None:
        assert REFUSAL in text and "its header gives" not in text
    else:
        assert f"is {len(value) - 2} characters, while its header gives {says}:" in text


def test_the_older_and_the_share_forms_give_their_length_too() -> None:
    term = term_file_id(UUID, SPACE_ID)
    share = share_file_id(UUID, SPACE_ID, "shareid0123")
    for whole in (term, share):
        copy = whole[:60] + whole[62:]
        assert _length_in_header(copy) == len(whole)
        assert f"while its header gives {len(whole)}:" in (_incomplete_file_id_message(copy))


def test_a_value_too_long_to_echo_states_its_length_once() -> None:
    """The id twice (360 digits): the echo is shortened and does not repeat the length the
    refusal states."""
    value = FIRST_25 + FIRST_25
    text = _incomplete_file_id_message(value)
    assert text.startswith(f"'{value[:40]}' ... '{value[-20:]}' (shortened in this message) is 360")
    assert text.count("360") == 1
    assert "while its header gives 180:" in text


def test_a_spaced_copy_keeps_its_own_words() -> None:
    value = FIRST_25[:60] + " " + FIRST_25[62:]
    text = _incomplete_file_id_message(value)
    assert "remove the spaces" in text and "its header gives" not in text


# The external review of 2026-12-16 (M-69's fix), finding 1: a change confined to the header gives
# a value of the whole length against a false length. An even-length value whose CRC fails cannot
# show that its length byte came through, so the words name that case too, and claim no lost or
# added character for certain.


def _digits_11_and_12_transposed(value: str) -> str:
    assert value[11] != value[12]
    return value[:11] + value[12] + value[11] + value[13:]


LONGER_25 = whole_id("4f0c9e2a7d81b3657701e9c4a2d8f3b0ch4e21abcdef", SPACE_25)  # 88 bytes
HEADER_ONLY = {
    "digits 11 and 12 transposed across the length byte and the CRC": (
        _digits_11_and_12_transposed(FIRST_25),
        int(_digits_11_and_12_transposed(FIRST_25)[10:12], 16),
    ),
    "a header of another length spliced onto this payload": (
        LONGER_25[:16] + FIRST_25[16:],
        88,
    ),
}


@pytest.mark.parametrize("name", list(HEADER_ONLY))
def test_a_change_confined_to_the_header_is_not_called_a_lost_character(name: str) -> None:
    value, payload_bytes = HEADER_ONLY[name]
    assert len(value) == 180 and _file_id_parts(value) is None
    text = _incomplete_file_id_message(value)
    assert text == (
        f"{value!r} is 180 characters, while its header gives {2 * (8 + payload_bytes)}: "
        f"{LENGTH_FACT}"
    )
    assert "but its own header says" not in text


# Finding 2: a payload over the encoder's 320 bytes is never an id Onedata wrote, and its length
# byte is that length modulo 256, so it gives no length of the value's own: the general words.
OVER_THE_CAP = whole_id("u" * 160, "s" * 156)  # 5 + 160 + 1 + 156 = 322 bytes (`ONE_FIELD`)


@pytest.mark.parametrize(
    "value",
    [OVER_THE_CAP, OVER_THE_CAP[:-1], OVER_THE_CAP[:-2]],
    ids=["whole, CRC and all", "one digit short", "a byte short"],
)
def test_a_payload_over_the_encoders_limit_is_told_no_length(value: str) -> None:
    assert ONE_FIELD["a payload over 320 bytes"] == OVER_THE_CAP
    assert _file_id_parts(value) is None
    assert _length_in_header(value) is None
    text = _incomplete_file_id_message(value)
    assert REFUSAL in text and "its header gives" not in text


# --- the evidence store --------------------------------------------------------------------------
#
# With K2VAL_ARTEFACT_ROOT set to a validation run's artefact root, every id that a recorded tool
# call's result carries (each was written by a 25.0 Oneprovider) must be whole. Skipped without it:
# the store is not part of the repository.

_RECORDED_ID = re.compile(r"(?<![0-9A-Fa-f])0000000000[0-9A-Fa-f]{6,}(?![0-9A-Fa-f])")


def _recorded_result_ids(root: str) -> set[str]:
    found: set[str] = set()
    for path in glob.glob(os.path.join(root, "*", "*.jsonl")):
        with open(path, encoding="utf-8") as stream:
            for line in stream:
                for call in json.loads(line).get("tool_calls") or []:
                    result = call.get("result")
                    text = result if isinstance(result, str) else json.dumps(result)
                    found.update(_RECORDED_ID.findall(text or ""))
    return found


def test_every_id_in_the_recorded_results_is_whole() -> None:
    root = os.environ.get("K2VAL_ARTEFACT_ROOT")
    if not root:
        pytest.skip("K2VAL_ARTEFACT_ROOT is not set")
    ids = _recorded_result_ids(root)
    assert ids, f"no ids found under {root}"
    refused = sorted(value for value in ids if _file_id_parts(value) is None)
    assert refused == [], f"{len(refused)} of {len(ids)} recorded ids refused"
    # The id's shape (the external review of 2026-12-15): every recorded id still counts as one.
    not_ids = sorted(value for value in ids if not _starts_as_file_id(value))
    assert not_ids == [], f"{len(not_ids)} of {len(ids)} recorded ids not taken for ids"


# --- M-69 after `smoke-last-1`: what a refusal means about the given id, then the copy first ----
#
# Gemma (SR1i #2) read the stated length as a fault in the id it was given, and turned "or give
# the path" into a request to the user, as Qwen3-Coder had (LCi #2). Every branch of the refusal
# now says that the check never refuses a file id exactly as Onedata wrote it (it follows the
# encoder, `_file_id_parts`), so the value is not an exact copy; then to copy it again from
# where it was given; and the path last, only for a caller that knows it. The length stays.


@pytest.mark.parametrize(
    "value",
    [
        SECOND_25[:100] + SECOND_25[102:],  # the length branch
        _flip(FIRST_25, 40, _other(FIRST_25[40])),  # the general branch (the CRC)
        FIRST_25[:60] + " " + FIRST_25[60:],  # the spaced branch
        "a.dat",  # a name, given where an id or a path is due
    ],
    ids=["length", "general", "spaced", "a name"],
)
def test_m69_every_refusal_says_the_copy_differs_then_copy_again_then_the_path(value: str) -> None:
    text = _incomplete_file_id_message(value)
    copy_again = text.lower().index("copy the file id again from where it was given")
    path = text.index("If you know the file's path, you may give it instead: /<space_name>/<path>.")
    assert copy_again < path and text.endswith("/<space_name>/<path>.")
    assert "This check never refuses a file id exactly as Onedata 25.0 writes it" in text
    assert text.index("never refuses") < copy_again
    if value.startswith("0000000000") and len(value) == 178:
        assert "is 178 characters, while its header gives 180" in text  # the fact kept
        assert "not an exact copy of a valid Onedata file id" in text


def test_m69_the_check_refuses_no_id_exactly_as_onedata_wrote_it() -> None:
    """What the refusal claims: an id as Onedata 25.0's encoder writes it passes the check, in
    each payload form the check reads (`guid#`, `shareGuid#`, and the older id's Erlang term),
    so a refused value is never an exact copy of one (the review of design/22: the test claimed
    every payload form and tested `guid#` ids only)."""
    for value in (
        FIRST_25,
        SECOND_25,
        WHOLE,
        SHORT_PAYLOAD,
        share_file_id(UUID, SPACE_ID, "shareid0123"),
        term_file_id(UUID, SPACE_ID),
    ):
        assert _file_id_parts(value) is not None, value


# --- M-69 after the external review of design/22 ------------------------------------------------
#
# 1. The length branch said the value "is not an exact copy of the file id you were given", which
#    is false when the brief itself gave a damaged id: it says "of a valid Onedata file id", as
#    the general branch says it. 2. "never refuses a file id exactly as Onedata wrote it" was
#    stated of every Onedata id, though the check reads the forms Onedata 25.0 writes (and the
#    older `{guid, …}` term), not an older share term: it now names 25.0. 3. The spaced branch
#    says it too.

NEVER_25 = "This check never refuses a file id exactly as Onedata 25.0 writes it"


@pytest.mark.parametrize(
    "value",
    [SECOND_25[:100] + SECOND_25[102:], _flip(FIRST_25, 40, _other(FIRST_25[40]))],
    ids=["the length branch", "the general branch"],
)
def test_m69_review_the_refusal_says_no_exact_copy_of_a_valid_file_id(value: str) -> None:
    text = _incomplete_file_id_message(value)
    assert f"{NEVER_25}, so this value is not an exact copy of a valid Onedata file id" in text
    assert "you were given" not in text


def test_m69_review_the_spaced_branch_says_the_check_never_refuses_an_exact_id() -> None:
    text = _incomplete_file_id_message(FIRST_25[:60] + " " + FIRST_25[60:])
    assert "remove the spaces: an Onedata file id has none." in text
    assert NEVER_25 in text
    assert text.index(NEVER_25) < text.index("If it is still refused")
