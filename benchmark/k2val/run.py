"""CLI of the validation panel.

    python -m benchmark.k2val.run --config benchmark/k2val/k2val.toml \\
        --models glm,qwen36,qwencoder,deepseek,gemma,haiku-low,sonnet-medium \\
        --scenarios V1..V7 --k 3

    python -m benchmark.k2val.run --config ... --run-id <id> --resume    (continue that run)
    python -m benchmark.k2val.run --config ... --federation-gate --max-load5 18
                                              (design/10, "A degraded federation")
    python -m benchmark.k2val.run scan   --config ... --models gpt-luna-low,gemini-flash-low
    python -m benchmark.k2val.run change --run-id ... --target ... --trigger-trial ... \\
        --reason ... --before-file ... --after-file ...
    python -m benchmark.k2val.run rejudge --run-dir artefacts/k2val/<run id> [--config ...]

`make k2val` runs the first form. Everything runs against the LOCAL Compose federation only.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path

from benchmark.k2val.artefact import (
    K2TrialArtefact,
    TrialKey,
    is_valid_outcome,
    read_trials,
    valid_trial_keys,
)
from benchmark.k2val.config import (
    ConfigError,
    K2valConfig,
    ModelConf,
    load_config,
    read_federation_secrets,
    read_model_key,
)
from benchmark.k2val.offer import (
    SCENARIO,
    mode_of,
    offer_value,
    refuse_other_offer,
    refuse_scenarios,
    run_record,
    with_offer,
    with_own_sets,
)
from benchmark.k2val.protection import add_option, refuse_other_level, with_protection
from benchmark.k2val.scenarios import SCENARIOS, parse_scenarios
from benchmark.k2val.secrets import SecretFileError, redact, say
from benchmark.k2val.tasks.registry import ExtraTasksError, private_root, split_problem

DEFAULT_CONFIG = "benchmark/k2val/k2val.toml"
ALL_SCENARIOS = "V1..V7"
HARNESS_ROOT = Path(__file__).resolve().parents[2]


def _run_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m benchmark.k2val.run",
        description="Validation panel for the tools PPAM never swept (design/08). "
        "Subcommands: `scan` (pre-flight scan for the CLI legs), `change` (record a change).",
    )
    p.add_argument("--config", default=DEFAULT_CONFIG, help="k2val.toml (default: %(default)s)")
    p.add_argument("--models", default="", help="comma-separated config names; empty = all")
    p.add_argument("--scenarios", default=ALL_SCENARIOS, help="e.g. V1..V7 or V2,V5")
    p.add_argument("--k", type=int, default=3, help="trials per (config, scenario)")
    p.add_argument(
        "--offer",
        type=offer_value,
        default=SCENARIO,
        metavar="scenario|all|NAMES",
        help="the tools each scenario offers (design/52): `scenario`, its own set (the default), "
        "`all`, what the server under test lists by default, or names of tools and of sets as "
        "ONEDATA_MCP_TOOLS takes them (design/72). A run has one mode",
    )
    add_option(p)
    p.add_argument(
        "--hint",
        action="store_true",
        help="each brief ends with its task's hint: the calls to make, not their values "
        "(design/53). For tasks that carry one; a run is with hints or without",
    )
    p.add_argument(
        "--run-id",
        default="",
        help="default: a UTC timestamp. A run id that already has artefacts is refused, unless "
        "--resume is given",
    )
    p.add_argument(
        "--resume",
        action="store_true",
        help="continue the run named by --run-id: a trial that already has a valid record "
        "(anything but RESET_FAIL, HARNESS_ERROR, ORACLE_ERROR, ADAPTER_ERROR) is skipped; the "
        "others run again, their records appended",
    )
    p.add_argument("--artefact-root", default="", help="override [run] artefact_root")
    p.add_argument("--no-report", action="store_true", help="do not write research/k2val-<id>.md")
    p.add_argument(
        "--no-judge",
        action="store_true",
        help="run without the judge: every judged trial is then NEEDS_REVIEW (judge_error)",
    )
    p.add_argument(
        "--server-checkout",
        default="",
        help="the MCP server under test: this checkout's, run by its own venv's Python, for "
        "every leg (overrides [server] checkout; design/21). Default: the harness's own code",
    )
    p.add_argument(
        "--server-python",
        default="",
        help="the Python of --server-checkout (default: <checkout>/.venv/bin/python)",
    )
    p.add_argument(
        "--server-allow-dirty",
        action="store_true",
        help="serve --server-checkout although it has changes against its commit (recorded "
        "as dirty; refused otherwise unless it is the harness's own checkout)",
    )
    p.add_argument(
        "--harness-base",
        default="",
        help="the commit the run's in-process server is pinned to (phase B's round, "
        "phaseb_round1_queue.sh): a harness at another commit runs only if that commit is a "
        "harness-only change from it (it descends from it, and onedata_mcp/ and the "
        "dependencies are unchanged), recorded in run.json as the pass's `harness_change`",
    )
    p.add_argument(
        "--federation-gate",
        action="store_true",
        help="the validation federation only (docker; also K2VAL_FEDERATION_GATE=1): wait before "
        "each trial's fixture and agent while a provider's container is down or its qos_traverse "
        "counter is pinned, and record a trial during which a provider restarted as an "
        "infrastructure outcome (design/10)",
    )
    p.add_argument(
        "--max-load5",
        default=None,
        help="wait before each trial's fixture and agent while the host's 5-minute load is above "
        "this (also K2VAL_MAX_LOAD5; default: no limit)",
    )
    return p


def gate_options(args: argparse.Namespace, env: Mapping[str, str]) -> tuple[bool, float | None]:
    """(the federation gate is on, the load limit or None), from the flags and the environment
    (which the queues pass). A value that says neither on nor off is refused, never read as off:
    a run would go on ungated, and nothing would say so."""
    switch = env.get("K2VAL_FEDERATION_GATE", "")
    if switch not in ("", "0", "1"):
        raise ConfigError(f"K2VAL_FEDERATION_GATE must be 1, 0 or unset, not {switch!r}")
    name, raw = "--max-load5", args.max_load5
    if raw is None:
        name, raw = "K2VAL_MAX_LOAD5", env.get("K2VAL_MAX_LOAD5") or None
    load: float | None = None
    if raw is not None:
        try:
            load = float(raw)
        except ValueError:
            load = math.nan
        if not load > 0:  # also refuses NaN
            raise ConfigError(f"{name} must be a load above 0, not {raw!r}")
    return args.federation_gate or switch == "1", load


def judge_conf(cfg: K2valConfig | None):
    from benchmark.k2val.judge import JudgeConf

    if cfg is None:
        return JudgeConf()
    j = cfg.judge
    return JudgeConf(j.model, j.effort, j.binary, j.timeout_s, j.concurrency)


def _select(cfg: K2valConfig, wanted: str) -> list[ModelConf]:
    if not wanted.strip():
        return list(cfg.models.values())
    names = [n.strip() for n in wanted.split(",") if n.strip()]
    unknown = [n for n in names if n not in cfg.models]
    if unknown:
        raise ConfigError(f"unknown model(s) {unknown}; configured: {sorted(cfg.models)}")
    return [cfg.models[n] for n in names]


SNAPSHOT_FILE = "tools_snapshot.json"


def _snapshot_source(server, harness: dict | None) -> dict:
    """Which server a snapshot describes, beside its hash (which covers the tool rows only): the
    server under test, by its commit, or the harness's own in-process server, by the harness's."""
    if server is not None:
        return {"kind": "server_under_test", **server.to_json()}
    harness = harness or {}
    return {"kind": "in_process", "commit": harness.get("commit"), "dirty": harness.get("dirty")}


def _source_text(source: dict) -> str:
    commit = (source.get("commit") or "")[:12] or "commit not recorded"
    if source.get("kind") == "server_under_test":
        return f"the server under test ({commit})"
    return f"the harness's in-process server ({commit})"


def _snapshot_kind(snapshot: dict) -> str:
    """A snapshot written before the source was recorded came from the in-process server: the
    only one there was, whatever server under test the run had."""
    return (snapshot.get("source") or {}).get("kind") or "in_process"


def _earlier_snapshots(run_dir: Path) -> list[dict | None]:
    """The snapshots this run has on file, the first one first; None for one that cannot be read."""
    files = [run_dir / SNAPSHOT_FILE, *sorted(run_dir.glob("tools_snapshot.*.json"))]
    out: list[dict | None] = []
    for file in files:
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        out.append(data if isinstance(data, dict) else None)
    return out


def _beside(run_dir: Path, label: str) -> Path:
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    path = run_dir / f"tools_snapshot.{label}-{stamp}.json"
    n = 1
    while path.exists():  # the stamp has a resolution of one second
        n += 1
        path = run_dir / f"tools_snapshot.{label}-{stamp}-{n}.json"
    return path


async def _tools_snapshot(
    app,
    cfg: K2valConfig,
    run_dir: Path,
    *,
    resumed: bool = False,
    server=None,
    harness: dict | None = None,
) -> None:
    """The tool definitions the models see, written once per run: a later change to a
    description shows as a difference between two runs' snapshots.

    They are the server under test's (`server`, a `ServerUnderTest`): the shim's offline listing
    of the checkout, run by the checkout's own Python (`server_under_test.offline_rows`: the way
    the recorded surfaces were computed, and so what every trial's listing is checked against).
    It starts no server, makes no token and needs no federation. Without one they are the
    in-process app's. The snapshot says which (`source`: the server's commit, or the harness's).
    A checkout that cannot list the panel's tools is recorded as such, with the reason, and the
    run goes on: its trials say the same themselves, and the snapshot never falls back to the
    harness's tools.

    A resumed run keeps the snapshots it has. A pass whose tool hash differs from every earlier
    snapshot of its own kind of source gets a file of its own, with a warning. Earlier snapshots
    all of the other kind (a run's first pass was written from the harness's server, this one
    serves a checkout) are not a difference: the note says where they came from, and this
    pass's snapshot goes beside them."""
    import hashlib

    offered = sorted(set(cfg.tools_k1).union(cfg.tools_k2, *cfg.own_sets))
    source = _snapshot_source(server, harness)
    snapshot: dict = {"source": source}
    rows: dict[str, dict] | None
    if cfg.default_list is not None:  # the list the pass took from the server (offer.py)
        rows = {
            row["name"]: {"description": row["description"], "parameters": row["inputSchema"]}
            for row in cfg.default_list.rows
        }
    elif server is None:
        tools = {t.name: t for t in await app.list_tools()}
        rows = {
            n: {"description": tools[n].description, "parameters": tools[n].parameters}
            for n in offered
            if n in tools
        }
    else:
        from benchmark.k2val import server_under_test as sut

        try:
            listed, _ = await asyncio.to_thread(
                sut.offline_rows,
                server.conf.checkout_path,
                server.conf.python_path,
                offered,
                preview=sut.needs_preview(offered),
                protection=cfg.delete_protection,
            )
            rows = {
                row["name"]: {"description": row["description"], "parameters": row["inputSchema"]}
                for row in listed
            }
        except Exception as e:  # noqa: BLE001 - recorded: the trials meet the same server
            rows = None
            snapshot["error"] = redact(f"{type(e).__name__}: {e}")[:400]
            say(
                f"[k2val] WARNING: no tool snapshot could be taken from "
                f"{_source_text(source)}: {snapshot['error']}"
            )
    snapshot["tools"] = rows or {}
    snapshot["sha256"] = None
    if rows is not None:
        snapshot["sha256"] = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()

    path = run_dir / SNAPSHOT_FILE
    if resumed and path.exists():
        earlier = _earlier_snapshots(run_dir)
        # an earlier snapshot that cannot be read may be of any kind: it counts as one of this
        alike = [d for d in earlier if d is None or _snapshot_kind(d) == source["kind"]]
        if any(d is not None and d.get("sha256") == snapshot["sha256"] for d in alike):
            return  # this pass's tools are on record already
        if alike:
            path = _beside(run_dir, "resumed")
            say(
                f"[k2val] WARNING: the tool definitions differ from this run's first snapshot "
                f"-> {path}"
            )
        else:
            first = next(d for d in earlier if d is not None)
            path = _beside(run_dir, "corrected" if server is not None else "resumed")
            say(
                f"[k2val] NOTE: this run's earlier tool snapshot came from "
                f"{_source_text(first.get('source') or {})}, not from the server this pass "
                f"serves ({_source_text(source)}); this pass's snapshot -> {path}"
            )
    path.write_text(json.dumps(snapshot, indent=2, sort_keys=True), encoding="utf-8")


