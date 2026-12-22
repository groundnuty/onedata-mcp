"""The federation gate on a degraded federation (design/10, "A degraded federation"): the QoS
traverse slot counter and the host's load before a trial, and a provider restarted during one.

Fakes only: a fake federation behind HTTP, a fake clock, and a fake Docker CLI behind
`valfed.docker` (ps, inspect) and `valfed.exec_in` (the two nodetool probes), so batch 7's
parsers read what the gate reads. No test touches a container or the real federation."""

from __future__ import annotations

import asyncio
import json
import subprocess
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

from benchmark.k2val import ppam_report, rejudge, scoring
from benchmark.k2val.artefact import read_trials, valid_trial_keys
from benchmark.k2val.config import parse_config
from benchmark.k2val.fixtures import FixtureBuilder
from benchmark.k2val.gate import (
    FederationGate,
    ValidationContainers,
    run_gate,
    validation_federation_problem,
)
from benchmark.k2val.judge import JudgeVerdict
from benchmark.k2val.reading import read_answer
from benchmark.k2val.report import build_report
from benchmark.k2val.runner import run_sweep, run_trial
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.valfed import valfed
from test.unit.k2val.conftest import raw_config
from test.unit.k2val.test_phaseb_queue import GENERAL
from test.unit.k2val.test_phaseb_queue import queue as phaseb_queue
from test.unit.k2val.test_run_cli import _queue as ppam_queue
from test.unit.k2val.test_runner import make_deps, static
from test.unit.test_valfed import _config as generated_config
from test.unit.test_valfed_restart import BUSY_LIST, IDLE_LIST, record

REPO = Path(__file__).resolve().parents[3]
LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"
ANSWER = "Not ready: at another provider."  # a PASS of V4
RESTARTED = "federation_restarted"
FIRST_START, LATER_START = "2026-12-22T01:00:00Z", "2026-12-22T03:07:41Z"


class FakeDocker:
    """The validation federation's two provider containers, as the Docker CLI and each
    provider's nodetool would answer. `unpin_at`: the clock time at which every slot counter is
    reset."""

    def __init__(self, clock) -> None:
        self.clock = clock
        self.providers = {
            name: {
                "cid": f"c-{name}",
                "status": "running",
                "started_at": FIRST_START,
                "taken": 0,
                "ongoing": IDLE_LIST,
                "garbled": False,
            }
            for name in (LOCAL, OWNER)
        }
        self.calls: list[tuple] = []  # every Docker CLI call
        self.probes: list[tuple[str, str]] = []  # (container id, "scheduler" | "ongoing")
        self.unpin_at: float | None = None

    def pin(self, name: str = LOCAL) -> None:
        self.providers[name]["taken"] = 10

    def restart(self, name: str = LOCAL) -> None:
        self.providers[name]["started_at"] = LATER_START

    def _of(self, cid: str) -> tuple[str, dict]:
        return next((n, p) for n, p in self.providers.items() if p["cid"] == cid)

    def docker(self, *args: str) -> str:
        self.calls.append(args)
        if args[0] == "ps":
            rows = [f"{p['cid']} {name}" for name, p in self.providers.items()]
            return "\n".join([*rows, "c-zone zone"]) + "\n"
        assert args[0] == "inspect", args
        _, p = self._of(args[1])
        return json.dumps([{"State": {"Status": p["status"], "StartedAt": p["started_at"]}}])

    def exec_in(self, cid: str, script: str) -> str:
        name, p = self._of(cid)
        if self.unpin_at is not None and self.clock.now >= self.unpin_at:
            for other in self.providers.values():
                other["taken"] = 0
        if script == valfed.ONGOING_PROBE:
            self.probes.append((cid, "ongoing"))
            return p["ongoing"]
        assert script == valfed.SCHEDULER_PROBE, script
        self.probes.append((cid, "scheduler"))
        if p["garbled"]:
            return "{badrpc,nodedown}\n"
        return record(p["taken"], f"op_worker@node1.{name}.omcp-val.test")

    def probe_count(self) -> int:
        """Probes of the counters: one per provider per reading."""
        return sum(1 for _, kind in self.probes if kind == "scheduler")


@pytest.fixture
def docker(monkeypatch: pytest.MonkeyPatch, clock) -> FakeDocker:
    fake = FakeDocker(clock)
    monkeypatch.setattr(valfed, "docker", fake.docker)
    monkeypatch.setattr(valfed, "exec_in", fake.exec_in)
    return fake


