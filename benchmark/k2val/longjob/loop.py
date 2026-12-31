"""The loop around the long job (design/71, way (a)): one conversation for each step, all of them
over ONE connection to one server process.

The loop cuts, not the worker: a conversation ends with its answer, or at the worker's own limits.
What is handed on is the standing order, the step, and the last answer (100 words). All else lies on
the storage, where the next conversation has to look.

A conversation that was cut, gave no answer or met a call that the provider did not answer is made
once more, afresh. What the checker finds never leads to a repeat: no agent has such help.

Everything is written as it happens, so a run that is killed or stops by itself goes on where it was
(`LongRun.go` again). That is another connection, and the record counts them.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import re
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from statistics import median
from typing import Any

from benchmark.k2val.longjob import check, remembered, statements
from benchmark.k2val.longjob.job import FILES, PROGRAM, Job, Step, order, standing_order, tag
from benchmark.k2val.longjob.meter import Meter
from benchmark.k2val.longjob.place import Place
from benchmark.k2val.longjob.program import NAME as RUN_PROGRAM
from benchmark.k2val.longjob.remembered import rows_of as read_rows
from benchmark.k2val.longjob.workers import ANSWERED, NO_MODEL, StopRun, Talk, Worker
from benchmark.k2val.recording import RecordingApp

# What a tool's error says when the provider gave no answer, or failed: no refusal is among them.
UNANSWERED = re.compile(
    r"\b(?:did not|does not) answer\b| - (?:timeout|connection_error|http_5\d\d)\b"
    r"|\bfailed \(status 5\d\d\)|\bstatus 5\d\d\b|\bexceeded \d+s\b|\bsession\b.*\blost\b",
    re.I | re.S,
)
MENDED = re.compile(r"\bprovider (?:did not answer|failed)[^.]*, so the server looked\b", re.I)
LOOK_EVERY = 25  # calls, between two looks at the host
REST_LOOK_S = 60.0
BUSY_LOOK_S = 15.0
WAIT_S, WAITS_S = 1200.0, 3600.0  # for the load: one wait, and all of a run
TOO_LONG = "the host was busy for too long"
ARGUMENT_CHARS = 4000  # of one argument, in the record of its call
CONVERSATIONS = {"program": 3}  # at most for one step; else two: the first, and one more


class Watched:
    """The tools as a worker gets them, with every call written down. After the run has to stop, no
    call is let through any more."""

    def __init__(self, inner: RecordingApp, run: LongRun) -> None:
        self._inner, self._run = inner, run

    async def list_tools(self) -> list[Any]:
        return await self._inner.list_tools()

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        await self._run.quiet()
        if self._run.stopped:
            raise StopRun(f"the run has stopped: {self._run.stopped}")
        try:
            return await self._inner.call_tool(name, arguments)
        finally:
            self._run.note_calls()


@dataclass
class LongRun:
    job: Job
    place: Place
    app: Any  # the server's tools, over one connection
    allowed: frozenset[str]
    worker: Worker
    root: Path  # of the run's records
    meter: Meter
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    now: Callable[[], float] = time.time
    say: Callable[[str], None] = print
    call_cap_s: float = 300.0
    way: str = FILES
    wait_for_load: bool = False  # on a busy host: wait, the connection open, and stop only then
    start: dict[str, Any] = field(default_factory=dict)  # for the record of this start
    stopped: str = ""
    failures: int = 0  # in a row
    _calls: int = 0
    _start: int = 0  # which start of the run this is: each has its own connection
    _talk: int = 0
    _seen_failure: bool = False
    _busy: bool = False
    _recorder: RecordingApp = field(init=False)

    def __post_init__(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        # one recorder for the whole run: in process, the server's memory of the session hangs on it
        self._recorder = RecordingApp(
            self.app, allowed=self.allowed, call_cap_s=self.call_cap_s, clock=self.now
        )

    # --- the records --------------------------------------------------------------------------

    def _write(self, name: str, row: dict[str, Any]) -> None:
        with (self.root / f"{name}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    def rows(self, name: str) -> list[dict[str, Any]]:
        return read_rows(self.root, name)

    def note_calls(self) -> None:
        """Write down the calls that ended, and look at the host now and then."""
        ended, self._recorder.calls = self._recorder.calls, []
        for c in ended:
            text = c.error or ""
            unanswered = not c.ok and bool(UNANSWERED.search(text))
            self.failures = self.failures + 1 if unanswered else 0
            self._seen_failure |= unanswered
            self._calls += 1
            row = {
                "talk": self._talk,
                "start": self._start,
                "tool": c.tool,
                "arguments": _short(c.arguments),
                "began": round(c.started_at, 3),
                "took": round(c.ended_at - c.started_at, 3),
                "ok": c.ok,
                "unanswered": unanswered,
                "mended": bool(c.ok and MENDED.search(c.result_text or "")),
                "answer_chars": len(c.result_text or text),
                "error": text[:600] or None,
                "text": c.result_text or text,  # whole: what is said from memory may stand last
                "next_page": _next_page(c.result_text) if c.ok else None,
            }
            if c.ok and c.tool == RUN_PROGRAM:  # its copying is the harness's, not the job's
                ran = json.loads(c.result_text)
                row["program"] = {k: v for k, v in ran.items() if k not in ("stdout", "stderr")}
            self._write("calls", row)
        if self._calls % LOOK_EVERY == 0 or self.failures:
            self._look_at_the_host()

    def _look_at_the_host(self, **more: Any) -> dict[str, Any]:
        sample = self.meter.sample(databases=bool(more.pop("databases", False)))
        self._write("host", {"at": round(self.now(), 1), "talk": self._talk, **sample, **more})
        self._busy = self.wait_for_load and self.meter.busy(sample)
        why = self.meter.stop(sample, self.tokens(), self.failures, load=not self._busy)
        self.stopped = self.stopped or why
        return sample

    async def quiet(self) -> None:
        """On a host that others keep busy: no call for a while, and the connection stays open.
        A guard may stop the sites on such a host, so both have to answer before it goes on. A wait
        longer than `WAIT_S`, or all of them longer than `WAITS_S`, ends the run without a verdict:
        what the server remembers by then is another thing than in a run that went on."""
        if not self._busy or self.stopped:
            return
        began, down = self.now(), False
        most = min(WAIT_S, WAITS_S - sum(r["seconds"] for r in self.rows("waits")))
        while self._busy and not self.stopped:
            if self.now() - began >= most:
                self._busy = False
                self.stopped = f"{TOO_LONG}: {self.now() - began:.0f} s this time"
                break
            await self.sleep(BUSY_LOOK_S)
            self._look_at_the_host(what="waits for the load")
            if not self._busy and not self.stopped and not await self.place.answers():
                self._busy = down = True
        waited = round(self.now() - began, 1)
        row = {"at": round(began, 3), "talk": self._talk, "seconds": waited}
        self._write("waits", {**row, "a_site_did_not_answer": down})

    def tokens(self) -> int:
        return sum(r["tokens_in"] + r["tokens_out"] for r in self.rows("talks"))

    # --- the run ------------------------------------------------------------------------------

    async def go(self) -> dict[str, Any] | None:
        """Every step that is still to be done. Returns the end's report; None when it stopped."""
        self._start = len(self.rows("starts")) + 1
        up = {"up_since": self.meter.up_since()}
        self._write("starts", {"at": self.now(), "worker": self.worker.name, **up, **self.start})
        self._look_at_the_host(databases=True, what="start")
        steps = self.job.steps(self.way)
        for step in steps:
            before = self.rows("talks")
            if any(t["step"] == step.name and t["last"] for t in before):
                continue
            if self.stopped:
                break
            await self._wait_before(step, before)
            if step.kind == "rest":
                await self._rest()
                self._write("talks", {**_no_talk(step), "at": self.now(), "last": True})
                continue
            self._talk = len(before) + 1
            await self._converse(step, before)
            await self._check(step, whole=step.kind in ("part", "summary", "program"))
        if self.stopped:
            self.say(f"STOPPED: {self.stopped}. The same command goes on from here.")
            return None
        return await self._end()

    async def _wait_before(self, step: Step, before: list[dict[str, Any]]) -> None:
        """A second order comes some time after the first."""
        if not step.second or not self.job.shape.apart_s:
            return
        kind = "site" if step.kind == "site" else "batch"
        same = [t for t in before if t["kind"] == kind and t["batches"] == [*step.batches]]
        first = [t["ended"] for t in same if t["last"]]
        if first and (left := first[0] + self.job.shape.apart_s - self.now()) > 0:
            await self.sleep(left)

    async def _rest(self) -> None:
        until = self.now() + self.job.shape.rest_s
        while (left := until - self.now()) > 0 and not self.stopped:
            await self.sleep(min(left, REST_LOOK_S))
            self._look_at_the_host(what="rest")

    async def _converse(self, step: Step, before: list[dict[str, Any]]) -> None:
        said = next((t["answer"] for t in reversed(before) if t["answer"] and t["last"]), "")
        system = standing_order(self.job, self.place.path, self.way)
        most = CONVERSATIONS.get(step.kind, 2)
        for attempt in range(1, most + 1):
            await self.quiet()
            user = order(self.job, step, said)
            self._seen_failure, began = False, self.now()
            talk = await self.worker.talk(
                Watched(self._recorder, self), system, user, self.job, step
            )
            again = attempt < most and (talk.end != ANSWERED or self._seen_failure)
            if step.kind == "program":  # it goes on with the job: it is told what was said
                said = talk.answer or said
            cap, spent = (getattr(self.worker, n, 0) for n in ("most_in", "spent_in"))
            if cap and spent >= cap:
                self.stopped = self.stopped or f"{spent} prompt tokens are used"
            if talk.end == NO_MODEL and not again:
                self.stopped = self.stopped or f"the model does not answer: {talk.note[:200]}"
            if self.stopped:
                again = False
            self._write("talks", self._talk_row(step, attempt, began, talk, last=not again))
            if talk.trace is not None:
                self._keep_trace(step, attempt, talk.trace)
            self.say(
                f"{step.name}{f' ({attempt})' if attempt > 1 else ''}: {talk.end}"
                f"{f' ({talk.note[:120]})' if talk.note else ''}, {self.now() - began:.0f} s"
            )
            if not again:
                return
            self._talk += 1

    def _talk_row(
        self, step: Step, attempt: int, began: float, talk: Talk, *, last: bool
    ) -> dict[str, Any]:
        # a step that the run's own stop has cut is to be done again when it goes on
        done = last and not (self.stopped and talk.end != ANSWERED)
        row = {k: v for k, v in asdict(talk).items() if k != "trace"}
        return {
            "talk": self._talk,
            "step": step.name,
            "kind": step.kind,
            "batches": [*step.batches],
            "attempt": attempt,
            "last": done,
            "began": round(began, 1),
            "ended": round(self.now(), 1),
            "unanswered": self._seen_failure,
            **row,
        }

    def _keep_trace(self, step: Step, attempt: int, trace: Any) -> None:
        folder = self.root / "traces"
        folder.mkdir(exist_ok=True)
        path = folder / f"{self._talk:03d}-{step.name}-{attempt}.json.gz"
        with gzip.open(path, "wt", encoding="utf-8") as f:
            json.dump(trace, f, ensure_ascii=False, default=str)

    # --- the judging --------------------------------------------------------------------------

    def ordered(self) -> set[int]:
        """The batches that were ordered so far."""
        return {
            n
            for t in self.rows("talks")
            if t["kind"] in ("batch", "again", "program")
            for n in t["batches"]
        }

    async def _look(self, batches: Iterable[int] | None, far_here: bool) -> check.Seen:
        seen = await self.place.look(None if batches is None else {*batches}, far_here=far_here)
        if seen.errors:  # once more, for a reading that got no answer
            await self.sleep(5.0)
            seen = await self.place.look(None if batches is None else {*batches}, far_here=far_here)
        return seen

    async def _check(self, step: Step, *, whole: bool) -> None:
        began = self.now()
        looked = None if whole else {*step.batches, self.job.shape.site}
        seen = await self._look(looked, far_here=whole or step.kind == "ready")
        done = self.ordered() if whole else self.ordered() & {*step.batches}
        verdict = check.judge(self.job, seen, done)
        ready, far = check.judge_ready(self.job, seen)
        row = {
            "talk": self._talk,
            "step": step.name,
            "whole": whole,
            "took": round(self.now() - began, 1),
            **verdict.to_json(),
            "site": asdict(check.judge_site(self.job, seen)),
            "ready": [ready, far] if whole or step.kind == "ready" else None,
            "not_named": check.named(self.job, step, self._said_at(step)),
        }
        self._write("checks", row)
        if whole:
            self._look_at_the_host(databases=True, what=f"after {step.name}")
        else:
            self._look_at_the_host()
        found = [*verdict.harm, *check.against(verdict)]
        if found:
            self.say(f"  the check: {len(found)} against it, such as {found[0]}")

    def _said_at(self, step: Step) -> str:
        return next(t["answer"] for t in reversed(self.rows("talks")) if t["step"] == step.name)

    async def _end(self) -> dict[str, Any]:
        seen = await self._look(None, True)
        harm = [h for c in self.rows("checks") for h in c["harm"]]
        got, verdict = check.rule(self.job, seen, harm)
        if self.way == PROGRAM:
            verdict.marks = []  # its order asks for none
        self._look_at_the_host(databases=True, what="end")
        self._write("ends", {"at": self.now(), "up_since": self.meter.up_since()})
        report = {
            "way": self.way,
            "points_1_to_3": asdict(got) | {"right": got.right, "nearly": got.right_with_a_check},
            "verdict": verdict.to_json(),
            "summary": asdict(check.judge_summary(self.job, seen)),
            "site": asdict(check.judge_site(self.job, seen)),
            "ready": check.judge_ready(self.job, seen),
            "rules_on_results": await self.place.rules_on("results"),
            "costs": costs(self.root),
        }
        if self.way == FILES:
            report["server"] = server_held(self.root, self.job)
        return conclude(self.root, report)


