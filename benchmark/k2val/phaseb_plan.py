"""Phase B's round plans (design/23): which runs a round holds, in which lane and order.

A round is a file, `benchmark/k2val/phaseb_rounds/round-<N>.toml`. The queue
(`phaseb_queue.sh`) and the report (`phaseb.py`) read it through this module, so the run list,
the run-id prefix, the pin file's name and the server the round is defined on are written once.

A plan may be named instead of numbered: phase C's is `round-c.toml` (`round = "c"`), whose PPAM
runs are `ppam-c-<config>` (a number N gives `ppam-b<N>-<config>`) and whose dry run says phase C.
A named plan is not one of phase B's rounds: `rounds` and `server_trees` list the numbered ones
only, so the phase B report never reads it, and `plans` and `check` take every plan.

    python3 benchmark/k2val/phaseb_plan.py rounds                     # the numbered plans
    python3 benchmark/k2val/phaseb_plan.py plans                      # every plan
    python3 benchmark/k2val/phaseb_plan.py tree <round>
    python3 benchmark/k2val/phaseb_plan.py phase <round>              # B, or the plan's `phase`
    python3 benchmark/k2val/phaseb_plan.py lanes <round>              # id|stage|title
    python3 benchmark/k2val/phaseb_plan.py together <round>           # lane ids, space-separated
    python3 benchmark/k2val/phaseb_plan.py records <round> <lane>     # id|configs|scenarios|k|sec
    python3 benchmark/k2val/phaseb_plan.py pending <round> <lane>     # what is not in the queue yet
    python3 benchmark/k2val/phaseb_plan.py check [<round> ...]        # the plan's own invariants

Standard library only (Python 3.11+, `tomllib`): the queue runs it from the script's own directory,
with no virtual environment. The file's format:

    round = 2                          # the file's own number (round-<N>.toml), or a name ("c")
    phase = "B"                        # optional, B by default: what the dry run calls the plan
    arm_title = "b2 (...)"             # the report's name for the round's arm
    server_tree = "<sha>"              # onedata_mcp/'s tree object; "" until the server is fixed
    default_ppam_seconds = 5500        # for a config with no entry below
    start_together = ["1", "2"]        # the lanes a start with no --lane runs side by side

    [ppam_seconds]                     # rough seconds of one PPAM run (18 scenarios, K=8)
    gemma = 4860

    [measured_trees]                   # optional: a config measured before server_tree moved, and
    gemma = "<sha>"                    # the tree its PPAM run's records are read on (phase C)

    [[lane]]
    id = "1"
    stage = 1                          # stage 1 lanes share no config; stage 2 runs after them
    title = "..."
    ppam = ["gemma", "glm"]            # run ids ppam-b<N>-<config>, K = ppam_k (8), in this order
    pending = ["..."]                  # text shown in the dry run: runs not written down yet

    [[lane.run]]                       # after the lane's PPAM runs, in this order
    id = "..."
    configs = ["a", "b"]
    scenarios = ["X", "Y"]
    k = 3
    seconds = 6000
    when_env = {name = "NAME", equals = "1", default = "1"}   # optional: the run is in the plan
                                       # only when $NAME (or the default) equals the value

The queue prints `records` lines as `id|configs|scenarios|k|seconds`, `scenarios` being `PPAM` for
PPAM's 18, and applies `PHASEB_SKIP` itself.
"""

from __future__ import annotations

import os
import re
import sys
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROUNDS_DIR = Path(__file__).resolve().parent / "phaseb_rounds"
PPAM = "PPAM"  # a run of PPAM's 18 scenarios (K=8 in a round's own PPAM runs)
PPAM_SCENARIOS = 18
PPAM_PREFIX = "PP-"  # the id prefix of PPAM's scenarios in the harness (`ppam_scenarios.PREFIX`)
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# A named plan's key: lower case, a letter first, hyphens between words (`c`). Digits alone are a
# round's number, so a name is never one.
PLAN_NAME = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
_PHASE = re.compile(r"^[A-Za-z0-9]{1,4}$")
_TREE = re.compile(r"[0-9a-f]{40}")  # a full git tree object
# phase A's run-id prefixes (`ppam-snapshot-`, `ppam-master-`): a named plan may not take them
RESERVED_NAMES = frozenset({"snapshot", "master"})


