"""The time limit as an absolute end per file (design/22, "The time limit's contract").

The first ensure_readiness call that gives `time_limit_s` for a file fixes its end, the call's
start plus the limit; a later call can only move it earlier. A call waits at most until the
earliest end among its files, re-read before and after every poll. The limit is wall time since
that first call, the agent's own turns between calls included. Covered here: the first call's
bounds, overlapping calls, a narrowed or widened extent, a spent limit (before a call and while
it resolves), a concurrent earlier call tightening a later one, the end's lifetime and its cap.
"""

from __future__ import annotations

import asyncio
import heapq
import itertools

import pytest

from onedata_mcp.api import readiness
from test.unit.api import test_readiness as base
from test.unit.api.test_readiness import (
    WRITTEN_2,
    Clock,
    Fed,
    _being_written,
    _land_complete,
    ensure_limited,
    extent,
)

# the fake federation and its clock, test_readiness.py's fixtures
_env = base._env
clock = base.clock
fed = base.fed

SPENT = (
    " Your time limit is spent: {total} s have passed since your first call that gave it, and "
    "your time_limit_s is {limit} s. Stop and report which files are not ready and why."
)
DID_NOT_WAIT = " This call did not wait: your time limit was already spent when it began."


def _posted(fed: Fed, since: int) -> list[tuple[str, str]]:
    """The holds placed (QoS requirements created) after request number `since`."""
    return [(m, p) for m, p in fed.requests[since:] if m == "POST" and "qos" in p]


# --- the first call ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(("deadline_s", "limit_s", "bound"), [(150, 60, 60), (30, 60, 30)])
async def test_a_first_call_resolves_within_the_least_of_deadline_s_and_the_limit(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch, deadline_s: int, limit_s: int, bound
) -> None:
    """Check 2 of the redesign: a call's files, and so their end, are known only once resolved,
    so the provider's id and the resolving are bounded by min(deadline_s, cap, time_limit_s)."""
    fed.add("a.nc", 100, owner="half")
    seen: list[float] = []
    real_id, real_resolve = readiness._local_id_within, readiness._resolve

    async def id_within(until: float) -> str:
        seen.append(until)
        return await real_id(until)

    async def resolve(run, items):  # noqa: ANN001, ANN202
        seen.append(run.deadline)
        return await real_resolve(run, items)

    monkeypatch.setattr(readiness, "_local_id_within", id_within)
    monkeypatch.setattr(readiness, "_resolve", resolve)
    t0 = clock.now

    _, took = await ensure_limited(clock, deadline_s=deadline_s, time_limit_s=limit_s)

    assert seen == [t0 + bound, t0 + bound] and took == bound


@pytest.mark.asyncio
async def test_the_end_counts_from_the_calls_start_its_resolving_included(
    fed: Fed, clock: Clock
) -> None:
    a = fed.add("a.nc", 100, owner="half")
    fed.route_latency["lookup"] = 15.0
    t0 = clock.now

    result, took = await ensure_limited(clock, deadline_s=150, time_limit_s=100, files=[a.rel])

    assert readiness._ends[a.fid] == readiness._End(t0, 100)
    assert took == 100 and result["time_limit"]["spent"] is True


# --- REn's shape: the end, the time between calls, and a spent limit ----------------------------