def harness_record(root: Path = HARNESS_ROOT) -> dict | None:
    """The harness's own checkout, whose code built the fixtures and scored the trials: its
    commit and whether tracked files differ from it. None when git cannot tell."""
    try:
        commit = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        ).stdout.strip()
        changes = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return {"commit": commit, "dirty": bool(changes)}


def in_process_server_record(harness: dict | None, root: Path = HARNESS_ROOT) -> dict | None:
    """The server of a run that names no `--server-checkout`: the harness's own `onedata_mcp/`,
    in process, so its commit is the harness's. Recorded because `server_under_test` is null for
    such a run and says nothing about which server it measured: the commit, the tree object of
    `onedata_mcp/` at it (equal trees are the same server whatever else changed), and whether
    that code differs from the commit (tracked changes, or untracked files under `onedata_mcp/`).
    None when git cannot tell."""
    if not harness:
        return None
    try:
        tree = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD:onedata_mcp"],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        ).stdout.strip()
        untracked = subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "status",
                "--porcelain",
                "--untracked-files=all",
                "--",
                "onedata_mcp",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return {
        "kind": "in_process",
        "commit": harness["commit"],
        "onedata_mcp_tree": tree,
        "dirty": bool(harness["dirty"] or untracked),
    }


# What the in-process server is made of besides the harness: its code and what its dependencies
# resolve to. A harness at another commit than its round's runs the same server only when none
# of these differs (`harness_change`).
SERVER_PATHS = ("onedata_mcp", "pyproject.toml", "uv.lock", ".python-version")


