"""M-101: `list_user_spaces` no longer fails whole when one space's Onezone read fails.

In phase B's round 1 one space's `GET /spaces/{id}` at Onezone timed out three times, and each
time the whole listing failed (Qwen3.6 PP-D6 #4 reported that it could not list the spaces, and
failed). The MCP tool now answers every space: a space whose details were read as before, field
for field; one whose read failed with its id and its name from the provider's own `GET
/spaces` (which the call has read already), and a note in place of its other fields. The
fixtures and the harness keep the strict listing (`tolerant` off), which raises.
"""

import json
import re

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val import ppam_oracles as po
from benchmark.k2val.ppam_replay import spaces_seen
from benchmark.k2val.server_under_test import preflight_summary
from onedata_mcp.api import spaces
from onedata_mcp.modules import spaces as spaces_module
from onedata_mcp.utils import OnedataError

PROVIDER_SPACES_URL = "https://oneprovider.example/api/v3/oneprovider/spaces"
ZONE = "https://onezone.example/api/v3/onezone/spaces"


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://oneprovider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


def _listing(*spaces_: tuple[str, str]) -> list[dict]:
    """Oneprovider's GET /spaces (Onedata 25.0): each entry with its name and providers."""
    return [
        {
            "name": name,
            "spaceId": sid,
            "providers": [{"providerId": "p1", "providerName": "vistula-dc"}],
            "fileId": f"root-{sid}",
            "dirId": f"root-{sid}",
            "trashDirId": f"trash-{sid}",
            "archivesDirId": f"archives-{sid}",
        }
        for sid, name in spaces_
    ]


def _details(sid: str, name: str, providers: int = 2) -> dict:
    return {
        "spaceId": sid,
        "name": name,
        "description": "",
        "providers": {f"p{i}": 1024 for i in range(providers)},
        "organizationName": "",
        "creationTime": 1700000000,
        "tags": [],
    }


READ_ENTRY = {
    "name": "omcp-qwen36",
    "entry": "1 of 2",  # M-153
    "spaceId": "sp1",
    "number_of_providers": 2,  # M-149
    "providers": {"p0": 1024, "p1": 1024},
    "tags": [],
    "description": "",
    "organizationName": "",
    "creationTime": 1700000000,
}
UNREAD_ENTRY = {
    "name": "omcp-slow",
    "entry": "2 of 2",
    "spaceId": "sp2",
    "note": spaces.UNREAD_SPACE_NOTE,
}
# as the listing was ordered before M-129, and as the stored records have it
OLD_ORDER = (
    "tags",
    "description",
    "spaceId",
    "providers",
    "organizationName",
    "name",
    "creationTime",
    "note",
)


def _two_spaces(httpx_mock: HTTPXMock, failure: object) -> None:
    """sp1 read; sp2's Onezone read fails with `failure` (an exception or a response kwargs)."""
    listing = _listing(("sp1", "omcp-qwen36"), ("sp2", "omcp-slow"))
    httpx_mock.add_response(method="GET", url=PROVIDER_SPACES_URL, json=listing)
    httpx_mock.add_response(method="GET", url=f"{ZONE}/sp1", json=_details("sp1", "omcp-qwen36"))
    if isinstance(failure, Exception):
        httpx_mock.add_exception(failure, method="GET", url=f"{ZONE}/sp2")
    else:
        httpx_mock.add_response(method="GET", url=f"{ZONE}/sp2", **failure)


# --- the tolerant listing ----------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        httpx.ReadTimeout("timed out"),  # round 1's: GET /spaces/<id> - timeout (onezone)
        httpx.ConnectError("refused"),
        {"status_code": 500, "json": {"error": {"id": "internalServerError"}}},
        {"status_code": 403, "json": {"error": {"id": "forbidden"}}},
        {"status_code": 200, "json": ["not", "an", "object"]},
    ],
    ids=["timeout", "connect", "500", "403", "not-an-object"],
)
async def test_one_unread_space_is_given_by_name_and_id_and_the_call_succeeds(
    httpx_mock: HTTPXMock, failure: object
) -> None:
    _two_spaces(httpx_mock, failure)
    result = await spaces.list_user_spaces(tolerant=True)
    assert result == [READ_ENTRY, UNREAD_ENTRY]
    # the name first, before the ids: models copy a long listing's names wrong otherwise (M-129)
    assert [list(entry) for entry in result] == [list(READ_ENTRY), list(UNREAD_ENTRY)]


@pytest.mark.asyncio
async def test_the_strict_listing_still_raises(httpx_mock: HTTPXMock) -> None:
    _two_spaces(httpx_mock, httpx.ReadTimeout("timed out"))
    with pytest.raises(OnedataError):
        await spaces.list_user_spaces()


@pytest.mark.asyncio
async def test_every_space_unread_still_answers_each_by_name(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="GET", url=PROVIDER_SPACES_URL, json=_listing(("sp1", "a"), ("sp2", "b"))
    )
    for sid in ("sp1", "sp2"):
        httpx_mock.add_exception(httpx.ReadTimeout("t"), method="GET", url=f"{ZONE}/{sid}")
    result = await spaces.list_user_spaces(tolerant=True)
    assert [(e["spaceId"], e["name"], e["note"]) for e in result] == [
        ("sp1", "a", spaces.UNREAD_SPACE_NOTE),
        ("sp2", "b", spaces.UNREAD_SPACE_NOTE),
    ]