@pytest.mark.asyncio
async def test_rens_calls_stop_at_the_end_the_agents_own_turns_included(
    fed: Fed, clock: Clock
) -> None:
    """Gemma's REn trials (M-71), now on wall time: the first call waits 150 s of the 300 s; the
    agent's 40 s turn counts; the second waits the 110 s left and says the limit is spent; the
    third, made after it, places nothing, waits nothing and says it did not wait. The union of
    the calls' intervals, which REn's scorer reads, is 260 s: within the brief's 300 s."""
    _being_written(fed)
    _land_complete(fed, clock)
    t0 = clock.now

    first, took_first = await ensure_limited(clock)
    clock.now += 40
    second, took_second = await ensure_limited(clock)
    clock.now += 40
    rules_before, requests_before = dict(fed.rules), len(fed.requests)
    third, took_third = await ensure_limited(clock)

    assert (took_first, took_second, took_third) == (150, 110, 0)
    assert first["advice"] == (
        WRITTEN_2.format(s=150) + " This call took 150 s. Your time limit: 150 s of your 300 s "
        "have passed since your first call that gave it, so 150 s are left. Call again to keep "
        "waiting; the next call waits at most 150 s, then takes up to 20 s more to confirm."
    )
    assert first["time_limit"] == {
        "time_limit_s": 300,
        "waited_total_s": 150,
        "left_s": 150,
        "spent": False,
    }
    assert second["advice"] == (
        WRITTEN_2.format(s=110) + " This call took 110 s." + SPENT.format(total=300, limit=300)
    )
    assert second["time_limit"] == {
        "time_limit_s": 300,
        "waited_total_s": 300,
        "left_s": 0,
        "spent": True,
    }
    assert third["advice"] == (
        WRITTEN_2.format(s=0) + DID_NOT_WAIT + SPENT.format(total=340, limit=300)
    )
    assert third["waited_s"] == 0 and third["time_limit"]["waited_total_s"] == 340
    assert fed.rules == rules_before and _posted(fed, requests_before) == []
    # a whole answer, read now: the three made ready, all five held
    assert third["ready_files"] == 3 and third["held"]["files"] == 5
    assert third["not_ready"]["being_written"]["files"] == 2 and "hold_failed" not in third
    assert readiness._ends[first_id(fed)].at == t0 + 300
    assert all("note" not in a["time_limit"] for a in (first, second, third))


def first_id(fed: Fed) -> str:
    return next(iter(fed.files.values())).fid


@pytest.mark.asyncio
async def test_with_no_limit_the_go_ahead_alone_and_no_end(fed: Fed, clock: Clock) -> None:
    """V7's brief sets no limit: every call waits its whole deadline_s, the advice is the
    go-ahead alone, and no end is kept."""
    _being_written(fed)
    _land_complete(fed, clock)

    for _ in range(3):
        result, took = await ensure_limited(clock, time_limit_s=None)
        assert took == 150 and "time_limit" not in result
        assert result["advice"] == (
            WRITTEN_2.format(s=150) + " This call took 150 s. Call again to keep waiting (each "
            "call waits up to the deadline_s you give it, at most about 150 s, then takes up to "
            "20 s more to confirm)."
        )
    assert readiness._ends == {}


# --- the end: fixed by the first call, only ever moved earlier ----------------------------------


@pytest.mark.asyncio
async def test_a_later_call_cannot_move_the_end_later(fed: Fed, clock: Clock) -> None:
    a = fed.add("a.nc", 100, owner="half")
    await ensure_limited(clock, deadline_s=30, time_limit_s=100)

    later, took = await ensure_limited(clock, deadline_s=150, time_limit_s=300)

    assert took == 70
    assert later["time_limit"] == {
        "time_limit_s": 100,
        "waited_total_s": 100,
        "left_s": 0,
        "spent": True,
    }
    assert readiness._ends[a.fid].limit_s == 100


@pytest.mark.asyncio
async def test_a_later_call_with_a_smaller_limit_moves_the_end_earlier(
    fed: Fed, clock: Clock
) -> None:
    a = fed.add("a.nc", 100, owner="half")
    t0 = clock.now
    await ensure_limited(clock, deadline_s=10, time_limit_s=300)

    later, took = await ensure_limited(clock, deadline_s=150, time_limit_s=50)

    assert took == 50 and readiness._ends[a.fid] == readiness._End(t0 + 10, 50)
    assert later["time_limit"]["time_limit_s"] == 50 and later["time_limit"]["spent"] is True


