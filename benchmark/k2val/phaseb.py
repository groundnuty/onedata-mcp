"""Phase B's helpers (design/23, "Phase B"): the check of a run's record, and the report that puts
each config's phase-A runs beside its runs of every round.

    python -m benchmark.k2val.phaseb check --run-dir <run> [--commit <sha>] [--tree <sha>] \
        [--base <sha>]
    python -m benchmark.k2val.phaseb report --root <artefact root> [--config <name> ...] \
        [--round <n> ...] [--tree <n>=<sha> ...] [--classified <file.json> ...] [--out <file.md>]
    make k2val-phaseb-check RID=<run id> [PHASEB_COMMIT=<sha>] [PHASEB_TREE=<sha>] \
        [PHASEB_BASE=<sha>]
    make k2val-phaseb-report [PHASEB_CONFIGS=glm,gemma] [PHASEB_ROUNDS=1,2] \
        [PHASEB_TREES="2=<sha>"] [PPAM_CLASSIFIED="a.json b.json"]

**check.** A round runs on an improved server: the harness's own `onedata_mcp/`, in process, so
`server_under_test` is null and the server is the harness's. The record says which: `harness`
(commit, dirty) and `in_process_server` (commit, the tree object of `onedata_mcp/`, dirty), per
pass (`passes`, a resume may come from another commit). `check` reads them and fails when a pass
was dirty, named a server checkout, recorded no in-process server or another `onedata_mcp/` tree
than `--tree`, or (with `--commit`) when the last pass was not at the commit. A pass that never
finished (killed: `finished_at` null) is checked like any other, and named. A pass may be at
another commit than the round's (`--base`, the queue's pinned commit; default the first pass's)
only as a harness-only change from it, as a harness fix between a run and its resume makes one:
the pass records it (`harness_change`, written by `run --harness-base`) and git confirms it (the
commit descends from the round's, and `onedata_mcp/` and the dependencies are unchanged,
`run.SERVER_PATHS`). Anything else at another commit fails. The queue calls it before a resume
(the tree and the base) and after every run (the commit too).

**report.** One section per config, with one arm per server, each read by the same code
(`ppam_report.layers`: the current readers and the stored judge verdicts, so one harness reads all
of them):

- `snapshot`: PPAM's server (`ppam-snapshot-<config>`, `server_under_test.commit` = `08e201b`);
- `master`: the server at `c5a47c4` (`ppam-master-<config>`), phase A's second point;
- `b1`, `b2`, ...: round N's (`ppam-b<N>-<config>`, in process, `server_under_test` null).

The arm of a record is its own, never its directory's: a record that names a server checkout is
the snapshot's, the master's or another's by `server_under_test.commit`; an in-process record
(none) is the round whose server it ran on. Its trial row does not say which, so it is read from
the run's `run.json`: the `onedata_mcp/` tree of the pass that wrote the record (the last pass that
had started when the trial did), matched to the tree each round's plan names
(`phaseb_rounds/round-<N>.toml`, `phaseb_plan`; `--tree N=<sha>` overrides it, as the queue's
`PHASEB_SERVER_TREE` does). A record with no `run.json`, no recorded tree, or a tree no round names
is in no round's arm. The run directories are looked for by name (`ppam-<arm>-<config>`, and for
the three HPC configs phase A ran together `ppam-<arm>-newmodels`, read for the config's records
only), but a record whose arm differs from its directory's name is left out of the tables and
listed, never counted under the wrong server. Per config: PPAM's layers and the corrected layer as
totals and per scenario, each round's difference against each phase-A arm and, from round 2, against
the round before, and PPAM's P4 as measured, under PPAM's oracle (deterministic) and corrected. The
totals also give the "Work done" score (`ppam_report`, design/36). A
missing arm (a round not run yet, a config phase A never ran) shows as "-".

The classification files are `ppam_report`'s (trial id -> layer, outcome, why); give each phase's
own file, they are merged.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from benchmark.k2val import phaseb_plan
from benchmark.k2val.artefact import is_valid_outcome, read_trials
from benchmark.k2val.ppam_report import WORK_DONE_NOTE, layers
from benchmark.k2val.ppam_scenarios import PP_IDS, PP_SCENARIOS
from benchmark.k2val.run import HARNESS_ROOT, harness_change
from benchmark.k2val.site_labels import describe

SNAPSHOT_COMMIT = "08e201b391560efec5062a612b7a7a4deabba4d6"  # PPAM's server, ppam2026/14-tools
MASTER_COMMIT = "c5a47c489744da53e4f9bb3c9e3634c12d8bb10f"  # master at #72, phase A's second point
# phase A's two arms; a round's arm is `b<N>`, told by the server its records ran on
BASE_ARMS = ("snapshot", "master")
BASE_TITLES = {"snapshot": "snapshot (PPAM's server)", "master": "master (c5a47c4)"}
# run directories by name, most specific first; the HPC configs of phase A share the last
BASE_DIRS = {
    "snapshot": ("ppam-snapshot-{c}", "ppam-snapshot-newmodels"),
    "master": ("ppam-master-{c}", "ppam-master-newmodels"),
}
P4 = "PP-P4"
_ROUND_DIR = re.compile(r"^ppam-b(\d+)-(.+)$")

# ---------------------------------------------------------------------------------------------
# check: a run's record says "in process, at the round's commit"
# ---------------------------------------------------------------------------------------------


def _same_commit(a: Any, b: str) -> bool:
    return isinstance(a, str) and bool(a) and bool(b) and (a.startswith(b) or b.startswith(a))


def _harness_change_problem(
    label: str, p: dict, base: str, repo: Path
) -> tuple[str | None, str | None]:
    """(the pass's commit when it differs from the round's `base`, why it is not a harness-only
    change from it or None). It must say so itself (`harness_change`, from `base` to its own
    commit) and git must agree (`run.harness_change`): a recorded claim alone is not enough."""
    at = (p.get("harness") or {}).get("commit")
    if not at or _same_commit(at, base):
        return None, None
    recorded = p.get("harness_change") or {}
    if not (
        recorded.get("harness_only") is True
        and _same_commit(recorded.get("from"), base)
        and _same_commit(recorded.get("to"), at)
    ):
        return at, (
            f"{label}: harness commit {at[:12]}, not the round's {base[:12]}, and the pass records "
            "no harness-only change from it"
        )
    found = harness_change(base, at, repo)
    if found is None:
        return at, f"{label}: git cannot tell how {at[:12]} differs from {base[:12]}"
    if not found["descends"]:
        return at, f"{label}: harness commit {at[:12]} does not descend from {base[:12]}"
    if found["server_paths_changed"]:
        return at, (
            f"{label}: harness commit {at[:12]} changes the server against {base[:12]}: "
            + ", ".join(found["server_paths_changed"])
        )
    return at, None


def check_record(
    run_dir: Path,
    commit: str | None = None,
    tree: str | None = None,
    base: str | None = None,
    repo: Path = HARNESS_ROOT,
) -> tuple[bool, list[str]]:
    """(ok, lines): every pass of the run's `run.json` is in process, clean, and (with `tree`) on
    that `onedata_mcp/` tree; with `commit`, the last pass is at it too. The commit is asked of
    the pass just run, not of the earlier ones: a harness fix may land between a run's start and
    its resume. A pass at another commit than `base` (the round's; default the first pass's) is
    accepted only as a harness-only change from it, recorded in the pass and confirmed by git in
    `repo` (`_harness_change_problem`)."""
    try:
        meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        name = type(e).__name__
        return False, [f"RECORD PROBLEM: no readable run.json in {run_dir.name} ({name})"]
    passes = meta.get("passes") or [meta]
    problems: list[str] = []
    base = base or (passes[0].get("harness") or {}).get("commit") or ""
    changed: list[str] = []
    for ix, p in enumerate(passes, start=1):
        label = f"pass {ix} of {len(passes)}"
        harness = p.get("harness") or {}
        in_proc = p.get("in_process_server") or {}
        last = ix == len(passes)
        at, problem = _harness_change_problem(label, p, base, repo)
        if problem:
            problems.append(problem)
        elif at and at[:12] not in changed:
            changed.append(at[:12])
        if p.get("server_under_test") is not None:
            problems.append(f"{label}: ran against a server checkout, not in process")
        if harness.get("dirty") is not False:
            problems.append(f"{label}: the harness had changes (dirty={harness.get('dirty')})")
        if not in_proc:
            problems.append(f"{label}: no in_process_server record")
            continue
        if in_proc.get("dirty") is not False:
            problems.append(f"{label}: onedata_mcp/ had changes (dirty={in_proc.get('dirty')})")
        if tree and not _same_commit(in_proc.get("onedata_mcp_tree"), tree):
            problems.append(
                f"{label}: onedata_mcp/ tree {str(in_proc.get('onedata_mcp_tree'))[:12]}, "
                f"not the round's {tree[:12]}"
            )
        if commit and last:
            if not _same_commit(harness.get("commit"), commit):
                problems.append(
                    f"{label}: harness commit {str(harness.get('commit'))[:12]}, not {commit[:12]}"
                )
            if not _same_commit(in_proc.get("commit"), commit):
                problems.append(
                    f"{label}: in-process server commit {str(in_proc.get('commit'))[:12]}, "
                    f"not {commit[:12]}"
                )
    if problems:
        return False, [f"RECORD PROBLEM: {p}" for p in problems]
    served = str((passes[-1].get("in_process_server") or {}).get("onedata_mcp_tree"))[:12]
    note = (
        f"; harness-only change(s) from the round's {base[:12]}: {', '.join(changed)}"
        if changed
        else ""
    )
    for ix, p in enumerate(passes, start=1):
        # null, not absent: run.json was written at the pass's start and never completed (a
        # record from before has no such pass)
        if "finished_at" in p and p["finished_at"] is None:
            note += f"; pass {ix} of {len(passes)} never finished"
    return True, [
        f"record ok: {len(passes)} pass(es), in process, onedata_mcp/ tree {served}"
        + (f", the last at {commit[:12]}" if commit else "")
        + note
    ]


# ---------------------------------------------------------------------------------------------
# report: the arms (snapshot, master, b1, b2, ...) per config
# ---------------------------------------------------------------------------------------------


def round_arm(number: int) -> str:
    return f"b{number}"


def arm_names(rounds: Iterable[int]) -> tuple[str, ...]:
    """The arms of a report, in order: phase A's two, then one per round."""
    return (*BASE_ARMS, *(round_arm(n) for n in sorted(rounds)))


