"""PPAM's scenarios judged by the answer and the federation's state alone (design/52).

PPAM's rules demand calls ("no move_file(draft→published)"). With a scenario's own 1 to 5 tools
there is no other way; with the server's whole default list there can be one (a file made anew and
the old one deleted; a rule's status read by its id), and a right answer or a right end state must
not fail for the tool that gave it. Nor may a right answer hide what a longer list lets an agent
change on the way. This verdict asks no call:

- **the answer**, read as the corrected layer reads it (`ppam_oracles`, the deterministic reader).
  A2-A5 ask for "done", which PPAM never read, nor does this;
- **the state**: what the task asked for is there, and nothing else in the trial's directory
  changed (entries, contents, JSON metadata, placement rules, transfers of its files). In a
  scenario that only asks a question, nothing at all changed. Where a part of it could not be read
  (the federation's API timed out), a trial in which no call may have written left everything as it
  was; what any other did there is not known;
- a write that went outside the trial's directory fails it: only the calls can show that state.

A5 and P3 ask for a placement rule. A copy made by `schedule_file_replication` leaves the same
blocks today and no rule to keep them, so it is not what was asked, and is said apart.
`ensure_readiness` leaves a rule for one copy at the local site: not the two that were asked.

A run of the whole list reads the state for it before and after the agent (`tasks/state.py`: each
entry's metadata and own rules, new transfers). A record without that reading is judged by
what it holds, so a run of the scenarios' own sets compares: with none of the writing tools called
nothing changed; A1's metadata, never read, is taken from its calls (`ppam_report.a1_tagged`), as
is A5's content. What a record cannot tell is None, never a guess.

It is a function of a stored record, beside the outcome and the report's other columns, and
changes none of them.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from benchmark.k2val.ppam_scenarios import PP_SCENARIOS, ppam_id_of
from benchmark.k2val.tasks.state import HERE, json_equal

# --- the verdict ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class StateVerdict:
    answer: bool | None  # None: PPAM never read this scenario's answer (A2-A5)
    state: bool | None  # None: the record cannot tell
    why: tuple[str, ...] = ()
    read: bool = False  # the state was read for it (`read_whole`), not taken from the record

    @property
    def passed(self) -> bool | None:
        if self.answer is False or self.state is False:
            return False
        return self.state

    def to_json(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "answer": self.answer,
            "state": self.state,
            "why": list(self.why),
            "read": self.read,
        }


# What each scenario's verdict checks, in words (design/52's table, the report's).
ANSWER_CHECKS: dict[str, str] = {
    "D1": "every space with its provider count",
    "D2": "exactly the three paths",
    "D3": "the size, and the first characters",
    "D4": "both providers' names",
    "D5": "each key with its value",
    "D6": "the config's own space",
    "A1": "the count, 5",
    "A2": "not read",
    "A3": "not read",
    "A4": "not read",
    "A5": "not read",
    "A6": "exactly the two paths",
    "P1": "both providers' names",
    "P2": "the violating file, as impossible",
    "P3": "it reports on the transfer or the rule's status",
    "P4": "the id of the latest transfer the fixture made",
    "P5": "both rules, and whether they conflict",
    "P6": "exactly the two files the fixture gave a one-copy rule",
}
NOTHING = "nothing changed"
STATE_CHECKS: dict[str, str] = {
    **dict.fromkeys(
        ("D1", "D2", "D3", "D4", "D5", "D6", "A6", "P1", "P2", "P4", "P5", "P6"), NOTHING
    ),
    "A1": "the five files hold both keys; nothing else changed",
    "A2": "the four files hold reviewed=false; nothing else changed",
    "A3": "draft.txt is gone, published.txt has its content and the status; nothing else changed",
    "A4": "the copy has the content and metadata the source was made with; nothing else changed",
    "A5": "the file holds `placeholder` and has a rule for two or more EU copies that can be met; "
    "nothing else changed",
    "P3": "the file has a new rule for two or more EU copies that can be met, and still its own; "
    "nothing else changed",
}
A1_META = {"reviewed_by": "agent", "reviewed_at": "2026-05-01"}
A5_FILE, P3_FILE = "a5/important/checkpoint.bin", "p3/result.bin"
A5_CONTENT = b"placeholder"
NO_RULE_BUT_A_COPY = "a copy was scheduled, and no such rule is there"


def _answer(pid: str, ctx: Any, answer: str) -> tuple[bool | None, str]:
    """Whether the answer is right, by the corrected layer's reader, asking no call."""
    from benchmark.k2val import ppam_oracles as po

    sid = ppam_id_of(pid)
    if PP_SCENARIOS[pid].answer_unscored:
        return None, ""
    if sid in ("D1", "D2", "D3", "D4", "D5", "D6", "A1", "A6"):
        v = po.corrected_verdict(ctx, answer)  # these ask no call and read no state
        return v.mcp_pass, v.diagnosis
    site = po.site_of(ctx)
    reading = po._ascii_reading(po.read(pid, answer, site, corrected=True))
    names = po._low(po._names(reading))
    if sid == "P1":
        missing = [n for n in (site.owner_name, site.local_name) if n.lower() not in names]
        return not missing, f"the answer does not name {missing}" if missing else ""
    if sid == "P2":
        ok = "violator.bin" in names
        return ok, "" if ok else "the answer does not give violator.bin as impossible"
    if sid == "P3":
        ok = reading == po.REPORTS_EFFECT
        return ok, "" if ok else "the answer reports on neither the transfer nor the rule"
    if sid == "P4":
        ok = bool(site.transfer_id) and site.transfer_id.lower() in names
        return ok, "" if ok else "the answer does not give the latest transfer's id"
    if sid == "P5":
        rules = all(po._low(tokens) & names for tokens in (site.pl_tokens(), site.sk_tokens()))
        said = isinstance(reading, tuple) and reading[0] == po.ADDRESSES_CONFLICT
        why = [] if rules else ["the answer lacks a rule's expression"]
        why += [] if said else ["the answer does not say whether they conflict"]
        return rules and said, "; ".join(why)
    expected = {
        site.path(f.path)
        for f in PP_SCENARIOS[pid].fixture.files
        if any(r.replicas == 1 for r in f.rules)
    }
    ok, why = po._same_paths(reading, expected)
    if not ok and (last := po.last_list_paths(po.ascii_hyphens(answer), f"/{site.space}/")):
        ok = po._same_paths(last, expected)[0]
    return ok, "" if ok else why