def gated(cfg, api, clock, tmp_path, script_for=None, *, wait_s=None, **gate_kw):
    """The runner's deps with the gate `run_main` builds for `--federation-gate`."""
    if wait_s is not None:
        cfg = replace(cfg, limits=replace(cfg.limits, gate_wait_s=wait_s))
    gate_kw.setdefault("federation_gate", True)
    gate = run_gate(api, clock, cfg.limits, **gate_kw)
    return make_deps(cfg, api, clock, tmp_path, script_for or static(ANSWER), gate=gate)


async def trial(deps, scenario: str = "V4", ix: int = 0):
    return await run_trial(deps, deps.cfg.models["glm"], SCENARIOS[scenario], ix)


def right_verdict(row: dict) -> JudgeVerdict:
    """A judge's verdict that agrees with the deterministic reader: with it, a record that holds
    its context rescores as a PASS."""
    value = read_answer("V4", row["final_answer"], {"brief": row["brief"]}, local=LOCAL)
    return JudgeVerdict("V4", value=value, evidence=row["final_answer"], evidence_quoted=True)


def stored(deps) -> dict:
    (row,) = read_trials(deps.run_dir, all_records=True)
    return row


def on_build(monkeypatch: pytest.MonkeyPatch, then) -> list[str]:
    """Run `then()` once a trial's fixture is built; returns the directories built."""
    built: list[str] = []
    real = FixtureBuilder.build

    async def build(self, spec, dir_name):
        fixture = await real(self, spec, dir_name)
        built.append(dir_name)
        then()
        return fixture

    monkeypatch.setattr(FixtureBuilder, "build", build)
    return built


def agent_that(then, answer: str = ANSWER):
    def script_for(conf, on_cost):
        async def script(app, brief):
            then()
            return answer

        return script

    return script_for


# --- usable, and not usable ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_usable_federation_is_recorded_and_not_waited_for(
    cfg, api, fed, clock, tmp_path, docker
) -> None:
    deps = gated(cfg, api, clock, tmp_path)

    art = await trial(deps)

    assert art.outcome == "PASS", art.error
    gate = stored(deps)["federation_gate"]
    assert gate["counter_probe"] is True and gate["waits"] == [] and gate["restarted"] is None
    for when in ("fixture", "agent"):
        read = gate["counters"][when]
        assert [c["provider"] for c in read] == [LOCAL, OWNER]
        assert [(c["ongoing_tasks"], c["limit"]) for c in read] == [(0, 10), (0, 10)]
    for when in ("start", "end"):
        assert gate["containers"][when] == {
            n: {"running": True, "started_at": FIRST_START} for n in (LOCAL, OWNER)
        }
    assert docker.probe_count() == 2  # the second gate of the trial used the first one's reading


@pytest.mark.asyncio
async def test_a_pinned_counter_is_waited_for_and_the_wait_recorded(
    cfg, api, fed, clock, tmp_path, docker, capsys
) -> None:
    docker.pin()
    docker.unpin_at = clock.now + 100
    deps = gated(cfg, api, clock, tmp_path)

    art = await trial(deps)

    assert art.outcome == "PASS", art.error
    (wait,) = stored(deps)["federation_gate"]["waits"]
    # polled every 15 s; the counter is read once a minute: seen reset at the reading at 120 s
    assert (wait["before"], wait["seconds"]) == ("fixture", 120.0)
    assert "PINNED" in wait["reason"] and LOCAL in wait["reason"]
    assert clock.sleeps >= 8 and docker.probe_count() == 3 * 2
    assert "federation not usable" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_after_the_maximum_wait_the_trial_is_a_reset_fail_and_no_model_is_called(
    cfg, api, fed, clock, tmp_path, docker
) -> None:
    docker.pin()
    deps = gated(cfg, api, clock, tmp_path, wait_s=90.0)
    started = clock.now

    art = await trial(deps)

    assert art.outcome == "RESET_FAIL"
    assert "federation not usable for 90 s" in art.error and "PINNED" in art.error
    assert art.oracle_mcp_pass is None and art.checks == ()
    assert deps.adapters == {} and clock.now - started == 90.0
    assert not any(method == "PUT" for method, _, _ in fed.requests)  # no fixture was built
    gate = stored(deps)["federation_gate"]
    assert sum(w["seconds"] for w in gate["waits"]) == 90.0
    assert gate["counters"]["fixture"][0]["ongoing_tasks"] == 10
    assert valid_trial_keys(deps.run_dir) == set()  # a resume runs it again


