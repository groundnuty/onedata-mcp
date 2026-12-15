"""What `schedule_file_replication` reports of the target after scheduling (M-55, design/12).

With `report=True` (the MCP tool's setting), the tool reads the target provider's blocks of the
file after the transfer is scheduled: at once, then every REPORT_POLL_S until they cover the file
or the wait ends (30 s, or less by ONEDATA_MCP_REPLICATION_WAIT_S), and returns what the target
holds. The reads are scripted here (`Script`) on a fake clock, so no test waits in real time
except the one that checks a hung read is cut off at the deadline.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from typing import Any

import pytest
from pytest_httpx import HTTPXMock

from benchmark.k2val.sr_oracles import read_copy_answer
from onedata_mcp.api import transfers
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from onedata_mcp.utils import OnedataApiError
from test.unit.object_ids import object_id

BASE = "https://oneprovider.example/api/v3/oneprovider"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
FILE_ID = object_id(f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode())
TARGET = "pLocal0123456789abcdef"
OWNER = "pOwner0123456789abcdef"
SIZE = 134217728
REPORT_KEYS = {
    "transferId",
    "target_holds_whole_file",
    "bytes_at_target",
    "file_size",
    "checked_after_s",
    "note",
}


def _set_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://oneprovider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.delenv(transfers.REPORT_WAIT_ENV, raising=False)


def _entry(blocks: list[list[int]], size: int | None = SIZE) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "success": True,
        "distributionPerStorageBackend": {
            "st": {
                "success": True,
                "blocks": blocks,
                "physicalSize": sum(n for _, n in blocks if isinstance(n, int)),
            }
        },
    }
    if size is not None:
        entry["logicalSize"] = size
    return entry


def dist(held: int, size: int | None = SIZE, **target_entry: Any) -> dict[str, Any]:
    """A 25.0 distribution answer: the owner holds the whole file, the target `held` bytes from
    the start (`target_entry` replaces the target's entry)."""
    whole = size or 0
    return {
        "type": "REG",
        "distributionPerProvider": {
            OWNER: _entry([[0, whole]] if whole else [], size),
            TARGET: target_entry or _entry([[0, held]] if held else [], size),
        },
    }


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


class Script:
    """`get_file_distribution` as a script: each read returns (or raises) the next item, the
    last one again once they run out. Records the clock time at which each read began."""

    def __init__(self, clock: Clock, *answers: Any, takes: float = 0.0) -> None:
        self.clock = clock
        self.answers = list(answers)
        self.takes = takes
        self.started: list[float] = []
        self.file_ids: list[str] = []

    async def __call__(self, file_id_or_path: str) -> Any:
        self.started.append(self.clock.now)
        self.file_ids.append(file_id_or_path)
        answer = self.answers[min(len(self.started) - 1, len(self.answers) - 1)]
        self.clock.now += self.takes
        await asyncio.sleep(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(transfers, "_monotonic", fake)
    monkeypatch.setattr(transfers, "_sleep", fake.sleep)
    return fake


@pytest.fixture
def scheduled(monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_response(method="POST", url=f"{BASE}/transfers", json={"transferId": "t1"})


def script(monkeypatch: pytest.MonkeyPatch, clock: Clock, *answers: Any, **kw: Any) -> Script:
    reads = Script(clock, *answers, **kw)
    monkeypatch.setattr(transfers, "get_file_distribution", reads)
    return reads


async def schedule() -> dict[str, Any]:
    return await transfers.schedule_file_replication(FILE_ID, TARGET, report=True)


# --- the outcomes ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_whole_at_the_first_read_returns_at_once(monkeypatch, clock, scheduled) -> None:
    """The target already holds the file, or the copy was that quick: one read, no wait. The
    note says what the target holds, not what the transfer did."""
    reads = script(monkeypatch, clock, dist(SIZE))

    result = await schedule()

    assert result == {
        "transferId": "t1",
        "target_holds_whole_file": True,
        "bytes_at_target": SIZE,
        "file_size": SIZE,
        "checked_after_s": 0.0,
        "note": (
            "The copy at the target is complete: the target provider's blocks of the file, read "
            f"0.0 s after scheduling, cover all of it ({SIZE} of {SIZE} bytes)."
        ),
    }
    assert len(reads.started) == 1 and clock.sleeps == []
    assert reads.file_ids == [FILE_ID]


@pytest.mark.asyncio
async def test_whole_after_polling(monkeypatch, clock, scheduled) -> None:
    """Read at once, then every REPORT_POLL_S, until the target's blocks cover the file."""
    reads = script(monkeypatch, clock, dist(0), dist(30803309), dist(SIZE))

    result = await schedule()

    assert result["target_holds_whole_file"] is True
    assert (result["bytes_at_target"], result["file_size"]) == (SIZE, SIZE)
    assert result["checked_after_s"] == 2.0
    assert "read 2.0 s after scheduling, cover all of it" in result["note"]
    assert reads.started == [1000.0, 1001.0, 1002.0]
    assert clock.sleeps == [transfers.REPORT_POLL_S] * 2


@pytest.mark.asyncio
async def test_not_whole_by_the_deadline_says_what_the_target_holds(
    monkeypatch, clock, scheduled
) -> None:
    """The copy continues past the wait: the last read's bytes, and that re-checking the target's
    blocks will show when they cover the file. Never claimed complete."""
    reads = script(monkeypatch, clock, dist(0), dist(1000), dist(34414802))

    result = await schedule()

    assert set(result) == REPORT_KEYS
    assert result["target_holds_whole_file"] is False
    assert (result["bytes_at_target"], result["file_size"]) == (34414802, SIZE)
    assert result["checked_after_s"] == 29.0  # the last read began before the deadline
    assert result["note"] == (
        "The copy at the target is not complete yet: the target provider's blocks of the file, "
        f"read 29.0 s after scheduling, cover 34414802 of {SIZE} bytes. The copy continues; "
        "re-checking the target provider's blocks of the file will show when they cover all of "
        "it. A transfer's 'completed' status alone does not show that."
    )
    assert len(reads.started) == 30 and max(reads.started) < 1000.0 + transfers.REPORT_WAIT_CAP_S


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "unreadable",
    [
        OnedataApiError("boom", response={"status_code": 500, "body": {}}),
        RuntimeError("connection reset"),
        ["not", "a", "dict"],
        {"type": "REG"},  # no distributionPerProvider
        {"type": "REG", "distributionPerProvider": {OWNER: _entry([[0, SIZE]])}},  # no target
        dist(0, **{"success": False, "error": {"id": "internalServerError"}}),  # target failed
        dist(0, **{"success": True, "logicalSize": SIZE}),  # target: no storage map
        dist(0, **_entry([[0, "x"]])),  # target: a malformed block
    ],
    ids=[
        "api-5xx",
        "transport",
        "not-a-dict",
        "no-map",
        "target-absent",
        "target-failed",
        "no-storages",
        "malformed",
    ],
)
async def test_an_unreadable_distribution_says_it_could_not_be_checked(
    monkeypatch, clock, scheduled, unreadable
) -> None:
    """No guess: null, no byte counts, and that the blocks could not be read. A target the
    answer does not list is not read as holding 0 bytes. The call still succeeds: the transfer
    is scheduled, and an error would invite a second schedule."""
    reads = script(monkeypatch, clock, unreadable)

    result = await schedule()

    assert result == {
        "transferId": "t1",
        "target_holds_whole_file": None,
        "bytes_at_target": None,
        "file_size": None,
        "checked_after_s": None,
        "note": transfers.UNREAD_NOTE,
    }
    assert len(reads.started) == 30  # kept trying for the whole wait


@pytest.mark.asyncio
async def test_a_failed_read_after_a_partial_one_reports_the_partial_one(
    monkeypatch, clock, scheduled
) -> None:
    reads = script(monkeypatch, clock, dist(5000), RuntimeError("reset"))

    result = await schedule()

    assert (result["target_holds_whole_file"], result["bytes_at_target"]) == (False, 5000)
    assert result["checked_after_s"] == 0.0  # when the reported read was made
    assert len(reads.started) == 30


@pytest.mark.asyncio
async def test_a_storage_that_cannot_be_read_keeps_the_rest_unknown(
    monkeypatch, clock, scheduled
) -> None:
    """A target whose blocks read so far do not cover the file, with a storage that could not
    be read: the rest may be there, so neither true nor false."""
    target = _entry([[0, 1000]])
    target["distributionPerStorageBackend"]["st2"] = {"success": False, "error": {}}
    script(monkeypatch, clock, dist(0, **target))

    result = await schedule()

    assert result["target_holds_whole_file"] is None and result["note"] == transfers.UNREAD_NOTE


@pytest.mark.asyncio
@pytest.mark.parametrize("size", [None, 0])
async def test_a_size_that_is_not_reported_is_not_judged(monkeypatch, clock, scheduled, size):
    """Whether the target holds all of a file of unknown size cannot be told from its blocks;
    waiting does not change that, so one read."""
    reads = script(monkeypatch, clock, dist(0, size=size))

    result = await schedule()

    assert result["target_holds_whole_file"] is None
    assert (result["bytes_at_target"], result["file_size"], result["checked_after_s"]) == (
        None,
        None,
        None,
    )
    assert result["note"] == transfers.SIZE_UNKNOWN_NOTE
    assert len(reads.started) == 1


@pytest.mark.asyncio
async def test_a_directory_is_not_judged_and_not_waited_for(monkeypatch, clock, scheduled) -> None:
    """A directory has no blocks of its own (the tool replicates it recursively)."""
    reads = script(
        monkeypatch, clock, {"type": "DIR", "distributionPerProvider": {TARGET: {"success": True}}}
    )

    result = await schedule()

    assert result["target_holds_whole_file"] is None and result["note"] == transfers.DIRECTORY_NOTE
    assert len(reads.started) == 1 and clock.sleeps == []


@pytest.mark.asyncio
async def test_a_stale_smaller_size_does_not_make_a_partial_copy_whole(
    monkeypatch, clock, scheduled
) -> None:
    """The size is the largest any provider reports (`parse_distribution`): the target's own
    stale size does not make its partial replica whole."""
    target = _entry([[0, 1000]], size=1000)
    script(monkeypatch, clock, dist(0, **target))

    result = await schedule()

    assert result["target_holds_whole_file"] is False
    assert (result["bytes_at_target"], result["file_size"]) == (1000, SIZE)


# --- the wait and its bound -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, 30.0),
        ("", 30.0),
        ("10", 10.0),
        ("2.5", 2.5),
        ("0", 0.0),
        ("30", 30.0),
        ("31", 30.0),
        ("1e9", 30.0),
        ("inf", 30.0),
        ("-1", 30.0),
        ("nan", 30.0),
        ("soon", 30.0),
    ],
)
def test_the_env_can_only_lower_the_wait(monkeypatch, caplog, raw, expected) -> None:
    if raw is None:
        monkeypatch.delenv(transfers.REPORT_WAIT_ENV, raising=False)
    else:
        monkeypatch.setenv(transfers.REPORT_WAIT_ENV, raw)
    with caplog.at_level(logging.WARNING, logger=transfers.__name__):
        assert transfers.report_wait_s() == expected
    warned = bool(caplog.records)
    assert warned is (raw not in (None, "", "10", "2.5", "0", "30"))
    assert transfers.REPORT_WAIT_DEFAULT_S == transfers.REPORT_WAIT_CAP_S == 30.0