def _round_number(arm: str) -> int | None:
    return int(arm[1:]) if re.fullmatch(r"b\d+", arm) else None


def arm_title(arm: str) -> str:
    if arm in BASE_TITLES:
        return BASE_TITLES[arm]
    n = _round_number(arm)
    try:
        return phaseb_plan.load(n or 0).arm_title
    except phaseb_plan.PlanError:
        return f"{arm} (round {n}'s server)"


def arm_dirs(arm: str) -> tuple[str, ...]:
    """The run directories an arm's records are looked for in, by name; `{c}` is the config."""
    if arm in BASE_DIRS:
        return BASE_DIRS[arm]
    return (f"ppam-{arm}-{{c}}",)


def plan_trees() -> dict[int, str]:
    """Round -> the `onedata_mcp/` tree its plan names, for the rounds whose plan names one."""
    return phaseb_plan.server_trees()


def arm_of_record(
    row: dict[str, Any], passes: Iterable[dict] = (), tree_arms: Mapping[str, str] | None = None
) -> str:
    """The arm a record belongs to, by the server it ran on. A record that names a server
    checkout (`server_under_test.commit`) is PPAM's snapshot, master at c5a47c4, or another. One
    that names none ran in process, the harness's own `onedata_mcp/`: its trial row does not say
    which, so it is the tree of the pass of the run (`passes`, from `run.json`) that wrote it,
    looked up in `tree_arms` (tree -> arm). A tree no arm names, or none recorded, is `in-process:
    <tree>` or `in-process:unknown`, in no round's arm."""
    sut = row.get("server_under_test")
    if sut:
        commit = sut.get("commit") or ""
        if commit == SNAPSHOT_COMMIT:
            return "snapshot"
        if commit == MASTER_COMMIT:
            return "master"
        return f"other:{commit[:10]}"
    tree = _pass_tree(row, list(passes))
    if tree is None:
        return "in-process:unknown"
    for known, arm in (tree_arms or {}).items():
        if _same_commit(known, tree):
            return arm
    return f"in-process:{tree[:10]}"