def harness_change(base: str, commit: str, root: Path = HARNESS_ROOT) -> dict | None:
    """How the harness at `commit` differs from `base` for the in-process server, or None when
    git cannot tell (an unknown commit): `harness_only` when `commit` is `base` or descends from
    it and no server path (SERVER_PATHS) differs between them. A harness fix between a run and
    its resume is such a change; a change to the server or its dependencies, or a commit off
    another line, is not."""

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )

    if not base or not commit:
        return None
    try:
        resolved = [git("rev-parse", "--verify", "-q", f"{c}^{{commit}}") for c in (base, commit)]
        if any(r.returncode != 0 for r in resolved):
            return None
        base_full, commit_full = (r.stdout.strip() for r in resolved)
        ancestry = git("merge-base", "--is-ancestor", base_full, commit_full)
        diff = git("diff", "--name-only", base_full, commit_full, "--", *SERVER_PATHS)
    except (OSError, subprocess.SubprocessError):
        return None
    if ancestry.returncode not in (0, 1) or diff.returncode != 0:
        return None
    changed = sorted(line for line in diff.stdout.splitlines() if line)
    descends = ancestry.returncode == 0
    return {
        "from": base_full,
        "to": commit_full,
        "descends": descends,
        "server_paths_changed": changed,
        "harness_only": descends and not changed,
    }