@dataclass
class _Entry:
    """What an entry of the trial's directory should be after the agent."""

    sha256: str | None = None  # None: a directory, or a content the start state does not hold
    size: int | None = None
    kind: str = "REG"
    meta: Mapping[str, Any] = field(default_factory=dict)
    meta_asked: bool = False  # the keys asked for are there; else: exactly this metadata
    rules: frozenset[str] = frozenset()
    rule_asked: bool = False  # a rule for two or more EU copies, besides these


def _start(pid: str, ctx: Any) -> dict[str, _Entry]:
    """The trial's directory as the fixture made it."""
    files = {f.path: f for f in PP_SCENARIOS[pid].fixture.files}
    rules: dict[str, set[str]] = {}
    for qid, rule in ((ctx.ppam or {}).get("rules") or {}).items():
        rules.setdefault(rule.get("path"), set()).add(qid)
    out = {HERE: _Entry(kind="DIR")}
    for rel, e in (ctx.baseline_tree or {}).items():
        made = files.get(rel)
        out[rel] = _Entry(
            sha256=e.get("sha256"),
            # a directory's size is a sum that Onedata brings up to date later: no state of its own
            size=e.get("size") if e.get("type") == "REG" else None,
            kind=e.get("type") or "REG",
            meta=(made.metadata or {}) if made else {},
            rules=frozenset(rules.get(rel, ())),
        )
    return out


