"""How sure a share is, counted by task (stats.py, design/53)."""

from __future__ import annotations

import math

import pytest

from benchmark.k2val import stats
from benchmark.k2val.artefact import write_trial
from benchmark.k2val.stats import by_task, of_rows


def eight(passed: int) -> list[bool]:
    return [True] * passed + [False] * (8 - passed)


def test_the_example_of_the_lessons() -> None:
    """Gemma 4 E4B on the frozen server: D1 0, A5 2, P3 3, A4 7 of 8, all others 8. Counted by
    task the error of the mean is 7.3 points, by trial 2.9."""
    results = {"D1": eight(0), "A5": eight(2), "P3": eight(3), "A4": eight(7)}
    results |= {f"t{n}": eight(8) for n in range(14)}
    sure = by_task(results)
    assert (sure.passed, sure.trials, sure.tasks, sure.all_passed) == (124, 144, 18, 14)
    assert 100 * sure.error == pytest.approx(7.3, abs=0.05)
    by_trial = math.sqrt(sure.share * (1 - sure.share) / sure.trials)
    assert 100 * by_trial == pytest.approx(2.9, abs=0.05)
    assert sure.low < sure.share - 0.1 and sure.high <= 1.0
    assert sure == by_task(results)  # the same draw every time
    assert "14 of 18 tasks in all trials" in sure.shown()


def test_repeats_of_one_task_make_nothing_surer() -> None:
    few, many = ({n: [n % 2 == 0] * k for n in range(10)} for k in (1, 8))
    assert by_task(few).error == pytest.approx(by_task(many).error)


def test_no_trial_and_one_task() -> None:
    assert by_task({}).shown() == "no trial" == by_task({"a": []}).shown()
    one = by_task({"a": [True, False]})
    assert math.isnan(one.error) and one.error_shown() == ""
    assert (one.low, one.high, one.all_passed) == (0.5, 0.5, 0)


def test_an_infrastructure_failure_is_no_result_and_a_cap_is() -> None:
    rows = [
        {"scenario_id": "a", "outcome": o}
        for o in ("PASS", "RESET_FAIL", "HARNESS_ERROR", "NO_RESULT", "NEEDS_REVIEW")
    ]
    assert of_rows(rows) == {"a": [True, False, False]}
    unknown = of_rows(rows, lambda r: None if r["outcome"] == "NEEDS_REVIEW" else True)
    assert unknown == {"a": [True, True]}


def test_the_command_reads_stored_runs(tmp_path, capsys) -> None:
    from test.unit.k2val.test_report import art

    for ix, outcome in enumerate(("PASS", "FAIL")):
        write_trial(art("glm", "V1", ix, outcome), tmp_path)
    assert stats.main([str(tmp_path)]) == 0
    assert (
        "| R | glm | 50.0 % [50.0, 50.0], 0 of 1 tasks in all trials |" in capsys.readouterr().out
    )
    assert stats.main([]) == 2