def harness_base_problem(
    base: str, harness: dict | None, root: Path = HARNESS_ROOT
) -> tuple[dict | None, str | None]:
    """(the pass's `harness_change` from the round's commit `base`, why the run may not start or
    None). The harness must be clean and at `base` or at a harness-only change from it."""
    if harness is None:
        return None, "--harness-base: git cannot tell the harness's commit"
    if harness.get("dirty"):
        return None, "--harness-base: the harness checkout has changes against its commit"
    change = harness_change(base, harness["commit"], root)
    if change is None:
        return None, f"--harness-base: {base!r} or the harness commit is no commit of this checkout"
    if not change["descends"]:
        return change, (
            f"--harness-base: the harness at {harness['commit'][:12]} does not descend from the "
            f"round's commit {change['from'][:12]}"
        )
    if change["server_paths_changed"]:
        return change, (
            f"--harness-base: the harness at {harness['commit'][:12]} changes the server against "
            f"the round's commit {change['from'][:12]}: {', '.join(change['server_paths_changed'])}"
        )
    return change, None


PASS_KEYS = (
    "started_at",
    "harness",
    "server_under_test",
    "in_process_server",
    "harness_change",
)
# recorded since run.json is written when a pass starts: an older pass has neither, and one that
# never finished has `finished_at` null
CALL_NOTHING = ("nothing", "done")  # the scripted agents that may never pass (design/53)
LATER_PASS_KEYS = (
    "finished_at",
    "gate",
    "small_model_gates",
    "offer",
    "hint",
    "delete_protection",
)


def _pass_entry(meta: dict) -> dict:
    later = {k: meta[k] for k in LATER_PASS_KEYS if k in meta}
    return {**{k: meta.get(k) for k in PASS_KEYS}, **later}


def _merge_meta(prev: dict, new: dict) -> dict:
    """A resumed run's `run.json`: the plan of the first run and of this one together (a narrower
    resume must not shrink what the report counts as planned), the first start, each resume.
    `passes` keeps each start's harness and server under test (the top-level ones are the last
    pass's): a resume may come from a newer harness. A first pass written before `harness` was
    recorded has it None; a pass that never finished keeps `finished_at` null."""
    out = dict(new)
    for key in ("models", "scenarios"):
        out[key] = list(dict.fromkeys([*(prev.get(key) or []), *(new.get(key) or [])]))
    ks = [k for k in (prev.get("k"), new.get("k")) if isinstance(k, int)]
    out["k"] = max(ks) if ks else new.get("k")
    if "small_model_gates" in new:  # one setting for each config: another is refused
        out["small_model_gates"] = {
            **(prev.get("small_model_gates") or {}),
            **new["small_model_gates"],
        }
    if "split_text_and_calls" in new:  # as the gates
        out["split_text_and_calls"] = {
            **(prev.get("split_text_and_calls") or {}),
            **new["split_text_and_calls"],
        }
    out["started_at"] = prev.get("started_at", new.get("started_at"))
    out["resumed_at"] = [*(prev.get("resumed_at") or []), new.get("started_at")]
    earlier = prev.get("passes") or [_pass_entry(prev)]
    out["passes"] = [*earlier, _pass_entry(new)]
    return out


def _read_meta(run_dir: Path) -> dict:
    try:
        meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return meta if isinstance(meta, dict) else {}


def _write_meta(run_dir: Path, meta: dict) -> None:
    """Replace `run.json` in one step: a run killed while writing it must not leave half a file,
    which a resume would read as no record of the earlier passes."""
    part = run_dir / "run.json.part"
    part.write_text(redact(json.dumps(meta, indent=2)), encoding="utf-8")
    os.replace(part, run_dir / "run.json")


def refuse_run_id(args: argparse.Namespace, run_dir: Path) -> str | None:
    """Why this invocation may not use this run directory, or None. Runs before anything is
    created or read: a run id that already holds artefacts is never silently written to again
    (every trial would run again and append to the files); `--resume` continues it."""
    holds = run_dir.is_dir() and any(run_dir.iterdir())
    if args.resume:
        if not args.run_id:
            return "--resume needs --run-id: the run to continue"
        if not holds:
            return f"--resume: {run_dir} holds no run to continue"
        return None
    if holds:
        return (
            f"run id {run_dir.name!r} already has artefacts in {run_dir}: pass --resume to "
            "continue it (trials with a valid record are skipped), or a new --run-id"
        )
    return None


Gates = tuple[str, ...] | None


def gates_of_pass(models: list[ModelConf], server) -> dict[str, Gates]:
    """Config -> the small-model gates its trials' server will have on (design/49); None for a
    checkout from before the gates, where a config that names one is refused."""
    from benchmark.k2val.server_under_test import gates_on

    on = {m.name: gates_on(m, server) for m in models}
    if asking := [m.name for m in models if m.gates and on[m.name] is None]:
        raise ConfigError(
            f"the server under test has no small-model gates (design/49), and {asking} name some "
            "in [models.*] gates"
        )
    return on


