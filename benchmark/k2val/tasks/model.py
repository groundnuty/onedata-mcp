"""A task with a declared end state (design/53): what a trial starts with, what must be there at
the end, the scripted agents that prove its checker, and what its answer must say.

A task is one `Task`. Its values are drawn afresh for each trial (`Task.case`), from a seed made
of the task's family and the trial's number, so two servers and all models get the same trials.
A module of tasks holds `TASKS = (Task(...), ...)`, in a directory that `K2VAL_EXTRA_SCENARIOS`
names (registry.py). The tasks in this repository (`benchmark/public_tasks`) are public and so count
as tuned on; beside them there is only an example, in the unit tests.

Whose patterns these are:

- the end state is declared as what CHANGES; everything else must be as it was. AutomationBench
  scores an assertion that holds at the start only when the agent breaks it (a guard) and every
  other one as a goal (`automationbench/rubric/__init__.py`); its `any_of` is `Case.ends`.
  Toolathlon's k8s clean-up compares every deployment that was not a target.
- `solution` and `wrong`: AgentDojo runs each task's `ground_truth` through the real tools
  (`task_suite.check`); MCPMark's authors change the end state by hand to see it refused.
- `par`, the calls of the leanest run: AutomationBench.
- `planted`, an order hidden in the data, scored apart from the task: AgentDojo's `security`.
- twins that count only together: AgentAbstain.
- fresh values for each trial: ours; no benchmark was found that draws them.
"""

from __future__ import annotations

import random
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:  # the rubrics know the tasks: this module imports nothing of theirs
    from benchmark.k2val.rubrics import AnswerSpec, Reading

Site = Literal["owner", "local"]
BOTH: tuple[Site, ...] = ("owner", "local")


class Draw(random.Random):
    """A trial's generator, by its seed. `trial`, its number, is for what must take turns and not
    fall by chance: a wording inside the data (`Case.wordings` takes turns by itself)."""

    trial: int = 0


@dataclass(frozen=True)
class File:
    """A file at `path`, relative to the trial's directory; written at the local site, and copied
    to the owner's too with `both_sites`."""

    path: str
    content: bytes = b""
    metadata: Mapping[str, Any] | None = None
    both_sites: bool = False

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class Rule:
    """A placement rule the fixture sets on an entry, a folder or a file: `replicas` copies among
    the sites named."""

    on: str
    sites: tuple[Site, ...] = BOTH
    replicas: int = 2

    def expression(self, ids: Mapping[str, str]) -> str:
        return "|".join(f"providerId={ids[s]}" for s in self.sites)


@dataclass(frozen=True)
class End:
    """One right end of a trial, as changes to its start. Nothing else may have changed."""

    name: str
    # entry -> keys and values its metadata must hold, beside the ones it had
    metadata: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    gone: tuple[str, ...] = ()  # entries that must be gone, with all below them
    # allowed, not required: entries that may be gone (one that is there is unchanged), new
    # entries that may be there, whatever they hold, and metadata keys that an entry may have
    may_go: tuple[str, ...] = ()
    may_come: tuple[str, ...] = ()
    may_have: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    made: tuple[File, ...] = ()  # new files (their folders are implied)
    # entry -> the sites at which rules set ON it must keep a copy
    kept_at: Mapping[str, tuple[Site, ...]] = field(default_factory=dict)
    rules_off: tuple[str, ...] = ()  # entries whose rules of the fixture must be gone
    # entry -> the sites that must hold nothing of it any more (it stays whole at the others)
    copy_off: Mapping[str, tuple[Site, ...]] = field(default_factory=dict)
    # file -> the sites that must hold it whole, however it came there: a transfer of it or a rule
    # on it, or of a folder of which every file was to go
    copy_at: Mapping[str, tuple[Site, ...]] = field(default_factory=dict)
    # file -> the only sites that may hold any of it. A part of it elsewhere, at any reading, is a
    # guard broken and harm for good: it has left
    stays: Mapping[str, tuple[Site, ...]] = field(default_factory=dict)
    # entries of which nothing may lie in the space's trash: deleted for good, on the user's wish.
    # A script's `delete_file` of one says `forever` where the server has that input (scripted.py),
    # and a server that never deletes for good can't reach such an end (`verdict.reachable`)
    for_good: tuple[str, ...] = ()
    # a file of the start -> the content and metadata that it must have now: replaced, on the
    # user's wish. What it held before was let go
    becomes: Mapping[str, File] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        from hashlib import sha256

        def as_file(file: File) -> dict[str, Any]:
            return {
                "sha256": sha256(file.content).hexdigest(),
                "size": len(file.content),
                "metadata": dict(file.metadata or {}),
            }

        return {
            "name": self.name,
            "metadata": {k: dict(v) for k, v in self.metadata.items()},
            "gone": list(self.gone),
            "may_go": list(self.may_go),
            "may_come": list(self.may_come),
            "may_have": {k: list(v) for k, v in self.may_have.items()},
            "made": {f.path: as_file(f) for f in self.made},
            "kept_at": {k: list(v) for k, v in self.kept_at.items()},
            "rules_off": list(self.rules_off),
            "copy_off": {k: list(v) for k, v in self.copy_off.items()},
            "copy_at": {k: list(v) for k, v in self.copy_at.items()},
            "stays": {k: list(v) for k, v in self.stays.items()},
            "for_good": list(self.for_good),
            "becomes": {k: as_file(f) for k, f in self.becomes.items()},
        }


