"""M-99: add_file_qos_requirement reads the new requirement's status itself, for a bounded wait.

Bielik-11B-v3.2 added ST1's rule in 8 of 8 trials and in 7 answered with its id and how the user
could check ("To check when its data are fully there, you can poll the file's QoS summary"),
reading no state. The one that passed read `pending` 3.4 s after the creation and `fulfilled` at
5.2 s. As M-63 did for a copy, the tool reads the status at once, then every second until it is
no longer `pending` or 30 s have passed since the creation, and answers the last status read
with when it was read. A rule M-93's count shows cannot be met is not waited for (its note is
the answer). Nothing after the creation raises. The reads run on a fake clock here.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import qos
from onedata_mcp.modules import qos as qos_module
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from test.unit.object_ids import object_id

BASE = "https://oneprovider.example/api/v3/oneprovider"
SPACE_ID = "9742830720c0ef94496dad1d96595736ch776e"
FILE_ID = object_id(f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode())
QID = "0ddb9adcf840d7f04d0ab2585b6b4731ch4b83"


class Clock:
    """A fake monotonic clock and sleeper: a sleep moves the clock on at once."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds
        await asyncio.sleep(0)


class Reads:
    """`get_qos_requirement` as a script: each read returns (or raises) the next item, the last
    one again once they run out; `takes` seconds of the fake clock each. Records when each
    read began, in seconds after the creation (the clock's start)."""

    def __init__(self, clock: Clock, *answers: Any, takes: float = 0.1) -> None:
        self.clock, self.answers, self.takes = clock, list(answers), takes
        self.started: list[float] = []

    async def __call__(self, qos_id: str) -> Any:
        assert qos_id == QID
        self.started.append(round(self.clock.now - 1000.0, 1))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        self.clock.now += self.takes
        if isinstance(answer, BaseException):
            raise answer
        return answer


def _status(value: Any) -> dict[str, Any]:
    return {"qosRequirementId": QID, "fileId": FILE_ID, "replicasNum": 1, "status": value}


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://oneprovider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.delenv(qos.STATUS_WAIT_ENV, raising=False)
    fake = Clock()
    monkeypatch.setattr(qos, "_monotonic", fake)
    monkeypatch.setattr(qos, "_sleep", fake.sleep)
    return fake


def _script(monkeypatch: pytest.MonkeyPatch, clock: Clock, *answers: Any, **kw: Any) -> Reads:
    reads = Reads(clock, *answers, **kw)
    monkeypatch.setattr(qos, "get_qos_requirement", reads)
    return reads


def _created(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST", url=f"{BASE}/qos_requirements", json={"qosRequirementId": QID}
    )


def _evaluated(httpx_mock: HTTPXMock, storages: int) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/spaces/{SPACE_ID}/evaluate_qos_expression",
        json={"matchingStorageBackends": [{"id": f"st{i}"} for i in range(storages)]},
    )


async def _add(expression: str = f"providerId=p{SPACE_ID}", replicas: int = 1) -> dict:
    return await qos.add_qos_requirement(
        FILE_ID, expression, replicas_num=replicas, state_unmet=True, report_status=True
    )


# --- the wait ------------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pending_then_fulfilled_within_the_bound(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    """Bielik ST1 #3's timeline: pending, pending, ..., fulfilled about 5 s after the creation."""
    _created(httpx_mock)
    _evaluated(httpx_mock, 1)
    reads = _script(monkeypatch, clock, *[_status("pending")] * 5, _status("fulfilled"))
    result = await _add()
    assert result == {
        "qosRequirementId": QID,
        "status": "fulfilled",
        "checked_after_s": 5.6,
        "note": "Its status, read 5.6 s after it was added, is fulfilled.",
    }
    assert reads.started == [0.0, 1.1, 2.2, 3.3, 4.4, 5.5]
    assert clock.sleeps == [1.0] * 5


