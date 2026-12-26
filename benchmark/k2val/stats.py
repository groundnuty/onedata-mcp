"""How sure a share is, counted by task (design/53).

Trials of one task are not independent: 144 trials of 18 tasks are 18 facts about the tasks, each
seen 8 times. So the interval resamples TASKS, with all their trials, and the error of the mean is
the clustered one (Miller, "Adding Error Bars to Evals", arXiv 2411.00640, 2.2). Beside the share
stands the number of tasks passed in every trial, as four of the five benchmarks we read give it.
"""

from __future__ import annotations

import math
import random
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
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

    def error_shown(self) -> str:
        return "" if math.isnan(self.error) else f"{100 * self.error:.1f} points"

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
    # clustered, with the correction for few clusters; one task alone says nothing of others
    n = len(groups)
    spread = sum((sum(g) - len(g) * mean) ** 2 for g in groups)
    error = math.sqrt(spread * n / (n - 1)) / trials if n > 1 else math.nan
    counts = [(sum(g), len(g)) for g in groups]
    draw = random.Random(f"by task/{len(groups)}/{trials}/{passed}")
    shares = []
    for _ in range(resamples):
        chosen = draw.choices(counts, k=len(counts))
        shares.append(sum(p for p, _ in chosen) / sum(n for _, n in chosen))
    shares.sort()
    low, high = shares[int(0.025 * resamples)], shares[max(0, math.ceil(0.975 * resamples) - 1)]
    return ByTask(passed, trials, len(groups), sum(all(g) for g in groups), low, high, error)


def table(rows: Iterable[Mapping[str, Any]]) -> list[str]:
    """Per run and config, in Markdown: the share of its trials with a result that passed."""
    by_config: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for row in rows:
        by_config.setdefault((str(row.get("run_id")), str(row.get("llm_name"))), []).append(row)
    out = [
        "| run | config | share [95 % interval by task], passed in all trials | error by task |",
        "|---|---|---|---|",
    ]
    for (run, name), mine in sorted(by_config.items()):
        sure = by_task(of_rows(mine))
        if sure.trials:
            out.append(f"| {run} | {name} | {sure.shown()} | {sure.error_shown()} |")
    return out


def main(argv: list[str] | None = None) -> int:
    """`make k2val-intervals K2VAL_RUN_DIRS="<run> <run>"`: the table for stored runs."""
    from benchmark.k2val.artefact import read_trials

    dirs = list(sys.argv[1:] if argv is None else argv)
    if not dirs:
        print("usage: python -m benchmark.k2val.stats <run directory> ...", file=sys.stderr)
        return 2
    print("\n".join(table(r for d in dirs for r in read_trials(Path(d)))))
    return 0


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


if __name__ == "__main__":
    sys.exit(main())
