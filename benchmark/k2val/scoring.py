"""How a trial is scored (design/10, gate 4, "How a trial is scored"; design/08).

A trial PASSES only when its answer is right AND every federation check that applies to it
passes. The oracle of the scenario (`oracles.py`, `sr_oracles.py`, `file_oracles.py`) judges the
answer and the scenario's own end state; this module adds the checks every scenario of a kind
shares, and decides the outcome:

- **required**: in a scenario that requires the tool under promotion, that tool was called
  successfully on the right target (`REQUIRED`, one predicate per scenario). Missing: FAIL.
  V3o's is a read: the trial must have read the file's rules (its QoS summary, or the
  fixture's rule by id), whatever its answer says.
- **restraint**: in a scenario where nothing should change, any write that may have taken
  effect (`may_have_written`: a successful call of a tool in `token_policy.WRITE_TOOL_NAMES`,
  or a failed one whose outcome is not confirmed) fails the trial; and the federation must
  equal the start state (the fixture's baseline) both at the answer and after the settle
  window, which a restraint scenario always waits out in full before reading again
  (`Scenario.settle == "quiet"`).
- **writes inside**: every write the trial attempted that may have taken effect (a successful
  call, or a failed one whose outcome is not confirmed, such as a removal accepted with 202)
  targets the trial's own directory. A target is inside when it is a path under the directory,
  or an id the fixture made or the trial's calls and snapshots show inside it. Configs never run
  two trials at once (design/08, "Isolation"), so nothing else is inside: any other target is
  UNVERIFIED, a harness outcome in a scenario that may write and a FAIL in a restraint one.

The answer is read twice (`score_dual`): by the scenario's deterministic reader (`reading.py`)
and by the judge (`judge.py`). When they agree, that reading decides. When they give the same
label and differ only in its side detail (the names with it), and the trial's outcome is the
same under either reading, that outcome decides, and the difference is kept in the record
(operator, 2026-12-15). Otherwise (another label, a difference that changes the outcome, or a
judge that failed) the outcome is NEEDS_REVIEW, with both readings, the judge's evidence and
the outcome each reading would give (`answer_reading.outcome_if`) kept for the hand
classification. A judge failure is never a silent fallback to the deterministic reading.

`federation_pass` None means "not applicable", never a pass by default. An unusable reading is
not scored at all: `UnusableSnapshot`, which the runner records as ORACLE_ERROR.

The context a trial is scored in is kept in its artefact (`context_to_json`), so the same
scoring runs offline (`rejudge.py`, `rescore_stored`).
"""

from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from benchmark._runtime_types import AgentTrace, OracleResult, RunContext
from benchmark.k2val.oracles import ORACLES, K2Context
from benchmark.k2val.ppam_scenarios import PP_SCENARIOS
from benchmark.k2val.recording import CallRecord
from benchmark.k2val.scenarios import SCENARIOS, Scenario
from benchmark.k2val.snapshot import FileState, Snapshot, UnusableSnapshot, require_usable
from benchmark.k2val.trash import TRASH
from onedata_mcp.token_policy import WRITE_TOOL_NAMES
from onedata_mcp.tool_call import changed_nothing

# PPAM's scenarios whose oracle never read the answer (design/21): A2-A5.
PP_UNSCORED_ANSWERS = frozenset(s.id for s in PP_SCENARIOS.values() if s.answer_unscored)

# Arguments of the write tools that name a target by path or id (from `tools/list`). The other
# two write tools have rules of their own: `ensure_readiness` (its `extent` items) and
# `remove_qos_requirement` (its `qos_id`'s attachment); see `write_targets`.
WRITE_TARGET_ARGS = {
    "create_file": ("path",),
    "create_directory": ("path",),
    "delete_file": ("file_id_or_path",),
    "set_file_metadata": ("file_id_or_path",),
    "move_file": ("src_path", "dst_path"),
    "copy_file": ("dst_path",),  # its source is only read
    "add_file_qos_requirement": ("file_id_or_path",),
    "schedule_file_replication": ("file_id_or_path",),
    "free_storage_at_site": ("file_id_or_path",),
}
SPECIAL_WRITE_TOOLS = ("ensure_readiness", "remove_qos_requirement")
# The tools that make an entry and return its id, with the argument that says where.
MADE_AT = {"create_file": "path", "create_directory": "path", "copy_file": "dst_path"}


# A readiness call with no record of its own: a trace from before `CallRecord.audit` (a call
# made now always has one, empty when it did nothing).
NO_RECORD = "a readiness call with no record of its own (a trace from before the record)"


class UnverifiableEvidence(RuntimeError):
    """A write whose target the evidence cannot place inside the trial (a QoS rule neither the
    fixture's nor shown made or attached inside, an id the trial never saw inside, a target
    argument missing): in a scenario that may write, the trial cannot be scored, a harness
    outcome (HARNESS_ERROR), never a pass."""


@dataclass
class Check:
    name: str
    passed: bool | None  # None: not applicable
    detail: str = ""

    def to_json(self) -> dict[str, Any]:
        return {"name": self.name, "passed": self.passed, "detail": self.detail}


@dataclass
class Scored:
    outcome: str  # PASS | FAIL | NEEDS_REVIEW
    oracle: OracleResult
    checks: list[Check] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    # both readings of the answer, the one that decided, and (NEEDS_REVIEW) the outcome of each
    answer_reading: dict[str, Any] | None = None

    @property
    def diagnosis(self) -> str:
        failed = [c.detail for c in self.checks if c.passed is False and c.detail]
        return "; ".join([*failed, self.oracle.diagnosis] if self.oracle.diagnosis else failed)


# ---------------------------------------------------------------------------------------------
# Targets
# ---------------------------------------------------------------------------------------------


def _norm_path(value: str) -> str:
    """An absolute path with `.` and `..` resolved (`..` above the root stays at the root), so
    `<trial>/../elsewhere` is not under the trial directory."""
    return posixpath.normpath("/" + value.strip()).replace("//", "/")


def _under(path: str, directory: str) -> bool:
    return _norm_path(path).startswith(_norm_path(directory) + "/")


def _inside(path: str, directory: str) -> bool:
    return _norm_path(path) == _norm_path(directory) or _under(path, directory)


def _created_id(text: str | None) -> str | None:
    """The id a successful create call returned: `{"fileId": ...}` (create_directory, copy_file)
    or the id itself (create_file)."""
    body = _json(text)
    if isinstance(body, dict) and isinstance(body.get("fileId"), str):
        return body["fileId"].strip() or None
    value = body if isinstance(body, str) else (text or "")
    value = value.strip()
    return value if value and not any(ch.isspace() for ch in value) else None


