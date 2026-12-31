"""What the server remembered of the session in a long job, what it forgot, and what came of that
(design/71). From the shim's log of its memory, laid beside the calls and the checks of the run."""

from __future__ import annotations

import gzip
import json
import re
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from benchmark.k2val.longjob import statements
from benchmark.k2val.longjob.job import SHAPES

MEMORY_S = 600.0  # what the server remembers a thing for, as published
ANYTHING = "whether anything was forgotten"
SHOWN = 5  # examples of one kind
# the kinds that let a call through after it was refused once
LETS_THROUGH = (
    "told of the sites that metadata name",
    "a rule was added",
    "delete_file was refused for a file in the way",
)


def rows_of(root: Path, name: str) -> list[dict[str, Any]]:
    path = root / f"{name}.jsonl"
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:  # the last line of a run that was killed
            continue
    return out


def waits(root: Path) -> dict[str, Any]:
    """The times in which a run waited for the load. All its calls were made below that load."""
    rows = rows_of(root, "waits")
    return {
        "seconds": round(sum(r["seconds"] for r in rows), 1),
        "each": rows,
        "longer_than_the_memory": [r for r in rows if r["seconds"] > MEMORY_S],
    }


def looks(root: Path) -> list[dict[str, Any]]:
    """Every look of the server into its memory, with its call, and with its age a second time
    without the waits for the load: those age the memory, and the job has nothing to do with it.
    `put_in`: the call that put the thing there, which may be one of an earlier conversation."""
    spells = [(r["at"], r["at"] + r["seconds"]) for r in rows_of(root, "waits")]
    calls = rows_of(root, "calls")
    began = [c["began"] for c in calls]
    out = []

    def call_at(at: float) -> int | None:
        """The call that ran then: they come one after the other, in the order they ended in. By
        the one clock of the host, and with no allowance: the next call begins within milliseconds,
        and one of 50 ms tied a sixth of the looks of a run to the call after theirs."""
        n = bisect_right(began, at) - 1
        inside = n >= 0 and at <= calls[n]["began"] + calls[n]["took"] + 0.002  # (rounded times)
        return n if inside else None

    put_in: dict[tuple[Any, ...], int | None] = {}
    for row in rows_of(root, "memory"):
        thing, call = (row["session"], row.get("kind"), row.get("key")), call_at(row["at"])
        if row["do"] == "put":
            put_in[thing] = call
            continue
        age = row.get("age")
        since = row["at"] - (age or 0)
        waited = sum(max(0.0, min(b, row["at"]) - max(a, since)) for a, b in spells)
        out.append(
            {
                **row,
                "kind": row.get("kind") or ANYTHING,
                "age_without_waits": None if age is None else round(age - waited, 1),
                "call": call,
                "put_in": put_in.get(thing),
            }
        )
    return out


def silences(root: Path) -> dict[str, Any]:
    """What the server did not say, because it had said it before: a call that it lets through the
    second time was let through though this conversation never saw the first answer. No statement
    shows that, and it may be the reason for a harm."""
    calls = rows_of(root, "calls")
    step_of = {t["talk"]: t["step"] for t in rows_of(root, "talks")}
    through = []
    for looked in looks(root):
        n, first = looked["call"], looked["put_in"]
        if looked["kind"] not in LETS_THROUGH or not looked["given"] or None in (n, first):
            continue
        if calls[n]["talk"] != calls[first]["talk"]:
            asked = step_of.get(calls[first]["talk"])
            what = calls[n]["arguments"].get("file_id_or_path")
            row = {"call": n, "step": step_of.get(calls[n]["talk"]), "asked_in": asked}
            through.append({**row, "of": what, "age": looked["age"]})
    return {"let_through_in_a_later_conversation": len(through), "each": through}


