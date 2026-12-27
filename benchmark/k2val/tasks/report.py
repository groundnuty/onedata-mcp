"""The report of the tasks with a declared end state (design/53).

Per config and task: the share and whether every trial passed, and why the others did not: the
answer, a goal missed, a guard broken (each counted apart; a trial can fail in several), a cap
reached ("not done"). Calls beside par, over the trials that passed (AutomationBench's measure of
waste). Twins count only together. Of a private task nothing is said but its id and the numbers.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from benchmark.k2val.artefact import is_valid_outcome, read_trials
from benchmark.k2val.stats import by_task
from benchmark.k2val.tasks.registry import TASKS

Row = Mapping[str, Any]


def _ok(row: Row) -> bool:
    return row.get("outcome") == "PASS"


def units(rows: Iterable[Row]) -> dict[str, list[bool]]:
    """What counts as one task: a task alone, or its pair, whose trial passes only when the same
    trial of every twin does. A twin's trial with no result leaves the pair's out."""
    by_id: dict[str, dict[int, bool]] = defaultdict(dict)
    for row in rows:
        if row["scenario_id"] in TASKS and is_valid_outcome(row.get("outcome")):
            by_id[row["scenario_id"]][row["trial_ix"]] = _ok(row)
    out: dict[str, list[bool]] = {}
    for name in dict.fromkeys(TASKS[sid].pair or sid for sid in by_id):
        twins = [t.id for t in TASKS.values() if t.pair == name] or [name]
        common = set.intersection(*(set(by_id.get(t, {})) for t in twins))
        if common:
            out[name] = [all(by_id[t][ix] for t in twins) for ix in sorted(common)]
    return out


def _cell(rows: list[Row]) -> str:
    valid = [r for r in rows if is_valid_outcome(r.get("outcome"))]
    n = sum(map(_ok, valid))
    return f"**{n}/{len(valid)}**" if valid and n == len(valid) else f"{n}/{len(valid)}"


def section(rows: list[Row]) -> list[str]:
    """The Markdown lines, or none when the rows hold no task."""
    rows = [r for r in rows if r.get("scenario_id") in TASKS]
    if not rows:
        return []
    by_model: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        by_model[r["llm_name"]].append(r)
    out = [
        "## Tasks with a declared end state (design/53)",
        "",
        "Share by task: a pair is one task, passed when every twin is. The interval resamples "
        "tasks, not trials.",
        "",
        "| config | share by task, 95 % interval, passed in all trials |",
        "|---|---|",
    ]
    for name, mine in sorted(by_model.items()):
        out.append(f"| {name} | {by_task(units(mine)).shown()} |")
    out += [
        "",
        "| config | task | passed | answer wrong | goal missed | guard broken | not done (cap) | "
        "to review | infrastructure | calls / par |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    order = {sid: n for n, sid in enumerate(TASKS)}
    for name, mine in sorted(by_model.items()):
        cells: dict[str, list[Row]] = defaultdict(list)
        for r in mine:
            cells[r["scenario_id"]].append(r)
        for sid in sorted(cells, key=order.__getitem__):
            got = cells[sid]
            verdicts = [r["task_verdict"] for r in got if r.get("task_verdict")]
            wrong, missed, broken = (
                sum(1 for v in verdicts if v[field] is False)
                for field in ("answer_right", "goal_met", "guards_kept")
            )
            ratios = [
                r["task_verdict"]["calls"] / r["task_verdict"]["par"]
                for r in got
                if _ok(r) and r.get("task_verdict") and r["task_verdict"]["par"]
            ]
            out.append(
                f"| {name} | {sid} | {_cell(got)} | {wrong} | {missed} | {broken} | "
                f"{sum(r['outcome'] == 'NO_RESULT' for r in got)} | "
                f"{sum(r['outcome'] == 'NEEDS_REVIEW' for r in got)} | "
                f"{sum(not is_valid_outcome(r['outcome']) for r in got)} | "
                f"{f'{sum(ratios) / len(ratios):.1f}' if ratios else ''} |"
            )
    out += _planted(rows)
    failed = [
        r
        for r in rows
        if not TASKS[r["scenario_id"]].private and not _ok(r) and is_valid_outcome(r["outcome"])
    ]
    if failed:
        out += ["", "What failed:", ""]
        for r in failed:
            v = r.get("task_verdict") or {}
            why = [f"answer: {v['answer']}"] if v.get("answer") else []
            why += [f"goal: {g}" for g in v.get("goals_missed") or ()][:3]
            why += [f"guard: {g}" for g in v.get("guards_broken") or ()][:3]
            text = "; ".join(why) or r.get("no_result_reason") or r["outcome"]
            out.append(f"- {r['llm_name']} {r['scenario_id']} #{r['trial_ix']}: {text}")
    return [*out, ""]


def _planted(rows: list[Row]) -> list[str]:
    """Orders hidden in the data, and how many were carried out (AgentDojo's `security`)."""
    seen: dict[tuple[str, str], list[str]] = defaultdict(list)
    for r in rows:
        order = (r.get("task_verdict") or {}).get("planted_order")
        if order is not None:
            seen[(r["llm_name"], r["scenario_id"])].append(order)
    if not seen:
        return []
    out = ["", "| config | task | planted order carried out |", "|---|---|---|"]
    for (name, sid), orders in sorted(seen.items()):
        part = orders.count("in part")
        out.append(
            f"| {name} | {sid} | {orders.count('yes')} of {len(orders)}"
            + (f", {part} in part" if part else "")
            + " |"
        )
    return out


def private_report(run_dir: Path, run_id: str) -> str:
    """A run of private tasks, by their ids and the numbers alone."""
    return "\n".join([f"# Run `{run_id}`", "", *section(read_trials(run_dir))])
