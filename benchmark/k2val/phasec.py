"""Phase C's report (design/23, "Phase C"): PPAM's own published results beside a re-run's two arms.

    python -m benchmark.k2val.phasec report --root <artefact root> --replay <replay dir or file> \
        [--config <name> ...] [--tree <sha>] [--classified <file.json> ...] [--out <file.md>]
    make k2val-phasec-report [PPAM_REPLAY_OUT=<replay dir>] [PHASEC_CONFIGS=glm47,gemma] \
        [PHASEC_TREE=<sha>] [PPAM_CLASSIFIED="a.json b.json"] [PHASEC_REPORT_OUT=<file.md>]

Phase C re-runs the models of PPAM's own K=8 run (PPAM's 18 scenarios, 144 trials a model) on the
validation federation, twice: `ppam-c-<config>` on the mature server (the harness's own
`onedata_mcp/`, in process) and `ppam-c-snapshot-<config>` on PPAM's snapshot (`08e201b`, through
a server checkout). The report gives each config three arms, in PPAM's layers and in the corrected
layer, as totals and per scenario:

- `ppam`: PPAM's own run, SPICE's federation and PPAM's server, from `make k2val-ppam-replay`
  (`replay.jsonl`, of the stored run `20260503T002305_k8`). Its as-measured, parser-bug and
  deployment-lift columns are PPAM's own verdicts, read from the stored records, not the port's:
  they give the paper's per-model figures (Devstral's 126, 132 and 132 in the three layers; the
  paper's 926, 946 and 956 of 1008 are the sums over the seven models). Its corrected columns are
  the replay's re-read of PPAM's stored answers with the harness's corrected layer, so the replay
  has to be run from the same harness commit as the re-run, or the two corrected columns use
  different fixes;
- `c-snapshot`: the re-run on PPAM's snapshot (`ppam-c-snapshot-<config>`, or phase A's
  `ppam-snapshot-<config>` when that is the run there is: the same server, federation and config);
- `c`: the re-run on the mature server (`ppam-c-<config>`).

The differences separate the causes: `c-snapshot - ppam` is the federation's, with PPAM's server
on both sides, and with what else differs between PPAM's run and the harness's: the harness (its
fixtures, its reset between trials, its second reader) and the serving stack (another endpoint
and vLLM, perhaps another quantization); `c - c-snapshot` is the server's, on one federation and
one serving stack; `c - ppam` is all of them. The two re-run arms are
read by the one harness (`ppam_report.layers`: the current readers and the stored judge verdicts),
and told by the server each record names, never by its directory: a record that names a server
checkout is the snapshot's by `server_under_test.commit`, and an in-process record is the mature
server's when its pass recorded the `onedata_mcp/` tree phase C's plan names: `server_tree`, or
for a config measured before that moved, its entry in the plan's `measured_trees` (`--tree`
overrides both, for every config). A tree the plan has not named yet leaves the `c` arm empty, and
a flag says so. A config of the plan that PPAM never ran (LFM3) has the two re-run arms only.

The "Work done" score (`ppam_report`, design/36) stands beside the layers. The replay keeps
neither a trial's calls nor its federation axis, so a corrected PASS of `ppam` is unknown where
either would count.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from benchmark.k2val import phaseb, phaseb_plan
from benchmark.k2val.artefact import read_trials
from benchmark.k2val.phaseb import LAYER_COLUMNS, Arm
from benchmark.k2val.ppam_report import WORK_DONE_NOTE, layers
from benchmark.k2val.ppam_scenarios import PP_IDS, PP_SCENARIOS, pp_id

PPAM_RUN = "20260503T002305_k8"  # PPAM's stored K=8 run
PLAN = "c"  # phase C's plan (`phaseb_rounds/round-c.toml`)
# config -> the name PPAM's run gave the model (the `llm` of its replay rows)
PPAM_MODELS = {
    "glm47": "glm-4.7-flash",
    "granite41": "granite-4.1-30b",
    "devstral2": "devstral-2-123b",
    "gemma": "gemma-4-31b-it",
}
ARMS = ("ppam", "c-snapshot", "c")
TITLES = {
    "ppam": "PPAM's run (SPICE, PPAM's server 08e201b)",
    "c-snapshot": "snapshot, 08e201b (validation federation)",
    "c": "mature server (validation federation)",
}
# the run directories each re-run arm is looked for in, most specific first; `{c}` is the config
DIRS = {
    "c-snapshot": ("ppam-c-snapshot-{c}", "ppam-snapshot-{c}"),
    "c": ("ppam-c-{c}",),
}
# what each re-run arm's records must name: `arm_of_record`'s label for the server they ran on
WANT = {"c-snapshot": "snapshot", "c": "c"}
# (new, base, what it separates): the difference columns and rows, in this order
DIFFS = (
    ("c-snapshot", "ppam", "the federation"),
    ("c", "c-snapshot", "the server"),
    ("c", "ppam", "both"),
)


# ---------------------------------------------------------------------------------------------
# PPAM's arm: the stored run's own verdicts, as the replay wrote them
# ---------------------------------------------------------------------------------------------


def read_replay(path: Path) -> list[dict]:
    """The rows of a `make k2val-ppam-replay` output: the directory (its `replay.jsonl`) or the
    file itself."""
    file = path / "replay.jsonl" if path.is_dir() else path
    return [
        json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def ppam_layers(row: Mapping[str, Any]) -> dict[str, Any]:
    """A stored PPAM trial in the layers of the report. PPAM's own three are its own verdicts:
    as measured (its oracle, `ppam_as_measured`), after its parser-bug layer (`ppam_946`) and
    after its deployment-artefact lift; PPAM had no judge, so its deterministic column is its
    as-measured one. The corrected layer is the replay's re-read of the stored answer, which the
    port's verdict (`port_pass`) is not: that one is PPAM's oracles in the port, and differs from
    the paper (D1's final parser fails every answer, design/21), so no column here uses it."""
    measured = bool(row.get("ppam_as_measured"))
    reader = bool(row.get("ppam_946"))
    lifted = bool(row.get("ppam_deployment_lift"))
    corrected = bool(row.get("port_pass_corrected"))
    # "Work done": a row keeps neither the calls nor the federation axis, so a PASS is told only
    # where neither counts (not A1, and a scenario with no axis)
    sid = pp_id(str(row.get("scenario")))
    could = corrected and not row.get("corrected_rule_unmeetable")
    untold = could and (sid == "PP-A1" or bool(PP_SCENARIOS[sid].fixture.reads))
    return {
        "done": could and not untold,
        "done_unknown": untold,
        "deterministic": measured,
        "measured": measured,
        "reader": reader,
        "deployment": reader or lifted,
        "corrected": corrected,
        "corrected_unread": False,
        "corrected_deployment": corrected or lifted,
        "judged": True,
        "needs_review": False,
    }


def ppam_arm(config: str, replay: Iterable[Mapping[str, Any]]) -> Arm:
    """PPAM's own run of the config's model, one record per stored trial."""
    model = PPAM_MODELS.get(config)
    arm = Arm("ppam")
    items: list[tuple[dict, dict]] = []
    for row in replay:
        sid = pp_id(str(row.get("scenario")))
        if row.get("llm") != model or sid not in PP_SCENARIOS:
            continue
        record = {
            "scenario_id": sid,
            "trial_id": f"{PPAM_RUN}/{model}/{row.get('scenario')}/{row.get('trial_ix')}",
        }
        items.append((record, ppam_layers(row)))
    if items:
        arm.items = items
        arm.run_ids = [f"{PPAM_RUN} ({model})"]
        arm.server = "08e201b"
    return arm


# ---------------------------------------------------------------------------------------------
# the re-run's two arms
# ---------------------------------------------------------------------------------------------


def collect(
    root: Path,
    config: str,
    replay: Iterable[Mapping[str, Any]],
    classified: dict[str, dict],
    tree: str = "",
) -> dict[str, Arm]:
    """The three arms of one config: PPAM's from the replay rows, the re-run's two from the run
    directories under `root`, `tree` being the `onedata_mcp/` tree object the mature server is."""
    rows = list(replay)
    arms = {"ppam": ppam_arm(config, rows), "c-snapshot": Arm("c-snapshot"), "c": Arm("c")}
    if config not in PPAM_MODELS:
        arms["ppam"].flags.append(f"{config} is no model of PPAM's run: no PPAM arm")
    elif not arms["ppam"].present:
        arms["ppam"].flags.append(
            f"the replay holds no record of {PPAM_MODELS[config]}: run make k2val-ppam-replay "
            f"on {PPAM_RUN}"
        )
    tree_arms = {tree: "c"} if tree else {}
    for name in ("c-snapshot", "c"):
        arm, used = arms[name], []
        for pattern in DIRS[name]:
            d = root / pattern.format(c=config)
            if not d.is_dir():
                continue
            trials = [
                r
                for r in read_trials(d)
                if r.get("scenario_id") in PP_SCENARIOS and r.get("llm_name") == config
            ]
            if not trials:
                continue
            passes = phaseb._passes_of(phaseb._run_meta(d))
            assigned = [(r, phaseb.arm_of_record(r, passes, tree_arms)) for r in trials]
            right = [r for r, a in assigned if a == WANT[name]]
            wrong = [(r, a) for r, a in assigned if a != WANT[name]]
            if wrong:
                kinds = ", ".join(sorted({a for _, a in wrong}))
                hint = ""
                if name == "c" and not tree:
                    hint = (
                        " (phase C's plan names no onedata_mcp/ tree yet: give it with "
                        "--tree <tree>, `git rev-parse MATURE_COMMIT:onedata_mcp`)"
                    )
                arm.flags.append(
                    f"MISLABELLED: {len(wrong)} record(s) of {d.name} name another server "
                    f"({kinds}); left out of the {name} arm{hint}"
                )
            if arm.items and right:
                arm.flags.append(f"{d.name} also holds {len(right)} {name} record(s): not counted")
                continue
            if not right:
                continue
            arm.run_ids.append(d.name)
            used.append(d)
            arm.items = [(r, layers(r, classified)) for r in right]
        if name == "c-snapshot":
            arm.server = ", ".join(
                sorted(
                    {
                        (r.get("server_under_test") or {}).get("commit", "")[:10]
                        for r, _ in arm.items
                    }
                )
            )
        elif arm.present:
            arm.server, flags = phaseb._round_label(used)
            arm.flags.extend(flags)
    phaseb.flag_mixed_labels(arms.values())
    return arms


# ---------------------------------------------------------------------------------------------
# the report
# ---------------------------------------------------------------------------------------------


def _diff_header() -> list[str]:
    return [f"{new} - {base}" for new, base, _ in DIFFS]


def _scenario_table(arms: dict[str, Arm], keys: tuple[str, ...], diff_key: str) -> list[str]:
    """One row per PPAM scenario: each arm's PASSes in `keys` (joined with ` / `), then each
    difference in `diff_key`."""
    head = "| scenario | " + " | ".join([*arms, *_diff_header()]) + " |"
    rows = [head, "|---|" + "---|" * (len(arms) + len(DIFFS))]
    for sid in PP_IDS:
        cells = []
        for arm in arms.values():
            if not arm.present or not arm.total(sid):
                cells.append("-")
                continue
            cells.append(" / ".join(str(arm.count(k, sid)) for k in keys) + f" of {arm.total(sid)}")
        diffs = [phaseb._dcell(arms[new], arms[base], diff_key, sid) for new, base, _ in DIFFS]
        rows.append(f"| {sid} ({PP_SCENARIOS[sid].ppam}) | " + " | ".join([*cells, *diffs]) + " |")
    return rows


def _config_section(config: str, arms: dict[str, Arm]) -> list[str]:
    model = PPAM_MODELS.get(config)
    title = f"## {config}" + (f" (PPAM's {model})" if model else "")
    out = [title, ""]
    out += [
        "| arm | records from | server | trials | judged | NEEDS_REVIEW open | "
        + " | ".join(name for _, name in LAYER_COLUMNS)
        + " |",
        "|---|---|---|---|---|---|" + "---|" * len(LAYER_COLUMNS),
    ]
    for name, arm in arms.items():
        if not arm.present:
            out.append(
                f"| {TITLES[name]} | not run | - | - | - | - | "
                + " | ".join("-" for _ in LAYER_COLUMNS)
                + " |"
            )
            continue
        out.append(
            f"| {TITLES[name]} | {', '.join(arm.run_ids)} | {arm.server} | {arm.total()} | "
            f"{arm.count('judged')} | {arm.count('needs_review')} | "
            + " | ".join(phaseb._cell(arm, key) for key, _ in LAYER_COLUMNS)
            + " |"
        )
    for new, base, what in DIFFS:
        out.append(
            f"| {new} - {base} ({what}) | | | | | | "
            + " | ".join(phaseb._dcell(arms[new], arms[base], key) for key, _ in LAYER_COLUMNS)
            + " |"
        )
    out += ["", "### Per scenario, PPAM's layers", ""]
    out += [
        "Each cell: as measured / + reader fixes / + deployment lift, PASSes of the trials the arm "
        "has (for `ppam`: PPAM's own verdicts, its as-measured, its parser-bug layer and its "
        "deployment-artefact lift); the columns on the right are the change in the third.",
        "",
        *_scenario_table(arms, ("measured", "reader", "deployment"), "deployment"),
    ]
    out += ["", "### Per scenario, the corrected layer", ""]
    out += [
        "Each cell: corrected / corrected + deployment lift, PASSes of the trials the arm has "
        "(PPAM's oracles with the corrected layer's fixes, design/21; for `ppam` the replay's "
        "re-read of PPAM's stored answers); the columns on the right are the change in the "
        "second.",
        "",
        *_scenario_table(arms, ("corrected", "corrected_deployment"), "corrected_deployment"),
    ]
    if any("*" in line for line in out if line.startswith("|")):
        out += [
            "",
            "`*`: the two arms have different numbers of trials, so the difference is of counts, "
            "not of rates.",
        ]
    flags = [f"- {TITLES[n]}: {f}" for n, a in arms.items() for f in a.flags]
    open_review = [
        f"{r.get('trial_id')} ({r.get('scenario_id')}, {n})"
        for n, a in arms.items()
        for r, layer in a.items
        if layer["needs_review"]
    ]
    out += phaseb.labels_section([(TITLES[n], a) for n, a in arms.items()])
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
    one = " | ".join([*ARMS, *_diff_header()])
    out = [
        "## All configs",
        "",
        "PASSes of trials, in PPAM's last layer (+ deployment lift) and in the corrected layer "
        "(corrected + deployment lift); `-` where an arm was not run.",
        "",
        f"{WORK_DONE_NOTE} PPAM's replay keeps neither a trial's calls nor its federation axis: "
        "a PASS of `ppam` is unknown where either counts.",
        "",
        f"| config | {one} | corrected: {one} | Work done: {' | '.join(ARMS)} |",
        "|" + "---|" * (1 + 2 * (len(ARMS) + len(DIFFS)) + len(ARMS)),
    ]
    for c in configs:
        arms = per_config[c]
        row = [c]
        for key in ("deployment", "corrected_deployment"):
            row += [phaseb._cell(arms[n], key) for n in ARMS]
            row += [phaseb._dcell(arms[new], arms[base], key) for new, base, _ in DIFFS]
        row += [phaseb._cell(arms[n], "done") for n in ARMS]
        out.append("| " + " | ".join(row) + " |")
    return out + [""]


def build(
    root: Path,
    configs: list[str],
    replay: list[dict],
    classified: dict[str, dict],
    tree: str = "",
    measured: Mapping[str, str] | None = None,
) -> str:
    """`tree` is the mature server's `onedata_mcp/` tree; `measured` gives a config measured on
    another its own (the plan's `measured_trees`)."""
    out = ["# Phase C: PPAM's models against the mature server, per config", ""]
    if not configs:
        return "\n".join(
            [*out, "No config: no ppam-c-<config> run under the root, and none named.", ""]
        )
    earlier = {c: t for c, t in (measured or {}).items() if c in configs}
    per_config = {c: collect(root, c, replay, classified, earlier.get(c, tree)) for c in configs}
    out += [
        "Three arms per config, each in PPAM's layers and in the corrected layer: `ppam` is "
        f"PPAM's own run ({PPAM_RUN}, SPICE's federation, PPAM's server `08e201b`), `c-snapshot` "
        "the re-run on PPAM's snapshot and `c` the re-run on the mature server, both on the "
        "validation federation and read by the one harness. `c-snapshot - ppam` is the "
        "federation's, with the harness's and the serving stack's (the server is PPAM's on "
        "both sides); `c - c-snapshot` the server's (one federation, one serving stack); "
        "`c - ppam` all of them. An arm is a record's own server, not its directory's name.",
        "",
        f"The mature server's `onedata_mcp/` tree: {tree or '(not named: the c arm is empty)'}.",
        "",
    ]
    if earlier:
        named = ", ".join(f"{c} on {t}" for c, t in earlier.items())
        out += [f"Measured on an earlier tree: {named}.", ""]
    out += summary(configs, per_config)
    for c in configs:
        out += _config_section(c, per_config[c])
    return "\n".join(out) + "\n"


def plan_tree() -> str:
    """The `onedata_mcp/` tree phase C's plan names, or "" while it names none."""
    try:
        return phaseb_plan.load(PLAN).server_tree
    except phaseb_plan.PlanError:
        return ""


def measured_trees() -> Mapping[str, str]:
    """config -> the tree it was measured on, where phase C's plan names one for it."""
    try:
        return phaseb_plan.load(PLAN).measured_trees
    except phaseb_plan.PlanError:
        return {}


def plan_configs() -> list[str]:
    """The configs of phase C's plan's PPAM runs."""
    try:
        plan = phaseb_plan.load(PLAN)
    except phaseb_plan.PlanError:
        return []
    return [r.configs[0] for _, r in plan.runs({}) if r.is_ppam]


def configs_found(root: Path) -> list[str]:
    """The configs of PPAM's run or of phase C's plan that have a run of either re-run arm under
    `root`."""
    return [
        c
        for c in dict.fromkeys([*PPAM_MODELS, *plan_configs()])
        if any((root / p.format(c=c)).is_dir() for ps in DIRS.values() for p in ps)
    ]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.phasec")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report", help="PPAM's run, the snapshot and the mature server, per config")
    r.add_argument("--root", required=True, help="the artefact root holding the run directories")
    r.add_argument(
        "--replay",
        required=True,
        help="the output of `make k2val-ppam-replay` on PPAM's stored run (its replay.jsonl)",
    )
    r.add_argument("--config", action="append", default=[], help="a config (default: each found)")
    r.add_argument(
        "--tree",
        default="",
        help="the onedata_mcp/ tree the mature server is (default: phase C's plan's)",
    )
    r.add_argument("--classified", action="append", default=[], help="hand classifications (JSON)")
    r.add_argument("--out", default="", help="write the report here (default: stdout)")
    a = p.parse_args(argv)
    root, replay_path = Path(a.root), Path(a.replay)
    try:
        replay = read_replay(replay_path)
    except (OSError, ValueError) as e:
        print(
            f"phasec report: no readable replay at {replay_path} ({type(e).__name__})",
            file=sys.stderr,
        )
        return 2
    configs = [x for c in a.config for x in c.split(",") if x] or configs_found(root)
    classified = phaseb._merge_classified(a.classified)
    measured = {} if a.tree else measured_trees()  # a tree given is every config's
    text = build(root, configs, replay, classified, a.tree or plan_tree(), measured)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"-> {a.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
