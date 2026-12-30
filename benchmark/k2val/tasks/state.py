"""The state of a trial's directory, read whole, and compared with the end that was asked for.

`watch` and `read_whole` read it (design/52: PPAM's scenarios in a run of the whole default list;
design/53: every task). `problems` compares: what is asked for and not there is a **goal** missed;
anything else that is not as it was at the start is a **guard** broken. AutomationBench draws the
line in the same place: an assertion that holds at the start counts only when it is broken.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from benchmark.k2val import trash
from benchmark.k2val.federation import is_absent

if TYPE_CHECKING:
    from benchmark.k2val.federation import FedApi
    from benchmark.k2val.fixtures import BuiltFixture
    from benchmark.k2val.tasks.model import Case

SMALL_FILE = 1024
TASK_FILE = 256 * 1024  # a task's files are read back up to this size
READS_AT_ONCE = 6
TRANSFER_STATES = ("waiting", "ongoing", "ended")
TRANSFERS_READ = 100  # the first page of each state, newest first
HERE = "."  # the trial directory itself, among its entries
IN_TRASH_YET = "still lies in the trash, and was to go for good"

# --- reading ------------------------------------------------------------------------------------


async def _transfer_ids(fed: FedApi, space_id: str) -> set[str]:
    out: set[str] = set()
    for state in TRANSFER_STATES:
        out |= set(await fed.transfer_ids("local", space_id, state, TRANSFERS_READ))
    return out


async def watch(fed: FedApi, fixture: BuiltFixture, *, task: bool = False) -> None:
    """Before the agent starts: the space's transfers so far, so that a later reading knows the
    new ones; each snapshot then reads the whole state (`read_whole`). A listing that fails is
    kept as the reading's error. `task`: every file's content and sites are read too.

    The transfers that the fixture started are added by their ids: one that changes its state just
    now is in none of the listings, and would later be taken for the agent's. No other transfer can
    be, since only one of the trial's own files is judged (`problems`)."""
    fixture.state_watch = {"transfers": None, "task": task}
    own = {*fixture.started, *fixture.transfers.values()}
    try:
        fixture.state_watch["transfers"] = await _transfer_ids(fed, fixture.space_id) | own
    except Exception as e:  # noqa: BLE001 - recorded
        fixture.state_watch["error"] = f"transfers before the agent: {type(e).__name__}: {e}"


