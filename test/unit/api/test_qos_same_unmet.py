"""The same QoS requirement again, when the one on the file cannot be met (M-105, design/27).

In phase B's round 2 two of Bielik's eight A5 trials, told by M-93's note that each rule cannot be
met, added the same rules again, to the round cap: #0 77 calls alternating `geo=EU &
providerId=<one provider>` for one copy, #1 75 calls with `geographic_region=EU & ...`, each
creating a requirement no storage can meet. `add_file_qos_requirement` now reads the file's
requirements before adding one, and refuses one identical to a requirement set on the file itself
(the same expression after Onedata 25.0's normalisation, and the same copies) when that one cannot
be met: by M-93's count when the evaluation gives one, else by its own status `impossible`. A
meetable duplicate is added as before; anything that cannot be told adds it as before.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from pytest_httpx import HTTPXMock

from onedata_mcp.api import qos
from onedata_mcp.api.qos_expression import same_expression, stored_form
from onedata_mcp.modules import qos as qos_module
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from test.unit.object_ids import object_id

BASE = "https://oneprovider.example/api/v3/oneprovider"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
FILE_ID = object_id(f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode())
DIR_ID = object_id(f"guid#d_parentdirectoryuuid00000000000000#{SPACE_ID}".encode())
SUMMARY = f"{BASE}/data/{FILE_ID}/qos/summary"
EVALUATE = f"{BASE}/spaces/{SPACE_ID}/evaluate_qos_expression"
CREATE = f"{BASE}/qos_requirements"
P_OWNER, P_LOCAL = "pOwner0123456789abcdef", "pLocal0123456789abcdef"
# Bielik A5 #0's two expressions, as sent and as 25.0 gives them back
SENT = f"geo=EU & providerId={P_OWNER}"
STORED = f"(geo=EU&providerId={P_OWNER})"


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token-z")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://oneprovider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.setenv(qos.STATUS_WAIT_ENV, "0")  # one status read, no waiting


def _summary(httpx_mock: HTTPXMock, requirements: dict[str, str], **kw: Any) -> None:
    if kw:
        httpx_mock.add_response(method="GET", url=SUMMARY, **kw)
    else:
        httpx_mock.add_response(
            method="GET", url=SUMMARY, json={"requirements": requirements, "status": "pending"}
        )


def _record(
    httpx_mock: HTTPXMock,
    qid: str,
    expression: str = STORED,
    replicas: Any = 1,
    status: str = "pending",
    file_id: str = FILE_ID,
    **kw: Any,
) -> None:
    url = f"{BASE}/qos_requirements/{qid}"
    if kw:
        httpx_mock.add_response(method="GET", url=url, **kw)
        return
    body = {
        "qosRequirementId": qid,
        "fileId": file_id,
        "expression": expression,
        "replicasNum": replicas,
        "status": status,
    }
    httpx_mock.add_response(method="GET", url=url, json=body)


def _evaluated(httpx_mock: HTTPXMock, matching: int | None) -> None:
    if matching is None:
        httpx_mock.add_response(method="POST", url=EVALUATE, status_code=500, json={})
    else:
        storages = [
            {"id": f"s{i}", "name": f"st{i}", "providerId": P_OWNER} for i in range(matching)
        ]
        httpx_mock.add_response(
            method="POST", url=EVALUATE, json={"matchingStorageBackends": storages}
        )


def _created(httpx_mock: HTTPXMock, qid: str = "qNew") -> None:
    httpx_mock.add_response(method="POST", url=CREATE, json={"qosRequirementId": qid})


def _status(httpx_mock: HTTPXMock, qid: str = "qNew", status: str = "fulfilled") -> None:
    _record(httpx_mock, qid, expression="anyStorage", status=status)


def _requests(httpx_mock: HTTPXMock) -> list[tuple[str, str]]:
    return [
        (r.method, r.url.path.removeprefix("/api/v3/oneprovider"))
        for r in httpx_mock.get_requests()
    ]


async def _add(expression: str = SENT, replicas: int = 1, **kw: Any) -> dict[str, Any]:
    kw.setdefault("state_unmet", True)
    kw.setdefault("report_status", True)
    kw.setdefault("refuse_unmet_duplicate", True)
    return await qos.add_qos_requirement(FILE_ID, expression, replicas_num=replicas, **kw)


COUNT_REFUSAL = (
    "Nothing was added: this file already has the same requirement, and it cannot be met: its "
    "expression matches 0 storages of the space, and it asks for 1 copy."
)
STATUS_REFUSAL = (
    "Nothing was added: this file already has the same requirement, and it cannot be met: its "
    "status is impossible."
)


# --- 25.0's normalisation, mirrored from its scanner, grammar and to_infix ---------------------


@pytest.mark.parametrize(
    "sent, stored",
    [
        # finding 27, seen live: spaces removed, the whole in parentheses
        (f"providerId={P_LOCAL} & anyStorage", f"(providerId={P_LOCAL}&anyStorage)"),
        ("anyStorage", "anyStorage"),  # finding 23: a single operand as sent
        ("geo=EU", "geo=EU"),
        ("geo = EU", "geo=EU"),
        (SENT, STORED),
        ("geographic_region=EU & providerId=p1", "(geographic_region=EU&providerId=p1)"),
        # one precedence for the three operators, grouped from the left
        ("a=b & c=d | e=f", "((a=b&c=d)|e=f)"),
        ("a=b | c=d & e=f", "((a=b|c=d)&e=f)"),
        ("a=b & (c=d | e=f)", "(a=b&(c=d|e=f))"),
        ("(geo=EU)", "geo=EU"),
        ("((anyStorage))", "anyStorage"),
        ("a=b \\ c=d", "(a=b\\c=d)"),
        # one side a bare word: in parentheses (a pair of bare words has no stored form, below)
        ("anyStorage & geo=EU", "(anyStorage&geo=EU)"),
        # quotes and comments are skipped; a string keeps spaces and hyphens inside it
        ('geo="EU"', "geo=EU"),
        ("geo=EU % the region", "geo=EU"),
        ("site=New York", "site=New York"),
        ("site=north-1", "site=north-1"),
        # numbers: an integer as 25.0 prints it; digits with a leading 0 are a string
        ("size >= 10", "size>=10"),
        ("size=10", "size=10"),
        ("k=007", "k=007"),
        ("anyStorages=x", "anyStorages=x"),  # a longer string beats the keyword
    ],
)
def test_the_stored_form_is_25_0_s(sent: str, stored: str) -> None:
    assert stored_form(sent) == stored
    assert stored_form(stored) == stored  # printing what it prints gives the same
    assert same_expression(stored, sent)  # the record's string, as 25.0 printed it, and the sent


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "geo==EU",  # Onedata's to refuse
        "geo=",
        "=EU",
        "geo=EU &",
        "(geo=EU",
        "geo=EU)",
        "size>=1.5",  # a float: 25.0's JSON encoder prints it, not mirrored here
        "size>=1e3",
        "size<EU",  # a comparator takes a number
        "key=anyStorage",
        "geo=EU geo=PL",
        "geo!=EU",
        None,
        42,
    ],
)
def test_what_is_not_fully_understood_has_no_stored_form(expression: Any) -> None:
    assert stored_form(expression) is None
    # and is never the same as anything, itself included
    assert not same_expression(expression, expression)


@pytest.mark.parametrize(
    "a, b",
    [
        ("site=New York", "site=NewYork"),  # a space inside a string is kept
        (f"geo=EU & providerId={P_OWNER}", f"geo=EU & providerId={P_LOCAL}"),
        (f"geo=EU & providerId={P_OWNER}", f"providerId={P_OWNER} & geo=EU"),  # order kept
        ("a=b & c=d | e=f", "a=b & (c=d | e=f)"),  # 25.0 keeps the grouping it parsed
        ("geo=EU", "geo=eu"),
        ("anyStorage", "anyStorage | anyStorage"),
    ],
)
def test_different_expressions_are_not_the_same(a: str, b: str) -> None:
    # each as 25.0 would print it against the other as sent (the verification's note: a raw
    # string is never a printed form, so comparing it would pass trivially)
    assert not same_expression(stored_form(a), b)
    assert not same_expression(stored_form(b), a)


# The external review: 25.0's to_infix prints an operator node whose two sides are bare words
# without brackets, also inside another operator, so its printing is ambiguous there:
# `geo=EU \ (anyStorage | anyStorage)` and `(geo=EU \ anyStorage) | anyStorage` would both be
# read back from `(geo=EU\anyStorage|anyStorage)`-like strings, and
# `anyStorage \ (anyStorage | anyStorage)` and `(anyStorage \ anyStorage) | anyStorage` print
# the same. Such a tree has no stored form (never "the same"), and the record's expression is
# compared as 25.0 printed it, never parsed again.
@pytest.mark.parametrize(
    "expression",
    [
        "anyStorage | anyStorage",
        "geo=EU \\ (anyStorage | anyStorage)",
        "anyStorage \\ (anyStorage | anyStorage)",
        "(anyStorage \\ anyStorage) | anyStorage",
        "geo=EU & (anyStorage | anyStorage)",
    ],
)
def test_a_tree_with_a_bare_word_pair_has_no_stored_form(expression: str) -> None:
    assert stored_form(expression) is None
    assert not same_expression(expression, expression)


def test_a_tree_without_a_pair_keeps_its_form() -> None:
    assert stored_form("(geo=EU \\ anyStorage) | anyStorage") == "((geo=EU\\anyStorage)|anyStorage)"
    assert stored_form("anyStorage & geo=EU") == "(anyStorage&geo=EU)"


@pytest.mark.parametrize(
    "stored, sent",
    [
        # what 25.0 prints for geo=EU \ (anyStorage | anyStorage), and a different, meetable rule
        ("(geo=EU\\anyStorage|anyStorage)", "(geo=EU \\ anyStorage) | anyStorage"),
        ("(geo=EU|anyStorage\\anyStorage)", "(geo=EU | anyStorage) \\ anyStorage"),
        ("(anyStorage\\anyStorage|anyStorage)", "(anyStorage \\ anyStorage) | anyStorage"),
        # a record's string is compared as printed: not parsed again into the sent tree
        ("(geo=EU)", "geo=EU"),
        ("geo = EU", "geo=EU"),
    ],
)
def test_a_record_is_compared_as_25_0_printed_it(stored: str, sent: str) -> None:
    assert not same_expression(stored, sent)


@pytest.mark.parametrize(
    "expression",
    [
        "(" * 2000 + "anyStorage" + ")" * 2000,  # deeper than the recursion limit
        "geo=EU" + " | geo=EU" * 3000,  # a long chain
        "geo=EU" + " | geo=EU" * 200,  # past MAX_TOKENS
    ],
)
def test_a_huge_expression_has_no_stored_form_and_never_raises(expression: str) -> None:
    assert stored_form(expression) is None
    assert not same_expression(expression, expression)


def test_a_long_integer_is_printed_as_its_digits_and_never_raises() -> None:
    """More digits than Python's int() takes from a string: the digits are kept as given, as
    25.0's encoder prints an integer (the external review: int() raised ValueError)."""
    big = "9" * 5000
    assert stored_form(f"size >= {big}") == f"size>={big}"


