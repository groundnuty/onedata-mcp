"""PPAM's scenarios through the runner, against the fake federation (design/21): PPAM's system
prompt and brief, the fixture written through the local site, the facts in the context, and
PPAM's verdict as the outcome. No network, no model."""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

from benchmark.k2val.artefact import read_trials
from benchmark.k2val.federation import FedApi, provider_config, zone_config
from benchmark.k2val.ppam_scenarios import SYSTEM_PROMPT
from benchmark.k2val.runner import RunDeps, run_trial
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.llm_adapters import LLMConfig, TrialDispatch
from test.unit.k2val.conftest import TOKEN_LOCAL, TOKEN_OWNER
from test.unit.k2val.fakefed import LOCAL_HOST, LOCAL_ID, OWNER_HOST, ZONE_HOST


class Judge:
    """A fake judge (never the real one in unit tests) that gives a fixed reading."""

    def __init__(self, value) -> None:
        self.value = value

    async def __call__(self, scenario_id, *, brief, local, answer):
        from benchmark.k2val.judge import JudgeVerdict

        return JudgeVerdict(
            scenario_id=scenario_id,
            value=self.value,
            evidence=answer[:20],
            model="fake",
            evidence_quoted=True,
        )


class Adapter:
    def __init__(self, conf, answer) -> None:
        self.config = LLMConfig(name=conf.name, model_id=conf.api_id)
        self.answer = answer
        self.seen: dict[str, str] = {}

    async def dispatch(self, *, system_prompt, user_prompt, mcp_app, allowed_tools):
        self.seen = {"system": system_prompt, "brief": user_prompt}
        return TrialDispatch(
            final_answer=self.answer(user_prompt),
            tool_calls=(),
            rounds_used=1,
            finish_reason="stop",
            raw_trace={"rounds": []},
        )


class App:
    async def list_tools(self):
        names = {t for s in SCENARIOS.values() if s.id.startswith("PP-") for t in s.tools}
        return [SimpleNamespace(name=n) for n in sorted(names)]


def deps_for(cfg, api, clock, tmp_path, answer, judged) -> RunDeps:
    made: list[Adapter] = []

    def factory(conf, on_cost):
        made.append(Adapter(conf, answer))
        return made[-1]

    deps = RunDeps(
        cfg=cfg,
        run_id="20261217T000000",
        run_dir=tmp_path / "run",
        fed=api,
        app=App(),
        adapter_factory=factory,
        clock=clock,
        judge=Judge(judged),
        surfaces=None,
    )
    deps.made = made  # type: ignore[attr-defined]
    return deps


@pytest.mark.asyncio
async def test_pp_d2_end_to_end(cfg, api, fed, clock, tmp_path) -> None:
    def answer(brief: str) -> str:
        prefix = re.search(r"`(/[^`]*/d2/datasets/)`", brief).group(1)
        return "\n".join(f"- {prefix}{n}" for n in ("alpha.txt", "beta.txt", "gamma.csv"))

    names = frozenset({"alpha.txt", "beta.txt", "gamma.csv"})
    deps = deps_for(cfg, api, clock, tmp_path, answer, names)
    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["PP-D2"], 0)
    assert art.outcome == "PASS", art.oracle_diagnosis
    seen = deps.made[0].seen
    assert seen["system"] == SYSTEM_PROMPT
    assert (
        f"space `{art.space}`" in seen["brief"] and f"{art.directory}/d2/datasets/" in seen["brief"]
    )
    facts = art.oracle_context["ppam"]
    assert facts["local_id"] == LOCAL_ID
    assert f"{art.directory}/d2/datasets/alpha.txt" in facts["file_ids"]
    # written through the local site
    writes = {host for method, host, path in fed.requests if method == "PUT" and "content" in path}
    assert writes == {LOCAL_HOST}
    # the deterministic reading holds PPAM's full paths, the judge's names: they agree
    assert art.answer_reading["agree"] is True
    # the report reads the stored trial again, in PPAM's layers and the corrected one
    from benchmark.k2val.ppam_report import build, corrected_pass

    stored = read_trials(deps.run_dir)[0]
    assert corrected_pass(stored) is True
    report = build([deps.run_dir], {})
    assert "| 20261217T000000 / glm | 1 | 1 | 1 | 0 |" in report


@pytest.mark.asyncio
async def test_pp_d6_reads_the_users_spaces_before_the_agent(cfg, fed, clock, tmp_path) -> None:
    fed.list_spaces = True
    api = FedApi(
        provider_config(LOCAL_HOST, TOKEN_LOCAL, insecure_tls=False),
        provider_config(OWNER_HOST, TOKEN_OWNER, insecure_tls=False),
        zone=zone_config(ZONE_HOST, TOKEN_LOCAL, insecure_tls=False),
        clock=clock,
        poll_s=1.0,
    )
    listed = frozenset({"k2val-glm", "k2val-qwen36"})
    deps = deps_for(cfg, api, clock, tmp_path, lambda brief: "k2val-glm\nk2val-qwen36", listed)
    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["PP-D6"], 0)
    assert art.outcome == "PASS", art.oracle_diagnosis
    spaces = dict(art.oracle_context["ppam"]["spaces"])
    assert spaces["k2val-glm"] == 2 and len(spaces) == 5