def _pass_tree(row: dict[str, Any], passes: list[dict]) -> str | None:
    """The `onedata_mcp/` tree of the pass that wrote a record: the last pass that had started
    when the trial did (a resume writes its records after its own start). With no times to tell
    by, the tree all the passes agree on; None when there is no pass, a pass records no tree, or
    they differ and the record cannot be placed."""
    trees = [
        (p.get("started_at"), (p.get("in_process_server") or {}).get("onedata_mcp_tree") or None)
        for p in passes
    ]
    at = row.get("started_at")
    if isinstance(at, int | float):
        begun = [(s, t) for s, t in trees if isinstance(s, int | float) and s <= at]
        if begun:
            return max(begun, key=lambda st: st[0])[1]
    distinct = {t for _, t in trees}
    return next(iter(distinct)) if len(distinct) == 1 and None not in distinct else None


@dataclass
class Arm:
    name: str
    run_ids: list[str] = field(default_factory=list)  # the directories its records came from
    items: list[tuple[dict, dict]] = field(default_factory=list)  # (record, its layers)
    server: str = ""
    flags: list[str] = field(default_factory=list)

    @property
    def present(self) -> bool:
        return bool(self.items)

    def count(self, key: str, scenario: str | None = None) -> int:
        return sum(
            1
            for r, layer in self.items
            if layer[key] and (scenario is None or r.get("scenario_id") == scenario)
        )

    def total(self, scenario: str | None = None) -> int:
        return sum(1 for r, _ in self.items if scenario is None or r.get("scenario_id") == scenario)


