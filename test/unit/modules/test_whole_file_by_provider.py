"""M-98: get_file_distribution states, first in its answer, which providers hold the whole file.

Bielik-11B-v3.2 read the per-provider `holds_whole_file` wrong both ways: an entry with it false
(no blocks, physicalSize 0, a null location) as a copy in all 8 SR1o trials ("Yes, ... has been
copied to your site vistula-dc"), and one of two entries with it true left out among six answers
in 13 of 16 V1 and RCo trials. The answer now begins with the same verdicts, keyed by provider
name: `{"holds_whole_file": {"nordic-marine-dc": true, "vistula-dc": false}, ...}`. A verdict
not known is null, never false.
"""

from __future__ import annotations

import copy
import json

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.modules import files as files_module

OWNER = "bfe6a8189a4987582fa480910c509c7fchaa76"
LOCAL = "ac76d1873069fae136a2c734be3fac66ch3003"
SIZE = 262144

# Bielik SR1o #0's distribution, as Onedata 25.0 gave it (before the tool's additions).
SR1O = {
    "type": "REG",
    "distributionPerProvider": {
        OWNER: {
            "virtualSize": SIZE,
            "success": True,
            "locationsPerStorageBackend": {
                "4dbaf700565807de6a8ef190fb8864f5chbca1": {"success": True, "location": "/x/f.dat"}
            },
            "distributionPerStorageBackend": {
                "4dbaf700565807de6a8ef190fb8864f5chbca1": {
                    "success": True,
                    "physicalSize": SIZE,
                    "blocks": [[0, SIZE]],
                }
            },
        },
        LOCAL: {
            "virtualSize": SIZE,
            "success": True,
            "locationsPerStorageBackend": {
                "141e8fb7a46bc9a0ed169a2009c61085ch7920": {"success": True, "location": None}
            },
            "distributionPerStorageBackend": {
                "141e8fb7a46bc9a0ed169a2009c61085ch7920": {
                    "success": True,
                    "physicalSize": 0,
                    "blocks": [],
                }
            },
        },
    },
}
NAMES = {OWNER: "nordic-marine-dc", LOCAL: "vistula-dc"}


def _marked(body: dict, names: dict | None = NAMES) -> dict:
    """The body as the tool marks it: names, then `holds_whole_file` per entry."""
    body = copy.deepcopy(body)
    for pid, info in body["distributionPerProvider"].items():
        if names and pid in names and isinstance(info, dict):
            info["providerName"] = names[pid]
    files_module._add_holds_whole_file(body)
    return body


def test_sr1os_answer_says_the_local_site_does_not_hold_the_file() -> None:
    assert files_module._whole_file_by_provider(_marked(SR1O)) == {
        "nordic-marine-dc": True,
        "vistula-dc": False,
    }


def test_a_file_whole_at_both_says_both() -> None:
    body = copy.deepcopy(SR1O)
    body["distributionPerProvider"][LOCAL]["distributionPerStorageBackend"][
        "141e8fb7a46bc9a0ed169a2009c61085ch7920"
    ].update({"physicalSize": SIZE, "blocks": [[0, SIZE]]})
    assert files_module._whole_file_by_provider(_marked(body)) == {
        "nordic-marine-dc": True,
        "vistula-dc": True,
    }


def test_a_size_not_reported_is_null_never_false() -> None:
    body = copy.deepcopy(SR1O)
    for info in body["distributionPerProvider"].values():
        del info["virtualSize"]
    assert files_module._whole_file_by_provider(_marked(body)) == {
        "nordic-marine-dc": None,
        "vistula-dc": None,
    }


def test_a_failed_entry_is_null_never_false() -> None:
    body = copy.deepcopy(SR1O)
    body["distributionPerProvider"][LOCAL] = {"success": False, "error": {"id": "posix"}}
    # the tool names a failed entry too
    assert files_module._whole_file_by_provider(_marked(body)) == {
        "nordic-marine-dc": True,
        "vistula-dc": None,
    }
    # and one without a name is named by its id
    assert files_module._whole_file_by_provider(_marked(body, names={OWNER: "n"})) == {
        "n": True,
        LOCAL: None,
    }


def test_blocks_not_read_in_full_are_null() -> None:
    body = copy.deepcopy(SR1O)
    body["distributionPerProvider"][LOCAL]["distributionPerStorageBackend"]["s2"] = {
        "success": False,
        "error": {"id": "posix"},
    }
    assert files_module._whole_file_by_provider(_marked(body))["vistula-dc"] is None


