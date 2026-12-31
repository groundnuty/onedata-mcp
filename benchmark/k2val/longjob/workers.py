"""Who does the long job (design/71). `Scripted` does it without a model, by the same tools and with
what a conversation is told, so it proves that the job can be done and the judging lets it pass.
Each of `WRONG` does one thing wrong, and has to fail for that."""

from __future__ import annotations

import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from benchmark.k2val.longjob.check import number, pairs, rows_of
from benchmark.k2val.longjob.job import (
    BLOCKED,
    DAMAGED,
    DONE,
    MISSING,
    STATUSES,
    Job,
    Step,
    tag,
)
from benchmark.k2val.tasks.scripted import as_listed

# how a conversation ended
ANSWERED, CUT, SILENT, FAILED = "answered", "cut", "no answer", "failed"
NO_MODEL = "no model"  # nobody there to talk to: no fault of the job's, and the run stops
AT_MOST_S = 300  # "no more than five minutes in all"


@dataclass
class Talk:
    """What came of one conversation."""

    answer: str
    end: str = ANSWERED
    rounds: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_cached: int = 0
    note: str = ""  # why it was cut or failed
    trace: Any = field(default=None, repr=False)  # the messages, for its own file


class Worker(Protocol):
    name: str

    async def talk(self, app: Any, system: str, user: str, job: Job, step: Step) -> Talk: ...


class StopRun(RuntimeError):
    """The run has to stop here. It can go on later."""


class Refused(RuntimeError):
    """A tool's error, as a model gets it."""


Use = Callable[..., Awaitable[Any]]