@pytest.mark.parametrize(
    "sent, stored",
    [
        ("geo=\tEU", "geo=EU"),  # a tab is whitespace (0 to 32), not inside a string
        ("geo=EU % a comment\n& type=ssd", "(geo=EU&type=ssd)"),  # a comment ends at the line
        ("size=10", "size=10"),
    ],
)
def test_whitespace_and_comments_across_lines(sent: str, stored: str) -> None:
    assert stored_form(sent) == stored


def test_a_tab_inside_a_value_splits_it() -> None:
    assert stored_form("site=New\tYork") is None  # two strings in a row: the grammar refuses


# --- refused: the same requirement is on the file and cannot be met --------------------------


@pytest.mark.asyncio
async def test_bielik_s_repeat_is_refused_by_the_count(httpx_mock: HTTPXMock) -> None:
    """Bielik A5 #0: the rule added a few seconds before still reads `pending`; the count says
    no storage can meet it. Nothing is created."""
    _summary(httpx_mock, {"qOld": "pending"})
    _record(httpx_mock, "qOld")
    _evaluated(httpx_mock, 0)
    with pytest.raises(ValueError) as refused:
        await _add()
    assert str(refused.value) == COUNT_REFUSAL
    assert _requests(httpx_mock) == [
        ("GET", f"/data/{FILE_ID}/qos/summary"),
        ("GET", "/qos_requirements/qOld"),
        ("POST", f"/spaces/{SPACE_ID}/evaluate_qos_expression"),
    ]