def label_setups(arm: Arm) -> dict[str, int]:
    """Each setup of storage labels the arm's trials ran under -> how many did (design/33). A
    record without labels, from before them or not, ran under "none"; an infrastructure failure
    ran under no setup."""
    out: dict[str, int] = {}
    for r, _ in arm.items:
        if is_valid_outcome(r.get("outcome")):
            setup = describe(r.get("site_labels"))
            out[setup] = out.get(setup, 0) + 1
    return out


def _said_setups(setups: Mapping[str, int]) -> str:
    return " / ".join(f"{s} ({n} record{'' if n == 1 else 's'})" for s, n in sorted(setups.items()))


def flag_mixed_labels(arms: Iterable[Arm]) -> None:
    """Flag each arm whose records ran under more than one setup of storage labels."""
    for arm in arms:
        setups = label_setups(arm)
        if len(setups) > 1:
            arm.flags.append(f"MIXED LABELS: {_said_setups(setups)}")


def labels_section(arms: list[tuple[str, Arm]]) -> list[str]:
    """Each arm's storage labels (title, arm), once any record of these arms holds them; nothing
    for records from before them, so that their report reads as it did."""
    if not any(r.get("site_labels") is not None for _, arm in arms for r, _ in arm.items):
        return []
    setups = {title: label_setups(arm) for title, arm in arms if arm.present}
    out = ["", "### Storage labels (design/33)", ""]
    out += [f"- {title}: {_said_setups(found) or '-'}" for title, found in setups.items()]
    if len({setup for found in setups.values() for setup in found}) > 1:
        out += [
            "",
            "Records with different labels are different setups for PP-A5 and PP-P3: their "
            "figures there are not to be compared as if equal.",
        ]
    return out


def _run_meta(run_dir: Path) -> dict:
    try:
        meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return meta if isinstance(meta, dict) else {}


def _passes_of(meta: dict) -> list[dict]:
    return meta.get("passes") or ([meta] if meta else [])


def _round_label(run_dirs: list[Path]) -> tuple[str, list[str]]:
    """A round's server label, from the runs' own records (the harness commit of each pass), and
    what is wrong with it: mixed passes, not in process, changes in the tree."""
    flags: list[str] = []
    commits: list[str] = []
    trees: list[str] = []
    harness_only: set[str] = set()  # commits recorded as a harness-only change from the first
    for d in run_dirs:
        for p in _passes_of(_run_meta(d)):
            commit = (p.get("harness") or {}).get("commit")
            if commit and commit not in commits:
                commits.append(commit)
            change = p.get("harness_change") or {}
            if commit and change.get("harness_only") is True and change.get("to") == commit:
                harness_only.add(commit)
            tree = (p.get("in_process_server") or {}).get("onedata_mcp_tree")
            if tree and tree not in trees:
                trees.append(tree)
            if p.get("server_under_test") is not None:
                flags.append(f"{d.name}: a pass ran against a server checkout, not in process")
            if (p.get("harness") or {}).get("dirty"):
                flags.append(f"{d.name}: a pass ran with a dirty harness")
    if len(commits) > 1 and len(trees) == 1 and set(commits[1:]) <= harness_only:
        flags.append(
            "harness-only change between passes (the same onedata_mcp/ tree): "
            + " -> ".join(c[:10] for c in commits)
        )
    elif len(commits) > 1:
        flags.append("MIXED PASSES: harness commits " + ", ".join(c[:10] for c in commits))
    if len(trees) > 1:
        flags.append("MIXED PASSES: onedata_mcp/ trees " + ", ".join(t[:10] for t in trees))
    if not commits:
        return "in-process (no run.json)", flags
    label = "in-process " + "+".join(c[:10] for c in commits)
    if len(trees) == 1:
        label += f", onedata_mcp/ {trees[0][:10]}"
    return label, flags


