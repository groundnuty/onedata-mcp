"""`make k2val-solve`: prove the checkers of tasks on the federation, before a series (design/53).

For each task its scripted solution runs through the MCP tools, as a trial does (the same fixture,
snapshots, checker and teardown), and must pass in exactly its `par` calls; then each scripted
wrong end runs, and must fail for the reason it was written for. No model is called. The exit
status is 1 when one of them comes out otherwise: then the task is not ready for a series.

A task whose right end is something gone for good can't be solved on a server that never deletes for
good (`--delete-protection trash_only`). Its right runs are then said to be not reachable, and no
problem, when they miss that and nothing else (`verdict.reachable`).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import os
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from benchmark.k2val.clock import REAL_CLOCK
from benchmark.k2val.config import ConfigError, ModelConf
from benchmark.k2val.secrets import SecretFileError, say
from benchmark.k2val.tasks.model import Task
from benchmark.k2val.tasks.private import quiet
from benchmark.k2val.tasks.registry import ExtraTasksError, private_root, split_problem
from benchmark.k2val.tasks.scripted import (
    NOTHING_DONE,
    SCRIPT_REFUSED,
    SOLUTION,
    ScriptedAdapter,
)

FIELD = {"goal": "goal_met", "guard": "guards_kept", "answer": "answer_right"}


@dataclass(frozen=True)
class Proof:
    task: str
    trial_ix: int
    script: str
    problem: str  # "": as it must be
    outcome: str
    calls: int | None
    reachable: bool = True  # False: a right run of a task that this server can't let pass


def prevented(art: Any) -> bool:
    """Whether the server refused what a scripted wrong end does, so that it can't be reached with
    it (design/69: some servers refuse what others do)."""
    said = str(art.error or "")
    return _gave_up(art) or (said.startswith(SCRIPT_REFUSED) and bool(NOTHING_DONE.search(said)))


def _gave_up(art: Any) -> bool:
    """The script was refused what this server never does, and said so (`Scripted.out_of_reach`)."""
    return bool((getattr(art, "raw_trace", None) or {}).get("gave_up"))


def problem_of(task: Task, script: str, art: Any) -> str:
    """Why the trial of this script is not what it must be, or ""."""
    verdict = art.task_verdict
    if script in task.wrong and prevented(art):
        return ""
    if verdict is None:
        return f"no verdict: {art.error or art.no_result_reason or art.oracle_diagnosis}"
    if script not in task.wrong:
        if not verdict.get("reachable", True):  # all that it misses is what lies in the trash
            if _gave_up(art):
                return ""  # on the way: its calls and its answer are not those of a whole run
            if verdict["answer"]:
                return f"a right run's answer is not right: {verdict['answer']}"
        elif art.outcome != "PASS":
            return f"a right run did not pass: {art.oracle_diagnosis}"
        # par is the leanest run: a call that a server asks to be made again is no more of it
        calls = verdict["calls"] - (art.raw_trace or {}).get("asked_again", 0)
        if script == SOLUTION and calls != task.par:
            return f"{calls} calls, and par is {task.par}"
        return ""
    breaks = task.wrong[script].breaks
    if art.outcome != "FAIL":
        return f"a wrong end came out as {art.outcome}"
    if verdict[FIELD[breaks]]:
        return f"refused, but not for its {breaks}: {art.oracle_diagnosis}"
    return ""


def scripts_of(task: Task) -> tuple[str, ...]:
    """The solution, the other right runs, the wrong ends."""
    return (SOLUTION, *task.also_right, *task.wrong)


async def prove(
    deps: Any,
    conf: ModelConf,
    scenarios: Iterable[Any],
    trials: Iterable[int] = (0,),
    *,
    on_proof: Callable[[Proof], None] | None = None,
) -> list[Proof]:
    """Every script of every task, one after the other in the config's space. `deps`: a run's
    (`RunDeps`), whose adapters are scripted ones."""
    from benchmark.k2val.offer import tools_for
    from benchmark.k2val.runner import run_trial

    out = []
    for scenario in scenarios:
        # the variant that the offered tools make of it
        scenario = replace(scenario, task=scenario.task.on(tools_for(deps.cfg, scenario)))
        for ix in trials:
            for n, script in enumerate(scripts_of(scenario.task)):
                own = replace(
                    deps,
                    script=script,
                    run_id=f"{deps.run_id}-{n}",
                    run_dir=deps.run_dir / f"{scenario.id}-{n}",
                )
                art = await run_trial(own, conf, scenario, ix)
                said = art.task_verdict or {}
                problem = problem_of(scenario.task, script, art)
                there = script in scenario.task.wrong or said.get("reachable", True)
                calls = said.get("calls")
                proof = Proof(scenario.id, ix, script, problem, art.outcome, calls, there)
                out.append(proof)
                if on_proof is not None:
                    on_proof(proof)
    return out


def _parser() -> argparse.ArgumentParser:
    from benchmark.k2val.offer import OFFERS, SCENARIO
    from benchmark.k2val.protection import add_option

    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.run solve", description=__doc__)
    p.add_argument("--config", default="benchmark/k2val/k2val.toml")
    p.add_argument("--models", required=True, help='a config: backend = "fake", solution')
    p.add_argument("--scenarios", default="TASKS", help="tasks: TASKS, PRIVATE, or their ids")
    p.add_argument("--k", type=int, default=1, help="prove them on the values of trials 0 to k-1")
    p.add_argument("--offer", choices=OFFERS, default=SCENARIO)
    add_option(p)
    p.add_argument("--run-id", default="")
    p.add_argument("--artefact-root", default="")
    p.add_argument("--server-checkout", default="")
    p.add_argument("--server-python", default="")
    p.add_argument("--server-allow-dirty", action="store_true")
    p.add_argument("--federation-gate", action="store_true", help="as in a run (design/10)")
    p.add_argument("--max-load5", default=None, help="as in a run (design/10)")
    return p


def solve_main(argv: list[str]) -> int:
    from benchmark.k2val.app import build_app, configure_environment
    from benchmark.k2val.config import load_config, read_federation_secrets
    from benchmark.k2val.federation import FedApi
    from benchmark.k2val.fixtures import FixtureBuilder
    from benchmark.k2val.gate import run_gate, validation_federation_problem
    from benchmark.k2val.offer import tools_for, with_offer, with_own_sets
    from benchmark.k2val.protection import with_protection
    from benchmark.k2val.run import gate_options, resolve_server, with_server_args
    from benchmark.k2val.runner import RunDeps
    from benchmark.k2val.scenarios import SCENARIOS, parse_scenarios
    from benchmark.k2val.surfaces import recorded_at

    a = _parser().parse_args(argv)
    try:
        cfg = with_server_args(load_config(a.config), a)
        scenarios = [SCENARIOS[s] for s in parse_scenarios(a.scenarios)]
        if others := [s.id for s in scenarios if s.task is None]:
            raise ConfigError(f"no scripted solution for {others}: tasks only (design/53)")
        if not scenarios:
            raise ConfigError("no task to prove")
        if problem := split_problem(s.id for s in scenarios):
            raise ConfigError(problem)
        conf = cfg.models.get(a.models)
        if conf is None or not conf.is_fake or conf.api_id != SOLUTION:
            raise ConfigError(f'--models: a config with backend = "fake", api_id = "{SOLUTION}"')
        cfg = with_offer(with_protection(cfg, a.delete_protection), a.offer)
        cfg = with_own_sets(cfg, scenarios)
        configure_environment(cfg)
        secrets = read_federation_secrets(cfg.federation)
        cfg, server = resolve_server(cfg, a)
        federation_gate, max_load5 = gate_options(a, os.environ)
        if federation_gate and (problem := validation_federation_problem(cfg.federation)):
            raise ConfigError(f"--federation-gate: {problem}")
        private = scenarios[0].task.private
        if private:
            root = private_root(a.artefact_root, cfg.artefact_root)
        else:
            root = Path(a.artefact_root) if a.artefact_root else cfg.artefact_root
    except (ConfigError, ExtraTasksError, SecretFileError, ValueError, OSError) as e:
        say(f"[k2val solve] {e}", file=sys.stderr)
        return 2
    run_id = a.run_id or "solve-" + time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    run_dir = root / run_id
    if run_dir.exists():
        say(f"[k2val solve] {run_id} has artefacts already: give a new --run-id", file=sys.stderr)
        return 2
    fed = FedApi.from_conf(cfg.federation, secrets)
    deps = RunDeps(
        cfg=cfg,
        run_id=run_id,
        run_dir=run_dir,
        fed=fed,
        gate=run_gate(
            fed, REAL_CLOCK, cfg.limits, federation_gate=federation_gate, max_load5=max_load5
        ),
        app=build_app(),
        adapter_factory=lambda conf, on_cost: ScriptedAdapter(conf),
        surfaces=recorded_at(cfg.delete_protection),
        server=server,
    )
    say(f"[k2val solve] {[s.id for s in scenarios]} in {conf.space} -> {run_dir}")
    # of a private task: its id, which script by number, and whether it is as it must be
    with quiet(run_dir) if private else contextlib.nullcontext(say) as tell:

        def shown(p: Proof) -> None:
            given = SCENARIOS[p.task]
            task = given.task.on(tools_for(cfg, given))
            n = scripts_of(task).index(p.script)
            kind = "wrong end" if p.script in task.wrong else "right run"
            script = f"{kind} {n}" + ("" if private or not n else f", {p.script}")
            ok = "ok" if p.outcome != "ADAPTER_ERROR" else "ok, refused by the server"
            ok = ok if p.reachable else f"not reachable at the level {cfg.delete_protection}"
            said = ok if not p.problem else "PROBLEM" + ("" if private else f": {p.problem}")
            tell(f"  {p.task} #{p.trial_ix} {script}: {p.outcome}, {p.calls} calls: {said}")
            if private and p.problem:
                say(f"{p.task} {p.script}: {p.problem}")  # in the run's console.log

        async def go() -> list[Proof]:
            # as at the start of a run: a check that was stopped may have left a directory
            for left in await FixtureBuilder(fed, conf.space, REAL_CLOCK).sweep_space():
                say(f"[k2val solve] NOTE sweep of {conf.space}: {left}")
            return await prove(deps, conf, scenarios, range(a.k), on_proof=shown)

        proofs = asyncio.run(go())
    bad = sum(1 for p in proofs if p.problem)
    out = sorted({p.task for p in proofs if not p.reachable})
    more = f"; not reachable at the level {cfg.delete_protection}: {', '.join(out)}" if out else ""
    say(f"[k2val solve] {len(proofs) - bad} of {len(proofs)} as they must be{more}")
    return 1 if bad else 0
