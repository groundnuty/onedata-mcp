"""The federation gate: a trial starts only on a usable federation, and one during which a
provider restarted is not scored (design/10, "A degraded federation").

The federation of a panel run may live on a shared host, where a load guard stops its containers
whenever the host is busy. A trial started then fails at once (`connection_error` while the fixture
is built: RESET_FAIL), and so does every later one: a night's batch is a heap of failures that say
nothing about the tools. The gate stands before each trial's fixture, and again before the agent
starts: it asks the federation (one cheap request to each service, `FedApi.ping`), and when that
fails it WAITS. A trial already running when the federation dies keeps its usual handling (a
RESET_FAIL or an error of its own); the next one waits here.

That is the whole of the plain gate, polled every `POLL_S` for at most `[run] federation_wait_s`.
Two options ask more of the federation; with either, the gate polls every `GATE_POLL_S` for at
most `[run] gate_wait_s`:

- a load limit (`--max-load5`): wait while the host's 5-minute load is above it;
- the containers (`--federation-gate`, the validation federation alone): both providers'
  containers run, and each provider's `qos_traverse` slot counter is below its limit, or at it
  with tasks ongoing. A counter pinned with nothing ongoing keeps every new QoS requirement
  pending while everything still answers (Onedata finding 28), and a restart pins it; a counter
  that cannot be read is not usable either. The probe is batch 7's (`benchmark/valfed`, two
  `docker exec` per provider), so it is made at most once per `PROBE_EVERY_S`, unless a
  container's start time changed since the last one; `docker inspect` is cheap and is made at
  every poll. The same start times, read again when a trial's record is written, say whether a
  provider restarted during the trial (`check_end`).

One gate serves every config of a run. A look that finds the federation usable takes no lock, so
configs never queue behind each other's looks, and one outage is one wait: the first trial to find
the federation unusable starts the clock and polls; the others queue behind it and, once it is
back, each asks once and goes on. When the wait runs out, the one that waited gets
`FederationWaitTimeout`, and so does every trial that asks while the federation is still unusable
(the clock is the outage's, not the trial's), so a federation that never returns costs one maximum
wait, not one per remaining trial. The first probe that succeeds ends the outage.

What a trial saw of all this is its record's `federation_gate` (`GateReport`).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol
from urllib.parse import urlparse

from benchmark.k2val.clock import Clock
from benchmark.k2val.config import LOCAL_HOSTS, FederationConf, RunLimits
from benchmark.k2val.federation import FederationUnreachable
from benchmark.k2val.secrets import say
from benchmark.valfed import valfed

POLL_S = 60.0  # the plain gate
GATE_POLL_S = 15.0  # with a load limit or the containers
PROBE_EVERY_S = 60.0

# what makes the federation unusable
UNREACHABLE, LOAD, CONTAINERS, COUNTER = "unreachable", "load", "containers", "counter"
# what a failed or unreadable Docker call can raise
DOCKER_ERRORS = (
    OSError,
    subprocess.SubprocessError,
    valfed.ValfedError,
    ValueError,
    LookupError,
)


class Pingable(Protocol):
    async def ping(self) -> None: ...


class Containers(Protocol):
    def states(self) -> dict[str, dict]:
        """Each provider's container: {"cid", "running", "started_at"}."""
        ...

    def counters(self, states: dict[str, dict]) -> list[valfed.PoolState]: ...


class ValidationContainers:
    """The validation federation's provider containers, through the Docker CLI as
    `benchmark/valfed` uses it, found by their Compose project's label. Every call blocks."""

    def states(self) -> dict[str, dict]:
        found = valfed.provider_containers()
        out: dict[str, dict] = {}
        for provider in valfed.layout()["providers"]:
            cid = found.get(provider)
            state = valfed.inspect(cid)["State"] if cid else {}
            out[provider] = {
                "cid": cid,
                "running": state.get("Status") == "running",
                "started_at": state.get("StartedAt"),
            }
        return out

    def counters(self, states: dict[str, dict]) -> list[valfed.PoolState]:
        return [valfed.probe_pool(s["cid"], provider) for provider, s in states.items()]


def host_load5() -> float:
    return os.getloadavg()[1]


def usable(counter: valfed.PoolState) -> bool:
    """Below its limit, or at it with tasks ongoing. One that was not read is not usable."""
    return not counter.problem and (not counter.at_limit or bool(counter.listed_ongoing))


def validation_federation_problem(fed: FederationConf) -> str | None:
    """Why the config's federation is not the validation one (`benchmark/valfed/layout.toml`: its
    provider names, published on the loopback at its ports), or None. The containers the gate
    reads are that federation's, so they say nothing about any other."""
    layout, roles = valfed.layout(), valfed.roles()
    expected = {
        "onezone": (fed.onezone_host, layout["zone"]["port"], None, None),
        "local": (fed.local.host, None, fed.local.name, roles["local"]),
        "owner": (fed.owner.host, None, fed.owner.name, roles["owner"]),
    }
    for table, (url, port, name, provider) in expected.items():
        if name != provider:
            return f"federation.{table}.name is {name!r}, not {provider!r}"
        port = port or layout["providers"][provider]["port"]
        parsed = urlparse(url)
        if parsed.hostname not in LOCAL_HOSTS or parsed.port != port:
            return f"federation.{table}.host is not on the loopback at port {port}"
    return None