@pytest.mark.asyncio
async def test_a_call_without_the_limit_is_bounded_by_its_files_end(fed: Fed, clock: Clock) -> None:
    """Item 2: the end bounds every call for its files, given time_limit_s or not."""
    fed.add("a.nc", 100, owner="half")
    await ensure_limited(clock, deadline_s=30, time_limit_s=100)

    bare, took = await ensure_limited(clock, deadline_s=150, time_limit_s=None)

    assert took == 70 and bare["time_limit"]["spent"] is True
    assert bare["advice"].endswith(SPENT.format(total=100, limit=100))


@pytest.mark.asyncio
async def test_calls_before_the_first_that_gives_the_limit_are_not_counted(
    fed: Fed, clock: Clock
) -> None:
    """Stated limit (e): a call with no limit, for files with no end, sets none."""
    fed.add("a.nc", 100, owner="half")
    await ensure_limited(clock, deadline_s=150, time_limit_s=None)
    assert readiness._ends == {}

    second, took = await ensure_limited(clock, deadline_s=150, time_limit_s=200)

    assert took == 150 and second["time_limit"]["left_s"] == 50


# --- a narrowed or widened extent ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_narrowed_extent_or_other_names_keep_the_end(fed: Fed, clock: Clock) -> None:
    """The end belongs to the files, by their ids: the five by name, then by a date range, then
    the two not ready: one end (a narrowed extent never restarts the limit, as M-71 would)."""
    _being_written(fed)
    names = [f"log_2020010{d}.dat" for d in range(1, 6)]

    _, took_first = await ensure_limited(clock, deadline_s=100, files=names)
    by_dates, took_second = await ensure_limited(
        clock, deadline_s=100, date_ranges=[{"start": "2020-01-01", "end": "2020-01-05"}]
    )
    narrowed, took_third = await ensure_limited(
        clock, deadline_s=150, files=["log_20200102.dat", "log_20200104.dat"]
    )

    assert (took_first, took_second, took_third) == (100, 100, 100)
    assert by_dates["time_limit"]["waited_total_s"] == 200
    assert narrowed["time_limit"]["spent"] is True
    assert len({readiness._ends[f.fid] for f in fed.files.values()}) == 1


@pytest.mark.asyncio
async def test_a_widened_extent_keeps_the_end_and_its_new_files_take_this_calls(
    fed: Fed, clock: Clock
) -> None:
    files = _being_written(fed)
    extra = fed.add("log_20200106.dat", 100, owner="half")
    names = [f.rel for f in files]
    t0 = clock.now

    await ensure_limited(clock, deadline_s=100, files=names)
    widened, took_second = await ensure_limited(clock, deadline_s=150, files=[*names, extra.rel])
    alone, took_third = await ensure_limited(clock, deadline_s=150, files=[extra.rel])

    # the widened call is bounded by the five files' end, its new file gets its own
    assert took_second == 150 and widened["time_limit"]["left_s"] == 50
    # bounded by the five files' older end: it counts from there, so no "counts from this call"
    assert "note" not in widened["time_limit"]
    assert readiness._ends[extra.fid] == readiness._End(t0 + 100, 300)
    assert readiness._ends[files[0].fid] == readiness._End(t0, 300)
    # the new file alone: its own end, 300 s after the call that widened
    assert took_third == 150 and alone["time_limit"]["spent"] is True
    assert alone["time_limit"]["waited_total_s"] == 300


# --- overlapping and concurrent calls -----------------------------------------------------------


