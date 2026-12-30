"""Helpers of the tests of the tasks with a declared end state (design/53)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from benchmark.k2val import oracles, protection, reading, rubrics, scenarios
from benchmark.k2val.config import ModelConf
from benchmark.k2val.offer import with_own_sets
from benchmark.k2val.tasks import registry
from benchmark.k2val.tasks import verdict as task_verdict
from benchmark.k2val.tasks.scripted import ScriptedAdapter
from test.unit.k2val.test_runner import make_deps

EXAMPLES = Path(__file__).parent / "extra_example"


def one_tls_context(monkeypatch) -> None:
    """Every request of the server makes a client, and every client a TLS context (some 15 ms and
    a megabyte). A task's trial makes thousands of requests: here they share one."""
    import httpx._transports.default as transport

    made: dict[str, object] = {}
    real = transport.create_ssl_context

    def shared(*args, **kwargs):
        key = repr((args, sorted(kwargs.items())))
        if key not in made:
            made[key] = real(*args, **kwargs)
        return made[key]

    monkeypatch.setattr(transport, "create_ssl_context", shared)


def add_task(monkeypatch, task):
    """The task in every registry, for one test (a run loads it at import)."""
    monkeypatch.setitem(registry.TASKS, task.id, task)
    monkeypatch.setitem(scenarios.SCENARIOS, task.id, scenarios.scenario_of(task))
    monkeypatch.setitem(oracles.ORACLES, task.id, task_verdict.verify_task)
    monkeypatch.setitem(rubrics.ANSWER_SPECS, task.id, task.answer)
    monkeypatch.setitem(reading.READERS, task.id, lambda a, w: task_verdict.read(task.id, a, w))
    monkeypatch.setitem(reading._RIGHT, task.id, None)
    return scenarios.SCENARIOS[task.id]


def fake_conf(agent: str = "solution", space: str = "k2val-glm") -> ModelConf:
    return ModelConf(name=f"fake-{agent}", backend="fake", api_id=agent, space=space)


def own_server(level: str | None = None) -> SimpleNamespace:
    """What `offer.take_default_list` reads of a config: this code's server, at this level of
    delete protection, or at its default."""
    return SimpleNamespace(server=None, delete_protection=level or protection.own_default())


def at_level(monkeypatch, level: str) -> str:
    """The server that this process builds NEXT is at this level of delete protection: a server
    reads it when its tools are registered, so call this before `build_app`."""
    monkeypatch.setenv(protection.PROTECTION_ENV, level)
    return level


def solve_deps(cfg, api, clock, tmp_path, app, some, *, default_list=None, level=None):
    """A run's dependencies with scripted agents, for tasks with their own sets, or for the whole
    list; the surfaces are checked as in a run. `level`: the app's (`at_level`)."""
    from benchmark.k2val.surfaces import recorded_at

    cfg = replace(cfg, default_list=default_list, delete_protection=level)
    if default_list is None:
        cfg = with_own_sets(cfg, some)
    deps = make_deps(cfg, api, clock, tmp_path, None, app=app, surfaces=recorded_at(level))
    return replace(deps, adapter_factory=lambda conf, on_cost: ScriptedAdapter(conf))