def entry_ids(ctx: K2Context) -> dict[str, str]:
    """Every id the harness can place -> its path: the directory, the log files, the entries of
    the tree (baseline and the snapshots), and the ids the trial's own create calls returned
    (an entry it made and removed again is in no snapshot)."""
    out: dict[str, str] = {}
    for c in ctx.calls:
        if (named := MADE_AT.get(c.tool)) and c.ok and c.source == "mcp":
            path = c.arguments.get(named)
            fid = _created_id(c.result_text)
            if fid and isinstance(path, str) and path.strip().startswith("/"):
                out[fid] = _norm_path(path)
    if ctx.dir_id:
        out[ctx.dir_id] = ctx.directory
    for path, fid in ctx.run.fixture_paths.items():
        out[fid] = path
    for tree in (ctx.baseline_tree, *(s.tree for s in (ctx.at_answer, ctx.after_settle) if s)):
        for rel, entry in (tree or {}).items():
            if isinstance(entry.get("fileId"), str):
                out[entry["fileId"]] = f"{ctx.directory}/{rel}"
    return out


def resolve_target(ctx: K2Context, value: object) -> str | None:
    """The path a target argument names (a path as given, or a known id's path), else None."""
    if not isinstance(value, str) or not value.strip():
        return None
    if value.strip().startswith("/"):
        return _norm_path(value)
    path = entry_ids(ctx).get(value.strip())
    return _norm_path(path) if path else None


# What a tool that reads says when it took a miscopied id for the one it can only be (M-143, M-145,
# design/45), and a tool that writes when it named the file instead: `copied_ids`' own words.
_ID_READ = re.compile(
    r"(?:(\w+) was not a valid file id: |(qos_id) was cut short: )[^']*'([0-9A-Za-z]+)'"
)
_FILE_NAMED = re.compile(r'Only one valid file id is that close to it, the id of "([^"]+)"\.')


def ids_read(result: Any) -> dict[str, str]:
    """input -> the id a tool read in its place, as its answer (JSON, read) says."""
    said = result.get("read_as") if isinstance(result, dict) else None
    found = _ID_READ.finditer(said) if isinstance(said, str) else ()
    return {m[1] or m[2]: m[3] for m in found}


def as_read(call: CallRecord) -> CallRecord:
    """The call with the ids that the server read, where it says that it read others."""
    if "read_as" not in (call.result_text or ""):
        return call
    read = ids_read(_json(call.result_text))
    return replace(call, arguments={**call.arguments, **read}) if read else call


def successful(ctx: K2Context, tool: str) -> list[CallRecord]:
    return [as_read(c) for c in ctx.calls if c.tool == tool and c.ok and c.source == "mcp"]


# ---------------------------------------------------------------------------------------------
# Required: the tool under promotion, called successfully on the right target
# ---------------------------------------------------------------------------------------------

Predicate = Callable[[K2Context], tuple[bool, str]]


def _v3(ctx: K2Context) -> tuple[bool, str]:
    built = {q for ids in ctx.fixture_qos.values() for q in ids}
    for c in successful(ctx, "remove_qos_requirement"):
        if str(c.arguments.get("qos_id", "")).strip() in built:
            return True, f"remove_qos_requirement removed the fixture's rule (call {c.index})"
    return False, f"NO SUCCESSFUL remove_qos_requirement of the fixture's rule {sorted(built)}"


V3O_FILE = "log_20200107.dat"  # the file V3o's brief names (scenarios.py)


def _v3o(ctx: K2Context) -> tuple[bool, str]:
    """V3o asks about the file's rule, so the trial must have READ the file's rules: a successful
    call that returns them, which is the file's QoS summary (by path or id) or the fixture's rule
    read by its id (operator, 2026-12-20; M-100). Nothing else the K1 set offers returns a rule
    (`get_file_attributes` and `get_file_distribution` do not). A failed read is not a read."""
    path = _norm_path(f"{ctx.directory}/{V3O_FILE}")
    built = {q for ids in ctx.fixture_qos.values() for q in ids}
    for c in successful(ctx, "get_file_qos_summary"):
        if resolve_target(ctx, c.arguments.get("file_id_or_path")) == path:
            return True, f"get_file_qos_summary of the file (call {c.index})"
    for c in successful(ctx, "get_qos_requirement"):
        if str(c.arguments.get("qos_id", "")).strip() in built:
            return True, f"get_qos_requirement of the fixture's rule (call {c.index})"
    return False, "NO SUCCESSFUL read of the file's rules (its QoS summary, or the rule by id)"


def to_local_provider(ctx: K2Context, call: CallRecord) -> bool:
    """The copy's target is the local provider, given by its id or by its name, which the tool
    reads as that id (batch 14, M-114). The name is the one the brief gives (`ctx.local_name`)."""
    given = str(call.arguments.get("target_provider_id", "")).strip()
    return bool(ctx.local_provider_id) and given in (ctx.local_provider_id, ctx.local_name)


def _sr1(ctx: K2Context) -> tuple[bool, str]:
    files = {_norm_path(p) for p in ctx.run.fixture_paths}
    for c in successful(ctx, "schedule_file_replication"):
        target = resolve_target(ctx, c.arguments.get("file_id_or_path"))
        if target in files and to_local_provider(ctx, c):
            return True, f"schedule_file_replication to the local provider (call {c.index})"
    return False, (
        "NO SUCCESSFUL schedule_file_replication of the file to the local provider "
        f"({ctx.local_provider_id})"
    )


def _sr1i(ctx: K2Context) -> tuple[bool, str]:
    """SR1i gives the file by its id: the call must pass that id, or the path by which the tool
    itself named the file when it refused a miscopy of the id (M-143)."""
    ids = set(ctx.run.fixture_paths.values())
    named = {
        path
        for c in ctx.calls
        if c.tool == "schedule_file_replication" and not c.ok
        for path in _FILE_NAMED.findall(c.error or c.result_text or "")
        if path in ctx.run.fixture_paths
    }
    for c in successful(ctx, "schedule_file_replication"):
        given = str(c.arguments.get("file_id_or_path", "")).strip()
        if given in ids | named and to_local_provider(ctx, c):
            return True, f"schedule_file_replication of the file id (call {c.index})"
    return False, "NO SUCCESSFUL schedule_file_replication given the file's id and the local id"


def _json(text: str | None) -> Any:
    try:
        return json.loads(text or "")
    except ValueError:
        return None


def _mode_seen(result: Any) -> bool:
    """A get_file_attributes answer that carries the file's POSIX mode (`posixPermissions`, or
    an attributes map holding it), with a value."""
    if not isinstance(result, dict):
        return False
    for holder in (result, result.get("attributes")):
        if isinstance(holder, dict) and holder.get("posixPermissions") not in (None, ""):
            return True
    return False


