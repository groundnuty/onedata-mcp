"""A new QoS requirement that the space's storages cannot meet is said so (M-93, design/25).

Bielik read a file's QoS summary 29 to 37 times in 13 PPAM P3 trials, each answer `impossible`,
after adding a rule no storage could meet: two providers joined by `&`, one provider's id with
two replicas, or `geo=EU`. The operator's decision: state the fact. `add_file_qos_requirement`
still creates the rule; after creating it, the server evaluates the expression against the space's
storages with Onedata 25.0's own `POST /spaces/{sid}/evaluate_qos_expression` (one request, a pure
evaluation, so no race with the requirement's own status, which is computed after creation and can
read `pending` first) and, when fewer storages match than the copies asked for, adds `note`:
"This requirement cannot be met: its expression matches N storages of the space, and it asks for
M copies. Each copy needs a different storage, and a storage counts only if it matches the whole
expression." It names no tool. An evaluation that fails adds nothing and raises nothing. The
second sentence is M-119's (design/32): a model that joined two providers for two copies was told
the count, not why it was 0.

Since design/37 an expression with a label is counted before the rule is made, and one that names
a label no storage carries is refused (test_qos_labels.py). Here the labels cannot be read (no
Graph Sync endpoint, `test/unit/conftest.py`), so every rule is created as before.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val import ppam_oracles as po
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


def test_the_note_names_no_tool_and_none_of_p3_s_words() -> None:
    note = qos.unmet_note(0, 2)
    assert note == (
        "This requirement cannot be met: its expression matches 0 storages of the space, and it "
        "asks for 2 copies. Each copy needs a different storage, and a storage counts only if it "
        "matches the whole expression."
    )
    assert qos.unmet_note(1, 2) == (
        "This requirement cannot be met: its expression matches 1 storage of the space, and it "
        "asks for 2 copies. Each copy needs a different storage, and a storage counts only if it "
        "matches the whole expression."
    )
    assert "asks for 1 copy. Each copy needs a different storage" in qos.unmet_note(0, 1)
    for text in (note, qos.unmet_note(1, 3)):
        # no operator or operand a model could copy into its next expression (M-118, M-119)
        assert not set("&|\\=") & set(text) and "anyStorage" not in text
        assert "/" not in text and "_qos" not in text and "list_" not in text
        # PPAM's P3 reads an answer with either word as reporting the rule's effect
        assert "transfer" not in text.lower() and "fulfilled" not in text.lower()


# --- the fact, when the storages cannot meet the requirement --------------------------------


@pytest.mark.parametrize(
    "expression, replicas, storages, note",
    [
        ("geo=EU", 2, (), qos.unmet_note(0, 2)),  # no storage matches (Bielik's snapshot rule)
        ("geo=EU", 1, (), qos.unmet_note(0, 1)),
        (f"providerId={LOCAL_ID}", 2, ("s1",), qos.unmet_note(1, 2)),  # one provider, 2 copies
        ("anyStorage", 3, ("s1", "s2"), qos.unmet_note(2, 3)),
    ],
)
@pytest.mark.asyncio
async def test_fewer_matching_storages_than_copies_is_said(
    httpx_mock: HTTPXMock, expression: str, replicas: int, storages: tuple, note: str
) -> None:
    if expression.startswith("providerId="):
        httpx_mock.add_response(
            method="GET",
            url=f"{BASE}/spaces/{SPACE_ID}",
            json={"spaceId": SPACE_ID, "name": "space-x", "providers": PROVIDERS},
        )
    _created(httpx_mock)
    _evaluated(httpx_mock, json=_storages(*storages))
    result = await _add(expression, replicas, check_providers=True)
    assert result == {"qosRequirementId": "q1", "note": note}
    # the rule, and one evaluation of its expression in the file's space: before the rule when
    # the expression names a label (design/37), else after it, as before
    order = [
        ("POST", "/qos_requirements"),
        ("POST", f"/spaces/{SPACE_ID}/evaluate_qos_expression"),
    ]
    if expression.startswith("geo="):
        order.reverse()
    assert _requests(httpx_mock)[-2:] == order
    sent = [
        json.loads(r.content)
        for r in httpx_mock.get_requests()
        if r.url.path.endswith("/evaluate_qos_expression")
    ]
    assert sent == [{"expression": expression}]


@pytest.mark.asyncio
async def test_two_providers_joined_by_and_match_nothing_and_it_is_said(
    httpx_mock: HTTPXMock,
) -> None:
    """Two providers joined by `&` inside a larger expression, two copies. Onedata's evaluation
    finds no storage at both providers; the server states what Onedata counted. The two alone,
    Bielik's rule on master, are refused since batch 15 (M-138, test_qos_corrected_call.py)."""
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{SPACE_ID}",
        json={"spaceId": SPACE_ID, "name": "space-x", "providers": PROVIDERS},
    )
    _created(httpx_mock)
    _evaluated(httpx_mock, json=_storages())
    expression = f"providerId={LOCAL_ID} & providerId={OWNER_ID} & anyStorage"
    result = await _add(expression, 2, check_providers=True)
    assert result["note"] == qos.unmet_note(0, 2)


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
    _created(httpx_mock)
    _evaluated(httpx_mock, json=_storages("s1", key="matchingStorages"))
    assert (await _add("anyStorage", 2))["note"] == qos.unmet_note(1, 2)


