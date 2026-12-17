"""Once the time limit is spent, the answer promises nothing of a next call (the external review
of design/22, MAJOR on the advice's truth).

The hold sentences said what the next call does ("the next call tries again", "… holds the file
again", "… places it", "… looks for it before placing one", "… reads it again"), and the
unchecked sentence "The next call reads it again." Beside "Your time limit is spent … Stop and
report", each is false: a call made once the limit is spent places nothing. Then they say only
what happened, and an unchecked file that its readiness is not known.
"""

from __future__ import annotations

import pytest

from onedata_mcp.api import readiness
from test.unit.api import test_readiness as base
from test.unit.api.test_readiness import Clock, Fed, _error, extent

# the fake federation and its clock, test_readiness.py's fixtures
_env = base._env
clock = base.clock
fed = base.fed

CAUSES = {
    "rejected": 1,
    "no_answer": 1,
    "not_confirmed": 1,
    "gone": 1,
    "out_of_time": 1,
    "limit_spent": 1,
}
NEXT = ("next call", "Call again", "call again")


def _spent_advice(**kw) -> str:
    args = {
        "ready": False,
        "counts": {"being_written": 2},
        "unresolved": 0,
        "unchecked": 1,
        "waited_s": 150,
        "cap_s": 150.0,
        "hold_causes": CAUSES,
        "limit": readiness._Limit(300, 300.0, 2, True),
    }
    return readiness._advice(**{**args, **kw})


def test_spent_the_hold_and_unchecked_sentences_promise_no_next_call() -> None:
    advice = _spent_advice()
    for word in NEXT:
        assert word not in advice, (word, advice)
    assert (
        "1 file could not be checked: the provider's answers about it failed, ran out of time or "
        "did not say enough to judge it, so whether it is ready is not known."
    ) in advice
    assert "A hold could not be placed for 1 file: the provider rejected the request." in advice
    assert "For 1 file, the hold was removed before this answer." in advice
    assert "For 1 file, no hold was placed: the time ran out first." in advice
    assert advice.endswith("Stop and report which files are not ready and why.")


def test_with_time_left_the_next_call_is_still_said() -> None:
    """Not spent (or no limit): the next call does try again, so it is said, as before."""
    for limit in (readiness._Limit(300, 150.0, 1, False), None):
        advice = _spent_advice(limit=limit, hold_causes={"rejected": 1}, unchecked=1)
        assert "the next call tries again" in advice
        assert "The next call reads it again." in advice


@pytest.mark.asyncio
async def test_a_spent_call_whose_remembered_hold_is_gone_says_only_that(
    fed: Fed, clock: Clock
) -> None:
    fed.add("a.nc", 100, owner="half")
    first = await readiness.ensure_readiness(extent(), 150, 100)
    assert first["time_limit"]["spent"] is True
    fed.rules.clear()  # removed by someone since

    late = await readiness.ensure_readiness(extent(), 150, 100)

    assert late["hold_failed"]["causes"] == {"gone": 1}
    assert "For 1 file, the hold was removed before this answer." in late["advice"]
    assert "next call" not in late["advice"]


@pytest.mark.asyncio
async def test_a_spent_call_whose_hold_cannot_be_read_back_says_only_that(
    fed: Fed, clock: Clock
) -> None:
    fed.add("a.nc", 100, owner="half")
    await readiness.ensure_readiness(extent(), 150, 100)
    fed.qos_get_override = lambda qid: _error(500, "internalServerError")

    late = await readiness.ensure_readiness(extent(), 150, 100)

    assert late["hold_failed"]["causes"] == {"not_confirmed": 1}
    assert "next call" not in late["advice"]


@pytest.mark.asyncio
async def test_a_spent_call_reports_a_found_hold_the_provider_calls_impossible(
    fed: Fed, clock: Clock
) -> None:
    """A hold exactly like this tool's, not remembered, that the provider reports impossible:
    reported apart, never counted held, never placed beside."""
    a = fed.add("a.nc", 100, owner="half")
    await readiness.ensure_readiness(extent(), 150, 100)
    readiness._rules.clear()
    (qid,) = fed.rules
    fed.rules[qid]["status"] = "impossible"

    late = await readiness.ensure_readiness(extent(), 150, 100)

    assert late["hold_failed"]["causes"] == {"impossible": 1}
    assert late["hold_failed"]["impossible_existing_qos_requirement_ids"] == [qid]
    assert [r["fileId"] for r in fed.rules.values()] == [a.fid]


@pytest.mark.asyncio
async def test_a_spent_call_out_of_time_for_some_files_says_they_are_not_held(
    fed: Fed, clock: Clock
) -> None:
    """The spent pass reads within the grace: files it does not reach in time are reported not
    held (no hold found, none placed), never placed and never said to be held."""
    for i in range(30):
        fed.add(f"f{i:02d}.nc", 100, owner="half")
    await readiness.ensure_readiness(extent(), 150, 100)
    readiness._rules.clear()  # so each file needs its look-up of a hold already there
    fed.latency = 2.0
    before = len(fed.rules)

    late = await readiness.ensure_readiness(extent(), 150, 100)

    causes = late["hold_failed"]["causes"]
    assert causes.get("limit_spent", 0) >= 1
    assert len(fed.rules) == before  # nothing placed
    assert "next call" not in late["advice"]
