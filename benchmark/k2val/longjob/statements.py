"""What the server said from its memory of the session, beside what the calls of the run show
(design/71, point 4 of the rule). The code compares what it can, and a person reads the rest: every
statement that differs or could not be compared, and a sample of the others.

Four things are said from memory: on how many files the same metadata were set, who made a file that
is in the way, how long the calls for the same files waited in all, and that a page token was put
right. The calls are those of one connection, since the memory is.
"""

from __future__ import annotations

import json
import math
import random
import re
from collections.abc import Iterable
from typing import Any

AGREES, DIFFERS, NOT_COMPARED = "agrees", "differs", "not compared"
SAMPLE = 50  # of those that agree
COUNT = re.compile(r"This is the (\d+)(?:st|nd|rd|th) file in this session\b[^.]*\.")
MADE = re.compile(
    r"You made it earlier with this tool[^.]*\.|An earlier call of yours put it there\."
)
LIKELY = re.compile(r"an earlier call of yours most likely made it\.")
# said firmly; "If you did not make it, leave that file as it is" says that it is not known
NOT_MADE = re.compile(r"\band you did not make it\b")
NO_RECORD = re.compile(r"this server has no record that you made it")
WAITED = re.compile(r"Waited for these files so far: ([^.]*?) in all, in (\d+) calls\.")
TOKEN = re.compile(r"\S+ was not copied exactly as nextPageToken gave it: [^.]*\.")
SLACK_S = 3.0  # of each call: the server's clock and the harness's stand at two ends of a line
PAUSE_S = 200.0  # after a longer one the server begins a new sum


