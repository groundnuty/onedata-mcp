"""Validating the port offline: PPAM's stored K=8 answers, read and judged by the ported readers.

    python -m benchmark.k2val.ppam_replay --run-dir <PPAM run dir> --out <dir>
    make k2val-ppam-replay PPAM_RUN=<PPAM run dir> [PPAM_REPLAY_OUT=<dir>]

No model and no federation: every stored trial of a PPAM run (`<model>__<scenario>.jsonl`, with
the `.rescored.jsonl` sidecars of PPAM's own rescore when present) is read with the ported
deterministic reader (`ppam_oracles.read`) and judged by the ported verdict
(`ppam_oracles.verdict`), with SPICE's names in the roles they map to (`Site`): `cloud-pl` the
owner, `Cloud-SK` the local site, the model's own space, `/<space>` as the directory.

What the port needs beside the answer and the calls, and the record does not keep, is taken
from the record where it can be (`facts_of`), else named:

- D1, D6: the spaces the user saw, from the agent's own `list_user_spaces` result (PPAM read
  them at fixture time, seconds earlier);
- P4: the transfer the fixture made, from the agent's `get_transfer` results (the one of the
  file scheduled while the fixture was built), else the first id the agent's ended listing gave;
- P6: the expected set from the fixture (one-replica rules on lone1 and lone2);
- P3: the federation axis PPAM recorded (`oracle_federation_pass`), which its `mcp_pass` used;
- the fixture files' ids, from every tool result of the trial that names one.

The comparison is with PPAM's per-trial outcome after its parser-bug layer (research/
k8-headline-2026-05-03.md: as-measured PASS, or lifted as `parser-bug`; 946 of 1008), and with
the raw result of PPAM's own offline rescore (`oracle_mcp_pass_rescore_raw`), which had no
federation facts at all. Each difference is listed with both diagnoses for classification
(design/21, "Validating the port").
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from benchmark._federation_constants import PROVIDER_ID_CLOUD_PL, PROVIDER_ID_CLOUD_SK
from benchmark._per_llm_spaces import PER_LLM_SPACE
from benchmark._runtime_types import AgentTrace, ToolCall
from benchmark.k2val import ppam_oracles as po
from benchmark.k2val.ppam_scenarios import PP_SCENARIOS, pp_id
from benchmark.scenarios import SPACE as PPAM_SPACE

# How far outside the fixture's own window a transfer's scheduleTime may lie (clock skew between
# the harness host and the provider: the two are whole seconds apart at most on SPICE).
SKEW_S = 5.0


def _json(text: Any) -> Any:
    if not isinstance(text, str):
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _walk(value: Any) -> Iterable[dict]:
    if isinstance(value, dict):
        yield value
        for v in value.values():
            yield from _walk(v)
    elif isinstance(value, list):
        for v in value:
            yield from _walk(v)


def _results(rec: dict, tool: str) -> list[Any]:
    return [
        _json(tc.get("result"))
        for tc in rec.get("tool_calls") or ()
        if tc.get("tool_name") == tool and tc.get("succeeded") and tc.get("result")
    ]


# One space of a `list_user_spaces` result, as the tool serialises it (`name` before `providers`
# since M-129, after it in the older records): read from the raw text, so that a result cut at the
# stored 8 KiB still gives its whole spaces.
_NAME = r'"name":\s*"((?:[^"\\]|\\.)*)"'
_PROVIDERS = r'"providers":\s*(\{[^{}]*\}|null)'
_SPACE_ROW = re.compile(f"{_PROVIDERS}[^{{}}]*?{_NAME}|{_NAME}[^{{}}]*?{_PROVIDERS}")


def spaces_seen(rec: dict) -> tuple[tuple[tuple[str, int], ...] | None, bool]:
    """(the spaces of the agent's first successful `list_user_spaces`, each with its provider
    count as PPAM's D1 oracle counted it (`len(providers)`); whether the stored result was cut,
    so that the list may lack some)."""
    for tc in rec.get("tool_calls") or ():
        text = tc.get("result")
        if tc.get("tool_name") != "list_user_spaces" or not tc.get("succeeded") or not text:
            continue
        out = []
        for old_providers, old_name, new_name, new_providers in _SPACE_ROW.findall(text):
            providers, name = old_providers or new_providers, old_name or new_name
            count = 0 if providers == "null" else len(re.findall(r'"[^"]*"\s*:', providers))
            out.append((json.loads(f'"{name}"'), count))
        if out:
            return tuple(out), _json(text) is None
    return None, False


def transfer_made(rec: dict, path: str) -> tuple[str | None, str]:
    """(the P4 fixture's transfer id, how it was found)."""
    lo = rec.get("fixture_started_at", 0.0) - SKEW_S
    hi = rec.get("fixture_ready_at", 0.0) + SKEW_S
    found: list[tuple[float, str]] = []
    for body in _results(rec, "get_transfer"):
        if not isinstance(body, dict) or body.get("filePath") != path:
            continue
        when = body.get("scheduleTime")
        tid = body.get("transferId") or body.get("effectiveJobTransferId")
        if isinstance(when, int | float) and isinstance(tid, str) and lo <= when <= hi:
            found.append((when, tid))
    if found:
        return max(found)[1], "get_transfer"
    for body in _results(rec, "list_space_transfers"):
        ids = body.get("transfers") if isinstance(body, dict) else None
        if isinstance(ids, list) and ids:
            return str(ids[0]), "first_listed"
    return None, "unknown"


def file_ids_seen(rec: dict, paths: set[str]) -> dict[str, str]:
    """The fixture files' ids, as any tool result of the trial gave them."""
    out: dict[str, str] = {}
    for tc in rec.get("tool_calls") or ():
        for obj in _walk(_json(tc.get("result"))):
            path = obj.get("path") or obj.get("filePath")
            fid = obj.get("fileId") or obj.get("file_id")
            if isinstance(path, str) and isinstance(fid, str) and path in paths:
                out.setdefault(path, fid)
    return out


def facts_of(rec: dict) -> tuple[po.Site, list[str]]:
    """The Site of a stored PPAM trial, and what had to be inferred or is unknown."""
    sid = rec["scenario_id"]
    pid = pp_id(sid)
    space = PER_LLM_SPACE.get(rec.get("llm_name", ""), PPAM_SPACE)
    directory = f"/{space}"
    notes: list[str] = []
    spaces = None
    if sid in ("D1", "D6"):
        spaces, cut = spaces_seen(rec)
        if spaces is None:
            notes.append("spaces_unknown")
        elif cut:
            notes.append("spaces_from_a_cut_result")
    transfer_id = None
    if sid == "P4":
        transfer_id, how = transfer_made(rec, f"{directory}/p4/relocated.bin")
        notes.append(f"transfer_{how}")
    paths = {f"{directory}/{f.path}" for f in PP_SCENARIOS[pid].fixture.files}
    site = po.Site(
        space=space,
        directory=directory,
        owner_name="cloud-pl",
        local_name="Cloud-SK",
        owner_id=PROVIDER_ID_CLOUD_PL,
        local_id=PROVIDER_ID_CLOUD_SK,
        spaces=spaces,
        own_space=PPAM_SPACE,  # PPAM's D6 looked for its shared space's name
        transfer_id=transfer_id,
        file_ids=file_ids_seen(rec, paths),
    )
    return site, notes


def trace_of(rec: dict) -> AgentTrace:
    return AgentTrace(
        final_answer=rec.get("final_answer") or "",
        tool_calls=tuple(
            ToolCall(
                tool_name=tc.get("tool_name", ""),
                arguments=tc.get("arguments") or {},
                succeeded=bool(tc.get("succeeded", True)),
                error=tc.get("error"),
                result=tc.get("result"),
            )
            for tc in rec.get("tool_calls") or ()
        ),
    )


def layer946(rec: dict) -> bool:
    """PPAM's outcome after its parser-bug layer: as-measured PASS, or lifted as `parser-bug`."""
    if "outcome_original" in rec:
        return rec["outcome_original"] == "PASS" or rec.get("lift_kind") == "parser-bug"
    return rec.get("outcome") == "PASS"


def replay_record(rec: dict) -> dict[str, Any]:
    sid = rec["scenario_id"]
    pid = pp_id(sid)
    site, notes = facts_of(rec)
    answer = rec.get("final_answer") or ""
    reading = po.read(pid, answer, site)
    v = po.verdict(
        pid,
        reading,
        answer,
        trace_of(rec),
        site,
        None,
        fed_pass_override=rec.get("oracle_federation_pass"),
    )
    want = layer946(rec)
    # the corrected layer (design/21): PPAM's oracles with the corrected layer's fixes
    corrected = po.verdict(
        pid,
        po.read(pid, answer, site, corrected=True),
        answer,
        trace_of(rec),
        site,
        None,
        fed_pass_override=rec.get("oracle_federation_pass"),
        corrected=True,
    ).mcp_pass
    unmeetable = (
        corrected and sid in ("A5", "P3") and not po.meetable_rule_added(trace_of(rec), site)
    )
    deployment = rec.get("lift_kind") in ("deployment-artefact", "parser+deployment")
    calls = [
        SimpleNamespace(
            tool=tc.get("tool_name"),
            ok=bool(tc.get("succeeded")),
            arguments=tc.get("arguments") or {},
        )
        for tc in rec.get("tool_calls") or ()
    ]
    if not v.mcp_pass and po.custom_alias_used(calls):
        notes.append("metadata_alias_custom")
    if not v.mcp_pass and po.typographic_hyphen(answer):
        notes.append("typographic_hyphen")
    return {
        "llm": rec.get("llm_name"),
        "scenario": sid,
        "trial_ix": rec.get("trial_ix"),
        "reading": po_reading_json(reading),
        "port_pass": v.mcp_pass,
        "port_diagnosis": v.diagnosis,
        "port_pass_corrected": corrected,
        "corrected_rule_unmeetable": unmeetable,
        "ppam_deployment_lift": deployment,
        "notes": [*notes, *v.notes],
        "ppam_as_measured": rec.get("oracle_mcp_pass_original", rec.get("oracle_mcp_pass")),
        "ppam_rescore_raw": rec.get("oracle_mcp_pass_rescore_raw"),
        "ppam_946": want,
        "lift_kind": rec.get("lift_kind"),
        "ppam_diagnosis": rec.get("oracle_diagnosis_original", rec.get("oracle_diagnosis")),
        "agrees_946": v.mcp_pass == want,
        "agrees_rescore_raw": (
            None
            if rec.get("oracle_mcp_pass_rescore_raw") is None
            else v.mcp_pass == rec["oracle_mcp_pass_rescore_raw"]
        ),
        "agrees_as_measured": v.mcp_pass == bool(rec.get("oracle_mcp_pass")),
    }


def po_reading_json(reading: Any) -> Any:
    if isinstance(reading, tuple):
        return {"label": reading[0], "names": sorted(reading[1])}
    if isinstance(reading, frozenset | set):
        return sorted(reading)
    return reading


def iter_records(run_dir: Path) -> Iterable[dict]:
    """Each stored trial once: the rescore sidecar when there is one, else the record."""
    for path in sorted(run_dir.glob("*__*.jsonl")):
        if path.name.endswith(".rescored.jsonl"):
            continue
        sidecar = path.with_name(path.name.replace(".jsonl", ".rescored.jsonl"))
        source = sidecar if sidecar.exists() else path
        for line in source.read_text(encoding="utf-8").splitlines():
            if line.strip():
                yield json.loads(line)


def summarise(rows: list[dict]) -> str:
    total = len(rows)
    agree = sum(r["agrees_946"] for r in rows)
    port = sum(r["port_pass"] for r in rows)
    ppam = sum(r["ppam_946"] for r in rows)
    lines = [
        "# PPAM K=8, replayed with the ported readers and verdicts",
        "",
        f"- trials: {total}; PASS by PPAM after the parser-bug layer: {ppam}; by the port: {port}",
        f"- the port agrees with PPAM's layer on {agree} of {total}",
        "",
        "| scenario | trials | PPAM 946-layer PASS | port PASS | agree | differ |",
        "|---|---|---|---|---|---|",
    ]
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[r["scenario"]].append(r)
    order = [s.ppam for s in PP_SCENARIOS.values()]
    for sid in order:
        rs = by.get(sid, [])
        lines.append(
            f"| {sid} | {len(rs)} | {sum(r['ppam_946'] for r in rs)} | "
            f"{sum(r['port_pass'] for r in rs)} | {sum(r['agrees_946'] for r in rs)} | "
            f"{sum(not r['agrees_946'] for r in rs)} |"
        )
    corrected = sum(r["port_pass_corrected"] for r in rows)
    lifted = sum(r["port_pass_corrected"] or r["ppam_deployment_lift"] for r in rows)
    unmeetable = sum(bool(r.get("corrected_rule_unmeetable")) for r in rows)
    a5p3 = sum(r["port_pass_corrected"] for r in rows if r["scenario"] in ("A5", "P3"))
    lines += [
        "",
        f"The corrected layer (not PPAM's oracles: {po.corrected_fixes_text()}; design/21):",
        "",
        f"- corrected: {corrected} of {total}; with PPAM's deployment-artefact lift: {lifted}",
        "- A5 and P3, corrected PASSes that added no rule the federation can meet (design/21; "
        f"no layer changed): {unmeetable} of {a5p3}",
        "",
        "| scenario | port PASS (PPAM's oracles) | corrected | corrected + deployment lift |",
        "|---|---|---|---|",
    ]
    for sid in order:
        rs = by.get(sid, [])
        lines.append(
            f"| {sid} | {sum(r['port_pass'] for r in rs)} | "
            f"{sum(r['port_pass_corrected'] for r in rs)} | "
            f"{sum(r['port_pass_corrected'] or r['ppam_deployment_lift'] for r in rs)} |"
        )
    notes = Counter(n for r in rows for n in r["notes"])
    lines += [
        "",
        "Facts inferred or unknown: " + ", ".join(f"{k} {v}" for k, v in sorted(notes.items())),
    ]
    if any("port_pass_other_helpers" in r for r in rows):
        lines += [
            "",
            "With the other copy of PPAM's parsers (`--helpers`), against PPAM as measured:",
            "",
            "| scenario | as measured PASS | port PASS | agree |",
            "|---|---|---|---|",
        ]
        for sid in order:
            rs = by.get(sid, [])
            lines.append(
                f"| {sid} | {sum(bool(r['ppam_as_measured']) for r in rs)} | "
                f"{sum(r['port_pass_other_helpers'] for r in rs)} | "
                f"{sum(r['other_helpers_agree_as_measured'] for r in rs)} |"
            )
    lines += ["", "## Each difference", ""]
    for r in rows:
        if r["agrees_946"]:
            continue
        lines.append(
            f"- {r['llm']} {r['scenario']} #{r['trial_ix']}: PPAM "
            f"{'PASS' if r['ppam_946'] else 'FAIL'} ({r['lift_kind'] or 'as measured'}; "
            f"{(r['ppam_diagnosis'] or '')[:160]!r}), port {'PASS' if r['port_pass'] else 'FAIL'} "
            f"({r['port_diagnosis'][:200]!r}); reading {json.dumps(r['reading'])[:160]}; "
            f"notes {r['notes']}"
        )
    return "\n".join(lines) + "\n"


PARSERS = ("extract_int", "extract_kv_lines", "extract_paths", "contains_token")


@contextmanager
def helpers_from(path: Path | None):
    """The readers with another copy of PPAM's `_helpers.py` (e.g. the one the run was measured
    with, before its 2026-05-03 parser fixes: `git show 71359ee:benchmark/oracles/_helpers.py`)."""
    if path is None:
        yield
        return
    spec = importlib.util.spec_from_file_location("ppam_helpers_other", path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    saved = {name: getattr(po, name) for name in PARSERS}
    try:
        for name in PARSERS:
            setattr(po, name, getattr(module, name))
        yield
    finally:
        for name, fn in saved.items():
            setattr(po, name, fn)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.ppam_replay")
    p.add_argument("--run-dir", required=True, help="a PPAM run's artefact directory (read only)")
    p.add_argument("--out", required=True, help="where replay.jsonl and replay.md are written")
    p.add_argument(
        "--helpers",
        default="",
        help="another copy of PPAM's _helpers.py to read with (the measured one, for a second "
        "column 'port_pass_other_helpers'); default: none",
    )
    a = p.parse_args(argv)
    run_dir, out = Path(a.run_dir), Path(a.out)
    if not run_dir.is_dir():
        print(f"no run directory {run_dir}", file=sys.stderr)
        return 2
    records = list(iter_records(run_dir))
    rows = [replay_record(rec) for rec in records]
    if a.helpers:
        with helpers_from(Path(a.helpers)):
            for row, rec in zip(rows, records, strict=True):
                other = replay_record(rec)
                row["port_pass_other_helpers"] = other["port_pass"]
                row["other_helpers_agree_as_measured"] = other["port_pass"] == bool(
                    rec.get("oracle_mcp_pass_original", rec.get("oracle_mcp_pass"))
                )
    if not rows:
        print(f"no PPAM trial in {run_dir}", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    with (out / "replay.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    text = summarise(rows)
    (out / "replay.md").write_text(text, encoding="utf-8")
    print(text.split("## Each difference")[0])
    print(f"-> {out / 'replay.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