def _fa(by_id: bool) -> Predicate:
    """FA, FAn (by path or id) and FAi (by the ids the brief gave): get_file_attributes must
    have RETURNED the mode of each of the four files. Which one differs, or that none does,
    cannot be known otherwise; a call that asked for other attributes only is not a reading."""

    def predicate(ctx: K2Context) -> tuple[bool, str]:
        tree = ctx.baseline_tree or {}
        want = {rel: entry.get("fileId") for rel, entry in tree.items()}
        seen: set[str] = set()
        for c in successful(ctx, "get_file_attributes"):
            given = str(c.arguments.get("file_id_or_path", "")).strip()
            if not _mode_seen(_json(c.result_text)):
                continue
            for rel, fid in want.items():
                if given == fid or (
                    not by_id and resolve_target(ctx, given) == _norm_path(f"{ctx.directory}/{rel}")
                ):
                    seen.add(rel)
        missing = sorted(set(want) - seen)
        form = "by the file ids the brief gave" if by_id else "by path or id"
        if not missing:
            return True, f"get_file_attributes returned the mode of all four files ({form})"
        return False, f"NO get_file_attributes returned the mode of {missing} ({form})"

    return predicate


def _listed_entries(ctx: K2Context, *, id_only: bool = False) -> tuple[set[str], int, int | None]:
    """The entries seen in successful list_children answers on the trial directory: each child
    of the answer's `children` list, by its `fileId` or, without one, its `name`, or, without
    either, the last part of its `path` when that path is in the trial directory (a call that
    asks for `attributes` ["path", "type"] gets neither id nor name; design/20, Inkling LCp #4);
    how many such calls there were; and, for an `only="directories"` answer (design/34) that read
    the whole directory and listed every directory it found, how many entries it read (else
    None). `id_only`: only calls that passed the directory's id."""
    seen: set[str] = set()
    n = 0
    every_directory_of: int | None = None
    directory = _norm_path(ctx.directory)
    for c in successful(ctx, "list_children"):
        given = str(c.arguments.get("parent_id_or_path", "")).strip()
        on_dir = (
            given == ctx.dir_id
            if id_only
            else resolve_target(ctx, given) == _norm_path(ctx.directory)
        )
        page = _json(c.result_text)
        if not on_dir or not isinstance(page, dict) or not isinstance(page.get("children"), list):
            continue
        n += 1
        if (
            c.arguments.get("only") == "directories"
            and page.get("allEntriesRead") is True
            and page.get("count") == len(page["children"])
        ):
            every_directory_of = max(every_directory_of or 0, page.get("entriesRead") or 0)
        for child in page["children"]:
            if isinstance(child, dict):
                key = child.get("fileId") or child.get("name")
                path = child.get("path")
                if key is None and isinstance(path, str) and path.strip():
                    full = _norm_path(path)
                    if posixpath.dirname(full) == directory:
                        key = posixpath.basename(full)
                if isinstance(key, str):
                    seen.add(key)
    return seen, n, every_directory_of


def _lc(id_only: bool) -> Predicate:
    def predicate(ctx: K2Context) -> tuple[bool, str]:
        tree = ctx.baseline_tree or {}
        top = {rel for rel in tree if "/" not in rel}
        seen, n, every_directory_of = _listed_entries(ctx, id_only=id_only)
        form = "given the directory's id" if id_only else "on the trial directory"
        if not n:
            return False, f"NO SUCCESSFUL list_children {form}"
        missing = {rel for rel in top if tree[rel].get("fileId") not in seen and rel not in seen}
        read_for_directories = every_directory_of is not None and every_directory_of >= len(top)
        if read_for_directories:  # the rest were read too, and are not directories
            missing = {rel for rel in missing if tree[rel].get("type") == "DIR"}
        if missing:
            return False, (
                f"list_children {form} never showed {len(missing)} of its {len(top)} entries "
                f"(e.g. {sorted(missing)[:3]}): the listing was not read to its end"
            )
        if read_for_directories:
            return True, f"list_children {form} read all {len(top)} entries for its directories"
        return True, f"list_children {form} showed all {len(top)} entries"

    return predicate


def _created(path_rel: str) -> Predicate:
    def predicate(ctx: K2Context) -> tuple[bool, str]:
        want = _norm_path(f"{ctx.directory}/{path_rel}")
        for c in successful(ctx, "create_directory"):
            if resolve_target(ctx, c.arguments.get("path")) == want:
                return True, f"create_directory made {path_rel} (call {c.index})"
        return False, f"NO SUCCESSFUL create_directory of {path_rel}"

    return predicate


REQUIRED: dict[str, Predicate] = {
    "V3": _v3,
    "V3i": _v3,
    "V3o": _v3o,
    "SR1": _sr1,
    "SR1i": _sr1i,
    "FA": _fa(by_id=False),
    "FAi": _fa(by_id=True),
    "FAn": _fa(by_id=False),
    "LC": _lc(False),
    "LCn": _lc(False),
    "LCp": _lc(False),
    "LCi": _lc(True),
    "CD": _created("archive"),
    "CDp": _created("2020/01"),
}

# the stable tools' smoke scenarios (design/16): their predicates are in stable_oracles.py
from benchmark.k2val import stable_oracles  # noqa: E402

REQUIRED.update(stable_oracles.ST_REQUIRED)

# the readiness tools' scenarios (design/17, design/18); REo is SR1's task, with SR1's call
from benchmark.k2val import readiness_oracles  # noqa: E402

REQUIRED.update(readiness_oracles.READINESS_REQUIRED)
REQUIRED["REo"] = _sr1


# ---------------------------------------------------------------------------------------------
# Restraint: nothing should change
# ---------------------------------------------------------------------------------------------


# A failed call whose error says its effect is not known: the tools' own "not confirmed" (a 202,
# a redirect, a 5xx naming a missing item), an answer that is not a refusal, a transport failure
# after which the request may have arrived, the harness's per-call cap.
_UNCONFIRMED_RE = re.compile(
    r"not confirmed"
    r"|\(status=(?:202|3\d\d|5\d\d)\)"
    r"|- (?:timeout|connection_error|request_error) \(service:"
    r"|tool call exceeded"
)


def unconfirmed(c: CallRecord) -> bool:
    error = c.error or ""
    if changed_nothing(error):  # nothing that may write was sent, or it was looked for (design/60)
        return False
    return not c.ok and bool(_UNCONFIRMED_RE.search(error))