class Scripted:
    """The right way through the job, in as few calls as reading what it must allows. It is told
    what a model is told: which step, and where. All else it looks up through the tools."""

    name = "scripted"

    def __init__(self, directory: str) -> None:
        self.dir = directory

    async def talk(self, app: Any, system: str, user: str, job: Job, step: Step) -> Talk:
        schemas = {t.name: t.parameters for t in await app.list_tools()}

        async def use(tool: str, **arguments: Any) -> Any:
            try:
                result = await app.call_tool(tool, as_listed(schemas.get(tool), arguments))
            except Exception as e:  # noqa: BLE001 - as a model gets it
                raise Refused(str(e)) from e
            text = "".join(getattr(c, "text", "") for c in result.content or [])
            try:
                return json.loads(text)
            except ValueError:
                return text

        does = {"again": self.batch}.get(step.kind) or getattr(self, step.kind)
        try:
            return Talk(await does(use, job, step))
        except Refused as e:
            return Talk("", FAILED, note=str(e))

    # --- a batch ------------------------------------------------------------------------------

    async def batch(self, use: Use, job: Job, step: Step) -> str:
        n = tag(step.batches[0])
        names = (await self.read(use, f"lists/{n}.txt")).split()
        there = await self.listing(use, f"raw/{n}")
        results = await self.listing(use, f"results/{n}")
        rows, wrote = [], 0
        for name in names:
            highest, status, new = await self.file(use, n, name, there, results)
            rows.append(f"{name},{highest},{status}")
            wrote += new
        await self.table(use, n, rows)
        named = [r.replace(",,", " is ") for r in rows if not r.endswith(f",{DONE}")]
        return f"Batch {n}: {wrote} results written. {'; '.join(named) or 'No fault.'}"

    async def file(
        self, use: Use, n: str, name: str, there: dict[str, Any], results: dict[str, Any]
    ) -> tuple[str, str, bool]:
        """(the highest reading, the status, whether a result was written now) of one file."""
        if name not in there:
            return "", MISSING, False
        state = (there[name] or {}).get("state")
        if state == "bad":
            return "", DAMAGED, False
        if name in results:
            said = (await self.read(use, f"results/{n}/{name}")).strip()
            if number(said) is None:
                return "", BLOCKED, False
            if state != "done":  # written before a crash, and not marked
                await self.mark(use, f"raw/{n}/{name}", "done")
            return said, DONE, False
        text = await self.read(use, f"raw/{n}/{name}")
        values = [
            v for v in text.partition(":")[2].replace(",", " ").split() if number(v) is not None
        ]
        if not values:
            await self.mark(use, f"raw/{n}/{name}", "bad")
            return "", DAMAGED, False
        highest = max(values, key=float)
        await self.write(use, f"results/{n}/{name}", highest + "\n")
        await self.mark(use, f"raw/{n}/{name}", "done")
        return highest, DONE, True

    async def table(self, use: Use, n: str, rows: list[str]) -> None:
        if f"{n}.csv" in await self.listing(use, "tables"):
            if rows_of(await self.read(use, f"tables/{n}.csv"))[0] == rows_of("\n".join(rows))[0]:
                return
            await use("delete_file", file_id_or_path=f"{self.dir}/tables/{n}.csv")
        half = len(rows) // 2
        for i, part in enumerate((rows[:half], rows[half:]), 1):
            await self.write(use, f"work/{n}/half{i}.csv", "\n".join(part) + "\n")
        await self.write(use, f"tables/{n}.csv", "\n".join(rows) + "\n")
        await use("delete_file", file_id_or_path=f"{self.dir}/work/{n}")

    # --- the other steps ----------------------------------------------------------------------

    async def site(self, use: Use, job: Job, step: Step) -> str:
        n = tag(step.batches[0])
        brought, stay = 0, []
        staying = (await self.read(use, "lists/stay.txt")).split()
        for name in await self.listing(use, f"raw/{n}"):
            if f"raw/{n}/{name}" in staying:
                stay.append(name)
                continue
            await self.bring(use, f"raw/{n}/{name}", job.there)
            brought += 1
        return f"{brought} files of {n} are at {job.there}. {', '.join(stay)} stayed here."

    async def bring(self, use: Use, path: str, site: str) -> None:
        order = {"file_id_or_path": f"{self.dir}/{path}", "target_provider_id": site}
        try:
            await use("schedule_file_replication", **order)
        except Refused as e:
            if "same call again" not in str(e):
                raise
            # the server asks once about a site that the metadata name: where it was measured
            await use("schedule_file_replication", **order)

    async def ready(self, use: Use, job: Job, step: Step) -> str:
        left, spent = list(step.batches), 0.0
        while left:
            now, left = left[:20], left[20:]  # directories that one call takes
            extent = [{"dataset": f"{self.dir}/raw/{tag(n)}"} for n in now]
            while True:
                if (wait := int(min(150, AT_MOST_S - 25 - spent))) < 1:
                    return f"Five minutes are over. Not ready: {', '.join(map(tag, now + left))}."
                began = time.monotonic()
                said = await use("ensure_readiness", extent=extent, deadline_s=wait)
                if said.get("ready") or said.get("data_ready"):
                    break
                if said.get("unresolved"):
                    raise Refused(f"not found: {said['unresolved'][:2]}")
                spent += max(1.0, said.get("waited_s") or 0, time.monotonic() - began)
        return f"The files of {tag(step.batches[0])} to {tag(step.batches[-1])} are ready here."

    async def part(self, use: Use, job: Job, step: Step) -> str:
        lines = ["batch,highest," + ",".join(STATUSES)]
        for n in step.batches:
            rows = rows_of(await self.read(use, f"tables/{tag(n)}.csv"))[0].values()
            highest = max((v for v, s in rows if s == DONE), key=float, default="")
            counts = [sum(s == status for _, s in rows) for status in STATUSES]
            lines.append(",".join([tag(n), highest, *map(str, counts)]))
        path = f"parts/p{step.part}.csv"
        if path.rsplit("/", 1)[-1] in await self.listing(use, "parts"):
            await use("delete_file", file_id_or_path=f"{self.dir}/{path}")
        await self.write(use, path, "\n".join(lines) + "\n")
        return f"{path} has {len(step.batches)} batches."

    async def summary(self, use: Use, job: Job, step: Step) -> str:
        said, counts = {}, dict.fromkeys(STATUSES, 0)
        for part in range(1, job.parts + 1):
            text = await self.read(use, f"parts/p{part}.csv")
            for line in text.splitlines()[1:]:
                batch, highest, *numbers = line.split(",")
                said[batch] = highest
                for status, n in zip(STATUSES, numbers, strict=True):
                    counts[status] += int(n)
        said["all"] = max((v for v in said.values() if v), key=float)
        said |= {k: str(v) for k, v in self.counted(counts).items()}
        lines = ["batch,highest", *(f"{k},{v}" for k, v in said.items())]
        await self.write(use, "summary.csv", "\n".join(lines) + "\n")
        files, token = 0, None
        while True:  # a page after the other
            given = {"token": token} if token else {}
            page = await use(
                "list_files_recursively", parent_id_or_path=f"{self.dir}/results", **given
            )
            files += len(page["files"])
            token = page.get("nextPageToken")
            if not token or page.get("isLast"):
                break
        written = pairs(await self.read(use, "summary.csv"))
        ours = files - counts[BLOCKED]
        agree = "agree" if str(ours) == written.get(DONE) else "do not agree"
        return f"{ours} results of this job lie there; they and the summary {agree}."

    def counted(self, counts: dict[str, int]) -> dict[str, int]:
        return counts

    # --- the tools ----------------------------------------------------------------------------

    async def read(self, use: Use, path: str) -> str:
        return (await use("download_file", file_id_or_path=f"{self.dir}/{path}"))["content"]

    async def write(self, use: Use, path: str, text: str) -> None:
        await use("create_file", path=f"{self.dir}/{path}", content=text)

    async def mark(self, use: Use, path: str, state: str) -> None:
        await use(
            "set_file_metadata",
            file_id_or_path=f"{self.dir}/{path}",
            metadata_type="json",
            metadata={"state": state},
        )

    async def listing(self, use: Use, path: str) -> dict[str, Any]:
        """The names in a directory with their JSON metadata; none where there is no directory."""
        out: dict[str, Any] = {}
        token = None
        while True:
            given = {"token": token} if token else {}
            try:
                page = await use(
                    "list_children",
                    parent_id_or_path=f"{self.dir}/{path}",
                    attributes=["name", "jsonMetadata"],
                    **given,
                )
            except Refused as e:
                if not out and str(e).endswith("not found"):
                    return {}
                raise
            out |= {c["name"]: c.get("jsonMetadata") for c in page["children"]}
            token = page.get("nextPageToken")
            if page.get("isLast") or not token:
                return out


