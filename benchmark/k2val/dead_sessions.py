"""`make k2val-scan-dead-sessions`: the stored trials whose harness MCP session died.

design/10, "A lost MCP session". Before the fix, a trial whose client of the server under test
(`server_under_test.RemoteApp`, the API legs') lost its session was stored with whatever the model
then answered: every call after the loss failed, and the trial was scored, typically FAIL. Such a
trial is a harness fault (L1). This lists the stored records that carry the signature, read from
the calls' recorded errors only (an answer or a trace that quotes the words is not a match):

- `connect timeout`: a call answered "Timed out while waiting for response.", fastmcp's text for
  an httpx connect timeout, which ends the session;
- `not connected`: a call answered "Client is not connected …", fastmcp's text once the session
  has ended;
- `session closed`: a call answered "Server session was closed unexpectedly";
- `lost`: a record the fixed runner wrote (HARNESS_ERROR, flag `mcp_session_lost`).

Not a signature, but counted and named: a trial with a failed call whose recorded error is
empty. The pre-fix client's step timeout gave such an error (the GLM trial's first call), but so
can other exceptions; such a trial is read by hand.

It reads and never writes. A record with a scored outcome (one a resume keeps) stays as it is: it
is superseded only by a supplementary run, decided when its run is classified. A record already
an infrastructure outcome is run again by `--resume`. The output names run ids, file names and
trial ids, never a local path, and is dated (a run being written may gain records).

    python -m benchmark.k2val.dead_sessions --root <artefact root> [--run-id <run id> ...]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from benchmark.k2val.artefact import is_valid_outcome
from benchmark.k2val.server_under_test import SESSION_LOST_FLAG

CONNECT_TIMEOUT_TEXT = "Timed out while waiting for response."
NOT_CONNECTED_TEXT = "Client is not connected"
SESSION_CLOSED_TEXT = "Server session was closed unexpectedly"
ERROR_CHARS = 120  # of the ending call's error, in the output


def _error(call: dict) -> str | None:
    error = call.get("error")
    return None if call.get("ok") or error is None else str(error)


def _is_not_connected(error: str | None) -> bool:
    return error is not None and error.startswith(NOT_CONNECTED_TEXT)


def _ends_session(error: str | None) -> bool:
    return error is not None and (error == CONNECT_TIMEOUT_TEXT or SESSION_CLOSED_TEXT in error)


def signatures_of(row: dict) -> tuple[str, ...]:
    """Which of the signatures a stored trial record carries, in a fixed order."""
    errors = [_error(c) for c in row.get("calls") or () if isinstance(c, dict)]
    found = []
    if any(e == CONNECT_TIMEOUT_TEXT for e in errors):
        found.append("connect timeout")
    if any(_is_not_connected(e) for e in errors):
        found.append("not connected")
    if any(e is not None and SESSION_CLOSED_TEXT in e for e in errors):
        found.append("session closed")
    if row.get("outcome") == "HARNESS_ERROR" and SESSION_LOST_FLAG in (row.get("flags") or ()):
        found.append("lost")
    return tuple(found)


def ending_call(calls: Sequence[dict]) -> tuple[str, float, str] | None:
    """(tool, seconds, error) of the call that ended the session: the last failed call before
    the first "not connected" one, else the first call whose error ends a session."""
    calls = [c for c in calls if isinstance(c, dict)]
    first = next((i for i, c in enumerate(calls) if _is_not_connected(_error(c))), None)
    if first is not None:
        candidates = [c for c in calls[:first] if _error(c) is not None][-1:]
    else:
        candidates = [c for c in calls if _ends_session(_error(c))][:1]
    if not candidates:
        return None
    call = candidates[0]
    seconds = round(float(call.get("ended_at") or 0.0) - float(call.get("started_at") or 0.0), 3)
    return str(call.get("tool")), seconds, _error(call) or ""


@dataclass(frozen=True)
class DeadSession:
    """A stored trial whose harness MCP session died."""

    run_id: str
    file: str
    trial_id: str
    llm_name: str
    scenario_id: str
    trial_ix: Any
    outcome: str
    signatures: tuple[str, ...]
    not_connected: int  # calls answered "Client is not connected"
    ending_call: tuple[str, float, str] | None

    @property
    def scored(self) -> bool:
        """Its outcome is a result (a resume keeps it): only a supplementary run supersedes it."""
        return is_valid_outcome(self.outcome)


@dataclass(frozen=True)
class ScanResult:
    trials: list[DeadSession]
    records: int  # trial records read
    run_dirs: int  # directories holding them
    # (run id, file, trial id) of each record with a failed call whose error is empty
    empty_errors: list[tuple[str, str, str]]


def has_empty_error(row: dict) -> bool:
    return any(_error(c) == "" for c in row.get("calls") or () if isinstance(c, dict))


def _trial_rows(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("trial_id") and isinstance(row.get("calls"), list):
            rows.append(row)
    return rows


def scan(root: Path, run_ids: Sequence[str] | None = None) -> ScanResult:
    """Every trial record under `root` (each `*.jsonl`, recursively), or under `root/<run id>`
    for each of `run_ids`, and those whose session died, in file and line order."""
    dirs = [root / rid for rid in run_ids] if run_ids else [root]
    files = sorted({p for d in dirs for p in d.rglob("*.jsonl") if p.is_file()})
    trials: list[DeadSession] = []
    empty: list[tuple[str, str, str]] = []
    records = 0
    holding: set[Path] = set()
    for path in files:
        for row in _trial_rows(path):
            records += 1
            holding.add(path.parent)
            run_id = str(row.get("run_id") or path.parent.name)
            if has_empty_error(row):
                empty.append((run_id, path.name, str(row["trial_id"])))
            found = signatures_of(row)
            if not found:
                continue
            calls = row["calls"]
            trials.append(
                DeadSession(
                    run_id=run_id,
                    file=path.name,
                    trial_id=str(row["trial_id"]),
                    llm_name=str(row.get("llm_name")),
                    scenario_id=str(row.get("scenario_id")),
                    trial_ix=row.get("trial_ix"),
                    outcome=str(row.get("outcome")),
                    signatures=found,
                    not_connected=sum(1 for c in calls if _is_not_connected(_error(c))),
                    ending_call=ending_call(calls),
                )
            )
    return ScanResult(trials, records, len(holding), empty)


def render(result: ScanResult, at: datetime) -> list[str]:
    scored = sum(1 for t in result.trials if t.scored)
    lines = [
        f"# k2val-scan-dead-sessions at {at.strftime('%Y-%m-%dT%H:%M:%SZ')}: "
        f"{result.records} trial records in {result.run_dirs} directories",
        f"# {len(result.trials)} trials whose MCP session died: {scored} scored (stored as a "
        "result: superseded only by a supplementary run, decided at classification), "
        f"{len(result.trials) - scored} infrastructure (`--resume` runs them again)",
    ]
    named = ", ".join(f"{r}/{t}" for r, _, t in result.empty_errors)
    lines.append(
        f"# {len(result.empty_errors)} trials have a failed call with an empty error (not a "
        f"signature; read by hand){': ' + named if named else ''}"
    )
    if not result.trials:
        return lines
    lines.append(
        "run id | file | trial id | config | scenario | trial | outcome | status | signature | "
        "call that ended the session (seconds): error | later calls not connected"
    )
    for t in result.trials:
        status = "SCORED: supplementary run" if t.scored else "infrastructure"
        if t.ending_call is None:
            ending = "-"
        else:
            tool, seconds, error = t.ending_call
            ending = f"{tool} ({seconds:g}s): {error[:ERROR_CHARS]!r}"
        lines.append(
            " | ".join(
                [
                    t.run_id,
                    t.file,
                    t.trial_id,
                    t.llm_name,
                    t.scenario_id,
                    str(t.trial_ix),
                    t.outcome,
                    status,
                    ", ".join(t.signatures),
                    ending,
                    str(t.not_connected),
                ]
            )
        )
    return lines


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.dead_sessions")
    p.add_argument("--root", default="artefacts/k2val", help="the artefact root")
    p.add_argument(
        "--run-id",
        action="append",
        default=[],
        help="a run directory under the root (repeatable, or comma-separated); default: all",
    )
    a = p.parse_args(argv)
    root = Path(a.root)
    run_ids = [r for arg in a.run_id for r in arg.split(",") if r]
    if not root.is_dir():
        print("[k2val] the artefact root is not a directory", file=sys.stderr)
        return 2
    if missing := [r for r in run_ids if not (root / r).is_dir()]:
        print(f"[k2val] no run directory {', '.join(missing)} under the root", file=sys.stderr)
        return 2
    for line in render(scan(root, run_ids or None), datetime.now(UTC)):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