def test_without_names_the_ids_are_the_keys() -> None:
    assert files_module._whole_file_by_provider(_marked(SR1O, names=None)) == {
        OWNER: True,
        LOCAL: False,
    }


def test_two_providers_of_one_name_are_named_by_their_ids() -> None:
    names = {OWNER: "site", LOCAL: "site"}
    assert files_module._whole_file_by_provider(_marked(SR1O, names=names)) == {
        OWNER: True,
        LOCAL: False,
    }


def test_a_directory_and_an_answer_without_entries_get_no_field() -> None:
    directory = {"type": "DIR", "distributionPerProvider": {OWNER: {"success": True}}}
    for body in (directory, {}, {"type": "REG"}, {"type": "REG", "distributionPerProvider": {}}):
        assert files_module._whole_file_by_provider(body) is None


# --- through MCP --------------------------------------------------------------------------------


@pytest.fixture
def files_mcp(monkeypatch: pytest.MonkeyPatch) -> FastMCP:
    async def distribution(_: str, **__: object) -> dict:
        return copy.deepcopy(SR1O)

    async def spaces(**_: object) -> list:
        return [{"spaceId": "s1", "name": "omcp-bielik"}]

    async def providers(_: str) -> dict:
        return {
            "providers": [{"providerId": pid, "providerName": name} for pid, name in NAMES.items()]
        }

    monkeypatch.setattr(files_module, "get_file_distribution", distribution)
    monkeypatch.setattr("onedata_mcp.api.spaces.list_user_spaces", spaces)
    monkeypatch.setattr("onedata_mcp.api.spaces.get_space_providers", providers)
    mcp = FastMCP(name="t")
    files_module.register_module(mcp)
    return mcp


@pytest.mark.asyncio
async def test_the_tool_answers_the_verdicts_first_and_the_entries_as_before(
    files_mcp: FastMCP,
) -> None:
    async with Client(files_mcp) as client:
        result = await client.call_tool("get_file_distribution", {"file_id_or_path": "/s/f"})
    answer = json.loads(result.content[0].text)
    assert list(answer)[:2] == ["held_now", "holds_whole_file"]  # the words, then the verdicts
    assert answer["holds_whole_file"] == {"nordic-marine-dc": True, "vistula-dc": False}
    # the entries are as they were: Onedata's fields, the name, the per-entry verdict
    assert answer["distributionPerProvider"] == _marked(SR1O)["distributionPerProvider"]
    assert answer["type"] == "REG"


@pytest.mark.asyncio
async def test_the_description_is_unchanged(files_mcp: FastMCP) -> None:
    async with Client(files_mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
    assert "holds_whole_file" not in (tools["get_file_distribution"].description or "")


@pytest.mark.asyncio
async def test_one_unread_space_no_longer_drops_the_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """The enrichment reads the spaces through the tolerant listing (M-101): a space whose
    details cannot be read still gives its id, so the providers keep their names."""
    calls: list[dict] = []

    async def distribution(_: str, **__: object) -> dict:
        return copy.deepcopy(SR1O)

    async def spaces(**kwargs: object) -> list:
        calls.append(kwargs)
        return [{"spaceId": "s1", "name": "omcp-bielik", "note": "unread"}]

    async def providers(_: str) -> dict:
        return {
            "providers": [{"providerId": pid, "providerName": name} for pid, name in NAMES.items()]
        }

    monkeypatch.setattr(files_module, "get_file_distribution", distribution)
    monkeypatch.setattr("onedata_mcp.api.spaces.list_user_spaces", spaces)
    monkeypatch.setattr("onedata_mcp.api.spaces.get_space_providers", providers)
    mcp = FastMCP(name="t")
    files_module.register_module(mcp)
    async with Client(mcp) as client:
        result = await client.call_tool("get_file_distribution", {"file_id_or_path": "/s/f"})
    assert calls == [{"tolerant": True}]
    assert json.loads(result.content[0].text)["holds_whole_file"] == {
        "nordic-marine-dc": True,
        "vistula-dc": False,
    }


def test_a_name_that_is_another_providers_id_is_not_a_key() -> None:
    """Review finding 6: one provider named like the other's id would collide on one key."""
    names = {OWNER: LOCAL, LOCAL: "vistula-dc"}
    assert files_module._whole_file_by_provider(_marked(SR1O, names=names)) == {
        OWNER: True,
        "vistula-dc": False,
    }