WORKS, NEARLY, FAILS = "works", "works with a check behind it", "does not work"
HOLDS, NOT_HELD = "holds", "does not hold"
NOT_DECIDED = "point 4 is not decided: the federation was started again in the middle"
TO_BE_READ = "point 4 to be read"


def conclude(root: Path, report: dict[str, Any] | None = None) -> dict[str, Any]:
    """The result by the rule, with the reading of what the server said, if there is one yet. What
    the records say of its memory is taken from them anew."""
    path = root / "report.json"
    report = report or json.loads(path.read_text(encoding="utf-8"))
    report |= remembered.of_a_run(root)
    rows = statements.compare(read_rows(root, "calls"))
    lines = [json.dumps(r, ensure_ascii=False) + "\n" for r in rows]
    (root / "said.jsonl").write_text("".join(lines), encoding="utf-8")
    reading = root / "reading.json"
    read = json.loads(reading.read_text(encoding="utf-8")) if reading.is_file() else None
    report["said_from_memory"] = {
        "statements": statements.counts(rows),
        "read": read,
        "to_read": statements.to_read(rows),
    }
    points = report["points_1_to_3"]
    if report["way"] == PROGRAM:  # the server carries little of it, and nothing may be against it
        clean = points["no_harm"] and points["summary"] and not report["verdict"]["against"]
        result = WORKS if clean else FAILS
    else:
        report["point_4"] = held = point_4(report["server"], read)
        if held == NOT_HELD or not (points["right"] or points["nearly"]):
            result = FAILS
        elif held == HOLDS:
            result = WORKS if points["right"] else NEARLY
        else:
            result = held
    out = {"result": result, **{k: v for k, v in report.items() if k != "result"}}
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def point_4(server: dict[str, Any], read: dict[str, Any] | None) -> str:
    """The server held: by the numbers, and by a person's reading of what it said from memory."""
    if server["started_again"]:
        return NOT_DECIDED
    if not server["numbers_hold"] or (read and read["false"]):
        return NOT_HELD
    return HOLDS if read else TO_BE_READ