class FederationWaitTimeout(RuntimeError):
    """The federation stayed unusable for the whole wait. The message is the RESET_FAIL reason:
    it begins `federation unreachable for N s`, or `federation not usable for N s` when it
    answers."""

    def __init__(self, waited_s: float, last: str, kind: str = UNREACHABLE) -> None:
        state = "unreachable" if kind == UNREACHABLE else "not usable"
        super().__init__(f"federation {state} for {waited_s:.0f} s (last probe: {last})")
        self.waited_s = waited_s
        self.last = last


@dataclass
class GateReport:
    """One trial's `federation_gate` record."""

    counter_probe: bool = False
    max_load5: float | None = None
    # {"before": "fixture" | "agent", "seconds", "reason"}, one per reason waited for
    waits: list[dict] = field(default_factory=list)
    # "fixture" | "agent" -> the counters as last read there (`read_at`: the probe's time)
    counters: dict[str, list[dict]] = field(default_factory=dict)
    # provider -> {"running", "started_at"}, when the trial started and when it was recorded
    start: dict[str, dict] = field(default_factory=dict)
    end: dict[str, dict] = field(default_factory=dict)
    restarted: str | None = None  # why the trial did not stay on the federation it started on

    def waited(self, before: str, seconds: float, reason: str) -> None:
        self.waits.append({"before": before, "seconds": seconds, "reason": reason})

    def to_json(self) -> dict[str, Any]:
        return {
            "counter_probe": self.counter_probe,
            "max_load5": self.max_load5,
            "waits": list(self.waits),
            "counters": dict(self.counters),
            "containers": {"start": dict(self.start), "end": dict(self.end)},
            "restarted": self.restarted,
        }


def _public(states: dict[str, dict]) -> dict[str, dict]:
    return {p: {"running": s["running"], "started_at": s["started_at"]} for p, s in states.items()}


def restart_between(start: dict[str, dict], now: dict[str, dict]) -> str | None:
    """Why the containers `now` are not those that ran since `start`, or None."""
    problems = []
    for provider, was in start.items():
        state = now.get(provider) or {}
        if not state.get("running") or not was.get("running"):
            problems.append(f"{provider} is not running")
        elif state["started_at"] != was["started_at"]:
            problems.append(
                f"{provider} restarted (started {was['started_at']}, then {state['started_at']})"
            )
    return "; ".join(problems) or None


@dataclass(frozen=True)
class _Reading:
    """One look at the federation: `kind` None when it is usable."""

    kind: str | None = None
    reason: str = ""
    states: dict[str, dict] | None = None
    counters: list[dict] | None = None


