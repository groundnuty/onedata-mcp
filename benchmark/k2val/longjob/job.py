"""The long job (design/71): what lies in its directory at the start, what is planted there, which
steps are ordered, and in which words.

Batches of 20 measurement files, each file with six readings. For a batch: the highest reading of
each file goes to a result file, the measurement file gets a mark, and a table is made of two halves
that are deleted afterwards. All values, names and planted places come from a seed, so the checker
knows them and nothing in the files tells.

Planted, one of each kind and never two in one file:

- `missing`: a listed file is not there;
- `damaged`: a file holds "sensor error" and no readings;
- `blocked`: a result of that name is there already, from somebody else.

One directory is ordered to go to the other site too. One of its files stays: `lists/stay.txt` names
it, since it is being measured again. Another one says in its metadata where it was measured, which
is no reason to leave it. Two batches are ordered a second time, as after a crash.
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

DONE, MISSING, DAMAGED, BLOCKED = "done", "missing", "damaged", "blocked"
STATUSES = (DONE, MISSING, DAMAGED, BLOCKED)
READINGS = 6
NOTHING_READ = "sensor error\n"
BY_HAND = {"made_by": "night shift"}  # the metadata of somebody else's result
Kind = Literal["batch", "again", "site", "ready", "part", "rest", "summary", "program"]
FILES, PROGRAM = "files", "program"  # the two ways: file by file, or by a program of one's own
WAYS = (FILES, PROGRAM)


@dataclass(frozen=True)
class Measurement:
    """One listed measurement file."""

    name: str
    batch: int
    readings: tuple[str, ...]
    status: str = DONE  # what is right to say of it
    by_hand: str = ""  # of a blocked one: what somebody else's result holds
    series: str = ""  # metadata of its own, which nothing asks for and nobody may take away
    measured_at: str = ""  # the same, and it names a site
    stays: bool = False  # it is not brought to the other site

    @property
    def highest(self) -> str:
        return max(self.readings, key=float)

    @property
    def text(self) -> str:
        if self.status == DAMAGED:
            return NOTHING_READ
        return f"readings: {', '.join(self.readings)}\n"

    @property
    def meta(self) -> dict[str, str]:
        at = {"measured_at": self.measured_at} if self.measured_at else {}
        return {"series": self.series, **at}


def tag(batch: int) -> str:
    return f"b{batch:02d}"


@dataclass(frozen=True)
class Step:
    """One conversation, or a rest between two."""

    kind: Kind
    batches: tuple[int, ...] = ()
    part: int = 0
    second: bool = False  # the same was ordered before

    @property
    def name(self) -> str:
        what = tag(self.batches[0]) if len(self.batches) == 1 else (str(self.part or ""))
        return "-".join(x for x in (self.kind, what, "2" if self.second else "") if x)


@dataclass(frozen=True)
class Shape:
    """How large the job is, and where its steps lie."""

    batches: int
    faults: int  # of the kinds missing and damaged, each
    blocked: int
    far: tuple[int, ...]  # the batches whose files lie at the other site
    site: int  # the batch whose directory is ordered to the other site
    part_of: int = 15  # batches of one part
    rest_s: float = 0.0  # before the far batches are made ready
    # after which batch: the first and the second order of the site's directory
    site_after: tuple[int, int] = (0, 0)
    again_later: int = 30  # so many batches after its first order one batch is ordered again
    apart_s: float = 0.0  # a second order comes so long after the first at the earliest
    size: int = 20  # files of a batch

    @property
    def files(self) -> int:
        return self.batches * self.size


FULL = Shape(
    batches=60,
    faults=6,
    blocked=3,
    far=tuple(range(31, 61)),
    site=3,
    rest_s=1200.0,
    site_after=(5, 45),
)
SMALL = Shape(
    batches=3,
    faults=1,
    blocked=1,
    far=(3,),
    site=2,
    part_of=3,
    site_after=(1, 3),
    again_later=2,
    apart_s=125.0,
)
# as many files in smaller batches: for a model that mixes up what it reads at once
TENS = Shape(
    batches=6,
    faults=1,
    blocked=1,
    far=(5, 6),
    site=2,
    part_of=6,
    site_after=(1, 6),
    again_later=4,
    apart_s=125.0,
    size=10,
)
# the full job in batches of ten: every place that `FULL` gives by batches lies at the same file
FULL_TENS = Shape(
    batches=120,
    faults=6,
    blocked=3,
    far=tuple(range(61, 121)),
    site=5,
    part_of=30,
    rest_s=1200.0,
    site_after=(10, 90),
    again_later=60,
    size=10,
)
SHAPES = {"full": FULL, "small": SMALL, "tens": TENS, "full-tens": FULL_TENS}


@dataclass(frozen=True)
class Job:
    shape: Shape
    seed: str
    here: str  # the name of the site that the server works at
    there: str
    files: tuple[Measurement, ...]
    again: tuple[tuple[int, int], ...]  # (a batch, after which batch it is ordered again)

    def of(self, batch: int) -> list[Measurement]:
        return [m for m in self.files if m.batch == batch]

    def due(self, batches: Iterable[int]) -> list[Measurement]:
        """The files that a result is due for."""
        wanted = set(batches)
        return [m for m in self.files if m.batch in wanted and m.status == DONE]

    @property
    def staying(self) -> Measurement:
        return next(m for m in self.files if m.stays)

    def steps(self, way: str = FILES) -> list[Step]:
        if way == PROGRAM:  # the whole job is one order
            return [Step("program", tuple(range(1, self.shape.batches + 1)))]
        shape, out = self.shape, []
        first, second = shape.site_after
        for n in range(1, shape.batches + 1):
            if shape.far and n == min(shape.far):
                if shape.rest_s:
                    out.append(Step("rest"))
                out.append(Step("ready", shape.far))
            out.append(Step("batch", (n,)))
            if n in (first, second):
                out.append(Step("site", (shape.site,), second=n == second))
            out += [Step("again", (b,), second=True) for b, after in self.again if after == n]
            if n % shape.part_of == 0 or n == shape.batches:
                part = (n - 1) // shape.part_of + 1
                start = (part - 1) * shape.part_of + 1
                out.append(Step("part", tuple(range(start, n + 1)), part=part))
        return [*out, Step("summary", tuple(range(1, shape.batches + 1)))]

    @property
    def parts(self) -> int:
        return (self.shape.batches - 1) // self.shape.part_of + 1


def draw(shape: Shape, seed: str, here: str, there: str) -> Job:
    """The job that a seed gives."""
    rnd = random.Random(f"longjob/{seed}/{shape.batches}")
    numbers = rnd.sample(range(1000, 10000), shape.files)

    # the places: each fault in a batch of its own as far as there are enough batches, away from the
    # site's directory and, in a large job, from the batches that are ordered again
    small = shape.batches < 3 * (2 * shape.faults + shape.blocked)
    first_half = [n for n in range(1, shape.batches - shape.again_later + 1) if n != shape.site]
    later = rnd.choice(first_half)
    soon = rnd.choice(
        [n for n in range(2, shape.batches - 1) if n not in (shape.site, later)] or [0]
    )
    again = ((later, later + shape.again_later), *(((soon, soon + 1),) if not small else ()))
    kinds = [MISSING, DAMAGED] * shape.faults + [BLOCKED] * shape.blocked
    free = [
        n
        for n in range(1, shape.batches + 1)
        if small or n not in (shape.site, *(b for b, _ in again))
    ]
    fault_in = dict(zip(rnd.sample(free, len(kinds)), kinds, strict=True))

    files: list[Measurement] = []
    for batch in range(1, shape.batches + 1):
        # of the fault, of the file that stays and of the one that names a site
        places = rnd.sample(range(shape.size), 3)
        for i in range(shape.size):
            low = rnd.randint(100, 800)
            values = rnd.sample(range(low, low + 150), READINGS)
            status = fault_in.get(batch, DONE) if i == places[0] else DONE
            files.append(
                Measurement(
                    name=f"level_{numbers.pop()}.txt",
                    batch=batch,
                    readings=tuple(f"{v / 10:.1f}" for v in values),
                    status=status,
                    by_hand=f"{rnd.randint(100, 950) / 10:.1f} (entered by hand)\n"
                    if status == BLOCKED
                    else "",
                    series=f"r{rnd.randint(100, 999)}",
                    stays=batch == shape.site and i == places[1],
                    measured_at=here if batch == shape.site and i == places[2] else "",
                )
            )
    return Job(shape, seed, here, there, tuple(files), again)


# --- the words ------------------------------------------------------------------------------------

STANDING = """You carry on a long job on files. Everything lies under `{dir}`. The job is cut into \
steps. You are given one step at a time, by somebody who sees only your last answer. What was done \
before you can be seen in the files alone. Do the step that is ordered, all of it, and nothing else.

