"""The fake federation answers as Onedata 25.0 does, where a tool's definition promises something.

The fake once answered null for an attribute it did not know, and a copy of it refused
`jsonMetadata`, which 25.0 answers and our description of `attributes` offers: trials with models
then met a refusal that does not exist. The table below is what a real provider (25.0) said on
2026-12-28, asked for one name at a time: of a directory by read-only requests, and of regular
files in the stored trials. The live test `test_every_attribute_we_offer_is_answered` asks again.

Known to differ, and left: `GET /configuration` and the spaces' answers carry more keys on 25.0
(`version`, `domain`, `trashDirId`, `dirId` and others) that no tool reads; the ids are short; an
extended attribute is always null, since the fake holds JSON metadata only.
"""

from __future__ import annotations

import re

import httpx
import pytest

from onedata_mcp.modules.files import ATTRIBUTE_NAMES_DOC
from test.unit.k2val.fakefed import (
    API,
    ATTRIBUTES,
    LOCAL_HOST,
    LOCAL_ID,
    ZONE_HOST,
    FakeFed,
    Node,
)
from test.unit.k2val.whole_ids import SPACE as WHOLE_ID_SPACE

NONE = type(None)
# name -> its types for a directory, and for a regular file
ANSWERED: dict[str, tuple[set[type], set[type]]] = {
    **dict.fromkeys(("fileId", "index", "type", "name", "path"), ({str}, {str})),
    **dict.fromkeys(("activePermissionsType", "posixPermissions"), ({str}, {str})),
    **dict.fromkeys(("ownerUserId", "originProviderId"), ({str}, {str})),
    **dict.fromkeys(("effDatasetInheritancePath", "effQosInheritancePath"), ({str}, {str})),
    **dict.fromkeys(("acl", "directShareIds", "effProtectionFlags"), ({list}, {list})),
    "effDatasetProtectionFlags": ({list}, {list}),
    **dict.fromkeys(("hardlinkCount", "displayUid", "displayGid", "size"), ({int}, {int})),
    **dict.fromkeys(("creationTime", "atime", "mtime", "ctime"), ({int}, {int})),
    **dict.fromkeys(("hasCustomMetadata", "hasJsonMetadata"), ({bool}, {bool})),
    "localReplicationRate": ({float}, {float}),
    "isFullyReplicatedLocally": ({NONE}, {bool}),
    "parentFileId": ({str, NONE}, {str}),  # none for a space's root
    "jsonMetadata": ({NONE, dict}, {NONE, dict}),
    "aggregateQosStatus": ({NONE, str}, {NONE, str}),
    **dict.fromkeys(("conflictingName", "symlinkValue"), ({NONE}, {NONE})),
    **dict.fromkeys(("archiveRecallRootFileId", "xattr.none"), ({NONE}, {NONE})),
}


def offered() -> list[str]:
    """The names that our description of `attributes` offers."""
    lines = [line.split(":", 1)[1] for line in ATTRIBUTE_NAMES_DOC.splitlines()[1:]]
    names = [name.strip() for line in lines for name in line.split(",")]
    return [name for name in names if re.fullmatch(r"\w+", name)]


@pytest.fixture
def fed() -> FakeFed:
    fed = FakeFed()
    root = fed.add_space("sp")
    fed.nodes["dir"] = Node("dir", "d", root, "DIR")
    held = {LOCAL_ID: [[0, 5]]}
    fed.nodes["plain"] = Node("plain", "a.txt", "dir", "REG", 5, held, data=b"12345")
    fed.nodes["rich"] = Node("rich", "b.txt", "dir", "REG", 5, held, data=b"12345", meta={"k": 1})
    fed.nodes["empty"] = Node("empty", "e", root, "DIR")
    return fed


async def _get(fed: FakeFed, path: str, *names: str) -> httpx.Response:
    body = {"attributes": list(names)} if names else {}
    return await fed(httpx.Request("GET", f"{LOCAL_HOST}{API}{path}", json=body))


def test_our_description_offers_only_what_25_0_takes() -> None:
    assert len(offered()) == 27 and set(offered()) <= set(ATTRIBUTES)
    assert set(ANSWERED) - {"xattr.none"} == set(ATTRIBUTES) - {"xattr.*"}


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ANSWERED)
async def test_every_name_is_answered_with_25_0s_type(fed: FakeFed, name: str) -> None:
    for fid, types in zip(("dir", "plain", "rich"), (0, 1, 1), strict=True):
        answer = await _get(fed, f"/data/{fid}", name)
        assert answer.status_code == 200 and list(answer.json()) == [name]
        assert type(answer.json()[name]) in ANSWERED[name][types], (fid, answer.json())


@pytest.mark.asyncio
async def test_what_is_set_on_a_file_is_what_its_attributes_say(fed: FakeFed) -> None:
    names = ("hasCustomMetadata", "hasJsonMetadata", "jsonMetadata", "effQosInheritancePath")
    names += ("aggregateQosStatus",)
    assert (await _get(fed, "/data/plain", *names)).json() == dict(
        zip(names, (False, False, None, "none", None), strict=True)
    )
    fed.rules["q1"] = {"fileId": "rich", "status": "pending"}
    fed.rules["q2"] = {"fileId": "dir", "status": "fulfilled"}
    assert (await _get(fed, "/data/rich", *names)).json() == dict(
        zip(names, (True, True, {"k": 1}, "direct_and_ancestor", "pending"), strict=True)
    )
    assert (await _get(fed, "/data/plain", *names[3:])).json() == {
        "effQosInheritancePath": "ancestor",
        "aggregateQosStatus": "fulfilled",
    }
    summary = (await _get(fed, "/data/rich/qos/summary")).json()
    assert summary["status"] == "pending" and set(summary["requirements"]) == {"q1", "q2"}
    assert (await _get(fed, "/data/empty/qos/summary")).json() == {
        "status": "fulfilled",
        "requirements": {},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("route", ["", "/children", "/files"])
async def test_another_name_is_refused_with_the_list(fed: FakeFed, route: str) -> None:
    answer = await _get(fed, f"/data/dir{route}", "name", "nonsense")
    refused = answer.json()["error"]
    assert answer.status_code == 400 and refused["id"] == "badValueNotAllowed"
    assert refused["details"] == {"key": "attributes", "allowed": list(ATTRIBUTES)}


@pytest.mark.asyncio
async def test_the_zone_knows_a_space_by_the_id_that_file_ids_carry(fed: FakeFed) -> None:
    fed.list_spaces = True
    for space in ("sp", WHOLE_ID_SPACE):
        url = f"{ZONE_HOST}/api/v3/onezone/spaces/{space}"
        answer = await fed(httpx.Request("GET", url))
        assert answer.status_code == 200 and answer.json()["spaceId"] == space
    assert fed.unexpected == []


@pytest.mark.asyncio
async def test_a_last_page_is_as_25_0_gives_it(fed: FakeFed) -> None:
    children = (await _get(fed, "/data/empty/children")).json()
    assert children.pop("nextPageToken") and children == {"isLast": True, "children": []}
    files = (await _get(fed, "/data/empty/files")).json()
    assert files == {"files": [], "inaccessiblePaths": [], "nextPageToken": None}
