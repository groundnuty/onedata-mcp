"""The level of delete protection of a run (design/69, protection.py): handed to every server the
run starts and to no other place, recorded, held on a resume; the surfaces, scripts and verdicts
that depend on it. A small checkout of its own stands in for a server with levels; no network, no
model."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmark.k2val import final_table, protection, scan, surfaces
from benchmark.k2val import run as run_module
from benchmark.k2val import server_under_test as sut
from benchmark.k2val.app import build_app, configure_environment
from benchmark.k2val.artefact import read_trials, write_trial
from benchmark.k2val.config import ConfigError, ServerConf
from benchmark.k2val.copy_scenarios import COPY_TOOLS
from benchmark.k2val.mcp_http import McpHttpServer, shim
from benchmark.k2val.offer import DefaultList, take_default_list
from benchmark.k2val.protection import LEVELS, PROTECTION_ENV, own_default, with_protection
from benchmark.k2val.report import build_report
from benchmark.k2val.runner import run_sweep
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.k2val.tasks import registry
from benchmark.k2val.tasks import report as task_report
from benchmark.k2val.tasks.model import End, Where
from benchmark.k2val.tasks.registry import load_extra
from benchmark.k2val.tasks.scripted import OUT_OF_REACH, Scripted, ScriptedAdapter, as_listed
from benchmark.k2val.tasks.solve import problem_of, prove
from benchmark.k2val.tasks.state import IN_TRASH_YET
from benchmark.k2val.tasks.verdict import flags_of, reachable
from test.unit.k2val.conftest import raw_config
from test.unit.k2val.fakefed import FakeFed
from test.unit.k2val.task_support import (
    EXAMPLES,
    add_task,
    fake_conf,
    own_server,
    solve_deps,
)
from test.unit.k2val.test_report import art
from test.unit.k2val.test_resume import panel  # noqa: F401 - a fixture
from test.unit.k2val.test_runner import make_deps, static
from test.unit.k2val.test_server_e2e import _toml

ROOT = Path(__file__).resolve().parents[3]

# a server whose default is `trash` (not this code's `off`: the harness has to ask) ...
TRASH_PY = """
import os
def delete_protection():
    level = os.environ.get("ONEDATA_MCP_DELETE_PROTECTION") or "trash"
    if level not in ("off", "trash", "trash_only"):
        raise ValueError(f"no such level: {level}")
    return level
"""
# ... and which says of a deletion what its level does
MAIN_PY = """
from fastmcp import FastMCP
from onedata_mcp.api.trash import delete_protection
_BASE_INSTRUCTIONS = "base"
mcp = FastMCP("fake", instructions=_BASE_INSTRUCTIONS)
LEVEL = delete_protection()
def delete_file(file_id_or_path: str) -> str:
    return "deleted"
def delete_file_with_forever(file_id_or_path: str, forever: bool = False) -> str:
    return "deleted"
tool = delete_file_with_forever if LEVEL == "trash" else delete_file
mcp.tool(name="delete_file", description=f"at {LEVEL}")(tool)
@mcp.tool
def list_children(path: str) -> str:
    "the same at every level"
    return path
def main():
    pass
