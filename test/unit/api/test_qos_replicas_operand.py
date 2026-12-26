"""add_file_qos_requirement with the tool's own `replicas_num` inside the expression (M-124,
design/40): never sent, named first and alone, never as a label. The call without it is shown
when Onedata has counted storages enough for its copies (design/43). The space's labels cannot be
read here; with them the refusal says more (M-156, test_qos_corrected_call.py)."""

from __future__ import annotations

import json

import httpx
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

    async def no_labels(*_: object) -> None:
        return None

    monkeypatch.setattr(qos, "_space_labels", no_labels)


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


def _onedata(httpx_mock: HTTPXMock, storages: int | None = 2) -> list[str]:
    """Onedata's answers about the space: two providers, and how many storages any expression
    matches (None: it does not say). The expressions it was asked to evaluate are returned."""
    evaluated: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            pairs = [("a1", "site-a"), ("b2", "site-b")]
            named = [{"providerId": pid, "providerName": name} for pid, name in pairs]
            return httpx.Response(200, json={"providers": named})
        assert request.url.path.endswith("/evaluate_qos_expression")
        evaluated.append(json.loads(request.content)["expression"])
        if storages is None:
            return httpx.Response(500)
        found = [{"id": f"st{i}"} for i in range(storages)]
        return httpx.Response(200, json={"matchingStorageBackends": found})

    httpx_mock.add_callback(answer, is_reusable=True, is_optional=True)
    return evaluated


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
    evaluated = _onedata(httpx_mock)
    assert await _tool_error(expression, replicas_num=2) == _call(without)
    assert await _tool_error(expression) == _call(without)  # the number only in the expression
    assert evaluated == [without, without]


@pytest.mark.asyncio
@pytest.mark.parametrize("storages", [0, 1, None])
async def test_a_call_that_cannot_be_met_is_not_shown(
    httpx_mock: HTTPXMock, storages: int | None
) -> None:
    """LFM3 was shown `providerId=<one id>` for 2 copies, and sent it: it stayed impossible."""
    _onedata(httpx_mock, storages)
    for expression in ("providerId=a1 & replicas_num=2", "replicas_num=2 && country=EU"):
        assert await _tool_error(expression) == LEAVE_OUT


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
    evaluated = _onedata(httpx_mock)
    assert await _tool_error(expression, replicas_num=2) == LEAVE_OUT
    assert evaluated == []


@pytest.mark.asyncio
async def test_two_different_numbers_of_copies_are_not_chosen_between(
    httpx_mock: HTTPXMock,
) -> None:
    assert await _tool_error("replicas_num=2 & geo=EU", replicas_num=3) == LEAVE_OUT


@pytest.mark.asyncio
async def test_it_comes_before_what_is_wrong_with_the_path(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(status_code=400, json={"error": {"id": "posix"}}, is_reusable=True)
    answer = await _tool_error("replicas_num=2 & geo=EU", target="/space/no/such.txt")
    assert answer == LEAVE_OUT  # with no file there is no space whose storages could be counted


@pytest.mark.asyncio
@pytest.mark.parametrize("expression", ["replicas_num=2 & geo=EU", "replicas_num>=2"])
async def test_it_comes_before_a_path_that_is_none(httpx_mock: HTTPXMock, expression: str) -> None:
    """A relative path, from a client without roots, is refused before the file is looked up."""
    assert await _tool_error(expression, target="logs/a.txt") == LEAVE_OUT
    assert (await _tool_error("geo=EU", target="logs/a.txt")).startswith("Paths must start")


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
    qos.refuse_replicas_operand(expression)


@pytest.mark.asyncio
async def test_only_the_tool_refuses(httpx_mock: HTTPXMock) -> None:
    """The readiness tools and the fixtures call the API function: it sends what it is given."""
    httpx_mock.add_response(json={"qosRequirementId": "q1"})
    await qos.add_qos_requirement(FILE_ID, "replicas_num=2 & geo=EU", 2)
    (sent,) = httpx_mock.get_requests()
    assert json.loads(sent.content)["expression"] == "replicas_num=2 & geo=EU"