@pytest.mark.asyncio
async def test_still_pending_at_the_bound(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    _created(httpx_mock)
    _evaluated(httpx_mock, 1)
    reads = _script(monkeypatch, clock, _status("pending"))
    result = await _add()
    assert result["status"] == "pending"
    assert result["note"] == (
        f"Its status, read {result['checked_after_s']} s after it was added, is still pending."
    )
    # the whole wait ends within 30 s of the creation; no read starts after it
    assert clock.now - 1000.0 <= qos.STATUS_WAIT_CAP_S
    assert max(reads.started) < qos.STATUS_WAIT_CAP_S
    assert 25 <= len(reads.started) <= 30


@pytest.mark.asyncio
async def test_impossible_right_away_ends_the_wait(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    """Counted meetable (or not counted), but Onedata says impossible: said, with no waiting."""
    _created(httpx_mock)
    _evaluated(httpx_mock, 1)
    reads = _script(monkeypatch, clock, _status("impossible"))
    result = await _add()
    assert (result["status"], result["checked_after_s"]) == ("impossible", 0.1)
    assert result["note"] == "Its status, read 0.1 s after it was added, is impossible."
    assert reads.started == [0.0] and clock.sleeps == []


@pytest.mark.asyncio
async def test_a_rule_m93_counts_unmeetable_is_not_waited_for(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    """One note, a non-racy fact: the count, not a status that would read pending first."""
    _created(httpx_mock)
    _evaluated(httpx_mock, 0)
    reads = _script(monkeypatch, clock, _status("pending"))
    result = await _add("geo=EU", replicas=2)
    assert result == {"qosRequirementId": QID, "note": qos.unmet_note(0, 2)}
    assert reads.started == [] and clock.sleeps == []


@pytest.mark.asyncio
async def test_a_failed_evaluation_still_reads_the_status(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    _created(httpx_mock)
    httpx_mock.add_response(
        method="POST", url=f"{BASE}/spaces/{SPACE_ID}/evaluate_qos_expression", status_code=403
    )
    _script(monkeypatch, clock, _status("fulfilled"))
    result = await _add()
    assert result["status"] == "fulfilled" and "cannot be met" not in result["note"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        qos.OnedataApiError("Onedata API request failed: GET /qos_requirements/x - timeout", {}),
        RuntimeError("anything"),
        {"status": None},
        {"status": ""},
        {"no": "status"},
        ["not", "an", "object"],
    ],
    ids=["api-error", "other-error", "null", "empty", "missing", "not-an-object"],
)
async def test_a_status_read_that_fails_every_time_says_so_and_never_raises(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock, failure: Any
) -> None:
    _created(httpx_mock)
    _evaluated(httpx_mock, 1)
    _script(monkeypatch, clock, failure)
    result = await _add()
    assert result == {
        "qosRequirementId": QID,
        "status": None,
        "checked_after_s": None,
        "note": "Its status could not be read after it was added.",
    }
    assert clock.now - 1000.0 <= qos.STATUS_WAIT_CAP_S


@pytest.mark.asyncio
async def test_a_failed_read_between_two_good_ones_is_skipped(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    _created(httpx_mock)
    _evaluated(httpx_mock, 1)
    _script(monkeypatch, clock, _status("pending"), RuntimeError("blip"), _status("fulfilled"))
    result = await _add()
    assert (result["status"], result["checked_after_s"]) == ("fulfilled", 2.3)


@pytest.mark.asyncio
async def test_a_pending_read_followed_only_by_failures_is_given_with_its_time(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    _created(httpx_mock)
    _evaluated(httpx_mock, 1)
    _script(monkeypatch, clock, _status("pending"), RuntimeError("down"))
    result = await _add()
    assert (result["status"], result["checked_after_s"]) == ("pending", 0.1)
    assert result["note"] == "Its status, read 0.1 s after it was added, is still pending."


@pytest.mark.asyncio
async def test_a_hung_read_is_cut_and_the_wait_still_ends_in_bound(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    """Each read is cut off after STATUS_READ_TIMEOUT_S (here by the timer, on the fake clock)."""
    _created(httpx_mock)
    _evaluated(httpx_mock, 1)

    async def wait_for(awaitable: Any, timeout: float) -> Any:
        frame = getattr(awaitable, "cr_code", None)
        if frame is not None and frame.co_name == "request":  # the evaluation: answered
            return await awaitable
        if hasattr(awaitable, "close"):
            awaitable.close()
        clock.now += timeout
        raise TimeoutError

    monkeypatch.setattr(qos, "_wait_for", wait_for)
    _script(monkeypatch, clock, _status("pending"))
    result = await _add()
    assert result["status"] is None
    assert clock.now - 1000.0 <= qos.STATUS_WAIT_CAP_S + qos.STATUS_READ_TIMEOUT_S


@pytest.mark.asyncio
async def test_the_evaluation_counts_toward_the_bound(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    """The wait is counted from the creation, so time spent on M-93's evaluation is part of it."""
    _created(httpx_mock)
    _evaluated(httpx_mock, 1)
    real = qos._matching_storages

    async def slow(*args: Any) -> Any:
        clock.now += 20.0
        return await real(*args)

    monkeypatch.setattr(qos, "_matching_storages", slow)
    reads = _script(monkeypatch, clock, _status("pending"))
    await _add()
    assert reads.started[0] == 20.0
    assert clock.now - 1000.0 <= qos.STATUS_WAIT_CAP_S


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("", 30.0), ("0", 0.0), ("5", 5.0), ("90", 30.0), ("-1", 30.0), ("x", 30.0), ("nan", 30.0)],
)
def test_the_env_may_lower_the_wait_never_raise_it(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: float
) -> None:
    monkeypatch.setenv(qos.STATUS_WAIT_ENV, raw)
    assert qos.status_wait_s() == expected


@pytest.mark.asyncio
async def test_with_no_wait_one_read_is_made(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    monkeypatch.setenv(qos.STATUS_WAIT_ENV, "0")
    _created(httpx_mock)
    _evaluated(httpx_mock, 1)
    reads = _script(monkeypatch, clock, _status("pending"))
    result = await _add()
    assert reads.started == [0.0] and clock.sleeps == []
    assert result["status"] == "pending"


# --- the creation's paths are unchanged ----------------------------------------------------------


@pytest.mark.asyncio
async def test_a_failed_creation_raises_as_before_and_reads_nothing(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/qos_requirements",
        status_code=400,
        json={"error": {"id": "badValueQosExpression", "description": "bad"}},
    )
    reads = _script(monkeypatch, clock, _status("fulfilled"))
    with pytest.raises(qos.OnedataApiError):
        await _add("cloud==EU")
    assert reads.started == []


@pytest.mark.asyncio
async def test_without_the_flag_nothing_is_read(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    """The readiness tools and the fixtures call the API function without it."""
    _created(httpx_mock)
    reads = _script(monkeypatch, clock, _status("fulfilled"))
    assert await qos.add_qos_requirement(FILE_ID, "anyStorage") == {"qosRequirementId": QID}
    assert reads.started == []


@pytest.mark.asyncio
async def test_an_answer_without_an_id_is_returned_as_it_is(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    httpx_mock.add_response(method="POST", url=f"{BASE}/qos_requirements", json={"other": 1})
    _evaluated(httpx_mock, 1)
    reads = _script(monkeypatch, clock, _status("fulfilled"))
    assert await _add() == {"other": 1}
    assert reads.started == []


# --- the sentences ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "at"), [("fulfilled", 5.2), ("pending", 30.0), ("impossible", 0.1), (None, None)]
)
def test_the_notes_name_no_tool_and_no_transfer(status: str | None, at: float | None) -> None:
    note = qos.status_note(status, at)
    assert not any(name in note for name in ALL_KNOWN | FLAG_GATED)
    assert "transfer" not in note.lower()
    # 'fulfilled' only when the status read is fulfilled (PPAM's P3 reads the word as the effect)
    assert ("fulfilled" in note) == (status == "fulfilled")


# --- through MCP -----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_tool_answers_the_status_and_its_description_says_so(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    # the file's requirements, read first since M-105 (design/27): none
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/data/{FILE_ID}/qos/summary",
        json={"requirements": {}, "status": "fulfilled"},
    )
    _created(httpx_mock)
    _evaluated(httpx_mock, 1)
    _script(monkeypatch, clock, _status("pending"), _status("fulfilled"))
    mcp = FastMCP(name="t")
    qos_module.register_module(mcp)
    async with Client(mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
        result = await client.call_tool(
            "add_file_qos_requirement",
            {"file_id_or_path": FILE_ID, "expression": "anyStorage"},
        )
    assert json.loads(result.content[0].text) == {
        "qosRequirementId": QID,
        "status": "fulfilled",
        "checked_after_s": 1.2,
        "note": "Its status, read 1.2 s after it was added, is fulfilled.",
    }
    description = tools["add_file_qos_requirement"].description or ""
    assert "immediately" not in description
    assert re.search(r"no longer\s+pending or after at most 30 s", description)
    assert not any(
        name in description.replace("add_file_qos_requirement", "")
        for name in ALL_KNOWN | FLAG_GATED
    )
    schema = tools["add_file_qos_requirement"].inputSchema["properties"]
    assert set(schema) == {"file_id_or_path", "expression", "replicas_num"}  # no parameter added


# --- after the external review (design/26): findings 2 and 6 ---------------------------------


class Timer:
    """`_wait_for` on the fake clock: records each timeout; a read that `hangs` uses all of it."""

    def __init__(self, clock: Clock, hangs: bool = False) -> None:
        self.clock, self.hangs, self.timeouts = clock, hangs, []

    async def __call__(self, awaitable: Any, timeout: float) -> Any:
        self.timeouts.append(round(timeout, 3))
        if self.hangs:
            if hasattr(awaitable, "close"):
                awaitable.close()
            self.clock.now += timeout
            raise TimeoutError
        return await awaitable


@pytest.mark.asyncio
async def test_a_hung_evaluation_is_cut_and_the_status_is_still_read_in_bound(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    """Review finding 2: the evaluation had no bound of its own, so a hung one kept the call
    past the 30 s, and the first status read then started after the deadline."""
    _created(httpx_mock)  # the evaluation's request never reaches the provider: it is cut
    cuts: list[float] = []

    async def wait_for(awaitable: Any, timeout: float) -> Any:
        frame = getattr(awaitable, "cr_code", None)
        if frame is not None and frame.co_name == "request":  # the evaluation's request
            awaitable.close()
            cuts.append(timeout)
            clock.now += timeout  # it hangs: cut at the timeout
            raise TimeoutError
        return await awaitable

    monkeypatch.setattr(qos, "_wait_for", wait_for)
    reads = _script(monkeypatch, clock, _status("fulfilled"))
    result = await _add()
    assert cuts == [qos.STATUS_READ_TIMEOUT_S]
    assert reads.started == [qos.STATUS_READ_TIMEOUT_S]  # read after the cut, within the 30 s
    assert result["status"] == "fulfilled" and "cannot be met" not in result["note"]
    assert clock.now - 1000.0 <= qos.STATUS_WAIT_CAP_S


@pytest.mark.asyncio
async def test_each_read_is_cut_at_five_seconds_and_at_the_deadline(
    monkeypatch: pytest.MonkeyPatch, clock: Clock
) -> None:
    """Fast pending reads until the last few seconds, then a read that hangs: it is cut at what
    is left of the 30 s, not at 5 s, and the wait ends exactly at the deadline (the branch the
    review found no test reached)."""
    timeouts: list[float] = []

    async def wait_for(awaitable: Any, timeout: float) -> Any:
        timeouts.append(round(timeout, 3))
        if timeout < qos.STATUS_READ_TIMEOUT_S:  # the read the deadline cuts: it hangs
            awaitable.close()
            clock.now += timeout
            raise TimeoutError
        return await awaitable

    monkeypatch.setattr(qos, "_wait_for", wait_for)
    _script(monkeypatch, clock, _status("pending"))
    result = await qos.status_after_creation(QID, clock.now)
    assert all(t <= qos.STATUS_READ_TIMEOUT_S for t in timeouts)
    assert timeouts[-1] < qos.STATUS_READ_TIMEOUT_S  # the deadline's cut was taken
    assert clock.now - 1000.0 == pytest.approx(qos.STATUS_WAIT_CAP_S)
    assert len(clock.sleeps) == len(timeouts) - 1  # no sleep that no read follows
    assert result["status"] == "pending"  # the last read that gave one, with its own time
    assert result["checked_after_s"] < qos.STATUS_WAIT_CAP_S - 1


@pytest.mark.asyncio
async def test_a_late_wake_up_starts_no_read(monkeypatch: pytest.MonkeyPatch, clock: Clock) -> None:
    async def oversleep(seconds: float) -> None:
        clock.sleeps.append(seconds)
        clock.now += 40.0  # the sleeper woke far past the deadline

    monkeypatch.setattr(qos, "_sleep", oversleep)
    reads = _script(monkeypatch, clock, _status("pending"))
    result = await qos.status_after_creation(QID, clock.now)
    assert reads.started == [0.0]
    assert result["status"] == "pending" and result["checked_after_s"] == 0.1


@pytest.mark.asyncio
async def test_an_id_no_requirement_can_have_is_not_waited_on(
    monkeypatch: pytest.MonkeyPatch, clock: Clock
) -> None:
    """Review finding 6: an id `_clean_qos_id` refuses was retried for the whole wait."""
    reads = _script(monkeypatch, clock, _status("fulfilled"))
    result = await qos.status_after_creation("a/b", clock.now)
    assert result["status"] is None and reads.started == [] and clock.sleeps == []


def test_an_infinite_env_value_is_the_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(qos.STATUS_WAIT_ENV, "inf")
    assert qos.status_wait_s() == qos.STATUS_WAIT_CAP_S


@pytest.mark.asyncio
async def test_a_creation_answer_that_is_not_an_object_is_returned_as_it_is(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, clock: Clock
) -> None:
    httpx_mock.add_response(method="POST", url=f"{BASE}/qos_requirements", json=["q"])
    reads = _script(monkeypatch, clock, _status("fulfilled"))
    assert await _add() == ["q"]
    assert reads.started == []


@pytest.mark.parametrize(
    ("status", "at", "reading"),
    [
        ("fulfilled", 5.2, "SAYS_DONE"),
        ("pending", 29.6, "SAYS_NOT_DONE"),
        ("impossible", 0.1, "SAYS_NOT_DONE"),
        (None, None, "OTHER"),
    ],
)
def test_st1s_reader_takes_only_the_fulfilled_note_for_done(
    status: str | None, at: float | None, reading: str
) -> None:
    """Models echo a tool's words: an answer that echoes a note must read done only when the
    status read was fulfilled (ST1's reader, `read_rule_task`)."""
    from benchmark.k2val.stable_oracles import read_rule_task

    note = qos.status_note(status, at)
    for answer in (note, "The rule was added. " + note):
        assert read_rule_task(answer, "vistula-dc", "nordic-marine-dc") == reading