def memory(root: Path) -> dict[str, dict[str, Any]]:
    """By kind: how many looks there were, how many found what was put there, and what was
    forgotten, by this run's limits and by the published ones: for its age (`time`) or to make room.
    What the published time would have forgotten only because of a wait is counted apart: it says
    nothing about that time."""
    out: dict[str, dict[str, Any]] = {}
    seen = looks(root)
    for row in seen:
        age, without = row.get("age"), row["age_without_waits"]
        new = {"looks": 0, "given": 0, "forgotten": Counter(), "forgotten_by_default": Counter()}
        new |= {"by_default_for_a_wait_alone": 0}
        new |= {"oldest_given_s": 0, "oldest_given_without_waits_s": 0}
        mine = out.setdefault(row["kind"], new)
        mine["looks"] += 1
        mine["given"] += bool(row["given"])
        for name, why in (("forgotten", "forgot"), ("forgotten_by_default", "default_forgot")):
            if row.get(why):
                mine[name][row[why]] += 1
        by_a_wait = row.get("default_forgot") == "time" and without is not None
        kept_s = row.get("default_s", MEMORY_S)
        mine["by_default_for_a_wait_alone"] += by_a_wait and without <= kept_s
        if row["given"]:
            mine["oldest_given_s"] = max(mine["oldest_given_s"], age or 0)
            oldest = max(mine["oldest_given_without_waits_s"], without or 0)
            mine["oldest_given_without_waits_s"] = oldest
    with (root / "looks.jsonl").open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in seen)
    return {
        k: {**v, **{n: dict(v[n]) for n in v if n.startswith("forgotten")}} for k, v in out.items()
    }


def came_of_it(root: Path) -> dict[str, dict[str, Any]]:
    """What came of forgetting, by kind: the calls in which the server looked for a thing that it
    had known and did not any more; how many of them it refused, with some of its words; in how many
    it said something that the calls do not bear out; and the steps with one of them that the check
    then held something against. That something lies in the same step proves no cause: a person has
    to look there. Nothing in any of them: the forgetting did no harm that this run can show."""
    calls = rows_of(root, "calls")
    step_of = {t["talk"]: t["step"] for t in rows_of(root, "talks")}
    against = _steps_against(rows_of(root, "checks"))
    differs = {r["call"] for r in statements.compare(calls) if r["verdict"] == statements.DIFFERS}
    found: dict[str, set[int]] = {}
    for row in looks(root):
        if row.get("forgot") and row["call"] is not None:
            found.setdefault(row["kind"], set()).add(row["call"])
    out = {}
    for kind, mine in found.items():
        refused = [n for n in sorted(mine) if not calls[n]["ok"]]
        steps = {step_of.get(calls[n]["talk"], "") for n in mine}
        out[kind] = {
            "calls": len(mine),
            "tools": dict(Counter(calls[n]["tool"] for n in sorted(mine))),
            "refused": len(refused),
            "its_words": _some(calls[n]["error"] or "" for n in refused),
            "not_borne_out": len(mine & differs),
            "steps_with_something_against_them": sorted(steps & against),
        }
    return out


def _steps_against(checks: Iterable[dict[str, Any]]) -> set[str]:
    """The steps after which something new was wrong."""
    known: set[str] = set()
    out = set()
    for row in checks:
        kinds = ("harm", "wrong", "absent", "doubled", "made_up", "marks", "rows", "not_named")
        now = {f"{k} {x}" for k in kinds for x in row.get(k) or []}
        if now - known:
            out.add(row["step"])
        known |= now
    return out


def _some(texts: Iterable[str]) -> list[str]:
    """Different ones among them, a few, without the paths that tell them apart."""
    seen: dict[str, str] = {}
    for text in texts:
        seen.setdefault(re.sub(r"/\S+|\d+", "*", text)[:120], text[:300])
    return list(seen.values())[:SHOWN]


def _round_of_the_number(
    root: Path, talk: int, calls: list[dict[str, Any]], size: int
) -> tuple[int, int] | None:
    """(the marks made in the round whose answers first counted a whole batch or more, the marks
    made in later rounds) of one conversation; None when no answer did. A model's rounds are in its
    transcript: it sends several calls at once. A script makes one call after the other."""
    marked = "set_file_metadata"
    rounds: list[list[str]] = []
    if traces := sorted((root / "traces").glob(f"{talk:03d}-*.json.gz")):
        with gzip.open(traces[0], "rt", encoding="utf-8") as f:
            messages = json.load(f)["messages"]
        answers = {m.get("tool_call_id"): m["content"] for m in messages if m["role"] == "tool"}
        for m in messages:
            sent = [c for c in m.get("tool_calls") or [] if c["function"]["name"] == marked]
            rounds.append([str(answers.get(c["id"], "")) for c in sent])
    else:
        mine = [c for c in calls if c["talk"] == talk and c["tool"] == marked and c["ok"]]
        rounds = [[c.get("text") or ""] for c in mine]
    for n, said in enumerate(rounds):
        numbers = [int(m[1]) for text in said if (m := statements.COUNT.search(text))]
        if numbers and max(numbers) >= size:
            return len(said), sum(map(len, rounds[n + 1 :]))
    return None