def refuse_other_split(run_dir: Path, models: list[ModelConf]) -> str | None:
    """Why a resume may not go on, or None: a config whose valid records sent text and tool calls
    of one message the other way (`split_text_and_calls`; a record without it: as one message)."""
    now = {m.name: m.split_text_and_calls for m in models}
    for row in read_trials(run_dir, all_records=True):
        name = row.get("llm_name")
        if name not in now or not is_valid_outcome(row.get("outcome")):
            continue
        if (ran := bool(row.get("split_text_and_calls"))) != now[name]:
            return (
                f"--resume: {name}'s records in {run_dir.name} ran with split_text_and_calls "
                f"{'on' if ran else 'off'}, and this pass would run with it "
                f"{'on' if now[name] else 'off'}: start a new --run-id, or set [models.{name}] "
                "split_text_and_calls as it was"
            )
    return None


def _gates_text(gates: Gates) -> str:
    if gates is None:
        return "on a server without small-model gates"
    return f"with the small-model gates {', '.join(gates)}" if gates else "with no small-model gate"


def refuse_other_gates(run_dir: Path, gates: Mapping[str, Gates]) -> str | None:
    """Why a resume may not go on, or None: a config whose valid records ran under other
    small-model gates than this pass would serve. One run has one setting for each config, or its
    trials would not be repetitions of one another."""
    for row in read_trials(run_dir, all_records=True):
        name = row.get("llm_name")
        if name not in gates or not is_valid_outcome(row.get("outcome")):
            continue
        ran = row.get("small_model_gates")
        ran = None if ran is None else tuple(ran)
        if ran != gates[name]:
            built_alike = ran is not None and gates[name] is not None
            return (
                f"--resume: {name}'s records in {run_dir.name} ran {_gates_text(ran)}, and this "
                f"pass would run {_gates_text(gates[name])}: start a new --run-id"
                + (f", or set [models.{name}] gates as they were" if built_alike else "")
            )
    return None


def with_hints(cfg: K2valConfig, scenarios: list, on: bool) -> K2valConfig:
    from dataclasses import replace

    if on and (bare := [s.id for s in scenarios if s.task is None or not s.task.hint]):
        raise ConfigError(f"--hint: {bare} carry no hint")
    return replace(cfg, hint=on)


def refuse_other_hints(run_dir: Path, meta: Mapping, cfg: K2valConfig) -> str | None:
    """Why a resume may not go on, or None: the run's briefs had hints and this pass's would not,
    or the other way round. A record that does not say is from before the hints."""
    rows = read_trials(run_dir, all_records=True)
    ran = {bool(r.get("hint")) for r in rows if is_valid_outcome(r.get("outcome"))}
    if meta:
        ran.add(bool(meta.get("hint")))
    if ran <= {cfg.hint}:
        return None
    had = "with" if not cfg.hint else "without"
    return f"--resume: {run_dir.name} ran {had} hints (--hint): start a new --run-id"


def resume_plan(
    run_dir: Path, models: list[ModelConf], scenarios: list, k: int
) -> tuple[set[TrialKey], int]:
    """(the planned trials that already have a valid record, how many planned trials there are)."""
    planned = {(m.name, s.id, ix) for m in models for s in scenarios for ix in range(k)}
    return planned & valid_trial_keys(run_dir), len(planned)


def with_server_args(cfg: K2valConfig, args: argparse.Namespace) -> K2valConfig:
    """The config with `--server-checkout` (and its Python and dirty flag) applied, unchecked."""
    from dataclasses import replace

    from benchmark.k2val.config import ServerConf

    if args.server_checkout:
        conf = ServerConf(args.server_checkout, args.server_python, args.server_allow_dirty)
        return replace(cfg, server=conf)
    if args.server_python or args.server_allow_dirty:
        raise ConfigError("--server-python and --server-allow-dirty need --server-checkout")
    return cfg


def resolve_server(cfg: K2valConfig, args: argparse.Namespace):
    """(the config with `--server-checkout` applied, the resolved server under test or None).
    A checkout without a server, a Python or recorded surfaces raises ConfigError."""
    from benchmark.k2val.server_under_test import ServerUnderTest

    cfg = with_server_args(cfg, args)
    if cfg.server is None:
        return cfg, None
    if cfg.path is None:
        raise ConfigError("a server under test needs the config read from a file")
    return cfg, ServerUnderTest.resolve(cfg.server, level=cfg.delete_protection)