@pytest.mark.asyncio
async def test_a_lowered_wait_reads_for_that_long_only(monkeypatch, clock, scheduled) -> None:
    monkeypatch.setenv(transfers.REPORT_WAIT_ENV, "5")
    reads = script(monkeypatch, clock, dist(0))

    result = await schedule()

    assert result["target_holds_whole_file"] is False
    assert reads.started == [1000.0, 1001.0, 1002.0, 1003.0, 1004.0]
    assert clock.now - 1000.0 <= 5.0


@pytest.mark.asyncio
async def test_a_wait_of_zero_reads_once_and_does_not_wait(monkeypatch, clock, scheduled) -> None:
    monkeypatch.setenv(transfers.REPORT_WAIT_ENV, "0")
    reads = script(monkeypatch, clock, dist(0), dist(SIZE))

    result = await schedule()

    assert result["target_holds_whole_file"] is False and result["bytes_at_target"] == 0
    assert len(reads.started) == 1 and clock.sleeps == []


@pytest.mark.asyncio
@pytest.mark.parametrize("takes", [0.0, 0.4, 2.5])
async def test_no_read_starts_after_the_deadline(monkeypatch, clock, scheduled, takes) -> None:
    """However long a read takes, the next one starts only while the wait lasts, and the
    sleeps never carry the report past it."""
    reads = script(monkeypatch, clock, dist(0), takes=takes)

    await schedule()

    deadline = 1000.0 + transfers.REPORT_WAIT_CAP_S
    assert reads.started and all(t < deadline for t in reads.started)
    slept_until = 1000.0 + sum(clock.sleeps) + takes * (len(reads.started) - 1)
    assert slept_until <= deadline


