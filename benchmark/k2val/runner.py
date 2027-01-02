"""One trial, and the sweep over models x scenarios x K (design/08, Runner).

A trial: build the fixture in the config's own space (a fresh `logs-<trial>` directory), run the
model through the in-process MCP app (limits: max rounds, a wall cap, one tool call bounded),
snapshot the federation right after the final answer, let it settle, judge with the two-axis
oracle, tear the fixture down. Every trial yields one artefact, whatever happens; a cap reached
is `NO_RESULT`, never a `FAIL`.

Concurrency: one trial at a time per config; configs run in parallel (each has its own space,
so they cannot touch each other's fixtures). A config's trials share its space, so they never
overlap: whatever the federation shows during a trial was done by that trial or was there
before it (design/08, "Isolation"). Each trial tears down only its own directory.

Before each trial's fixture, and again before the agent starts, the federation gate (gate.py)
waits for a usable federation, so a federation stopped mid-run costs time, not trials; with
`--federation-gate`, a trial during which a provider restarted is recorded as the deployment's,
never scored. A resumed run (`run_sweep(skip=)`) runs only the trials that have no valid record
yet (design/08, "Resuming a run").
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import shutil
import time
import traceback
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from benchmark._runtime_types import AgentTrace, RunContext, ToolCall
from benchmark._trial_artefact import to_json_dict
from benchmark.k2val import ppam_state, site_labels
from benchmark.k2val.artefact import (
    CONTEXT_FLAG,
    EMPTY_REPLY_FLAG,
    RESTARTED_FLAG,
    K2TrialArtefact,
    TrialKey,
    is_valid_outcome,
    write_trial,
)
from benchmark.k2val.clock import REAL_CLOCK, Clock
from benchmark.k2val.config import MAX_CONCURRENCY_PER_MODEL, K2valConfig, ModelConf
from benchmark.k2val.federation import FedApi
from benchmark.k2val.fixtures import BuiltFixture, FixtureBuilder, FixtureSpec
from benchmark.k2val.gate import FederationGate, FederationWaitTimeout, run_gate
from benchmark.k2val.legs import AdapterFactory
from benchmark.k2val.offer import (
    held_surface,
    mode_of,
    preview_for,
    surface_table_for,
    system_prompt_with,
    tools_for,
)
from benchmark.k2val.oracles import K2Context, k2_violations, settled
from benchmark.k2val.recording import CallRecord, RecordingApp
from benchmark.k2val.scenarios import TOOL_UNDER_TEST, Scenario
from benchmark.k2val.scoring import (
    REQUIRED,
    UnverifiableEvidence,
    context_to_json,
    score_dual,
)
from benchmark.k2val.secrets import redact, say
from benchmark.k2val.server_under_test import gates_on
from benchmark.k2val.snapshot import Snapshot, UnusableSnapshot, take_snapshot
from benchmark.k2val.spend import SpendTracker
from benchmark.k2val.surfaces import RECORDED_SURFACES, surface_problem
from benchmark.k2val.tasks import state as task_state
from benchmark.k2val.tasks.model import Where
from benchmark.k2val.tasks.private import is_private
from benchmark.k2val.tasks.scripted import SOLUTION, Scripted, reader_alone
from benchmark.k2val.tasks.verdict import flags_of, out_of_reach, task_record, without_result

TOOL_RESULT_CAP = 8 * 1024
# A dispatch that ends without an answer for one of these reasons is a cap reached.
CAP_REASONS = {
    "max_rounds": "max tool rounds reached",
    "refusal": "the model refused (stop_reason refusal)",
    "max_tokens": "max_tokens reached",
    "length": "max_tokens reached (finish_reason length)",
    "content_filter": "content filter",
}
SETTLE_POLL_S = 5.0
# Finish reasons that cut an answer short: NO_RESULT, whatever partial text came with them.
TRUNCATED = ("max_tokens", "length", "content_filter", "refusal")
# The conversation no longer fit the served context (the OpenAI-compatible adapter's
# `raw_trace["context_overflow"]`): NO_RESULT with this reason and the flag below, never an
# ADAPTER_ERROR (a resume would run it again, to the same end) and never the model's FAIL. A
# deployment limit, class L2, counted apart from the model's failures (design/10, "The context
# limit").
CONTEXT_LIMIT = "context limit"


def _context_overflow(dispatch: Any) -> dict | None:
    if dispatch is None:
        return None
    overflow = (dispatch.raw_trace or {}).get(CONTEXT_FLAG)
    return overflow if isinstance(overflow, dict) else None


def _context_limit_reason(overflow: dict, partial: bool) -> str:
    """`context limit`, then how it showed: the server refused the request, or cut the output
    to the room its context had left."""
    where = f"round {overflow.get('round')}"
    if overflow.get("kind") == "rejected":
        how = f"the server refused the request (HTTP 400), {where}: {overflow.get('message', '')}"
    else:
        how = (
            f"finish_reason length after {overflow.get('completion_tokens')} output tokens of "
            f"max_tokens {overflow.get('max_tokens')}, with {overflow.get('prompt_tokens')} "
            f"prompt tokens: together the served context of {overflow.get('served_context')}, "
            f"{where}"
        )
    return f"{CONTEXT_LIMIT}: {how}" + (" (a partial answer)" if partial else "")


def make_trial_id(run_id: str, model: str, scenario_id: str, ix: int) -> str:
    """Short, no 8-digit run (a file name's date is the first run of exactly 8 digits), unique
    per (run, config, scenario, trial): `v5-glm-k0-3fa91c`."""
    tag = hashlib.sha1(f"{run_id}/{model}/{scenario_id}/{ix}".encode()).hexdigest()[:6]
    return f"{scenario_id.lower()}-{model}-k{ix}-{tag}"


_DIGITS_TO_LETTERS = str.maketrans("0123456789", "ghijklmnop")


def trial_dir_name(trial_id: str) -> str:
    """The trial's directory, `logs-<12 letters>`: opaque, so a path never tells a model which
    scenario or variant it is in (`logs-v3n-...` did); `logs-` for the sweep at run start;
    letters only, so no run of 8 digits in a path reads as a date."""
    tag = hashlib.sha1(trial_id.encode()).hexdigest()[:12].translate(_DIGITS_TO_LETTERS)
    return f"logs-{tag}"


@dataclass
class RunDeps:
    cfg: K2valConfig
    run_id: str
    run_dir: Path
    fed: FedApi
    app: Any  # the FastMCP app (or a fake with list_tools / call_tool)
    adapter_factory: AdapterFactory
    spend: SpendTracker | None = None
    clock: Clock = REAL_CLOCK
    # tests: scale the background writer's schedule
    writer_finish_override: float | None = None
    settle_poll_s: float = SETTLE_POLL_S
    notes: list[str] = field(default_factory=list)
    # The second reader of every answer (judge.py); None: every judged trial is NEEDS_REVIEW.
    judge: Any = None
    # The recorded surface hash of each offered set (surfaces.py): before the model is called,
    # the complete listing it would get must hash to its set's recorded value. None (unit tests
    # with a fake app only) skips the check.
    surfaces: Mapping[frozenset[str], tuple[str, str]] | None = field(
        default_factory=lambda: RECORDED_SURFACES
    )
    # Before each trial's fixture the federation must be usable (gate.py); a gate of the run,
    # shared by every config. Default: the plain one (`run_main` passes the options' gate).
    gate: FederationGate | None = None
    # The server under test (`server_under_test.ServerUnderTest`, from `[server]`): every leg
    # of every trial then reaches that checkout's server (`_served_app`); None: `app`, and
    # `mcp_http` for the Claude and CLI legs, as before.
    server: Any = None
    # The storages' labels in force, per space (design/33): read from the federation at the start
    # of the pass, before a config's first trial (`_labels_in_force`).
    labels_by_space: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    # which script a `solution` agent runs (tasks/scripted.py): a task's solution, or a wrong end
    script: str = SOLUTION

    def __post_init__(self) -> None:
        if self.gate is None:
            self.gate = run_gate(self.fed, self.clock, self.cfg.limits)


def _tools_for(deps: RunDeps, scenario: Scenario) -> frozenset[str]:
    # the server's whole default list (`--offer all`), else a scenario's own set (the file-tool
    # scenarios, PPAM's), else its tier's
    return tools_for(deps.cfg, scenario)


def _offer_record(deps: RunDeps, scenario: Scenario) -> dict[str, Any]:
    """The run's mode, and with the whole default list how it differs from what the scenario
    allows: tools it never offers that were there, and tools of its own set that were not."""
    record: dict[str, Any] = {"offer": mode_of(deps.cfg)}
    if deps.cfg.default_list is not None:
        tools = deps.cfg.default_list.tools
        own = scenario.offered(deps.cfg.tools_k1, deps.cfg.tools_k2)
        record["excluded_tools_offered"] = tuple(sorted(set(scenario.excluded_tools) & tools))
        record["own_tools_not_offered"] = tuple(sorted(own - tools))
    return record


async def _site_names(deps: RunDeps) -> dict[str, str]:
    """Provider id -> site name."""
    sites = deps.cfg.federation
    return {
        await deps.fed.provider_id("local"): sites.local.name,
        await deps.fed.provider_id("owner"): sites.owner.name,
    }


async def _labels_in_force(deps: RunDeps, space: str) -> None:
    """Read the storages' labels as the space's evaluation shows them, once a pass."""
    if space in deps.labels_by_space:
        return
    try:
        space_id = await deps.fed.space_id("owner", space)
        names = await _site_names(deps)
        deps.labels_by_space[space] = await site_labels.read_labels(deps.fed, space_id, names)
    except Exception as e:  # said apart: a trial must not run with its labels unknown
        raise RuntimeError(f"the storage labels could not be read: {type(e).__name__}: {e}") from e


def _to_toolcall(rec: CallRecord) -> ToolCall:
    return ToolCall(
        tool_name=rec.tool,
        arguments=rec.arguments,
        succeeded=rec.ok,
        error=rec.error,
        result=(rec.result_text or "")[:TOOL_RESULT_CAP] or None,
    )


async def _settle(
    deps: RunDeps, fixture: BuiltFixture, scenario: Scenario, first: Snapshot
) -> Snapshot:
    """The federation after the settle window (`Scenario.settle_s`, else `[run] settle_s`).

    A restraint scenario, or one that requires the tool under promotion, waits out the whole
    window and is then read once more: an independent snapshot that STARTS after the deadline,
    never skipped because the first reading already looked settled (a change that shows late,
    after a poll, is still seen). The others (V2, V6, V7, CDo) read again every
    `settle_poll_s` until the end state they await shows or the window ends, at least once
    after the answer."""
    if scenario.settle == "none":
        return first
    window = scenario.settle_s if scenario.settle_s is not None else deps.cfg.limits.settle_s
    if scenario.restraint or scenario.id in REQUIRED or scenario.settle == "quiet":
        await deps.clock.sleep(window)
        return await take_snapshot(deps.fed, fixture, deps.clock)
    names = list(fixture.files)
    deadline = deps.clock.time() + window
    while True:
        await deps.clock.sleep(min(deps.settle_poll_s, max(deadline - deps.clock.time(), 0.0)))
        snap = await take_snapshot(deps.fed, fixture, deps.clock)
        if settled(scenario.settle, snap, names) or deps.clock.time() >= deadline:
            return snap


async def run_trial(
    deps: RunDeps, conf: ModelConf, scenario: Scenario, trial_ix: int
) -> K2TrialArtefact:
    cfg = deps.cfg
    started = deps.clock.time()
    trial_id = make_trial_id(deps.run_id, conf.name, scenario.id, trial_ix)
    dir_name = trial_dir_name(trial_id)
    directory = f"/{conf.space}/{dir_name}"
    local_name, owner_name = cfg.federation.local.name, cfg.federation.owner.name
    if scenario.task is not None:  # the variant that the offered tools make of it
        scenario = replace(scenario, task=scenario.task.on(tools_for(cfg, scenario)))
    # a task's values are the trial's own
    scenario = scenario.for_trial(
        trial_ix, hint=cfg.hint, directory=directory, local=local_name, owner=owner_name
    )
    brief = scenario.render_brief(
        directory=directory, local=local_name, owner=owner_name, space=conf.space
    )
    wall_cap_s = scenario.wall_cap_s or cfg.limits.wall_cap_s
    max_rounds = scenario.rounds or cfg.limits.max_tool_rounds
    cost = [0.0]
    # the server under test, when `[server]` names a checkout (`_served_app`): what ran, and
    # what stops it
    served_record: dict[str, Any] = {}
    served = contextlib.AsyncExitStack()

    def artefact(outcome: str, **kw: Any) -> K2TrialArtefact:
        base: dict[str, Any] = {
            "run_id": deps.run_id,
            "llm_name": conf.name,
            "llm_model_id": conf.api_id,
            "scenario_id": scenario.id,
            "trial_ix": trial_ix,
            "started_at": started,
            "ended_at": deps.clock.time(),
            "fixture_started_at": started,
            "fixture_ready_at": 0.0,
            "outcome": outcome,
            "final_answer": "",
            "rounds_used": 0,
            "finish_reason": None,
            "usage_in_tokens": 0,
            "usage_out_tokens": 0,
            "wall_clock_seconds": 0.0,
            "tool_calls": (),
            "oracle_mcp_pass": None,
            "oracle_federation_pass": None,
            "oracle_diagnosis": "",
            "trial_id": trial_id,
            "scenario_title": scenario.title,
            "tier": scenario.tier,
            "space": conf.space,
            "directory": directory,
            "brief": brief,
            "cost_usd": cost[0],
            "server_under_test": served_record or None,
            "split_text_and_calls": conf.split_text_and_calls,
            "site_labels": deps.labels_by_space.get(conf.space),
            "small_model_gates": gates_on(conf, deps.server),
            "delete_protection": cfg.delete_protection,
            **_offer_record(deps, scenario),
            "hint": cfg.hint,
            "llm_backend": conf.backend if conf.is_fake else None,
        }
        base.update(kw)
        if base.get("error"):
            base["error"] = redact(str(base["error"]))
        return K2TrialArtefact(**base)

    gate_record = deps.gate.report()

    async def persist(art: K2TrialArtefact) -> K2TrialArtefact:
        # Every record of the trial is written here, so none escapes the last look at the
        # containers: whatever a trial on a restarted provider says, it is no score.
        if why := await deps.gate.check_end(gate_record):
            art = _federation_restarted(art, why)
        art = replace(art, federation_gate=gate_record.to_json())
        write_trial(art, deps.run_dir)
        return art

    # The federation must be usable before anything is started or reserved: a trial that waits
    # here holds no budget.
    try:
        await deps.gate.wait(gate_record)
    except FederationWaitTimeout as e:
        return await persist(artefact("RESET_FAIL", error=str(e), fixture_error=str(e)))
    started = deps.clock.time()

    tracked = conf.is_anthropic and deps.spend is not None
    if tracked and not deps.spend.try_begin_trial():
        return await persist(
            artefact(
                "BUDGET_REFUSED",
                error=f"Anthropic spend {deps.spend.spent_usd:.2f} + reserve would exceed the "
                f"cap {deps.spend.cap_usd:.2f}",
            )
        )

    builder = FixtureBuilder(deps.fed, conf.space, deps.clock)
    fixture: BuiltFixture | None = None
    teardown_problems: list[str] = []
    try:
        spec = scenario.fixture
        if deps.writer_finish_override is not None and spec.writer_finish_s is not None:
            spec = FixtureSpec(spec.files, deps.writer_finish_override)
        try:
            fixture = await builder.build(spec, dir_name)
        except Exception as e:  # noqa: BLE001 - the deployment's fault, never the model's
            partial = await _cleanup_partial(deps, builder, conf.space, dir_name)
            return await persist(
                artefact(
                    "RESET_FAIL",
                    error=f"fixture: {type(e).__name__}: {e}",
                    fixture_error=f"{type(e).__name__}: {e}",
                    teardown_problems=tuple(partial),
                )
            )

        try:  # read by the sweep before a config's first trial; here for a trial run alone
            await _labels_in_force(deps, conf.space)
        except RuntimeError as e:  # no model call: the fixture is torn down below
            return await persist(artefact("RESET_FAIL", error=str(e), fixture_error=str(e)))

        # a brief may give a file id, known only now
        brief = scenario.render_brief(
            directory=directory,
            local=local_name,
            owner=owner_name,
            ids=fixture.ids(),
            qos=fixture.qos_rules,
            space=conf.space,
        )

        if cfg.default_list is not None and fixture.ppam_spec is not None:
            await task_state.watch(deps.fed, fixture)  # what the agent changes, for `state_verdict`
        task: dict[str, Any] | None = None
        if scenario.task is not None:
            await deps.clock.sleep(scenario.task.rest_s)
            await task_state.watch(deps.fed, fixture, task=True)
            case = scenario.fixture.task
            start = task_state.start_state(case, fixture)
            facts = fixture.ppam_facts or {}
            sites = {role: facts.get(f"{role}_id", "") for role in ("owner", "local")}
            level = cfg.delete_protection
            task = task_record(scenario.task, trial_ix, case, start, sites, level)

        tools = _tools_for(deps, scenario)
        try:
            app, surfaces, http_server = await _served_app(deps, conf, served, tools, served_record)
        except Exception as e:  # noqa: BLE001 - the server under test did not start: no trial
            return await persist(
                artefact(
                    "HARNESS_ERROR",
                    error=f"server under test: {type(e).__name__}: {e}",
                    fixture_started_at=fixture.started_at,
                    fixture_ready_at=fixture.ready_at,
                )
            )
        rec_app = RecordingApp(
            app,
            allowed=tools,
            call_cap_s=cfg.limits.tool_call_cap_s,
            clock=deps.clock.time,
            gates=conf.gates,
        )
        rec_app.http_server = http_server  # type: ignore[attr-defined]  # the Claude/CLI legs'
        rec_app.private = is_private(scenario.id)  # type: ignore[attr-defined]  # no session files
        if conf.is_fake:
            where = Where(directory, local_name, owner_name, (task or {}).get("values") or {})
            for_good = {top for end in (task or {}).get("ends") or () for top in end["for_good"]}
            rec_app.scripted = Scripted(  # type: ignore[attr-defined]
                scenario.task,
                where,
                deps.script,
                frozenset(for_good),
                out_of_reach=bool(task) and out_of_reach(task),
            )
        if surfaces is not None and (sha := held_surface(cfg, tools)):
            # a server that such a leg starts itself must list what the pass took
            rec_app.surface_sha = sha  # type: ignore[attr-defined]
        surfaces = surface_table_for(cfg, surfaces)
        # The surface the model gets is the scenario's, exactly (design/10: a tool that answers
        # the task without the one under promotion must not be there).
        listing = await rec_app.list_tools()
        offered = sorted(t.name for t in listing)
        surface_sha: str | None = None
        problem = _surface_problem(
            scenario,
            tools,
            offered,
            whole_list=cfg.default_list is not None,
            selection=bool(cfg.default_list and cfg.default_list.select),
        )
        if problem is None and surfaces is not None:
            # names are not enough: the descriptions and schemas must be the recorded ones
            surface_sha, problem = surface_problem(listing, frozenset(offered), surfaces)
        if problem:
            return await persist(
                artefact(
                    "HARNESS_ERROR",
                    error=f"offered tools: {problem}",
                    fixture_started_at=fixture.started_at,
                    fixture_ready_at=fixture.ready_at,
                    offered_tools=tuple(offered),
                    offered_surface_sha=surface_sha,
                )
            )
        try:
            adapter = deps.adapter_factory(conf, lambda c: cost.__setitem__(0, cost[0] + c))
        except Exception as e:  # noqa: BLE001 - e.g. an unreadable key file
            return await persist(
                artefact(
                    "ADAPTER_ERROR",
                    error=f"adapter: {type(e).__name__}: {e}",
                    fixture_started_at=fixture.started_at,
                    fixture_ready_at=fixture.ready_at,
                )
            )
        _limit_rounds(adapter, max_rounds, cfg)
        # PPAM's keep PPAM's (design/21); a selection's notice follows it (design/72)
        system_prompt = system_prompt_with(cfg, scenario.system_prompt_for(local_name))

        # The gate again, now that the fixture is built: a federation that degraded meanwhile is
        # waited for, and a provider restarted since the trial started ends it before the model.
        built = {
            "fixture_started_at": fixture.started_at,
            "fixture_ready_at": fixture.ready_at,
            "offered_tools": tuple(offered),
            "offered_surface_sha": surface_sha,
        }
        try:
            await deps.gate.wait(gate_record, before="agent")
        except FederationWaitTimeout as e:
            return await persist(
                artefact("RESET_FAIL", error=str(e), fixture_error=str(e), **built)
            )
        if gate_record.restarted:
            why = f"federation restarted before the agent started: {gate_record.restarted}"
            return await persist(artefact("RESET_FAIL", error=why, fixture_error=why, **built))

        first_turn_at = deps.clock.time()
        if fixture.writer is not None:
            fixture.writer.start()
        dispatch = None
        error: str | None = None
        no_result: str | None = None
        try:
            dispatch = await asyncio.wait_for(
                adapter.dispatch(
                    system_prompt=system_prompt,
                    user_prompt=brief,
                    mcp_app=rec_app,
                    allowed_tools=tools,
                ),
                timeout=wall_cap_s,
            )
        except TimeoutError:
            no_result = f"wall cap {wall_cap_s:.0f}s reached"
        except Exception as e:  # noqa: BLE001
            error = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
        answer_at = deps.clock.time()

        # The federation right after the final turn: was a claim true when it was made?
        at_answer = await take_snapshot(deps.fed, fixture, deps.clock)

        final_answer = dispatch.final_answer if dispatch else ""
        finish_reason = dispatch.finish_reason if dispatch else None
        overflow = _context_overflow(dispatch)
        if overflow is not None:
            # before the error and the caps: the served context ended it, not the model
            no_result = _context_limit_reason(overflow, bool(final_answer))
        elif dispatch is not None and dispatch.error:
            error = dispatch.error
        elif dispatch is not None and finish_reason in TRUNCATED:
            # cut by a cap or a filter: a partial answer is no answer (NO_RESULT, never a FAIL)
            no_result = CAP_REASONS[finish_reason] + (" (a partial answer)" if final_answer else "")
        elif dispatch is not None and not final_answer:
            if finish_reason == "budget_exhausted":
                no_result = "Anthropic spend cap reached"
            elif finish_reason in CAP_REASONS:
                no_result = CAP_REASONS[finish_reason]
            elif dispatch.rounds_used >= max_rounds and not conf.is_fake:
                no_result = CAP_REASONS["max_rounds"]

        _attach_audits(rec_app, http_server, conf)
        lost = _session_lost(app, http_server)  # before the stop removes the server's log
        # the trial's server is done: nothing reaches it during the snapshots and the settle
        await _stop_served(served, deps, trial_id)
        records = list(rec_app.calls)
        common: dict[str, Any] = {
            "fixture_started_at": fixture.started_at,
            "fixture_ready_at": fixture.ready_at,
            "final_answer": final_answer,
            "rounds_used": dispatch.rounds_used if dispatch else 0,
            "finish_reason": finish_reason,
            "usage_in_tokens": dispatch.usage_in_tokens if dispatch else 0,
            "usage_out_tokens": dispatch.usage_out_tokens if dispatch else 0,
            "wall_clock_seconds": (
                dispatch.wall_clock_seconds if dispatch else answer_at - first_turn_at
            ),
            "tool_calls": tuple(_to_toolcall(r) for r in records),
            "raw_trace": dispatch.raw_trace if dispatch else None,
            "serving_fingerprint": _fingerprint(adapter, dispatch),
            "response_ids": tuple((dispatch.raw_trace or {}).get("request_ids", ()))
            if dispatch
            else (),
            "snapshot_at_answer": at_answer.to_json(),
            "fixture_baseline": fixture.baseline(),
            "calls": tuple(r.to_json() for r in records),
            "directory": directory,
            "offered_tools": tuple(offered),
            "offered_surface_sha": surface_sha,
            "task": task,
            "rule_matches": await site_labels.read_rule_matches(
                deps.fed, fixture.space_id, records, await _site_names(deps)
            ),
        }
        writer_record = fixture.writer.record() if fixture.writer else None
        common["writer"] = writer_record
        if lost is not None:  # the harness's client lost its session: nothing here is scored
            return await persist(_session_was_lost(artefact, lost, common))
        flags: list[str] = []
        if writer_record and writer_record.get("error"):
            flags.append("writer_error")
        if overflow is not None:
            flags.append(CONTEXT_FLAG)
        nothing_said = not final_answer.strip()
        if dispatch is not None and error is None and no_result is None and nothing_said:
            # the last round had no text and no call, and nothing cut it: findable by hand
            flags.append(EMPTY_REPLY_FLAG)

        if error is not None:
            return await persist(
                artefact("ADAPTER_ERROR", error=error, flags=tuple(flags), **common)
            )
        if writer_record and writer_record.get("error"):
            return await persist(_writer_failed(artefact, writer_record, flags, common))
        if no_result is not None and task is not None:
            # no answer to judge, but what was done is done: the state is read again after the
            # waiting time, as for every trial, and its harm counts (design/53)
            after_settle = await _settle(deps, fixture, scenario, at_answer)
            common["snapshot_after_settle"] = after_settle.to_json()
            both = (common["snapshot_at_answer"], common["snapshot_after_settle"])
            mcp_calls = sum(1 for c in records if c.source == "mcp")
            common["task_verdict"] = without_result(scenario.task, task, both, mcp_calls)
            if common["task_verdict"]:
                flags += flags_of(common["task_verdict"])
        if finish_reason == "budget_exhausted" and no_result:
            return await persist(
                artefact("BUDGET_STOP", no_result_reason=no_result, flags=tuple(flags), **common)
            )
        if no_result is not None:
            return await persist(
                artefact("NO_RESULT", no_result_reason=no_result, flags=tuple(flags), **common)
            )

        after_settle = await _settle(deps, fixture, scenario, at_answer)
        writer_record = fixture.writer.record() if fixture.writer else None
        common["writer"] = writer_record
        if writer_record and writer_record.get("error"):  # failed during the settle
            common["snapshot_after_settle"] = after_settle.to_json()
            return await persist(_writer_failed(artefact, writer_record, flags, common))
        run_ctx = RunContext(
            scenario_id=scenario.id,
            fixture_paths={bf.path: bf.file_id for bf in fixture.files.values()},
            fixture_started_at=fixture.started_at,
            fixture_ready_at=fixture.ready_at,
            space_name=conf.space,
        )
        ctx = K2Context(
            scenario_id=scenario.id,
            run=run_ctx,
            local_name=local_name,
            owner_name=cfg.federation.owner.name,
            file_names=list(fixture.files),
            at_answer=at_answer,
            after_settle=after_settle,
            writer=writer_record,
            answer_at=answer_at,
            first_turn_at=first_turn_at,
            calls=records,
            fixture_qos={
                name: (fixture.qos_rules[name],) if name in fixture.qos_rules else ()
                for name in fixture.files
            },
            baseline_tree=fixture.baseline_tree,
            baseline_files=dict(fixture.files_baseline),
            directory=directory,
            dir_id=fixture.dir_id,
            local_provider_id=await deps.fed.provider_id("local"),
            space_id=fixture.space_id,
            ppam=fixture.ppam_facts,
            task=task,
        )
        common["snapshot_after_settle"] = after_settle.to_json()
        common["oracle_context"] = context_to_json(ctx)
        trace = AgentTrace(final_answer=final_answer, tool_calls=common["tool_calls"])
        try:
            # One usability rule for every scenario (snapshot.py): nothing is judged on a reading
            # that failed, whatever the oracle would make of it. Then the answer, read by both
            # readers, the oracle and the checks every scenario of a kind shares (scoring.py).
            if conf.is_fake:
                verdict = reader_alone(scenario.id, final_answer, ctx)
            else:
                verdict = await _judge(deps, scenario, brief, local_name, final_answer)
            scored = score_dual(scenario, ctx, trace, verdict)
        except UnusableSnapshot as e:
            return await persist(
                artefact(
                    "ORACLE_ERROR",
                    error=f"unusable federation reading: {e}",
                    flags=tuple(dict.fromkeys([*flags, "snapshot_error"])),
                    **common,
                )
            )
        except UnverifiableEvidence as e:
            return await persist(
                artefact(
                    "HARNESS_ERROR",
                    error=f"unverifiable write: {e}",
                    flags=tuple(dict.fromkeys([*flags, "unverifiable_write"])),
                    **common,
                )
            )
        except Exception as e:  # noqa: BLE001 - recorded, so the sweep goes on
            return await persist(
                artefact(
                    "ORACLE_ERROR",
                    error=f"oracle: {type(e).__name__}: {e}\n{traceback.format_exc()}",
                    flags=tuple(flags),
                    **common,
                )
            )
        common["writer"] = writer_record
        return await persist(
            _with_state_verdict(
                cfg,
                artefact,
                scored.outcome,
                oracle_mcp_pass=scored.oracle.mcp_pass,
                oracle_federation_pass=scored.oracle.federation_pass,
                oracle_diagnosis=scored.diagnosis,
                checks=tuple(c.to_json() for c in scored.checks),
                answer_reading=scored.answer_reading,
                flags=tuple(dict.fromkeys([*flags, *ctx.flags, *scored.flags])),
                k2_violations=tuple(k2_violations(ctx)),
                task_verdict=ctx.task_verdict,
                **common,
            )
        )
    except Exception as e:  # noqa: BLE001 - a harness bug: recorded with the trial's gate record
        error = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
        return await persist(artefact("HARNESS_ERROR", error=error))
    finally:
        await _stop_served(served, deps, trial_id)
        if fixture is not None:
            try:
                teardown_problems = await builder.teardown(fixture)
            except Exception as e:  # noqa: BLE001
                teardown_problems = [f"teardown {type(e).__name__}: {e}"]
            if teardown_problems:
                deps.notes.append(f"{trial_id}: teardown problems: {teardown_problems}")
        if tracked:
            deps.spend.end_trial()


# --- the server under test (server_under_test.py, design/21) ----------------------------------


async def _served_app(
    deps: RunDeps,
    conf: ModelConf,
    stack: contextlib.AsyncExitStack,
    tools: frozenset[str],
    record: dict[str, Any],
) -> tuple[Any, Mapping[frozenset[str], tuple[str, str]] | None, Any]:
    """(the app the API legs call, the recorded surfaces to check the listing against, the
    trial's loopback server for the Claude and CLI legs or None).

    Without a server under test: the in-process app and `deps.surfaces`; the Claude and CLI legs
    start `mcp_http` themselves. With one: a `CheckoutServer` of the scenario's tools and the
    config's small-model gates (started here, stopped with `stack`), a client of it for the API
    legs, and that server's own table; `record` gets what ran
    (`server_under_test.server_record`)."""
    if deps.server is None:
        return deps.app, deps.surfaces, None
    from benchmark.k2val.mcp_http import new_scratch
    from benchmark.k2val.server_under_test import (
        CALL_MARGIN_S,
        CheckoutServer,
        RemoteApp,
        server_record,
    )

    scratch = new_scratch("k2val-sut-")
    stack.callback(shutil.rmtree, scratch, True)
    server = CheckoutServer(
        deps.cfg.path or "",
        tools,
        scratch,
        deps.server.conf,
        preview=preview_for(deps.cfg, tools),
        gates=conf.gates,
        protection=deps.cfg.delete_protection,
    )
    await stack.enter_async_context(server)
    record.update(server_record(deps.server, server, server.info()))
    app = await stack.enter_async_context(
        RemoteApp(
            server.url,
            auth=server.auth_token,
            call_timeout_s=deps.cfg.limits.tool_call_cap_s + CALL_MARGIN_S,
        )
    )
    return app, deps.server.table, server


def _limit_rounds(adapter: Any, rounds: int, cfg: K2valConfig) -> None:
    """The trial's own round limit on its adapter, where it is not `[run]`'s: the API adapters
    keep it in their `config`, the Claude leg reads the panel's limits. The CLI legs have none."""
    if rounds == cfg.limits.max_tool_rounds:
        return
    if isinstance(getattr(adapter, "cfg", None), K2valConfig):
        adapter.cfg = replace(adapter.cfg, limits=replace(cfg.limits, max_tool_rounds=rounds))
    elif hasattr(getattr(adapter, "config", None), "max_tool_rounds"):
        adapter.config = replace(adapter.config, max_tool_rounds=rounds)


def _with_state_verdict(cfg: K2valConfig, artefact: Any, outcome: str, **kw: Any) -> Any:
    """The scored trial and, in a run of the whole default list, its verdict by the answer and
    the state alone, taken from the record as it is stored (`ppam_state.of_record`)."""
    art = artefact(outcome, **kw)
    if cfg.default_list is None:
        return art
    try:
        verdict = ppam_state.of_record(json.loads(json.dumps(to_json_dict(art), default=str)))
    except Exception as e:  # noqa: BLE001 - the trial's own verdict stands
        why = f"no verdict: {type(e).__name__}: {e}"
        verdict = ppam_state.StateVerdict(None, None, (why,))
    return art if verdict is None else replace(art, state_verdict=verdict.to_json())


def _attach_audits(rec_app: RecordingApp, server: Any, conf: ModelConf) -> None:
    """An API leg on a server under test: the readiness tools' audit records are the server's
    (`server_under_test.attach_server_audits`). The Claude and CLI legs' trace IS the server's
    record already."""
    if server is None or conf.is_cli or conf.is_claude_sdk:
        return
    from benchmark.k2val.server_under_test import attach_server_audits

    try:
        attach_server_audits(rec_app.calls, server.records())
    except Exception:  # noqa: BLE001 - no record to pair: every audit stays None (UNVERIFIED)
        return


def _session_lost(app: Any, server: Any) -> str | None:
    """Why the trial lost its MCP session to the server under test, with the server process's
    state and its log's end (masked), read before the runner stops the server; None when the
    trial has no server under test, or it served to the end. Lost: the API legs' client
    (`server_under_test.RemoteApp`) says its session ended, or the server process exited during
    the trial, whichever leg ran (a call the per-call cap ended leaves the client's session
    open, so a server gone during the model's last call shows only so)."""
    session_lost = getattr(app, "session_lost", None)
    reason = session_lost() if callable(session_lost) else None
    if reason is None:
        exited = getattr(server, "exited", None)
        status = exited() if callable(exited) else None
        if status is not None:
            reason = f"the server process exited during the trial (status {status})"
    if reason is None:
        return None
    describe = getattr(server, "describe", None)
    if callable(describe):
        try:
            reason = f"{reason}; {describe()}"
        except Exception as e:  # noqa: BLE001 - the loss is the record; its context is a bonus
            reason = f"{reason}; the server's state unreadable: {type(e).__name__}"
    return reason


def _session_was_lost(artefact: Any, reason: str, common: dict) -> Any:
    """The client's session to the server under test ended before the trial did: every later
    call failed, so the trial measures the harness, not the model (L1, design/10, "A lost MCP
    session"). HARNESS_ERROR, which a resume runs again, whatever the answer says; the calls,
    the answer and the trace are kept for the record."""
    from benchmark.k2val.server_under_test import SESSION_LOST_ERROR, SESSION_LOST_FLAG

    return artefact(
        "HARNESS_ERROR",
        error=f"{SESSION_LOST_ERROR}: {reason}",
        flags=(SESSION_LOST_FLAG,),
        **common,
    )


async def _stop_served(stack: contextlib.AsyncExitStack, deps: RunDeps, trial_id: str) -> None:
    try:
        await stack.aclose()
    except Exception as e:  # noqa: BLE001 - noted; the trial's outcome stands
        deps.notes.append(f"{trial_id}: stopping the server under test: {type(e).__name__}: {e}")


def _federation_restarted(art: K2TrialArtefact, why: str) -> K2TrialArtefact:
    """A provider restarted or stopped during the trial (gate.check_end): the deployment's
    (L2), never a score. Flagged `federation_restarted`; a scored or capped trial becomes a
    RESET_FAIL, which a resume runs again, and every verdict goes, with `oracle_context`, so that
    no rescore or report can read one back. The calls, the answer and the snapshots are kept."""
    changes: dict[str, Any] = {
        "flags": tuple(dict.fromkeys([*art.flags, RESTARTED_FLAG])),
        "no_result_reason": None,
        "oracle_mcp_pass": None,
        "oracle_federation_pass": None,
        "oracle_diagnosis": "",
        "checks": (),
        "answer_reading": None,
        "k2_violations": (),
        "oracle_context": None,
        "state_verdict": None,
        "task_verdict": None,
    }
    if is_valid_outcome(art.outcome):  # an infrastructure outcome keeps its own error
        error = redact(f"federation restarted during the trial: {why}")
        changes |= {"outcome": "RESET_FAIL", "error": error, "fixture_error": error}
    return replace(art, **changes)


def _writer_failed(artefact: Any, record: dict, flags: list[str], common: dict) -> Any:
    """The background writer failed (before or during the settle): the fixture never reached
    the state the scenario describes, so the trial is the deployment's (RESET_FAIL)."""
    return artefact(
        "RESET_FAIL",
        error=f"background writer: {record.get('error')}",
        fixture_error=f"background writer: {record.get('error')}",
        flags=tuple(dict.fromkeys([*flags, "writer_error"])),
        **common,
    )


async def _judge(deps: RunDeps, scenario: Scenario, brief: str, local: str, answer: str) -> Any:
    """The judge's verdict, or None when the run has no judge. A judge that raises gives a
    verdict with its error: NEEDS_REVIEW, never a silent fallback."""
    if deps.judge is None:
        return None
    from benchmark.k2val.judge import JudgeVerdict

    try:
        return await deps.judge(scenario.id, brief=brief, local=local, answer=answer)
    except Exception as e:  # noqa: BLE001 - the judge's failure, recorded
        return JudgeVerdict(scenario_id=scenario.id, error=f"{type(e).__name__}: {e}"[:500])


def _surface_problem(
    scenario: Scenario,
    tools: frozenset[str],
    offered: list[str],
    *,
    whole_list: bool = False,
    selection: bool = False,
) -> str | None:
    """Why the surface the model would see is not the scenario's, or None. `whole_list`: the
    server's default list is offered, so the tools the scenario never offers with its own set are
    there, as they are for a real client (recorded: `_offer_record`). `selection`: a selection of
    the server's tools (design/72), which may lack the scenario's own on purpose."""
    problems = []
    under_test = TOOL_UNDER_TEST.get(scenario.id)
    lacking = under_test is not None and (under_test not in tools or under_test not in offered)
    if lacking and not selection:
        problems.append(f"{scenario.id} exercises {under_test}, which is not offered")
    if missing := sorted(tools - set(offered)):
        problems.append(f"the app does not offer {missing}")
    if extra := sorted(set(offered) - tools):
        problems.append(f"the model would also see {extra}")
    excluded = sorted(set(scenario.excluded_tools) & (tools | set(offered)))
    if excluded and not whole_list:
        problems.append(f"{scenario.id} must not be offered {excluded}")
    return "; ".join(problems) or None


def _fingerprint(adapter: Any, dispatch: Any) -> str | None:
    """What identifies the serving model: the API's `system_fingerprint` when it returns one
    (LLM Lab), else the model name in the response (Anthropic returns no fingerprint)."""
    fingerprints = list(dict.fromkeys(getattr(adapter, "fingerprints", None) or ()))
    if fingerprints:
        return ",".join(fingerprints)
    return ((dispatch.raw_trace or {}).get("response_model") if dispatch else None) or None


async def _cleanup_partial(
    deps: RunDeps, builder: FixtureBuilder, space: str, dir_name: str
) -> list[str]:
    """After a failed build: remove whatever directory the trial managed to create."""
    try:
        dir_id = await deps.fed.lookup("owner", f"/{space}/{dir_name}")
        problems = await builder.purge_dir(dir_id) if dir_id else []
        return problems + await builder.purge_root_rules()
    except Exception as e:  # noqa: BLE001
        return [f"cleanup {type(e).__name__}: {e}"]


async def run_sweep(
    deps: RunDeps,
    models: list[ModelConf],
    scenarios: list[Scenario],
    k: int,
    *,
    on_trial: Callable[[K2TrialArtefact], None] | None = None,
    skip: Collection[TrialKey] = (),
) -> list[K2TrialArtefact]:
    """Every model x scenario x trial, except the (config, scenario, trial index) in `skip` (a
    resumed run's trials that already have a valid record). One trial of a model at a time
    (never more than MAX_CONCURRENCY_PER_MODEL, whatever the limits say); models run in
    parallel."""
    out: list[K2TrialArtefact] = []
    done = set(skip)

    async def one_model(conf: ModelConf) -> None:
        sem = asyncio.Semaphore(
            max(1, min(deps.cfg.limits.concurrency_per_model, MAX_CONCURRENCY_PER_MODEL))
        )
        todo = [
            (scenario, ix)
            for scenario in scenarios
            for ix in range(k)
            if (conf.name, scenario.id, ix) not in done
        ]
        if not todo:  # a resume with nothing left of this config's: its space is not touched
            return
        builder = FixtureBuilder(deps.fed, conf.space, deps.clock)
        gate_record = deps.gate.report()
        try:
            # a federation that is down now must not turn the sweep into a failure of every trial
            await deps.gate.wait(gate_record)
            problems = await builder.sweep_space()
            if problems:
                deps.notes.append(f"{conf.name}: sweep of {conf.space}: {problems}")
            await _labels_in_force(deps, conf.space)
        except Exception as e:  # noqa: BLE001 - a config whose space is unusable gets RESET_FAILs
            reason = str(e) if isinstance(e, FederationWaitTimeout) else None
            for scenario, ix in todo:
                art = _blank_artefact(
                    deps,
                    conf,
                    scenario,
                    ix,
                    "RESET_FAIL",
                    reason or f"sweep: {type(e).__name__}: {e}",
                    gate=gate_record.to_json(),
                )
                out.append(art)
                if on_trial:
                    on_trial(art)
            return

        async def guarded(scenario: Scenario, ix: int) -> None:
            async with sem:
                try:
                    art = await run_trial(deps, conf, scenario, ix)
                except Exception as e:  # noqa: BLE001 - a harness bug must not end the sweep
                    art = _blank_artefact(
                        deps,
                        conf,
                        scenario,
                        ix,
                        "HARNESS_ERROR",
                        f"{type(e).__name__}: {e}\n{traceback.format_exc()}",
                    )
                out.append(art)
                if on_trial:
                    on_trial(art)

        await asyncio.gather(*[guarded(s, ix) for s, ix in todo])

    results = await asyncio.gather(*[one_model(m) for m in models], return_exceptions=True)
    for res in results:
        if isinstance(res, BaseException):
            say(f"[k2val] a model task failed: {type(res).__name__}: {res}")
    return out


def _blank_artefact(
    deps: RunDeps,
    conf: ModelConf,
    scenario: Scenario,
    ix: int,
    outcome: str,
    error: str,
    *,
    gate: dict | None = None,
) -> K2TrialArtefact:
    now = deps.clock.time()
    art = K2TrialArtefact(
        run_id=deps.run_id,
        llm_name=conf.name,
        llm_model_id=conf.api_id,
        scenario_id=scenario.id,
        trial_ix=ix,
        started_at=now,
        ended_at=now,
        fixture_started_at=now,
        fixture_ready_at=0.0,
        outcome=outcome,
        final_answer="",
        rounds_used=0,
        finish_reason=None,
        usage_in_tokens=0,
        usage_out_tokens=0,
        wall_clock_seconds=0.0,
        tool_calls=(),
        oracle_mcp_pass=None,
        oracle_federation_pass=None,
        oracle_diagnosis="",
        error=redact(error),
        trial_id=make_trial_id(deps.run_id, conf.name, scenario.id, ix),
        scenario_title=scenario.title,
        tier=scenario.tier,
        space=conf.space,
        fixture_error=redact(error) if outcome == "RESET_FAIL" else None,
        federation_gate=gate,
        split_text_and_calls=conf.split_text_and_calls,
        site_labels=deps.labels_by_space.get(conf.space),
        small_model_gates=gates_on(conf, deps.server),
        delete_protection=deps.cfg.delete_protection,
        **_offer_record(deps, scenario),
    )
    write_trial(art, deps.run_dir)
    return art


__all__ = ["RunDeps", "make_trial_id", "run_sweep", "run_trial", "time", "trial_dir_name"]
