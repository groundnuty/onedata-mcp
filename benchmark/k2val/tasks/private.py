"""What a run of private tasks leaves outside its artefact root: nothing (design/53).

Their briefs, answers and transcripts must not reach a console log, a queue's log, a report in
this repository, or the session files that the Claude CLI keeps of its conversations (the leg's
and the judge's). So such a run (`run.py`, `solve.py`):

- writes everything a process prints, its own and every child's, to `console.log` in the run's
  directory; only `tell` reaches the terminal, with ids, outcomes and numbers;
- keeps its scratch files under the run's directory;
- runs the Claude CLI with `--no-session-persistence`, and after each session looks for the
  folder the CLI would have named after the session's own scratch directory (`forget_session`).

The CLI agents (codex, agy) run in a fresh home that is removed after the trial."""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import sys
import tempfile
import traceback
from collections.abc import Callable, Iterator
from pathlib import Path

from benchmark.k2val.secrets import redact

NO_SESSION_FILES: dict[str, None] = {"no-session-persistence": None}


def is_private(scenario_id: str) -> bool:
    from benchmark.k2val.tasks.registry import TASKS

    task = TASKS.get(scenario_id)
    return task is not None and task.private


def projects_dir() -> Path:
    """Where the Claude CLI keeps its sessions, one folder per working directory."""
    base = os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude"
    return Path(base).expanduser() / "projects"


def forget_session(cwd: Path) -> bool:
    """Remove the sessions of a working directory that was this trial's alone; whether there were
    any. The CLI names the folder after the path, every other character than letters and digits
    as `-`."""
    left = False
    for path in {str(cwd), str(cwd.resolve())}:
        folder = projects_dir() / re.sub(r"[^A-Za-z0-9]", "-", path)
        if folder.is_dir() and not folder.is_symlink():
            shutil.rmtree(folder)
            left = True
    return left


@contextlib.contextmanager
def quiet(run_dir: Path) -> Iterator[Callable[[str], None]]:
    """Everything printed goes to the run's `console.log`, by file descriptor, so a child's output
    does too; scratch files go to its `tmp`. Gives `tell`, which writes to the real terminal. An
    exception leaves only its kind there; the rest is in the log."""
    run_dir.mkdir(parents=True, exist_ok=True)
    scratch = run_dir / "tmp"
    scratch.mkdir(exist_ok=True)
    sys.stdout.flush()
    sys.stderr.flush()
    terminal = os.dup(1)
    saved = (os.dup(1), os.dup(2))
    log = os.open(run_dir / "console.log", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    streams, tempdir, env = (sys.stdout, sys.stderr), tempfile.tempdir, os.environ.get("TMPDIR")

    def tell(line: str) -> None:
        os.write(terminal, (redact(line) + "\n").encode())

    try:
        os.dup2(log, 1)
        os.dup2(log, 2)
        with open(log, "a", encoding="utf-8", closefd=False) as text:
            sys.stdout = sys.stderr = text
            tempfile.tempdir = os.environ["TMPDIR"] = str(scratch)
            try:
                yield tell
            except Exception as e:
                traceback.print_exc()
                tell(f"[k2val] {type(e).__name__}: see console.log in the run's directory")
                raise SystemExit(1) from None
            finally:
                text.flush()
    finally:
        sys.stdout, sys.stderr = streams
        tempfile.tempdir = tempdir
        if env is None:
            os.environ.pop("TMPDIR", None)
        else:
            os.environ["TMPDIR"] = env
        for fd, was in zip((1, 2), saved, strict=True):
            os.dup2(was, fd)
            os.close(was)
        os.close(terminal)
        os.close(log)
        shutil.rmtree(scratch, ignore_errors=True)
