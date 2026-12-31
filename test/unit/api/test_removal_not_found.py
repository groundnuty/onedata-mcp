"""remove_qos_requirement's structured not-found: it claims only that no requirement with this id
exists now, and says where the current ids are, whatever the value's form (M-112, design/31)."""

from __future__ import annotations

from urllib.parse import quote

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api.qos import _NOT_WHETHER_SET
from onedata_mcp.inputs import InputNames
from onedata_mcp.modules import qos as qos_module

HOST = "provider.example"
QOS_URL = f"https://{HOST}/api/v3/oneprovider/qos_requirements"
NOT_FOUND = {
    "error": {"id": "notFound", "description": "The requested resource could not be found."}
}
ENOENT = {"error": {"id": "posix", "details": {"errno": "enoent"}, "description": "x"}}
WHERE = "A file's current QoS requirement ids are the keys of `requirements` in its QoS summary."
RULE = "77be68849074d249356c5132c45c40c8checbc"


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", f"https://{HOST}")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "body"), [(404, NOT_FOUND), (400, ENOENT)])
@pytest.mark.parametrize(
    "value",
    [
        RULE,  # a whole id
        RULE[:32],
        "placement_rule_omcp-bielik_logs-phafajakceod_log_20200107.dat",  # an invented one
        "0000000000AbCdEf0123456789",  # a file id's start
    ],
)
async def test_a_not_found_removal_claims_only_that_no_such_requirement_exists_now(
    httpx_mock: HTTPXMock, value: str, status: int, body: dict
) -> None:
    httpx_mock.add_response(
        method="DELETE", url=f"{QOS_URL}/{quote(value, safe='')}", status_code=status, json=body
    )
    httpx_mock.add_response(  # read before the removal, to say what was removed (M-198)
        method="GET", url=f"{QOS_URL}/{quote(value, safe='')}", status_code=status, json=body
    )
    httpx_mock.add_response(  # asked for the endings of an id cut short: none to try (M-145)
        method="GET", url=f"https://{HOST}/api/v3/oneprovider/spaces", json=[], is_optional=True
    )
    server = FastMCP(name="onedata-mcp-test")
    server.add_middleware(InputNames())
    qos_module.register_module(server)

    async with Client(server) as client:
        result = await client.call_tool(
            "remove_qos_requirement", {"qos_id": value}, raise_on_error=False
        )

    assert result.is_error is True
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    head = text.removeprefix("Error calling tool 'remove_qos_requirement': ").split(" [")[0]
    # it has looked at no file, and so claims nothing about one (M-252)
    assert head == f"No QoS requirement with id '{value}' exists now. {_NOT_WHETHER_SET}"