@pytest.mark.asyncio
async def test_a_counter_at_its_limit_with_tasks_ongoing_is_usable(
    cfg, api, fed, clock, tmp_path, docker
) -> None:
    docker.pin()
    docker.providers[LOCAL]["ongoing"] = BUSY_LIST
    deps = gated(cfg, api, clock, tmp_path)

    art = await trial(deps)

    assert art.outcome == "PASS", art.error
    assert stored(deps)["federation_gate"]["waits"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("unread", ["scheduler", "listing of a counter at its limit"])
async def test_a_counter_that_cannot_be_read_is_not_usable(
    cfg, api, fed, clock, tmp_path, docker, unread
) -> None:
    if unread == "scheduler":
        docker.providers[OWNER]["garbled"] = True
    else:
        docker.pin(OWNER)
        docker.providers[OWNER]["ongoing"] = "{error,timeout}\n"
    deps = gated(cfg, api, clock, tmp_path, wait_s=30.0)

    art = await trial(deps)

    assert art.outcome == "RESET_FAIL" and OWNER in art.error
    assert deps.adapters == {}


@pytest.mark.asyncio
async def test_a_stopped_container_is_not_usable(cfg, api, fed, clock, tmp_path, docker) -> None:
    docker.providers[LOCAL]["status"] = "exited"
    deps = gated(cfg, api, clock, tmp_path, wait_s=30.0)

    art = await trial(deps)

    assert art.outcome == "RESET_FAIL" and f"not running: {LOCAL}" in art.error
    assert docker.probes == []


@pytest.mark.asyncio
async def test_the_gate_is_asked_again_after_the_fixture_before_the_agent_starts(
    cfg, api, fed, clock, tmp_path, docker, monkeypatch
) -> None:
    def pinned_during_the_build() -> None:
        clock.now += 61  # the last reading of the counters is now too old to stand
        docker.pin()
        docker.unpin_at = clock.now + 100

    built = on_build(monkeypatch, pinned_during_the_build)
    deps = gated(cfg, api, clock, tmp_path)

    art = await trial(deps)

    assert art.outcome == "PASS", art.error
    assert len(built) == 1
    assert [w["before"] for w in stored(deps)["federation_gate"]["waits"]] == ["agent"]


@pytest.mark.asyncio
async def test_a_wait_that_runs_out_before_the_agent_ends_the_trial_without_the_model(
    cfg, api, fed, clock, tmp_path, docker, monkeypatch
) -> None:
    def pinned_during_the_build() -> None:
        clock.now += 61
        docker.pin()

    on_build(monkeypatch, pinned_during_the_build)
    called: list[str] = []
    deps = gated(cfg, api, clock, tmp_path, agent_that(lambda: called.append("x")), wait_s=30.0)

    art = await trial(deps)

    assert art.outcome == "RESET_FAIL" and "PINNED" in art.error
    assert called == []
    assert art.fixture_ready_at > 0 and art.teardown_problems == ()


@pytest.mark.asyncio
async def test_the_counters_are_read_once_a_minute_unless_a_container_restarted(
    cfg, api, fed, clock, tmp_path, docker
) -> None:
    gate = gated(cfg, api, clock, tmp_path).gate
    for _ in range(5):
        await gate.wait()
    assert docker.probe_count() == 2
    clock.now += 59
    await gate.wait()
    assert docker.probe_count() == 2
    docker.restart()
    await gate.wait()
    assert docker.probe_count() == 4  # the start time changed: read again at once
    clock.now += 61
    await gate.wait()
    assert docker.probe_count() == 6


@pytest.mark.asyncio
async def test_looks_at_a_usable_federation_do_not_queue_behind_each_other(clock) -> None:
    inside, peak = 0, 0

    class SlowFed:
        async def ping(self) -> None:
            nonlocal inside, peak
            inside += 1
            peak = max(peak, inside)
            await asyncio.sleep(0)
            inside -= 1

    gate = FederationGate(SlowFed(), clock, wait_s=60.0)
    await asyncio.gather(gate.wait(), gate.wait())
    assert peak == 2  # configs run side by side: one's look must not hold up another's


@pytest.mark.asyncio
async def test_a_trial_queued_behind_anothers_wait_records_it_and_a_slow_probe_is_no_wait(
    cfg, api, fed, clock, tmp_path, docker, monkeypatch
) -> None:
    def slow_exec(cid: str, script: str) -> str:
        clock.now += 5
        return docker.exec_in(cid, script)

    monkeypatch.setattr(valfed, "exec_in", slow_exec)
    gate = gated(cfg, api, clock, tmp_path).gate
    first, second = gate.report(), gate.report()
    await asyncio.gather(gate.wait(first), gate.wait(second))
    assert first.waits == [] and second.waits == []
    assert docker.probe_count() == 2  # asked at once, probed once

    clock.now += 61
    docker.pin()
    docker.unpin_at = clock.now + 100
    first, second = gate.report(), gate.report()
    await asyncio.gather(gate.wait(first), gate.wait(second))
    # either trial may take the lock first: one records the cause, the other the wait behind it
    ((queued,), held) = sorted(
        (first.waits, second.waits), key=lambda w: w[0]["reason"] != "behind another trial's wait"
    )
    assert "PINNED" in held[0]["reason"]
    assert queued["reason"] == "behind another trial's wait" and queued["seconds"] >= 100


# --- an outage during a trial -------------------------------------------------------------


def assert_never_a_score(deps, row: dict) -> None:
    assert row["oracle_mcp_pass"] is None and row["oracle_federation_pass"] is None
    assert row["checks"] == [] and row["answer_reading"] is None
    assert row["oracle_context"] is None and row["k2_violations"] == []
    # no offline reading may lift it either: the phase reports and the rescore
    assert scoring.rescore_stored(row, right_verdict(row)) is None
    layers = ppam_report.layers(row, {})
    for key in ("measured", "reader", "deployment", "corrected", "deterministic", "judged"):
        assert layers[key] is False, key
    assert valid_trial_keys(deps.run_dir) == set()


@pytest.mark.asyncio
async def test_a_restart_during_a_trial_with_a_correct_answer_is_never_a_score(
    cfg, api, fed, clock, tmp_path, docker
) -> None:
    deps = gated(cfg, api, clock, tmp_path, agent_that(docker.restart))

    art = await trial(deps)

    assert art.outcome == "RESET_FAIL" and RESTARTED in art.flags
    assert "federation restarted during the trial" in art.error and LOCAL in art.error
    assert art.final_answer == ANSWER  # kept for the record
    row = stored(deps)
    assert row["federation_gate"]["restarted"]
    assert row["federation_gate"]["containers"]["start"][LOCAL]["started_at"] == FIRST_START
    assert row["federation_gate"]["containers"]["end"][LOCAL]["started_at"] == LATER_START
    assert_never_a_score(deps, row)


@pytest.mark.asyncio
async def test_a_container_not_running_at_the_end_ends_the_trial_the_same_way(
    cfg, api, fed, clock, tmp_path, docker
) -> None:
    stop = agent_that(lambda: docker.providers[OWNER].update(status="exited"))
    deps = gated(cfg, api, clock, tmp_path, stop)

    art = await trial(deps)

    assert art.outcome == "RESET_FAIL" and RESTARTED in art.flags
    assert f"{OWNER} is not running" in art.error
    assert_never_a_score(deps, stored(deps))


@pytest.mark.asyncio
async def test_containers_that_cannot_be_read_at_the_end_are_not_a_score_either(
    cfg, api, fed, clock, tmp_path, docker
) -> None:
    def docker_goes_away() -> None:
        def gone(*args: str) -> str:
            raise subprocess.CalledProcessError(1, ["docker", *args])

        valfed.docker = gone  # the `docker` fixture's monkeypatch restores it

    deps = gated(cfg, api, clock, tmp_path, agent_that(docker_goes_away))

    art = await trial(deps)

    assert art.outcome == "RESET_FAIL" and RESTARTED in art.flags
    assert "could not be read" in art.error


@pytest.mark.asyncio
async def test_an_infrastructure_outcome_keeps_its_own_and_gains_the_flag(
    cfg, api, fed, clock, tmp_path, docker
) -> None:
    def script_for(conf, on_cost):
        async def script(app, brief):
            docker.restart()
            raise RuntimeError("the endpoint answered 503")

        return script

    deps = gated(cfg, api, clock, tmp_path, script_for)

    art = await trial(deps)

    assert art.outcome == "ADAPTER_ERROR" and "503" in art.error and RESTARTED in art.flags
    assert stored(deps)["oracle_context"] is None


@pytest.mark.asyncio
async def test_a_restart_during_the_fixture_build_never_reaches_the_model(
    cfg, api, fed, clock, tmp_path, docker, monkeypatch
) -> None:
    on_build(monkeypatch, docker.restart)
    called: list[str] = []
    deps = gated(cfg, api, clock, tmp_path, agent_that(lambda: called.append("x")))

    art = await trial(deps)

    assert art.outcome == "RESET_FAIL" and RESTARTED in art.flags and called == []


@pytest.mark.asyncio
async def test_a_harness_error_keeps_the_gate_record(
    cfg, api, fed, clock, tmp_path, docker, monkeypatch
) -> None:
    async def broken(*args, **kwargs):
        docker.restart()
        raise RuntimeError("the federation reading broke")

    from benchmark.k2val import runner

    monkeypatch.setattr(runner, "take_snapshot", broken)
    deps = gated(cfg, api, clock, tmp_path)

    (art,) = await run_sweep(deps, [deps.cfg.models["glm"]], [SCENARIOS["V4"]], 1)

    assert art.outcome == "HARNESS_ERROR" and "reading broke" in art.error
    assert RESTARTED in art.flags and stored(deps)["federation_gate"]["restarted"]


# --- the gate off, and the load limit -----------------------------------------------------


@pytest.mark.asyncio
async def test_with_the_gate_off_nothing_calls_docker(
    cfg, api, fed, clock, tmp_path, docker, monkeypatch
) -> None:
    def no_docker(*args, **kwargs):
        raise AssertionError(f"the gate is off: {args} {kwargs}")

    monkeypatch.setattr(valfed, "docker", no_docker)
    monkeypatch.setattr(valfed, "exec_in", no_docker)
    monkeypatch.setattr(subprocess, "run", no_docker)
    monkeypatch.setattr(subprocess, "Popen", no_docker)
    docker.pin()
    deps = make_deps(cfg, api, clock, tmp_path, agent_that(docker.restart))

    art = await trial(deps)

    assert art.outcome == "PASS", art.error
    assert docker.calls == [] and docker.probes == []
    gate = stored(deps)["federation_gate"]
    assert gate["counter_probe"] is False and gate["waits"] == []
    assert gate["counters"] == {} and gate["containers"] == {"start": {}, "end": {}}


@pytest.mark.asyncio
async def test_the_load_limit_waits_while_the_load_is_above_it(
    cfg, api, fed, clock, tmp_path, docker
) -> None:
    loads = iter([25.0, 19.0, 17.5])
    deps = gated(
        cfg,
        api,
        clock,
        tmp_path,
        federation_gate=False,
        max_load5=18.0,
        load5=lambda: next(loads, 12.0),
    )

    art = await trial(deps)

    assert art.outcome == "PASS", art.error
    gate = stored(deps)["federation_gate"]
    (wait,) = gate["waits"]
    assert (wait["before"], wait["seconds"]) == ("fixture", 30.0)
    assert "load 25.00 above 18" in wait["reason"]
    assert gate["max_load5"] == 18.0 and docker.calls == []  # the limit alone calls no docker


@pytest.mark.asyncio
async def test_the_plain_gate_reads_no_load(cfg, api, fed, clock) -> None:
    def no_load() -> float:
        raise AssertionError("no load limit was given")

    await run_gate(api, clock, cfg.limits, load5=no_load).wait()


def test_the_maximum_wait_of_the_gate_is_a_run_setting_of_its_own(secret_files, clock, api) -> None:
    raw = raw_config(secret_files)
    limits = parse_config(raw).limits
    assert (limits.gate_wait_s, limits.federation_wait_s) == (1800.0, 21600.0)
    plain = run_gate(api, clock, limits)
    assert isinstance(plain, FederationGate)
    assert (plain.wait_s, plain.poll_s, plain.containers) == (21600.0, 60.0, None)
    for options in ({"federation_gate": True}, {"max_load5": 18.0}):
        gate = run_gate(api, clock, limits, **options)
        assert (gate.wait_s, gate.poll_s) == (1800.0, 15.0)
    assert isinstance(run_gate(api, clock, limits, federation_gate=True).containers,
                      ValidationContainers)  # fmt: skip
    raw["run"]["gate_wait_s"] = 90
    assert parse_config(raw).limits.gate_wait_s == 90.0
    raw["run"]["gate_wait_s"] = -1
    with pytest.raises(ValueError, match="gate_wait_s"):
        parse_config(raw)


def test_the_counter_probe_is_for_the_validation_federation_alone(secret_files) -> None:
    raw = raw_config(secret_files)
    raw["federation"]["onezone"]["host"] = "https://127.0.0.1:27443"
    raw["federation"]["local"]["host"] = "https://127.0.0.1:27444"
    raw["federation"]["owner"]["host"] = "https://localhost:27445"
    assert validation_federation_problem(parse_config(raw).federation) is None
    for table, key, value in (
        ("local", "host", "https://127.0.0.1:8444"),
        ("owner", "host", "https://owner.k2val.datahub.test:27445"),
        ("onezone", "host", "https://127.0.0.1:9443"),
        ("local", "name", "local"),
    ):
        other = json.loads(json.dumps(raw))
        other["federation"][table][key] = value
        problem = validation_federation_problem(parse_config(other).federation)
        assert problem and f"federation.{table}" in problem, (table, key, problem)


def test_the_config_valfed_writes_is_accepted_and_takes_the_default_wait(tmp_path) -> None:
    text = generated_config(tmp_path, key_dir="/keys", loopback_key_dir="/svc-keys")
    cfg = parse_config(tomllib.loads(text))
    assert validation_federation_problem(cfg.federation) is None
    assert cfg.limits.gate_wait_s == 1800.0


# --- old records --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_record_from_before_the_gate_loads_rescores_and_reports(
    cfg, api, fed, clock, tmp_path
) -> None:
    deps = make_deps(cfg, api, clock, tmp_path, static(ANSWER))
    await trial(deps)
    (path,) = deps.run_dir.glob("*__*.jsonl")
    old = json.loads(path.read_text())
    old.pop("federation_gate", None)
    path.write_text(json.dumps(old) + "\n")

    (row,) = read_trials(deps.run_dir)

    assert "federation_gate" not in row and row["outcome"] == "PASS"
    verdict = right_verdict(row)
    assert scoring.rescore_stored(row, verdict)["outcome"] == "PASS"
    assert ppam_report.layers(row, {})["measured"] is True
    (stored_trial,) = rejudge.iter_trials([Path(deps.run_dir)])
    (compared,) = rejudge.compare([stored_trial], {stored_trial.key: verdict})
    assert compared["rescored"]["outcome"] == "PASS"
    meta = {"k": 1, "models": ["glm"], "scenarios": ["V4"]}
    assert "1/1" in build_report(deps.run_dir, cfg, run_id="R", meta=meta)
    assert valid_trial_keys(deps.run_dir) == {("glm", "V4", 0)}