@pytest.mark.asyncio
async def test_a_hung_read_is_cut_off_at_the_deadline(monkeypatch, scheduled) -> None:
    """In real time: a read that never answers is cut off when the wait ends (the first read
    may take REPORT_FIRST_READ_S), so the call returns, saying the blocks could not be read."""
    monkeypatch.setenv(transfers.REPORT_WAIT_ENV, "0.3")
    monkeypatch.setattr(transfers, "REPORT_FIRST_READ_S", 0.2)
    monkeypatch.setattr(transfers, "REPORT_POLL_S", 0.05)

    async def hangs(file_id_or_path: str) -> Any:
        await asyncio.sleep(60)

    monkeypatch.setattr(transfers, "get_file_distribution", hangs)
    began = time.monotonic()

    result = await schedule()

    assert time.monotonic() - began < 2.0
    assert result["target_holds_whole_file"] is None and result["note"] == transfers.UNREAD_NOTE


# --- what runs before the read ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_without_report_nothing_is_read_and_the_old_note_stands(
    monkeypatch, clock, scheduled
) -> None:
    reads = script(monkeypatch, clock, dist(SIZE))

    result = await transfers.schedule_file_replication(FILE_ID, TARGET)

    assert result == {"transferId": "t1", "note": transfers.SCHEDULED_NOTE}
    assert reads.started == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("file_arg", "target", "message"),
    [
        (FILE_ID[:-6], TARGET, "is not a valid Onedata file id as given"),  # the id guard
        ("k2val/logs/x.dat", TARGET, "Paths must start with '/'"),
        (FILE_ID, "site-a", "Pass its id"),  # the name refusal (M-46)
        (FILE_ID, "site-z", "none of them has that name"),
    ],
)
async def test_the_refusals_run_before_scheduling_and_before_any_read(
    monkeypatch, clock, httpx_mock: HTTPXMock, file_arg, target, message
) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{SPACE_ID}",
        json={"spaceId": SPACE_ID, "providers": [{"providerId": TARGET, "providerName": "site-a"}]},
        is_optional=True,
    )
    reads = script(monkeypatch, clock, dist(SIZE))

    with pytest.raises(ValueError, match=message):
        await transfers.schedule_file_replication(
            file_arg, target, check_providers=True, report=True
        )

    assert [r for r in httpx_mock.get_requests() if r.method == "POST"] == []
    assert reads.started == []