def plan_key(text: str) -> int | str:
    """A plan's key as a command line gives it: digits are a round's number, anything else a
    name (`load` refuses what is no name)."""
    return int(text) if re.fullmatch(r"[0-9]+", text) else text


@dataclass(frozen=True)
class Run:
    rid: str
    configs: tuple[str, ...]
    scenarios: tuple[str, ...]  # (PPAM,) for PPAM's 18
    k: int
    seconds: int
    when_env: tuple[str, str, str] | None = None  # (name, equals, default)

    @property
    def is_ppam(self) -> bool:
        return self.scenarios == (PPAM,)

    def included(self, env: Mapping[str, str]) -> bool:
        if self.when_env is None:
            return True
        name, equals, default = self.when_env
        return (env.get(name) or default) == equals

    def line(self) -> str:
        scen = PPAM if self.is_ppam else ",".join(self.scenarios)
        return f"{self.rid}|{','.join(self.configs)}|{scen}|{self.k}|{self.seconds}"

    def trials(self) -> int:
        n = PPAM_SCENARIOS if self.is_ppam else len(self.scenarios)
        return len(self.configs) * n * self.k


@dataclass(frozen=True)
class Lane:
    id: str
    stage: int
    title: str
    runs: tuple[Run, ...]
    pending: tuple[str, ...] = ()


@dataclass(frozen=True)
class Plan:
    number: int | str  # a round's number, or a named plan's name (`c`)
    arm_title: str
    server_tree: str
    start_together: tuple[str, ...]
    lanes: tuple[Lane, ...]
    ppam_k: int = 8
    phase: str = "B"
    # config -> the onedata_mcp/ tree its PPAM run was measured on, where that is not server_tree
    measured_trees: Mapping[str, str] = field(default_factory=dict)
    source: Path | None = field(default=None, compare=False)

    @property
    def prefix(self) -> str:
        """The run-id prefix of the plan's PPAM runs: `ppam-b<N>-` for round N, `ppam-<name>-`
        for a named plan."""
        return _prefix(self.number)

    def lane(self, lane_id: str) -> Lane:
        for lane in self.lanes:
            if lane.id == lane_id:
                return lane
        raise KeyError(f"round {self.number} has no lane {lane_id!r}")

    def runs(self, env: Mapping[str, str] | None = None) -> list[tuple[Lane, Run]]:
        env = os.environ if env is None else env
        return [(lane, r) for lane in self.lanes for r in lane.runs if r.included(env)]


class PlanError(ValueError):
    pass


def _prefix(key: int | str) -> str:
    return f"ppam-b{key}-" if isinstance(key, int) else f"ppam-{key}-"


def round_path(number: int | str, directory: Path | None = None) -> Path:
    return (directory or ROUNDS_DIR) / f"round-{number}.toml"


def available_rounds(directory: Path | None = None) -> list[int]:
    """The numbered plans (phase B's rounds): the report reads these and no other."""
    found = []
    for p in (directory or ROUNDS_DIR).glob("round-*.toml"):
        m = re.fullmatch(r"round-(\d+)\.toml", p.name)
        if m:
            found.append(int(m[1]))
    return sorted(found)


def available_plans(directory: Path | None = None) -> list[int | str]:
    """Every plan: the numbered ones, then the named ones by name."""
    names = []
    for p in (directory or ROUNDS_DIR).glob("round-*.toml"):
        m = re.fullmatch(r"round-([a-z][a-z0-9-]*)\.toml", p.name)
        if m and PLAN_NAME.match(m[1]):
            names.append(m[1])
    return [*available_rounds(directory), *sorted(names)]