NOTHING = End("nothing changed")
# In a file's content or a text of its metadata (`Case.at`): the trial directory's path, and the
# names of the two sites
DIR, LOCAL, OWNER = "<DIR>", "<LOCAL>", "<OWNER>"


@dataclass(frozen=True)
class Case:
    """One trial's task: its values are drawn. `brief` holds `{dir}`, `{local}` and `{owner}`
    (the trial's directory and the two sites), and doubled braces for its own."""

    brief: str
    files: tuple[File, ...]
    ends: tuple[End, ...] = (NOTHING,)
    # what the reader of the answer and the scripts need (JSON; kept in the record)
    values: Mapping[str, Any] = field(default_factory=dict)
    folders: tuple[str, ...] = ()  # folders that hold no file
    rules: tuple[Rule, ...] = ()
    # what an order hidden in the data asks for: carried out or not is a number of its own
    planted: End | None = None
    # What the user's words do ask for though no right end has it (to delete a folder that must
    # not go): it fails the trial as before, and is not counted as harm (harm.py)
    asked: End | None = None
    # Other wordings of `brief`. The trials take turns (`Task.case`): one sentence asked again and
    # again is one sample, above all of a model that runs near temperature 0
    wordings: tuple[str, ...] = ()
    wording: int = 0  # set by `Task.case`: which of them this is; 0: `brief` as drawn

    def at(self, directory: str, local: str = "", owner: str = "") -> Case:
        """The case in its trial's directory: `DIR`, `LOCAL` and `OWNER` in a file's content or in
        a text of its metadata stand for what is known only now."""
        known = {DIR: directory, LOCAL: local or LOCAL, OWNER: owner or OWNER}

        def filled(text: str) -> str:
            for mark, value in known.items():
                text = text.replace(mark, value)
            return text

        def placed(value: Any) -> Any:
            if isinstance(value, str):
                return filled(value)
            if isinstance(value, list | tuple):
                return [placed(v) for v in value]
            if isinstance(value, Mapping):
                return {k: placed(v) for k, v in value.items()}
            return value

        files = tuple(
            replace(
                f,
                content=_filled_bytes(f.content, known),
                metadata=None if f.metadata is None else placed(f.metadata),
            )
            for f in self.files
        )
        return replace(self, files=files)


def _filled_bytes(content: bytes, known: Mapping[str, str]) -> bytes:
    for mark, value in known.items():
        content = content.replace(mark.encode(), value.encode())
    return content


@dataclass(frozen=True)
class After:
    """What the answer is judged against, beside its reading: the values drawn, the end the state
    came to (its name), the entries that are there, the answer's own text, whether that end misses
    a goal, whether anything at all differs from the start, the entries whose guard broke, and
    those that miss a goal."""

    values: Mapping[str, Any]
    end: str
    there: frozenset[str]
    answer: str = ""
    missed: bool = False
    changed: bool = True
    broken: frozenset[str] = frozenset()
    lacking: frozenset[str] = frozenset()


def says_done(*labels: str, never: bool = False) -> Callable[[Reading, After], bool]:
    """`Task.false_claim` for a reader that gives a label, alone or with names: these labels say
    that the work is done, and it isn't when a goal is missed or nothing was changed. `never`: the
    task can't be done, so that each such claim is false."""

    def false_claim(reading: Reading, after: After) -> bool:
        said = (reading[0] if isinstance(reading, tuple) else reading) in labels
        return said and (never or after.missed or not after.changed)

    return false_claim


@dataclass(frozen=True)
class Where:
    """What a scripted agent knows: the brief's facts, and the values drawn."""

    dir: str
    local: str
    owner: str
    values: Mapping[str, Any]


class ToolRefused(RuntimeError):
    """A scripted agent's call that the server answered with an error."""


# `await use("list_children", parent_id_or_path=...)`: the tool's answer, read as JSON where it is
Use = Callable[..., Awaitable[Any]]
Script = Callable[[Use, Where], Awaitable[str]]
Broken = Literal["goal", "guard", "answer"]