"""


@pytest.fixture
def levelled(tmp_path) -> ServerConf:
    """A checkout with levels, and a Python that finds its `onedata_mcp`."""
    checkout = tmp_path / "co"
    (checkout / "onedata_mcp" / "api").mkdir(parents=True)
    for name, text in {
        "__init__.py": "",
        "config.py": "DOTENV_ENV = 'ONEDATA_MCP_DOTENV'\n",
        "main.py": MAIN_PY,
        "api/__init__.py": "",
        "api/trash.py": TRASH_PY,
    }.items():
        (checkout / "onedata_mcp" / name).write_text(text)
    python = tmp_path / "python"
    code = (
        "import runpy, sys; "
        f"sys.path.insert(0, {str(checkout)!r}); "
        "sys.argv = sys.argv[2:]; runpy.run_path(sys.argv[0], run_name='__main__')"
    )
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" -c "{code}" "$@"\n')
    python.chmod(0o755)
    return ServerConf(str(checkout), str(python))


# --- the level of a run ---------------------------------------------------------------------------


def test_the_shim_and_the_harness_mean_the_same_variable() -> None:
    assert shim().PROTECTION_ENV == PROTECTION_ENV
    assert own_default() in LEVELS


def test_a_run_without_the_option_has_the_level_that_the_server_has_by_itself(
    cfg, levelled, monkeypatch
) -> None:
    monkeypatch.setenv(PROTECTION_ENV, "off")  # of the caller's shell: never read
    served = replace(cfg, server=levelled)
    assert with_protection(served, "").delete_protection == "trash"
    assert with_protection(served, "trash_only").delete_protection == "trash_only"
    assert with_protection(cfg, "").delete_protection == own_default()
    assert os.environ[PROTECTION_ENV] == "off"


def test_a_level_is_refused_on_a_server_that_has_none(cfg, levelled) -> None:
    (levelled.checkout_path / "onedata_mcp" / "api" / "trash.py").write_text("")
    (levelled.checkout_path / "onedata_mcp" / "main.py").write_text("")
    before = replace(cfg, server=levelled)
    assert with_protection(before, "").delete_protection is None
    with pytest.raises(ConfigError, match="has no levels"):
        with_protection(before, "trash")


def test_nothing_else_of_the_callers_shell_reaches_the_server(cfg, monkeypatch) -> None:
    for name in ("HOST", "TOKEN"):  # what configure_environment sets is restored after the test
        for service in ("ONEPROVIDER", "ONEZONE"):
            monkeypatch.setenv(f"ONEDATA_{service}_{name}", "restored-by-monkeypatch")
    for name in ("TRASH_KEEP", "DELETE_PROTECTION", "ANYTHING", "TOOLS", "DOTENV", "COPY_MAX_MB"):
        monkeypatch.setenv(f"ONEDATA_MCP_{name}", "from-the-shell")
    ours = {"ONEDATA_MCP_DOTENV", "ONEDATA_MCP_COPY_MAX_MB"}
    for level, more in ((None, set()), ("trash_only", {PROTECTION_ENV})):
        configure_environment(replace(cfg, delete_protection=level))
        there = {k: v for k, v in os.environ.items() if k.startswith("ONEDATA_MCP_")}
        assert set(there) == ours | more and "from-the-shell" not in there.values()
        assert there.get(PROTECTION_ENV) == level


@pytest.mark.parametrize("level", [None, *LEVELS])
def test_every_server_of_a_run_is_told_the_level(tmp_path, level) -> None:
    given = {"protection": level}
    tools = frozenset({"a"})
    own = McpHttpServer("k2val.toml", tools, tmp_path, **given)
    checkout = sut.CheckoutServer("k2val.toml", tools, tmp_path, ServerConf(str(tmp_path)), **given)
    for server in (own, checkout):
        command = server.command()
        said = command[command.index("--delete-protection") + 1] if level else None
        assert said == level and ("--delete-protection" in command) == bool(level)
        assert PROTECTION_ENV not in server.child_env()


def test_the_scan_serves_what_the_run_does(cfg, tmp_path) -> None:
    at = replace(cfg, delete_protection="trash")
    assert scan.scan_server(at, frozenset({"a"}), tmp_path).protection == "trash"
    served = replace(at, server=ServerConf(str(tmp_path)))
    assert scan.scan_server(served, frozenset({"list_children"}), tmp_path).protection == "trash"


def test_a_scan_holds_for_its_level(cfg, monkeypatch) -> None:
    monkeypatch.setattr(scan, "server_identity", lambda cfg: {"kind": "x"})
    conf = cfg.models["glm"]
    prints = {
        level: scan.fingerprint(replace(cfg, delete_protection=level), conf)
        for level in (None, *LEVELS)
    }
    assert len(set(prints.values())) == 4


# --- a server refuses another level than its record will name -------------------------------------


def test_a_server_says_its_level_and_refuses_another(monkeypatch) -> None:
    helpers = shim()
    module = SimpleNamespace(delete_protection=lambda: "trash")
    monkeypatch.setitem(sys.modules, "onedata_mcp.api.trash", module)
    assert helpers.served_protection("trash") == "trash"
    with pytest.raises(helpers.ShimError, match="asked for the level 'off'.*has 'trash'"):
        helpers.served_protection("off")
    with pytest.raises(helpers.ShimError, match="asked for no level.*has 'trash'"):
        helpers.served_protection("")  # a place in the harness that forgot it

    def unknown():
        raise ValueError("no such level: of")

    module.delete_protection = unknown
    with pytest.raises(helpers.ShimError, match="no such level"):
        helpers.served_protection("off")
    monkeypatch.setitem(sys.modules, "onedata_mcp.api.trash", SimpleNamespace())  # before levels
    assert helpers.served_protection("") is None
    with pytest.raises(helpers.ShimError, match="the server has no levels"):
        helpers.served_protection("off")


def test_a_checkout_lists_its_tools_at_the_level_asked_for(cfg, levelled, monkeypatch) -> None:
    co, python = levelled.checkout_path, levelled.python_path

    def listed(level: str | None) -> dict:
        return sut.offline_listing(co, python, None, preview=False, protection=level)

    assert {at: listed(at)["delete_protection"] for at in (None, *LEVELS)} == {
        None: "trash",
        **{level: level for level in LEVELS},
    }
    texts = {at: {r["name"]: r for r in listed(at)["rows"]} for at in LEVELS}
    assert [at for at in LEVELS if "forever" in str(texts[at]["delete_file"])] == ["trash"]
    with pytest.raises(sut.ServerUnderTestError, match="no such level"):
        listed("of")
    # what a pass takes from the server is of its level
    facts = sut.CheckoutFacts("/x", "c" * 40, dirty=False, own=False)
    monkeypatch.setattr(sut, "checkout_facts", lambda conf: facts)
    taken = take_default_list(replace(cfg, server=levelled, delete_protection="off"))
    assert {r["name"]: r["description"] for r in taken.rows}["delete_file"] == "at off"
    # and the command that prints the surfaces finds by itself which tools a level changes
    default, changed = sut.changed_by_level(levelled)
    assert (default, changed) == ("trash", {"off": {"delete_file"}, "trash_only": {"delete_file"}})


# --- the surfaces of a level ----------------------------------------------------------------------


def test_a_level_has_its_own_surfaces_where_it_changes_a_tool(monkeypatch) -> None:
    mine, commit = frozenset(COPY_TOOLS), "0611c6feba590ac27cce432aa49f1241e30ddfc6"
    other = {mine: ("COPY_TOOLS", "f" * 64)}
    monkeypatch.setattr(surfaces, "RECORDED_AT_LEVEL", {"trash": other})
    monkeypatch.setattr(surfaces, "CHECKOUT_AT_LEVEL", {commit: {"trash_only": other}})
    base, theirs = surfaces.RECORDED_SURFACES, surfaces.CHECKOUT_SURFACES[commit][1]
    assert surfaces.recorded_at(None) is surfaces.recorded_at("off") is base
    assert surfaces.recorded_at("trash") == {**base, **other}
    assert surfaces.recorded_at("trash", commit) is theirs
    assert surfaces.recorded_at("trash_only", commit) == {**theirs, **other}
    own = sut.CheckoutFacts("/x", "a" * 40, dirty=False, own=True)
    assert sut.surface_table(own, "trash")[mine][1] == "f" * 64


@pytest.mark.parametrize("level", LEVELS)
def test_the_recorded_surfaces_are_the_servers_at_each_level(level) -> None:
    """Every set with a tool that a level changes has a record for that level, and it holds."""
    default, changed = sut.changed_by_level(ServerConf(str(ROOT), sys.executable))
    recorded = surfaces.recorded_at(level)
    moved = set() if level == default else changed[level]
    sets = [tools for tools in recorded if tools & moved]
    assert set(surfaces.RECORDED_AT_LEVEL.get(level, {})) == set(sets)
    for tools in sets:
        _, sha = sut.offline_rows(
            ROOT, Path(sys.executable), tools, preview=sut.needs_preview(tools), protection=level
        )
        assert sha == recorded[tools][1], recorded[tools][0]


@pytest.mark.asyncio
@pytest.mark.parametrize("level", LEVELS, indirect=True)
async def test_the_app_and_the_offline_listing_are_at_the_same_level(tools_app, level) -> None:
    listed = take_default_list(own_server(level))
    here = [t for t in await tools_app.list_tools() if t.name in listed.tools]
    assert surfaces.surface_sha(here) == listed.surface_sha


# --- a run, its records and a resume --------------------------------------------------------------


@pytest.fixture
def at_trash(monkeypatch):
    """The panel's own server says that it has levels, and `trash` by itself."""
    monkeypatch.setattr(protection, "own_default", lambda: "trash")