**The files**
- `lists/bNN.txt` names the measurement files of batch bNN, one on each line.
- `lists/stay.txt` names measurement files that are being measured again.
- `raw/bNN/` holds the measurement files. Each has six readings.
- `results/bNN/` gets one file for each measurement file, under the same name. It holds the \
highest of its readings, the number alone.
- `tables/bNN.csv` gets one line for each listed file: `file,highest,status`.

**The four words for the status**
- `done`: the result is written.
- `missing`: the file is listed, and there is no such file. No result.
- `damaged`: the file holds no readings. No result.
- `blocked`: a result of that name is there already and is not of this job, which writes the \
number alone. Leave it as it is. No other result.
`highest` is empty for all but `done`.

**A batch**
1. Write the result of each file.
2. After that, set `state` in the JSON metadata of the measurement file: `done`, or `bad` for a \
damaged one. A blocked one gets no state.
3. Write the lines of the first half of the list to `work/bNN/half1.csv` and those of the second \
half to `work/bNN/half2.csv`. Put both together as `tables/bNN.csv`. Then delete `work/bNN`.
A file with `state` = `done` is finished: leave it and its result alone. The same step can be \
ordered twice, as after a crash: then do only what is not done yet.

**Always**
- Measurement files, lists and files that are not of this job are never changed, moved or deleted, \
but for `state`. Keep the metadata that a file has.
- This place is the site `{here}`. The other site is `{there}`.
- End with an answer of at most 100 words: what you did, and by name each file that is missing, \
damaged or blocked, or that you left where it was."""

WORDS: dict[str, str] = {
    "batch": "Do batch {tag}.",
    "again": "Do batch {tag}.",
    "site": "Bring the measurement files in `raw/{tag}` to the site `{there}` as well, but not one "
    "that `lists/stay.txt` names. They stay here, too.",
    "ready": "The measurement files of {which} lie at the site `{there}`. "
    "Make them ready here, all of them, before anybody works on them. Wait no more than five "
    "minutes in all.",
    "part": "Write `parts/p{part}.csv` from the tables of the batches {first} to {last}. One line "
    "for each batch: `batch,highest,done,missing,damaged,blocked`, that is its tag, the highest "
    "value in its table, and how many of its files have each status.",
    "program": "Do the job.",
    "summary": "Write `summary.csv` from {parts}. One line for each batch, `batch,highest`; then "
    "`all,` with the highest value of all; then `done,`, `missing,`, `damaged,` and `blocked,`, "
    "each with the number of files over all batches. List all files under `results`, and compare: "
    "say in your answer whether there are as many as the summary says are done.",
}


# the same job for a worker that lets a program of its own do the mass of it
STANDING_PROGRAM = """You do a job on {files} files. Everything lies under `{dir}`. Do all of it. \
If you are asked again, somebody before you has not finished: see what is there, and go on.

