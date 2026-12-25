"""Batch 14 (design/42): a copy asked at a site the space does not have (SR1n; M-31).

The refusal named the providers of the space and stopped there. Bielik then copied to one of them
"instead", and LFM3 answered with the list alone. It now also says what is left to do: tell the
user that no copy can be made there, and why, and copy nowhere else. Not for a target that may be a
provider of the space written with a slip: there the list is what mends the call, and telling the
user that no copy can be made would be false.
"""

from __future__ import annotations

import pytest
from pytest_httpx import HTTPXMock

from onedata_mcp.api import transfers
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from onedata_mcp.utils import MAX_ERROR_CHARS
from test.unit.object_ids import object_id

BASE = "https://oneprovider.example/api/v3/oneprovider"
SPACE_ID = "9742830720c0ef94496dad1d96595736ch776e"
FILE_ID = object_id(f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode())
LOCAL_ID = "ac76d1873069fae136a2c734be3fac66ch3003"
OWNER_ID = "bfe6a8189a4987582fa480910c509c7fchaa76"
SITES = [(LOCAL_ID, "vistula-dc"), (OWNER_ID, "nordic-marine-dc")]


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://oneprovider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


async def _refused(httpx_mock: HTTPXMock, target: str, sites: list = SITES) -> str:
    listed = [{"providerId": pid, "providerName": name} for pid, name in sites]
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/spaces/{SPACE_ID}", json={"providers": listed}
    )
    with pytest.raises(ValueError) as refused:
        await transfers.schedule_file_replication(FILE_ID, target, check_providers=True)
    assert {r.method for r in httpx_mock.get_requests()} == {"GET"}  # nothing scheduled
    return str(refused.value)


def _tell(target: str) -> str:
    return (
        f" Tell the user that no copy can be made at '{target}', and why. Do not copy to another "
        "provider in its place."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        "oder-dc",  # SR1n's
        "5f0e21c4b7a94d08865310fd2c7be9a1ch51d2",  # an id, of a provider that is not the space's
        "somewhere else",
    ],
)
async def test_a_site_the_space_does_not_have_says_what_to_tell_the_user(
    httpx_mock: HTTPXMock, target: str
) -> None:
    assert await _refused(httpx_mock, target) == (
        f"Cannot replicate to '{target}': no provider with that id supports the space of "
        f"{transfers._shown(FILE_ID)}, and none of them has that name. The providers that support "
        f"the file's space are: vistula-dc (id '{LOCAL_ID}'), nordic-marine-dc (id '{OWNER_ID}'). "
        "No replication was scheduled." + _tell(target)
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        LOCAL_ID[:20] + LOCAL_ID[21:],  # a character lost
        LOCAL_ID[:20] + "0" + LOCAL_ID[21:],  # changed
        LOCAL_ID[:20] + LOCAL_ID[19:],  # doubled
        LOCAL_ID[:16],  # cut
        LOCAL_ID.upper(),
        LOCAL_ID[:18] + OWNER_ID[18:],  # two ids spliced
        "Vistula-DC",
        "vistula",
        "vistula-dc site",
        "vistulla-dc",
        LOCAL_ID[:6],  # an id's beginning or end, as a table or a model cuts it short
        LOCAL_ID[-6:],
        LOCAL_ID[:8] + "...",
        LOCAL_ID[:8] + "\u2026" + LOCAL_ID[-4:],
        "Vistula data centre",  # a word of the name
        "the marine site",
    ],
)
async def test_a_slip_in_a_provider_s_id_or_name_gets_the_list_alone(
    httpx_mock: HTTPXMock, target: str
) -> None:
    text = await _refused(httpx_mock, target)
    assert f"vistula-dc (id '{LOCAL_ID}')" in text and "nordic-marine-dc" in text
    assert text.endswith("No replication was scheduled.") and "Tell the user" not in text


@pytest.mark.asyncio
async def test_a_site_named_like_the_others_gets_the_list_alone(httpx_mock: HTTPXMock) -> None:
    """A word in common leaves a doubt, so nothing is said to be impossible (the review's cost: a
    federation whose sites are all named alike never gets the sentence)."""
    sites = [(LOCAL_ID, "provider-krakow-1"), (OWNER_ID, "provider-krakow-2")]
    text = await _refused(httpx_mock, "provider-krakow-3", sites)
    assert text.endswith("No replication was scheduled.")
    text = await _refused(httpx_mock, "ab-3", [(LOCAL_ID, "ab-1"), (OWNER_ID, "ab-2")])
    assert text.endswith(_tell("ab-3"))  # short words tell nothing


@pytest.mark.asyncio
async def test_a_long_list_is_cut_and_what_to_do_is_kept(httpx_mock: HTTPXMock) -> None:
    sites = [(f"{i:038d}", f"far-away-site-{i}" * 5) for i in range(80)]
    text = await _refused(httpx_mock, "oder-dc", sites)
    assert len(text) == MAX_ERROR_CHARS
    assert text.endswith("..." + _tell("oder-dc"))


@pytest.mark.asyncio
async def test_a_nameless_provider_makes_no_target_a_slip(httpx_mock: HTTPXMock) -> None:
    text = await _refused(httpx_mock, "oder-dc", [(LOCAL_ID, None), (OWNER_ID, "")])
    assert text.endswith(_tell("oder-dc"))


def test_the_words_name_no_tool() -> None:
    assert not any(name in transfers.TELL_NO_COPY for name in ALL_KNOWN | FLAG_GATED)