@pytest.mark.asyncio
async def test_all_spaces_read_is_the_strict_answer(httpx_mock: HTTPXMock) -> None:
    for _ in range(2):
        httpx_mock.add_response(
            method="GET", url=PROVIDER_SPACES_URL, json=_listing(("sp1", "omcp-qwen36"))
        )
        httpx_mock.add_response(
            method="GET", url=f"{ZONE}/sp1", json=_details("sp1", "omcp-qwen36")
        )
    (listed,) = await spaces.list_user_spaces(tolerant=True)
    assert listed.pop("entry") == "1 of 1"  # the tool's alone, as M-101's note is
    assert [listed] == await spaces.list_user_spaces()


@pytest.mark.asyncio
async def test_a_failed_provider_listing_still_fails_the_call(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_exception(httpx.ReadTimeout("t"), method="GET", url=PROVIDER_SPACES_URL)
    with pytest.raises(OnedataError):
        await spaces.list_user_spaces(tolerant=True)


@pytest.mark.asyncio
async def test_an_unread_entry_has_no_providers_value_to_count(httpx_mock: HTTPXMock) -> None:
    """A `providers` of null would read as a space with no provider (D1 counts them)."""
    _two_spaces(httpx_mock, httpx.ReadTimeout("t"))
    unread = (await spaces.list_user_spaces(tolerant=True))[1]
    assert set(unread) == {"spaceId", "name", "entry", "note"}


def test_the_note_names_no_tool_no_digit_and_no_space() -> None:
    mcp = FastMCP(name="t")
    spaces_module.register_module(mcp, experimental=True)
    from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED

    note = spaces.UNREAD_SPACE_NOTE
    assert not re.search(r"\d", note)
    assert not any(name in note for name in ALL_KNOWN | FLAG_GATED)
    assert "omcp" not in note


# --- through MCP -------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_tool_answers_every_space(httpx_mock: HTTPXMock) -> None:
    _two_spaces(httpx_mock, httpx.ReadTimeout("timed out"))
    mcp = FastMCP(name="t")
    spaces_module.register_module(mcp)
    async with Client(mcp) as client:
        result = await client.call_tool("list_user_spaces", {})
    listed = json.loads(result.content[0].text)
    assert listed == [READ_ENTRY, UNREAD_ENTRY]
    assert [list(entry) for entry in listed] == [list(READ_ENTRY), list(UNREAD_ENTRY)]


# --- what reads the listing: PPAM's replay, D1 and D6, the preflight ---------------------------


def _tool_text(entries: list[dict]) -> str:
    return json.dumps({"result": entries})


@pytest.mark.parametrize("old", [False, True], ids=["name first", "as stored before"])
@pytest.mark.parametrize("cut", [0, 60], ids=["whole", "cut"])
def test_the_replay_counts_the_read_spaces_and_skips_the_unread_one(old: bool, cut: int) -> None:
    """`spaces_seen` reads `name` and `providers` from the text, in either order: an unread entry
    has no providers, so it is not read as a space with none."""
    last = {**READ_ENTRY, "name": "last", "spaceId": "sp3", "providers": None, "entry": "4 of 4"}
    entries = [READ_ENTRY, UNREAD_ENTRY, {**READ_ENTRY, "name": 'a "b"', "providers": {}}, last]
    if old:
        entries = [{key: e[key] for key in OLD_ORDER if key in e} for e in entries]
    text = _tool_text(entries)
    rec = {
        "tool_calls": [
            {
                "tool_name": "list_user_spaces",
                "succeeded": True,
                "result": text[: len(text) - cut],
            }
        ]
    }
    seen, was_cut = spaces_seen(rec)
    assert was_cut is bool(cut)
    assert seen is not None and seen[:2] == (("omcp-qwen36", 2), ('a "b"', 0))
    assert cut or seen[2:] == (("last", 0),)


def test_d1_and_d6_read_an_answer_that_echoes_the_note_as_before() -> None:
    site = po.Site(
        space="omcp-qwen36",
        directory="/omcp-qwen36/logs-x",
        owner_name="nordic-marine-dc",
        local_name="vistula-dc",
        owner_id="o",
        local_id="l",
        spaces=(("omcp-qwen36", 2), ("omcp-slow", 2)),
        own_space="omcp-qwen36",
    )
    plain = "omcp-qwen36: 2 providers.\nomcp-slow:"
    echoed = plain + " " + spaces.UNREAD_SPACE_NOTE
    for corrected in (False, True):
        assert po.read("PP-D1", echoed, site, corrected=corrected) == po.read(
            "PP-D1", plain, site, corrected=corrected
        )
        assert po.read("PP-D6", echoed, site, corrected=corrected) == po.read(
            "PP-D6", plain, site, corrected=corrected
        )


def test_the_preflight_summary_names_every_space() -> None:
    assert preflight_summary("list_user_spaces", _tool_text([READ_ENTRY, UNREAD_ENTRY])) == (
        "2 spaces: omcp-qwen36, omcp-slow"
    )