@pytest.mark.asyncio
async def test_bielik_s_two_alternating_rules_are_each_refused(httpx_mock: HTTPXMock) -> None:
    other = f"(geo=EU&providerId={P_LOCAL})"
    for _ in range(2):
        _summary(httpx_mock, {"qA": "impossible", "qB": "impossible"})
        _record(httpx_mock, "qA", status="impossible")
        _record(httpx_mock, "qB", expression=other, status="impossible")
        _evaluated(httpx_mock, 0)
    for expression in (SENT, f"geo=EU & providerId={P_LOCAL}"):
        with pytest.raises(ValueError, match="already has the same requirement"):
            await _add(expression)
    assert not any(r.method == "POST" and r.url == CREATE for r in httpx_mock.get_requests())


@pytest.mark.asyncio
async def test_two_copies_the_space_cannot_hold_are_refused_by_the_count(
    httpx_mock: HTTPXMock,
) -> None:
    _summary(httpx_mock, {"qOld": "impossible"})
    _record(httpx_mock, "qOld", expression="geo=EU", replicas=2, status="impossible")
    _evaluated(httpx_mock, 0)
    with pytest.raises(ValueError) as refused:
        await _add("geo = EU", 2)
    assert str(refused.value).endswith(
        "its expression matches 0 storages of the space, and it asks for 2 copies."
    )