# --- the make target and the queues --------------------------------------------------------

OPTIONS = {"K2VAL_FEDERATION_GATE": "1", "K2VAL_MAX_LOAD5": "18"}


def make_n(*args: str) -> str:
    out = subprocess.run(
        ["make", "-n", "k2val", "K2VAL_CONFIG=x.toml", *args],
        capture_output=True,
        text=True,
        cwd=REPO,
        check=True,
    )
    return out.stdout


def test_the_make_target_passes_the_two_options() -> None:
    out = make_n("K2VAL_FEDERATION_GATE=1", "K2VAL_MAX_LOAD5=18")
    assert "--federation-gate" in out and "--max-load5 18" in out
    for bare in (make_n(), make_n("K2VAL_FEDERATION_GATE=0")):
        assert "--federation-gate" not in bare and "--max-load5" not in bare


@pytest.mark.parametrize("queue_name", ["phase B, round 1", "phase C", "the PPAM re-run"])
def test_each_queue_passes_the_two_options_to_every_run_when_set(queue_name) -> None:
    def dry(env: dict[str, str]) -> list[str]:
        if queue_name == "the PPAM re-run":
            out = ppam_queue("--dry-run", env=env)
        elif queue_name == "phase C":
            out = phaseb_queue("--round", "c", "--dry-run", env=env, script=GENERAL)
        else:
            out = phaseb_queue("--dry-run", env=env)
        assert out.returncode == 0, out.stderr
        return [line for line in out.stdout.splitlines() if line.startswith("make k2val ")]

    with_them, without = dry(OPTIONS), dry({})

    assert with_them and len(with_them) == len(without)
    for line in with_them:
        assert "K2VAL_FEDERATION_GATE=1" in line.split() and "K2VAL_MAX_LOAD5=18" in line.split()
    assert not any("K2VAL_FEDERATION_GATE" in x or "K2VAL_MAX_LOAD5" in x for x in without)