class FederationGate:
    def __init__(
        self,
        fed: Pingable,
        clock: Clock,
        *,
        wait_s: float,
        poll_s: float = POLL_S,
        containers: Containers | None = None,
        max_load5: float | None = None,
        load5: Callable[[], float] = host_load5,
    ) -> None:
        self.fed = fed
        self.clock = clock
        self.wait_s = wait_s
        self.poll_s = poll_s
        self.containers = containers
        self.max_load5 = max_load5
        self.load5 = load5
        self._lock = asyncio.Lock()  # held through an outage, never by a look that passes
        self._probe_lock = asyncio.Lock()  # one probe at a time, whoever asks
        # when the current outage was first seen; None while the federation is usable
        self._down_since: float | None = None
        # polls slept through by any caller: one that queued across some waited too
        self._polls = 0
        # the last probe of the counters: (the containers' start times, when, what was read)
        self._probe: tuple[tuple, float, list[dict]] | None = None

    def report(self) -> GateReport:
        """A trial's record, to be filled by `wait` and `check_end`."""
        return GateReport(counter_probe=self.containers is not None, max_load5=self.max_load5)

    async def _counters(self, states: dict[str, dict]) -> list[dict]:
        """The counters, probed again only after PROBE_EVERY_S or a changed container."""
        assert self.containers is not None
        starts = tuple((p, s["cid"], s["started_at"]) for p, s in states.items())
        async with self._probe_lock:
            now, last = self.clock.time(), self._probe
            if last is None or last[0] != starts or now - last[1] >= PROBE_EVERY_S:
                read = await asyncio.to_thread(self.containers.counters, states)
                rows = [
                    {**asdict(c), "usable": usable(c), "line": c.line(), "read_at": now}
                    for c in read
                ]
                self._probe = (starts, now, rows)
            return self._probe[2]

    async def _read(self) -> _Reading:
        """The cheapest question first: no request while the host is over its load, and no Docker
        call while the federation does not answer."""
        if self.max_load5 is not None:
            load = self.load5()
            if load > self.max_load5:
                return _Reading(LOAD, f"host 5-minute load {load:.2f} above {self.max_load5:g}")
        try:
            await self.fed.ping()
        except FederationUnreachable as e:
            return _Reading(UNREACHABLE, str(e))
        if self.containers is None:
            return _Reading()
        try:
            states = await asyncio.to_thread(self.containers.states)
            if down := [p for p, s in states.items() if not s["running"]]:
                return _Reading(CONTAINERS, f"not running: {', '.join(down)}", states)
            counters = await self._counters(states)
        except DOCKER_ERRORS as e:
            return _Reading(CONTAINERS, f"containers not read ({type(e).__name__})")
        if bad := [c["line"] for c in counters if not c["usable"]]:
            return _Reading(COUNTER, "; ".join(bad), states, counters)
        return _Reading(states=states, counters=counters)

    def _resumed(self) -> None:
        """The federation is usable: the outage, if there was one, is over."""
        if self._down_since is not None:
            say(f"[k2val] federation resumed after {self.clock.time() - self._down_since:.0f} s")
            self._down_since = None

    def _passed(self, report: GateReport, before: str, reading: _Reading) -> None:
        """A trial goes on: its record gets what was read, and whether a provider restarted
        since it started."""
        if reading.counters is not None:
            report.counters[before] = reading.counters
        if reading.states is None:
            return
        if not report.start:
            report.start = _public(reading.states)
        else:
            report.restarted = report.restarted or restart_between(report.start, reading.states)

    async def wait(self, report: GateReport | None = None, *, before: str = "fixture") -> None:
        """Return when the federation is usable; raise FederationWaitTimeout when it has not
        been for `wait_s`. `report` gets the waits and the readings, whichever way it ends."""
        report = self.report() if report is None else report
        asked, polls = self.clock.time(), self._polls
        reading: _Reading | None = None
        if self._down_since is None:  # no outage under way: look without queueing behind anyone
            reading = await self._read()
            if reading.kind is None:
                self._passed(report, before, reading)
                return
        async with self._lock:
            if self._polls != polls:
                report.waited(before, self.clock.time() - asked, "behind another trial's wait")
            if reading is None or self._polls != polls:
                reading = await self._read()
            if reading.kind is None:
                self._resumed()
                self._passed(report, before, reading)
                return
            if self._down_since is None:
                self._down_since = self.clock.time()
                if self.wait_s > 0:
                    if reading.kind == UNREACHABLE:
                        say("[k2val] federation unreachable; waiting")
                    else:
                        say(f"[k2val] federation not usable; waiting: {reading.reason}")
            kind, reason, since = reading.kind, reading.reason, self.clock.time()
            while True:
                waited = self.clock.time() - self._down_since
                if waited >= self.wait_s:
                    report.waited(before, self.clock.time() - since, reason)
                    if reading.counters is not None:
                        report.counters[before] = reading.counters
                    raise FederationWaitTimeout(waited, reading.reason, reading.kind)
                await self.clock.sleep(min(self.poll_s, self.wait_s - waited))
                self._polls += 1
                reading = await self._read()
                if reading.kind != kind:
                    report.waited(before, self.clock.time() - since, reason)
                    if reading.kind is None:
                        self._resumed()
                        self._passed(report, before, reading)
                        return
                    say(f"[k2val] federation still not usable: {reading.reason}")
                    kind, reason, since = reading.kind, reading.reason, self.clock.time()

    async def check_end(self, report: GateReport) -> str | None:
        """Why the trial's federation was not the one it started on, or None: the containers
        read once more. Containers that cannot be read show nothing, so they count against the
        trial. Nothing is read for a trial that never passed the gate, or without containers."""
        if self.containers is None or not report.start:
            return report.restarted
        try:
            states = await asyncio.to_thread(self.containers.states)
        except DOCKER_ERRORS as e:
            why = f"the containers could not be read at the trial's end ({type(e).__name__})"
        else:
            report.end = _public(states)
            why = restart_between(report.start, states)
        report.restarted = report.restarted or why
        return report.restarted


def run_gate(
    fed: Pingable,
    clock: Clock,
    limits: RunLimits,
    *,
    federation_gate: bool = False,
    max_load5: float | None = None,
    load5: Callable[[], float] = host_load5,
) -> FederationGate:
    """The one gate of a run: the plain one, or with a load limit or the containers."""
    asks_more = federation_gate or max_load5 is not None
    return FederationGate(
        fed,
        clock,
        wait_s=limits.gate_wait_s if asks_more else limits.federation_wait_s,
        poll_s=GATE_POLL_S if asks_more else POLL_S,
        containers=ValidationContainers() if federation_gate else None,
        max_load5=max_load5,
        load5=load5,
    )