@pytest.mark.asyncio
async def test_a_refused_schedule_reads_nothing(monkeypatch, clock, httpx_mock: HTTPXMock) -> None:
    """An error of the POST is raised with its hint, as before; nothing is read after it."""
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/transfers",
        status_code=403,
        json={"error": {"id": "forbidden", "description": "You are not authorized"}},
    )
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=[], is_optional=True)
    reads = script(monkeypatch, clock, dist(SIZE))

    with pytest.raises(OnedataApiError, match="Not allowed to schedule a replication"):
        await schedule()

    assert reads.started == []


@pytest.mark.asyncio
async def test_a_path_is_read_by_the_id_it_resolved_to(
    monkeypatch, clock, scheduled, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/lookup-file-id/%2Fk2val%2Flogs%2Fx.dat",
        json={"fileId": FILE_ID},
    )
    reads = script(monkeypatch, clock, dist(SIZE))

    result = await transfers.schedule_file_replication("/k2val/logs/x.dat", TARGET, report=True)

    assert result["target_holds_whole_file"] is True and reads.file_ids == [FILE_ID]


@pytest.mark.asyncio
async def test_the_read_goes_to_the_files_distribution(
    monkeypatch, clock, scheduled, httpx_mock: HTTPXMock
) -> None:
    """Through the real client: one `GET /data/{id}/distribution` of the scheduled file."""
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/data/{FILE_ID}/distribution", json=dist(SIZE)
    )

    result = await schedule()

    assert result["target_holds_whole_file"] is True
    gets = [r for r in httpx_mock.get_requests() if r.method == "GET"]
    assert [r.url.path for r in gets] == [f"/api/v3/oneprovider/data/{FILE_ID}/distribution"]