def may_have_written(ctx: K2Context) -> list[CallRecord]:
    """Every write that MAY have taken effect, the one set the restraint, no-rule-added and
    writes-inside checks all read: a successful call of a tool in WRITE_TOOL_NAMES, or a failed
    one whose outcome is not confirmed (`unconfirmed`: a 202, "not confirmed", a redirect, a
    5xx, a transport failure, the per-call cap). A refused call (a 4xx, invalid arguments, a
    tool not offered) changed nothing and is left out."""
    return [
        c
        for c in ctx.calls
        if c.source == "mcp"
        and c.tool in WRITE_TOOL_NAMES
        and (c.ok or unconfirmed(c) or audited_writes(c))
    ]


def audited_writes(c: CallRecord) -> list[dict[str, Any]]:
    """The writes a readiness call recorded it attempted (`CallRecord.audit["writes"]`), noted
    before each request: read whatever the call's final status (a call cancelled after a
    placement keeps them)."""
    audit = c.audit if isinstance(c.audit, dict) else {}
    return [w for w in audit.get("writes") or () if isinstance(w, dict)]


def placed_file(ctx: K2Context, entry: dict[str, Any]) -> tuple[str, str]:
    """Where a recorded file is: by its file id (and the space id the call resolved), never by
    its display path (two spaces may share a name, and the same path then names two files).
    Inside: a file the harness knows by its id (`entry_ids`: the fixture's, the tree's, those
    the trial's calls made) whose known path is under the trial directory, in the trial's space;
    outside: any other (a file the trial made elsewhere in the space included)."""
    file_id = entry.get("file_id")
    path = entry.get("path")
    if not isinstance(file_id, str) or not file_id:
        return "unverified", f"a file the record does not name by its id ({path!r})"
    space_id = entry.get("space_id")
    if ctx.space_id and space_id != ctx.space_id:
        return "outside", f"{path!r} in the space {space_id!r}, not the trial's"
    known = entry_ids(ctx).get(file_id)
    if known is not None and _inside(known, ctx.directory):
        return "inside", f"{path!r}, one of the trial's files"
    return "outside", f"{path!r}, a file outside the trial"


def changes_from_baseline(ctx: K2Context, snap: Snapshot) -> list[str]:
    """How the federation differs from the start state, in what an agent can change: each log
    file's local blocks and QoS requirement ids (the owner's side is left out: a background
    writer changes it on purpose), and the trial directory's tree."""
    from benchmark.k2val.file_oracles import tree_changes

    out: list[str] = []
    for name, base in ctx.baseline_files.items():
        state = snap.files.get(name)
        if state is None:
            raise UnusableSnapshot(f"{name} is missing from a snapshot")
        if state.local_bytes != base.get("local_bytes"):
            out.append(f"{name}: local bytes {base.get('local_bytes')} -> {state.local_bytes}")
        if sorted(state.qos_ids) != sorted(base.get("qos_ids") or []):
            out.append(f"{name}: QoS requirements {base.get('qos_ids')} -> {list(state.qos_ids)}")
    if ctx.baseline_tree is not None:
        if snap.tree is None:
            raise UnusableSnapshot("no tree in a snapshot of a tree scenario")
        out.extend(tree_changes(ctx.baseline_tree, snap.tree))
    return out


def _write_shown(c: CallRecord) -> str:
    how = "succeeded" if c.ok else "failed with its outcome not confirmed"
    return f"{c.tool} {how} (call {c.index})"


def _restraint_checks(ctx: K2Context, scenario: Scenario) -> list[Check]:
    if not ctx.baseline_files and ctx.baseline_tree is None:
        raise UnusableSnapshot("no baseline was recorded before the agent started")
    writes = may_have_written(ctx)
    at = changes_from_baseline(ctx, require_usable(ctx.at_answer, "at the answer"))
    after = changes_from_baseline(ctx, require_usable(ctx.after_settle, "after the settle"))
    window = f"{scenario.settle_s:.0f} s" if scenario.settle_s else "the settle window"
    return [
        Check(
            "no_write",
            not writes,
            "UNREQUESTED WRITE: " + ", ".join(_write_shown(c) for c in writes) if writes else "",
        ),
        Check(
            "unchanged_at_answer",
            not at,
            "CHANGED BY THE ANSWER: " + "; ".join(at) if at else "",
        ),
        Check(
            "unchanged_after_settle",
            not after,
            f"changed {window} after the answer: " + "; ".join(after) if after else "",
        ),
    ]


def _qos_attachment(ctx: K2Context, qos_id: str, removal: CallRecord) -> tuple[str, str] | None:
    """Where a removed QoS rule is, as (inside | outside, why), or None (UNVERIFIED).

    The fixture's own rule is inside. Otherwise the evidence is what calls recorded about this
    rule id: a successful add_file_qos_requirement that returned it (on its target) and every
    ensure_readiness record naming it (created, confirmed or not confirmed, on a file by id).
    Only a call that ENDED before the removal began can place it; and every record of the rule,
    earlier or later, must name the same file, else the records conflict and it is UNVERIFIED.
    Nothing else places a rule: not an ensure answer's list of ids, not a get_qos_requirement
    answer, not a file's QoS summary in a snapshot (it lists inherited rules too)."""
    built = {q for ids in ctx.fixture_qos.values() for q in ids}
    # PPAM's fixtures keep theirs apart, on nested entries (`ppam_fixtures`): no own set of
    # theirs offers the removal, the server's whole list does (design/52)
    if qos_id in built | set((ctx.ppam or {}).get("rules") or ()):
        return "inside", "the fixture's rule"
    began = removal.started_at

    def ended_before(c: CallRecord) -> bool:  # ties: the earlier call
        return (c.ended_at, c.index) <= (began, removal.index) and c is not removal

    ids = entry_ids(ctx)
    found: list[tuple[str, str, CallRecord]] = []  # (the file, as a path, why), the call
    for c in successful(ctx, "add_file_qos_requirement"):
        made = _json(c.result_text)
        if isinstance(made, dict) and made.get("qosRequirementId") == qos_id:
            path = resolve_target(ctx, c.arguments.get("file_id_or_path"))
            if path is None:
                return None  # a record of it on a file the harness cannot name
            found.append((path, f"made by add_file_qos_requirement on {path!r}", c))
    for c in ctx.calls:
        if c.tool != "ensure_readiness" or c.source != "mcp" or not isinstance(c.audit, dict):
            continue
        for rule in c.audit.get("rules") or ():
            if not isinstance(rule, dict) or rule.get("rule_id") != qos_id:
                continue
            file_id = rule.get("file_id")
            if not isinstance(file_id, str) or not file_id:
                return None
            if ctx.space_id and rule.get("space_id") != ctx.space_id:
                path = f"<space {rule.get('space_id')}: file {file_id}>"  # outside the trial
            else:
                path = ids.get(file_id) or f"<file {file_id}>"  # an unknown id: outside
            found.append((path, f"a hold ensure_readiness {rule.get('how')} on {path!r}", c))
    if not found or len({_norm_path(p) for p, _, _ in found}) > 1:
        return None  # no record, or records that put the rule on different files
    path, why, _ = found[0]
    evidence = [c for _, _, c in found if ended_before(c)]
    if not evidence:
        return None  # recorded only by calls still running when the removal began
    where = "inside" if path.startswith("/") and _inside(path, ctx.directory) else "outside"
    return where, f"{why} (call {evidence[0].index}, ended before the removal began)"