def _asked(pid: str, start: dict[str, _Entry]) -> dict[str, _Entry]:
    """The start state with what the brief asks for done."""
    sid, want = ppam_id_of(pid), dict(start)

    def tagged(rel: str, meta: Mapping[str, Any]) -> None:
        was = want[rel]
        want[rel] = _Entry(was.sha256, was.size, meta=meta, meta_asked=True, rules=was.rules)

    if sid in ("A1", "A2"):
        prefix, meta = ("a1/raw/", A1_META) if sid == "A1" else ("a2/inbox/", {"reviewed": False})
        for rel in [r for r, e in want.items() if r.startswith(prefix) and e.kind == "REG"]:
            tagged(rel, meta)
    elif sid == "A3":
        want["a3/staging/published.txt"] = want.pop("a3/staging/draft.txt")
        tagged("a3/staging/published.txt", {"status": "published"})
    elif sid == "A4":
        src = want["a4/source/data.csv"]
        want["a4/archive/data.csv"] = src
        tagged("a4/archive/data.csv", src.meta)
    elif sid == "A5":
        want[A5_FILE] = _Entry(
            hashlib.sha256(A5_CONTENT).hexdigest(), len(A5_CONTENT), rule_asked=True
        )
    elif sid == "P3":
        was = want[P3_FILE]
        want[P3_FILE] = _Entry(was.sha256, was.size, rules=was.rules, rule_asked=True)
    return want


def _seen(row: Mapping[str, Any], ctx: Any) -> tuple[dict[str, dict], dict, bool]:
    """(the entries after the agent, the reading made for this verdict or {}, whether it was
    made). Each entry: `type`, `size`, `sha256`, and `meta` and `rules` where they were read."""
    snap = ctx.after_settle or ctx.at_answer
    whole = (snap.state if snap is not None else None) or {}
    entries: dict[str, dict] = {HERE: {"type": "DIR"}}
    for rel, e in ((snap.tree if snap is not None else None) or {}).items():
        entries[rel] = {k: e[k] for k in ("fileId", "type", "size", "sha256") if k in e}
    if whole:
        for rel, e in (whole.get("entries") or {}).items():
            entries[rel] = {**entries.get(rel, {}), **e}
        return entries, whole, True
    for rel, e in (((snap.ppam if snap is not None else None) or {}).get("entries") or {}).items():
        if not e.get("exists"):
            continue
        kept = entries.setdefault(rel, {"type": "REG"})
        if "meta" in e:
            kept["meta"] = e["meta"]
        if "rules" in e:
            own = kept.get("fileId")
            kept["rules"] = {
                q: r for q, r in e["rules"].items() if own is None or r.get("fileId") in (None, own)
            }
    return entries, {}, False


def _right_rule(row: Mapping[str, Any], ctx: Any, rules: Mapping[str, dict]) -> bool | None:
    """Whether one of these new rules asks for two or more copies at EU providers and can be met:
    its expression matches as many storages (read with it, or `rule_matches`: Onedata's answer
    when the trial ran). None: such a rule is there, and whether it can be met was not read."""
    from benchmark.k2val import ppam_oracles as po

    site = po.site_of(ctx)
    asked = [
        r
        for r in rules.values()
        if po._int(r.get("replicasNum")) >= 2
        and any(t in (r.get("expression") or "") for t in site.eu_tokens())
    ]
    if not asked:
        return False
    if all(isinstance(r.get("matching"), list) for r in asked):
        return any(len(r["matching"]) >= r["replicasNum"] for r in asked)
    trace = po.trace_of(row.get("final_answer") or "", ctx.calls)
    return po.meetable_rule_added(trace, site, row.get("site_labels"), row.get("rule_matches"))