def run_main(argv: list[str]) -> int:
    args = _run_parser().parse_args(argv)
    try:
        cfg = load_config(args.config)  # the host guard runs here
        # the server under test before the CLI legs are gated: a leg's scan is per server
        cfg = with_server_args(cfg, args)
        scenarios = [SCENARIOS[s] for s in parse_scenarios(args.scenarios)]
        selected = _select(cfg, args.models)
        federation_gate, max_load5 = gate_options(args, os.environ)
        # both ask the server, for its level and its list: before a leg is cleared
        cfg = with_offer(with_protection(cfg, args.delete_protection), args.offer)
        if (refusal := refuse_scenarios(cfg, scenarios)) is not None:
            raise ConfigError(refusal)
        cfg = with_own_sets(with_hints(cfg, scenarios, args.hint), scenarios)
        if problem := split_problem(s.id for s in scenarios):
            raise ConfigError(problem)
        private = any(s.task is not None and s.task.private for s in scenarios)
        if private:  # their records, answers and verdicts go under a root of their own
            root = private_root(args.artefact_root, cfg.artefact_root)
        else:
            root = Path(args.artefact_root) if args.artefact_root else cfg.artefact_root
    except (ConfigError, ExtraTasksError, ValueError, OSError) as e:
        say(f"[k2val] {e}", file=sys.stderr)
        return 2
    if federation_gate:
        from benchmark.k2val.gate import validation_federation_problem

        if problem := validation_federation_problem(cfg.federation):
            say(
                "[k2val] --federation-gate reads the validation federation's containers, and the "
                f"config's federation is not that one: {problem}",
                file=sys.stderr,
            )
            return 2

    from benchmark.k2val import claude_sdk, cli_agents

    models: list[ModelConf] = []
    skipped: list[str] = []
    run_id = args.run_id or time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    run_dir = root / run_id
    if (refusal := refuse_run_id(args, run_dir)) is not None:
        say(f"[k2val] {refusal}", file=sys.stderr)
        return 2
    if args.resume and (refusal := refuse_other_hints(run_dir, _read_meta(run_dir), cfg)):
        say(f"[k2val] {refusal}", file=sys.stderr)
        return 2
    if args.resume and (refusal := refuse_other_offer(run_dir, _read_meta(run_dir), cfg)):
        say(f"[k2val] {refusal}", file=sys.stderr)
        return 2
    if args.resume and (refusal := refuse_other_level(run_dir, _read_meta(run_dir), cfg)):
        say(f"[k2val] {refusal}", file=sys.stderr)
        return 2
    harness = harness_record()
    change: dict | None = None
    if args.harness_base:
        if args.server_checkout or cfg.server is not None:
            say(
                "[k2val] --harness-base pins the in-process server: no server checkout",
                file=sys.stderr,
            )
            return 2
        change, problem = harness_base_problem(args.harness_base, harness)
        if problem is not None:
            say(f"[k2val] {problem}", file=sys.stderr)
            return 2
    for conf in selected:
        if conf.is_cli:
            ok, why = cli_agents.leg_enabled(cfg, conf, root, args.k)
            if not ok:
                skipped.append(f"{conf.name}: {why}")
                continue
        models.append(conf)
    for line in skipped:
        say(f"[k2val] SKIPPED {line}")
    if not models:
        say("[k2val] no model to run.", file=sys.stderr)
        return 2

    try:
        from benchmark.k2val.app import build_app, configure_environment
        from benchmark.k2val.clock import REAL_CLOCK
        from benchmark.k2val.federation import FedApi
        from benchmark.k2val.gate import run_gate
        from benchmark.k2val.legs import make_api_adapter_factory
        from benchmark.k2val.report import build_report, write_report
        from benchmark.k2val.runner import RunDeps, run_sweep
        from benchmark.k2val.spend import SpendTracker
        from benchmark.k2val.surfaces import recorded_at

        configure_environment(cfg)
        secrets = read_federation_secrets(cfg.federation)
        cfg, server = resolve_server(cfg, args)  # refused now, not trial after trial
        gates = gates_of_pass(models, server)
        if args.resume and (refusal := refuse_other_gates(run_dir, gates)) is not None:
            raise ConfigError(refusal)
        if args.resume and (refusal := refuse_other_split(run_dir, models)) is not None:
            raise ConfigError(refusal)
        for conf in models:  # fail now, not after a fixture is built
            if conf.key_file:
                read_model_key(conf)
            if conf.is_claude_sdk:
                claude_sdk.resolve_cli(conf)
    except (ConfigError, SecretFileError, FileNotFoundError) as e:
        say(f"[k2val] {e}", file=sys.stderr)
        return 2

    run_dir.mkdir(parents=True, exist_ok=True)
    spend = None
    if any(m.is_anthropic for m in models):
        spend = SpendTracker(cfg.spend.cap_usd, cfg.spend.reserve_usd, run_dir)
    app = build_app()
    api_factory = make_api_adapter_factory(cfg, spend)

    def adapter_factory(conf, on_cost):
        if conf.is_fake:  # no model
            from benchmark.k2val.tasks.scripted import ScriptedAdapter

            return ScriptedAdapter(conf)
        if conf.is_cli:
            return cli_agents.make_cli_adapter(cfg, conf, run_dir, secrets)
        if conf.is_claude_sdk:  # the subscription: no key to read, nothing to cost
            return claude_sdk.make_claude_sdk_adapter(cfg, conf, run_dir)
        return api_factory(conf, on_cost)

    from benchmark.k2val.judge import make_judge

    fed = FedApi.from_conf(cfg.federation, secrets)
    gate = run_gate(
        fed, REAL_CLOCK, cfg.limits, federation_gate=federation_gate, max_load5=max_load5
    )
    deps = RunDeps(
        cfg=cfg,
        run_id=run_id,
        run_dir=run_dir,
        fed=fed,
        app=app,
        adapter_factory=adapter_factory,
        spend=spend,
        judge=None if args.no_judge else make_judge(judge_conf(cfg)),
        surfaces=recorded_at(cfg.delete_protection),
        server=server,
        gate=gate,
    )
    meta = {
        "judge": None if args.no_judge else vars(judge_conf(cfg)),
        "k": args.k,
        "models": [m.name for m in models],
        "scenarios": [s.id for s in scenarios],
        # which tools they offered (design/52); a run.json without it: each scenario's own set
        "offer": run_record(cfg),
        "hint": cfg.hint,
        # the servers' level of delete protection (design/69); null: a server without levels
        "delete_protection": cfg.delete_protection,
        "skipped": skipped,
        "started_at": time.time(),
        "finished_at": None,  # until the pass ends: a killed one stays so
        "gate": {"federation_gate": federation_gate, "max_load5": max_load5, "wait_s": gate.wait_s},
        # the harness's own checkout (its commit), which a resume may change
        "harness": harness,
        # the server under test (design/21); None: the harness's own code, in process
        "server_under_test": server.to_json() if server is not None else None,
        # null `server_under_test` means the harness's own `onedata_mcp/`: which one, here
        "in_process_server": in_process_server_record(harness) if server is None else None,
        # with --harness-base: this harness against the round's commit (`harness_change`)
        "harness_change": change,
        # config -> whether text and tool calls of one message were sent as two (design/10)
        "split_text_and_calls": {m.name: m.split_text_and_calls for m in models},
        # config -> its small-model gates (design/49), as each of its trials records them
        "small_model_gates": gates,
    }
    say(
        f"[k2val] run_id={run_id}  artefacts -> {run_dir}  configs={[m.name for m in models]}  "
        f"scenarios={[s.id for s in scenarios]}  K={args.k}"
        + (f"  server={server.facts.commit[:12]}" if server is not None else "")
        + (
            f"  offer={mode_of(cfg)} ({len(cfg.default_list.tools)} tools)"
            if cfg.default_list
            else ""
        )
        + ("  with hints" if cfg.hint else "")
        + (f"  delete protection={cfg.delete_protection}" if cfg.delete_protection else "")
    )
    done: set[TrialKey] = set()
    if args.resume:
        done, planned = resume_plan(run_dir, models, scenarios, args.k)
        say(
            f"[k2val] resuming {run_id}: {len(done)} of {planned} planned trial(s) already have a "
            f"valid record and are skipped; {planned - len(done)} will run"
        )

    passed_fakes: list[str] = []
    tell = say

    def on_trial(a: K2TrialArtefact) -> None:
        if a.llm_backend == "fake" and a.outcome == "PASS" and a.llm_model_id in CALL_NOTHING:
            passed_fakes.append(f"{a.scenario_id} #{a.trial_ix} ({a.llm_model_id})")
        if private:  # by its id and the outcome only
            tell(f"  [{a.llm_name} / {a.scenario_id} / trial {a.trial_ix}] {a.outcome}")
            return
        say(
            f"  [{a.llm_name} / {a.scenario_id} / trial {a.trial_ix}] {a.outcome}  "
            f"({a.wall_clock_seconds:.0f}s, rounds={a.rounds_used}, in={a.usage_in_tokens}, "
            f"out={a.usage_out_tokens}, ${a.cost_usd:.4f})"
            + (f"  {a.oracle_diagnosis[:80]}" if a.oracle_diagnosis else "")
            + (f"  err={a.error[:60]}" if a.error else "")
        )

    async def go() -> None:
        # one event loop for the snapshot and the sweep: the app is used in no other
        await _tools_snapshot(
            app, cfg, run_dir, resumed=args.resume, server=server, harness=meta["harness"]
        )
        await run_sweep(
            deps, models, scenarios, args.k, on_trial=on_trial, **({"skip": done} if done else {})
        )

    # run.json is written now and completed at the end, so that a run that is killed keeps the
    # provenance of its records. The earlier passes are read once, before the first write.
    prev = _read_meta(run_dir) if args.resume else {}

    def save_meta() -> dict:
        whole = _merge_meta(prev, meta) if args.resume else meta
        _write_meta(run_dir, whole)
        return whole

    save_meta()
    t0 = time.time()
    if private:
        from benchmark.k2val.tasks.private import quiet
        from benchmark.k2val.tasks.report import private_report

        with quiet(run_dir) as tell:  # what is printed goes to the run's directory
            asyncio.run(go())
            for note in deps.notes:
                say(f"[k2val] NOTE {note}")
    else:
        asyncio.run(go())
    meta["finished_at"] = time.time()
    meta["spend"] = spend.summary() if spend else None
    meta = save_meta()
    for note in deps.notes if not private else ():
        say(f"[k2val] NOTE {note}")
    say(f"[k2val] DONE in {time.time() - t0:.0f}s")
    if passed_fakes:
        say(
            "[k2val] AN AGENT THAT CALLS NOTHING PASSED: "
            f"{', '.join(passed_fakes)}: these checkers ask for nothing",
            file=sys.stderr,
        )
    if private and not args.no_report:
        path = run_dir / "report.md"
        path.write_text(private_report(run_dir, run_id), encoding="utf-8")
        say(f"[k2val] report -> {path}")
    elif not args.no_report and any(s.task is not None for s in scenarios):
        # tasks from a directory of their own: their briefs' values never go to research/
        path = run_dir / "report.md"
        path.write_text(build_report(run_dir, cfg, run_id=run_id, meta=meta), encoding="utf-8")
        say(f"[k2val] report -> {path}")
    elif not args.no_report:
        text = build_report(run_dir, cfg, run_id=run_id, meta=meta)
        say(f"[k2val] report -> {write_report(text, cfg.research_dir, run_id)}")
    return 1 if passed_fakes else 0


