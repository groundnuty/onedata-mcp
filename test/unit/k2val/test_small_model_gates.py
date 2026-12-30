"""A config's own small-model gates (design/49): named in the panel's config, on for that model's
trials only, in the in-process server and in the served ones, in every trial's record, and the same
through a run and its resumes."""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmark.k2val import claude_sdk, cli_agents
from benchmark.k2val import run as run_module
from benchmark.k2val import server_under_test as sut
from benchmark.k2val.app import configure_environment
from benchmark.k2val.artefact import read_trials, write_trial
from benchmark.k2val.config import ConfigError, ServerConf, parse_config
from benchmark.k2val.mcp_http import McpHttpServer, shim
from benchmark.k2val.protection import own_default
from benchmark.k2val.recording import RecordingApp
from benchmark.k2val.report import build_report
from benchmark.k2val.runner import run_sweep, run_trial
from benchmark.k2val.scenarios import SCENARIOS
from onedata_mcp.small_model_gates import GATES_ENV, gates_on
from test.unit.k2val.conftest import raw_config
from test.unit.k2val.test_report import art
from test.unit.k2val.test_runner import FakeToolApp, make_deps, static

ROOT = Path(__file__).resolve().parents[3]
COMPLETE, UNQUOTE = "CompleteOwnFile", "UnquoteRuleValues"
BOTH = (COMPLETE, UNQUOTE)
KNOWN = "the gates are: CompleteOwnFile, UnquoteRuleValues, NameDirectoryFiles, CorrectCopyCount"
ANSWER = "Not ready: at another provider."  # a PASS of V4


def with_gates(cfg, name: str, *gates: str):
    models = {**cfg.models, name: replace(cfg.models[name], gates=gates)}
    return replace(cfg, models=models)


# --- the config -----------------------------------------------------------------------------------


def test_a_config_names_its_gates_and_has_none_without_the_key(secret_files) -> None:
    raw = raw_config(secret_files)
    raw["models"]["glm"]["gates"] = [UNQUOTE, COMPLETE, UNQUOTE]
    raw["models"]["qwen36"]["gates"] = []
    models = parse_config(raw).models
    assert models["glm"].gates == BOTH  # sorted, each once: the records compare
    assert all(conf.gates == () for name, conf in models.items() if name != "glm")


@pytest.mark.parametrize(
    ("gates", "said"),
    [
        ([COMPLETE, "Complete"], f"has unknown gates ['Complete']; {KNOWN}"),
        (COMPLETE, f"must be a list of gate names; {KNOWN}"),
        ({COMPLETE: True}, f"must be a list of gate names; {KNOWN}"),
        ([True], f"must be a list of gate names; {KNOWN}"),
    ],
)
def test_a_config_s_unknown_gate_is_refused(secret_files, gates, said: str) -> None:
    raw = raw_config(secret_files)
    raw["models"]["glm"]["gates"] = gates
    with pytest.raises(ConfigError) as caught:
        parse_config(raw)
    assert str(caught.value) == f"models.glm.gates {said}"


# --- in process: the models of a run share it, and its environment --------------------------------