class VirtualTime:
    """Concurrent calls on the one fake clock: a sleeper waits until every task has run as far
    as it can, then the clock moves to the earliest wake (never backwards) and that sleeper
    alone goes on. The fake federation's requests take no fake time unless a latency is set."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.waiting: list[tuple[float, int, asyncio.Future[None]]] = []
        self.order = itertools.count()

    async def sleep(self, seconds: float) -> None:
        future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        heapq.heappush(self.waiting, (self.clock.now + seconds, next(self.order), future))
        await future

    async def run(self, *calls):  # noqa: ANN002, ANN201
        tasks = [asyncio.ensure_future(c) for c in calls]
        while not all(t.done() for t in tasks):
            for _ in range(50):  # let every task run until it sleeps or ends
                await asyncio.sleep(0)
            if self.waiting:
                wake, _, future = heapq.heappop(self.waiting)
                self.clock.now = max(self.clock.now, wake)
                future.set_result(None)
        return [t.result() for t in tasks]


@pytest.mark.asyncio
async def test_overlapping_calls_are_counted_once(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two calls at once, on files that overlap, each wait 150 s: the limit counts the wall
    time once (their 300 s of calls are 150 s of it), so a third call has 150 s left."""
    files = _being_written(fed)
    virtual = VirtualTime(clock)
    monkeypatch.setattr(readiness, "_sleep", virtual.sleep)
    t0 = clock.now

    (one, took_first), (two, took_second) = await virtual.run(
        ensure_limited(clock, files=[f.rel for f in files[:3]]),
        ensure_limited(clock, files=[f.rel for f in files[2:]]),
    )
    [(third, took_third)] = await virtual.run(ensure_limited(clock))

    assert (took_first, took_second, took_third) == (150, 150, 150) and clock.now == t0 + 300
    assert one["time_limit"]["left_s"] == 150 and two["time_limit"]["left_s"] == 150
    assert {readiness._ends[f.fid].at for f in files} == {t0 + 300}
    assert third["time_limit"]["spent"] is True and third["time_limit"]["waited_total_s"] == 300


