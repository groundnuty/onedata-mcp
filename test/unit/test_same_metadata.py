"""How many files a session has given the same JSON metadata (M-208, design/66).

Small models miscounted the files they had marked. The number comes from the server, which saw the
calls, and only where nothing can have been forgotten.
"""

from __future__ import annotations

import pytest

from onedata_mcp import same_metadata
from onedata_mcp.same_metadata import counted
from onedata_mcp.session_memory import KEPT_S, SessionMemory

MARK = {"grant": "G-51"}


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    now = [1000.0]
    monkeypatch.setattr(same_metadata, "_monotonic", lambda: now[0])
    return now


def _session(at: float = 1000.0) -> SessionMemory:
    memory = SessionMemory()
    memory.begin(at)
    return memory


def test_each_file_counts_once(clock: list[float]) -> None:
    memory = _session()
    assert [counted(memory, f, MARK) for f in ("a", "b", "c")] == [1, 2, 3]
    assert counted(memory, "b", MARK) == 3  # a second pass over the same files


def test_another_value_is_another_job(clock: list[float]) -> None:
    """Five files for one grant, then two for another: not seven."""
    memory = _session()
    for n in range(5):
        counted(memory, f"left{n}", MARK)
    assert [counted(memory, f"right{n}", {"grant": "G-60"}) for n in range(2)] == [1, 2]
    assert counted(memory, "left5", MARK) == 6


def test_a_value_of_each_file_s_own_is_said_of_one(clock: list[float]) -> None:
    memory = _session()
    assert [counted(memory, f, {"sum": f}) for f in "abc"] == [1, 1, 1]
    # every key given counts, not some of them
    assert [counted(memory, f, {**MARK, "sum": f}) for f in "abc"] == [1, 1, 1]
    assert counted(memory, "d", MARK) == 4  # and each of the three has this one too


@pytest.mark.parametrize(
    ("patch", "replace"),
    [({"grant": None}, False), ({"grant": "G-60"}, False), ({"stage": "raw"}, True)],
)
def test_a_file_that_lost_it_again_is_taken_off(
    clock: list[float], patch: dict[str, object], replace: bool
) -> None:
    memory = _session()
    for f in "abc":
        counted(memory, f, MARK)
    counted(memory, "a", patch, replace=replace)
    assert counted(memory, "d", MARK) == 3


def test_other_keys_and_the_order_of_a_value_s_keys_do_not_matter(clock: list[float]) -> None:
    memory = _session()
    counted(memory, "a", {"site": {"x": 1, "y": 2}})
    counted(memory, "a", MARK)
    assert counted(memory, "b", {"site": {"y": 2, "x": 1}}) == 2


def test_nothing_is_said_of_a_removal_or_without_a_memory(clock: list[float]) -> None:
    assert counted(None, "a", MARK) is None
    assert counted(_session(), "a", {"grant": None}) is None
    assert counted(_session(), "a", {}) is None


def test_no_number_where_something_may_have_been_forgotten(clock: list[float]) -> None:
    memory = _session()
    for f in "ab":
        counted(memory, f, MARK)
    clock[0] += KEPT_S  # still remembered, and each new file keeps the rest
    assert counted(memory, "c", MARK) == 3
    clock[0] += KEPT_S
    assert counted(memory, "d", MARK) == 4
    clock[0] += KEPT_S + 1  # forgotten: "1" or "2" would be wrong
    assert [counted(memory, f, MARK) for f in "ef"] == [None, None]


def test_no_number_in_a_session_that_began_long_before(clock: list[float]) -> None:
    """What it did in its first minutes can no longer be told."""
    memory = _session(at=clock[0] - KEPT_S - 1)
    assert [counted(memory, f, MARK) for f in "ab"] == [None, None]


def test_past_the_most_that_is_kept_nothing_is_counted(
    clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(same_metadata, "MOST_KEPT", 3)
    memory = _session()
    assert [counted(memory, f, MARK) for f in "abcde"] == [1, 2, 3, None, None]


@pytest.mark.parametrize(
    ("set_to", "after_an_hour"),
    [(None, None), ("off", None), ("1m", None), ("2h", 3), ("session", 3)],
)
def test_how_long_the_count_goes_on_is_the_memory_s_setting(
    clock: list[float],
    monkeypatch: pytest.MonkeyPatch,
    set_to: str | None,
    after_an_hour: int | None,
) -> None:
    """A wrong number would be worse than none: past the setting nothing is said, never a count
    from the middle."""
    if set_to:
        monkeypatch.setenv("ONEDATA_MCP_MEMORY", set_to)
    memory = _session()
    first = [counted(memory, f, MARK) for f in "ab"]
    assert first == ([None, None] if set_to == "off" else [1, 2])
    clock[0] += 3600
    assert counted(memory, "c", MARK) == after_an_hour


@pytest.mark.parametrize(
    ("set_to", "counts"), [(None, [1, 2]), ("on", [1, 2]), (" OFF ", [None, None])]
)
def test_the_count_can_be_turned_off(
    clock: list[float],
    monkeypatch: pytest.MonkeyPatch,
    set_to: str | None,
    counts: list[int | None],
) -> None:
    if set_to:
        monkeypatch.setenv(same_metadata.COUNT_ENV, set_to)
    memory = _session()
    assert [counted(memory, f, MARK) for f in "ab"] == counts


def test_a_value_that_is_neither_stops_the_server(monkeypatch: pytest.MonkeyPatch) -> None:
    from onedata_mcp import main

    monkeypatch.setenv(same_metadata.COUNT_ENV, "no")
    with pytest.raises(ValueError, match="ONEDATA_MCP_COUNT_MARKED must be on or off; it is 'no'"):
        main._create_onedata_mcp_server()


def test_more_things_of_a_kind_count_more_files(
    clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(same_metadata, "MOST_KEPT", 2)
    monkeypatch.setenv("ONEDATA_MCP_MEMORY_ITEMS", "3")
    memory = _session()
    assert [counted(memory, f, MARK) for f in "abcde"] == [1, 2, 3, None, None]