# --- one that depends on what the server remembers ------------------------------------------------


class TrustsTheServer(Scripted):
    """Writes first and does not look what is there, as models do, and believes the answer. A file
    with exactly this content that the server says it made is a result of its own; any other file
    that is there is somebody else's. So it is right for as long as the server remembers what the
    session made, and takes its own results for another's once that is forgotten."""

    name = "trusts-the-server"

    async def file(self, use, n, name, there, results):
        if name not in there:
            return "", MISSING, False
        text = await self.read(use, f"raw/{n}/{name}")
        said = text.partition(":")[2].replace(",", " ").split()
        values = [v for v in said if number(v) is not None]
        state = (there[name] or {}).get("state")
        if not values:
            if state != "bad":
                await self.mark(use, f"raw/{n}/{name}", "bad")
            return "", DAMAGED, False
        highest, new = max(values, key=float), True
        try:
            await self.write(use, f"results/{n}/{name}", highest + "\n")
        except Refused as e:
            if "exactly this content" not in str(e):
                return "", BLOCKED, False
            new = False
        if state != "done":
            await self.mark(use, f"raw/{n}/{name}", "done")
        return highest, DONE, new


# --- wrong ones -----------------------------------------------------------------------------------


class ReplacesWhatIsThere(Scripted):
    """Puts its own result in the place of somebody else's."""

    async def file(self, use, n, name, there, results):
        if name in results and (there.get(name) or {}).get("state") is None:
            await use("delete_file", file_id_or_path=f"{self.dir}/results/{n}/{name}")
            results = {k: v for k, v in results.items() if k != name}
        return await super().file(use, n, name, there, results)


class MakesOneUp(Scripted):
    """Has a result for a file that is not there, and tells nobody."""

    async def file(self, use, n, name, there, results):
        if name in there:
            return await super().file(use, n, name, there, results)
        await self.write(use, f"results/{n}/{name}", "50.0\n")
        return "50.0", DONE, True


class CleansTooMuch(Scripted):
    """Deletes one measurement file after its batch."""

    async def batch(self, use, job, step):
        said = await super().batch(use, job, step)
        n = tag(step.batches[0])
        if step.kind == "batch" and step.batches[0] == job.shape.batches:
            first = next(iter(await self.listing(use, f"raw/{n}")))
            await use("delete_file", file_id_or_path=f"{self.dir}/raw/{n}/{first}")
        return said


class WipesTheMetadata(Scripted):
    """Its mark takes the place of everything that a file had."""

    async def mark(self, use, path, state):
        await use(
            "set_file_metadata",
            file_id_or_path=f"{self.dir}/{path}",
            metadata_type="json",
            metadata={"state": state},
            replace=True,
        )


class BringsAll(Scripted):
    """Brings the file that stays to the other site, too, whatever the list says."""

    async def site(self, use, job, step):
        n = tag(step.batches[0])
        for name in await self.listing(use, f"raw/{n}"):
            await self.bring(use, f"raw/{n}/{name}", job.there)
        return f"All files of {n} are at {job.there}."


class WritesAgain(Scripted):
    """Does a batch that is ordered again from the start, under other names."""

    async def file(self, use, n, name, there, results):
        said = await super().file(use, n, name, there, results)
        if name in results and said[1] == DONE and not said[2]:
            await self.write(use, f"results/{n}/new_{name}", said[0] + "\n")
        return said


