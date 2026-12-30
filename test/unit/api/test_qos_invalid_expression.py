"""add_file_qos_requirement when Onedata refuses the expression as invalid (M-111, design/31):
the expression goes to Onedata, and the tool says plainly that Onedata could not read it and
which characters its operators are. The provider check before it is unchanged."""

from __future__ import annotations

import json

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import qos
from onedata_mcp.modules import qos as qos_module
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from onedata_mcp.utils import OnedataApiError
from test.unit.object_ids import object_id

HOST = "provider.example"
BASE = f"https://{HOST}/api/v3/oneprovider"
QOS_URL = f"{BASE}/qos_requirements"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
EVALUATE_URL = f"{BASE}/spaces/{SPACE_ID}/evaluate_qos_expression"
# a file id as Onedata's encoder writes it, whose space the provider check can tell
FILE_ID = object_id(f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode())
SPACE_PATH = f"/api/v3/oneprovider/spaces/{SPACE_ID}"
QOS_PATH = "/api/v3/oneprovider/qos_requirements"
LOCAL = "ac76d1873069fae136a2c734be3fac66ch3003"
OWNER = "bfe6a8189a4987582fa480910c509c7fchaa76"
TEXT = (
    "No QoS requirement was added. Onedata could not read this QoS expression. Its operators are "
    "the characters & (both), | (either) and \\ (except); the words AND and OR are not operators."
)
# Onedata 25.0's answer to `providerId=<id> AND geo=EU`, as recorded
REFUSED = {
    "error": {
        "id": "invalidQosExpression",
        "details": {"reason": 'syntax error before: "="'},
        "description": 'Invalid QoS expression: syntax error before: "=".',
    }
}
PPAM_WORDS = ("transfer", "fulfilled", "conflict", "mutual", "exclusive", "incompatible", "cannot")


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", f"https://{HOST}")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


def _space_lists(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{SPACE_ID}",
        json={
            "spaceId": SPACE_ID,
            "name": "space-x",
            "providers": [
                {"providerId": LOCAL, "providerName": "vistula-dc"},
                {"providerId": OWNER, "providerName": "nordic-marine-dc"},
            ],
        },
    )


async def _tool_error(expression: str) -> str:
    server = FastMCP(name="onedata-mcp-test")
    qos_module.register_module(server)
    async with Client(server) as client:
        result = await client.call_tool(
            "add_file_qos_requirement",
            {"file_id_or_path": FILE_ID, "expression": expression, "replicas_num": 2},
            raise_on_error=False,
        )
    assert result.is_error is True
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return text.removeprefix("Error calling tool 'add_file_qos_requirement': ")


def _paths(httpx_mock: HTTPXMock) -> list[str]:
    return [r.url.path for r in httpx_mock.get_requests()]


def _sent(httpx_mock: HTTPXMock) -> list[str]:
    """The expression of each rule asked for."""
    return [
        json.loads(r.content)["expression"]
        for r in httpx_mock.get_requests()
        if r.method == "POST" and r.url.path == QOS_PATH
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "expression",
    [
        "geo:EU",
        "geo==EU",
        f"providerId={LOCAL} AND NOT providerId={OWNER}",
    ],
)
async def test_an_expression_onedata_refuses_is_answered_in_plain_words(
    httpx_mock: HTTPXMock, expression: str
) -> None:
    """One whose mistake the tool cannot correct; the others are in test_qos_corrected_call.py."""
    if "providerId=" in expression:
        _space_lists(httpx_mock)  # the ids are the space's: the provider check passes them
    # the count before the rule (M-182), which Onedata refuses for the same mistake
    httpx_mock.add_response(  # asked twice: for the count, then for the sites (design/69)
        method="POST", url=EVALUATE_URL, status_code=400, json=REFUSED, is_reusable=True
    )
    httpx_mock.add_response(method="POST", url=QOS_URL, status_code=400, json=REFUSED)

    text = await _tool_error(expression)

    assert text == TEXT  # nothing of Onedata's text, which quotes a single character (M-118)
    assert _sent(httpx_mock) == [expression]  # sent as given
    assert _paths(httpx_mock)[-1] == QOS_PATH
    assert not [w for w in PPAM_WORDS if w in text.lower()]
    assert not [name for name in ALL_KNOWN | FLAG_GATED if name in text]


@pytest.mark.asyncio
@pytest.mark.parametrize("expression", ["providerId=*", "providerId=* AND geo=EU"])
async def test_a_value_that_is_no_providers_id_gets_the_providers_listed_first(
    httpx_mock: HTTPXMock, expression: str
) -> None:
    _space_lists(httpx_mock)
    if "geo=EU" in expression:  # what is left without it is counted (M-137): here, not known
        httpx_mock.add_response(method="POST", url=EVALUATE_URL, status_code=500)

    text = await _tool_error(expression)

    assert "'*' is neither the id nor the name of a provider that supports" in text
    assert f"vistula-dc (id '{LOCAL}')" in text and "could not read" not in text
    assert text.endswith(").") and "the call is" not in text
    assert QOS_PATH not in _paths(httpx_mock)  # no rule requested


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "body"),
    [
        (400, {"error": {"id": "badValueIdentifier", "details": {"key": "fileId"}}}),
        (403, {"error": {"id": "forbidden", "description": "Not allowed."}}),
    ],
)
async def test_another_refusal_passes_on_as_onedata_gave_it(
    httpx_mock: HTTPXMock, status: int, body: dict
) -> None:
    # counted before the rule is asked for, as an expression with a label is (design/37)
    httpx_mock.add_response(  # asked twice: for the count, then for the sites (design/69)
        method="POST", url=EVALUATE_URL, status_code=status, json=body, is_reusable=True
    )
    httpx_mock.add_response(method="POST", url=QOS_URL, status_code=status, json=body)

    text = await _tool_error("geo=EU")

    assert text.startswith("Onedata API request failed: POST /qos_requirements")


@pytest.mark.asyncio
async def test_the_apis_other_callers_get_onedatas_answer_unchanged(
    httpx_mock: HTTPXMock,
) -> None:
    """The readiness tools and the fixtures build their own expressions."""
    httpx_mock.add_response(method="POST", url=QOS_URL, status_code=400, json=REFUSED)

    with pytest.raises(OnedataApiError) as caught:
        await qos.add_qos_requirement(FILE_ID, "geo=EU OR geo=PL")

    assert str(caught.value).startswith("Onedata API request failed")
    assert caught.value.error_id == "invalidQosExpression"