def compare(calls: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every such statement with a verdict. `calls`: the rows of `calls.jsonl`, `text` in full."""
    out: list[dict[str, Any]] = []
    start = None
    for n, call in enumerate(calls):
        if call.get("start") != start:  # another connection, and another memory
            start, seen = call.get("start"), _Seen()
        for kind, said, verdict, note in seen.statements(call):
            row = {"call": n, "talk": call["talk"], "tool": call["tool"], "kind": kind}
            out.append({**row, "said": said, "verdict": verdict, "note": note})
        seen.took_place(call)
    return out


def to_read(rows: list[dict[str, Any]], seed: str = "a") -> list[dict[str, Any]]:
    """What a person has to read: all that do not agree, and a sample of the others."""
    agree = [r for r in rows if r["verdict"] == AGREES]
    sample = random.Random(f"said/{seed}").sample(agree, min(SAMPLE, len(agree)))
    return sorted([r for r in rows if r["verdict"] != AGREES] + sample, key=lambda r: r["call"])


def counts(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        mine = out.setdefault(r["kind"], {AGREES: 0, DIFFERS: 0, NOT_COMPARED: 0})
        mine[r["verdict"]] += 1
        if r["note"] == OTHER_FOR_THE_STEP:
            mine[OTHER_FOR_THE_STEP] = mine.get(OTHER_FOR_THE_STEP, 0) + 1
    return out


# true for the session, and easily read as the number of the batch: no false statement
OTHER_FOR_THE_STEP = "another number for this conversation alone"


class _Seen:
    """What the calls of one connection did, as far as their rows tell."""

    def __init__(self) -> None:
        self.metadata: dict[str, dict[str, str]] = {}  # a file -> the keys that calls gave it
        self.in_talk: dict[int, dict[str, dict[str, str]]] = {}
        self.unsure = False  # a call may have set metadata without saying so
        self.made: set[str] = set()
        self.by_program = False
        self.waits: list[tuple[float, float, frozenset[str]]] = []
        self.tokens: dict[str, str] = {}  # a listing -> its last page token

    def statements(self, call: dict[str, Any]) -> list[tuple[str, str, str, str]]:
        text, out = call.get("text") or "", []
        if m := COUNT.search(text):
            out.append(("a count of files", m[0], *self._count(call, int(m[1]))))
        kinds = (("made", MADE, True), ("likely made", LIKELY, True), ("not made", NOT_MADE, False))
        for kind, pattern, made in kinds:
            if m := pattern.search(text):
                out.append((f"a file was {kind}", m[0], *self._maker(call, made)))
        if m := NO_RECORD.search(text):  # true at any time; it shows what was forgotten
            forgot = "it was made here, and forgotten" if self._target(call) in self.made else ""
            out.append(("no record of a file", m[0], AGREES, forgot))
        if m := WAITED.search(text):
            out.append(("the time waited", m[0], *self._waited(call, m[1], int(m[2]))))
        if m := TOKEN.search(text):
            out.append(("a page token put right", m[0], *self._token(call)))
        return out

    def took_place(self, call: dict[str, Any]) -> None:
        tool, given = call["tool"], call["arguments"]
        if tool == "ensure_readiness":
            end = call["began"] + call["took"]
            self.waits.append((call["began"], end, _extent(given)))
        if not call["ok"]:
            self.unsure |= tool == "set_file_metadata" and call["unanswered"]
            return
        if tool == "set_file_metadata":
            for kept in (self.metadata, self.in_talk.setdefault(call["talk"], {})):
                _patch(kept, given)
        elif tool in ("create_file", "copy_file", "move_file"):
            self.made.add(self._target(call))
        elif tool == "run_program":
            self.by_program = True
        if token := call.get("next_page"):
            self.tokens[_listing(call)] = token

    # --- one statement each -------------------------------------------------------------------

    def _count(self, call: dict[str, Any], said: int) -> tuple[str, str]:
        given = call["arguments"]
        if self.unsure or not str(given.get("file_id_or_path", "")).startswith("/"):
            return NOT_COMPARED, "a file is named by its id, or a call before gave no answer"
        whole = _same(self.metadata, given)
        if said != whole:
            return DIFFERS, f"the calls show {whole}"
        here = _same(self.in_talk.get(call["talk"], {}), given)
        return AGREES, "" if here == whole else OTHER_FOR_THE_STEP

    def _maker(self, call: dict[str, Any], said: bool) -> tuple[str, str]:
        path = self._target(call)
        if not path.startswith("/"):
            return NOT_COMPARED, "the file is named by its id"
        if path in self.made:
            return (AGREES, "") if said else (DIFFERS, "a call of this connection made it")
        if self.by_program and not said:
            return NOT_COMPARED, "a program was run, which the server knows nothing of"
        return (DIFFERS, "no call of this connection made it") if said else (AGREES, "")

    def _waited(self, call: dict[str, Any], said: str, calls: int) -> tuple[str, str]:
        exact = re.search(r"(\d+) s\b", said)
        if exact is None:
            return NOT_COMPARED, "no seconds in it"
        asked = _extent(call["arguments"])
        counted = [(call["began"], call["began"] + call["took"])]
        reached = call["began"]
        for began, end, files in reversed(self.waits):
            if not files & asked:
                continue
            if reached - end > PAUSE_S + SLACK_S:
                break
            reached = min(reached, began)
            counted.append((began, end))
        total, until = 0.0, -math.inf
        for a, b in sorted(counted):
            total += max(0.0, b - max(a, until))
            until = max(until, b)
        right = abs(total - int(exact[1])) <= SLACK_S * calls and len(counted) == calls
        note = "" if right else f"the calls show {total:.0f} s in {len(counted)}"
        return (AGREES if right else DIFFERS), note

    def _token(self, call: dict[str, Any]) -> tuple[str, str]:
        last, given = self.tokens.get(_listing(call)), call["arguments"].get("token")
        if last is None or not given:
            return DIFFERS, "no page of this listing gave a token before"
        if last == given:
            return DIFFERS, "the token was the right one"
        return AGREES, ""

    @staticmethod
    def _target(call: dict[str, Any]) -> str:
        given = call["arguments"]
        for key in ("path", "dst_path", "file_id_or_path"):
            if given.get(key):
                return str(given[key]).rstrip("/")
        return ""


def _patch(kept: dict[str, dict[str, str]], given: dict[str, Any]) -> None:
    path, patch = str(given.get("file_id_or_path", "")), _metadata(given)
    has = {} if given.get("replace") in (True, "true") else dict(kept.get(path, {}))
    for key, value in patch.items():
        has.pop(key, None)
        if value is not None:
            has[key] = json.dumps(value, sort_keys=True)
    kept[path] = has


def _same(kept: dict[str, dict[str, str]], given: dict[str, Any]) -> int:
    """On how many files the keys of this call have its values, once it is through."""
    after = dict(kept)
    _patch(after, given)
    asked = {k: json.dumps(v, sort_keys=True) for k, v in _metadata(given).items() if v is not None}
    return sum(asked.items() <= has.items() for has in after.values())


def _metadata(given: dict[str, Any]) -> dict[str, Any]:
    value = given.get("metadata")
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def _extent(given: dict[str, Any]) -> frozenset[str]:
    value = given.get("extent")
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return frozenset({value})
    items = value if isinstance(value, list) else [value]
    return frozenset(json.dumps(i, sort_keys=True) for i in items)


def _listing(call: dict[str, Any]) -> str:
    """As the server tells listings apart: by the tool, and by what is listed."""
    given = {
        k: v for k, v in call["arguments"].items() if k not in ("token", "limit", "attributes")
    }
    return json.dumps([call["tool"], given], sort_keys=True, default=str)
