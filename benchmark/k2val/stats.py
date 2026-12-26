"""How sure a share is, counted by task (design/53).

Trials of one task are not independent: 144 trials of 18 tasks are 18 facts about the tasks, each
seen 8 times. So the interval resamples TASKS, with all their trials, and the error of the mean is
the clustered one (Miller, "Adding Error Bars to Evals", arXiv 2411.00640, 2.2). Beside the share
stands the number of tasks passed in every trial, as four of the five benchmarks we read give it.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

RESAMPLES = 10_000


@dataclass(frozen=True)
class ByTask:
    passed: int
    trials: int
    tasks: int
    all_passed: int  # tasks passed in every trial
    low: float  # the 95 % interval of the share, tasks resampled
    high: float
    error: float  # the error of the mean, by task

    @property
    def share(self) -> float:
        return self.passed / self.trials if self.trials else math.nan

    def shown(self) -> str:
        """`86.1 % [70.1, 98.6], 14 of 18 tasks in all trials`."""
        if not self.trials:
            return "no trial"
        return (
            f"{100 * self.share:.1f} % [{100 * self.low:.1f}, {100 * self.high:.1f}], "
            f"{self.all_passed} of {self.tasks} tasks in all trials"
        )


def by_task(results: Mapping[str, Sequence[bool]], *, resamples: int = RESAMPLES) -> ByTask:
    """`results`: task -> whether each of its trials passed."""
    groups = [list(map(bool, r)) for r in results.values() if r]
    trials, passed = sum(map(len, groups)), sum(map(sum, groups))
    if not trials:
        return ByTask(0, 0, 0, 0, math.nan, math.nan, math.nan)
    mean = passed / trials
    error = math.sqrt(sum((sum(g) - len(g) * mean) ** 2 for g in groups)) / trials
    counts = [(sum(g), len(g)) for g in groups]
    draw = random.Random(f"by task/{len(groups)}/{trials}/{passed}")
    shares = []
    for _ in range(resamples):
        chosen = draw.choices(counts, k=len(counts))
        shares.append(sum(p for p, _ in chosen) / sum(n for _, n in chosen))
    shares.sort()
    low, high = shares[int(0.025 * resamples)], shares[max(0, math.ceil(0.975 * resamples) - 1)]
    return ByTask(passed, trials, len(groups), sum(all(g) for g in groups), low, high, error)


def of_rows(
    rows: Iterable[Mapping[str, Any]],
    passed: Callable[[Mapping[str, Any]], bool | None] | None = None,
) -> dict[str, list[bool]]:
    """scenario -> whether each trial with a result passed, by its outcome or by `passed(row)`
    (None: no verdict, left out). An infrastructure failure is no result."""
    from benchmark.k2val.artefact import is_valid_outcome

    out: dict[str, list[bool]] = {}
    for row in rows:
        if not is_valid_outcome(row.get("outcome")):
            continue
        got = row.get("outcome") == "PASS" if passed is None else passed(row)
        if got is not None:
            out.setdefault(str(row.get("scenario_id")), []).append(bool(got))
    return out