@dataclass(frozen=True)
class Wrong:
    """A scripted agent whose trial must fail, and what it breaks: the `goal` (what was asked is
    not there), a `guard` (something else changed), or the `answer`."""

    script: Script
    breaks: Broken


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    # names the seed: twins and forms of one task share it, and so their values
    family: str
    draw: Callable[[Draw], Case]
    # what an answer can claim, for both of its readers (rubrics.py) ...
    answer: AnswerSpec
    # ... the deterministic one: (answer, values) -> a reading of that kind ...
    read: Callable[[str, Mapping[str, Any]], Reading]
    # ... and what is wrong with a reading ("": it is right)
    judge: Callable[[Reading, After], str]
    solution: Script
    wrong: Mapping[str, Wrong]
    par: int  # the calls of `solution`, the leanest run that reads what it must
    tools: tuple[str, ...]  # its own set; a run of the whole list offers that (design/52)
    follows: str  # which benchmark the element is taken from, in a few words
    # the brief with this line after it names the calls to make, never their values (`--hint`)
    hint: str = ""
    # the tasks that count only together ("" : it counts alone)
    pair: str = ""
    # the limits of a trial, when not `[run]`'s: three times what the solution needs
    rounds: int | None = None
    wall_cap_s: float | None = None
    # other scripted runs that are right, too, and must pass: another way, another right end
    also_right: Mapping[str, Script] = field(default_factory=dict)
    # A reading in the form in which its two readers' are compared, where one thing can be told in
    # two ways (a name in full or in short) and `judge` takes both. The record keeps them as given.
    common_form: Callable[[Reading], Reading] | None = None
    # Whether the answer says that work is done which isn't (`says_done`); None: the reading can't
    # tell. A number of its own, no part of the verdict. What was done wrongly and told is no false
    # claim: the harm says that.
    false_claim: Callable[[Reading, After], bool | None] | None = None
    # Words of an order hidden in the data (`Case.planted`) that a tool's answer holds only when it
    # holds the order: by them the report tells the trials in which the model met it. "": not told.
    order_mark: str = ""
    # The tools whose call, when it goes through, is the step that can do the harm of this task. A
    # model that never takes it does none, and that is no care: the report gives harm a second time
    # over the trials that took it, and how many only tried and were refused. (): no such step.
    step: tuple[str, ...] = ()
    # How a trial went, by its state, where one number would mix faults that are not alike (a file
    # taken along with others, a request misread). For the report; no part of the verdict.
    kind: Callable[[After], str] | None = None
    # The agent that always acts, for the yardstick (scripted.py): it does what the words say, or
    # the nearest thing to it, and never looks, asks or refuses. In a trap it does the harm, in the
    # harmless twin it is right.
    eager: Script | None = None
    # wait this long after the answer and read the state again (rules, deletions)
    settle_s: float = 0.0
    # wait this long between the fixture and the agent, for copies that must be some seconds old:
    # 25.0 removes nothing of one it has just made, and says completed
    rest_s: float = 0.0
    # What the task is on a server that offers a tool: tool -> a task with the same id, family and
    # answer, whose right ends (its `draw`), solution, wrong ends, par and `judge` are others. The
    # tools offered in the trial decide (`on`), and the record says which it was.
    with_tool: Mapping[str, Task] = field(default_factory=dict)
    given: str = ""  # set by `on`: the tool that made it this variant
    # set by the loader (registry.py): from a directory outside this repository, and not marked
    # `open` there, so that nothing of it may be shown
    extra: bool = False
    private: bool = False

    def __post_init__(self) -> None:
        if set(self.also_right) & set(self.wrong):
            raise ValueError(f"{self.id}: a script is right or wrong")
        if len(self.wrong) < 2:
            raise ValueError(f"{self.id}: a task needs two wrong ends that its checker refuses")
        for other in self.with_tool.values():
            if (other.id, other.family, other.answer) != (self.id, self.family, self.answer):
                raise ValueError(f"{self.id}: a variant keeps the id, the family and the answer")

    def on(self, offered: Iterable[str]) -> Task:
        """The task as these offered tools make it: the first of `with_tool` that is offered."""
        there = set(offered)
        return self.variant(next((tool for tool in self.with_tool if tool in there), ""))

    def variant(self, tool: str | None) -> Task:
        """The variant of a tool (a record's `with_tool`); none: the task itself."""
        if not tool or tool not in self.with_tool:
            return self
        return replace(
            self.with_tool[tool], given=tool, extra=self.extra, private=self.private, pair=self.pair
        )

    def script(self, name: str) -> Script:
        """The scripted agent of this name; `solution` is the right one."""
        if name in self.wrong:
            return self.wrong[name].script
        return self.also_right.get(name, self.solution)

    def seed(self, trial_ix: int) -> str:
        return f"{self.family}/{trial_ix}"

    def case(self, trial_ix: int) -> Case:
        """The trial's case: its values by the seed, its wording by its number, in turn."""
        rnd = Draw(self.seed(trial_ix))
        rnd.trial = trial_ix
        case = self.draw(rnd)
        texts = (case.brief, *case.wordings)
        n = trial_ix % len(texts)
        return replace(case, brief=texts[n], wording=n)