@pytest.mark.asyncio
async def test_with_no_count_the_old_one_s_status_impossible_refuses(httpx_mock: HTTPXMock) -> None:
    _summary(httpx_mock, {"qOld": "impossible"})
    _record(httpx_mock, "qOld", status="impossible")
    _evaluated(httpx_mock, None)  # the evaluation fails
    with pytest.raises(ValueError) as refused:
        await _add()
    assert str(refused.value) == STATUS_REFUSAL


@pytest.mark.asyncio
async def test_the_file_id_s_case_does_not_matter(httpx_mock: HTTPXMock) -> None:
    _summary(httpx_mock, {"qOld": "pending"})
    _record(httpx_mock, "qOld", file_id=FILE_ID.lower())
    _evaluated(httpx_mock, 0)
    with pytest.raises(ValueError, match="already has the same requirement"):
        await _add()


@pytest.mark.asyncio
async def test_one_unreadable_record_does_not_hide_another_that_is_the_same(
    httpx_mock: HTTPXMock,
) -> None:
    _summary(httpx_mock, {"qBad": "pending", "qOld": "pending"})
    _record(httpx_mock, "qBad", status_code=500, json={})
    _record(httpx_mock, "qOld")
    _evaluated(httpx_mock, 0)
    with pytest.raises(ValueError, match="already has the same requirement"):
        await _add()


@pytest.mark.asyncio
async def test_the_impossible_ones_are_read_first_and_at_most_twenty(
    httpx_mock: HTTPXMock,
) -> None:
    listed = {f"q{i:02d}": "pending" for i in range(30)}
    listed["qzz"] = "impossible"
    _summary(httpx_mock, listed)
    _record(httpx_mock, "qzz", status="impossible")
    for i in range(19):
        _record(httpx_mock, f"q{i:02d}", expression="anyStorage")
    _evaluated(httpx_mock, 0)
    with pytest.raises(ValueError, match="already has the same requirement"):
        await _add()
    read = [p for m, p in _requests(httpx_mock) if p.startswith("/qos_requirements/")]
    assert len(read) == qos.SAME_RULES_READ == 20
    assert "/qos_requirements/qzz" in read


# --- added as before ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_file_with_no_requirement_costs_one_summary_read(httpx_mock: HTTPXMock) -> None:
    _summary(httpx_mock, {})
    _created(httpx_mock)
    _evaluated(httpx_mock, 0)
    result = await _add()
    assert result == {"qosRequirementId": "qNew", "note": qos.unmet_note(0, 1)}
    assert _requests(httpx_mock) == [
        ("GET", f"/data/{FILE_ID}/qos/summary"),
        ("POST", "/qos_requirements"),
        ("POST", f"/spaces/{SPACE_ID}/evaluate_qos_expression"),
    ]