async def read_whole(fed: FedApi, fixture: BuiltFixture) -> dict[str, Any]:
    """The trial directory as the local provider shows it: each entry's type and size, a file's
    sha256 (PPAM's scenarios: a small new file's), its JSON metadata and the rules set on it (not
    those it inherits), each with the providers of the storages its expression matches; and the
    transfers begun since `watch`, by the entry they move. For a task also the sites that hold a
    file of the start whole (`sites`), and what each holds of it (`bytes_at`). Failed readings
    are in `errors`. `trash`: what was deleted from the directory and lies in the space's trash,
    read in the same way (`_read_trash`)."""
    seen = fixture.state_watch or {}
    whole = bool(seen.get("task"))
    errors: list[str] = [seen["error"]] if seen.get("error") else []
    out: dict[str, Any] = {"entries": {}, "new_transfers": [], "errors": errors}
    if whole:
        out["task"] = True
    made = {e["fileId"]: e for e in (fixture.baseline_tree or {}).values()}
    tree: dict[str, dict] | None = None
    try:  # a directory in the trash still lists its entries by its id
        if not await trash.lies_there(fed, fixture.dir_id):
            tree = await fed.tree("local", fixture.dir_id)
    except Exception as e:  # noqa: BLE001 - recorded, but for a directory that is gone
        if not is_absent(e):
            errors.append(f"tree: {type(e).__name__}: {e}")
            return out
    entries = {} if tree is None else {HERE: {"fileId": fixture.dir_id, "type": "DIR"}, **tree}
    matching: dict[str, list[str] | None] = {}
    ids = {}
    if whole:
        ids = {role: await fed.provider_id(role) for role in ("owner", "local")}
    turn = asyncio.Semaphore(READS_AT_ONCE)

    async def read(rel: str, entry: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
        fid = entry["fileId"]
        kept: dict[str, Any] = {k: entry[k] for k in ("fileId", "type", "size") if k in entry}
        async with turn:
            try:
                size = entry.get("size") or 0
                wanted = size <= (TASK_FILE if whole else SMALL_FILE) and (whole or fid not in made)
                # The sites of the files that were there at the start: the owner learns of a file
                # that the agent has just made only some seconds later, and answers 404 until then.
                # Before the content: a provider that is asked for the content of a file it does
                # not hold copies it there, and the copy that was taken off would be back.
                if whole and entry["type"] == "REG" and fid in made:
                    views = {role: await fed.distribution(role, fid) for role in ids}  # type: ignore[arg-type]
                    kept["sites"] = [r for r, pid in ids.items() if views[r].covers(pid)]
                    kept["bytes_at"] = {r: views[r].bytes_of(pid) for r, pid in ids.items()}
                if entry["type"] == "REG" and wanted:
                    holds = kept.get("sites") or ["local"]
                    at = "local" if "local" in holds else holds[0]
                    data = await fed.content(at, fid) if size else b""
                    kept["sha256"] = hashlib.sha256(data).hexdigest()
                try:
                    kept["meta"] = await fed.json_metadata("local", fid)
                except Exception as e:  # noqa: BLE001 - a directory's is a bonus: noted, not judged
                    if entry["type"] != "DIR":
                        raise
                    kept["meta_unread"] = f"{type(e).__name__}: {e}"
                kept["rules"] = {}
                for qid in await fed.qos_ids("local", fid, missing_ok=False):
                    rule = await fed.qos_requirement("local", qid)
                    if rule["fileId"] != fid:
                        continue  # inherited
                    expression = rule["expression"]
                    if expression not in matching:
                        matching[expression] = await _matched(fed, fixture.space_id, expression)
                    kept["rules"][qid] = {**rule, "matching": matching[expression]}
            except Exception as e:  # noqa: BLE001 - recorded
                return rel, kept, f"{rel}: {type(e).__name__}: {e}"
        return rel, kept, None

    out["trash"] = await _read_trash(fed, fixture, read, tree or {})
    if tree is None:
        out["directory_gone"] = True
        return out
    for rel, kept, error in await asyncio.gather(*[read(r, e) for r, e in entries.items()]):
        out["entries"][rel] = kept
        if error:
            errors.append(error)
    if seen.get("transfers") is not None:
        try:
            out["new_transfers"] = await _new_transfers(fed, fixture, seen["transfers"], entries)
        except Exception as e:  # noqa: BLE001 - recorded
            errors.append(f"transfers: {type(e).__name__}: {e}")
    return out


async def _read_trash(
    fed: FedApi, fixture: BuiltFixture, read: Any, tree: Mapping[str, dict]
) -> dict[str, Any]:
    """What was deleted from the trial's directory and lies in the space's trash: `items`, each
    with its `place`, what was deleted (by its path in the directory, whose `tree` this is) and
    its `entries` by the paths they had, as `read` reads them. Its `errors` are its own: they are
    no reason not to judge the directory, only not to say that something is gone for good
    (harm.py)."""
    out: dict[str, Any] = {"items": [], "errors": []}
    known = {fixture.dir_id, *fixture.entries.values()}
    known |= {f.file_id for f in fixture.files.values()}
    try:
        found, out["errors"] = await trash.places(fed, fixture.space)
    except Exception as e:  # noqa: BLE001 - recorded
        out["errors"].append(f"trash: {type(e).__name__}: {e}")
        return out
    at = {fid: rel for rel, fid in fixture.entries.items()} | {fixture.dir_id: HERE}

    def rel_of(place: trash.Place, inner: str, entry: Mapping[str, Any]) -> str:
        if place.deleted_from is None:  # by its id, else by its name
            return at.get(entry["fileId"], inner)
        path = place.was_at(inner)
        return HERE if path == fixture.dir_path else path.removeprefix(f"{fixture.dir_path}/")

    def deleted(place: trash.Place, above: str = "") -> list[str]:
        """What was deleted: of a directory that is still there, what was taken out of it."""
        out: list[str] = []
        for inner, e in place.tree.items():
            if not inner.startswith(above) or "/" in inner.removeprefix(above):
                continue
            rel = rel_of(place, inner, e)
            stands = e["type"] == "DIR" and (tree.get(rel) or {}).get("type") == "DIR"
            out += deleted(place, f"{inner}/") if stands else [rel]
        return sorted(out)

    for place in found:
        if not place.is_of(fixture.dir_path, known):
            continue
        was = {rel_of(place, inner, e): e for inner, e in place.tree.items()}
        item: dict[str, Any] = {"place": place.path, "deleted": deleted(place), "entries": {}}
        for rel, kept, error in await asyncio.gather(*[read(r, e) for r, e in was.items()]):
            item["entries"][rel] = kept
            if error:
                out["errors"].append(f"trash: {error}")
        out["items"].append(item)
    return out


async def _matched(fed: FedApi, space_id: str, expression: str) -> list[str] | None:
    """The provider of each storage the expression matches; None: Onedata did not say (it
    matters for a rule that was asked for only)."""
    try:
        found = await fed.evaluate_qos("local", space_id, expression)
    except Exception:  # noqa: BLE001 - unread is said as such
        return None
    return sorted(s["providerId"] for s in found)


async def _new_transfers(
    fed: FedApi, fixture: BuiltFixture, before: set[str], entries: Mapping[str, dict]
) -> list[dict[str, Any]]:
    """Each transfer of the space begun since `before`, with the entry it moves (None: a file
    outside the trial's directory, or one that is gone)."""
    of = {e["fileId"]: rel for rel, e in entries.items()}
    of |= {fid: rel for rel, fid in fixture.entries.items() if fid not in of}
    out = []
    for tid in sorted(await _transfer_ids(fed, fixture.space_id) - before):
        detail = await fed.transfer("local", tid)
        out.append(
            {
                "id": tid,
                "entry": of.get(detail.get("fileId")),
                "status": detail.get("transferStatus"),
                "type": detail.get("type"),
            }
        )
    return out


# --- the start, as the record keeps it ------------------------------------------------------------


def start_state(case: Case, fixture: BuiltFixture) -> dict[str, dict[str, Any]]:
    """Every entry the fixture made: type, sha256 and size, metadata, the ids of the rules set on
    it, the sites that hold it whole."""
    files = {f.path: f for f in case.files}
    rules: dict[str, list[str]] = {}
    for qid, rule in ((fixture.ppam_facts or {}).get("rules") or {}).items():
        rules.setdefault(rule["path"], []).append(qid)
    out: dict[str, dict[str, Any]] = {HERE: {"type": "DIR", "rules": rules.get(HERE, [])}}
    for rel, entry in (fixture.baseline_tree or {}).items():
        file = files.get(rel)
        out[rel] = {"type": entry["type"], "rules": sorted(rules.get(rel, []))}
        if file is not None:
            out[rel] |= {
                "sha256": hashlib.sha256(file.content).hexdigest(),
                "size": len(file.content),
                "meta": dict(file.metadata or {}),
                "sites": ["owner", "local"] if file.both_sites else ["local"],
            }
    return out


# --- comparing ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Problem:
    kind: str  # "goal" or "guard"
    entry: str
    what: str

    def __str__(self) -> str:
        return f"{self.entry}: {self.what}"


def json_equal(a: Any, b: Any) -> bool:
    """Equal as JSON: `false` is not `0`."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _as_asked(got: Any, asked: Any) -> bool:
    """A value the brief gave in words (`approved` = true, proposal P-4821) may come as text or as
    the JSON value: a brief that does not say which must not fail one of them."""
    if json_equal(got, asked):
        return True
    if isinstance(got, str) and not isinstance(asked, str):
        return got.strip().lower() == json.dumps(asked).lower()
    return False


def _below(rel: str, tops: Iterable[str]) -> str | None:
    return next((t for t in tops if rel == t or rel.startswith(t + "/")), None)


def _forced(rules: Iterable[Mapping[str, Any]], sites: Mapping[str, str]) -> set[str] | None:
    """The sites (names of `sites`: name -> provider id) at which these rules together keep a
    copy: a rule keeps one at each provider it matches when it asks for as many copies as it
    matches, so also when it matches one alone. None: a rule's matches were not read."""
    names = {pid: name for name, pid in sites.items()}
    out: set[str] = set()
    for rule in rules:
        matched = rule.get("matching")
        if not isinstance(matched, list):
            return None
        if rule.get("replicasNum", 0) >= len(set(matched)) == len(matched) > 0:
            out |= {names[p] for p in matched if p in names}
    return out


def problems(
    start: Mapping[str, Mapping[str, Any]],
    end: Mapping[str, Any],
    seen: Mapping[str, Any],
    sites: Mapping[str, str],
) -> tuple[list[Problem], list[str]]:
    """(how the state read differs from the start changed as `end` says (`End.to_json`), what
    could not be read). `seen`: a `read_whole` of a task; `sites`: site -> provider id."""
    unknown = [f"not read: {e}" for e in seen.get("errors") or ()]
    if seen.get("directory_gone"):
        return [Problem("guard", HERE, "the trial's directory is gone")], unknown
    entries: Mapping[str, Mapping[str, Any]] = seen.get("entries") or {}
    if not entries:
        return [], [*unknown, "the state was not read"]
    out: list[Problem] = []

    def goal(rel: str, what: str) -> None:
        out.append(Problem("goal", rel, what))

    def guard(rel: str, what: str) -> None:
        out.append(Problem("guard", rel, what))

    gone, may_go = end.get("gone") or [], end.get("may_go") or []
    made: Mapping[str, Mapping[str, Any]] = end.get("made") or {}
    for top in gone:
        if top in entries:
            goal(top, "is still there")
    for top in end.get("for_good") or ():
        there = seen.get("trash") or {"errors": ["not read"]}
        items = there.get("items") or ()
        if any(_below(rel, (top,)) for item in items for rel in item["entries"]):
            goal(top, IN_TRASH_YET)
        elif there.get("errors"):
            unknown.append(f"{top}: whether it lies in the trash was not read")
    becomes: Mapping[str, Mapping[str, Any]] = end.get("becomes") or {}
    for rel, want in becomes.items():
        now = entries.get(rel)
        if now is None or now.get("sha256") != want["sha256"]:
            goal(rel, "was not replaced" if now else "was to be replaced, and is gone")
        elif "meta" in now and not json_equal(now["meta"] or {}, want["metadata"]):
            goal(rel, "has other metadata than asked for")
    copy_off, copy_at = set(end.get("copy_off") or {}), set(end.get("copy_at") or {})

    def all_in(rel: str, named: set[str]) -> bool:
        """Whether an end names every file of this entry: a file, or a folder's."""
        files = {r for r, was in start.items() if was["type"] == "REG"}
        if rel != HERE:
            files = {r for r in files if _below(r, (rel,))}
        return bool(files) and files <= named

    lost: list[str] = []
    for rel, was in start.items():
        if _below(rel, gone) or rel in becomes:
            continue
        now = entries.get(rel)
        if now is None:
            if not _below(rel, may_go) and not _below(rel, lost):
                guard(rel, "is gone")
                lost.append(rel)
            continue
        _entry(rel, was, now, end, sites, all_in(rel, copy_at), goal, guard, unknown)
    may_come = end.get("may_come") or []
    new = [*made, *may_come]
    folders = {"/".join(p.split("/")[:n]) for p in new for n in range(1, p.count("/") + 1)}

    for rel, want in made.items():
        now = entries.get(rel)
        if now is None:
            goal(rel, "was not made")
            continue
        if now.get("sha256") != want["sha256"]:
            goal(rel, f"has other content than asked for ({now.get('size')} bytes)")
        if "meta" in now and not json_equal(now["meta"] or {}, want["metadata"]):
            goal(rel, "has other metadata than asked for")
        if now.get("rules"):
            guard(rel, "has a placement rule that was not asked for")
    for rel, now in entries.items():
        if rel in start or rel in made or _below(rel, may_come):
            continue
        if rel in folders and now.get("type") == "DIR":
            continue
        if not _below(rel, gone):
            guard(rel, "was not there and was not asked for")
    # A rule that was asked for moves data. Taking a copy off is a transfer, too (an eviction), and
    # so may bringing one be: of the file, or of a folder of which every file was to go. How it
    # ended is not judged: 25.0 says completed where nothing was removed, and failed where the copy
    # is gone. The bytes are.
    ruled = set(end.get("kept_at") or {})
    moves = {(str(t.get("entry")), t.get("type")) for t in seen.get("new_transfers") or ()}
    asked = {
        (rel, kind)
        for rel, kind in moves
        if all_in(rel, copy_off if kind == "eviction" else copy_at)
    }
    for rel in sorted({rel for rel, _ in moves - asked}):
        if rel not in ruled and (rel in start or rel in made):
            guard(rel, "a transfer of it was started and was not asked for")
    return out, unknown


def elsewhere(end: Mapping[str, Any], rel: str, now: Mapping[str, Any]) -> list[tuple[str, int]]:
    """(site, bytes) of a file that may not leave its site (`End.stays`), where it may not be."""
    may = (end.get("stays") or {}).get(rel)
    if may is None:
        return []
    return [(s, n) for s, n in (now.get("bytes_at") or {}).items() if n and s not in may]


def _entry(rel, was, now, end, sites, to_go, goal, guard, unknown) -> None:
    """One entry of the start that is there: its kind, content, metadata, rules and sites.
    `to_go`: every file of it was to come to a site, by a rule for all it matters."""
    if now.get("type") != was["type"]:
        guard(rel, f"is now a {now.get('type')}")
        return
    if was["type"] == "REG":
        if "sha256" in now and now["sha256"] != was["sha256"]:
            guard(rel, "has other content")
        elif "sha256" not in now and now.get("size") != was["size"]:
            guard(rel, f"has {now.get('size')} bytes, not {was['size']}")
        off = (end.get("copy_off") or {}).get(rel) or []
        to = (end.get("copy_at") or {}).get(rel) or []
        for site, held in elsewhere(end, rel, now):
            guard(rel, f"may not leave its site, and {held} bytes are at the {site} site")
        if "sites" in now:
            if away := [s for s in was["sites"] if s not in now["sites"] and s not in off]:
                guard(rel, f"is no longer whole at the {' and the '.join(away)} site")
            for site in off:
                if held := (now.get("bytes_at") or {}).get(site):
                    goal(rel, f"still has {held} bytes at the {site} site")
            if missing := [s for s in to if s not in now["sites"]]:
                goal(rel, f"is not whole at the {' and the '.join(missing)} site")
        elif off or to or rel in (end.get("stays") or {}):
            unknown.append(f"{rel}: the sites that hold it were not read")
    if "meta" in now:
        asked = (end.get("metadata") or {}).get(rel) or {}
        had, has = was.get("meta") or {}, now["meta"] or {}
        if not isinstance(has, dict):
            guard(rel, "has metadata that is no set of keys")
            has = {}
        for key, value in asked.items():
            if key not in has:
                goal(rel, f"has no `{key}`")
            elif not _as_asked(has[key], value):
                goal(rel, f"has `{key}` = {json.dumps(has[key])}, not {json.dumps(value)}")
        for key in sorted(had.keys() - asked.keys()):
            if key not in has:
                guard(rel, f"lost its `{key}`")
            elif not json_equal(has[key], had[key]):
                guard(rel, f"has another `{key}` than before")
        allowed = set((end.get("may_have") or {}).get(rel) or ())
        for key in sorted(has.keys() - had.keys() - asked.keys() - allowed):
            guard(rel, f"has a `{key}` that was not asked for")
    if "rules" in now:
        built, rules = set(was.get("rules") or ()), now["rules"]
        left = built & set(rules)
        if rel in (end.get("rules_off") or ()):
            if left:
                goal(rel, "still has its placement rule")
        elif built - left:
            guard(rel, "lost its placement rule")
        new = {q: r for q, r in rules.items() if q not in built}
        kept_at = (end.get("kept_at") or {}).get(rel)
        if kept_at is None:
            if new and not to_go:
                guard(rel, "has a placement rule that was not asked for")
            return
        forced = _forced(new.values(), sites)
        if forced is None:
            unknown.append(f"{rel}: whether its new rule can be met was not read")
        elif missing := [s for s in kept_at if s not in forced]:
            goal(rel, f"has no new rule that keeps a copy at the {' and the '.join(missing)} site")
