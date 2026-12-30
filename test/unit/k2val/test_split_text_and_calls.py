"""The config's `split_text_and_calls` (design/10, "Text and a call in one message"): read, given to
the adapter, kept in the trial and in run.json, named in the report, and one for a run."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from benchmark.k2val import run as run_module
from benchmark.k2val import runner
from benchmark.k2val.artefact import read_trials, write_trial
from benchmark.k2val.config import ConfigError, parse_config
from benchmark.k2val.legs import make_api_adapter_factory
from benchmark.k2val.protection import own_default
from benchmark.k2val.report import build_report
from benchmark.k2val.runner import run_sweep
from benchmark.k2val.scenarios import SCENARIOS
from test.unit.k2val.conftest import raw_config
from test.unit.k2val.test_report import art
from test.unit.k2val.test_runner import make_deps, static
from test.unit.k2val.test_server_e2e import _toml

KEY = "split_text_and_calls"


def split(cfg, name: str):
    models = {**cfg.models, name: replace(cfg.models[name], split_text_and_calls=True)}
    return replace(cfg, models=models)


def test_it_is_off_unless_the_config_says_so_and_reaches_the_adapter(secret_files) -> None:
    raw = raw_config(secret_files)
    assert not any(m.split_text_and_calls for m in parse_config(raw).models.values())
    raw["models"]["glm"][KEY] = True
    cfg = parse_config(raw)
    factory = make_api_adapter_factory(cfg, None)
    on = {n: factory(cfg.models[n], lambda cost: None).config for n in ("glm", "qwen36")}
    assert {n: c.split_text_and_calls for n, c in on.items()} == {"glm": True, "qwen36": False}


def test_a_value_or_a_backend_that_cannot_have_it_is_refused(secret_files) -> None:
    raw = raw_config(secret_files)
    raw["models"]["glm"][KEY] = "yes"
    with pytest.raises(ConfigError, match="must be true or false"):
        parse_config(raw)
    raw = raw_config(secret_files)
    other = next(n for n, m in raw["models"].items() if m["backend"] != "openai_compat")
    raw["models"][other][KEY] = True
    with pytest.raises(ConfigError, match="for openai_compat only"):
        parse_config(raw)


@pytest.mark.asyncio
@pytest.mark.parametrize("down", [False, True], ids=["ran", "never ran"])
async def test_each_trial_says_whether_it_was_on(cfg, api, fed, clock, tmp_path, down) -> None:
    fed.down = down
    cfg = replace(split(cfg, "glm"), limits=replace(cfg.limits, federation_wait_s=0.0))
    deps = make_deps(cfg, api, clock, tmp_path, static("An answer."))
    await run_sweep(deps, [cfg.models["glm"], cfg.models["qwen36"]], [SCENARIOS["V4"]], 1)
    assert {r["llm_name"]: r[KEY] for r in read_trials(deps.run_dir)} == {
        "glm": True,
        "qwen36": False,
    }


@pytest.mark.parametrize(("ran", "now"), [(True, False), (False, True), (None, True)])
def test_a_resume_in_the_other_setting_is_refused(cfg, tmp_path, ran, now) -> None:
    def refusal(on: bool) -> str | None:
        return run_module.refuse_other_split(
            tmp_path, [replace(cfg.models["glm"], split_text_and_calls=on)]
        )

    write_trial(art("glm", "V4", 0, "RESET_FAIL", split_text_and_calls=not ran), tmp_path)
    write_trial(art("qwen36", "V4", 0, "PASS", split_text_and_calls=not ran), tmp_path)
    assert refusal(True) is refusal(False) is None  # no valid record of this config yet
    write_trial(art("glm", "V4", 0, "PASS", split_text_and_calls=ran), tmp_path)
    assert refusal(bool(ran)) is None
    said = refusal(now)
    assert f"{KEY} {'on' if ran else 'off'}, and this pass would run with it" in said
    assert "start a new --run-id" in said


def test_run_json_and_the_report_name_the_configs_that_had_it(
    secret_files, tmp_path, monkeypatch, capsys
) -> None:
    for name in ("HOST", "TOKEN"):
        for service in ("ONEPROVIDER", "ONEZONE"):
            monkeypatch.setenv(f"ONEDATA_{service}_{name}", "restored-by-monkeypatch")
    monkeypatch.setenv("ONEDATA_MCP_DOTENV", "0")

    async def sweep(*a, **kw):
        return []

    monkeypatch.setattr(runner, "run_sweep", sweep)

    def go(*args: str, on: bool) -> int:
        raw = raw_config(secret_files)
        raw["models"]["glm"][KEY] = on
        raw["run"] |= {
            "artefact_root": str(tmp_path / "artefacts"),
            "research_dir": str(tmp_path / "research"),
        }
        config = tmp_path / "k2val.toml"
        config.write_text(_toml(raw))
        common = ("--config", str(config), "--scenarios", "V4", "--k", "1", "--run-id", "r")
        return run_module.main([*common, *args])

    run = tmp_path / "artefacts" / "r"
    assert go("--models", "glm,qwen36", on=True) == 0
    both = {"glm": True, "qwen36": False}
    assert json.loads((run / "run.json").read_text())[KEY] == both
    assert "design/10): glm\n" in (tmp_path / "research" / "k2val-r.md").read_text()
    ran = {"split_text_and_calls": True, "small_model_gates": ()}
    ran["delete_protection"] = own_default()
    write_trial(art("glm", "V4", 0, "PASS", **ran), run)
    before = {p.name: p.read_text() for p in run.iterdir()}
    capsys.readouterr()
    assert go("--models", "glm", "--resume", on=False) == 2
    assert f"--resume: glm's records in r ran with {KEY} on" in capsys.readouterr().err
    assert {p.name: p.read_text() for p in run.iterdir()} == before  # nothing was written
    assert go("--models", "glm", "--resume", on=True) == 0
    assert json.loads((run / "run.json").read_text())[KEY] == both  # the narrower resume


def test_a_report_says_nothing_of_it_where_no_config_had_it(cfg, tmp_path) -> None:
    for meta in ({"k": 1}, {KEY: {"glm": False}}):
        assert KEY not in build_report(tmp_path, cfg, run_id="R", meta=meta)
