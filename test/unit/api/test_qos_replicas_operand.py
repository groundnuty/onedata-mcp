"""add_file_qos_requirement with the tool's own `replicas_num` inside the expression (M-124,
design/40): refused before any request, named first and alone, never as a label."""

from __future__ import annotations

import json

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import qos
from onedata_mcp.modules import qos as qos_module
from test.unit.object_ids import object_id

SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
FILE_ID = object_id(f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode())
LEAD = (
    "No QoS requirement was added. replicas_num is an input of this tool, not part of the "
    "expression"
)
LEAVE_OUT = f"{LEAD}: leave it out of the expression and give the number of copies as replicas_num."


def _call(expression: str, copies: int = 2) -> str:
    return f'{LEAD}. Without it, the call is: expression="{expression}", replicas_num={copies}.'


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


async def _tool_error(expression: str, target: str = FILE_ID, **args: int) -> str:
    server = FastMCP(name="onedata-mcp-test")
    qos_module.register_module(server)
    async with Client(server) as client:
        result = await client.call_tool(
            "add_file_qos_requirement",
            {"file_id_or_path": target, "expression": expression, **args},
            raise_on_error=False,
        )
    assert result.is_error is True
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return text.removeprefix("Error calling tool 'add_file_qos_requirement': ")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "without"),
    [
        # as LFM3, Bielik, GLM-4.7 and Gemma E4B wrote it
        ("replicas_num=2 & geo=EU", "geo=EU"),
        ("replicas_num=2 && country=EU", "country=EU"),
        ("replicas_num>=2 && providerCountry=EU", "providerCountry=EU"),
        ("providerId=EU & replicas_num >= 2", "providerId=EU"),
        ("replicas_num=2 AND country=EU", "country=EU"),
        ("(providerId=a1 | providerId=b2) & replicas_num>=2", "(providerId=a1 | providerId=b2)"),
        ("replicas_num=2 && (providerId=a1 || providerId=b2)", "(providerId=a1 | providerId=b2)"),
        (
            "replicas_num=2 & (providerId=a1 | providerId=b2) & geo=EU",
            "(providerId=a1 | providerId=b2) & geo=EU",
        ),
        (
            "(replicas_num=2 & providerId=a1 & geo=EU) | (replicas_num=2 & providerId=b2)",
            "(providerId=a1 & geo=EU) | (providerId=b2)",
        ),
        # other spellings
        ("REPLICAS_NUM == 2 & geo=EU", "geo=EU"),
        ("geo=EU & replicasNum=2 & type=ssd", "geo=EU & type=ssd"),
        ("replicas=2 & anyStorage", "anyStorage"),
    ],
)
async def test_the_call_is_shown_without_the_input(
    httpx_mock: HTTPXMock, expression: str, without: str
) -> None:
    assert await _tool_error(expression, replicas_num=2) == _call(without)
    assert await _tool_error(expression) == _call(without)  # the number only in the expression
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "expression",
    [
        "replicas_num>=2",  # nothing is left
        "replicasNum >= 2",
        # what is left is not an expression to copy: quotes, an operator with nothing beside it,
        # a bracket left open, an unknown operator, a list
        "replicas_num=2 && (providerId='a1' || providerId='b2')",
        "replicas_num=2 & (|providerId=a1 || providerId=b2)",
        "replicas_num=2 & (geo=EU",
        r"replicas_num=2 \\ country=EU",
        "replicas_num >= 2 & providerId in (eu1,eu2)",
        "replicas_num=2 | geo=EU",
        # the number of copies is not plain
        "replicas_num>2 & geo=EU",
        "replicas_num<=2 & geo=EU",
        "replicas_num=0 & geo=EU",
        "(replicas_num=2 & geo=EU) | (replicas_num=1 & geo=US)",
    ],
)
async def test_no_call_is_shown_when_it_would_not_be_a_right_one(
    httpx_mock: HTTPXMock, expression: str
) -> None:
    assert await _tool_error(expression, replicas_num=2) == LEAVE_OUT
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_two_different_numbers_of_copies_are_not_chosen_between(
    httpx_mock: HTTPXMock,
) -> None:
    assert await _tool_error("replicas_num=2 & geo=EU", replicas_num=3) == LEAVE_OUT


@pytest.mark.asyncio
async def test_it_comes_before_the_path_is_looked_up(httpx_mock: HTTPXMock) -> None:
    answer = await _tool_error("replicas_num=2 & geo=EU", target="/space/no/such.txt")
    assert answer == _call("geo=EU")
    assert httpx_mock.get_requests() == []


@pytest.mark.parametrize(
    "expression",
    [
        "geo=EU",
        "min_replicas=2",  # another key that ends like it
        "replicas-ok=2",
        "replicas=many",  # a label's value, not a number of copies
        "tier=replicas",
        "geo=EU & type=replicas_num",
        "providerId=EU",
    ],
)
def test_any_other_operand_is_none_of_its_business(expression: str) -> None:
    qos.refuse_replicas_operand(expression, 2)


@pytest.mark.asyncio
async def test_only_the_tool_refuses(httpx_mock: HTTPXMock) -> None:
    """The readiness tools and the fixtures call the API function: it sends what it is given."""
    httpx_mock.add_response(json={"qosRequirementId": "q1"})
    await qos.add_qos_requirement(FILE_ID, "replicas_num=2 & geo=EU", 2)
    (sent,) = httpx_mock.get_requests()
    assert json.loads(sent.content)["expression"] == "replicas_num=2 & geo=EU"