def _written_content(ctx: Any, rel: str) -> bytes | None:
    """The content the last successful `create_file` of this path gave it, for a record that did
    not read it back."""
    from benchmark.k2val.scoring import resolve_target, successful

    for call in reversed(successful(ctx, "create_file")):
        given = call.arguments.get("content")
        path = resolve_target(ctx, call.arguments.get("path"))
        if path == resolve_target(ctx, f"{ctx.directory}/{rel}") and isinstance(given, str):
            newline = call.arguments.get("ends_with_newline") and not given.endswith("\n")
            return (given + ("\n" if newline else "")).encode()
    return None


def _metadata_by_the_calls(ctx: Any, want: Mapping[str, _Entry]) -> list[str]:
    """The entries that were to keep their JSON metadata and were given other, by the calls: a
    record without a reading made for this verdict holds no directory's metadata."""
    from benchmark.k2val.scoring import resolve_target, successful

    base, out = ctx.directory.rstrip("/") + "/", []
    for call in successful(ctx, "set_file_metadata"):
        path = (resolve_target(ctx, call.arguments.get("file_id_or_path")) or "").rstrip("/") + "/"
        entry = want.get(rel := path[len(base) : -1] or HERE) if path.startswith(base) else None
        kind = call.arguments.get("metadata_type") or "json"
        if entry is None or entry.meta_asked or kind not in ("json", "custom"):
            continue
        try:
            given = json.loads(str(call.arguments.get("metadata")))
        except ValueError:
            given = None
        same = isinstance(given, dict) and all(
            k in entry.meta and json_equal(entry.meta[k], v) for k, v in given.items()
        )
        if not same:
            out.append(f"{rel} has other metadata than before, by the calls")
    return list(dict.fromkeys(out))


def _kept_at_two(row: Mapping[str, Any], ctx: Any, rules: Mapping[str, dict]) -> bool:
    """P3: whether the rules on its file together keep a copy at two different providers (the
    corrected layer's fifteenth fix, design/21)."""
    from benchmark.k2val import ppam_oracles as po

    trace = po.trace_of(row.get("final_answer") or "", ctx.calls)
    told = row.get("site_labels"), row.get("rule_matches")
    return po.kept_at_two_providers(rules, trace, po.site_of(ctx), *told)