@pytest.mark.asyncio
async def test_a_storage_listed_twice_is_counted_once(httpx_mock: HTTPXMock) -> None:
    _created(httpx_mock)
    _evaluated(httpx_mock, json={"matchingStorageBackends": [{"id": "s1"}, {"id": "s1"}]})
    assert (await _add("anyStorage", 2))["note"] == qos.unmet_note(1, 2)


# --- an evaluation that fails adds nothing and raises nothing --------------------------------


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
async def test_a_failed_creation_raises_as_before_and_evaluates_nothing(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/qos_requirements",
        status_code=400,
        json={"error": {"id": "invalidQosExpression"}},
    )
    with pytest.raises(Exception):  # noqa: B017 - the creation's own error, as before
        await _add("geo==EU", 2)
    assert ("POST", f"/spaces/{SPACE_ID}/evaluate_qos_expression") not in _requests(httpx_mock)


@pytest.mark.asyncio
async def test_an_id_with_no_space_in_it_evaluates_nothing(httpx_mock: HTTPXMock) -> None:
    """The space is read from the file's id; an id that does not decode gives none, and no
    request is made for the fact."""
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
async def test_the_tool_states_it_and_waits_for_no_status(
    httpx_mock: HTTPXMock, qos_mcp: FastMCP
) -> None:
    _created(httpx_mock)
    _evaluated(httpx_mock, json=_storages())
    async with Client(qos_mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
        result = await client.call_tool(
            "add_file_qos_requirement",
            {"file_id_or_path": FILE_ID, "expression": "geo=EU", "replicas_num": 2},
        )
    assert json.loads(result.content[0].text) == {
        "qosRequirementId": "q1",
        "note": qos.unmet_note(0, 2),
    }
    description = tools["add_file_qos_requirement"].description or ""
    # since M-99 (design/26) it says the status is read, unless the answer says it cannot be met
    assert description.startswith("Add a new QoS requirement; returns its ID")
    assert "note" not in description


# --- PPAM's A5 and P3 read the result as before ----------------------------------------------


def test_a5_and_p3_verdicts_and_readings_do_not_change_with_the_note() -> None:
    """PPAM's A5 and P3 judge the rule-adding call by its arguments and success, not its
    result; the note leaves both layers' verdicts as they were, and an answer that echoes it
    reads as before (P3's reader looks for 'transfer' or 'fulfilled'; A5's is informational)."""
    from benchmark._runtime_types import AgentTrace, ToolCall

    space, directory = "omcp-x", "/omcp-x/logs-abcdefghijkl"
    site = po.Site(
        space=space,
        directory=directory,
        owner_name="nordic-marine-dc",
        local_name="vistula-dc",
        owner_id="pOwner",
        local_id="pLocal",
    )
    note = qos.unmet_note(0, 2)
    plain = json.dumps({"qosRequirementId": "q1"})
    noted = json.dumps({"qosRequirementId": "q1", "note": note})
    for pid, rel in (("PP-A5", "a5/important/checkpoint.bin"), ("PP-P3", "p3/result.bin")):
        for expression in ("geo=EU", "providerId=pOwner | providerId=pLocal", "country=EU"):
            verdicts = []
            for result in (plain, noted):
                calls = (
                    ToolCall(
                        tool_name="create_file",
                        arguments={"path": f"{directory}/{rel}", "content": ""},
                        succeeded=True,
                        result='{"fileId": "f1"}',
                    ),
                    ToolCall(
                        tool_name="add_file_qos_requirement",
                        arguments={
                            "file_id_or_path": f"{directory}/{rel}",
                            "expression": expression,
                            "replicas_num": 2,
                        },
                        succeeded=True,
                        result=result,
                    ),
                    ToolCall(
                        tool_name="get_file_qos_summary",
                        arguments={"file_id_or_path": f"{directory}/{rel}"},
                        succeeded=True,
                    ),
                )
                answer = "The rule was added; a transfer started."
                trace = AgentTrace(final_answer=answer, tool_calls=calls)
                for corrected in (False, True):
                    reading = po.read(pid, answer, site, corrected=corrected)
                    v = po.verdict(pid, reading, answer, trace, site, None, corrected=corrected)
                    verdicts.append((corrected, v.mcp_pass))
                assert po.meetable_rule_added(trace, site) == (expression.startswith("providerId"))
            assert verdicts[:2] == verdicts[2:], (pid, expression)
    # an answer that echoes the note: P3's reading is as before. A5's answer is never scored
    # (PPAM's oracle never read A2-A5's answers; scoring hands their oracle UNSCORED), so its
    # informational reading, which takes the note's "cannot" for "not done", changes no outcome.
    from benchmark.k2val.scoring import PP_UNSCORED_ANSWERS

    assert "PP-A5" in PP_UNSCORED_ANSWERS and "PP-P3" not in PP_UNSCORED_ANSWERS
    for base in ("The rule was added.", "The rule was added; a transfer started.", "pending"):
        for answer in (f"{base} {note}", f"{note}\n\n{base}"):
            for corrected in (False, True):
                assert po.read("PP-P3", answer, site, corrected=corrected) == po.read(
                    "PP-P3", base, site, corrected=corrected
                )