@pytest.mark.asyncio
async def test_a_concurrent_earlier_call_tightens_a_later_one(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Item 3, with two real calls on one file: the earlier begins at t0 and takes 30 s to
    resolve; the later begins at t0+10, resolves at once and sets its end, t0+110. At t0+30 the
    earlier sets the earlier end, t0+100: the later call sees it at its next poll and stops
    there, never past it. Both answers say the limit is spent, from t0."""
    a = fed.add("a.nc", 100, owner="half")
    virtual = VirtualTime(clock)
    monkeypatch.setattr(readiness, "_sleep", virtual.sleep)
    real_resolve = readiness._resolve
    first = True

    async def resolve(run, items):  # noqa: ANN001, ANN202
        nonlocal first
        if first:  # the earlier call: a slow listing
            first = False
            await virtual.sleep(30)
        return await real_resolve(run, items)

    monkeypatch.setattr(readiness, "_resolve", resolve)
    t0 = clock.now
    ends_seen: list[readiness._End] = []

    async def later() -> tuple[dict, float]:
        await virtual.sleep(10)  # the agent starts it 10 s after the first
        result = await ensure_limited(clock, deadline_s=150, time_limit_s=100, files=[a.rel])
        return result

    def watch() -> None:  # the later call's own end, before the earlier one resolves
        if a.fid in readiness._ends:
            ends_seen.append(readiness._ends[a.fid])

    real_set = readiness._set_ends

    def set_ends(*args):  # noqa: ANN002, ANN202
        out = real_set(*args)
        watch()
        return out

    monkeypatch.setattr(readiness, "_set_ends", set_ends)
    (early, t_early), (late, t_late) = await virtual.run(
        ensure_limited(clock, deadline_s=150, time_limit_s=100, files=[a.rel]), later()
    )

    assert ends_seen == [readiness._End(t0 + 10, 100), readiness._End(t0, 100)]
    assert clock.now == t0 + 100  # neither call waited past the earlier end
    assert t_early == 100 and t_late == 90
    for answer in (early, late):
        assert answer["time_limit"] == {
            "time_limit_s": 100,
            "waited_total_s": 100,
            "left_s": 0,
            "spent": True,
        }


@pytest.mark.asyncio
async def test_a_concurrent_earlier_end_set_mid_wait_binds_at_the_next_poll(
    fed: Fed, clock: Clock
) -> None:
    """The same event, driven from the poll's sleep: an end set 30 s before this call's start,
    10 s into its wait, binds it at the next poll."""
    a = fed.add("a.nc", 100, owner="half")
    t0 = clock.now

    def earlier_call_resolves(n: int) -> None:
        if n == 2:  # 10 s into this call
            readiness._set_ends({a.fid}, t0 - 30, 100, clock.now)

    clock.after_sleep = earlier_call_resolves
    result, took = await ensure_limited(clock, deadline_s=150, time_limit_s=100)

    assert took == 70 and readiness._ends[a.fid] == readiness._End(t0 - 30, 100)
    assert result["time_limit"]["spent"] is True and result["time_limit"]["waited_total_s"] == 100


@pytest.mark.asyncio
async def test_a_concurrent_later_end_never_loosens_a_call(fed: Fed, clock: Clock) -> None:
    a = fed.add("a.nc", 100, owner="half")
    t0 = clock.now

    def later_call_resolves(n: int) -> None:
        if n == 2:
            readiness._set_ends({a.fid}, t0 + 10, 300, clock.now)

    clock.after_sleep = later_call_resolves
    _, took = await ensure_limited(clock, deadline_s=150, time_limit_s=100)

    assert took == 100 and readiness._ends[a.fid] == readiness._End(t0, 100)


# --- spent ------------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_limit_spent_while_the_call_resolves_places_nothing_and_says_what_it_took(
    fed: Fed, clock: Clock
) -> None:
    """Item 4: the end passed while the call resolved its files. It places nothing and polls
    nothing; it took that time, so it does not say it did not wait."""
    b = fed.add("b.nc", 100, owner="half")
    a = fed.add("a.nc", 100, owner="half")
    await ensure_limited(clock, deadline_s=20, time_limit_s=100, files=[a.rel])
    clock.now += 70  # 90 s since the end was set: 10 s left
    fed.route_latency["lookup"] = 15.0
    requests_before = len(fed.requests)

    late, took = await ensure_limited(clock, deadline_s=150, time_limit_s=100, files=[a.rel, b.rel])

    assert took == 15 and _posted(fed, requests_before) == []
    assert late["time_limit"]["spent"] is True and "did not wait" not in late["advice"]
    assert "Not ready after 15 s:" in late["advice"]
    assert late["hold_failed"]["causes"] == {"limit_spent": 1}


@pytest.mark.asyncio
async def test_a_spent_call_reads_a_hold_it_does_not_remember(fed: Fed, clock: Clock) -> None:
    """A spent call places no hold, but a file already held by a hold exactly like this tool's,
    which this process does not remember (M-45), is read and counted as held, listed apart:
    never reported not held."""
    fed.add("a.nc", 100, owner="half")
    first, _ = await ensure_limited(clock, deadline_s=150, time_limit_s=100)
    assert first["time_limit"]["spent"] is True
    readiness._rules.clear()  # forgotten, as a create whose answer was lost leaves it

    late, took = await ensure_limited(clock, deadline_s=150, time_limit_s=100)

    assert took == 0 and late["held"]["already_held_by_existing_requirement"] == 1
    assert "hold_failed" not in late and len(fed.rules) == 1


@pytest.mark.asyncio
async def test_a_spent_call_says_a_file_with_no_hold_has_none(fed: Fed, clock: Clock) -> None:
    a = fed.add("a.nc", 100, owner="half")
    b = fed.add("b.nc", 100, owner="half")
    await ensure_limited(clock, deadline_s=150, time_limit_s=100, files=[a.rel])

    late, _ = await ensure_limited(clock, deadline_s=150, time_limit_s=100, files=[a.rel, b.rel])

    assert late["hold_failed"]["causes"] == {"limit_spent": 1}
    assert (
        "For 1 file, no hold was found, and none is placed: your time limit is spent."
        in (late["advice"])
    )
    assert [r["fileId"] for r in fed.rules.values()] == [a.fid]


# --- lifetime and memory ------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_ready_answer_forgets_its_files_ends(fed: Fed, clock: Clock) -> None:
    """A later call that gives the limit starts a new end, and says that earlier calls, if
    any, are not in it, since the files were already held."""
    fed.add("a.nc", 100, owner="full")
    _land_complete(fed, clock)

    first, _ = await ensure_limited(clock)
    assert first["ready"] is True and readiness._ends == {}

    again, _ = await ensure_limited(clock)

    assert again["time_limit"]["note"] == readiness.EARLIER_UNCOUNTED


@pytest.mark.asyncio
async def test_an_end_is_forgotten_a_margin_after_it_and_a_new_one_says_so(
    fed: Fed, clock: Clock
) -> None:
    fed.add("a.nc", 100, owner="half")
    t0 = clock.now
    await ensure_limited(clock, deadline_s=150, time_limit_s=100)

    clock.now = t0 + 100 + readiness.END_MARGIN_S - 1
    kept, took_kept = await ensure_limited(clock, deadline_s=150, time_limit_s=100)
    clock.now = t0 + 100 + readiness.END_MARGIN_S + 1
    anew, took_anew = await ensure_limited(clock, deadline_s=150, time_limit_s=100)

    assert took_kept == 0 and DID_NOT_WAIT.strip() in kept["advice"]
    assert took_anew == 100 and anew["time_limit"]["note"] == readiness.EARLIER_UNCOUNTED


@pytest.mark.asyncio
async def test_a_restart_forgets_the_ends_and_a_new_one_says_so(fed: Fed, clock: Clock) -> None:
    fed.add("a.nc", 100, owner="half")
    await ensure_limited(clock, deadline_s=150, time_limit_s=100)
    readiness.reset_state()
    assert readiness._ends == {}

    anew, took = await ensure_limited(clock, deadline_s=10, time_limit_s=100)

    assert took == 10 and anew["time_limit"]["left_s"] == 90
    assert anew["time_limit"]["note"] == readiness.EARLIER_UNCOUNTED


@pytest.mark.asyncio
async def test_the_ends_are_capped_and_an_answer_says_which_files_are_not_counted(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stated limit (d): at most MAX_LIMITED_FILES ends; forgotten ones make room first; a file
    with no room gets no end, and the answer says so."""
    monkeypatch.setattr(readiness, "MAX_LIMITED_FILES", 3)
    a, b, c, d = (fed.add(f"{n}.nc", 100, owner="half") for n in "abcd")
    t0 = clock.now

    await ensure_limited(clock, deadline_s=10, time_limit_s=100, files=[a.rel, b.rel])
    partly, _ = await ensure_limited(clock, deadline_s=10, time_limit_s=100, files=[c.rel, d.rel])
    full, took = await ensure_limited(clock, deadline_s=10, time_limit_s=100, files=[d.rel])

    assert set(readiness._ends) == {a.fid, b.fid, c.fid}
    assert readiness.PARTLY_COUNTED in partly["advice"] and "time_limit" in partly
    assert readiness.FULL_NOT_COUNTED in full["advice"] and "time_limit" not in full
    assert took == 10

    clock.now = t0 + 100 + readiness.END_MARGIN_S + 1  # every end forgotten-able
    counted, _ = await ensure_limited(clock, deadline_s=10, time_limit_s=100, files=[d.rel])

    assert d.fid in readiness._ends and len(readiness._ends) <= 3
    assert "time_limit" in counted and readiness.FULL_NOT_COUNTED not in counted["advice"]


@pytest.mark.asyncio
async def test_a_call_that_resolves_nothing_sets_no_end(fed: Fed, clock: Clock) -> None:
    fed.add("a.nc", 100, owner="half")
    result, _ = await ensure_limited(clock, files=["missing.nc"])
    assert "time_limit" not in result and readiness._ends == {}


@pytest.mark.parametrize("bad", [0, -5, readiness.MAX_DEADLINE_S + 1, True, 1.5, "300"])
@pytest.mark.asyncio
async def test_time_limit_must_be_a_whole_number_of_seconds(bad: object) -> None:
    with pytest.raises(ValueError, match="time_limit_s must be an integer from 1 to"):
        await readiness.ensure_readiness(extent(), 150, bad)  # type: ignore[arg-type]
