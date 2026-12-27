"""PPAM's scenarios on the validation federation: the results in PPAM's three layers (design/21).

    python -m benchmark.k2val.ppam_report --run-dir <run> [--run-dir <run> ...] \
        [--classified <file.json>] [--out <file.md>]
    make k2val-ppam-report K2VAL_RUN_DIRS="..." [PPAM_CLASSIFIED=<file.json>]

PPAM's K=8 record (research/k8-headline-2026-05-03.md) gives each model's PASS in three layers;
this gives the same for each run of the PP scenarios (one run per server and config:
`ppam-master-<config>`, `ppam-snapshot-<config>`), so that the two compare:

1. **as measured**: the trial's outcome as the run scored it, by PPAM's pass rule (its mcp
   axis; the federation axis recorded, not gating). A NEEDS_REVIEW is not a pass here.
2. **+ reader fixes**: PPAM's parser-bug layer. Each stored trial is scored again with the
   current code (`scoring.rescore_stored`: the current readers, the stored judge verdict), and a
   trial lifts to PASS when the rescore passes, never the other way (PPAM's lift-only rule);
   a NEEDS_REVIEW resolved by hand as a PASS (`--classified`, `"outcome": "PASS"`) lifts too.
3. **+ deployment-artefact lift**: a trial classified by hand as a deployment artefact
   (`"layer": "deployment"`), or whose answer holds unparsed tool-call or channel markup
   (PPAM's own signature, `benchmark/rescore.py::_classify_failure`), counts as a PASS.

Beside them:

- **deterministic**: the outcome under the deterministic reader alone (the trial's outcome, or
  for a NEEDS_REVIEW `answer_reading.outcome_if.deterministic`). PPAM had no judge, so this is
  the column that compares with the paper's "as measured" (926 of 1008);
- how many PASSes had PPAM's federation axis fail ("MCP succeeded but federation diverged"),
  and the panel's own rule (both axes) for comparison.

**The corrected layer** is a separate table, labelled as such: PPAM's oracles with the corrected
layer's fixes (`ppam_oracles.CORRECTED_FIXES`: typographic hyphens read as ASCII, D1's spaces by
their whole names, the "custom" metadata alias accepted, P4's read of the transfer met by the
listing given the file, and since 2026-12-18 A3's and A4's metadata set by the id the move or
create returned, A1's count read from the brief's `tagged=<N>` or past years and dates, P3's
rule counted only when its call succeeded and added a rule, since phase A P6's files also
read from the answer's last list, and since batch 6 P3's follow-up met by the status the
rule-adding tool read or, since round 2 (M-104), by its note that the rule cannot be met, and
since batch 8 P5's rules not read from the brief's own example where an answer denies,
contrasts or supposes it, and since phase C a path in bold in a list read without its asterisks
in D2, A6 and P6, and since 2026-12-27 P3 met by rules that together keep the file at two
providers), on the deterministic reading,
beside the deterministic column with PPAM's oracles unchanged. Each trial whose outcome a fix
changes is listed. The three layers above stay PPAM's oracles unchanged (operator, 2026-12-17),
so that the comparison with the paper stays faithful and both can be cited. Beside it, for A5 and
P3, the corrected PASSes that added no rule the federation can meet (`meetable_rule_added`):
PPAM's EU tokens accept `geo=EU`, which no storage matches on SPICE, nor here unless the storages
were labelled when the trial ran (design/21, "Results: phase A"; design/33: a labelled trial's
rules are judged by Onedata's recorded answer, and one it did not record is counted as not
recorded); the count changes no layer.

**Work done** (design/36) is a score of this harness, beside the corrected layer and changing
none: PPAM's rule reads the answer, so a trial can pass with the task not done. A trial is done
when the corrected layer passes, the federation axis did not fail, the rule it added can be met
(A5, P3; for P3 also rules that together keep the file at two providers), for PP-A1, successful
`set_file_metadata` calls reached each file the brief names, by path or id, and, for PP-A4, the
copy is the source as the fixture made it (design/46). A trial
whose record cannot tell is counted apart, as unknown.

**By answer and state** (design/52, `ppam_state`) asks no call: the answer is right, what was
asked is in the federation and nothing else changed. It is the column that compares a run that
offered the server's whole default list (`--offer all`) with one of the scenarios' own sets, and
it changes no other column.

The classification file is a JSON object: trial id -> {"layer": "reader" | "deployment" |
"model" | "tool" | "harness", "outcome": "PASS" | "FAIL", "why": "..."}; only "deployment" and an
outcome of "PASS" change a layer.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from benchmark.k2val.artefact import read_trials
from benchmark.k2val.ppam_scenarios import PP_IDS, PP_SCENARIOS
from benchmark.k2val.stats import by_task, of_rows

LEAK_MARKS = (
    "<tool_call>",
    "</tool_call>",
    "<|tool_call>",
    "<tool_call|>",
    "<|channel>",
    "<channel|>",
)


def _leak(answer: str) -> bool:
    low = (answer or "").lower()
    return any(m in low for m in LEAK_MARKS)


# the checks that are not PPAM's oracle (the harness's own: writes inside the trial directory)
_ORACLE_CHECKS = ("answer", "oracle_federation", "ppam_federation_axis")

# the directory, under the trial's own, whose every file PP-A1's brief names
A1_TAGGED = "a1/raw/"

WORK_DONE_NOTE = (
    "Work done (this harness's score, not PPAM's rule; no other column changes): corrected PASSes "
    "whose federation axis did not fail, whose added rule the federation can meet (A5, P3), that "
    "tagged every file the brief names (A1) and whose copy is the source as it was made (A4); a "
    "trial whose record cannot tell is counted apart as unknown, and a difference with one is `?`."
)


def corrected_pass(row: dict[str, Any], *, together: bool = True) -> bool | None:
    """The trial's outcome in the corrected layer (deterministic reading), or None when the
    artefact cannot be read again (no oracle context, or not judged). `together`: with the
    fifteenth fix (P3's rules together), or as the layer was before it."""
    from benchmark.k2val.ppam_oracles import corrected_verdict
    from benchmark.k2val.scoring import context_from_artefact

    if row.get("outcome") not in ("PASS", "FAIL", "NEEDS_REVIEW"):
        return False if row.get("outcome") else None
    ctx = context_from_artefact(row)
    if ctx is None:
        return None
    try:
        v = corrected_verdict(
            ctx,
            row.get("final_answer") or "",
            together=together,
            labels=row.get("site_labels"),
            matches=row.get("rule_matches"),
        )
    except Exception:  # noqa: BLE001 - an artefact the current code cannot read again
        return None
    harness = all(
        c.get("passed") is not False
        for c in row.get("checks") or ()
        if c.get("name") not in _ORACLE_CHECKS
    )
    return v.mcp_pass and harness


def rule_unmeetable(row: dict[str, Any], *, together: bool = True) -> bool | None:
    """For A5 and P3: whether the trial added no rule the federation could meet when it ran
    (design/21, "Results: phase A"; design/33); None for another scenario, an artefact that
    cannot be read again, or a labelled trial whose rules' matches were not recorded. P3's rules
    that together keep the file at two providers count as met (`together`, the fifteenth fix)."""
    from benchmark.k2val.ppam_oracles import (
        fedview_for,
        kept_at_two_providers,
        meetable_rule_added,
        site_of,
        trace_of,
    )
    from benchmark.k2val.scoring import context_from_artefact

    if row.get("scenario_id") not in ("PP-A5", "PP-P3"):
        return None
    ctx = context_from_artefact(row)
    if ctx is None:
        return None
    trace, site = trace_of(row.get("final_answer") or "", ctx.calls), site_of(ctx)
    told = row.get("site_labels"), row.get("rule_matches")
    if together and row["scenario_id"] == "PP-P3" and (fed := fedview_for(ctx)) is not None:
        rules = fed.rules.get("p3/result.bin") or {}
        if kept_at_two_providers(rules, trace, site, *told):
            return False
    meetable = meetable_rule_added(trace, site, *told)
    return None if meetable is None else not meetable


def a1_tagged(row: dict[str, Any]) -> bool | None:
    """Whether successful `set_file_metadata` calls reached each file PP-A1's brief names: the
    regular files under `a1/raw/` in the trial's own tree (the start state's, else a later
    snapshot's), each by its path or its id. None when the record cannot tell: no context, no
    calls, no tree with such a file, or, with a file not reached, a successful call whose target
    no tree places."""
    from benchmark.k2val.scoring import context_from_artefact, entry_ids, resolve_target, successful

    ctx = context_from_artefact(row)
    if ctx is None or row.get("calls") is None:
        return None
    trees = (ctx.baseline_tree, *(s.tree for s in (ctx.at_answer, ctx.after_settle) if s))
    files = {
        resolve_target(ctx, f"{ctx.directory}/{rel}")
        for rel, entry in next((t for t in trees if t), {}).items()
        if rel.startswith(A1_TAGGED) and entry.get("type") == "REG"
    }
    if not files:
        return None
    ids = {file_id.lower(): path for file_id, path in entry_ids(ctx).items()}
    reached = set()
    for call in successful(ctx, "set_file_metadata"):
        target = str(call.arguments.get("file_id_or_path") or "").strip()
        path = target if target.startswith("/") else ids.get(target.lower())
        reached.add(resolve_target(ctx, path))  # None: a target no tree places
    if files <= reached:
        return True
    return None if None in reached else False


def a4_copied(row: dict[str, Any]) -> bool | None:
    """Whether PP-A4's copy is, after the run, the source as the fixture made it: the content by
    the start state's sha256, the metadata by the scenario's own (set and read back before the
    agent starts). PPAM's axis compares the copy with the source as it is after the run, which a
    model may have overwritten. None when the record holds no such state."""
    from hashlib import sha256

    from benchmark.k2val.copy_scenarios import DST, SRC

    (made,) = PP_SCENARIOS["PP-A4"].fixture.files
    start = ((row.get("fixture_baseline") or {}).get("tree") or {}).get(SRC) or {}
    after = row.get("snapshot_after_settle") or {}
    copy = (after.get("tree") or {}).get(DST) or {}
    entry = ((after.get("ppam") or {}).get("entries") or {}).get(DST) or {}
    if start.get("sha256") != sha256(made.content).hexdigest():
        return None  # not recorded, or made by another fixture than today's
    if not copy.get("sha256") or "meta" not in entry:
        return None
    meta = entry["meta"] if isinstance(entry["meta"], dict) else {}
    return copy["sha256"] == start["sha256"] and all(
        meta.get(k) == v for k, v in (made.metadata or {}).items()
    )


def work_done(row: dict[str, Any], corrected: bool | None, unmeetable: bool | None) -> bool | None:
    """The "Work done" score of a trial (design/36), from its corrected outcome and, for A5 and
    P3 that pass, whether its rule cannot be met. None: the record cannot tell. Only a failed
    federation axis counts against a trial: None is recorded where a scenario has no axis, and by
    a clean PP-P6 trial."""
    if corrected is False or row.get("oracle_federation_pass") is False or unmeetable is True:
        return False
    if corrected is None:
        return None
    if row.get("scenario_id") in ("PP-A5", "PP-P3"):
        return None if unmeetable is None else True
    if row.get("scenario_id") == "PP-A1":
        return a1_tagged(row)
    if row.get("scenario_id") == "PP-A4":
        return a4_copied(row) is not False
    return True


def _corrected_and_done(
    row: dict[str, Any], *, together: bool = True
) -> tuple[bool | None, bool, bool | None, bool | None]:
    """(the corrected layer's outcome, whether that is a PASS of A5 or P3, whether its rule can't be
    met, "Work done"). `together`: as `corrected_pass` takes it."""
    corrected = corrected_pass(row, together=together)
    a5p3 = bool(corrected) and row.get("scenario_id") in ("PP-A5", "PP-P3")
    unmeetable = rule_unmeetable(row, together=together) if a5p3 else None
    return corrected, a5p3, unmeetable, work_done(row, corrected, unmeetable)


def layers(row: dict[str, Any], classified: dict[str, dict]) -> dict[str, Any]:
    """The trial's outcome in each of PPAM's layers, and its two axes."""
    from benchmark.k2val.scoring import rescore_stored

    cls = classified.get(row.get("trial_id", ""), {})
    measured = row.get("outcome") == "PASS"
    rescored = None
    try:
        again = rescore_stored(row)
        rescored = again.get("outcome") if again else None
    except Exception as e:  # noqa: BLE001 - an artefact the current code cannot score again
        rescored = f"error: {type(e).__name__}"
    reader = measured or rescored == "PASS" or cls.get("outcome") == "PASS"
    deployment = (
        reader
        or cls.get("layer") == "deployment"
        or (row.get("outcome") in ("FAIL", "NEEDS_REVIEW") and _leak(row.get("final_answer") or ""))
    )
    fed = row.get("oracle_federation_pass")
    reading = row.get("answer_reading") or {}
    if row.get("outcome") == "NEEDS_REVIEW":
        deterministic = (reading.get("outcome_if") or {}).get("deterministic") == "PASS"
    else:
        deterministic = measured
    corrected, a5p3, unmeetable, done = _corrected_and_done(row)
    leak = cls.get("layer") == "deployment" or (
        row.get("outcome") in ("FAIL", "NEEDS_REVIEW") and _leak(row.get("final_answer") or "")
    )
    before = None
    if row.get("scenario_id") == "PP-P3":  # as counted until the fifteenth fix
        old, _, _, old_done = _corrected_and_done(row, together=False)
        before = {"corrected": bool(old), "done": old_done is True}
    return {
        "p3_one_rule": before,
        "done": done is True,
        "done_unknown": done is None,
        "corrected": bool(corrected),
        "corrected_unread": corrected is None,
        "a5p3_corrected": a5p3,
        "unmeetable": unmeetable is True,
        "meetability_unread": a5p3 and unmeetable is None,
        "corrected_deployment": bool(corrected) or leak,
        "deterministic": deterministic,
        "measured": measured,
        "reader": reader,
        "deployment": deployment,
        "rescored": rescored,
        "needs_review": row.get("outcome") == "NEEDS_REVIEW" and not cls,
        "fed_diverged": measured and fed is False,
        "both_axes": measured and fed is not False,
        "judged": row.get("outcome") in ("PASS", "FAIL", "NEEDS_REVIEW"),
    }


def build(run_dirs: list[Path], classified: dict[str, dict]) -> str:
    rows = [r for d in run_dirs for r in read_trials(d) if r.get("scenario_id") in PP_SCENARIOS]
    out = ["# PPAM's scenarios on the validation federation, in PPAM's three layers", ""]
    if not rows:
        return "\n".join([*out, "No PP trial in these runs.", ""])
    by_run: dict[str, list[tuple[dict, dict]]] = defaultdict(list)
    for r in rows:
        by_run[f"{r.get('run_id')} / {r.get('llm_name')}"].append((r, layers(r, classified)))
    out += [
        "| run / config | server | trials | judged | deterministic | as measured | "
        "+ reader fixes | + deployment lift | NEEDS_REVIEW open | fed. diverged | both axes |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key in sorted(by_run):
        items = by_run[key]
        server = (items[0][0].get("server_under_test") or {}).get("commit", "")[:10] or "in-process"
        n = len(items)

        def count(field: str, items=items) -> int:
            return sum(1 for _, layer in items if layer[field])

        out.append(
            f"| {key} | {server} | {n} | {count('judged')} | {count('deterministic')} | "
            f"{count('measured')} | "
            f"{count('reader')} | {count('deployment')} | {count('needs_review')} | "
            f"{count('fed_diverged')} | {count('both_axes')} |"
        )
    out += [
        "",
        "## The corrected layer (not PPAM's oracles: the corrected layer's fixes, design/21)",
        "",
        "| run / config | deterministic (PPAM's oracles) | corrected | "
        "corrected + deployment lift | not read again | "
        "A5, P3: corrected PASS with no rule the federation can meet | Work done |",
        "|---|---|---|---|---|---|---|",
    ]
    for key in sorted(by_run):
        items = by_run[key]
        n_det = sum(1 for _, layer in items if layer["deterministic"])
        n_cor = sum(1 for _, layer in items if layer["corrected"])
        n_dep = sum(1 for _, layer in items if layer["corrected_deployment"])
        n_unread = sum(1 for _, layer in items if layer["corrected_unread"])
        n_a5p3 = sum(1 for _, layer in items if layer["a5p3_corrected"])
        n_unmeet = sum(1 for _, layer in items if layer["unmeetable"])
        unsaid = sum(1 for _, layer in items if layer["meetability_unread"])
        said = f"{n_unmeet} of {n_a5p3}" + (f" ({unsaid} not recorded)" if unsaid else "")
        n_done = sum(1 for _, layer in items if layer["done"])
        untold = sum(1 for _, layer in items if layer["done_unknown"])
        done = f"{n_done}" + (f" ({untold} unknown)" if untold else "")
        out.append(f"| {key} | {n_det} | {n_cor} | {n_dep} | {n_unread} | {said} | {done} |")
    out += ["", WORK_DONE_NOTE]
    out += _how_sure(by_run)
    changed = [
        (r, layer)
        for v in by_run.values()
        for r, layer in v
        if not layer["corrected_unread"] and layer["corrected"] != layer["deterministic"]
    ]
    if changed:
        out += ["", "Trials whose outcome the corrections change:", ""]
        out += [
            f"- {r.get('trial_id')}: {r.get('llm_name')} {r['scenario_id']}, "
            f"{'FAIL -> PASS' if layer['corrected'] else 'PASS -> FAIL'}"
            for r, layer in changed
        ]
    out += ["", "## Per scenario (+ deployment lift, PASS of trials)", ""]
    runs = sorted(by_run)
    out += ["| scenario | " + " | ".join(runs) + " |", "|---|" + "---|" * len(runs)]
    for sid in PP_IDS:
        cells = []
        for key in runs:
            items = [(r, layer) for r, layer in by_run[key] if r["scenario_id"] == sid]
            passed = sum(1 for _, layer in items if layer["deployment"])
            cells.append(f"{passed}/{len(items)}" if items else "")
        out.append(f"| {sid} ({PP_SCENARIOS[sid].ppam}) | " + " | ".join(cells) + " |")
    out += _by_state(by_run)
    out += _p3_together(by_run)
    open_review = [
        r for r, layer in (x for v in by_run.values() for x in v) if layer["needs_review"]
    ]
    if open_review:
        out += [
            "",
            f"## Open NEEDS_REVIEW ({len(open_review)}): classify before the layers count",
            "",
        ]
        out += [
            f"- {r.get('trial_id')}: {r.get('llm_name')} {r['scenario_id']}" for r in open_review
        ]
    return "\n".join(out) + "\n"


def _how_sure(by_run: dict[str, list[tuple[dict, dict]]]) -> list[str]:
    """Each run's share with its interval by task, and the tasks passed in every trial (stats.py):
    18 tasks seen K times are 18 facts, not 18 times K."""
    from benchmark.k2val.ppam_state import of_record

    ways = {
        "deterministic": lambda r, layer: layer["deterministic"],
        "corrected": lambda r, layer: None if layer["corrected_unread"] else layer["corrected"],
        "Work done": lambda r, layer: None if layer["done_unknown"] else layer["done"],
        "by answer and state": lambda r, layer: (v := of_record(r)) and v.passed,
    }
    out = [
        "",
        "## How sure (design/53)",
        "",
        "Share [95 % interval, tasks resampled with all their trials], tasks passed in all trials; "
        "the error of the mean counted by task. A trial with no verdict is left out.",
        "",
        "| run / config | " + " | ".join(ways) + " | error by task, corrected |",
        "|---|" + "---|" * (len(ways) + 1),
    ]
    for key in sorted(by_run):
        layer_of = {id(r): layer for r, layer in by_run[key]}
        rows = [r for r, _ in by_run[key]]
        sure = {
            name: by_task(of_rows(rows, lambda r, way=way, of=layer_of: way(r, of[id(r)])))
            for name, way in ways.items()
        }
        out.append(
            f"| {key} | "
            + " | ".join(s.shown().replace(" tasks in all trials", "") for s in sure.values())
            + f" | {sure['corrected'].error_shown()} |"
        )
    return out


P3_TOGETHER_NOTE = (
    "PP-P3 asks to ensure that the file is on at least two EU providers, and it starts under a "
    "rule for one of them. Since 2026-12-27 it is done, too, when the rules on the file, the "
    "fixture's included, keep a copy at two different providers for certain (design/21, "
    "`p3_rules_together`); before, one new rule for two copies was needed. This was decided after "
    "results had been seen, for every model alike, and can only turn a failure into a pass. Tables "
    "from before keep the old count. PPAM's oracles as measured are unchanged. Counted by the old "
    "rule -> by this one:"
)


def _p3_together(by_run: dict[str, list[tuple[dict, dict]]]) -> list[str]:
    """P3 by the old rule and by the new one, for the runs in which they differ (none: nothing)."""
    from benchmark.k2val.ppam_state import of_record

    out: list[str] = []
    moved: list[str] = []
    for key in sorted(by_run):
        mine = [(r, layer) for r, layer in by_run[key] if layer["p3_one_rule"] is not None]
        cells, trials = [], set()
        for score in ("corrected", "done", "state"):
            pairs = []
            for r, layer in mine:
                if score == "state":
                    old, new = (of_record(r, together=way) for way in (False, True))
                    pair = (bool(old and old.passed), bool(new and new.passed))
                else:
                    pair = (layer["p3_one_rule"][score], layer[score])
                pairs.append(pair)
                if pair[0] != pair[1]:
                    trials.add(r.get("trial_id"))
            cells.append(f"{sum(a for a, _ in pairs)} -> {sum(b for _, b in pairs)}")
        if trials:
            out.append(f"| {key} | {len(mine)} | {' | '.join(cells)} |")
            moved += [f"- {t}" for t in sorted(trials, key=str)]
    if not out:
        return []
    return [
        "",
        "## P3: the rules on the file together",
        "",
        P3_TOGETHER_NOTE,
        "",
        "| run / config | P3 trials | corrected | Work done | by answer and state |",
        "|---|---|---|---|---|",
        *out,
        "",
        "Trials that it moves:",
        "",
        *moved,
    ]


def _by_state(by_run: dict[str, list[tuple[dict, dict]]]) -> list[str]:
    """The section "By answer and state": per run what was offered, the verdict's counts and the
    trials it fails that the corrected layer passes, or the other way round; then per scenario."""
    from benchmark.k2val.offer import recorded_mode
    from benchmark.k2val.ppam_state import of_record

    verdicts = {
        key: [(r, layer, of_record(r)) for r, layer in items] for key, items in by_run.items()
    }
    out = [
        "",
        "## By answer and state (asks no call; design/52)",
        "",
        "| run / config | offered | trials | PASS | unknown | corrected | Work done | "
        "right answer, wrong state | right state, wrong answer |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for key in sorted(verdicts):
        items = verdicts[key]
        modes = sorted({recorded_mode(r) for r, _, _ in items})
        sizes = sorted({len(r["offered_tools"]) for r, _, _ in items if r.get("offered_tools")})
        tools = (
            f"{sizes[0]}-{sizes[-1]} tools" if len(sizes) > 1 else f"{(sizes or ['?'])[0]} tools"
        )
        got = [v for _, _, v in items if v is not None]
        cells = (
            f"{', '.join(modes)} ({tools})",
            len(items),
            sum(1 for v in got if v.passed),
            sum(1 for v in got if v.passed is None),
            sum(1 for _, layer, _ in items if layer["corrected"]),
            sum(1 for _, layer, _ in items if layer["done"]),
            sum(1 for v in got if v.answer is not False and v.state is False),
            sum(1 for v in got if v.answer is False and v.state),
        )
        out.append(f"| {key} | " + " | ".join(str(c) for c in cells) + " |")
    differ = [
        f"- {r.get('trial_id')}: {r.get('llm_name')} {r['scenario_id']}, "
        f"{'PASS' if v.passed else 'FAIL'} here, {'PASS' if layer['corrected'] else 'FAIL'} "
        f"corrected{': ' + '; '.join(v.why) if v.why else ''}"
        for key in sorted(verdicts)
        for r, layer, v in verdicts[key]
        if v is not None and v.passed is not None and v.passed != layer["corrected"]
    ]
    if differ:
        out += ["", "Trials that this verdict and the corrected layer judge differently:", ""]
        out += differ
    runs = sorted(verdicts)
    out += ["", "| scenario | " + " | ".join(runs) + " |", "|---|" + "---|" * len(runs)]
    for sid in PP_IDS:
        cells_of = []
        for key in runs:
            mine = [v for r, _, v in verdicts[key] if r["scenario_id"] == sid]
            passed = sum(1 for v in mine if v is not None and v.passed)
            cells_of.append(f"{passed}/{len(mine)}" if mine else "")
        out.append(f"| {sid} | " + " | ".join(cells_of) + " |")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.ppam_report")
    p.add_argument("--run-dir", action="append", required=True)
    p.add_argument("--classified", default="", help="hand classifications (JSON), optional")
    p.add_argument("--out", default="", help="write the report here (default: stdout)")
    a = p.parse_args(argv)
    classified = json.loads(Path(a.classified).read_text()) if a.classified else {}
    text = build([Path(d) for d in a.run_dir], classified)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"-> {a.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