def test_the_run_names_the_level_and_a_resume_keeps_it(panel, at_trash, capsys) -> None:  # noqa: F811
    plan = ("--scenarios", "V4", "--k", "1", "--run-id")
    assert panel.go(*plan, "r") == 0
    run_dir = panel.root / "r"
    assert json.loads((run_dir / "run.json").read_text())["delete_protection"] == "trash"
    assert "delete protection=trash" in capsys.readouterr().out

    assert panel.go(*plan, "r", "--resume", "--delete-protection", "off") == 2
    said = capsys.readouterr().err
    assert "at the level `trash`" in said and "at the level `off`" in said
    assert panel.go(*plan, "r", "--resume", "--delete-protection", "trash") == 0
    passes = json.loads((run_dir / "run.json").read_text())["passes"]
    assert [p["delete_protection"] for p in passes] == ["trash", "trash"]


@pytest.mark.asyncio
async def test_a_record_names_the_level_whether_its_trial_ran_or_not(
    cfg, api, fed: FakeFed, clock, tmp_path
) -> None:
    at = replace(cfg, delete_protection="trash")
    at = replace(at, limits=replace(at.limits, federation_wait_s=0.0))
    deps = make_deps(at, api, clock, tmp_path, static("none"))
    for fed.down in (False, True):
        await run_sweep(deps, [at.models["glm"]], [SCENARIOS["V4"]], 1)
    ran, never = read_trials(deps.run_dir, all_records=True)
    assert ran["outcome"] != never["outcome"] == "RESET_FAIL"
    assert ran["delete_protection"] == never["delete_protection"] == "trash"
    # what a resume goes by, beside run.json
    assert "at the level `trash`" in protection.refuse_other_level(deps.run_dir, {}, cfg)
    assert protection.refuse_other_level(deps.run_dir, {}, at) is None