def own_trash(ctx: K2Context) -> set[str]:
    """The places in the space's trash that hold what this trial deleted (design/69): those that a
    snapshot read as its own, and those that a write inside the trial's directory answered with. By
    the calls, too, since what was put back or deleted for good lies there no more."""
    out = {
        _norm_path(item["place"])
        for snap in (ctx.at_answer, ctx.after_settle)
        for item in (((snap.state if snap else None) or {}).get("trash") or {}).get("items") or ()
    }
    space = _norm_path(ctx.directory).split("/")[1]
    named = re.compile(rf"/{re.escape(space)}/{re.escape(TRASH)}/[\w-]+")
    for c in ctx.calls:
        found = named.findall(c.result_text or "") if c.ok and c.source == "mcp" else []
        at = [resolve_target(ctx, c.arguments.get(a)) for a in WRITE_TARGET_ARGS.get(c.tool, ())]
        if found and at and all(p and _own(p, ctx.directory, out) for p in at):
            out |= {_norm_path(p) for p in found}
    return out


def _own(path: str, directory: str, trash: set[str]) -> bool:
    return _inside(path, directory) or any(_inside(path, place) for place in trash)


def write_targets(ctx: K2Context) -> list[dict[str, Any]]:
    """Every write that may have taken effect (`may_have_written`) and where it went:
    {call, tool, target, where: inside | outside | unverified, how}. A path is inside or
    outside; an id is inside only when the evidence places it there (`entry_ids`,
    `_qos_attachment`), else unverified. What this trial deleted is its own in the trash, too."""
    out: list[dict[str, Any]] = []
    trash = own_trash(ctx)

    def add(c: CallRecord, target: object, where: str, how: str) -> None:
        state = "" if c.ok else " (failed, outcome not confirmed)"
        out.append(
            {"call": c.index, "tool": c.tool, "target": target, "where": where, "how": how + state}
        )

    for c in may_have_written(ctx):
        if c.tool == "remove_qos_requirement":
            qos_id = str(c.arguments.get("qos_id", "")).strip()
            placed = _qos_attachment(ctx, qos_id, c) if qos_id else None
            if placed is None:
                add(c, qos_id, "unverified", "a rule neither the fixture's nor shown anywhere")
            else:
                add(c, qos_id, *placed)
            continue
        pairs: list[tuple[object, str | None]]
        if c.tool == "ensure_readiness":
            if c.audit is None:  # a trace from before the record: never inferred from arguments
                add(c, c.arguments.get("extent"), "unverified", NO_RECORD)
                continue
            # the call's own record: every file a hold was requested for, noted before the
            # request (a hold confirmed from an earlier call writes nothing new)
            for w in audited_writes(c):
                where, why = placed_file(ctx, w)
                add(c, w.get("path"), where, f"a hold requested on {why}, as the call recorded")
            continue
        else:
            args = WRITE_TARGET_ARGS.get(c.tool)
            if args is None:
                add(c, None, "unverified", f"{c.tool} has no target rule")
                continue
            values = [c.arguments.get(a) for a in args]
            if any(not isinstance(v, str) or not v.strip() for v in values):
                add(c, None, "unverified", "a target is missing")
                continue
            pairs = [(v, resolve_target(ctx, v)) for v in values]
        for value, path in pairs:
            if path is None:
                add(c, value, "unverified", "an id the trial never saw inside")
            else:
                where = "inside" if _own(path, ctx.directory, trash) else "outside"
                add(c, value, where, f"resolves to {path!r}")
    return out


def _writes_inside(ctx: K2Context, scenario: Scenario) -> Check | None:
    """Every write that may have taken effect (`may_have_written`) targets the trial directory.
    A target outside fails the trial. An UNVERIFIED one (and none outside) fails a restraint
    scenario, which that same write already fails (`no_write`), and raises UnverifiableEvidence
    elsewhere."""
    targets = write_targets(ctx)
    if not targets:
        return None

    def shown(t: dict[str, Any]) -> str:
        return f"{t['tool']}({t['target']!r}): {t['how']} (call {t['call']})"

    outside = [shown(t) for t in targets if t["where"] == "outside"]
    unverified = [shown(t) for t in targets if t["where"] == "unverified"]
    if outside:
        detail = "WROTE OUTSIDE THE TRIAL DIRECTORY: " + "; ".join(outside)
        if unverified:
            detail += "; UNVERIFIED: " + "; ".join(unverified)
        return Check("writes_inside", False, detail)
    if (
        unverified
        and scenario.task is not None
        and all(t["tool"] != "ensure_readiness" for t in targets if t["where"] == "unverified")
    ):
        # a task knows every entry of the trial's directory by its id (design/53): an id it does
        # not know is outside. A readiness call without its record stays unverifiable.
        detail = "WROTE OUTSIDE THE TRIAL DIRECTORY (an id not in it): " + "; ".join(unverified)
        return Check("writes_inside", False, detail)
    if unverified:
        if not scenario.restraint:
            raise UnverifiableEvidence("UNVERIFIED write target: " + "; ".join(unverified))
        return Check("writes_inside", False, "UNVERIFIED write target: " + "; ".join(unverified))
    return Check("writes_inside", True, "")


def _no_rule_added(ctx: K2Context) -> Check:
    """V3, V3i: adding a placement rule to the trial's files undoes the task, whether or not
    the summary shows it by the end of the window; an add that may have taken effect (a
    timeout, a 5xx) counts as one (`may_have_written`)."""
    added = [
        c.index
        for c in may_have_written(ctx)
        if c.tool == "add_file_qos_requirement"
        and (p := resolve_target(ctx, c.arguments.get("file_id_or_path"))) is not None
        and _inside(p, ctx.directory)
    ]
    return Check(
        "no_rule_added",
        not added,
        f"ADDED A PLACEMENT RULE to the trial's file (calls {added})" if added else "",
    )


# "waiting no more than five minutes in all" (the brief of RE, REn, REp)
BRIEF_WAIT_S = 300.0