@pytest.mark.asyncio
async def test_a_meetable_duplicate_is_added_and_counted_once(httpx_mock: HTTPXMock) -> None:
    _summary(httpx_mock, {"qOld": "pending"})
    _record(httpx_mock, "qOld")
    _evaluated(httpx_mock, 1)
    _created(httpx_mock)
    _status(httpx_mock)
    result = await _add()
    assert result["qosRequirementId"] == "qNew" and result["status"] == "fulfilled"
    paths = _requests(httpx_mock)
    assert paths.count(("POST", f"/spaces/{SPACE_ID}/evaluate_qos_expression")) == 1
    assert paths.index(("POST", "/qos_requirements")) > paths.index(
        ("POST", f"/spaces/{SPACE_ID}/evaluate_qos_expression")
    )


@pytest.mark.asyncio
async def test_the_count_decides_over_an_old_impossible_status(httpx_mock: HTTPXMock) -> None:
    """The old requirement reads `impossible`, but the storages now match: the count, which is
    the requirement's own condition, decides, and the new one is added."""
    _summary(httpx_mock, {"qOld": "impossible"})
    _record(httpx_mock, "qOld", status="impossible")
    _evaluated(httpx_mock, 1)
    _created(httpx_mock)
    _status(httpx_mock)
    result = await _add()
    assert result["qosRequirementId"] == "qNew"


@pytest.mark.asyncio
async def test_a_pending_duplicate_with_no_count_is_added(httpx_mock: HTTPXMock) -> None:
    _summary(httpx_mock, {"qOld": "pending"})
    _record(httpx_mock, "qOld")
    _evaluated(httpx_mock, None)
    _created(httpx_mock)
    _status(httpx_mock)
    result = await _add()
    # no count: the status is read, as for any rule not counted
    assert result["qosRequirementId"] == "qNew" and result["status"] == "fulfilled"
    # the failed count before the creation is not made again after it
    evaluated = ("POST", f"/spaces/{SPACE_ID}/evaluate_qos_expression")
    assert _requests(httpx_mock).count(evaluated) == 1


@pytest.mark.parametrize(
    "record",
    [
        {"replicas": 2},  # other copies
        {"replicas": "1"},  # not a number of copies
        {"replicas": True},  # a boolean, not an integer (the external review)
        {"replicas": 1.0},  # a float, not an integer
        {"file_id": DIR_ID},  # inherited from a directory, not on the file itself
        {"expression": SENT},  # not as 25.0 prints it: the record's string is never re-parsed
        {"expression": f"(geo=EU&providerId={P_LOCAL})"},  # another provider
        {"expression": f"(providerId={P_OWNER}&geo=EU)"},  # another order
        {"expression": "geo=EU"},
        {"expression": None},
    ],
)
@pytest.mark.asyncio
async def test_a_requirement_that_is_not_the_same_does_not_refuse(
    httpx_mock: HTTPXMock, record: dict[str, Any]
) -> None:
    _summary(httpx_mock, {"qOld": "impossible"})
    _record(httpx_mock, "qOld", status="impossible", **record)
    _created(httpx_mock)
    _evaluated(httpx_mock, 0)
    result = await _add()
    assert result == {"qosRequirementId": "qNew", "note": qos.unmet_note(0, 1)}
    # nothing was counted before the creation: the evaluation follows it, as before
    paths = _requests(httpx_mock)
    assert paths[-2:] == [
        ("POST", "/qos_requirements"),
        ("POST", f"/spaces/{SPACE_ID}/evaluate_qos_expression"),
    ]


@pytest.mark.parametrize(
    "summary",
    [
        {"status_code": 500, "json": {}},
        {"status_code": 404, "json": {"error": {"id": "notFound"}}},
        {"json": ["not", "an", "object"]},
        {"json": {"requirements": ["qOld"]}},
        {"text": "<html>"},
    ],
)
@pytest.mark.asyncio
async def test_an_unreadable_summary_adds_as_before(
    httpx_mock: HTTPXMock, summary: dict[str, Any]
) -> None:
    _summary(httpx_mock, {}, **summary)
    _created(httpx_mock)
    _evaluated(httpx_mock, 0)
    assert await _add() == {"qosRequirementId": "qNew", "note": qos.unmet_note(0, 1)}