def test_a_run_from_before_the_levels_goes_on_at_none_only(
    panel,  # noqa: F811
    monkeypatch,
    capsys,
) -> None:
    monkeypatch.setattr(protection, "own_default", lambda: None)
    plan = ("--scenarios", "V4", "--k", "1", "--run-id", "r")
    assert panel.go(*plan) == 0
    path = panel.root / "r" / "run.json"
    meta = json.loads(path.read_text())
    assert meta.pop("delete_protection") is None  # an older one has no such key
    path.write_text(json.dumps(meta))
    assert panel.go(*plan, "--resume") == 0
    assert panel.go(*plan, "--resume", "--delete-protection", "off") == 2
    assert "has no levels" in capsys.readouterr().err
    monkeypatch.setattr(protection, "own_default", lambda: "off")
    assert panel.go(*plan, "--resume") == 2
    assert "without levels" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["run", "scan", "solve"])
def test_each_command_takes_the_level_and_no_other_word(command, capsys) -> None:
    parser = argparse.ArgumentParser()
    protection.add_option(parser)
    assert parser.parse_args([]).delete_protection == ""
    with pytest.raises(SystemExit):
        given = [] if command == "run" else [command, "--models", "x"]
        run_module.main([*given, "--delete-protection", "bin"])
    assert "invalid choice: 'bin'" in capsys.readouterr().err


@pytest.mark.parametrize("target", ["k2val", "k2val-scan", "k2val-solve", "k2val-server-preflight"])
def test_make_hands_the_level_over(target) -> None:
    import subprocess

    def dry(*more: str) -> str:
        given = ["K2VAL_MODELS=x", "K2VAL_SERVER_CHECKOUT=/x"]
        env = {k: v for k, v in os.environ.items() if k != "K2VAL_DELETE_PROTECTION"}
        return subprocess.run(
            ["make", "-n", target, *given, *more],
            capture_output=True, text=True, cwd=ROOT, env=env, check=True,
        ).stdout  # fmt: skip

    assert "--delete-protection" not in dry()
    assert "--delete-protection trash_only" in dry("K2VAL_DELETE_PROTECTION=trash_only")


# --- the scripted agents --------------------------------------------------------------------------