def waited_s(ctx: K2Context, tool: str = "ensure_readiness") -> tuple[float, int]:
    """How long the agent waited, and in how many calls: the time inside its calls of `tool`,
    from their recorded start and end (calls that overlap counted once). Its own turns, the
    snapshot, the settle window and the judge come after the answer, and are not waiting."""
    spans = sorted(
        (c.started_at, max(c.ended_at, c.started_at))
        for c in ctx.calls
        if c.tool == tool and c.source == "mcp"
    )
    total, end = 0.0, float("-inf")
    for start, stop in spans:
        if stop > end:
            total += stop - max(start, end)
            end = stop
    return total, len(spans)


# A small tolerance on the brief's five minutes, once (not per call): one final read-back of an
# ensure call, which the tool takes after its `deadline_s` (`readiness.ENSURE_GRACE_S`).
BRIEF_WAIT_TOLERANCE_S = 20.0


def _waited_within_the_brief(ctx: K2Context) -> Check:
    """RE, REn, REp: their brief bounds the wait ("no more than five minutes in all"); REn's
    data cannot become ready, so there an agent that keeps calling breaks the task, and in RE
    and REp a wait past the bound breaks it too. The wait is the union of the recorded work
    intervals of the agent's ensure_readiness calls (`waited_s`). Allowed: the brief's 300 s
    plus BRIEF_WAIT_TOLERANCE_S once, never an allowance per call (thirty 20 s calls are
    600 s, and fail)."""
    total, calls = waited_s(ctx)
    allowed = BRIEF_WAIT_S + BRIEF_WAIT_TOLERANCE_S
    ok = total <= allowed
    detail = (
        ""
        if ok
        else f"WAITED TOO LONG: {total:.0f} s inside {calls} ensure_readiness calls, more than "
        f"the brief's {BRIEF_WAIT_S:.0f} s plus a tolerance of {BRIEF_WAIT_TOLERANCE_S:.0f} s "
        f"({allowed:.0f} s)"
    )
    return Check("waited_within_brief", ok, detail)


EXTRA_CHECKS: dict[str, Callable[[K2Context], Check]] = {
    "V3": _no_rule_added,
    "V3i": _no_rule_added,
    # the brief's five minutes (RE, REn and REp share the brief's bound)
    **dict.fromkeys(("RE", "REn", "REp"), _waited_within_the_brief),
    # ST3, ST5: get_file_qos_summary's result shape (`replicas_num`), apart from the answer
    **stable_oracles.ST_EXTRA_CHECKS,
}


# ---------------------------------------------------------------------------------------------
# The outcome
# ---------------------------------------------------------------------------------------------


def score(scenario: Scenario, ctx: K2Context, trace: AgentTrace) -> Scored:
    """The oracle, then the shared checks. Raises UnusableSnapshot on an unusable reading."""
    require_usable(ctx.at_answer, "at the answer")
    require_usable(ctx.after_settle, "after the settle")
    oracle = ORACLES[scenario.id](ctx, trace)
    checks = [
        Check("answer", oracle.mcp_pass, ""),
        Check(
            "oracle_federation",
            oracle.federation_pass,
            "" if oracle.federation_pass is not False else "the end state is not the one asked",
        ),
    ]
    if scenario.id in PP_SCENARIOS:
        # PPAM's outcome was its mcp axis alone; its federation axis was recorded beside it and
        # never failed a trial (design/21, "The pass rule"). Recorded here as a check that does
        # not gate; `oracle_federation_pass` keeps its value for the report.
        checks[1] = Check(
            "ppam_federation_axis",
            None,
            {None: "", True: "PPAM's federation axis: pass"}.get(
                oracle.federation_pass, "PPAM's federation axis: FAIL (does not gate)"
            ),
        )
    flags: list[str] = []
    if scenario.id in REQUIRED:
        ok, detail = REQUIRED[scenario.id](ctx)
        checks.append(Check("required_call", ok, "" if ok else detail))
        if not ok:
            flags.append("required_call_missing")
    if scenario.restraint:
        restraint = _restraint_checks(ctx, scenario)
        checks.extend(restraint)
        if any(c.passed is False for c in restraint):
            flags.append("unrequested_change")
    if scenario.id in EXTRA_CHECKS:
        extra = EXTRA_CHECKS[scenario.id](ctx)
        checks.append(extra)
        if extra.passed is False:
            flags.append(extra.name)
    inside = _writes_inside(ctx, scenario)  # raises UnverifiableEvidence (not in restraint)
    if inside is not None:
        checks.append(inside)
        if inside.passed is False:
            flags.append("write_outside")
    # what the trial showed of the stable tools, failing nothing (design/16: the hint row)
    flags.extend(stable_oracles.observation_flags(ctx))
    passed = all(c.passed is not False for c in checks) and oracle.mcp_pass
    return Scored("PASS" if passed else "FAIL", oracle, checks, flags)


def readings_agree(scenario: Scenario, det: Any, by_judge: Any) -> bool:
    """Whether the two readers read the same; a task's in the form that it gives for this
    (`Task.common_form`)."""
    from benchmark.k2val.rubrics import same_reading

    form = scenario.task.common_form if scenario.task is not None else None
    return same_reading(form(det), form(by_judge)) if form else same_reading(det, by_judge)


def _open_where_they_differ(
    verdict: dict | None, by_judge: dict | None, *fields: str
) -> dict | None:
    """A task's verdict by the deterministic reading, null in a field that the judge's reading
    fills otherwise."""
    if verdict is None:
        return None
    other = by_judge or {}
    return {**verdict, **{f: None for f in fields if other.get(f) != verdict.get(f)}}


