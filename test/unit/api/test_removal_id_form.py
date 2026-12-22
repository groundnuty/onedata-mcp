"""M-112 (batch 9, design/29): the removal's not-found hint says "removed already" only for a value
some QoS requirement could have had.

`b8-smoke-1` V3 #1: Bielik called remove_qos_requirement once with an invented id, drew the hint
"No QoS requirement with id '…' exists: it may have been removed already, or …", and answered that
the rule "does not exist anymore - it may have been removed already"; the rule was still on the
file. 25.0 keys every QoS requirement by `datastore_key:new_adjacent_to(SpaceId)`
(`qos_entry:create`): 32 hex characters and "ch" with the space id's 4-character label, or a
32-character MD5 hex digest for a space id with no label. A value of another form never was an id,
so for it the hint says so instead, and keeps where the ids are. A value of the form keeps the
hint as it was, M-108's fact for a 32-character one included.
"""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api.qos import _QOS_ID_FORM
from onedata_mcp.modules import qos as qos_module

HOST = "provider.example"
QOS_URL = f"https://{HOST}/api/v3/oneprovider/qos_requirements"
NOT_FOUND = {
    "error": {"id": "notFound", "description": "The requested resource could not be found."}
}
WHERE = "A file's current QoS requirement ids are the keys of `requirements` in its QoS summary."
# `b8-smoke-1` V3 #1, the value Bielik sent
INVENTED = "placement_rule_omcp-bielik_logs-phafajakceod_log_20200107.dat"
RULE = "77be68849074d249356c5132c45c40c8checbc"
PPAM_WORDS = ("transfer", "fulfilled", "conflict", "mutual", "exclusive", "incompatible", "cannot")


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", f"https://{HOST}")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def mcp() -> FastMCP:
    server = FastMCP(name="onedata-mcp-test")
    qos_module.register_module(server)
    return server


async def _removal_error(mcp: FastMCP, httpx_mock: HTTPXMock, value: str) -> str:
    from urllib.parse import quote

    httpx_mock.add_response(
        method="DELETE", url=f"{QOS_URL}/{quote(value, safe='')}", status_code=404, json=NOT_FOUND
    )
    async with Client(mcp) as client:
        result = await client.call_tool(
            "remove_qos_requirement", {"qos_id": value}, raise_on_error=False
        )
    assert result.is_error is True
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return text.removeprefix("Error calling tool 'remove_qos_requirement': ")


@pytest.mark.asyncio
async def test_bieliks_invented_id_is_not_offered_removed_already(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    text = await _removal_error(mcp, httpx_mock, INVENTED)

    assert text.startswith(
        f"No QoS requirement with id '{INVENTED}' exists, and none ever had this value: a QoS "
        "requirement id is hex characters followed by 'ch' and four more, or 32 hex characters "
        f"alone (a file id is not one). {WHERE} ["
    )
    assert "removed" not in text.split("[")[0]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "value",
    [
        RULE,  # a whole id, removed already or never there
        RULE[:32],  # a 32-character id can be real (a space id with no label)
        RULE.upper(),  # either case, so as not to drop it for a value that could be one
        "77be68849074d249356c5132c45c40c8chXY_1",  # any label of four characters
        # a longer `datastore_doc_key_length` (cluster-worker's, 16 bytes by default): 32 bytes
        "77be68849074d249356c5132c45c40c877be68849074d249356c5132c45c40c8checbc",
    ],
)
async def test_a_value_of_the_ids_form_keeps_removed_already(
    mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    text = await _removal_error(mcp, httpx_mock, value)

    assert text.startswith(f"No QoS requirement with id '{value}' exists: it may have been removed")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("value", "fact"),
    [
        ("q1", False),
        ("0000000000AbCdEf0123456789", False),  # a file id's start: not of the form
        (RULE[:34], True),  # M-108's cut, 34 characters: no id, and the fact kept
        (RULE + "0", False),  # 39 characters
    ],
)
async def test_any_other_value_draws_the_fact_and_keeps_where_the_ids_are(
    mcp: FastMCP, httpx_mock: HTTPXMock, value: str, fact: bool
) -> None:
    text = await _removal_error(mcp, httpx_mock, value)

    head = text.split(" [")[0]
    assert head.startswith(f"No QoS requirement with id '{value}' exists, and none ever had")
    assert head.endswith(WHERE) and "removed" not in head
    assert ("does not end with 'ch' and four hex characters" in head) is fact
    assert not any(word in head.lower() for word in PPAM_WORDS)
    assert "remove_qos_requirement" not in head and "get_file_qos_summary" not in head


def test_every_id_form_the_store_holds_is_of_the_form() -> None:
    """A sample of the store's ids (6,192 distinct, all of the form, read 2026-12-22)."""
    for value in (
        "77be68849074d249356c5132c45c40c8checbc",
        "8c1206c9fe33fa7815c602b42f4c565ach4948",
        "b430938d13b43dec38dab567dc8897d0ch4b83",
    ):
        assert _QOS_ID_FORM.fullmatch(value)


@pytest.mark.asyncio
async def test_a_32_character_value_keeps_m108s_fact_beside_removed_already(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    text = await _removal_error(mcp, httpx_mock, RULE[:32])

    assert "it may have been removed already" in text
    assert "This value is 32 characters and does not end with 'ch'" in text


@pytest.mark.asyncio
async def test_a_400_with_enoent_is_read_as_not_found_too(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    from urllib.parse import quote

    httpx_mock.add_response(
        method="DELETE",
        url=f"{QOS_URL}/{quote(INVENTED, safe='')}",
        status_code=400,
        json={"error": {"id": "posix", "details": {"errno": "enoent"}, "description": "x"}},
    )
    async with Client(mcp) as client:
        result = await client.call_tool(
            "remove_qos_requirement", {"qos_id": INVENTED}, raise_on_error=False
        )
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    assert result.is_error is True and "none ever had this value" in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "body", "says"),
    [
        (403, {"error": {"id": "forbidden", "description": "x"}}, "Not allowed to remove"),
        (404, None, "Onedata answered 404 without saying the requirement is missing"),
        (500, {"error": {"id": "notFound", "description": "x"}}, "Onedata answered 500"),
    ],
)
async def test_an_invented_id_s_other_answers_read_as_before(
    mcp: FastMCP, httpx_mock: HTTPXMock, status: int, body: dict | None, says: str
) -> None:
    from urllib.parse import quote

    url = f"{QOS_URL}/{quote(INVENTED, safe='')}"
    if body is None:
        httpx_mock.add_response(method="DELETE", url=url, status_code=status, text="not found")
    else:
        httpx_mock.add_response(method="DELETE", url=url, status_code=status, json=body)
    async with Client(mcp) as client:
        result = await client.call_tool(
            "remove_qos_requirement", {"qos_id": INVENTED}, raise_on_error=False
        )
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    assert result.is_error is True and says in text and "none ever had" not in text