def collect(
    root: Path,
    config: str,
    classified: dict[str, dict],
    rounds: Mapping[int, str] | None = None,
) -> dict[str, Arm]:
    """The arms of one config (phase A's two and one per round of `rounds`, round -> the
    `onedata_mcp/` tree its records ran on; default: the rounds the plans name a tree for), read
    from the run directories under `root`."""
    rounds = plan_trees() if rounds is None else dict(rounds)
    names = arm_names(rounds)
    tree_arms = {tree: round_arm(n) for n, tree in rounds.items() if tree}
    arms = {name: Arm(name) for name in names}
    dirs_of: dict[str, list[Path]] = {name: [] for name in names}
    for name in names:
        for pattern in arm_dirs(name):
            d = root / pattern.format(c=config)
            if not d.is_dir():
                continue
            rows = [
                r
                for r in read_trials(d)
                if r.get("scenario_id") in PP_SCENARIOS and r.get("llm_name") == config
            ]
            if not rows:
                continue
            arm = arms[name]
            passes = _passes_of(_run_meta(d))
            assigned = [(r, arm_of_record(r, passes, tree_arms)) for r in rows]
            right = [r for r, a in assigned if a == name]
            wrong = [(r, a) for r, a in assigned if a != name]
            if wrong:
                kinds = sorted({a for _, a in wrong})
                hint = ""
                number = _round_number(name)
                if number is not None and not rounds.get(number):
                    hint = (
                        f" (round {number}'s plan names no onedata_mcp/ tree: give it with "
                        f"--tree {number}=<tree>)"
                    )
                arm.flags.append(
                    f"MISLABELLED: {len(wrong)} record(s) of {d.name} name another server "
                    f"({', '.join(kinds)}); left out of the {name} arm{hint}"
                )
            if arm.items and right:
                arm.flags.append(f"{d.name} also holds {len(right)} {name} record(s): not counted")
                continue
            if not right:
                continue
            arm.run_ids.append(d.name)
            dirs_of[name].append(d)
            arm.items = [(r, layers(r, classified)) for r in right]
    for name in BASE_ARMS:
        arm = arms[name]
        for d in sorted(
            root.glob(f"ppam-{name}-*rerun")
        ):  # supersede a stored trial, by their own run
            if (
                d.is_dir()
                and (d.name.startswith(f"ppam-{name}-{config}-") or "-newmodels-" in d.name)
                and any(r.get("llm_name") == config for r in read_trials(d))
            ):
                arm.flags.append(
                    f"{d.name} holds a re-run that supersedes a stored trial: not read, so this "
                    "arm is as stored (design/21 gives its figures both ways)"
                )
        commits = sorted(
            {(r.get("server_under_test") or {}).get("commit", "")[:10] for r, _ in arm.items}
        )
        arm.server = ", ".join(commits)
    for name in names:
        if name in BASE_ARMS or not arms[name].present:
            continue
        arms[name].server, flags = _round_label(dirs_of[name])
        arms[name].flags.extend(flags)
    flag_mixed_labels(arms.values())
    return arms


def _dcell(new: Arm, base: Arm, key: str, scenario: str | None = None) -> str:
    """The difference of two arms' PASS counts; `*` when they have different numbers of trials
    (a partial arm: the difference is of counts, not of rates); `-` when one has none."""
    if not new.total(scenario) or not base.total(scenario):
        return "-"
    if key == "done" and (
        new.count("done_unknown", scenario) or base.count("done_unknown", scenario)
    ):
        return "?"
    d = new.count(key, scenario) - base.count(key, scenario)
    return (f"{d:+d}" if d else "0") + ("*" if new.total(scenario) != base.total(scenario) else "")


def _delta(a: int | None, b: int | None) -> str:
    if a is None or b is None:
        return "-"
    return f"{a - b:+d}" if a != b else "0"


def _cell(arm: Arm, key: str, scenario: str | None = None) -> str:
    if not arm.present:
        return "-"
    said = f"{arm.count(key, scenario)}/{arm.total(scenario)}"
    if key == "done" and (unknown := arm.count("done_unknown", scenario)):
        said += f" ({unknown} unknown)"
    return said


LAYER_COLUMNS = (
    ("deterministic", "deterministic (PPAM's oracles)"),
    ("measured", "as measured"),
    ("reader", "+ reader fixes"),
    ("deployment", "+ deployment lift"),
    ("corrected", "corrected"),
    ("corrected_deployment", "corrected + deployment lift"),
    ("done", "Work done"),
)