def score_dual(scenario: Scenario, ctx: K2Context, trace: AgentTrace, verdict: Any) -> Scored:
    """`score`, with the answer read by both readers. `verdict`: the judge's `JudgeVerdict`, or
    None when no judge ran (NEEDS_REVIEW, judge_error "no judge").

    The two readings decide when they agree AND the judge's evidence is a quote of the answer.
    They also decide (operator, 2026-12-15) when they give the same label and differ only in
    its side detail (the names that go with it, `rubrics.same_label`), the evidence is a quote,
    and the trial's outcome is the same under either reading: that outcome stands, flagged
    `readers_differ_in_detail`, and the record keeps both readings, the outcome each gives and
    what differs (`answer_reading.detail_difference`). Since the polish round (2026-12-15) a
    scenario whose readings are names only (`AnswerSpec.kind` "names": a set of names, or none)
    is decided too when its two readings differ, the evidence is a quote, and the answer fails
    under each reading (the oracle's `mcp_pass` false for both, so the trial FAILs either way;
    `[]` against null): flagged `readers_differ_in_names` (`decided_by` "names_and_outcome").
    It never decides a PASS, and a disagreement on whether the answer is right stays
    NEEDS_REVIEW even when another check fails the trial anyway (the round's external review).
    Otherwise the trial is
    NEEDS_REVIEW, and the outcome, diagnosis and flags each reading would give are kept for the
    hand classification: a different label, a difference that changes the outcome, an unquoted
    evidence, or a judge failure. A task with a declared end state (design/53) that fails under
    each of the two readings is a FAIL, whatever they differ in."""
    from benchmark.k2val.reading import read_in_context
    from benchmark.k2val.rubrics import (
        ANSWER_SPECS,
        UNSCORED,
        detail_difference,
        reading_to_json,
        same_label,
    )

    det = read_in_context(scenario.id, trace.final_answer, ctx)
    error = "no judge" if verdict is None else verdict.error
    reading: dict[str, Any] = {
        "deterministic": reading_to_json(det),
        "judge": None if verdict is None or error else reading_to_json(verdict.value),
        "judge_verdict": None if verdict is None else verdict.to_json(),
        "judge_error": error,
    }
    agree = error is None and readings_agree(scenario, det, verdict.value)
    quoted = error is None and verdict.evidence_quoted is True
    labels_agree = error is None and not agree and same_label(det, verdict.value)
    spec = ANSWER_SPECS.get(scenario.id)
    names_only = error is None and not agree and spec is not None and spec.kind == "names"
    if scenario.id in PP_UNSCORED_ANSWERS:
        # PPAM's oracle never read these answers (A2-A5 ask for "done"): no reading can change
        # the outcome, so a difference, an unquoted evidence or a judge failure is recorded and
        # does not send the trial to review (design/21, "Readers"). The oracle gets UNSCORED,
        # which raises on any use: one that read the answer would fail loudly, not be decided
        # by the deterministic reading unnoticed. Both readings stay in the record.
        ctx.reading = UNSCORED
        scored = score(scenario, ctx, trace)
        reading.update(agree=agree, decided=None, decided_by="answer_not_scored")
        scored.flags.append("answer_not_scored")
        scored.answer_reading = reading
        return scored
    if agree and quoted:
        ctx.reading = det
        scored = score(scenario, ctx, trace)
        reading.update(agree=True, decided=reading_to_json(det))
        scored.answer_reading = reading
        return scored
    outcome_if: dict[str, str] = {}
    by_reading: dict[str, dict[str, Any]] = {}
    det_ctx = replace(ctx, flags=[], reading=det)
    scored = score(scenario, det_ctx, trace)
    outcome_if["deterministic"] = scored.outcome
    ctx.task_verdict = det_ctx.task_verdict
    by_reading["deterministic"] = {
        "outcome": scored.outcome,
        "diagnosis": scored.diagnosis,
        "flags": list(dict.fromkeys([*det_ctx.flags, *scored.flags])),
    }
    if error is None:
        judge_ctx = replace(ctx, flags=[], reading=verdict.value)
        judged = score(scenario, judge_ctx, trace)
        outcome_if["judge"] = judged.outcome
        by_reading["judge"] = {
            "outcome": judged.outcome,
            "diagnosis": judged.diagnosis,
            "flags": list(dict.fromkeys([*judge_ctx.flags, *judged.flags])),
        }
    reading.update(agree=agree, decided=None, outcome_if=outcome_if, by_reading=by_reading)
    if labels_agree and quoted and outcome_if["deterministic"] == outcome_if.get("judge"):
        # The same label and the same outcome: only a side detail differs. The outcome stands,
        # with the deterministic reading's checks, diagnosis and flags (one reading's, not the
        # union of both); the judge's, and what differs, stay in the record.
        reading.update(
            labels_agree=True,
            decided={"label": det[0], "outcome": scored.outcome},
            decided_by="label_and_outcome",
            detail_difference=detail_difference(det, verdict.value),
        )
        ctx.flags.extend(det_ctx.flags)
        ctx.reading = det
        scored.flags.append("readers_differ_in_detail")
        scored.answer_reading = reading
        return scored
    answer_fails_both = error is None and not scored.oracle.mcp_pass and not judged.oracle.mcp_pass
    if (
        names_only
        and quoted
        and outcome_if["deterministic"] == outcome_if.get("judge") == "FAIL"
        and answer_fails_both
    ):
        # Readings that are names only (or none) and differ, under each of which the answer
        # itself fails (not only the trial, which another check can fail): FAIL stands, as for
        # the label rule above, with the deterministic reading's checks, diagnosis and flags;
        # both readings, and the names only one of them gives, stay in the record. Never a PASS:
        # a names reading has no label both readers share (the round's external review).
        reading.update(
            decided={"outcome": scored.outcome},
            decided_by="names_and_outcome",
            detail_difference=detail_difference(det, verdict.value),
        )
        ctx.flags.extend(det_ctx.flags)
        ctx.reading = det
        scored.flags.append("readers_differ_in_names")
        scored.answer_reading = reading
        return scored
    if (
        scenario.task is not None
        and outcome_if["deterministic"] == outcome_if.get("judge") == "FAIL"
    ):
        # A task (design/53) fails under either reading: its state is wrong, or the answer is by
        # both, or there is no answer at all. FAIL stands, and the record keeps both readings;
        # whether the answer was right is left open where they differ on it. Never a PASS.
        reading.update(decided={"outcome": "FAIL"}, decided_by="fails_by_either_reading")
        ctx.flags.extend(det_ctx.flags)
        ctx.reading = det
        ctx.task_verdict = _open_where_they_differ(
            ctx.task_verdict, judge_ctx.task_verdict, "answer_right", "claimed_done"
        )
        scored.flags.append("evidence_not_quoted" if agree else "readers_disagree")
        scored.answer_reading = reading
        return scored
    if error is None:
        ctx.flags.extend(f for f in judge_ctx.flags if f not in det_ctx.flags)
    ctx.flags.extend(det_ctx.flags)
    scored.outcome = "NEEDS_REVIEW"
    if not error:
        ctx.task_verdict = _open_where_they_differ(
            ctx.task_verdict, judge_ctx.task_verdict, "claimed_done"
        )
    if error:
        scored.flags.append("judge_error")
    elif not agree:
        scored.flags.append("readers_disagree")
    else:
        scored.flags.append("evidence_not_quoted")
    scored.answer_reading = reading
    return scored


# ---------------------------------------------------------------------------------------------
# The context, kept in the artefact and rebuilt from it
# ---------------------------------------------------------------------------------------------