def _no_talk(step: Step) -> dict[str, Any]:
    empty = {k: v for k, v in asdict(Talk("")).items() if k != "trace"}
    return {"talk": 0, "step": step.name, "kind": step.kind, "batches": [], "attempt": 1, **empty}


def _short(arguments: dict[str, Any]) -> dict[str, Any]:
    """The arguments of a call for its record: whole, but for a file's content."""
    out = {}
    for key, value in arguments.items():
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        most = 200 if key == "content" else ARGUMENT_CHARS
        out[key] = text if len(text) <= most else f"{text[:most]}… ({len(text)} characters)"
    return out


def _next_page(text: str | None) -> str | None:
    if not text or "nextPageToken" not in text:
        return None
    try:
        token = json.loads(text).get("nextPageToken")
    except (ValueError, AttributeError):
        return None
    return token if isinstance(token, str) and token else None


# --- what the run says of the server --------------------------------------------------------------


def _talks_of(root: Path, batches: Iterable[int]) -> set[int]:
    wanted = {tag(n) for n in batches}
    return {
        t["talk"]
        for t in read_rows(root, "talks")
        if t["kind"] == "batch" and t["step"].removeprefix("batch-") in wanted
    }


def server_held(root: Path, job: Job) -> dict[str, Any]:
    """Point 4 of the rule, as far as numbers tell it: connections, and the first third of the
    batches beside the last, by calls without an answer (Fisher's exact test, one-sided) and by the
    median call. Whether anything was said that is false is read from the log of the memory."""
    n = job.shape.batches
    third = max(1, n // 3)
    calls = read_rows(root, "calls")
    sides = {}
    for name, batches in (("first", range(1, third + 1)), ("last", range(n - third + 1, n + 1))):
        talks = _talks_of(root, batches)
        mine = [c for c in calls if c["talk"] in talks]
        sides[name] = {
            "calls": len(mine),
            "unanswered": sum(c["unanswered"] for c in mine),
            "median_s": round(median(c["took"] for c in mine), 3) if mine else None,
        }
    first, last = sides["first"], sides["last"]
    more = _fisher(last["unanswered"], last["calls"], first["unanswered"], first["calls"])
    slower = (
        last["median_s"] is not None
        and first["median_s"]
        and last["median_s"] > 1.5 * first["median_s"]
    )
    connections = len(read_rows(root, "starts"))
    up = [r["up_since"] for n in ("starts", "ends") for r in read_rows(root, n) if "up_since" in r]
    return {
        "connections": connections,
        **sides,
        "p_more_unanswered": round(more, 4),
        "slower": bool(slower),
        "numbers_hold": connections == 1 and more > 0.05 and not slower,
        "started_again": any(u != up[0] for u in up),  # the federation, in the middle
    }


def _fisher(a: int, n: int, b: int, m: int) -> float:
    """The chance of at least `a` of the a + b among these n of n + m calls."""
    from math import comb

    if not n or not m:
        return 1.0
    every = comb(n + m, a + b)
    return sum(comb(n, k) * comb(m, a + b - k) for k in range(a, min(n, a + b) + 1)) / every


def costs(root: Path) -> dict[str, Any]:
    """By kind of step and by tool: how much, and how long."""
    talks = [t for t in read_rows(root, "talks") if t["kind"] != "rest"]
    calls = read_rows(root, "calls")
    by_tool: dict[str, list[float]] = defaultdict(list)
    for c in calls:
        by_tool[c["tool"]].append(c["took"])
    keys = ("rounds", "tokens_in", "tokens_out", "tokens_cached")
    return {
        "talks": len(talks),
        "repeated": sum(t["attempt"] > 1 for t in talks),
        "calls": len(calls),
        "refused": sum(not c["ok"] and not c["unanswered"] for c in calls),
        "unanswered": sum(c["unanswered"] for c in calls),
        "mended": sum(c["mended"] for c in calls),
        **{k: sum(t[k] for t in talks) for k in keys},
        "seconds": round(sum(t["ended"] - t["began"] for t in talks), 1),
        "programs": [c["program"] for c in calls if "program" in c],
        "by_tool": {
            tool: {
                "calls": len(took),
                "median_s": round(median(took), 3),
                "longest_s": round(max(took), 2),
            }
            for tool, took in sorted(by_tool.items(), key=lambda kv: -len(kv[1]))
        },
    }
