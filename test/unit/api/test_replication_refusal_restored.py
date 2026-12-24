"""M-31's change reverted (batch 7, design/27): the refusal lists the space's providers again.

Batch 6 (design/26, change 3) dropped the providers from `schedule_file_replication`'s refusal of
a target that is neither the id nor the name of any provider of the file's space, after Bielik
copied to one of them "instead" in 4 of its 8 SR1n trials. The operator's rule was "measured on
SR1n, reverted if it hurts", and round 2 found no gain (5 of 8 copies "instead" against phase A's
4 of 8), two more calls per substitution, answers that misnamed where the copy went, and no list
left to recover a mis-copied id from. The refusal, before the request and in the hints after
Onedata's refusal, is again what it was before batch 6; the rest of batch 6 stays.
"""

from __future__ import annotations

import pytest
from pytest_httpx import HTTPXMock

from onedata_mcp.api import transfers
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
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
LISTED = (
    f"The providers that support the file's space are: vistula-dc (id '{LOCAL_ID}'), "
    f"nordic-marine-dc (id '{OWNER_ID}')."
)


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://oneprovider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


async def _refused(httpx_mock: HTTPXMock, target: str) -> str:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces/{SPACE_ID}", json=PROVIDERS)
    with pytest.raises(ValueError) as refused:
        await transfers.schedule_file_replication(FILE_ID, target, check_providers=True)
    assert [r.method for r in httpx_mock.get_requests()] == ["GET"]  # nothing scheduled
    return str(refused.value)


@pytest.mark.asyncio
async def test_sr1n_s_refusal_lists_the_providers_with_their_ids_again(
    httpx_mock: HTTPXMock,
) -> None:
    assert await _refused(httpx_mock, "oder-dc") == (
        f"Cannot replicate to 'oder-dc': no provider with that id supports the space of "
        f"{transfers._shown(FILE_ID)}, and none of them has that name. {LISTED} No replication "
        "was scheduled. Tell the user that no copy can be made at 'oder-dc', and why. Do not copy "
        "to another provider in its place."  # the last two sentences: batch 14 (design/42)
    )


@pytest.mark.asyncio
async def test_a_mis_copied_provider_id_gets_the_list_to_recover_from(
    httpx_mock: HTTPXMock,
) -> None:
    text = await _refused(httpx_mock, LOCAL_ID[:-1])
    assert LISTED in text and text.endswith("No replication was scheduled.")


@pytest.mark.asyncio
async def test_the_name_branch_is_unchanged(httpx_mock: HTTPXMock) -> None:
    text = await _refused(httpx_mock, "nordic-marine-dc")
    assert text.startswith(f"Pass its id '{OWNER_ID}', not its name")
    assert LISTED in text


@pytest.mark.asyncio
async def test_a_provider_s_id_is_scheduled_as_before(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces/{SPACE_ID}", json=PROVIDERS)
    httpx_mock.add_response(method="POST", url=f"{BASE}/transfers", json={"transferId": "t1"})
    result = await transfers.schedule_file_replication(FILE_ID, LOCAL_ID, check_providers=True)
    assert result["transferId"] == "t1"


def test_batch_6_s_no_list_sentence_is_gone() -> None:
    assert not hasattr(transfers, "NO_SUCH_TARGET")
    assert not hasattr(transfers, "_providers_for")


def test_the_restored_words_name_no_tool() -> None:
    assert not any(name in LISTED for name in ALL_KNOWN | FLAG_GATED)