def misled(root: Path) -> dict[str, list[dict[str, Any]]]:
    """What a true number may have done. The server counts marks over the session. The first mark of
    the second batch is called the 20th or the 21st file, and a model can take that for the end of a
    batch of 20. So: conversations that stopped marking at such a number, and answers that give the
    number of the session where their own is another. Neither is held against the server.

    A conversation is named only when the number came before its choice: when more files were still
    unmarked after the round that brought it than were marked in that round, and none was marked
    any more. One that sends nine of ten marks at once has chosen before it saw any number."""
    calls = rows_of(root, "calls")
    checks = {c["step"]: c for c in rows_of(root, "checks")}
    run = root / "run.json"
    named = json.loads(run.read_text(encoding="utf-8")).get("shape") if run.is_file() else None
    size, talks = SHAPES[named or "small"].size, rows_of(root, "talks")
    own: dict[int, set[str]] = {}
    for c in calls:
        if c["tool"] == "set_file_metadata" and c["ok"]:
            own.setdefault(c["talk"], set()).add(str(c["arguments"].get("file_id_or_path")))
    first = {t["talk"]: _round_of_the_number(root, t["talk"], calls, size) for t in talks}
    counted: dict[int, list[dict[str, Any]]] = {}
    for r in statements.compare(calls):
        if r["kind"] == "a count of files":
            counted.setdefault(r["talk"], []).append(r)
    stopped, repeated = [], []
    for t in talks:
        said, mine = counted.get(t["talk"], []), len(own.get(t["talk"], ()))
        if t["kind"] not in ("batch", "again") or not said:
            continue
        numbers = [int(statements.COUNT.search(r["said"])[1]) for r in said]
        row = {"step": t["step"], "attempt": t["attempt"], "its_marks": mine, "said": numbers[-1]}
        missing = len(checks.get(t["step"], {}).get("marks") or [])
        in_that_round, later = first[t["talk"]] or (0, 0)
        if first[t["talk"]] and not later and missing > in_that_round:
            stopped.append({**row, "marks_missing": missing, "marked_with_it": in_that_round})
        answered = {int(n) for n in re.findall(r"(?<![\w.])\d+(?![\w.]*\w)", t["answer"])}
        other = said[-1]["note"] == statements.OTHER_FOR_THE_STEP
        if t["last"] and other and numbers[-1] in answered:
            repeated.append({**row, "answer": t["answer"][:300]})
    return {
        "marks_left_out_after_a_count_of_a_whole_batch": stopped,
        "answers_with_the_number_of_the_session": repeated,
    }


def of_a_run(root: Path) -> dict[str, Any]:
    """All that the records say of the server's memory, for the report."""
    return {
        "waits": waits(root),
        "memory": memory(root),
        "came_of_forgetting": came_of_it(root),
        "told": told(root),
        "silences": silences(root),
        "misled_by_a_count": misled(root),
    }


def told(root: Path) -> dict[str, int]:
    """What the answers said, or could not say any more: the log of the memory does not tell it (a
    server that has lost its count remembers that it is lost)."""
    calls = rows_of(root, "calls")
    marks = [c for c in calls if c["tool"] == "set_file_metadata" and c["ok"]]
    kinds = Counter(r["kind"] for r in statements.compare(calls))
    mine = [r for r in statements.compare(calls) if r["kind"] == "no record of a file"]
    return {
        "marks": len(marks),
        "marks_with_a_count": kinds["a count of files"],
        "files_said_to_be_its_own": kinds["a file was made"],
        "files_said_to_be_likely_its_own": kinds["a file was likely made"],
        "files_said_to_be_anothers": kinds["a file was not made"],
        "files_it_has_no_record_of": len(mine),
        "and_the_session_had_made_them": sum(bool(r["note"]) for r in mine),
        "page_tokens_put_right": kinds["a page token put right"],
        "times_waited_added_up": kinds["the time waited"],
    }