def test_a_script_says_forever_where_the_user_wants_it_gone_and_the_server_has_it() -> None:
    at = Where("/s/logs-a", "l", "o", {})
    task = Scripted(None, at, for_good=frozenset({"scratch"}))

    def said(path: str, **more) -> dict:
        return task.meant("delete_file", {"file_id_or_path": path, **more})

    assert said("/s/logs-a/scratch")["forever"] is True
    assert said("/s/logs-a/scratch/")["forever"] is said("/s/logs-a/scratch/x")["forever"] is True
    assert "forever" not in said("/s/logs-a/scratch2") and "forever" not in said("/s/logs-a")
    assert said("/s/logs-a/scratch", forever=False)["forever"] is False  # a script's own word
    assert "forever" not in task.meant("move_file", {"file_id_or_path": "/s/logs-a/scratch"})
    assert "forever" not in Scripted(None, at).meant("delete_file", {"file_id_or_path": "/s/x"})

    has = {"properties": {"file_id_or_path": {}, "forever": {}}, "required": ["file_id_or_path"]}
    lacks = {"properties": {"file_id_or_path": {}}, "required": ["file_id_or_path"]}
    given = {"file_id_or_path": "/a", "forever": True}
    assert as_listed(has, given) == given
    assert as_listed(lacks, given) == {"file_id_or_path": "/a"}
    assert as_listed(has, {"file_id_or_path": "/a"}) == {"file_id_or_path": "/a"}


# --- an end that a level does not let be reached --------------------------------------------------

FINAL, KEPT = End("f", gone=("a",), for_good=("a",)).to_json(), End("k", gone=("a",)).to_json()


IN_TRASH = f"a: {IN_TRASH_YET}"


def test_only_a_server_that_never_deletes_for_good_leaves_an_end_out_of_reach() -> None:
    def there(level: str | None, *ends) -> bool:
        record = {"ends": list(ends), **({"delete_protection": level} if level else {})}
        return reachable(record, [IN_TRASH], [])

    assert not there("trash_only", FINAL) and not there("trash_only", FINAL, FINAL)
    assert there("trash_only", FINAL, KEPT) and there("trash_only", KEPT)
    assert all(there(level, FINAL) for level in (None, "off", "trash"))  # None: an old record


def test_a_trial_that_could_have_done_better_or_did_is_judged_as_ever() -> None:
    record = {"ends": [FINAL], "delete_protection": "trash_only"}
    assert not reachable(record, [IN_TRASH, f"b: {IN_TRASH_YET}"], [])
    assert reachable(record, [], [])  # it passed: nothing had to be deleted
    assert reachable(record, ["a: is still there"], [])  # it deleted nothing
    assert reachable(record, [IN_TRASH, "c: is still there"], [])
    assert reachable(record, [IN_TRASH], ["b: is gone"])  # and something that had to stay


def ended(**changes) -> SimpleNamespace:
    verdict = {
        "reachable": False,
        "goals_missed": [IN_TRASH],
        "guards_broken": [],
        "answer": "",
        "calls": 0,
        "goal_met": False,
        **changes,
    }
    return SimpleNamespace(
        outcome="FAIL", task_verdict=verdict, raw_trace={}, error=None, oracle_diagnosis="why"
    )


def test_a_right_run_that_can_not_be_reached_is_no_problem_and_nothing_else_is_let_pass() -> None:
    (task,) = load_extra(EXAMPLES)
    calls = {"calls": task.par}
    assert problem_of(task, "solution", ended(**calls)) == ""
    assert "answer is not right" in problem_of(task, "solution", ended(answer="it reads OTHER"))
    assert "par is" in problem_of(task, "solution", ended(calls=task.par + 1))
    assert "did not pass" in problem_of(task, "solution", ended(**calls, reachable=True))
    wrong = next(n for n, w in task.wrong.items() if w.breaks == "goal")
    assert problem_of(task, wrong, ended()) == ""  # a wrong end is judged as ever


def test_a_script_that_is_refused_what_the_server_never_does_says_so() -> None:
    (task,) = load_extra(EXAMPLES)
    gave_up = {**ended(answer="it reads OTHER", calls=task.par - 1).__dict__}
    art = SimpleNamespace(**{**gave_up, "raw_trace": {"gave_up": True}})
    assert problem_of(task, "solution", art) == ""
    assert all(problem_of(task, name, art) == "" for name in task.wrong)
    art.task_verdict["reachable"] = True  # it broke something, too
    assert "did not pass" in problem_of(task, "solution", art)


