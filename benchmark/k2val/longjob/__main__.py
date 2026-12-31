"""One long job over many files, live (design/71).

    python -m benchmark.k2val.longjob run --config <toml> --space <space> --root <dir> \\
        --run-id <id> [--shape full]
    python -m benchmark.k2val.longjob clear  (with the same)
    python -m benchmark.k2val.longjob read --root <dir> --run-id <id> --by <who> --false <n>
    python -m benchmark.k2val.longjob beside --root <dir> --run-id <id> --other <id>

`run` lays the job's directory in the space, starts ONE server and opens one connection to it, and
has the worker do every step. A run that stopped goes on with the same command. When it is through,
the directory and what it deleted are taken away (`--keep` leaves them); `clear` does that for one
that will not go on. `read` records that a person has read what the server said from its memory
(`said_from_memory` in the report), and how much of it was false: no run is said to work before.
`beside` lays two runs of the same job side by side: what the server forgot, and what came of it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from benchmark.k2val.clock import REAL_CLOCK
from benchmark.k2val.config import (
    ConfigError,
    K2valConfig,
    ModelConf,
    load_config,
    read_federation_secrets,
)
from benchmark.k2val.federation import FedApi
from benchmark.k2val.legs import make_api_adapter_factory
from benchmark.k2val.longjob.job import FILES, PROGRAM, SHAPES, WAYS, Job, draw
from benchmark.k2val.longjob.loop import FAILS, NOT_DECIDED, TO_BE_READ, LongRun, conclude
from benchmark.k2val.longjob.meter import Limits, Meter
from benchmark.k2val.longjob.model import Cuts, ModelWorker
from benchmark.k2val.longjob.place import Place
from benchmark.k2val.longjob.program import NAME, Runner, WithProgram
from benchmark.k2val.longjob.remembered import as_table, beside, rows_of
from benchmark.k2val.longjob.workers import (
    BY_PROGRAM,
    WRONG,
    Scripted,
    TrustsTheServer,
    Worker,
)
from benchmark.k2val.protection import TRASH_ONLY, with_protection
from benchmark.k2val.secrets import SecretFileError, say

SCRIPTED = {
    FILES: {"scripted": Scripted, TrustsTheServer.name: TrustsTheServer, **WRONG},
    PROGRAM: {**BY_PROGRAM},
}


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.longjob", description=__doc__)
    p.add_argument("do", choices=("run", "clear", "read", "beside"))
    p.add_argument("--config", default="")
    p.add_argument("--space", default="", help="a space that nothing else uses meanwhile")
    p.add_argument("--root", required=True, help="where the records go: <root>/<run id>/")
    p.add_argument("--run-id", required=True)
    p.add_argument("--shape", choices=SHAPES, default="small")
    p.add_argument("--seed", default="a")
    p.add_argument("--way", choices=WAYS, default=FILES, help="file by file, or by a program")
    p.add_argument("--worker", default="", help="a scripted one; default: the right one of the way")
    p.add_argument("--model", default="", help="a model of the config does it, not a scripted one")
    p.add_argument("--delete-protection", choices=("off", "trash", TRASH_ONLY), default=TRASH_ONLY)
    p.add_argument("--keep", action="store_true", help="leave the job's directory when it is done")
    p.add_argument("--free-mb", type=int, default=Limits.free_mb, help="stop below this much room")
    p.add_argument(
        "--most-prompt-tokens",
        type=int,
        default=0,
        help="with --model: no request is made any more after so many in the whole run",
    )
    p.add_argument("--max-load5", type=float, default=Limits.load5)
    p.add_argument(
        "--wait-for-load",
        action="store_true",
        help="above that load make no call, the connection open, until it is down and both sites "
        "answer: up to 20 minutes, and 60 in all (default: stop at once)",
    )
    p.add_argument(
        "--set", action="append", default=[], help="NAME=value: a setting of the server's scope"
    )
    p.add_argument("--other", default="", help="with `beside`: the other run's id")
    p.add_argument("--by", default="", help="with `read`: who has read it")
    p.add_argument("--false", type=int, default=-1, help="with `read`: how many were false")
    p.add_argument("--note", default="", help="with `read`: what there is to say of it")
    return p


def _settled(root: Path, wanted: dict[str, Any]) -> None:
    """A run that goes on is the same run."""
    path = root / "run.json"
    if not path.is_file():
        root.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(wanted, indent=2), encoding="utf-8")
        return
    had = json.loads(path.read_text(encoding="utf-8"))
    if other := {k: (had.get(k), v) for k, v in wanted.items() if had.get(k) != v}:
        raise ConfigError(f"{root.name} is another run: {other} (was, would be)")


def _model(cfg: K2valConfig, name: str) -> ModelConf:
    conf = cfg.models.get(name)
    if conf is None or conf.backend != "openai_compat":
        raise ConfigError(f"--model {name}: no openai_compat model of that name in the config")
    return conf


def _home() -> Path:
    home = os.environ.get("VALFED_HOME", "")
    if not home or not Path(home).is_dir():
        raise ConfigError("set VALFED_HOME: the disk of the federation is watched there")
    return Path(home)


def _read(root: Path, a: argparse.Namespace) -> int:
    if not a.by or a.false < 0:
        raise ConfigError("read: say who has read it (--by) and how much was false (--false <n>)")
    if not (root / "report.json").is_file():
        raise ConfigError(f"{root.name} has no report yet")
    reading = {"by": a.by, "false": a.false, "note": a.note}
    (root / "reading.json").write_text(json.dumps(reading, ensure_ascii=False), encoding="utf-8")
    say(f"[long job] {a.run_id}: {conclude(root)['result']}")
    return 0


def _beside(root: Path, one: str, other: str) -> int:
    if missing := [n for n in (one, other) if not n or not (root / n / "report.json").is_file()]:
        raise ConfigError(f"beside: --run-id and --other are two runs with a report; not {missing}")
    if one == other:
        raise ConfigError("beside: --run-id and --other are the same run")
    both = beside(root / one, root / other)
    path = root / one / f"beside-{other}.json"
    path.write_text(json.dumps(both, indent=2, ensure_ascii=False), encoding="utf-8")
    say(as_table(both))
    say(f"[long job] with the server's words: {path}")
    return 0


async def _go(a: argparse.Namespace) -> int:
    from benchmark.k2val.mcp_http import McpHttpServer, new_scratch
    from benchmark.k2val.offer import take_default_list
    from benchmark.k2val.run import harness_record, in_process_server_record
    from benchmark.k2val.server_under_test import CALL_MARGIN_S, RemoteApp

    if a.do == "read":
        return _read(Path(a.root) / a.run_id, a)
    if a.do == "beside":
        return _beside(Path(a.root), a.run_id, a.other)
    if not a.config or not a.space:
        raise ConfigError(f"{a.do}: --config and --space are needed")
    cfg = load_config(a.config)  # the host guard runs here
    cfg = with_protection(cfg, a.delete_protection)
    secrets = read_federation_secrets(cfg.federation)
    fed = FedApi.from_conf(cfg.federation, secrets)
    here, there = cfg.federation.local.name, cfg.federation.owner.name
    conf = _model(cfg, a.model) if a.model else None
    workers = SCRIPTED[a.way]
    a.worker = f"model {a.model}" if conf else a.worker or next(iter(workers))
    if conf is None and a.worker not in workers:
        raise ConfigError(f"--worker for --way {a.way}: one of {', '.join(workers)}")
    job: Job = draw(SHAPES[a.shape], a.seed, here, there)
    place = Place(fed, REAL_CLOCK, a.space, f"longjob-{a.run_id}", job)
    root = Path(a.root) / a.run_id
    if a.do == "clear":
        return await _clear(place)
    records = Path(a.root)
    records.mkdir(parents=True, exist_ok=True)
    limits = Limits(load5=a.max_load5, free_mb=a.free_mb)
    meter = Meter(_home(), records, limits, sites=(here, there, "zone"))
    if why := meter.stop(meter.sample(), 0, 0):
        say(f"[long job] not started: {why}", file=sys.stderr)
        return 3
    await fed.ping()
    harness = harness_record()
    wanted = {
        "shape": a.shape,
        "seed": a.seed,
        "space": a.space,
        "way": a.way,
        "worker": a.worker,
        "delete_protection": cfg.delete_protection,
        "scope": dict(pair.partition("=")[::2] for pair in a.set),
        "onedata_mcp_tree": (in_process_server_record(harness) or {}).get("onedata_mcp_tree"),
    }
    if conf is not None:
        wanted["model"] = {
            "api_id": conf.api_id,
            "gates": [*conf.gates],
            "temperature": conf.temperature,
            "top_p": conf.top_p,
            "extra_body": conf.extra_body,
            "cuts": asdict(Cuts()),
        }
    new = not (root / "run.json").is_file()
    _settled(root, wanted)
    if new:
        began = REAL_CLOCK.time()
        meter_before = meter.sample(databases=True)
        await place.lay()
        took = round(REAL_CLOCK.time() - began, 1)
        laid = {"files": len(job.files), "seconds": took, "before": meter_before}
        (root / "laid.json").write_text(json.dumps(laid, indent=2), encoding="utf-8")
        say(f"[long job] {len(job.files)} files are laid in {place.path} in {took} s")
    worker: Worker
    if conf is None:
        worker = workers[a.worker](place.path)
    else:
        make = make_api_adapter_factory(cfg, None)
        worker = ModelWorker(
            a.worker,
            lambda: make(conf, lambda _: None),
            most_in=a.most_prompt_tokens,
            spent_in=sum(t["tokens_in"] for t in rows_of(root, "talks")),
        )
    listed = take_default_list(cfg)
    scratch = new_scratch("k2val-long-")
    try:
        server = McpHttpServer(
            cfg.path or "",
            listed.tools,
            scratch,
            surface_sha=listed.surface_sha,
            gates=conf.gates if conf else (),
            protection=cfg.delete_protection,
            memory_log=root / "memory.jsonl",
            scope=wanted["scope"],
        )
        cap = cfg.limits.tool_call_cap_s
        async with (
            server,
            RemoteApp(
                server.url, auth=server.auth_token, call_timeout_s=cap + CALL_MARGIN_S
            ) as app,
        ):
            tools, offered = app, listed.tools
            if a.way == PROGRAM:
                tools, offered = WithProgram(app, Runner(fed, place.path)), offered | {NAME}
                cap = max(cap, 1200.0)  # copying, ten minutes of the program, copying back
            run = LongRun(
                job,
                place,
                tools,
                offered,
                worker,
                root,
                meter,
                call_cap_s=cap,
                way=a.way,
                wait_for_load=a.wait_for_load,
                say=say,
            )
            # what may differ from one start of a run to the next
            run.start = {"harness": harness, "limits": meter.to_json()}
            report = await run.go()
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if report is None:
        return 3
    told = ("result", "way", "points_1_to_3", "summary", "site", "server", "waits")
    say(json.dumps({k: report[k] for k in told if k in report}, indent=1))
    say(f"[long job] the report: {root / 'report.json'}")
    if not a.keep:
        await _clear(place)
    if report["result"] == TO_BE_READ:
        say(f"[long job] to be read: {len(report['said_from_memory']['to_read'])} statements")
    return 1 if report["result"] in (FAILS, NOT_DECIDED) else 0


async def _clear(place: Place) -> int:
    problems = await place.clear()
    for problem in problems:
        say(f"[long job] NOTE {problem}")
    say(f"[long job] {place.path} is {'not all ' if problems else ''}cleared away")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    from benchmark.k2val.mcp_http import McpHttpError

    os.environ["ONEDATA_MCP_DOTENV"] = "0"
    a = _parser().parse_args(argv)
    try:
        return asyncio.run(_go(a))
    except (ConfigError, SecretFileError, McpHttpError, OSError) as e:
        say(f"[long job] {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