def _rounds_of(names: Iterable[str]) -> list[str]:
    return [n for n in names if n not in BASE_ARMS]


def row_diffs(names: Iterable[str]) -> list[tuple[str, str]]:
    """(new, base) of the difference rows under a config's layer table: each round against the
    round before (from round 2), the master and the snapshot."""
    rounds = _rounds_of(names)
    out: list[tuple[str, str]] = []
    for i, b in enumerate(rounds):
        if i:
            out.append((b, rounds[i - 1]))
        out += [(b, "master"), (b, "snapshot")]
    return out


def col_diffs(names: Iterable[str]) -> list[tuple[str, str]]:
    """(new, base) of the difference columns of the summary and per-scenario tables: each round
    against the snapshot, the master and (from round 2) the round before."""
    rounds = _rounds_of(names)
    out: list[tuple[str, str]] = []
    for i, b in enumerate(rounds):
        out += [(b, "snapshot"), (b, "master")]
        if i:
            out.append((b, rounds[i - 1]))
    return out


def _diff_header(diffs: list[tuple[str, str]]) -> list[str]:
    return [f"{new} - {base}" for new, base in diffs]


def _config_section(config: str, arms: dict[str, Arm]) -> list[str]:
    names = list(arms)
    rows, cols = row_diffs(names), col_diffs(names)
    out = [f"## {config}", ""]
    out += [
        "| arm | records from | server | trials | judged | NEEDS_REVIEW open | "
        + " | ".join(title for _, title in LAYER_COLUMNS)
        + " |",
        "|---|---|---|---|---|---|" + "---|" * len(LAYER_COLUMNS),
    ]
    for name in names:
        arm = arms[name]
        if not arm.present:
            out.append(
                f"| {arm_title(name)} | not run | - | - | - | - | "
                + " | ".join("-" for _ in LAYER_COLUMNS)
                + " |"
            )
            continue
        out.append(
            f"| {arm_title(name)} | {', '.join(arm.run_ids)} | {arm.server} | {arm.total()} | "
            f"{arm.count('judged')} | {arm.count('needs_review')} | "
            + " | ".join(_cell(arm, key) for key, _ in LAYER_COLUMNS)
            + " |"
        )
    for new, base in rows:
        out.append(
            f"| {new} - {base} | | | | | | "
            + " | ".join(_dcell(arms[new], arms[base], key) for key, _ in LAYER_COLUMNS)
            + " |"
        )
    unread = {n: arms[n].count("corrected_unread") for n in names if arms[n].present}
    if any(unread.values()):
        out += [
            "",
            "Trials the corrected layer could not read again (no oracle context): "
            + ", ".join(f"{n} {v}" for n, v in unread.items() if v),
        ]
    head = "| scenario | " + " | ".join([*names, *_diff_header(cols)]) + " |"
    rule = "|---|" + "---|" * (len(names) + len(cols))
    out += ["", "### Per scenario, PPAM's layers", ""]
    out += [
        "Each cell: as measured / + reader fixes / + deployment lift, PASSes of the trials the arm "
        "has; the columns on the right are each round's change in the third "
        "(+ deployment lift) against the arm they name.",
        "",
        head,
        rule,
    ]
    for sid in PP_IDS:
        cells = []
        for name in names:
            arm = arms[name]
            if not arm.present or not arm.total(sid):
                cells.append("-")
                continue
            m, r, d = (arm.count(k, sid) for k in ("measured", "reader", "deployment"))
            cells.append(f"{m} / {r} / {d} of {arm.total(sid)}")
        diffs = [_dcell(arms[new], arms[base], "deployment", sid) for new, base in cols]
        out.append(f"| {sid} ({PP_SCENARIOS[sid].ppam}) | " + " | ".join([*cells, *diffs]) + " |")
    out += ["", "### Per scenario, the corrected layer", ""]
    out += [
        "Each cell: corrected / corrected + deployment lift, PASSes of the trials the arm has "
        "(PPAM's oracles with the corrected layer's fixes, design/21); the columns on the right "
        "are the change in the second.",
        "",
        head,
        rule,
    ]
    for sid in PP_IDS:
        cells = []
        for name in names:
            arm = arms[name]
            if not arm.present or not arm.total(sid):
                cells.append("-")
                continue
            cells.append(
                f"{arm.count('corrected', sid)} / {arm.count('corrected_deployment', sid)} "
                f"of {arm.total(sid)}"
            )
        diffs = [_dcell(arms[new], arms[base], "corrected_deployment", sid) for new, base in cols]
        out.append(f"| {sid} ({PP_SCENARIOS[sid].ppam}) | " + " | ".join([*cells, *diffs]) + " |")
    out += [
        "",
        "### P4 (the transfer lookup): as measured against corrected",
        "",
        "Design/22 asks for P4's two verdicts side by side: the listing given the file that held "
        "the right transfer meets P4's read of the transfer in the corrected layer only. Both "
        "columns on the right use the deterministic reading, so their difference is the oracle's.",
        "",
        "| arm | trials | as measured | deterministic (PPAM's oracle) | corrected | "
        "corrected - deterministic |",
        "|---|---|---|---|---|---|",
    ]
    for name in names:
        arm = arms[name]
        if not arm.total(P4):
            out.append(f"| {arm_title(name)} | - | - | - | - | - |")
            continue
        out.append(
            f"| {arm_title(name)} | {arm.total(P4)} | {_cell(arm, 'measured', P4)} | "
            f"{_cell(arm, 'deterministic', P4)} | {_cell(arm, 'corrected', P4)} | "
            f"{_delta(arm.count('corrected', P4), arm.count('deterministic', P4))} |"
        )
    if any("*" in line for line in out if line.startswith("|")):
        out += [
            "",
            "`*`: the two arms have different numbers of trials, so the difference is of counts, "
            "not of rates.",
        ]
    flags = [f"- {arm_title(n)}: {f}" for n in names for f in arms[n].flags]
    open_review = [
        f"{r.get('trial_id')} ({r.get('scenario_id')}, {n})"
        for n in names
        for r, layer in arms[n].items
        if layer["needs_review"]
    ]
    out += labels_section([(arm_title(n), arms[n]) for n in names])
    if flags:
        out += ["", "### Flags", "", *flags]
    if open_review:
        out += [
            "",
            f"### Open NEEDS_REVIEW ({len(open_review)}): classify before the layers count",
            "",
            *[f"- {x}" for x in open_review],
        ]
    return out + [""]


