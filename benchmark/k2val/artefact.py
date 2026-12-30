"""The per-trial record of the validation panel.

Follows `benchmark/_trial_artefact.py` (one JSONL file per (config, scenario), one line per
trial, flat fields, tool calls nested) and extends its `TrialArtefact` with what this panel
records: the directory used, both oracle snapshots, the writer's schedule, the full timed call
list, the cost, the serving id, flags, and an empty `classification` for the manual
three-layer sort (harness bug / deployment artefact / model failure).

Outcomes: `PASS` and `FAIL` come from the oracle. `NO_RESULT` is a cap reached (rounds, the
20 minute wall, tokens, a refusal): no result, not a failure. `BUDGET_STOP` and
`BUDGET_REFUSED` come from the Anthropic spend cap. `RESET_FAIL`, `ADAPTER_ERROR` and
`ORACLE_ERROR` and `HARNESS_ERROR` are the harness or the deployment, not the model.
`NEEDS_REVIEW`: the deterministic reader and the judge read the answer differently (another label,
or a difference that changes the outcome; the same label and outcome decide, the difference kept in
`answer_reading`), or the judge failed; it is classified by hand, and no record is complete while
one remains.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmark._trial_artefact import TrialArtefact, to_json_dict
from benchmark.k2val.secrets import redact

OUTCOMES = (
    "PASS",
    "FAIL",
    "NO_RESULT",
    "BUDGET_STOP",
    "BUDGET_REFUSED",
    "RESET_FAIL",
    "ADAPTER_ERROR",
    "ORACLE_ERROR",
    "HARNESS_ERROR",
    "NEEDS_REVIEW",
)
# Outcomes that count as the model's answer being judged.
JUDGED = ("PASS", "FAIL")
# The two answer readers disagreed, or the judge failed: classified by hand before it counts.

# Outcomes of the harness or the deployment, never of the model: the trial did not really run
# (a federation that was down, a harness bug, an adapter that could not start). A resume runs
# such a trial again; every other outcome (`NO_RESULT`, a cap reached, included) is a result.
INFRASTRUCTURE_OUTCOMES = ("RESET_FAIL", "HARNESS_ERROR", "ORACLE_ERROR", "ADAPTER_ERROR")

# The flag of a trial during which a provider's container restarted or stopped (gate.py,
# design/10, "A degraded federation"): the deployment's (L2), never a score.
RESTARTED_FLAG = "federation_restarted"

# The flag of a NO_RESULT whose conversation no longer fit the served context (runner.py): a
# deployment limit (L2), counted apart from the model's failures (design/10, "The context
# limit"). Being a NO_RESULT, a resume does not run it again.
CONTEXT_FLAG = "context_overflow"

# The flag of a trial whose last round came back with no text and no tool call, so that it ended
# with no answer, though nothing cut it (not a cap, not the context, not an error): an empty
# reply. The record's outcome is unchanged (the answer is judged as it is, empty); the flag only
# makes such trials findable. Whether one is a serving fault (the tool parser dropping a call
# whose arguments hold an array, design/20, "The HPC four") or the model's own is decided by hand.
EMPTY_REPLY_FLAG = "empty_reply"

# (config name, scenario id, trial index): one planned trial of a run.
TrialKey = tuple[str, str, int]


def is_valid_outcome(outcome: object) -> bool:
    """A record with this outcome is a result: it stays when a run is resumed, and it wins over
    an earlier infrastructure failure of the same trial."""
    return outcome not in INFRASTRUCTURE_OUTCOMES


def trial_key(row: dict[str, Any]) -> TrialKey | None:
    """The planned trial a record belongs to; None for a record that does not say (an artefact
    from before `trial_ix`), which then counts for itself."""
    ix = row.get("trial_ix")
    name, scenario = row.get("llm_name"), row.get("scenario_id")
    if isinstance(ix, int) and not isinstance(ix, bool) and name and scenario:
        return (str(name), str(scenario), ix)
    return None


def latest_per_trial[T](items: Iterable[T], row_of: Callable[[T], dict[str, Any]]) -> list[T]:
    """The records that count, `items` being in the order they were written.

    A trial can have several records: a resume appends a new one to a run's files, and a
    trial that failed for the infrastructure's sake is run again. Per trial the LAST valid
    record wins (`is_valid_outcome`), else the last record: an earlier infrastructure failure
    of a trial that later ran validly is not counted, and a valid record is never replaced by
    a later failure. The order of `items` is kept."""
    listed = list(items)
    chosen: dict[TrialKey, int] = {}
    for i, item in enumerate(listed):
        key = trial_key(row_of(item))
        if key is None:
            continue
        j = chosen.get(key)
        if (
            j is None
            or is_valid_outcome(row_of(item).get("outcome"))
            or not is_valid_outcome(row_of(listed[j]).get("outcome"))
        ):
            chosen[key] = i
    keep = set(chosen.values())
    return [
        item
        for i, item in enumerate(listed)
        if (key := trial_key(row_of(item))) is None or i in keep
    ]


@dataclass(frozen=True)
class K2TrialArtefact(TrialArtefact):
    trial_id: str = ""
    scenario_title: str = ""
    tier: str = ""
    space: str = ""
    directory: str = ""
    brief: str = ""
    no_result_reason: str | None = None
    cost_usd: float = 0.0
    serving_fingerprint: str | None = None
    response_ids: tuple[str, ...] = ()
    flags: tuple[str, ...] = ()
    k2_violations: tuple[dict, ...] = ()
    snapshot_at_answer: dict | None = None
    snapshot_after_settle: dict | None = None
    # The start state, as the local provider reported it before the agent started:
    # {"files": {name: reading}, "tree": the trial directory's tree or None} (BuiltFixture.baseline)
    fixture_baseline: dict | None = None
    writer: dict | None = None
    calls: tuple[dict, ...] = ()
    fixture_error: str | None = None
    teardown_problems: tuple[str, ...] = ()
    # The tools the model was offered (checked against the scenario's set before dispatch).
    offered_tools: tuple[str, ...] = ()
    # sha256 of the offered listing as the records hash it (surfaces.py); None: not checked
    offered_surface_sha: str | None = None
    # Every check the trial was scored on (scoring.py): the answer, the oracle's end state, the
    # required call, the restraint checks, writes inside the trial directory.
    checks: tuple[dict, ...] = ()
    # What scoring needs beside the snapshots, baseline, writer and calls (scoring.py), so that
    # a trial can be scored again offline.
    oracle_context: dict | None = None
    # Both readings of the final answer (scoring.score_dual): the deterministic reader's, the
    # judge's verdict (label or names, evidence, model, effort, rubric hash, error), whether they
    # agree, the reading that decided, and for NEEDS_REVIEW the outcome each would give.
    answer_reading: dict | None = None
    # Filled in by hand after the run: harness bug / deployment artefact / model failure.
    classification: str = ""
    # The server under test when `[server]` named a checkout (server_under_test.server_record):
    # its commit, a dirty tree, whether it is the harness's own, the surface it served, the
    # preview flag; None: the harness's own code, in process (the default).
    server_under_test: dict | None = None
    # What the trial saw of the federation gate (gate.GateReport): its waits and their reasons,
    # the QoS counters read, the provider containers' start times; None: a record from before.
    federation_gate: dict | None = None
    # The storages' QoS labels in force (design/33, site_labels.py): each probed `key=value` ->
    # the sites whose storages it matched in the trial's space, read from the federation at the
    # start of the pass; all empty: no labels. None: a record from before them (no labels), or a
    # trial that never ran (its labels not read).
    site_labels: dict | None = None
    # Each expression of a successful add_file_qos_requirement -> the sites of the storages
    # Onedata matched it to (None: not read). None: a record from before, or no such reading.
    rule_matches: dict | None = None
    # Whether an assistant message with text and tool calls was sent back as two, the text first
    # (`ModelConf.split_text_and_calls`; the messages here are as the model gave them). None: a
    # record from before the option, which means it was not.
    split_text_and_calls: bool | None = None
    # The small-model gates (design/49) that were on in the trial's server; empty: none. None: a
    # server without gates, from before them, whose behaviour in their place was its commit's.
    small_model_gates: tuple[str, ...] | None = None
    # The level of delete protection that the trial's server had (protection.py, design/69): "off",
    # "trash" or "trash_only". None: a server without levels, whose behaviour was its commit's.
    delete_protection: str | None = None
    # Which tools the run offered (offer.py, design/52): "scenario", each scenario's own set, or
    # "all", the server's whole default list. None: a record from before, which means the
    # scenario's own set. `offered_tools` holds the list itself.
    offer: str | None = None
    # With "all": the offered tools that this scenario never offers with its own set
    # (`Scenario.excluded_tools`: one of them answers it without the tool it exercises), and the
    # tools of its own set that the default list does not have (a preview tool).
    excluded_tools_offered: tuple[str, ...] = ()
    own_tools_not_offered: tuple[str, ...] = ()
    # With "all", a PPAM scenario: the verdict by the answer and the federation's state alone
    # (ppam_state.py), beside `outcome`, which stays PPAM's rule.
    state_verdict: dict | None = None
    # A task with a declared end state (design/53): what the trial was judged by (the values drawn,
    # the start, the right ends, par), and the verdict (tasks/verdict.py): the answer, the goals
    # missed and the guards broken, each apart. None: another scenario.
    task: dict | None = None
    task_verdict: dict | None = None
    # The brief ended with the task's hint (`--hint`); None: a record from before.
    hint: bool | None = None
    # "fake": a scripted agent, no model (tasks/scripted.py); else None.
    llm_backend: str | None = None


def artefact_path(run_dir: Path, llm_name: str, scenario_id: str) -> Path:
    return run_dir / f"{llm_name}__{scenario_id}.jsonl"


def write_trial(artefact: K2TrialArtefact, run_dir: Path) -> Path:
    """Append the artefact as one JSONL line, passed through the secret masker."""
    run_dir.mkdir(parents=True, exist_ok=True)
    path = artefact_path(run_dir, artefact.llm_name, artefact.scenario_id)
    line = redact(json.dumps(to_json_dict(artefact), ensure_ascii=False, default=str))
    with path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    return path


def read_trials(run_dir: Path, *, all_records: bool = False) -> list[dict]:
    """The records of a run that count: per trial the last valid one, else the last
    (`latest_per_trial`). `all_records=True`: every line of every file, as written."""
    rows: list[dict] = []
    for path in sorted(run_dir.glob("*__*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows if all_records else latest_per_trial(rows, lambda r: r)


def valid_trial_keys(run_dir: Path) -> set[TrialKey]:
    """The trials of a run that already have a valid record (a resume does not run them)."""
    return {
        key
        for row in read_trials(run_dir, all_records=True)
        if is_valid_outcome(row.get("outcome")) and (key := trial_key(row)) is not None
    }