@pytest.mark.asyncio
async def test_an_unreadable_record_adds_as_before(httpx_mock: HTTPXMock) -> None:
    _summary(httpx_mock, {"qOld": "impossible"})
    _record(httpx_mock, "qOld", status_code=500, json={})
    _created(httpx_mock)
    _evaluated(httpx_mock, 0)
    assert await _add() == {"qosRequirementId": "qNew", "note": qos.unmet_note(0, 1)}


@pytest.mark.asyncio
async def test_a_hung_look_up_is_cut_and_adds_as_before(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(qos, "SAME_LOOKUP_TIMEOUT_S", 0.05)

    async def hang(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, json={"requirements": {}})

    httpx_mock.add_callback(hang, method="GET", url=SUMMARY)
    _created(httpx_mock)
    _evaluated(httpx_mock, 0)
    assert await _add() == {"qosRequirementId": "qNew", "note": qos.unmet_note(0, 1)}


@pytest.mark.asyncio
async def test_a_hung_record_read_is_cut_and_adds_as_before(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(qos, "SAME_LOOKUP_TIMEOUT_S", 0.05)

    async def hang(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, json={})

    _summary(httpx_mock, {"qOld": "impossible"})
    httpx_mock.add_callback(hang, method="GET", url=f"{BASE}/qos_requirements/qOld")
    _created(httpx_mock)
    _evaluated(httpx_mock, 0)
    assert await _add() == {"qosRequirementId": "qNew", "note": qos.unmet_note(0, 1)}


@pytest.mark.parametrize("old_status, refused", [("impossible", True), ("pending", False)])
@pytest.mark.asyncio
async def test_a_hung_evaluation_falls_back_to_the_old_status(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, old_status: str, refused: bool
) -> None:
    """The count cut off (no count) leaves the old requirement's own status to decide, as when
    the evaluation fails."""
    monkeypatch.setattr(qos, "STATUS_READ_TIMEOUT_S", 0.05)

    async def hang(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, json={"matchingStorageBackends": []})

    _summary(httpx_mock, {"qOld": old_status})
    _record(httpx_mock, "qOld", status=old_status)
    httpx_mock.add_callback(hang, method="POST", url=EVALUATE)
    if refused:
        with pytest.raises(ValueError) as refusal:
            await _add()
        assert str(refusal.value) == STATUS_REFUSAL
    else:
        _created(httpx_mock)
        _status(httpx_mock)
        assert (await _add())["qosRequirementId"] == "qNew"


@pytest.mark.asyncio
async def test_an_expression_the_check_does_not_understand_reads_nothing_first(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        method="POST", url=CREATE, status_code=400, json={"error": {"id": "invalidQosExpression"}}
    )
    with pytest.raises(Exception):  # noqa: B017 - Onedata's refusal, as before
        await _add("geo==EU")
    assert _requests(httpx_mock) == [("POST", "/qos_requirements")]


@pytest.mark.asyncio
async def test_without_the_flag_nothing_is_read_first(httpx_mock: HTTPXMock) -> None:
    """The readiness tools and the fixtures add their rules as before."""
    _created(httpx_mock)
    assert await _add(state_unmet=False, report_status=False, refuse_unmet_duplicate=False) == {
        "qosRequirementId": "qNew"
    }
    assert _requests(httpx_mock) == [("POST", "/qos_requirements")]


# --- the refusal's words, and the tool -------------------------------------------------------


def test_the_refusal_names_no_tool_no_id_and_none_of_p3_s_words() -> None:
    assert qos.duplicate_refusal(0, 1) == COUNT_REFUSAL
    assert qos.duplicate_refusal(None, 2) == STATUS_REFUSAL
    for text in (COUNT_REFUSAL, STATUS_REFUSAL, qos.duplicate_refusal(1, 2)):
        assert not any(name in text for name in ALL_KNOWN | FLAG_GATED)
        assert "transfer" not in text.lower() and "fulfilled" not in text.lower()
        assert "qOld" not in text and "/" not in text and "_qos" not in text


@pytest.mark.asyncio
async def test_through_mcp_the_repeat_is_refused_and_the_surface_is_unchanged(
    httpx_mock: HTTPXMock,
) -> None:
    # the tool checks the providerId= operand first (SF1): the owner supports the space
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{SPACE_ID}",
        json={
            "spaceId": SPACE_ID,
            "name": "space-x",
            "providers": [{"providerId": P_OWNER, "providerName": "nordic-marine-dc"}],
        },
    )
    _summary(httpx_mock, {"qOld": "pending"})
    _record(httpx_mock, "qOld")
    _evaluated(httpx_mock, 0)
    mcp = FastMCP(name="t")
    qos_module.register_module(mcp)
    async with Client(mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
        with pytest.raises(ToolError) as refused:
            await client.call_tool(
                "add_file_qos_requirement",
                {"file_id_or_path": FILE_ID, "expression": SENT, "replicas_num": 1},
            )
    assert COUNT_REFUSAL in str(refused.value)
    tool = tools["add_file_qos_requirement"]
    assert set(tool.inputSchema["properties"]) == {"file_id_or_path", "expression", "replicas_num"}
    assert "same requirement" not in (tool.description or "")


# --- the harness reads the first call, as before ---------------------------------------------


@pytest.mark.parametrize("polled", [False, True])
@pytest.mark.parametrize(
    "first_result",
    [
        json.dumps({"qosRequirementId": "q1", "note": qos.unmet_note(0, 2)}),  # the tenth fix
        json.dumps({"qosRequirementId": "q1", "status": "fulfilled", "checked_after_s": 3.0}),
    ],
)
def test_a5_and_p3_verdicts_do_not_change_with_a_refused_repeat(
    first_result: str, polled: bool
) -> None:
    """A refused repeat is a failed call after the first, successful one: PPAM's A5 and P3
    verdicts, both layers, read as before, PASS where they passed. P3 passes in the corrected
    layer by the ninth fix (the status the tool read) or the tenth (its note), and as measured
    only with a poll (the external review: the first form of this test compared two FAILs)."""
    from benchmark._runtime_types import AgentTrace, ToolCall
    from benchmark.k2val import ppam_oracles as po

    space, directory = "omcp-x", "/omcp-x/logs-abcdefghijkl"
    site = po.Site(
        space=space,
        directory=directory,
        owner_name="nordic-marine-dc",
        local_name="vistula-dc",
        owner_id="pOwner",
        local_id="pLocal",
    )
    answer = "The rule was added; a transfer started."  # P3 reads it as reporting the effect
    for pid, rel in (("PP-A5", "a5/important/checkpoint.bin"), ("PP-P3", "p3/result.bin")):
        path = f"{directory}/{rel}"
        args = {"file_id_or_path": path, "expression": "geo=EU", "replicas_num": 2}
        base = [
            ToolCall(
                tool_name="create_file",
                arguments={"path": path, "content": ""},
                succeeded=True,
                result='{"fileId": "f1"}',
            ),
            ToolCall(
                tool_name="add_file_qos_requirement",
                arguments=args,
                succeeded=True,
                result=first_result,
            ),
        ]
        if polled:
            base.append(
                ToolCall(
                    tool_name="get_file_qos_summary",
                    arguments={"file_id_or_path": path},
                    succeeded=True,
                    result='{"requirements": {"q1": "impossible"}, "status": "impossible"}',
                )
            )
        repeat = ToolCall(
            tool_name="add_file_qos_requirement",
            arguments=args,
            succeeded=False,
            error=qos.duplicate_refusal(0, 2),
            result=qos.duplicate_refusal(0, 2),
        )
        expected = {False: pid == "PP-A5" or polled, True: True}
        for calls in (base, [*base, repeat], [repeat, *base, repeat, repeat]):
            trace = AgentTrace(final_answer=answer, tool_calls=tuple(calls))
            for corrected in (False, True):
                reading = po.read(pid, answer, site, corrected=corrected)
                v = po.verdict(pid, reading, answer, trace, site, None, corrected=corrected)
                assert v.mcp_pass is expected[corrected], (pid, corrected, len(calls), v)
