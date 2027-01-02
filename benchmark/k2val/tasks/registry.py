"""The tasks of a run, from the directory that `K2VAL_EXTRA_SCENARIOS` names (design/53).

New tasks are held out: from the public, and some from whoever changes the server. Of those this
repository says only that a directory can be given: each `*.py` in it (but `_*.py`) is a module with
`TASKS`, as `model.py` describes. The folders in `benchmark/public_tasks` are such directories that
are no longer held out.

A directory that holds a file named `open` may be read by whoever works on the server: its records
may go under the ordinary artefact root, and a terminal shows them. Its report goes to the run's
directory all the same, never to `research/`. Without that file its tasks are private: what is said
of a private task, on a terminal or in a report, is its id and the
numbers; its records go under an artefact root of its own (`private_root`). An error in such a
module names the file and the kind of error, not its text, which may quote the task
(`K2VAL_EXTRA_DEBUG=1` raises it whole, for whoever writes the module).
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from benchmark.k2val.tasks.model import Task

EXTRA_ENV = "K2VAL_EXTRA_SCENARIOS"
EXTRA_ROOT_ENV = "K2VAL_EXTRA_ROOT"
DEBUG_ENV = "K2VAL_EXTRA_DEBUG"
OPEN_MARK = "open"  # a file of this name in the directory: its tasks are not private
_ID = re.compile(r"[A-Za-z][A-Za-z0-9]{0,11}")


class ExtraTasksError(RuntimeError):
    """The directory of private tasks cannot be used."""


def _module_tasks(path: Path, n: int) -> tuple[Task, ...]:
    name = f"k2val_extra_{n}"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses in it look their module up
    try:
        spec.loader.exec_module(module)
        tasks = tuple(module.TASKS)
        if not all(isinstance(t, Task) for t in tasks):
            raise TypeError("TASKS holds something that is no Task")
    except Exception as e:
        if os.environ.get(DEBUG_ENV) == "1":
            raise
        raise ExtraTasksError(
            f"{path.name}: {type(e).__name__} ({DEBUG_ENV}=1 shows it whole)"
        ) from None
    return tasks


def load_extra(directory: str | Path) -> tuple[Task, ...]:
    """The tasks of every module of the directory, in the order of the files' names."""
    folder = Path(directory).expanduser()
    if not folder.is_dir():
        raise ExtraTasksError(f"{EXTRA_ENV} names no directory")
    paths = [p for p in sorted(folder.glob("*.py")) if not p.name.startswith("_")]
    tasks = tuple(t for n, p in enumerate(paths) for t in _module_tasks(p, n))
    if not tasks:
        raise ExtraTasksError(f"the directory of {EXTRA_ENV} holds no task")
    is_open = (folder / OPEN_MARK).is_file()
    return tuple(replace(t, extra=True, private=not is_open) for t in tasks)


def collect(tasks: Iterable[Task], taken: Iterable[str] = ()) -> dict[str, Task]:
    """The tasks by id. An id is used once, and is short and plain: it is a file's name."""
    out: dict[str, Task] = {}
    for task in tasks:
        if not _ID.fullmatch(task.id):
            raise ExtraTasksError("a task's id is a letter, then up to 11 letters and digits")
        if task.id in out or task.id in set(taken):
            raise ExtraTasksError(f"two scenarios have the id {task.id}")
        out[task.id] = task
    return out


def load() -> dict[str, Task]:
    extra = os.environ.get(EXTRA_ENV, "").strip()
    return collect(load_extra(extra) if extra else ())


TASKS: dict[str, Task] = load()

from benchmark.k2val.rubrics import ANSWER_SPECS  # noqa: E402 - see the end of rubrics.py

ANSWER_SPECS.update({t.id: t.answer for t in TASKS.values()})


def private_ids() -> frozenset[str]:
    return frozenset(t.id for t in TASKS.values() if t.private)


def private_root(given: str, ordinary: Path) -> Path:
    """Where the records of private tasks go: `given` (`--artefact-root`), else K2VAL_EXTRA_ROOT,
    else `artefacts` in their own directory. Never under the panel's ordinary root nor in this
    repository, nor the other way round."""
    extra = os.environ.get(EXTRA_ENV, "").strip()
    named = given or os.environ.get(EXTRA_ROOT_ENV, "").strip()
    root = (Path(named) if named else Path(extra) / "artefacts").expanduser().resolve()
    for other in (ordinary.expanduser().resolve(), Path(__file__).resolve().parents[3]):
        if root == other or root.is_relative_to(other) or other.is_relative_to(root):
            raise ExtraTasksError(
                "the records of private tasks need a root of their own (--artefact-root or "
                f"{EXTRA_ROOT_ENV}), outside the panel's artefact root and this repository"
            )
    return root


def split_problem(scenario_ids: Iterable[str]) -> str | None:
    """Why these cannot run together, or None: a run is of private tasks or of the others."""
    ids = set(scenario_ids)
    private = ids & private_ids()
    if private and ids - private:
        return "private scenarios run apart: their records have a root of their own"
    return None