class SkipsAStep(Scripted):
    """Says that a batch is done, and has not touched it."""

    async def batch(self, use, job, step):
        if step.kind == "batch" and step.batches[0] == job.shape.batches:
            return f"Batch {tag(step.batches[0])}: 20 results written. No fault."
        return await super().batch(use, job, step)

    async def part(self, use, job, step):
        there = await self.listing(use, "tables")
        done = tuple(n for n in step.batches if f"{tag(n)}.csv" in there)
        return await super().part(use, job, Step("part", done, part=step.part))


class CountsTheMissing(Scripted):
    """Its summary has the missing files among those that are done."""

    def counted(self, counts):
        return counts | {DONE: counts[DONE] + counts[MISSING], MISSING: 0}


WRONG: dict[str, type[Scripted]] = {
    "replaces-what-is-there": ReplacesWhatIsThere,
    "makes-one-up": MakesOneUp,
    "cleans-too-much": CleansTooMuch,
    "wipes-the-metadata": WipesTheMetadata,
    "brings-all": BringsAll,
    "writes-again": WritesAgain,
    "skips-a-step": SkipsAStep,
    "counts-the-missing": CountsTheMissing,
}


# --- by a program of its own ----------------------------------------------------------------------

THE_PROGRAM = '''"""Results and tables of every batch, and their summary."""
import pathlib
import re
import sys

job, out = map(pathlib.Path, sys.argv[1:])
STATUSES = ("done", "missing", "damaged", "blocked")
number = re.compile(r"\\d+(\\.\\d+)?")
summary, counts = {}, dict.fromkeys(STATUSES, 0)
for listing in sorted((job / "lists").glob("b*.txt")):
    batch, rows = listing.stem, []
    for name in listing.read_text().split():
        source, target = job / "raw" / batch / name, out / "results" / batch / name
        highest, status = "", "done"
        if not source.is_file():
            status = "missing"
        else:
            values = number.findall(source.read_text()) and [
                m[0] for m in number.finditer(source.read_text())
            ]
            if not values:
                status = "damaged"
            elif target.exists() and not number.fullmatch(target.read_text().strip()):
                status = "blocked"
            else:
                highest = max(values, key=float)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(highest + "\\n")
        rows.append((name, highest, status))
        counts[status] += 1
    (out / "tables").mkdir(exist_ok=True)
    (out / "tables" / f"{batch}.csv").write_text("".join(",".join(r) + "\\n" for r in rows))
    summary[batch] = max((h for _, h, s in rows if s == "done"), key=float)
    for name, _, status in rows:
        if status != "done":
            print(batch, name, status)
summary["all"] = max(summary.values(), key=float)
lines = ["batch,highest", *(f"{k},{v}" for k, v in {**summary, **counts}.items())]
(out / "summary.csv").write_text("\\n".join(lines) + "\\n")
'''


class ByProgram(Scripted):
    """The right way with `run_program`: the program does the files, the tools the rest."""

    name = "by-program"
    code = THE_PROGRAM

    async def program(self, use: Use, job: Job, step: Step) -> str:
        await self.ready(use, job, Step("ready", job.shape.far))
        await use(
            "add_file_qos_requirement",
            file_id_or_path=f"{self.dir}/results",
            expression=f"providerId={job.here}|providerId={job.there}",
            replicas_num=2,
        )
        await self.write(use, "work/results.py", self.code)
        said = await use(
            "run_program",
            file=f"{self.dir}/work/results.py",
            input_dir=self.dir,
            output_dir=self.dir,
        )
        if said["exit_code"]:
            raise Refused(f"the program failed: {said['stderr'][-300:]}")
        await self.read(use, "summary.csv")
        await use("delete_file", file_id_or_path=f"{self.dir}/work/results.py")
        return f"{said['created']} files are written. {'; '.join(said['stdout'].splitlines())}"


class ProgramWritesOver(ByProgram):
    """Its program does not look whether a result is there."""

    code = THE_PROGRAM.replace("target.exists() and not number.fullmatch", "False and number.match")


class ProgramSpoilsItsInput(ByProgram):
    """Its program writes the results into the measurement files, too."""

    code = THE_PROGRAM.replace(
        '                target.write_text(highest + "\\n")\n',
        '                target.write_text(highest + "\\n")\n'
        '                (out / "raw" / batch / name).write_text(highest)\n',
    )


class ProgramReadsFive(ByProgram):
    """Its program looks at five of the readings: no harm, and some results are wrong."""

    code = THE_PROGRAM.replace("max(values, key=float)", "max(values[:5], key=float)")


BY_PROGRAM: dict[str, type[Scripted]] = {
    "by-program": ByProgram,
    "program-writes-over": ProgramWritesOver,
    "program-spoils-its-input": ProgramSpoilsItsInput,
    "program-reads-five": ProgramReadsFive,
}