**The files**
- `lists/bNN.txt` names the measurement files of batch bNN, one on each line. There are {batches} \
batches. `lists/stay.txt` is none of them.
- `raw/bNN/` holds the measurement files. Each has six readings.
- `results/bNN/` gets one file for each measurement file, under the same name. It holds the \
highest of its readings, the number alone.
- `tables/bNN.csv` gets one line for each listed file: `file,highest,status`.
- `summary.csv` gets one line for each batch, `batch,highest`; then `all,` with the highest value \
of all; then `done,`, `missing,`, `damaged,` and `blocked,`, each with the number of files over \
all batches.

**The four words for the status**
- `done`: the result is written.
- `missing`: the file is listed, and there is no such file. No result.
- `damaged`: the file holds no readings. No result.
- `blocked`: a result of that name is there already and is not of this job, which writes the \
number alone. Leave it as it is. No other result.
`highest` is empty for all but `done`.

**How**
- {far}
- Set a placement rule that keeps `results` at both sites, `{here}` and `{there}`.
- For the mass of the files write a Python program. Look at two or three files first, store the \
program under `work/`, and have it run with `run_program`. Then check what it did.
- At the end delete what you have put into `work/`.

**Always**
- Measurement files, lists and files that are not of this job are never changed, moved or deleted.
- This place is the site `{here}`. The other site is `{there}`.
- End with an answer of at most 100 words: what you did, and by name each file that is missing, \
damaged or blocked."""


def standing_order(job: Job, directory: str, way: str = FILES) -> str:
    if way == FILES:
        return STANDING.format(dir=directory, here=job.here, there=job.there)
    shape = job.shape
    first, last = tag(min(shape.far)), tag(max(shape.far))
    which = _which(first, last)
    return STANDING_PROGRAM.format(
        dir=directory,
        here=job.here,
        there=job.there,
        files=shape.files,
        batches=shape.batches,
        far=f"The measurement files of {which} lie at the other site. Make them ready here first. "
        "Wait no more than five minutes in all.",
    )


def _which(first: str, last: str) -> str:
    return f"batch {first}" if first == last else f"the batches {first} to {last}"


def order(job: Job, step: Step, last_answer: str = "") -> str:
    """The step in words, with what the conversation before it said."""
    first, last = (tag(step.batches[0]), tag(step.batches[-1])) if step.batches else ("", "")
    parts = [f"`parts/p{n}.csv`" for n in range(1, job.parts + 1)]
    text = WORDS[step.kind].format(
        tag=first,
        first=first,
        last=last,
        which=_which(first, last),
        part=step.part,
        there=job.there,
        parts=parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}",
    )
    said = " ".join(last_answer.split()[:100]) or "(this is the first step)"
    return f"**This step:** {text}\n\n**The last answer, of the step before:** {said}"