@pytest.mark.asyncio
async def test_each_model_s_trials_have_its_own_gates_side_by_side(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv(GATES_ENV, f"{UNQUOTE}=true")  # the shell's own never reaches a trial
    seen: dict[str, list[tuple[str, ...]]] = {}
    both_in = asyncio.Event()

    class SaysItsGates(FakeToolApp):
        async def call_tool(self, name, arguments):
            seen.setdefault(arguments["model"], []).append(tuple(sorted(gates_on())))
            if len(seen) == 2:
                both_in.set()
            await asyncio.wait_for(both_in.wait(), 30)  # the two models' calls overlap
            seen[arguments["model"]].append(tuple(sorted(gates_on())))
            return SimpleNamespace(structured_content={}, content=[])

    def script_for(conf, on_cost):
        async def script(app, brief):
            await app.call_tool("get_file_distribution", {"model": conf.name})
            return ANSWER

        return script

    cfg = with_gates(cfg, "glm", COMPLETE)
    deps = make_deps(cfg, api, clock, tmp_path, script_for, app=SaysItsGates())
    models = [cfg.models["glm"], cfg.models["qwen36"]]
    await run_sweep(deps, models, [SCENARIOS["V4"]], 1)

    assert seen == {"glm": [(COMPLETE,)] * 2, "qwen36": [()] * 2}
    rows = read_trials(deps.run_dir)
    assert {r["llm_name"]: r["small_model_gates"] for r in rows} == {
        "glm": [COMPLETE],
        "qwen36": [],
    }


@pytest.mark.asyncio
async def test_a_trial_that_never_ran_has_its_gates_too(cfg, api, fed, clock, tmp_path) -> None:
    fed.down = True
    cfg = with_gates(cfg, "glm", UNQUOTE)
    cfg = replace(cfg, limits=replace(cfg.limits, federation_wait_s=0.0))
    deps = make_deps(cfg, api, clock, tmp_path, static(ANSWER))
    await run_sweep(deps, [cfg.models["glm"]], [SCENARIOS["V4"]], 1)
    (row,) = read_trials(deps.run_dir)
    assert (row["outcome"], row["small_model_gates"]) == ("RESET_FAIL", [UNQUOTE])


def test_the_panel_s_environment_has_no_gates(cfg, monkeypatch) -> None:
    for name in ("HOST", "TOKEN"):  # what configure_environment sets is restored after the test
        for service in ("ONEPROVIDER", "ONEZONE"):
            monkeypatch.setenv(f"ONEDATA_{service}_{name}", "restored-by-monkeypatch")
    monkeypatch.setenv(GATES_ENV, f"{COMPLETE}=true")
    configure_environment(cfg)
    assert gates_on() == frozenset()


# --- a server in its own process ------------------------------------------------------------------


@pytest.mark.parametrize("gates", [(), (COMPLETE,), BOTH])
def test_a_served_leg_s_command_names_its_gates(tmp_path: Path, gates: tuple[str, ...]) -> None:
    own = McpHttpServer("k2val.toml", frozenset({"a"}), tmp_path, gates=gates)
    checkout = sut.CheckoutServer(
        "k2val.toml", frozenset({"a"}), tmp_path, ServerConf(str(tmp_path)), gates=gates
    )
    for command in (own.command(), checkout.command()):
        asked = command[command.index("--gates") + 1] if "--gates" in command else ""
        assert asked == ",".join(gates)
        assert (
            shim()
            ._parser()
            .parse_args(
                ["--checkout", "/co", "--tools", "a", *(["--gates", asked] if asked else [])]
            )
            .gates
            == asked
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["haiku-low", "gpt-luna-low"])
async def test_the_claude_and_cli_legs_start_their_server_with_the_model_s_gates(
    cfg, tmp_path, monkeypatch, name: str
) -> None:
    module = claude_sdk if name == "haiku-low" else cli_agents
    started: list[tuple[tuple[str, ...], str | None]] = []
    cfg = replace(cfg, delete_protection="trash")

    class Started(Exception):
        pass

    def server(config_path, tools, scratch, *, gates=(), protection=None):
        started.append((gates, protection))
        raise Started

    monkeypatch.setattr(module, "McpHttpServer", server)
    conf = replace(cfg.models[name], backend="claude_sdk" if module is claude_sdk else "codex")
    conf = replace(conf, gates=(COMPLETE,), binary=sys.executable)
    if module is claude_sdk:
        adapter = claude_sdk.ClaudeSdkAdapter(cfg, conf, tmp_path)
    else:
        monkeypatch.setattr(cli_agents, "jail_available", lambda jail: True)
        adapter = cli_agents.CliAdapter(cfg, conf, tmp_path)
    with pytest.raises(Started):
        await adapter.dispatch(
            system_prompt="S",
            user_prompt="B",
            mcp_app=RecordingApp(object(), allowed=frozenset({"check_readiness"})),
            allowed_tools=frozenset({"check_readiness"}),
        )
    assert started == [((COMPLETE,), "trash")]  # and at the run's level of delete protection


def test_the_shim_turns_on_the_gates_it_is_given_and_reads_them_back(monkeypatch) -> None:
    helpers = shim()
    monkeypatch.setenv(GATES_ENV, "")
    helpers.set_gates(f"{UNQUOTE},{COMPLETE}")
    assert helpers.served_gates(f"{UNQUOTE},{COMPLETE}") == list(BOTH)
    with pytest.raises(helpers.ShimError, match="asked for the small-model gates"):
        helpers.served_gates(COMPLETE)
    helpers.set_gates("")
    assert helpers.served_gates("") == []


def test_a_checkout_from_before_the_gates_is_refused_when_one_is_asked_for(monkeypatch) -> None:
    """It would ignore the variable, and the trial's record would name a gate that it lacks."""
    helpers = shim()
    monkeypatch.setitem(sys.modules, "onedata_mcp.small_model_gates", None)
    assert helpers.served_gates("") is None
    with pytest.raises(helpers.ShimError, match="the server has no gates"):
        helpers.served_gates(COMPLETE)


@pytest.mark.asyncio
async def test_a_checkout_s_server_gets_the_model_s_gates_and_the_record_says_so(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    from test.unit.k2val.test_server_under_test import SNAPSHOT, FakeCheckoutServer

    class Remote(FakeToolApp):
        remote = True

        def __init__(self, target, **kwargs):
            super().__init__()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

    monkeypatch.setattr(sut, "CheckoutServer", FakeCheckoutServer)
    monkeypatch.setattr(sut, "RemoteApp", Remote)
    cfg = replace(with_gates(cfg, "glm", COMPLETE), delete_protection="trash")
    for checkout, recorded in ((ROOT, [COMPLETE]), (tmp_path, None)):  # the second has no gates
        facts = sut.CheckoutFacts(str(checkout), SNAPSHOT, dirty=False, own=False)
        server = sut.ServerUnderTest(ServerConf(str(checkout)), facts, None)
        deps = make_deps(cfg, api, clock, tmp_path, static(ANSWER), server=server)
        await run_trial(deps, cfg.models["glm"], SCENARIOS["V4"], 0)
        assert FakeCheckoutServer.started[-1].gates == (COMPLETE,)
        assert FakeCheckoutServer.started[-1].protection == "trash"
        assert read_trials(deps.run_dir)[-1]["small_model_gates"] == recorded


# --- a run and its resumes ------------------------------------------------------------------------

NONE_BUILT = "on a server without small-model gates"


def _refusal(run_dir: Path, gates) -> str | None:
    return run_module.refuse_other_gates(run_dir, {"glm": gates})


@pytest.mark.parametrize(
    ("ran", "now", "said"),
    [
        ((), (COMPLETE,), f"and this pass would run with the small-model gates {COMPLETE}"),
        (BOTH, (COMPLETE,), f"with the small-model gates {COMPLETE}, {UNQUOTE}, and this pass"),
        (None, (), f"{NONE_BUILT}, and this pass would run with no small-model gate"),
        ((), None, f"with no small-model gate, and this pass would run {NONE_BUILT}"),
    ],
)  # fmt: skip
def test_a_resume_under_other_gates_is_refused(tmp_path: Path, ran, now, said: str) -> None:
    write_trial(art("glm", "V4", 0, "PASS", small_model_gates=ran), tmp_path)
    refusal = _refusal(tmp_path, now)
    assert said in refusal and "start a new --run-id" in refusal
    assert ("[models.glm] gates" in refusal) is (None not in (ran, now))
    assert _refusal(tmp_path, ran) is None


def test_only_the_config_s_own_valid_records_bind_a_resume(tmp_path: Path) -> None:
    write_trial(art("glm", "V4", 0, "RESET_FAIL", small_model_gates=()), tmp_path)  # runs again
    write_trial(art("qwen36", "V4", 0, "PASS", small_model_gates=()), tmp_path)
    assert _refusal(tmp_path, (COMPLETE,)) is None


@pytest.fixture
def panel(cfg, secret_files, tmp_path, monkeypatch):
    """`run_main` on two configs, with the sweep left out."""
    from benchmark.k2val import runner
    from test.unit.k2val.test_server_e2e import _toml

    for name in ("HOST", "TOKEN"):
        for service in ("ONEPROVIDER", "ONEZONE"):
            monkeypatch.setenv(f"ONEDATA_{service}_{name}", "restored-by-monkeypatch")
    monkeypatch.setenv("ONEDATA_MCP_DOTENV", "0")
    swept: list[list[str]] = []

    async def sweep(deps, models, *a, **kw):
        swept.append([m.name for m in models])
        return []

    monkeypatch.setattr(runner, "run_sweep", sweep)

    def go(*args: str, gates: dict[str, list[str]]) -> int:
        raw = raw_config(secret_files)
        for name, on in gates.items():
            raw["models"][name]["gates"] = on
        raw["run"] |= {
            "artefact_root": str(tmp_path / "artefacts"),
            "research_dir": str(tmp_path / "research"),
        }
        config = tmp_path / "k2val.toml"
        config.write_text(_toml(raw))
        common = ("--config", str(config), "--scenarios", "V4", "--k", "1", "--run-id", "r")
        return run_module.main([*common, *args])

    return SimpleNamespace(go=go, swept=swept, run=tmp_path / "artefacts" / "r")


def test_run_json_has_each_config_s_gates_and_a_resume_must_have_the_same(panel, capsys) -> None:
    assert panel.go("--models", "glm,qwen36", gates={"glm": [COMPLETE]}) == 0
    meta = json.loads((panel.run / "run.json").read_text())
    assert meta["small_model_gates"] == {"glm": [COMPLETE], "qwen36": []}
    report = panel.run.parent.parent / "research" / "k2val-r.md"
    assert f"- Small-model gates on: glm: {COMPLETE}\n" in report.read_text()
    ran = {"small_model_gates": (COMPLETE,), "delete_protection": own_default()}
    write_trial(art("glm", "V4", 0, "PASS", **ran), panel.run)
    before = {p.name: p.read_text() for p in panel.run.iterdir()}
    capsys.readouterr()

    assert panel.go("--models", "glm", "--resume", gates={}) == 2
    assert "--resume: glm's records in r ran with the small-model gates" in capsys.readouterr().err
    assert {p.name: p.read_text() for p in panel.run.iterdir()} == before  # nothing was written

    assert panel.go("--models", "glm", "--resume", gates={"glm": [COMPLETE]}) == 0
    assert panel.swept == [["glm", "qwen36"], ["glm"]]
    meta = json.loads((panel.run / "run.json").read_text())
    assert meta["small_model_gates"] == {"glm": [COMPLETE], "qwen36": []}  # the narrower resume
    assert [p["small_model_gates"] for p in meta["passes"]] == [
        {"glm": [COMPLETE], "qwen36": []},
        {"glm": [COMPLETE]},
    ]


def test_a_gate_on_a_checkout_that_has_none_is_refused_before_any_trial(cfg, tmp_path) -> None:
    old = SimpleNamespace(conf=ServerConf(str(tmp_path)))
    glm, qwen = with_gates(cfg, "glm", COMPLETE).models["glm"], cfg.models["qwen36"]
    assert run_module.gates_of_pass([qwen], old) == {"qwen36": None}
    with pytest.raises(ConfigError, match=r"has no small-model gates .*\['glm'\] name some"):
        run_module.gates_of_pass([glm, qwen], old)
    ours = SimpleNamespace(conf=ServerConf(str(ROOT)))
    for server in (None, ours):
        assert run_module.gates_of_pass([glm, qwen], server) == {"glm": (COMPLETE,), "qwen36": ()}


def test_a_report_says_nothing_of_gates_for_a_run_from_before_them(cfg, tmp_path) -> None:
    def said(meta: dict) -> list[str]:
        text = build_report(tmp_path, cfg, run_id="R", meta=meta)
        return [line for line in text.splitlines() if "gates" in line]

    assert said({"k": 1}) == said({"small_model_gates": {"glm": None}}) == []
    assert said({"small_model_gates": {"glm": []}}) == ["- Small-model gates on: none"]