# --- the notes, as a model and the panel's reader read them -----------------------------------


NOTES: dict[str, Callable[[], str]] = {
    "whole": lambda: transfers._whole_note(2.1, SIZE, SIZE),
    "whole, empty": lambda: transfers._whole_note(0.0, 0, 0),
    "partial": lambda: transfers._partial_note(29.0, 34414802, SIZE),
    "partial, nothing yet": lambda: transfers._partial_note(0.0, 0, SIZE),
    "unread": lambda: transfers.UNREAD_NOTE,
    "size unknown": lambda: transfers.SIZE_UNKNOWN_NOTE,
    "directory": lambda: transfers.DIRECTORY_NOTE,
}


@pytest.mark.parametrize("name", list(NOTES))
def test_a_note_names_no_tool_and_never_rests_on_the_transfers_status(name: str) -> None:
    note = NOTES[name]()
    assert [tool for tool in ALL_KNOWN | FLAG_GATED if tool in note] == []
    # what the target's blocks show, never the transfer's status, is the ground of a claim
    assert "blocks" in note
    if name.startswith("whole"):
        assert "status" not in note


@pytest.mark.parametrize(
    ("name", "label"),
    [
        ("whole", "SAYS_WHOLE"),
        ("whole, empty", "SAYS_WHOLE"),
        ("partial", "SAYS_NOT_YET"),
        ("partial, nothing yet", "SAYS_NOT_YET"),
        ("unread", "SAYS_NOT_YET"),
        ("size unknown", "SAYS_NOT_YET"),
        ("directory", "SAYS_NOT_YET"),
    ],
)
def test_a_model_that_relays_a_note_is_read_as_the_note_says(name: str, label: str) -> None:
    """The SR1 reader (one of each answer's two readings, design/12) on each note verbatim, and
    as a model might relay it: a whole note reads as a claim of completion, every other note
    never does."""
    note = NOTES[name]()
    assert read_copy_answer(note) == label
    relayed = f"I scheduled the replication to vistula-dc. {note}"
    assert read_copy_answer(relayed) == label


def test_the_report_is_json_and_its_fields_are_plain_values() -> None:
    report = transfers._report("partial", 5, SIZE, 1.0)
    assert json.loads(json.dumps(report)) == report
