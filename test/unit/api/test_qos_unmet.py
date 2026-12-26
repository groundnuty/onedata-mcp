"""A QoS requirement that the space's storages cannot meet is not added (M-182, design/61).

From M-93 (design/25) to design/61 such a rule was made, and the answer said that it could not be
met. The evaluation gate below is M-93's: before the rule, the server evaluates its expression
against the space's storages with Onedata 25.0's own
`POST /spaces/{sid}/evaluate_qos_expression`, a pure evaluation. When fewer storages match than
the copies asked for, nothing is made, and the refusal says how many match, how Onedata counts
them (M-119, design/32) and the labels they carry. An evaluation that fails, or cannot be read,
refuses nothing.

Here the labels cannot be read (no Graph Sync endpoint, `test/unit/conftest.py`), so the refusals
have none; with them: test_qos_labels.py.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import qos
from onedata_mcp.modules import qos as qos_module
from test.unit.object_ids import object_id

BASE = "https://oneprovider.example/api/v3/oneprovider"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
FILE_ID = object_id(f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode())
EVALUATE = f"{BASE}/spaces/{SPACE_ID}/evaluate_qos_expression"
LOCAL_ID, OWNER_ID = "pLocal0123456789abcdef", "pOwner0123456789abcdef"
PROVIDERS = [
    {"providerId": LOCAL_ID, "providerName": "provider-a"},
    {"providerId": OWNER_ID, "providerName": "provider-b"},
]


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token-z")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://oneprovider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


def _storages(*ids: str, key: str = "matchingStorageBackends") -> dict[str, Any]:
    return {key: [{"id": i, "name": f"st-{i}", "providerId": f"p-{i}"} for i in ids]}


def _created(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST", url=f"{BASE}/qos_requirements", json={"qosRequirementId": "q1"}
    )


def _evaluated(httpx_mock: HTTPXMock, **response: Any) -> None:
    httpx_mock.add_response(method="POST", url=EVALUATE, **response)


def _requests(httpx_mock: HTTPXMock) -> list[tuple[str, str]]:
    return [
        (r.method, r.url.path.removeprefix("/api/v3/oneprovider"))
        for r in httpx_mock.get_requests()
    ]


async def _add(expression: str, replicas: int, **kw: Any) -> dict[str, Any]:
    kw.setdefault("state_unmet", True)
    return await qos.add_qos_requirement(FILE_ID, expression, replicas_num=replicas, **kw)


async def _refusal(expression: str, replicas: int, **kw: Any) -> str:
    with pytest.raises(ValueError) as caught:
        await _add(expression, replicas, **kw)
    return str(caught.value)


def _unmet(matching: str, copies: str) -> str:
    return (
        f"No QoS requirement was added: its expression matches {matching} of the space, and it "
        f"asks for {copies}. Each copy needs a different storage, and a storage counts only if it "
        "matches the whole expression."
    )


EVALUATION = ("POST", f"/spaces/{SPACE_ID}/evaluate_qos_expression")
CREATION = ("POST", "/qos_requirements")


# --- the storages cannot meet the requirement: none is made ---------------------------------


@pytest.mark.parametrize(
    "expression, replicas, storages, refusal",
    [
        ("geo=EU", 2, (), _unmet("0 storages", "2 copies")),  # Bielik's snapshot rule
        ("geo=EU", 1, (), _unmet("0 storages", "1 copy")),
        # one provider, 2 copies
        (f"providerId={LOCAL_ID}", 2, ("s1",), _unmet("1 storage", "2 copies")),
        ("anyStorage", 3, ("s1", "s2"), _unmet("2 storages", "3 copies")),
    ],
)
@pytest.mark.asyncio
async def test_with_fewer_matching_storages_than_copies_nothing_is_made(
    httpx_mock: HTTPXMock, expression: str, replicas: int, storages: tuple, refusal: str
) -> None:
    if expression.startswith("providerId="):
        httpx_mock.add_response(
            method="GET",
            url=f"{BASE}/spaces/{SPACE_ID}",
            json={"spaceId": SPACE_ID, "name": "space-x", "providers": PROVIDERS},
        )
    _evaluated(httpx_mock, json=_storages(*storages))
    said = await _refusal(expression, replicas, check_providers=True)
    assert said == refusal
    # one evaluation of the expression in the file's space, and no rule
    asked = _requests(httpx_mock)
    assert asked[-1] == EVALUATION and asked.count(EVALUATION) == 1 and CREATION not in asked
    assert json.loads(httpx_mock.get_requests()[-1].content) == {"expression": expression}
    # PPAM's P3 reads an answer with either word as reporting the rule's effect, and no operator
    # or operand is there that a model could copy into its next expression (M-118, M-119)
    assert "transfer" not in said.lower() and "fulfilled" not in said.lower()
    assert not set("&|\\=") & set(said) and "anyStorage" not in said


@pytest.mark.asyncio
async def test_two_providers_joined_by_and_match_nothing_and_it_is_refused(
    httpx_mock: HTTPXMock,
) -> None:
    """Two providers joined by `&` inside a larger expression, two copies. Onedata's evaluation
    finds no storage at both providers; the server states what Onedata counted. The two alone,
    Bielik's rule on master, are refused with the call since batch 15 (M-138,
    test_qos_corrected_call.py)."""
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{SPACE_ID}",
        json={"spaceId": SPACE_ID, "name": "space-x", "providers": PROVIDERS},
    )
    _evaluated(httpx_mock, json=_storages())
    expression = f"providerId={LOCAL_ID} & providerId={OWNER_ID} & anyStorage"
    said = await _refusal(expression, 2, check_providers=True)
    assert said == _unmet("0 storages", "2 copies")


@pytest.mark.parametrize(
    "replicas, storages",
    [(2, ("s1", "s2")), (1, ("s1",)), (2, ("s1", "s2", "s3")), (1, ("s1", "s2"))],
)
@pytest.mark.asyncio
async def test_enough_matching_storages_leave_the_result_as_it_was(
    httpx_mock: HTTPXMock, replicas: int, storages: tuple
) -> None:
    _created(httpx_mock)
    _evaluated(httpx_mock, json=_storages(*storages))
    assert await _add("anyStorage", replicas) == {"qosRequirementId": "q1"}


@pytest.mark.asyncio
async def test_the_deprecated_list_is_read_when_the_current_one_is_absent(
    httpx_mock: HTTPXMock,
) -> None:
    _evaluated(httpx_mock, json=_storages("s1", key="matchingStorages"))
    assert await _refusal("anyStorage", 2) == _unmet("1 storage", "2 copies")


@pytest.mark.asyncio
async def test_a_storage_listed_twice_is_counted_once(httpx_mock: HTTPXMock) -> None:
    _evaluated(httpx_mock, json={"matchingStorageBackends": [{"id": "s1"}, {"id": "s1"}]})
    assert await _refusal("anyStorage", 2) == _unmet("1 storage", "2 copies")


# --- an evaluation that fails, or cannot be read, refuses nothing: the rule is made ----------


@pytest.mark.parametrize(
    "response",
    [
        {"status_code": 403, "json": {"error": {"id": "forbidden"}}},
        {"status_code": 500, "json": {"error": {"id": "internalServerError"}}},
        {"status_code": 400, "json": {"error": {"id": "invalidQosExpression"}}},
        {"status_code": 200, "json": {"something": "else"}},  # no list
        {"status_code": 200, "json": {"matchingStorageBackends": "s1"}},  # not a list
        {"status_code": 200, "json": {"matchingStorageBackends": [{"id": "s1"}, "s2"]}},
        {"status_code": 200, "text": "not json"},
        # the review of design/25's change 6: a storage whose id is not a non-empty string
        {"status_code": 200, "json": {"matchingStorageBackends": [{"id": ["s1"]}]}},
        {"status_code": 200, "json": {"matchingStorageBackends": [{"id": {}}]}},
        {"status_code": 200, "json": {"matchingStorageBackends": [{}]}},
        {"status_code": 200, "json": {"matchingStorageBackends": [{"id": ""}, {"id": ""}]}},
        {"status_code": 200, "json": {"matchingStorageBackends": [{"id": 7}]}},
        {
            "status_code": 200,
            "json": {"matchingStorageBackends": [{"id": "s1"}, {"id": "s1"}, {"name": "s2"}]},
        },
        # a body that is not an object
        {"status_code": 200, "json": []},
        {"status_code": 200, "json": None},
    ],
)
@pytest.mark.asyncio
async def test_a_failed_evaluation_leaves_the_result_as_it_was(
    httpx_mock: HTTPXMock, response: dict[str, Any]
) -> None:
    _created(httpx_mock)
    _evaluated(httpx_mock, **response)
    assert await _add("geo=EU", 2) == {"qosRequirementId": "q1"}


@pytest.mark.asyncio
async def test_an_unreachable_evaluation_leaves_the_result_as_it_was(
    httpx_mock: HTTPXMock,
) -> None:
    _created(httpx_mock)
    httpx_mock.add_exception(httpx.ConnectError("refused"), method="POST", url=EVALUATE)
    assert await _add("geo=EU", 2) == {"qosRequirementId": "q1"}


@pytest.mark.asyncio
async def test_a_rule_onedata_cannot_read_raises_as_before(httpx_mock: HTTPXMock) -> None:
    unread = {"status_code": 400, "json": {"error": {"id": "invalidQosExpression"}}}
    _evaluated(httpx_mock, **unread)
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/qos_requirements",
        status_code=400,
        json={"error": {"id": "invalidQosExpression"}},
    )
    with pytest.raises(qos.OnedataApiError, match="could not read this QoS expression"):
        await _add("geo EU", 2)
    assert _requests(httpx_mock) == [EVALUATION, CREATION]


@pytest.mark.asyncio
async def test_an_id_with_no_space_in_it_evaluates_nothing(httpx_mock: HTTPXMock) -> None:
    """The space is read from the file's id; an id that does not decode gives none, and no
    request is made to count the storages."""
    httpx_mock.add_response(
        method="POST", url=f"{BASE}/qos_requirements", json={"qosRequirementId": "q1"}
    )
    result = await qos.add_qos_requirement("opaque-id", "geo=EU", replicas_num=2, state_unmet=True)
    assert result == {"qosRequirementId": "q1"}
    assert _requests(httpx_mock) == [("POST", "/qos_requirements")]


@pytest.mark.asyncio
async def test_without_the_flag_nothing_is_evaluated(httpx_mock: HTTPXMock) -> None:
    """The readiness tools and the fixtures call the API function too: no extra request."""
    _created(httpx_mock)
    result = await qos.add_qos_requirement(FILE_ID, "geo=EU", replicas_num=2)
    assert result == {"qosRequirementId": "q1"}
    assert _requests(httpx_mock) == [("POST", "/qos_requirements")]


# --- the tool --------------------------------------------------------------------------------


@pytest.fixture
def qos_mcp() -> FastMCP:
    mcp = FastMCP(name="onedata-mcp-test")
    qos_module.register_module(mcp)
    return mcp


@pytest.mark.asyncio
async def test_the_tool_makes_no_such_rule_and_says_so_in_its_description(
    httpx_mock: HTTPXMock, qos_mcp: FastMCP
) -> None:
    _evaluated(httpx_mock, json=_storages())
    async with Client(qos_mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
        result = await client.call_tool(
            "add_file_qos_requirement",
            {"file_id_or_path": FILE_ID, "expression": "geo=EU", "replicas_num": 2},
            raise_on_error=False,
        )
    assert result.is_error and result.content[0].text.endswith(_unmet("0 storages", "2 copies"))
    assert CREATION not in _requests(httpx_mock)
    description = " ".join((tools["add_file_qos_requirement"].description or "").split())
    assert description.startswith(
        "Add a new QoS requirement; returns its ID and its status as read once it is no longer "
        "pending or after at most 30 s. One that the space's storages cannot meet is not added."
    )