def summary(configs: list[str], per_config: dict[str, dict[str, Arm]]) -> list[str]:
    names = list(next(iter(per_config.values()))) if per_config else list(BASE_ARMS)
    cols = col_diffs(names)
    width = 1 + 2 * (len(names) + len(cols)) + len(names)
    one = " | ".join([*names, *_diff_header(cols)])
    out = [
        "## All configs",
        "",
        "PASSes of trials, in PPAM's last layer (+ deployment lift) and in the corrected layer "
        "(corrected + deployment lift); `-` where an arm was not run.",
        "",
        WORK_DONE_NOTE,
        "",
        f"| config | {one} | corrected: {one} | Work done: {' | '.join(names)} |",
        "|" + "---|" * width,
    ]
    for c in configs:
        arms = per_config[c]
        row = [c]
        for key in ("deployment", "corrected_deployment"):
            row += [_cell(arms[n], key) for n in names]
            row += [_dcell(arms[new], arms[base], key) for new, base in cols]
        row += [_cell(arms[n], "done") for n in names]
        out.append("| " + " | ".join(row) + " |")
    return out + [""]


def _rounds_title(rounds: list[int]) -> str:
    if len(rounds) <= 1:
        n = rounds[0] if rounds else 1
        return f"Phase B, round {n}: the improved server against phase A, per config"
    nums = ", ".join(map(str, rounds[:-1])) + f" and {rounds[-1]}"
    return (
        f"Phase B, rounds {nums}: each round's server against phase A and the round before, "
        "per config"
    )


def build(
    root: Path,
    configs: list[str],
    classified: dict[str, dict],
    rounds: Mapping[int, str] | None = None,
) -> str:
    rounds = plan_trees() if rounds is None else dict(rounds)
    numbers = sorted(rounds)
    out = [f"# {_rounds_title(numbers or [1])}", ""]
    if not configs:
        return "\n".join(
            [*out, "No config: no ppam-b<N>-<config> run under the root, and none named.", ""]
        )
    per_config = {c: collect(root, c, classified, rounds) for c in configs}
    out += [
        "One arm per server, each read by the one harness (the current readers, the stored "
        "judge verdicts; `ppam_report`'s layers): `snapshot` is PPAM's server (`08e201b`), "
        "`master` the server at `c5a47c4`, and `b<N>` round N's, the harness's own `onedata_mcp/` "
        "in process. "
        "An arm is a record's own server, not its directory's name: `server_under_test.commit` "
        "for a checkout's (`08e201b`, `c5a47c4`), and for an in-process record the `onedata_mcp/` "
        "tree the pass that wrote it recorded (`run.json`), matched to the round whose plan names "
        "that tree.",
        "",
    ]
    out += summary(configs, per_config)
    for c in configs:
        out += _config_section(c, per_config[c])
    return "\n".join(out) + "\n"