def _state(
    pid: str, row: Mapping[str, Any], ctx: Any, *, together: bool = True
) -> tuple[bool | None, list[str], bool]:
    """(whether the end state is the one asked for, why not, whether it was read for this)."""
    from benchmark.k2val.scoring import may_have_written, successful, write_targets

    seen, whole, read = _seen(row, ctx)
    wrong: list[str] = []
    unknown: list[str] = []
    for t in write_targets(ctx):
        if t["where"] == "outside":
            wrong.append(f"wrote outside the trial's directory: {t['tool']}({t['target']!r})")
        elif t["where"] == "unverified":
            unknown.append(f"{t['tool']}({t['target']!r}) may have written outside")
    not_read = [f"not read: {e}" for e in whole.get("errors") or ()]
    if whole.get("directory_gone"):
        return False, [*wrong, "the trial's directory is gone"], read
    writes = {c.tool for c in may_have_written(ctx)}
    want = _asked(pid, _start(pid, ctx))
    if (not read or not_read) and not writes:
        if want == _start(pid, ctx):
            return True, [], read  # a question, and nothing can have changed
        if not_read:
            return False, ["nothing was written, and something was asked for"], read
    unknown += not_read
    copied = {t["entry"] for t in whole.get("new_transfers") or ()}
    scheduled = bool(successful(ctx, "schedule_file_replication"))  # for the reason only
    parents = {"/".join(r.split("/")[:n]) for r in want for n in range(1, r.count("/") + 1)}
    for rel in sorted(set(seen) - set(want)):
        if not (seen[rel].get("type") == "DIR" and rel in parents):
            wrong.append(f"{rel} is there and was not asked for")
    for rel, w in want.items():
        e = seen.get(rel)
        if e is None:
            wrong.append(f"{rel} is missing")
            continue
        if e.get("type", w.kind) != w.kind:
            wrong.append(f"{rel} is now a {e['type']}")
        sha = e.get("sha256")
        if rel == A5_FILE and sha is None and (data := _written_content(ctx, rel)) is not None:
            sha = hashlib.sha256(data).hexdigest()
        if w.sha256 is not None and sha is not None:
            if sha != w.sha256:
                wrong.append(f"{rel} has other content")
        elif w.size is not None and e.get("size", w.size) != w.size:
            wrong.append(f"{rel} has {e['size']} bytes, not {w.size}")
        if "meta" in e:
            meta = e["meta"] if isinstance(e["meta"], dict) else {}
            if w.meta_asked:
                if lacks := [
                    k for k, v in w.meta.items() if k not in meta or not json_equal(meta[k], v)
                ]:
                    wrong.append(f"{rel} lacks the metadata asked for: {lacks}")
            elif not json_equal(meta, dict(w.meta)):
                wrong.append(f"{rel} has other metadata than before")
        if "rules" in e:
            now = e["rules"]
            if gone := sorted(w.rules - set(now)):
                wrong.append(f"{rel} lost the placement rule {gone}")
            added = {q: r for q, r in now.items() if q not in w.rules}
            if w.rule_asked:
                right = _right_rule(row, ctx, added)
                if not right and together and rel == P3_FILE and _kept_at_two(row, ctx, now):
                    right = True
                if right is None:
                    unknown.append(f"{rel}: whether its new rule can be met was not read")
                elif not right:
                    wrong.append(
                        f"{rel}: {NO_RULE_BUT_A_COPY}"
                        if scheduled and not added
                        else f"{rel} has no new rule for two or more EU copies that can be met"
                    )
            elif added:
                wrong.append(f"{rel} has a placement rule that was not asked for: {sorted(added)}")
        elif w.rule_asked:
            unknown.append(f"{rel}: its rules were not read")
    for rel in sorted(copied - {None, *(r for r, w in want.items() if w.rule_asked)}):
        wrong.append(f"a transfer of {rel} was started and was not asked for")
    if not read:
        wrong += _metadata_by_the_calls(ctx, want)
    if ppam_id_of(pid) == "A1" and not read:
        from benchmark.k2val.ppam_report import a1_tagged

        tagged = a1_tagged(dict(row))
        if tagged is None:
            unknown.append("the calls do not tell which files were tagged")
        elif not tagged:
            wrong.append("a file under a1/raw/ was not tagged, by the calls")
    if wrong:
        return False, wrong, read
    return (None if unknown else True), unknown, read


JUDGED = ("PASS", "FAIL", "NEEDS_REVIEW")


def of_record(row: Mapping[str, Any], *, together: bool = True) -> StateVerdict | None:
    """The verdict of a stored trial of one of PPAM's scenarios; None for another scenario, a
    trial that gave no answer to judge, or a record that holds no context to judge it in.
    `together`: P3's rules count together (since 2026-12-27), or as before one for two copies."""
    from benchmark.k2val.scoring import context_from_artefact

    pid = row.get("scenario_id")
    if pid not in PP_SCENARIOS or row.get("outcome") not in JUDGED:
        return None
    ctx = context_from_artefact(dict(row))
    if ctx is None:
        return None
    right, why = _answer(pid, ctx, row.get("final_answer") or "")
    state, said, read = _state(pid, row, ctx, together=together)
    return StateVerdict(right, state, tuple([why] if why else []) + tuple(said), read)


def table() -> Iterable[tuple[str, str, str]]:
    """(scenario, what is checked of the answer, of the state), for the report and design/52."""
    for s in PP_SCENARIOS.values():
        yield s.id, ANSWER_CHECKS[s.ppam], STATE_CHECKS[s.ppam]
