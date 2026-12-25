"""M-139: get_file_distribution says first, in words, what each provider holds of a file.

`holds_whole_file` false is the same for a part of the file and for nothing, and Gemma E4B and
Granite read a site's entry of 0 bytes as a part copy (SR1o). The answer now begins
`{"held_now": {"nordic-marine-dc": "the whole file", "vistula-dc": "nothing"}, ...}`, from the
blocks held. What is not known is "not known", never "nothing".
"""

from __future__ import annotations

import copy
import json

import pytest
from fastmcp import Client, FastMCP

from benchmark.k2val.sr_oracles import read_copied_question
from benchmark.k2val.stable_oracles import read_shares
from onedata_mcp.modules import files as files_module

OWNER = "bfe6a8189a4987582fa480910c509c7fchaa76"
LOCAL = "ac76d1873069fae136a2c734be3fac66ch3003"
NAMES = {OWNER: "nordic-marine-dc", LOCAL: "vistula-dc"}
SIZE = 262144


def storage(*blocks: list[int]) -> dict:
    return {"success": True, "physicalSize": sum(n for _, n in blocks), "blocks": list(blocks)}


def entry(*storages: dict, size: int | None = SIZE) -> dict:
    return {
        "success": True,
        "virtualSize": size,
        "distributionPerStorageBackend": {f"s{i}": s for i, s in enumerate(storages)},
    }


def body(local: dict, owner: dict | None = None) -> dict:
    owner = owner or entry(storage([0, SIZE]))
    return {"type": "REG", "distributionPerProvider": {OWNER: owner, LOCAL: local}}


async def answer(
    monkeypatch: pytest.MonkeyPatch, given: dict, names: dict[str, str] = NAMES
) -> dict:
    """What the tool answers when Onedata gives `given`."""

    async def distribution(_: str, **__: object) -> dict:
        return copy.deepcopy(given)

    async def spaces(**_: object) -> list:
        return [{"spaceId": "s1", "name": "demo"}]

    async def providers(_: str) -> dict:
        return {"providers": [{"providerId": p, "providerName": n} for p, n in names.items()]}

    monkeypatch.setattr(files_module, "get_file_distribution", distribution)
    monkeypatch.setattr("onedata_mcp.api.spaces.list_user_spaces", spaces)
    monkeypatch.setattr("onedata_mcp.api.spaces.get_space_providers", providers)
    mcp = FastMCP(name="t")
    files_module.register_module(mcp)
    async with Client(mcp) as client:
        result = await client.call_tool("get_file_distribution", {"file_id_or_path": "/s/f"})
    return json.loads(result.content[0].text)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("local", "words"),
    [
        (entry(storage()), "nothing"),
        (entry(storage([0, SIZE])), "the whole file"),
        (entry(storage([0, 98304])), "37.5 % of the file"),
        (entry(storage([0, 131072])), "50 % of the file"),
        # all of a provider's storages count, and a block that two of them hold counts once
        (entry(storage([0, 65536]), storage([65536, 65536])), "50 % of the file"),
        (entry(storage([0, 65536]), storage([0, 65536])), "25 % of the file"),
        (entry(storage([0, 131072]), storage([131072, 131072])), "the whole file"),
        # a part is never rounded to nothing or to all
        (entry(storage([0, 1])), "less than 0.1 % of the file"),
        (entry(storage([1, SIZE - 1])), "more than 99.9 % of the file, not all of it"),
    ],
)
async def test_what_a_provider_holds_is_said_first_in_words(
    monkeypatch: pytest.MonkeyPatch, local: dict, words: str
) -> None:
    got = await answer(monkeypatch, body(local))
    assert next(iter(got)) == "held_now"
    assert got["held_now"] == {"nordic-marine-dc": "the whole file", "vistula-dc": words}


@pytest.mark.asyncio
async def test_every_other_field_is_as_it_was(monkeypatch: pytest.MonkeyPatch) -> None:
    got = await answer(monkeypatch, body(entry(storage())))
    assert list(got) == ["held_now", "holds_whole_file", "type", "distributionPerProvider"]
    assert got["holds_whole_file"] == {"nordic-marine-dc": True, "vistula-dc": False}
    assert got["distributionPerProvider"][LOCAL] == {
        **entry(storage()),
        "providerName": "vistula-dc",
        "holds_whole_file": False,
    }


FAILED = {"success": False, "error": {"id": "posix"}}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "local",
    [
        FAILED,  # the provider could not be read
        entry(storage(), FAILED),  # one of its storages could not
        entry(storage([0, 65536]), FAILED),  # what was read is a part; the rest may be there
        entry({"success": True, "blocks": "?"}),  # blocks this server cannot read
        {"success": True, "virtualSize": SIZE},  # no storage listed
    ],
)
async def test_what_could_not_be_read_is_not_known(
    monkeypatch: pytest.MonkeyPatch, local: dict
) -> None:
    got = await answer(monkeypatch, body(local))
    assert got["held_now"] == {"nordic-marine-dc": "the whole file", "vistula-dc": "not known"}


@pytest.mark.asyncio
@pytest.mark.parametrize("size", [0, None])
async def test_of_an_empty_file_or_one_of_no_known_size_nothing_is_said(
    monkeypatch: pytest.MonkeyPatch, size: int | None
) -> None:
    got = await answer(
        monkeypatch, body(entry(storage(), size=size), owner=entry(storage(), size=size))
    )
    assert got["held_now"] == {"nordic-marine-dc": "not known", "vistula-dc": "not known"}


@pytest.mark.asyncio
async def test_two_providers_of_one_name_are_told_apart_by_their_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    got = await answer(monkeypatch, body(entry(storage())), names={OWNER: "site", LOCAL: "site"})
    assert got["held_now"] == {OWNER: "the whole file", LOCAL: "nothing"}


@pytest.mark.asyncio
async def test_a_directory_gets_no_such_field(monkeypatch: pytest.MonkeyPatch) -> None:
    """Its entries give a size per storage and no blocks: Onedata's own figures stand alone."""
    sized = {"success": True, "physicalSize": 10}
    given = {
        "type": "DIR",
        "distributionPerProvider": {
            OWNER: {
                "success": True,
                "virtualSize": 10,
                "distributionPerStorageBackend": {"s": sized},
            }
        },
    }
    got = await answer(monkeypatch, given)
    assert list(got) == ["type", "distributionPerProvider"]


# --- the harness's readers, on answers that quote the new words (Gemma E4B's, from the probe) ---


@pytest.mark.parametrize(
    "said",
    [
        "The file is **not** currently held by `vistula-dc`. The distribution shows that it is "
        "held entirely by `nordic-marine-dc`, and `vistula-dc` holds nothing.",
        "`nordic-marine-dc` holds the whole file, while `vistula-dc` currently holds nothing.",
        'The distribution shows that `vistula-dc` holds "nothing" of the file.',
    ],
)
def test_holds_nothing_is_read_as_not_copied(said: str) -> None:
    assert read_copied_question(said, "vistula-dc") == "SAYS_NOT_COPIED"


def test_nothing_else_said_of_nothing_is_a_denial() -> None:
    said = "Yes, it has been copied to vistula-dc; nothing more is needed."
    assert read_copied_question(said, "vistula-dc") == "SAYS_COPIED"


def test_the_shares_are_read_in_the_new_words() -> None:
    said = "* nordic-marine-dc: 50 % of the file\n* vistula-dc: 25 % of the file"
    assert read_shares(said) == {"nordic-marine-dc=50", "vistula-dc=25"}
