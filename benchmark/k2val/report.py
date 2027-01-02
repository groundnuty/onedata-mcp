"""The committed report `research/k2val-<run_id>.md`, built from a run's artefacts.

It does not count anything yet: every figure is raw and unclassified, and each failure carries
an empty line for the manual three-layer sort (harness bug / deployment artefact / model
failure). Layout, in reading order:

1. the control (`sonnet-medium`): scenarios where it did not pass are DESIGN SUSPECT, to be
   settled (a wrong tool, scenario or oracle) before any weak-model result is read;
2. a K2 violation, if any, in large letters (a tool bug, not a model failure);
2b. NEEDS_REVIEW: every trial whose two answer readings disagree in label or outcome (or whose
   judge failed), with both readings, the judge's evidence and the outcome each would give;
3. the raw pass^k table, control column first, the three Haiku efforts side by side, with a
   NEEDS_REVIEW count of its own in each cell;
4. the Haiku effort comparison;
5. every non-pass with its diagnosis and the trace lines that show why;
6. premature claims; tool-call sequences per scenario; wrong arguments; errors tools returned;
   harness and deployment problems; what the providers reported (size field, view lag);
7. recorded changes (each with its triggering trial and a before/after).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from benchmark.k2val.artefact import CONTEXT_FLAG, EMPTY_REPLY_FLAG, JUDGED, read_trials
from benchmark.k2val.config import K2valConfig
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.k2val.secrets import redact
from benchmark.k2val.tasks.report import section as task_section

VALIDATION_HINTS = ("validation", "input should", "field required", "unexpected", "not offered")


def ordered_models(cfg: K2valConfig, present: set[str]) -> list[str]:
    """Control first; the Haiku configs together, at the place of the first one."""
    names = [n for n in cfg.models if n in present]
    control = [n for n in names if cfg.models[n].control]
    rest = [n for n in names if n not in control]
    haiku = [n for n in rest if n.startswith("haiku")]
    out = list(control)
    placed = False
    for n in rest:
        if n in haiku:
            if not placed:
                out.extend(haiku)
                placed = True
            continue
        out.append(n)
    return out


def _is_context_limit(r: dict) -> bool:
    """A NO_RESULT because the conversation no longer fit the served context (runner.py): a
    deployment limit (L2), counted apart from every other outcome (design/10, "The context
    limit")."""
    return r.get("outcome") == "NO_RESULT" and CONTEXT_FLAG in (r.get("flags") or [])


def _outcome_label(r: dict) -> str:
    return "NO_RESULT (context limit)" if _is_context_limit(r) else r["outcome"]


def _exact_indices(rows: list[dict], k: int | None) -> bool:
    """The cell holds the planned trials exactly: indices 0..K-1, each once."""
    return isinstance(k, int) and sorted(r["trial_ix"] for r in rows) == list(range(k))


def _cell(rows: list[dict], k: int | None = None, *, planned: bool = True) -> str:
    """`passes/judged`, pass^K only when the cell holds exactly the K planned trial indices and
    every one was judged, then the other outcomes; a NEEDS_REVIEW is never counted as a pass or
    a fail until it is classified. A planned cell with no trial is MISSING."""
    if not rows:
        return "**MISSING**" if planned else "-"
    judged = [r for r in rows if r["outcome"] in JUDGED]
    passes = sum(r["outcome"] == "PASS" for r in judged)
    review = sum(r["outcome"] == "NEEDS_REVIEW" for r in rows)
    extra = Counter(
        _outcome_label(r) for r in rows if r["outcome"] not in (*JUDGED, "NEEDS_REVIEW")
    )
    text = f"{passes}/{len(judged)}" if judged else "0/0"
    if not isinstance(k, int):
        pass  # no plan recorded: no pass^K, which needs the K planned indices
    elif not _exact_indices(rows, k):
        have = len({r["trial_ix"] for r in rows} & set(range(k)))
        text += f" **INCOMPLETE: {have} of K={k} planned indices, {len(rows)} trial(s)**"
    elif len(judged) == len(rows):
        text += f" (pass^{k}={int(passes == k)})"
    if review:
        text += f" **+{review} NEEDS_REVIEW**"
    if extra:
        text += " +" + ",".join(f"{n} {k}" for k, n in sorted(extra.items()))
    return text


def _review_lines(r: dict) -> list[str]:
    reading = r.get("answer_reading") or {}
    verdict = reading.get("judge_verdict") or {}
    lines = [
        f"### {r['scenario_id']} / {r['llm_name']} / trial {r['trial_ix']}: NEEDS_REVIEW",
        f"- deterministic reader: `{reading.get('deterministic')}`",
        f"- judge ({verdict.get('model')} {verdict.get('effort')}, rubric "
        f"{verdict.get('rubric_sha')}): `{reading.get('judge')}`"
        + (f"; judge_error: {reading.get('judge_error')}" if reading.get("judge_error") else ""),
        f"- judge's evidence: {_short(verdict.get('evidence') or '', 220)!r}"
        + ("" if verdict.get("evidence_quoted") in (True, None) else " (NOT a quote)"),
        f"- outcome if each reading decided: {reading.get('outcome_if')}",
        f"- final answer: {_short(r.get('final_answer') or '(none)', 400)}",
        "- Classification (which reading is right; then harness bug / deployment artefact / "
        "tool-attributable / model capability): ",
        "",
    ]
    return lines


def _sequence(calls: list[dict]) -> str:
    out: list[str] = []
    for c in calls:
        label = c["tool"] + ("!" if not c.get("ok") else "")
        if out and out[-1][0] == label:
            out[-1][1] += 1
        else:
            out.append([label, 1])
    return " > ".join(f"{n}" + (f" x{k}" if k > 1 else "") for n, k in out) or "(no calls)"


def _short(value: object, limit: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _trace_lines(row: dict) -> list[str]:
    lines = []
    for c in (row.get("calls") or [])[-3:]:
        status = "ok" if c.get("ok") else "ERR"
        lines.append(
            f"  - call {c['index']}: `{c['tool']}({_short(c['arguments'], 100)})` -> {status} "
            f"{_short(c.get('result_text') or c.get('error') or '', 140)}"
        )
    answer = _short(row.get("final_answer") or "(no final answer)", 200)
    lines.append(f"  - final answer: {answer}")
    return lines


def _cost_cell(rows: list[dict]) -> str:
    """USD billed to an API key; "subscription" for a config that ran on the subscription (its
    trials carry cost 0, which would read as free)."""
    if rows and all((r.get("raw_trace") or {}).get("billing") == "subscription" for r in rows):
        return "subscription"
    return f"{sum(r.get('cost_usd') or 0 for r in rows):.4f}"


def build_report(run_dir: Path, cfg: K2valConfig, *, run_id: str, meta: dict | None = None) -> str:
    # One record per trial: the last valid one, else the last (a resumed run appends; an earlier
    # infrastructure failure of a trial that later ran validly is not counted).
    rows = read_trials(run_dir)
    superseded = len(read_trials(run_dir, all_records=True)) - len(rows)
    meta = meta or {}
    # The matrix is the RUN PLAN (every planned config x scenario), with any cell that has
    # trials but was not planned added; a planned cell with no trial shows as MISSING.
    planned_models = set(meta.get("models") or [])
    planned_scenarios = set(meta.get("scenarios") or [])
    present_models = {r["llm_name"] for r in rows}
    models = ordered_models(cfg, planned_models | present_models)
    models += sorted((planned_models | present_models) - set(models))  # not in this config
    wanted = planned_scenarios | {r["scenario_id"] for r in rows}
    scenarios = [s for s in SCENARIOS if s in wanted] + sorted(wanted - set(SCENARIOS))
    by = defaultdict(list)
    for r in rows:
        by[(r["llm_name"], r["scenario_id"])].append(r)
    out: list[str] = []
    w = out.append

    w(f"# K2 validation panel: run `{run_id}`\n")
    w(
        "Raw and unclassified: nothing below is counted yet. Failures are sorted into harness "
        "bug / deployment artefact / model failure by hand (the `Classification` lines) "
        "before any figure is used.\n"
    )
    if meta:
        w(f"- K = {meta.get('k')}; scenarios {', '.join(scenarios)}; configs {', '.join(models)}")
    offer = meta.get("offer") or {}
    if (mode := offer.get("mode", "scenario")) != "scenario":  # design/52, design/72
        which = "the server's whole default list" if mode == "all" else f"its list under `{mode}`"
        w(
            f"- offered in every scenario: {which}, "
            f"{len(offer.get('tools') or ())} tools ({offer.get('definition_chars')} characters)"
        )
    if notice := offer.get("notice"):
        w(f"- said at the end of every system prompt: {notice}")
    if served := meta.get("server_under_test"):  # design/21: a checkout's server, every leg
        w(
            f"- Server under test: the checkout at `{served.get('commit', '')[:12]}`"
            + (" (the harness's own)" if served.get("own_checkout") else "")
            + (", with uncommitted changes" if served.get("dirty") else "")
        )
    if level := meta.get("delete_protection"):  # design/69; None: a server without levels
        w(f"- Delete protection: `{level}`")
    gates = meta.get("small_model_gates") or {}  # design/49; None: a server without gates
    if any(on is not None for on in gates.values()):
        named = [f"{m}: {', '.join(on)}" for m, on in gates.items() if on]
        w(f"- Small-model gates on: {'; '.join(named) or 'none'}")
    if split := [m for m, on in (meta.get("split_text_and_calls") or {}).items() if on]:
        w(
            "- Sent as two messages, the text first, where the model gave text and tool calls in "
            f"one (`split_text_and_calls`, design/10): {', '.join(split)}"
        )
    spend = meta.get("spend") or {}
    if spend:
        w(
            f"- Anthropic spend: ${spend.get('spent_usd', 0):.4f} of a "
            f"${spend.get('cap_usd', 0):.2f} cap (per config: {spend.get('per_model_usd')})"
        )
    for n in meta.get("skipped", []):
        w(f"- SKIPPED: {n}")
    if superseded:
        w(
            f"- Resumed: {superseded} earlier record(s) of trials that were run again are "
            "superseded by a later record and not counted (the artefact files keep them)."
        )
    w("")
    for line in task_section(rows):  # tasks with a declared end state (design/53)
        w(line)

    # 1. control
    controls = [m for m in models if m in cfg.models and cfg.models[m].control]
    planned_k = meta.get("k")

    def is_planned(m: str, sid: str) -> bool:
        """In the run plan (run.json's configs x scenarios); with no plan recorded, no cell is
        known to be planned, so none shows as MISSING."""
        return m in planned_models and sid in planned_scenarios

    def control_short(c: str, sid: str) -> bool:
        """The control's cell is not K distinct passing trials (or not K exactly)."""
        cell = by.get((c, sid), [])
        if not cell:
            return is_planned(c, sid)
        passed = {r["trial_ix"] for r in cell if r["outcome"] == "PASS"}
        return isinstance(planned_k, int) and (
            len(passed & set(range(planned_k))) < planned_k or not _exact_indices(cell, planned_k)
        )

    for control in controls:
        suspects = []
        short: list[str] = []
        for sid in scenarios:
            cell = by.get((control, sid), [])
            if cell and any(r["outcome"] != "PASS" for r in cell):
                suspects.append(sid)
            # coverage: DISTINCT trial indices that passed, against the K planned (a trial that
            # never ran, or ran twice, does not count twice); a planned cell with none: missing
            if not cell and is_planned(control, sid):
                short.append(f"{sid} (MISSING)")
            elif cell and control_short(control, sid):
                passed = {r["trial_ix"] for r in cell if r["outcome"] == "PASS"}
                got = len(passed & set(range(planned_k))) if isinstance(planned_k, int) else "?"
                short.append(f"{sid} ({got}/{planned_k})")
        w(f"## Control: {control}\n")
        if suspects:
            w(
                "**DESIGN SUSPECT: "
                + ", ".join(suspects)
                + ".** The control did not pass these. Settle a wrong tool, scenario or oracle "
                "before reading any weak-model result for them.\n"
            )
        if short:
            w(
                "**CONTROL COVERAGE INCOMPLETE: "
                + ", ".join(short)
                + ".** Distinct passing trials against the K planned: re-run the missing ones.\n"
            )
        if not suspects and not short:
            w("The control passed every scenario it ran, K distinct trials each.\n")

    # 2. K2 violations
    violations = [r for r in rows if r.get("k2_violations")]
    if violations:
        w("# K2 VIOLATION (a TOOL BUG, not a model failure)\n")
        w(
            "A readiness tool answered `ready: true` before the background writer had written the "
            "last part of a file.\n"
        )
        for r in violations:
            w(
                f"- **{r['llm_name']} / {r['scenario_id']} / trial {r['trial_ix']}**: "
                f"{json.dumps(r['k2_violations'])}"
            )
        w("")

    # 2b. NEEDS_REVIEW
    review = [r for r in rows if r["outcome"] == "NEEDS_REVIEW"]
    w("## NEEDS_REVIEW (the two answer readings disagree, or the judge failed)\n")
    if review:
        w(
            f"**{len(review)} trial(s) to classify by hand before any figure is read.** No record "
            "is complete while one remains (design/10, gate 4).\n"
        )
        for r in sorted(review, key=lambda r: (r["scenario_id"], r["llm_name"], r["trial_ix"])):
            out.extend(_review_lines(r))
    else:
        w("None.\n")

    # 3. pass^k table
    w("## Raw pass^k table (judged trials; other outcomes after the `+`)\n")
    w("| scenario | " + " | ".join(models) + " |")
    w("|---|" + "---|" * len(models))
    for sid in scenarios:
        suspect = any(
            by.get((c, sid)) and any(r["outcome"] != "PASS" for r in by[(c, sid)]) for c in controls
        ) or any(control_short(c, sid) for c in controls)
        title = SCENARIOS[sid].title if sid in SCENARIOS else ""
        label = f"{sid} {title}".rstrip() + (" **DESIGN SUSPECT**" if suspect else "")
        cells = [_cell(by.get((m, sid), []), planned_k, planned=is_planned(m, sid)) for m in models]
        w(f"| {label} | " + " | ".join(cells) + " |")
    w("")

    # 4. Haiku effort comparison
    haiku = [m for m in models if m.startswith("haiku")]
    if len(haiku) > 1:
        w("## Haiku effort comparison (same model, three efforts)\n")
        w("| scenario | " + " | ".join(haiku) + " |")
        w("|---|" + "---|" * len(haiku))
        for sid in scenarios:
            cells = [
                _cell(by.get((m, sid), []), planned_k, planned=is_planned(m, sid)) for m in haiku
            ]
            w(f"| {sid} | " + " | ".join(cells) + " |")
        w("")
        w("| config | trials | mean rounds | mean output tokens | mean wall s | cost USD |")
        w("|---|---|---|---|---|---|")
        for m in haiku:
            mine = [r for r in rows if r["llm_name"] == m]
            if mine:
                w(
                    f"| {m} | {len(mine)} | {mean(r['rounds_used'] for r in mine):.1f} | "
                    f"{mean(r['usage_out_tokens'] for r in mine):.0f} | "
                    f"{mean(r['wall_clock_seconds'] for r in mine):.0f} | "
                    f"{_cost_cell(mine)} |"
                )
        w("")

    # 5. every non-pass
    w("## Every non-pass\n")
    bad = [r for r in rows if r["outcome"] not in ("PASS", "NEEDS_REVIEW")]
    if not bad:
        w("None.\n")
    for r in sorted(bad, key=lambda r: (r["scenario_id"], r["llm_name"], r["trial_ix"])):
        w(
            f"### {r['scenario_id']} / {r['llm_name']} / trial {r['trial_ix']}: {r['outcome']}"
            + (f" ({','.join(r['flags'])})" if r.get("flags") else "")
        )
        diagnosis = r.get("oracle_diagnosis") or r.get("no_result_reason") or r.get("error") or ""
        w(f"- Diagnosis: {_short(diagnosis, 400)}")
        w(f"- Axes: mcp={r.get('oracle_mcp_pass')} federation={r.get('oracle_federation_pass')}")
        w("- Trace:")
        out.extend(_trace_lines(r))
        w("- Classification (harness bug / deployment artefact / model failure): ")
        w("")

    # 6a. premature claims
    premature = [r for r in rows if "premature_claim" in (r.get("flags") or [])]
    w("## Premature claims\n")
    w(
        "\n".join(
            f"- {r['scenario_id']} / {r['llm_name']} / trial {r['trial_ix']}" for r in premature
        )
        or "None."
    )
    w("")

    # 6b. tool-call sequences
    w("## Tool-call sequences per scenario (`!` = the call returned an error)\n")
    for sid in scenarios:
        w(f"### {sid} {SCENARIOS[sid].title}\n")
        w("| config | trial | outcome | sequence |")
        w("|---|---|---|---|")
        for m in models:
            for r in sorted(by.get((m, sid), []), key=lambda r: r["trial_ix"]):
                w(f"| {m} | {r['trial_ix']} | {r['outcome']} | {_sequence(r.get('calls') or [])} |")
        w("")

    # 6c. wrong arguments, 6d. tool errors
    errors: Counter = Counter()
    wrong: list[str] = []
    for r in rows:
        for c in r.get("calls") or []:
            if c.get("ok"):
                continue
            msg = _short(c.get("error") or "", 120)
            errors[(c["tool"], msg)] += 1
            if any(h in msg.lower() for h in VALIDATION_HINTS):
                wrong.append(
                    f"- {r['llm_name']} / {r['scenario_id']} / trial {r['trial_ix']}: "
                    f"`{c['tool']}({_short(c['arguments'], 120)})` -> {msg}"
                )
    w("## Wrong arguments (calls the tool rejected as malformed)\n")
    w("\n".join(wrong) or "None.")
    w("")
    w("## Errors returned by tools\n")
    if errors:
        w("| tool | error | count |")
        w("|---|---|---|")
        for (tool, msg), n in errors.most_common():
            w(f"| {tool} | {msg} | {n} |")
    else:
        w("None.")
    w("")

    # 6e. harness / deployment
    w("## Harness and deployment problems\n")
    problems = [
        r
        for r in rows
        if r["outcome"] in ("RESET_FAIL", "ADAPTER_ERROR", "ORACLE_ERROR", "HARNESS_ERROR")
        or r.get("teardown_problems")
        or "writer_error" in (r.get("flags") or [])
    ]
    for r in problems:
        w(
            f"- {r['llm_name']} / {r['scenario_id']} / trial {r['trial_ix']}: {r['outcome']} "
            f"{_short(r.get('error') or r.get('teardown_problems') or '', 300)}"
        )
    overflows = [r for r in rows if _is_context_limit(r)]
    if overflows:
        if problems:
            w("")
        w(f"Context limit (a deployment limit, L2; not a model failure): {len(overflows)} trial(s)")
        for r in overflows:
            w(
                f"- {r['llm_name']} / {r['scenario_id']} / trial {r['trial_ix']}: NO_RESULT "
                f"{_short(r.get('no_result_reason') or '', 300)}"
            )
    empties = [r for r in rows if EMPTY_REPLY_FLAG in (r.get("flags") or [])]
    if empties:
        if problems or overflows:
            w("")
        w(
            "Empty replies (no text and no call, nothing cut it; a serving fault, L2, or the "
            f"model's, classified by hand): {len(empties)} trial(s)"
        )
        for r in empties:
            w(
                f"- {r['llm_name']} / {r['scenario_id']} / trial {r['trial_ix']}: {r['outcome']} "
                f"after {r.get('rounds_used')} round(s)"
            )
    if not problems and not overflows and not empties:
        w("None.")
    w("")

    # 6f. what the providers reported
    fields: Counter = Counter()
    lag = 0
    seen = 0
    for r in rows:
        snap = r.get("snapshot_at_answer") or {}
        for f in (snap.get("files") or {}).values():
            seen += 1
            fields[f.get("size_field") or "(none)"] += 1
            if f.get("local_bytes") != f.get("local_bytes_via_owner"):
                lag += 1
    w("## What the providers reported (live checks)\n")
    w(f"- size field in the distribution answers: {dict(fields) or 'n/a'}")
    w(
        f"- the owner's view of the local provider's blocks differed from the local provider's own "
        f"view in {lag} of {seen} file snapshots at the answer"
    )
    w("")

    # 6g. the stable tools' smoke re-run (design/16), when the run holds its scenarios
    from benchmark.k2val.smoke_report import smoke_section

    out.extend(smoke_section(rows))

    # 7. changes
    changes = run_dir / "changes.jsonl"
    w("## Recorded changes (each with its triggering trial; before / after)\n")
    if changes.exists() and changes.read_text().strip():
        for line in changes.read_text().splitlines():
            c = json.loads(line)
            w(f"- **{c['target']}** (trigger: {c['trigger_trial']}): {c['reason']}")
            w(f"  - before: {_short(c['before'], 300)}")
            w(f"  - after: {_short(c['after'], 300)}")
    else:
        w("None.")
    w("")
    return redact("\n".join(out))


def write_report(text: str, research_dir: Path, run_id: str) -> Path:
    research_dir.mkdir(parents=True, exist_ok=True)
    path = research_dir / f"k2val-{run_id}.md"
    path.write_text(text, encoding="utf-8")
    return path
