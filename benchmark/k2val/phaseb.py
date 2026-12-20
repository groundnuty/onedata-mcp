"""Phase B, round 1's helpers (design/23, "Phase B, round 1"): the check of a run's record, and the
report that puts each config's phase-A runs beside its round-1 run.

    python -m benchmark.k2val.phaseb check --run-dir <run> [--commit <sha>] [--tree <sha>] \
        [--base <sha>]
    python -m benchmark.k2val.phaseb report --root <artefact root> [--config <name> ...] \
        [--classified <file.json> ...] [--out <file.md>]
    make k2val-phaseb-check RID=<run id> [PHASEB_COMMIT=<sha>] [PHASEB_TREE=<sha>] \
        [PHASEB_BASE=<sha>]
    make k2val-phaseb-report [PHASEB_CONFIGS=glm,gemma] [PPAM_CLASSIFIED="a.json b.json"]

**check.** Round 1 runs on the improved server: the harness's own `onedata_mcp/`, in process, so
`server_under_test` is null and the server is the harness's. The record says which: `harness`
(commit, dirty) and `in_process_server` (commit, the tree object of `onedata_mcp/`, dirty), per
pass (`passes`, a resume may come from another commit). `check` reads them and fails when a pass
was dirty, named a server checkout, recorded no in-process server or another `onedata_mcp/` tree
than `--tree`, or (with `--commit`) when the last pass was not at the commit. A pass may be at
another commit than the round's (`--base`, the queue's pinned commit; default the first pass's)
only as a harness-only change from it, as a harness fix between a run and its resume makes one:
the pass records it (`harness_change`, written by `run --harness-base`) and git confirms it (the
commit descends from the round's, and `onedata_mcp/` and the dependencies are unchanged,
`run.SERVER_PATHS`). Anything else at another commit fails. The queue calls it before a resume
(the tree and the base) and after every run (the commit too).

**report.** One section per config, with three arms, each read by the same code (`ppam_report.
layers`: the current readers and the stored judge verdicts, so one harness reads all three):

- `snapshot`: PPAM's server (`ppam-snapshot-<config>`, `server_under_test.commit` = `08e201b`);
- `master`: the server at `c5a47c4` (`ppam-master-<config>`);
- `b1`: round 1 (`ppam-b1-<config>`, in process, `server_under_test` null).

The arm of a record is its own: `server_under_test.commit` (null: the improved server). The run
directories are looked for by name (`ppam-<arm>-<config>`, and for the three HPC configs phase A
ran together `ppam-<arm>-newmodels`, read for the config's records only), but a record whose arm
differs from its directory's name is left out of the tables and listed, never counted under the
wrong server. Per config: PPAM's layers and the corrected layer as totals and per scenario, the
difference of the improved server against each phase-A arm, and PPAM's P4 as measured, under
PPAM's oracle (deterministic) and corrected. A missing arm (round 1 not run yet) shows as "-".

The classification files are `ppam_report`'s (trial id -> layer, outcome, why); give each phase's
own file, they are merged.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from benchmark.k2val.artefact import read_trials
from benchmark.k2val.ppam_report import layers
from benchmark.k2val.ppam_scenarios import PP_IDS, PP_SCENARIOS
from benchmark.k2val.run import HARNESS_ROOT, harness_change

SNAPSHOT_COMMIT = "08e201b391560efec5062a612b7a7a4deabba4d6"  # PPAM's server, ppam2026/14-tools
MASTER_COMMIT = "c5a47c489744da53e4f9bb3c9e3634c12d8bb10f"  # master at #72, phase A's second point
ARMS = ("snapshot", "master", "b1")
ARM_TITLES = {
    "snapshot": "snapshot (PPAM's server)",
    "master": "master (c5a47c4)",
    "b1": "b1 (the improved server)",
}
# run directories by name, most specific first; the HPC configs of phase A share the last
ARM_DIRS = {
    "snapshot": ("ppam-snapshot-{c}", "ppam-snapshot-newmodels"),
    "master": ("ppam-master-{c}", "ppam-master-newmodels"),
    "b1": ("ppam-b1-{c}",),
}
P4 = "PP-P4"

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
    return True, [
        f"record ok: {len(passes)} pass(es), in process, onedata_mcp/ tree {served}"
        + (f", the last at {commit[:12]}" if commit else "")
        + note
    ]


# ---------------------------------------------------------------------------------------------
# report: snapshot, master and b1, per config
# ---------------------------------------------------------------------------------------------


def arm_of_record(row: dict[str, Any]) -> str:
    """The arm a record belongs to, by the server it names: PPAM's snapshot, master at c5a47c4,
    no server under test (the harness's own code: round 1), or another one."""
    sut = row.get("server_under_test")
    if not sut:
        return "b1"
    commit = sut.get("commit") or ""
    if commit == SNAPSHOT_COMMIT:
        return "snapshot"
    if commit == MASTER_COMMIT:
        return "master"
    return f"other:{commit[:10]}"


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


def _run_meta(run_dir: Path) -> dict:
    try:
        meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return meta if isinstance(meta, dict) else {}


def _b1_label(run_dirs: list[Path], rows: list[dict]) -> tuple[str, list[str]]:
    """The improved server's label, from the run's own record (the harness commit of each pass),
    and what is wrong with it: mixed passes, not in process, changes in the tree."""
    flags: list[str] = []
    commits: list[str] = []
    trees: list[str] = []
    harness_only: set[str] = set()  # commits recorded as a harness-only change from the first
    for d in run_dirs:
        meta = _run_meta(d)
        for p in meta.get("passes") or ([meta] if meta else []):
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


def collect(root: Path, config: str, classified: dict[str, dict]) -> dict[str, Arm]:
    """The three arms of one config, read from the run directories under `root`."""
    arms = {name: Arm(name) for name in ARMS}
    dirs_of: dict[str, list[Path]] = {name: [] for name in ARMS}
    for name in ARMS:
        for pattern in ARM_DIRS[name]:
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
            right = [r for r in rows if arm_of_record(r) == name]
            wrong = [r for r in rows if arm_of_record(r) != name]
            if wrong:
                kinds = sorted({arm_of_record(r) for r in wrong})
                arm.flags.append(
                    f"MISLABELLED: {len(wrong)} record(s) of {d.name} name another server "
                    f"({', '.join(kinds)}); left out of the {name} arm"
                )
            if arm.items and right:
                arm.flags.append(f"{d.name} also holds {len(right)} {name} record(s): not counted")
                continue
            if not right:
                continue
            arm.run_ids.append(d.name)
            dirs_of[name].append(d)
            arm.items = [(r, layers(r, classified)) for r in right]
    for name in ("snapshot", "master"):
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
    b1 = arms["b1"]
    if b1.present:
        label, flags = _b1_label(dirs_of["b1"], [r for r, _ in b1.items])
        b1.server = label
        b1.flags.extend(flags)
    return arms


def _dcell(new: Arm, base: Arm, key: str, scenario: str | None = None) -> str:
    """The difference of two arms' PASS counts; `*` when they have different numbers of trials
    (a partial arm: the difference is of counts, not of rates); `-` when one has none."""
    if not new.total(scenario) or not base.total(scenario):
        return "-"
    d = new.count(key, scenario) - base.count(key, scenario)
    return (f"{d:+d}" if d else "0") + ("*" if new.total(scenario) != base.total(scenario) else "")


def _delta(a: int | None, b: int | None) -> str:
    if a is None or b is None:
        return "-"
    return f"{a - b:+d}" if a != b else "0"


def _cell(arm: Arm, key: str, scenario: str | None = None) -> str:
    return f"{arm.count(key, scenario)}/{arm.total(scenario)}" if arm.present else "-"


LAYER_COLUMNS = (
    ("deterministic", "deterministic (PPAM's oracles)"),
    ("measured", "as measured"),
    ("reader", "+ reader fixes"),
    ("deployment", "+ deployment lift"),
    ("corrected", "corrected"),
    ("corrected_deployment", "corrected + deployment lift"),
)


def _config_section(config: str, arms: dict[str, Arm]) -> list[str]:
    snap, mast, b1 = arms["snapshot"], arms["master"], arms["b1"]
    out = [f"## {config}", ""]
    out += [
        "| arm | records from | server | trials | judged | NEEDS_REVIEW open | "
        + " | ".join(title for _, title in LAYER_COLUMNS)
        + " |",
        "|---|---|---|---|---|---|" + "---|" * len(LAYER_COLUMNS),
    ]
    for name in ARMS:
        arm = arms[name]
        if not arm.present:
            out.append(
                f"| {ARM_TITLES[name]} | not run | - | - | - | - | "
                + " | ".join("-" for _ in LAYER_COLUMNS)
                + " |"
            )
            continue
        out.append(
            f"| {ARM_TITLES[name]} | {', '.join(arm.run_ids)} | {arm.server} | {arm.total()} | "
            f"{arm.count('judged')} | {arm.count('needs_review')} | "
            + " | ".join(_cell(arm, key) for key, _ in LAYER_COLUMNS)
            + " |"
        )
    for label, base in (("b1 - master", mast), ("b1 - snapshot", snap)):
        out.append(
            f"| {label} | | | | | | "
            + " | ".join(_dcell(b1, base, key) for key, _ in LAYER_COLUMNS)
            + " |"
        )
    unread = {n: arms[n].count("corrected_unread") for n in ARMS if arms[n].present}
    if any(unread.values()):
        out += [
            "",
            "Trials the corrected layer could not read again (no oracle context): "
            + ", ".join(f"{n} {v}" for n, v in unread.items() if v),
        ]
    out += ["", "### Per scenario, PPAM's layers", ""]
    out += [
        "Each cell: as measured / + reader fixes / + deployment lift, PASSes of the trials the arm "
        "has; the last two columns are the improved server's change in the third "
        "(+ deployment lift).",
        "",
        "| scenario | snapshot | master | b1 | b1 - snapshot | b1 - master |",
        "|---|---|---|---|---|---|",
    ]
    for sid in PP_IDS:
        cells = []
        for name in ARMS:
            arm = arms[name]
            if not arm.present or not arm.total(sid):
                cells.append("-")
                continue
            m, r, d = (arm.count(k, sid) for k in ("measured", "reader", "deployment"))
            cells.append(f"{m} / {r} / {d} of {arm.total(sid)}")
        out.append(
            f"| {sid} ({PP_SCENARIOS[sid].ppam}) | "
            + " | ".join(cells)
            + f" | {_dcell(b1, snap, 'deployment', sid)} | {_dcell(b1, mast, 'deployment', sid)} |"
        )
    out += ["", "### Per scenario, the corrected layer", ""]
    out += [
        "Each cell: corrected / corrected + deployment lift, PASSes of the trials the arm has "
        "(PPAM's oracles with the corrected layer's fixes, design/21); the last two columns are "
        "the change in the second.",
        "",
        "| scenario | snapshot | master | b1 | b1 - snapshot | b1 - master |",
        "|---|---|---|---|---|---|",
    ]
    for sid in PP_IDS:
        cells = []
        for name in ARMS:
            arm = arms[name]
            if not arm.present or not arm.total(sid):
                cells.append("-")
                continue
            cells.append(
                f"{arm.count('corrected', sid)} / {arm.count('corrected_deployment', sid)} "
                f"of {arm.total(sid)}"
            )
        out.append(
            f"| {sid} ({PP_SCENARIOS[sid].ppam}) | "
            + " | ".join(cells)
            + f" | {_dcell(b1, snap, 'corrected_deployment', sid)}"
            + f" | {_dcell(b1, mast, 'corrected_deployment', sid)} |"
        )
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
    for name in ARMS:
        arm = arms[name]
        if not arm.total(P4):
            out.append(f"| {ARM_TITLES[name]} | - | - | - | - | - |")
            continue
        out.append(
            f"| {ARM_TITLES[name]} | {arm.total(P4)} | {_cell(arm, 'measured', P4)} | "
            f"{_cell(arm, 'deterministic', P4)} | {_cell(arm, 'corrected', P4)} | "
            f"{_delta(arm.count('corrected', P4), arm.count('deterministic', P4))} |"
        )
    if any("*" in line for line in out if line.startswith("|")):
        out += [
            "",
            "`*`: the two arms have different numbers of trials, so the difference is of counts, "
            "not of rates.",
        ]
    flags = [f"- {ARM_TITLES[n]}: {f}" for n in ARMS for f in arms[n].flags]
    open_review = [
        f"{r.get('trial_id')} ({r.get('scenario_id')}, {n})"
        for n in ARMS
        for r, layer in arms[n].items
        if layer["needs_review"]
    ]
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
    out = [
        "## All configs",
        "",
        "PASSes of trials, in PPAM's last layer (+ deployment lift) and in the corrected layer "
        "(corrected + deployment lift); `-` where an arm was not run.",
        "",
        "| config | snapshot | master | b1 | b1 - snapshot | b1 - master | "
        "corrected: snapshot | master | b1 | b1 - snapshot | b1 - master |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for c in configs:
        arms = per_config[c]
        row = [c]
        for key in ("deployment", "corrected_deployment"):
            snap, mast, b1 = (arms[n] for n in ARMS)
            row += [_cell(snap, key), _cell(mast, key), _cell(b1, key)]
            row += [_dcell(b1, snap, key), _dcell(b1, mast, key)]
        out.append("| " + " | ".join(row) + " |")
    return out + [""]


def build(root: Path, configs: list[str], classified: dict[str, dict]) -> str:
    out = ["# Phase B, round 1: the improved server against phase A, per config", ""]
    if not configs:
        return "\n".join(
            [*out, "No config: no ppam-b1-<config> run under the root, and none named.", ""]
        )
    per_config = {c: collect(root, c, classified) for c in configs}
    out += [
        "Three arms per config, each read by the one harness (the current readers, the stored "
        "judge verdicts; `ppam_report`'s layers): `snapshot` is PPAM's server (`08e201b`), "
        "`master` the server at `c5a47c4`, `b1` round 1's, the harness's own `onedata_mcp/` in "
        "process. An "
        "arm is a record's own server (`server_under_test.commit`; none is round 1), not its "
        "directory's name.",
        "",
    ]
    out += summary(configs, per_config)
    for c in configs:
        out += _config_section(c, per_config[c])
    return "\n".join(out) + "\n"


def b1_configs(root: Path) -> list[str]:
    """The configs that have a round-1 run under `root`."""
    return sorted(d.name.removeprefix("ppam-b1-") for d in root.glob("ppam-b1-*") if d.is_dir())


def _merge_classified(files: Iterable[str]) -> dict[str, dict]:
    merged: dict[str, dict] = {}
    for f in files:
        merged.update(json.loads(Path(f).read_text(encoding="utf-8")))
    return merged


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
    r = sub.add_parser("report", help="snapshot, master and b1 beside each other, per config")
    r.add_argument("--root", required=True, help="the artefact root holding the run directories")
    r.add_argument(
        "--config", action="append", default=[], help="a config (default: each with a b1 run)"
    )
    r.add_argument("--classified", action="append", default=[], help="hand classifications (JSON)")
    r.add_argument("--out", default="", help="write the report here (default: stdout)")
    a = p.parse_args(argv)
    if a.cmd == "check":
        ok, lines = check_record(Path(a.run_dir), a.commit or None, a.tree or None, a.base or None)
        print("\n".join(lines))
        return 0 if ok else 1
    root = Path(a.root)
    configs = [x for c_ in a.config for x in c_.split(",") if x] or b1_configs(root)
    text = build(root, configs, _merge_classified(a.classified))
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"-> {a.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