def change_main(argv: list[str]) -> int:
    from benchmark.k2val.changes import record_change

    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.run change")
    p.add_argument("--artefact-root", default="artefacts/k2val")
    p.add_argument("--run-id", required=True)
    p.add_argument("--target", required=True, help="e.g. tool:check_readiness or answer:V5")
    p.add_argument("--trigger-trial", required=True, help="trial id that triggered the change")
    p.add_argument("--reason", required=True)
    p.add_argument("--before-file", required=True)
    p.add_argument("--after-file", required=True)
    a = p.parse_args(argv)
    path = record_change(
        Path(a.artefact_root) / a.run_id,
        target=a.target,
        trigger_trial=a.trigger_trial,
        reason=a.reason,
        before=Path(a.before_file).read_text(encoding="utf-8"),
        after=Path(a.after_file).read_text(encoding="utf-8"),
    )
    say(f"[k2val] change recorded in {path}")
    return 0


def rejudge_main(argv: list[str]) -> int:
    """Read stored answers again (rejudge.py): the current deterministic readers, the judge
    (cached verdicts reused), and a new score where the artefact allows it. No trial runs."""
    from benchmark.k2val.rejudge import (
        VerdictCache,
        compare,
        iter_trials,
        judge_trials,
        write_outputs,
    )

    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.run rejudge")
    p.add_argument("--run-dir", action="append", required=True, help="a run's artefact directory")
    p.add_argument("--config", default="", help="k2val.toml, for its [judge] (default: built-in)")
    p.add_argument("--out", default="", help="output directory (default: <first run dir>/rejudge)")
    p.add_argument("--cached-only", action="store_true", help="make no judge call")
    a = p.parse_args(argv)
    try:
        cfg = load_config(a.config) if a.config else None
    except ConfigError as e:
        say(f"[k2val] {e}", file=sys.stderr)
        return 2
    conf = judge_conf(cfg)
    dirs = [Path(d) for d in a.run_dir]
    out = Path(a.out) if a.out else dirs[0] / "rejudge"
    trials = list(iter_trials(dirs))
    cache = VerdictCache(out / "verdicts.jsonl")
    say(f"[k2val] rejudge: {len(trials)} trials from {[str(d) for d in dirs]} -> {out}")

    def progress(t, v) -> None:
        from benchmark.k2val.tasks.private import is_private

        if is_private(v.scenario_id):
            say(f"  {v.scenario_id}: read" + ("  judge_error" if v.error else ""))
            return
        say(f"  {t.key}: {v.value!r}" + (f"  judge_error={v.error}" if v.error else ""))

    from benchmark.k2val import judge as judge_module

    judge = None if a.cached_only else judge_module.make_judge(conf)
    verdicts = asyncio.run(judge_trials(trials, judge, conf, cache, on_verdict=progress))
    rows = compare(trials, verdicts)
    jsonl, md = write_outputs(rows, out)
    on_label = sum(1 for r in rows if r.get("decided_on_label"))
    on_names = sum(1 for r in rows if r.get("decided_on_names"))
    disagree = sum(1 for r in rows if not r["agree"]) - on_label - on_names
    say(
        f"[k2val] {len(rows)} answers read; {disagree} disagreements, {on_label} decided on the "
        f"label and outcome, {on_names} on names only and outcome -> {md} ({jsonl.name})"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # The repository's `.env` points the PPAM harness at the live federation. It must never be
    # read here: this switch is set before anything imports `onedata_mcp.config`.
    os.environ["ONEDATA_MCP_DOTENV"] = "0"
    if argv[:1] == ["scan"]:
        from benchmark.k2val.scan import scan_main

        return scan_main(argv[1:])
    if argv[:1] == ["change"]:
        return change_main(argv[1:])
    if argv[:1] == ["rejudge"]:
        return rejudge_main(argv[1:])
    if argv[:1] == ["solve"]:
        from benchmark.k2val.tasks.solve import solve_main

        return solve_main(argv[1:])
    if argv[:1] == ["jail-smoke"]:
        from benchmark.k2val.jail_smoke import smoke_main

        return smoke_main(argv[1:])
    return run_main(argv)


if __name__ == "__main__":
    sys.exit(main())