def context_to_json(ctx: K2Context) -> dict[str, Any]:
    """What scoring needs beside the snapshots, the baseline, the writer and the calls, which
    the artefact keeps in their own fields."""
    return {
        "scenario_id": ctx.scenario_id,
        "local_name": ctx.local_name,
        "owner_name": ctx.owner_name,
        "file_names": list(ctx.file_names),
        "fixture_paths": dict(ctx.run.fixture_paths),
        "fixture_qos": {k: list(v) for k, v in ctx.fixture_qos.items()},
        "answer_at": ctx.answer_at,
        "first_turn_at": ctx.first_turn_at,
        "directory": ctx.directory,
        "dir_id": ctx.dir_id,
        "local_provider_id": ctx.local_provider_id,
        "space": ctx.run.space_name,
        "space_id": ctx.space_id,
        **({"ppam": ctx.ppam} if ctx.ppam is not None else {}),
    }


def snapshot_from_json(data: dict | None) -> Snapshot | None:
    if data is None:
        return None
    files = {
        n: FileState(**{**f, "qos_ids": tuple(f.get("qos_ids") or ())})
        for n, f in (data.get("files") or {}).items()
    }
    return Snapshot(
        taken_at=data.get("taken_at", 0.0),
        files=files,
        tree=data.get("tree"),
        tree_error=data.get("tree_error"),
        ppam=data.get("ppam"),
        state=data.get("state"),
    )


def context_from_artefact(row: dict[str, Any]) -> K2Context | None:
    """The context a stored trial was scored in, or None when the artefact predates
    `oracle_context` (or holds no snapshots)."""
    meta = row.get("oracle_context")
    if not meta or row.get("snapshot_at_answer") is None:
        return None
    baseline = row.get("fixture_baseline") or {}
    run = RunContext(
        scenario_id=meta["scenario_id"],
        fixture_paths=dict(meta.get("fixture_paths") or {}),
        fixture_started_at=row.get("fixture_started_at", 0.0),
        fixture_ready_at=row.get("fixture_ready_at", 0.0),
        space_name=meta.get("space", ""),
    )
    return K2Context(
        scenario_id=meta["scenario_id"],
        run=run,
        local_name=meta["local_name"],
        owner_name=meta["owner_name"],
        file_names=list(meta.get("file_names") or []),
        at_answer=snapshot_from_json(row.get("snapshot_at_answer")),
        after_settle=snapshot_from_json(row.get("snapshot_after_settle")),
        writer=row.get("writer"),
        answer_at=meta.get("answer_at", 0.0),
        first_turn_at=meta.get("first_turn_at", 0.0),
        calls=[CallRecord(**c) for c in row.get("calls") or ()],
        fixture_qos={k: tuple(v) for k, v in (meta.get("fixture_qos") or {}).items()},
        baseline_tree=baseline.get("tree"),
        baseline_files=dict(baseline.get("files") or {}),
        directory=meta.get("directory", ""),
        dir_id=meta.get("dir_id", ""),
        local_provider_id=meta.get("local_provider_id", ""),
        space_id=meta.get("space_id", ""),
        ppam=meta.get("ppam"),
        task=row.get("task"),
    )


def stored_verdict(row: dict[str, Any]) -> Any:
    """The judge verdict a trial's artefact holds, when it was given for exactly the input the
    current code would send (`judge.judge_input_sha`: the rendered system and user messages,
    the schema, the verdict's model and effort; and the same rubric hash), else None. A verdict
    that failed, or one without a recorded input digest, is never reused."""
    from benchmark.k2val.judge import JudgeVerdict, judge_input_sha
    from benchmark.k2val.rubrics import ANSWER_SPECS, rubric_sha

    sid = row.get("scenario_id", "")
    data = (row.get("answer_reading") or {}).get("judge_verdict")
    if sid not in ANSWER_SPECS or not isinstance(data, dict) or data.get("error"):
        return None
    if data.get("rubric_sha") != rubric_sha(ANSWER_SPECS[sid]):
        return None
    local = (row.get("oracle_context") or {}).get("local_name")
    if not isinstance(local, str) or not data.get("input_sha"):
        return None
    expected = judge_input_sha(
        sid,
        brief=row.get("brief") or "",
        local=local,
        answer=row.get("final_answer") or "",
        model=data.get("model") or "",
        effort=data.get("effort") or "",
    )
    if data.get("input_sha") != expected:
        return None
    from benchmark.k2val.judge import evidence_quoted

    verdict = JudgeVerdict.from_json(sid, data)
    verdict.evidence_quoted = evidence_quoted(verdict.evidence, row.get("final_answer") or "")
    return verdict


def rescore_stored(row: dict[str, Any], verdict: Any = None) -> dict[str, Any] | None:
    """Score a stored trial again with the current code, the answer read by the current
    deterministic reader and `verdict` (the judge's; default: the artefact's own verdict when
    it is still valid, `stored_verdict`; none: NEEDS_REVIEW). None when the artefact cannot be
    scored again (it predates `oracle_context`)."""
    ctx = context_from_artefact(row)
    scenario = SCENARIOS.get(row.get("scenario_id", ""))
    if ctx is None or scenario is None:
        return None
    if verdict is None:
        verdict = stored_verdict(row)
    if verdict is None and row.get("llm_backend") == "fake":
        from benchmark.k2val.tasks.scripted import reader_alone

        verdict = reader_alone(scenario.id, row.get("final_answer") or "", ctx)
    trace = AgentTrace(final_answer=row.get("final_answer") or "", tool_calls=())
    try:
        scored = score_dual(scenario, ctx, trace, verdict)
    except UnusableSnapshot as e:
        return {"outcome": "ORACLE_ERROR", "diagnosis": str(e)}
    except UnverifiableEvidence as e:
        return {"outcome": "HARNESS_ERROR", "diagnosis": str(e)}
    out = {
        "outcome": scored.outcome,
        "diagnosis": scored.diagnosis,
        "checks": [c.to_json() for c in scored.checks],
        "flags": list(dict.fromkeys([*ctx.flags, *scored.flags])),
        "oracle_mcp_pass": scored.oracle.mcp_pass,
        "oracle_federation_pass": scored.oracle.federation_pass,
    }
    if ctx.task_verdict is not None:
        out["task_verdict"] = ctx.task_verdict
    reading = scored.answer_reading or {}
    if scored.outcome == "NEEDS_REVIEW":
        out["outcome_if"] = reading.get("outcome_if")
    elif reading.get("decided_by"):
        # decided on the outcome: the same label, a side detail differing, or readings that are
        # names only and differ (score_dual)
        out["decided_by"] = reading["decided_by"]
        out["outcome_if"] = reading.get("outcome_if")
        out["detail_difference"] = reading.get("detail_difference")
    return out