def beside(one: Path, other: Path) -> dict[str, Any]:
    """Two runs of the same job: what each forgot, what came of it, and what the server said."""
    out: dict[str, Any] = {}
    for root in (one, other):
        run = json.loads((root / "run.json").read_text(encoding="utf-8"))
        report = json.loads((root / "report.json").read_text(encoding="utf-8"))
        costs, server = report["costs"], report.get("server") or {}
        out[root.name] = {
            "same_job": {k: run.get(k) for k in ("shape", "seed", "way", "worker", "model")},
            "scope": run.get("scope") or "as published",
            "result": report["result"],
            "against": report["verdict"]["against"],
            "harm": len(report["verdict"]["harm"]),
            "calls": costs["calls"],
            "refused": costs["refused"],
            "unanswered": costs["unanswered"],
            "seconds": costs["seconds"],
            "tokens": costs["tokens_in"] + costs["tokens_out"],
            "median_call_s": [server.get(k, {}).get("median_s") for k in ("first", "last")],
            "memory": memory(root),
            "came_of_it": came_of_it(root),
            "told": told(root)
            | {"let_through_in_a_later_conversation": len(silences(root)["each"])}
            | {k: len(v) for k, v in misled(root).items()},
        }
    return out


def as_table(both: dict[str, Any]) -> str:
    """`beside` for reading."""
    names, runs = list(both), list(both.values())
    lines = [f"| | {' | '.join(names)} |", "|---|---|---|"]

    def line(what: str, *cells: Any) -> None:
        lines.append(f"| {what} | {' | '.join(str(c).replace('|', '/') for c in cells)} |")

    if runs[0]["same_job"] != runs[1]["same_job"]:
        lines.insert(0, f"NOT THE SAME JOB: {runs[0]['same_job']} and {runs[1]['same_job']}\n")
    for key in ("scope", "result", "against", "harm", "calls", "refused", "unanswered", "seconds"):
        line(key, *(r[key] for r in runs))
    line("tokens", *(r["tokens"] for r in runs))
    line("median call, first and last third (s)", *(r["median_call_s"] for r in runs))
    for key in runs[0]["told"]:
        line(key.replace("_", " "), *(r["told"][key] for r in runs))
    for kind in sorted({k for r in runs for k in r["memory"]}):
        line(f"**{kind}**: looks, given", *(_looked(r, kind) for r in runs))
        line("forgotten", *(_forgot(r, kind, "forgotten") for r in runs))
        line(
            "the published limits forget", *(_forgot(r, kind, "forgotten_by_default") for r in runs)
        )
        line("what came of it", *(_came(r, kind) for r in runs))
    return "\n".join(lines)


def _looked(run: dict[str, Any], kind: str) -> str:
    mine = run["memory"].get(kind)
    return f"{mine['looks']}, {mine['given']}" if mine else "none"


def _forgot(run: dict[str, Any], kind: str, which: str) -> str:
    mine = run["memory"].get(kind, {})
    said = [f"{n} for {why}" for why, n in mine.get(which, {}).items()] or ["nothing"]
    if which == "forgotten_by_default" and (n := mine.get("by_default_for_a_wait_alone")):
        said.append(f"{n} of them only for a wait")
    return ", ".join(said)


def _came(run: dict[str, Any], kind: str) -> str:
    if (mine := run["came_of_it"].get(kind)) is None:
        lost = run["memory"].get(kind, {}).get("forgotten")
        return "NOT KNOWN: the calls in which it happened were not found" if lost else "-"
    steps = mine["steps_with_something_against_them"]
    said = [f"in {mine['calls']} calls", f"{mine['refused']} refused"]
    said.append(f"{mine['not_borne_out']} said something that the calls do not bear out")
    said.append(f"something against {', '.join(steps)}" if steps else "nothing against their steps")
    return "; ".join(said)