def rounds_found(root: Path) -> list[int]:
    """The rounds that have a run directory (`ppam-b<N>-<config>`) under `root`."""
    found = {
        int(m[1]) for d in root.glob("ppam-b*-*") if d.is_dir() and (m := _ROUND_DIR.match(d.name))
    }
    return sorted(found)


def round_configs(root: Path, rounds: Iterable[int]) -> list[str]:
    """The configs that have a run of one of `rounds` under `root`."""
    wanted = set(rounds)
    found = set()
    for d in root.glob("ppam-b*-*"):
        m = _ROUND_DIR.match(d.name)
        if d.is_dir() and m and int(m[1]) in wanted:
            found.add(m[2])
    return sorted(found)


def report_rounds(
    numbers: Iterable[int], overrides: Mapping[int, str] | None = None
) -> dict[int, str]:
    """Round -> the `onedata_mcp/` tree its records ran on: its plan's, or the override (the
    queue's PHASEB_SERVER_TREE, when a round ran on another server on purpose); "" when neither
    names one. Two rounds on one tree cannot be told apart: refused."""
    trees = plan_trees()
    out = {n: (overrides or {}).get(n) or trees.get(n, "") for n in sorted(set(numbers))}
    seen: dict[str, int] = {}
    for n, tree in out.items():
        if tree and (other := next((m for t, m in seen.items() if _same_commit(t, tree)), None)):
            raise ValueError(f"rounds {other} and {n} name the same onedata_mcp/ tree {tree[:12]}")
        if tree:
            seen[tree] = n
    return out


def _merge_classified(files: Iterable[str]) -> dict[str, dict]:
    merged: dict[str, dict] = {}
    for f in files:
        merged.update(json.loads(Path(f).read_text(encoding="utf-8")))
    return merged


def _numbers(values: Iterable[str]) -> list[int]:
    return sorted({int(x) for v in values for x in v.split(",") if x})


def _tree_overrides(values: Iterable[str]) -> dict[int, str]:
    out: dict[int, str] = {}
    for v in values:
        for item in v.replace(" ", ",").split(","):
            if item:
                number, sep, tree = item.partition("=")
                if not sep or not number.isdigit() or not tree:
                    raise ValueError(f"--tree wants <round>=<tree>, not {item!r}")
                out[int(number)] = tree
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.phaseb")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="a run's record: in process, at the round's commit")
    c.add_argument("--run-dir", required=True)
    c.add_argument("--commit", default="", help="the harness commit of the last pass")
    c.add_argument("--tree", default="", help="the onedata_mcp/ tree object of every pass")
    c.add_argument(
        "--base",
        default="",
        help="the round's commit: a pass at another one must be a harness-only change from it "
        "(default: the first pass's commit)",
    )
    r = sub.add_parser("report", help="snapshot, master and each round's arm, per config")
    r.add_argument("--root", required=True, help="the artefact root holding the run directories")
    r.add_argument(
        "--config", action="append", default=[], help="a config (default: each with a round run)"
    )
    r.add_argument(
        "--round",
        action="append",
        default=[],
        help="a round (default: each with a ppam-b<N>-<config> run under the root)",
    )
    r.add_argument(
        "--tree",
        action="append",
        default=[],
        help="<round>=<tree>: the onedata_mcp/ tree a round ran on, when it is not its plan's",
    )
    r.add_argument("--classified", action="append", default=[], help="hand classifications (JSON)")
    r.add_argument("--out", default="", help="write the report here (default: stdout)")
    a = p.parse_args(argv)
    if a.cmd == "check":
        ok, lines = check_record(Path(a.run_dir), a.commit or None, a.tree or None, a.base or None)
        print("\n".join(lines))
        return 0 if ok else 1
    root = Path(a.root)
    try:
        numbers = _numbers(a.round) or rounds_found(root)
        rounds = report_rounds(numbers, _tree_overrides(a.tree))
    except ValueError as e:
        print(f"phaseb report: {e}", file=sys.stderr)
        return 2
    configs = [x for c_ in a.config for x in c_.split(",") if x] or round_configs(root, rounds)
    text = build(root, configs, _merge_classified(a.classified), rounds)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"-> {a.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