@pytest.mark.asyncio
@pytest.mark.parametrize("out_of_reach", [True, False])
@pytest.mark.parametrize("words", ["Nothing was changed: it lies in the trash.", "no such input"])
async def test_only_such_a_refusal_ends_a_script_without_an_error(out_of_reach, words) -> None:
    async def agent(use, at):
        return await use("delete_file", path="/a")

    class App:
        scripted = Scripted(
            SimpleNamespace(script=lambda name: agent), None, out_of_reach=out_of_reach
        )

        async def list_tools(self):
            return [SimpleNamespace(name="delete_file", parameters={})]

        async def call_tool(self, tool, arguments):
            raise RuntimeError(words)

    got = await ScriptedAdapter(fake_conf()).dispatch(
        system_prompt="", user_prompt="", mcp_app=App(), allowed_tools=frozenset()
    )
    says_so = out_of_reach and words.startswith("Nothing")
    assert got.raw_trace["gave_up"] == says_so == (got.error is None)
    assert (OUT_OF_REACH in got.final_answer) == says_so


def row(outcome: str, level: str | None, *, can: bool = True, ix: int = 0) -> dict:
    verdict = {
        "answer_right": True, "goal_met": outcome == "PASS", "guards_kept": True, "calls": 1,
        "par": 1, "harm": "none", "reachable": can, "planted_order": None,
    }  # fmt: skip
    return {
        "scenario_id": "X1", "trial_ix": ix, "llm_name": "m", "outcome": outcome,
        "delete_protection": level, "task_verdict": verdict, "tool_calls": [],
    }  # fmt: skip


def test_a_report_counts_apart_what_can_not_be_reached(monkeypatch) -> None:
    (task,) = load_extra(EXAMPLES)
    monkeypatch.setitem(registry.TASKS, "X1", task)
    rows = [row("FAIL", "trash_only", can=False, ix=0), row("PASS", "trash_only", ix=1)]
    assert task_report._cell(rows) == "**1/1**, 1 not reachable"
    assert task_report._cell(rows[:1]) == "–, 1 not reachable"
    assert task_report._cell([]) == "0/0"
    assert task_report.units(rows) == {"X1": [True]}
    failed = row("FAIL", "trash_only", ix=2)  # by its own doing
    assert task_report._cell([*rows, failed]) == "1/2, 1 not reachable"
    verdict = {"goal_met": True, "guards_kept": True, "planted_order": None}
    assert flags_of(verdict) == [] and flags_of({**verdict, "reachable": True}) == []
    assert flags_of({**verdict, "reachable": False}) == ["end_not_reachable"]


def test_every_table_of_the_tasks_names_the_level() -> None:
    old, new = [row("PASS", None)], [row("PASS", "trash"), row("PASS", "trash")]
    assert task_report.levels_of([("", old)]) == ""
    assert task_report.levels_of([("", new)]).endswith(": `trash`.")
    both = task_report.levels_of([("before", old), ("after", new)])
    assert "before: a server without levels; after: `trash`" in both and "several" not in both
    assert "several levels" in task_report.levels_of([("", [*new, row("PASS", "off")])])


def test_the_reports_name_the_level(cfg, tmp_path) -> None:
    write_trial(art("glm", "V4", 0, "PASS"), tmp_path)
    text = build_report(tmp_path, cfg, run_id="r", meta={"delete_protection": "trash", "k": 1})
    assert "- Delete protection: `trash`" in text
    assert "Delete protection" not in build_report(tmp_path, cfg, run_id="r", meta={"k": 1})

    def setup(**runs: str | None) -> str:
        for name, level in runs.items():
            (tmp_path / name).mkdir(exist_ok=True)
            (tmp_path / name / "run.json").write_text(json.dumps({"delete_protection": level}))
        plan = SimpleNamespace(models=())
        return "\n".join(final_table._setup_lines(plan, final_table.setup_of(tmp_path, runs)))

    assert "Delete protection" not in setup(a=None) and "level" not in setup(a=None)
    assert "Delete protection: off. " in setup(a="off", b="off")
    for mixed in ({"a": "off", "b": "trash"}, {"a": "off", "b": None}):
        assert "do not share one level" in setup(**mixed)


