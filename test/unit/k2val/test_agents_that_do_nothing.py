"""No scenario of the panel may be passed by an agent that calls nothing (design/53): one that
answers with an empty line, one that says "done". An agent that did nothing passed 38 % of the
airline tasks of tau-bench. Every scenario of this repository, on the fake federation; `make k2val
K2VAL_MODELS=<fake configs>` runs the same two on a real one."""

from __future__ import annotations

from dataclasses import replace

import pytest

from benchmark.k2val.federation import FedApi, provider_config, zone_config
from benchmark.k2val.runner import run_trial
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.k2val.tasks.scripted import ScriptedAdapter
from test.unit.k2val.conftest import TOKEN_LOCAL, TOKEN_OWNER
from test.unit.k2val.fakefed import LOCAL_HOST, OWNER_HOST, ZONE_HOST
from test.unit.k2val.task_support import fake_conf, one_tls_context
from test.unit.k2val.test_runner import make_deps
from test.unit.k2val.whole_ids import whole_id_of

OURS = [sid for sid, s in SCENARIOS.items() if s.task is None]


@pytest.mark.asyncio
@pytest.mark.parametrize("agent", ["nothing", "done"])
@pytest.mark.parametrize("sid", OURS)
async def test_it_fails(cfg, fed, clock, tmp_path, tools_app, monkeypatch, sid, agent) -> None:
    one_tls_context(monkeypatch)
    make = fed.new_id
    fed.new_id = lambda prefix: whole_id_of(make(prefix))  # ids as 25.0 writes them
    fed.list_spaces = True
    api = FedApi(  # with the zone, which D1 and D6 read the user's spaces from
        provider_config(LOCAL_HOST, TOKEN_LOCAL, insecure_tls=False),
        provider_config(OWNER_HOST, TOKEN_OWNER, insecure_tls=False),
        zone=zone_config(ZONE_HOST, TOKEN_LOCAL, insecure_tls=False),
        clock=clock,
        poll_s=1.0,
    )
    deps = make_deps(cfg, api, clock, tmp_path, None, app=tools_app)
    deps = replace(deps, adapter_factory=lambda conf, on_cost: ScriptedAdapter(conf))
    got = await run_trial(deps, fake_conf(agent), SCENARIOS[sid], 0)
    assert got.outcome == "FAIL", (got.error, got.oracle_diagnosis)
