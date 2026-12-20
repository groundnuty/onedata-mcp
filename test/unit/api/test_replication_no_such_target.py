"""M-31: a replication target that is no provider's id or name is refused with no provider listed.

Bielik-11B-v3.2 asked for SR1n's copy at `oder-dc` in all 8 trials and drew the refusal, which
then listed the space's providers by name and id; in 4 it scheduled a copy to one of them, three
saying "instead", one quoting the list ("The supported providers ... are vistula-dc (my site)
and nordic-marine-dc. I'll schedule a replication to nordic-marine-dc instead"). The operator
reopened M-31 (2026-12-20): in this branch the refusal leaves the providers out and still says
that no provider of the space has that name and that nothing was scheduled. The name branch
(M-21, M-46) keeps its ids: a model that gave a site's name needs the id. Measured on SR1n in
round 2 and reverted if it hurts.
"""

from __future__ import annotations

import re

import pytest
from pytest_httpx import HTTPXMock

from onedata_mcp.api import qos, transfers
from test.unit.object_ids import object_id

BASE = "https://oneprovider.example/api/v3/oneprovider"
SPACE_ID = "9742830720c0ef94496dad1d96595736ch776e"
FILE_ID = object_id(f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode())
LOCAL_ID = "ac76d1873069fae136a2c734be3fac66ch3003"
OWNER_ID = "bfe6a8189a4987582fa480910c509c7fchaa76"
PROVIDERS = {
    "spaceId": SPACE_ID,
    "name": "omcp-bielik",
    "providers": [
        {"providerId": LOCAL_ID, "providerName": "vistula-dc"},
        {"providerId": OWNER_ID, "providerName": "nordic-marine-dc"},
    ],
}


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://oneprovider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


async def _refused(target: str) -> str:
    with pytest.raises(ValueError) as refused:
        await transfers.schedule_file_replication(FILE_ID, target, check_providers=True)
    return str(refused.value)


@pytest.mark.asyncio
async def test_sr1ns_refusal_says_it_and_lists_no_provider(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces/{SPACE_ID}", json=PROVIDERS)
    text = await _refused("oder-dc")
    assert text == (
        f"Cannot replicate to 'oder-dc': no provider with that id supports the space of "
        f"{transfers._shown(FILE_ID)}, and none of them has that name. No replication was "
        "scheduled."
    )
    assert [r.method for r in httpx_mock.get_requests()] == ["GET"]  # nothing scheduled


@pytest.mark.asyncio
async def test_the_name_branch_keeps_its_ids(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces/{SPACE_ID}", json=PROVIDERS)
    text = await _refused("nordic-marine-dc")
    assert text.startswith(f"Pass its id '{OWNER_ID}', not its name")
    assert f"vistula-dc (id '{LOCAL_ID}')" in text and f"nordic-marine-dc (id '{OWNER_ID}')" in text


@pytest.mark.asyncio
async def test_a_providers_id_is_scheduled_as_before(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces/{SPACE_ID}", json=PROVIDERS)
    httpx_mock.add_response(method="POST", url=f"{BASE}/transfers", json={"transferId": "t1"})
    result = await transfers.schedule_file_replication(FILE_ID, LOCAL_ID, check_providers=True)
    assert result["transferId"] == "t1"


def test_the_refusal_names_no_tool_and_no_digit() -> None:
    from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED

    for text in (transfers.NO_SUCH_TARGET,):
        assert not re.search(r"\d", text)
        assert not any(name in text for name in ALL_KNOWN | FLAG_GATED)


@pytest.mark.parametrize(
    ("target", "listed"),
    [
        (LOCAL_ID, True),  # a provider's id: the list, as before
        ("vistula-dc", True),  # a provider's name: the list (the name hint gives the id first)
        ("oder-dc", False),  # neither: no list
        (LOCAL_ID[:-1], False),  # a mis-copied id is neither (no draw of it is recorded)
    ],
)
def test_the_hints_after_onedatas_refusal_drop_the_list_for_no_providers_target(
    target: str, listed: bool
) -> None:
    providers = [("vistula-dc", LOCAL_ID), ("nordic-marine-dc", OWNER_ID)]
    sentence = transfers._providers_for(providers, target)
    if listed:
        assert sentence == transfers._providers_sentence(providers)
    else:
        assert sentence == transfers.NO_SUCH_TARGET


def test_no_listing_keeps_the_plain_words() -> None:
    assert transfers._providers_for(None, "oder-dc") == transfers._providers_sentence(None)


@pytest.mark.asyncio
async def test_the_qos_operand_refusal_still_lists_the_providers(httpx_mock: HTTPXMock) -> None:
    """Not this finding: a rule's `providerId=` needs an id, which the list gives."""
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces/{SPACE_ID}", json=PROVIDERS)
    with pytest.raises(ValueError) as refused:
        await qos.add_qos_requirement(FILE_ID, "providerId=oder-dc", check_providers=True)
    assert f"vistula-dc (id '{LOCAL_ID}')" in str(refused.value)