def _strs(value: object, what: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or not all(isinstance(x, str) for x in value):
        raise PlanError(f"{what}: a non-empty list of strings is needed")
    bad = [x for x in value if not _NAME.match(x)]
    if bad:
        raise PlanError(f"{what}: {bad[0]!r} is no name")
    return tuple(value)


def _run_of(raw: Mapping[str, Any], where: str) -> Run:
    when = raw.get("when_env")
    return Run(
        str(raw["id"]),
        _strs(raw["configs"], f"{where}: run {raw['id']} configs"),
        _strs(raw["scenarios"], f"{where}: run {raw['id']} scenarios"),
        int(raw["k"]),
        int(raw["seconds"]),
        (when["name"], str(when["equals"]), str(when["default"])) if when else None,
    )


def _lane_of(
    raw: Mapping[str, Any], number: int | str, seconds: Mapping[str, Any], where: str
) -> Lane:
    lid = str(raw["id"])
    if not _NAME.match(lid):
        raise PlanError(f"{where}: {lid!r} is no lane id")
    default_s, ppam_k = int(seconds["_default"]), int(seconds["_k"])
    ppam = _strs(raw["ppam"], f"{where}: lane {lid} ppam") if "ppam" in raw else ()
    runs = [
        Run(f"{_prefix(number)}{c}", (c,), (PPAM,), ppam_k, int(seconds.get(c, default_s)))
        for c in ppam
    ]
    runs += [_run_of(r, where) for r in raw.get("run", [])]
    return Lane(
        lid,
        int(raw["stage"]),
        str(raw["title"]),
        tuple(runs),
        tuple(str(t) for t in raw.get("pending", [])),
    )


def parse(raw: Mapping[str, Any], source: Path | None = None) -> Plan:
    """The plan a parsed TOML table describes; PlanError names what is missing or malformed."""
    where = str(source or "plan")
    try:
        number = raw["round"]
        is_round = isinstance(number, int) and not isinstance(number, bool) and number >= 1
        if not is_round and not (isinstance(number, str) and PLAN_NAME.match(number)):
            raise PlanError(
                f"{where}: round must be a positive integer, or a name (lower case, a letter first)"
            )
        if isinstance(number, str) and (
            number in RESERVED_NAMES or re.fullmatch(r"b[0-9]+", number)
        ):
            # `ppam-<name>-` must not be a round's prefix (`ppam-b<N>-`) or phase A's
            raise PlanError(f"{where}: {number!r} is another arm's name: take another")
        table = raw.get("ppam_seconds", {})
        if not isinstance(table, dict):
            raise PlanError(f"{where}: ppam_seconds must be a table")
        phase = raw.get("phase", "B")
        if not isinstance(phase, str) or not _PHASE.match(phase):
            raise PlanError(f"{where}: phase must be a short word such as B or C")
        measured = raw.get("measured_trees", {})
        if not isinstance(measured, dict) or not all(
            isinstance(t, str) and _TREE.fullmatch(t) for t in measured.values()
        ):
            raise PlanError(f"{where}: measured_trees must be a table of config = full tree object")
        ppam_k = int(raw.get("ppam_k", 8))
        seconds = {**table, "_default": raw.get("default_ppam_seconds", 5500), "_k": ppam_k}
        default_title = f"b{number} (round {number}'s server)" if is_round else f"{number}"
        return Plan(
            number=number,
            arm_title=str(raw.get("arm_title") or default_title),
            server_tree=str(raw.get("server_tree", "")),
            start_together=tuple(str(x) for x in raw.get("start_together", [])),
            lanes=tuple(_lane_of(lane, number, seconds, where) for lane in raw["lane"]),
            ppam_k=ppam_k,
            phase=phase,
            measured_trees=dict(measured),
            source=source,
        )
    except PlanError:
        raise
    except KeyError as e:
        raise PlanError(f"{where}: missing {e}") from e
    except (TypeError, ValueError, AttributeError) as e:
        raise PlanError(f"{where}: {e}") from e


def load(number: int | str, directory: Path | None = None) -> Plan:
    if isinstance(number, str) and not PLAN_NAME.match(number):
        raise PlanError(f"{number!r} is neither a round's number nor a plan's name")
    path = round_path(number, directory)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        have = ", ".join(map(str, available_plans(directory))) or "none"
        raise PlanError(f"no plan for round {number}: {path} (rounds with a plan: {have})") from e
    except tomllib.TOMLDecodeError as e:
        raise PlanError(f"{path}: {e}") from e
    plan = parse(raw, path)
    if plan.number != number:
        raise PlanError(f"{path} says round {plan.number}")
    return plan


def server_trees(directory: Path | None = None) -> dict[int, str]:
    """Round number -> the `onedata_mcp/` tree its plan names (rounds whose plan names none are
    left out): what tells one round's in-process records from another's."""
    out = {}
    for n in available_rounds(directory):
        tree = load(n, directory).server_tree
        if tree:
            out[n] = tree
    return out


def problems(plan: Plan) -> list[str]:
    """What is wrong with the plan itself. The invariants the queue relies on: every run id once;
    PPAM's runs one config each, a config in one PPAM run; no two runs of one config or run id can
    overlap (they share a lane, which runs one at a time, or they are in different stages); and a
    targeted run holds no PPAM scenario that a config of it has in the round's own PPAM run, at K
    or more (those trials are already the evidence: only a run's panel scenarios are new)."""
    out: list[str] = []
    runs = [(lane, r) for lane in plan.lanes for r in lane.runs]
    ids = [r.rid for _, r in runs]
    out += [f"run id {i} is used twice" for i in sorted({i for i in ids if ids.count(i) > 1})]
    lane_ids = [lane.id for lane in plan.lanes]
    out += [
        f"lane {i} is listed twice" for i in sorted({i for i in lane_ids if lane_ids.count(i) > 1})
    ]
    out += [f"start_together names no lane: {i}" for i in plan.start_together if i not in lane_ids]
    ppam_of: dict[str, str] = {}
    for _lane, r in runs:
        if r.is_ppam:
            if len(r.configs) != 1 or r.rid != f"{plan.prefix}{r.configs[0]}":
                out.append(f"{r.rid}: a PPAM run is {plan.prefix}<config>, one config")
            elif r.configs[0] in ppam_of:
                out.append(f"{r.configs[0]} has two PPAM runs ({ppam_of[r.configs[0]]}, {r.rid})")
            else:
                ppam_of[r.configs[0]] = r.rid
    out += [
        f"measured_trees names no config of a PPAM run: {c}"
        for c in sorted(plan.measured_trees)
        if c not in ppam_of
    ]
    stage1: dict[str, str] = {}  # config -> its stage 1 lane
    for lane in plan.lanes:
        if lane.stage != 1:
            continue
        for r in lane.runs:
            for c in r.configs:
                if stage1.setdefault(c, lane.id) != lane.id:
                    out.append(f"config {c} is in stage 1 lanes {stage1[c]} and {lane.id}")
    for i, (la, a) in enumerate(runs):
        for lb, b in runs[i + 1 :]:
            if set(a.configs) & set(b.configs) and la.id != lb.id and la.stage == lb.stage:
                out.append(f"{a.rid} (lane {la.id}) and {b.rid} (lane {lb.id}) can overlap")
    for _lane, r in runs:
        if r.is_ppam or r.k > plan.ppam_k:
            continue
        repeated = [s for s in r.scenarios if s.startswith(PPAM_PREFIX)]
        covered = [c for c in r.configs if c in ppam_of]
        if repeated and covered:
            out.append(
                f"{r.rid} repeats {', '.join(repeated)} of {', '.join(ppam_of[c] for c in covered)}"
                f" (K={r.k} <= {plan.ppam_k}): leave those scenarios out of the run"
            )
    return out


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(__doc__, file=sys.stderr)
        return 2
    cmd, rest = args[0], args[1:]
    try:
        if cmd == "rounds":
            print(" ".join(map(str, available_rounds())))
            return 0
        if cmd == "plans":
            print(" ".join(map(str, available_plans())))
            return 0
        if cmd == "check":
            keys = [plan_key(x) for x in rest] or available_plans()
            bad = 0
            for n in keys:
                for p in problems(load(n)):
                    print(f"round {n}: {p}")
                    bad += 1
            return 1 if bad else 0
        plan = load(plan_key(rest[0]))
        if cmd == "tree":
            print(plan.server_tree)
        elif cmd == "phase":
            print(plan.phase)
        elif cmd == "lanes":
            for lane in plan.lanes:
                print(f"{lane.id}|{lane.stage}|{lane.title}")
        elif cmd == "together":
            print(" ".join(plan.start_together))
        elif cmd == "records":
            for r in plan.lane(rest[1]).runs:
                if r.included(os.environ):
                    print(r.line())
        elif cmd == "pending":
            for text in plan.lane(rest[1]).pending:
                print(text)
        else:
            print(f"unknown command: {cmd}", file=sys.stderr)
            return 2
    except (PlanError, KeyError, IndexError, ValueError) as e:
        print(f"phaseb_plan: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