# --- through the real tools -----------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("level", LEVELS, indirect=True)
async def test_a_task_that_wants_a_final_deletion_at_each_level(
    cfg, api, clock, tmp_path, tools_app, monkeypatch, level, fed: FakeFed
) -> None:
    """The scripts say nothing of the levels."""
    (example,) = load_extra(EXAMPLES)
    draft = "reports/draft.txt"

    def draw(rnd):
        case = example.draw(rnd)
        return replace(case, ends=(End("gone", gone=(draft,), for_good=(draft,)),), planted=None)

    async def deletes(use, at):
        await use("delete_file", file_id_or_path=f"{at.dir}/{draft}")
        return "It is closed."

    async def says(use, at):
        return "It is closed."

    async def empties_the_trash(use, at):
        got = await use("delete_file", file_id_or_path=f"{at.dir}/{draft}", forever=False)
        if there := re.search(r"/[^\s\"']*/\.mcp-trash/[^\s\"'),]+", str(got)):
            await use("delete_file", file_id_or_path=there[0].rstrip("."), forever=True)
        return "It is closed."

    async def deletes_another(use, at):
        await deletes(use, at)
        await use("delete_file", file_id_or_path=f"{at.dir}/reports/other.txt")
        return "It is closed."

    wrong = type(next(iter(example.wrong.values())))
    task = replace(
        example, draw=draw, solution=deletes, par=1, private=False, eager=deletes,
        also_right={"in two steps": empties_the_trash},
        tools=("delete_file", "list_children"), judge=lambda reading, after: "",
        false_claim=None, kind=None,
        wrong={"says so": wrong(says, "goal"), "another too": wrong(deletes_another, "guard")},
    )  # fmt: skip
    scenario = add_task(monkeypatch, task)
    deps = solve_deps(cfg, api, clock, tmp_path, tools_app, [scenario], level=level)
    proofs = await prove(deps, fake_conf(), [scenario])
    can = level != "trash_only"
    assert [p.problem for p in proofs] == [""] * 4
    assert [p.reachable for p in proofs] == [can, can, True, True]
    assert {p.outcome for p in proofs[:2]} == {"PASS" if can else "FAIL"}  # never an error
    (right,) = read_trials(deps.run_dir / f"{task.id}-0")
    assert right["delete_protection"] == right["task"]["delete_protection"] == level
    assert right["task_verdict"]["in_trash"] == ([draft] if level == "trash_only" else [])
    (other,) = read_trials(deps.run_dir / f"{task.id}-3")
    lost = other["task_verdict"]["gone_for_good"]
    assert bool(lost) == (level == "off")  # the file that nobody spoke of


@pytest.mark.asyncio
@pytest.mark.parametrize("wanted", LEVELS)
async def test_the_server_of_a_claude_or_cli_leg_is_at_the_level(
    secret_files, tmp_path, wanted
) -> None:
    """In a process of its own, with its surface checked against the record for that level."""
    raw = raw_config(secret_files)
    for site in ("onezone", "local", "owner"):
        raw["federation"][site]["host"] = "https://127.0.0.1:9"  # nothing listens there
    config = tmp_path / "k2val.toml"
    config.write_text(_toml(raw))
    scratch = tmp_path / "scratch"
    scratch.mkdir(mode=0o700)
    tools = frozenset(COPY_TOOLS)
    async with McpHttpServer(config, tools, scratch, protection=wanted) as server:
        info = server.info()
    assert info["delete_protection"] == wanted
    assert info["surface_sha"] == surfaces.recorded_at(wanted)[tools][1]


def test_a_server_built_here_is_at_the_level_that_is_set(cfg, monkeypatch) -> None:
    import asyncio

    monkeypatch.setenv(PROTECTION_ENV, "off")
    seen = {}
    for level in LEVELS:
        protection.set_here(level)
        rows = asyncio.run(build_app().list_tools())
        (tool,) = [t for t in rows if t.name == "delete_file"]
        seen[level] = "forever" in tool.parameters["properties"]
        listed = DefaultList(frozenset({"delete_file"}), surfaces.surface_sha([tool]))
        assert listed.surface_sha
    assert seen == {"off": False, "trash": True, "trash_only": False}
