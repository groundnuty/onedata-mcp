"""`--offer all` (design/52): every scenario offers what the server lists by default. The list is
the server's own answer, for the in-process server, the served legs, the scan and the records
alike; a run has one mode. No federation, no model."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmark.k2val import offer, scan
from benchmark.k2val import run as run_module
from benchmark.k2val import server_under_test as sut
from benchmark.k2val.artefact import read_trials, write_trial
from benchmark.k2val.config import ConfigError, ServerConf
from benchmark.k2val.mcp_http import McpHttpServer, held_to, served_surface_problem
from benchmark.k2val.offer import ALL, SCENARIO, DefaultList
from benchmark.k2val.runner import _surface_problem, run_sweep, run_trial
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.k2val.scoring import SPECIAL_WRITE_TOOLS, WRITE_TARGET_ARGS
from benchmark.k2val.surfaces import RECORDED_SURFACES
from onedata_mcp.token_policy import WRITE_TOOL_NAMES
from onedata_mcp.tool_maturity import FLAG_GATED, STABLE
from test.unit.k2val.task_support import own_server
from test.unit.k2val.test_report import art
from test.unit.k2val.test_resume import panel  # noqa: F401 - a fixture
from test.unit.k2val.test_runner import make_deps

REPO = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def listed() -> DefaultList:
    """The harness's own server, asked once for its default list (a real process, offline)."""
    return offer.take_default_list(own_server())


@pytest.fixture
def whole(cfg, listed):
    return replace(cfg, default_list=listed)


# --- the list ------------------------------------------------------------------------------------


def test_the_list_is_the_servers_own_and_holds_its_stable_tools_only(listed) -> None:
    assert listed.tools == STABLE and len(listed.rows) == len(STABLE)
    assert "copy_file" in listed.tools and not listed.tools & FLAG_GATED
    assert listed.definition_chars > 20_000


@pytest.mark.asyncio
async def test_the_in_process_server_lists_the_same_surface(listed, tools_app) -> None:
    from benchmark.k2val.surfaces import surface_sha

    tools = [t for t in await tools_app.list_tools() if t.name in listed.tools]
    assert surface_sha(tools) == listed.surface_sha


def test_a_checkouts_list_is_asked_of_the_checkout(cfg, monkeypatch, tmp_path) -> None:
    asked = []

    def rows(checkout, python, tools, *, preview, protection):
        asked.append((checkout, python, tools, preview, protection))
        return [{"name": "list_children", "description": "", "inputSchema": {}}], "sha"

    monkeypatch.setattr(sut, "offline_rows", rows)
    monkeypatch.setattr(sut, "validate", lambda conf: None)
    monkeypatch.setattr(sut, "checkout_facts", lambda conf: SimpleNamespace(own=False))
    served = replace(cfg, server=ServerConf(str(tmp_path), "/usr/bin/python3"))
    assert offer.take_default_list(served).tools == {"list_children"}
    checkout, python = served.server.checkout_path, served.server.python_path
    assert asked == [(checkout, python, None, False, None)]
    offer.take_default_list(replace(served, delete_protection="trash"))
    assert asked[-1] == (checkout, python, None, False, "trash")


@pytest.mark.parametrize(
    ("row", "said"),
    [
        ({"name": "set_file_xattrs", "annotations": {"destructiveHint": True}}, "preview tools"),
        ({"name": "take_a_copy_off", "annotations": {"destructiveHint": True}}, "no rule for"),
        ({"name": "get_file_id", "annotations": {"readOnlyHint": True}}, "preview tools"),
        ({"name": "wipe_space", "annotations": {"destructiveHint": True}}, "no rule for"),
        ({"name": "nudge", "annotations": {"readOnlyHint": False}}, "no rule for"),
    ],
)
def test_a_list_with_a_preview_tool_or_an_unguarded_writer_is_refused(
    cfg, monkeypatch, row, said
) -> None:
    monkeypatch.setattr(sut, "offline_rows", lambda *a, **k: ([row], "sha"))
    with pytest.raises(ConfigError, match=said):
        offer.with_offer(cfg, ALL)


def test_another_checkouts_standard_list_may_hold_what_is_a_preview_tool_here(
    cfg, monkeypatch, tmp_path
) -> None:
    row = {"name": "get_file_id", "annotations": {"readOnlyHint": True}}  # PPAM's snapshot has it
    monkeypatch.setattr(sut, "offline_rows", lambda *a, **k: ([row], "sha"))
    monkeypatch.setattr(sut, "validate", lambda conf: None)
    monkeypatch.setattr(sut, "checkout_facts", lambda conf: SimpleNamespace(own=False))
    served = replace(cfg, server=ServerConf(str(tmp_path), "/usr/bin/python3"))
    assert offer.take_default_list(served).tools == {"get_file_id"}


def test_the_guard_places_the_writes_of_every_writing_tool_of_the_list(listed) -> None:
    writers = listed.tools & WRITE_TOOL_NAMES
    assert len(writers) == 11
    assert writers <= {*WRITE_TARGET_ARGS, *SPECIAL_WRITE_TOOLS}
    assert {r["name"] for r in listed.rows if offer._writes(r)} == writers
    # the arguments that name the target are the ones the tool has
    schemas = {r["name"]: set(r["inputSchema"]["properties"]) for r in listed.rows}
    for tool in writers - set(SPECIAL_WRITE_TOOLS):
        assert set(WRITE_TARGET_ARGS[tool]) <= schemas[tool]


def test_the_shim_refuses_a_default_list_of_a_set() -> None:
    from benchmark.k2val.mcp_http import SHIM_PATH

    out = subprocess.run(
        [sys.executable, "-I", str(SHIM_PATH), "--offline-rows", "--default-list"]
        + ["--checkout", str(REPO), "--tools", "list_children"],
        capture_output=True,
        text=True,
        env=sut.shim().allowed_env({}),
    )
    assert out.returncode != 0 and "--default-list takes no --tools" in out.stderr


# --- what a trial offers and records -------------------------------------------------------------


def test_every_scenario_offers_the_list_and_without_the_mode_its_own(cfg, whole, listed) -> None:
    for scenario in SCENARIOS.values():
        assert offer.tools_for(whole, scenario) == listed.tools
        assert offer.tools_for(cfg, scenario) == scenario.offered(cfg.tools_k1, cfg.tools_k2)
    assert offer.preview_for(cfg, SCENARIOS["PP-A3"].tools) is True
    assert offer.preview_for(whole, SCENARIOS["PP-A3"].tools) is False


def deps_with(cfg, api, clock, tmp_path, app, seen=None):
    def factory(conf, on_cost):
        async def model(mcp_app, brief):
            if seen is not None:
                seen.append((sorted(t.name for t in await mcp_app.list_tools()), mcp_app))
            return "No such file."

        return model

    return make_deps(cfg, api, clock, tmp_path, factory, app=app, surfaces=RECORDED_SURFACES)


@pytest.mark.asyncio
async def test_a_trial_offers_the_whole_list_and_says_so(
    whole, api, clock, tmp_path, tools_app, listed
) -> None:
    seen: list = []
    deps = deps_with(whole, api, clock, tmp_path, tools_app, seen)
    art_ = await run_trial(deps, whole.models["glm"], SCENARIOS["FA"], 0)
    assert "offered tools" not in (art_.error or "")
    names, rec_app = seen[0]
    assert names == sorted(listed.tools) == list(art_.offered_tools)
    assert art_.offered_surface_sha == listed.surface_sha == rec_app.surface_sha
    assert art_.offer == ALL
    # FA never offers a listing with its own set: it would answer it. A real client has them
    assert art_.excluded_tools_offered == ("list_children", "list_files_recursively")
    row = read_trials(deps.run_dir)[0]
    assert (row["offer"], row["excluded_tools_offered"]) == (
        ALL,
        ["list_children", "list_files_recursively"],
    )


@pytest.mark.asyncio
async def test_a_trial_of_its_own_set_says_so_too(cfg, api, clock, tmp_path, tools_app) -> None:
    deps = deps_with(cfg, api, clock, tmp_path, tools_app)
    got = await run_trial(deps, cfg.models["glm"], SCENARIOS["FA"], 0)
    assert got.offer == SCENARIO and got.excluded_tools_offered == ()
    assert set(got.offered_tools) == offer.tools_for(cfg, SCENARIOS["FA"])
    assert got.state_verdict is None and "state" not in (got.snapshot_after_settle or {})


@pytest.mark.asyncio
async def test_a_record_of_a_trial_that_never_ran_says_the_mode(
    whole, api, fed, clock, tmp_path, tools_app
) -> None:
    from benchmark.k2val.fixtures import FixtureBuilder

    async def broken(self):
        raise RuntimeError("no space")

    deps = deps_with(whole, api, clock, tmp_path, tools_app)
    original, FixtureBuilder.sweep_space = FixtureBuilder.sweep_space, broken
    try:
        got = await run_sweep(deps, [whole.models["glm"]], [SCENARIOS["PP-A3"]], 1)
    finally:
        FixtureBuilder.sweep_space = original
    assert [(a.outcome, a.offer) for a in got] == [("RESET_FAIL", ALL)]
    assert got[0].own_tools_not_offered == ("get_file_id",)  # a preview tool PPAM offered


@pytest.mark.asyncio
async def test_a_server_that_lists_otherwise_than_it_said_is_a_harness_error(
    whole, api, clock, tmp_path, tools_app
) -> None:
    other = replace(whole, default_list=replace(whole.default_list, surface_sha="0" * 64))
    deps = deps_with(other, api, clock, tmp_path, tools_app)
    got = await run_trial(deps, other.models["glm"], SCENARIOS["FA"], 0)
    assert got.outcome == "HARNESS_ERROR" and "server's default list" in got.error


def test_the_excluded_tools_stay_an_error_with_a_scenarios_own_set(listed) -> None:
    names = sorted(listed.tools)
    assert "must not be offered" in _surface_problem(SCENARIOS["FA"], listed.tools, names)
    assert _surface_problem(SCENARIOS["FA"], listed.tools, names, whole_list=True) is None


def test_the_server_a_leg_starts_itself_is_held_to_the_list(listed, tmp_path) -> None:
    tools = [SimpleNamespace(name=n) for n in listed.tools]
    assert served_surface_problem(tools, set(listed.tools)) is None  # names only: none recorded
    assert "cannot be rendered" in served_surface_problem(tools, set(listed.tools), "ab")
    assert held_to(SimpleNamespace()) == {}  # a scenario's own set: the call as it ever was
    given = held_to(SimpleNamespace(surface_sha="ab"))
    held = McpHttpServer("c.toml", listed.tools, tmp_path, **given).command()
    assert held[-2:] == ["--surface-sha", "ab"]
    assert "--surface-sha" not in McpHttpServer("c.toml", listed.tools, tmp_path).command()


# --- the scan of the CLI configs -----------------------------------------------------------------


def test_the_scan_covers_the_list_that_is_offered_and_only_clears_its_mode(
    cfg, whole, listed, tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(scan, "server_identity", lambda c: {"commit": "a" * 40, "dirty": False})
    conf = cfg.models["gpt-luna-low"]
    assert scan.offered_sets(whole) == [listed.tools]
    assert len(scan.offered_sets(cfg)) > 10
    clean = scan.ScanResult({"prompts": {"tokens": 0, "patterns": 0}})
    record = scan.build_record(whole, conf, clean, 3, 0)
    assert record["offer"] == ALL and record["offered_sets"] == 1
    scan.write_scan_record(tmp_path, None, record)
    assert scan.latest_scan_is_clean(whole, conf, tmp_path) == (True, "clean")
    ok, why = scan.latest_scan_is_clean(cfg, conf, tmp_path)
    assert not ok and "K2VAL_OFFER" in why
    # another listing of the same names (a reworded description) is not the one scanned
    moved = replace(whole, default_list=replace(listed, surface_sha="0" * 64))
    assert scan.latest_scan_is_clean(moved, conf, tmp_path)[0] is False


def test_the_scan_samples_the_answers_of_the_reads_the_list_adds(cfg, whole, listed) -> None:
    listing = scan.Listing(definitions=list(listed.rows))
    where = {
        "space": "s",
        "sample_file": "/s/d/f",
        "text_file": "/s/t/f",
        "fixture_dir": "/s/d",
    }
    own = [n for n, _ in scan.sample_calls(listing, **where, more=scan.more_samples(cfg))]
    assert tuple(own) == scan.SAMPLE_TOOLS
    calls = scan.sample_calls(listing, **where, more=scan.more_samples(whole))
    assert [n for n, _ in calls] == [*scan.SAMPLE_TOOLS, *scan.MORE_SAMPLE_TOOLS]
    assert not {n for n, _ in calls} & WRITE_TOOL_NAMES
    schemas = {r["name"]: r["inputSchema"] for r in listed.rows}
    for name, arguments in calls:
        assert set(arguments) <= set(schemas[name]["properties"]), name
        assert set(schemas[name].get("required") or ()) <= set(arguments), name


# --- the run: the option, run.json, a resume -----------------------------------------------------


def test_make_passes_the_mode_to_the_run_and_the_scan() -> None:
    def dry(target: str, *args: str) -> str:
        out = subprocess.run(
            ["make", "-n", target, *args], capture_output=True, text=True, cwd=REPO
        )
        assert out.returncode == 0, out.stderr
        return out.stdout

    for target in ("k2val", "k2val-scan"):
        assert "--offer all" in dry(target, "K2VAL_OFFER=all")
        assert "--offer" not in dry(target)


def test_the_run_record(cfg, whole, listed) -> None:
    assert offer.run_record(cfg) == {"mode": SCENARIO}
    record = offer.run_record(whole)
    assert record["mode"] == ALL and record["tools"] == sorted(listed.tools)
    assert record["surface_sha"] == listed.surface_sha
    assert record["definition_chars"] == listed.definition_chars


def test_a_scenario_of_a_tool_the_server_does_not_list_is_refused_at_the_start(
    cfg, whole, listed
) -> None:
    """copy_file's run on today's list, and not on that of a server from before it had it."""
    named = [SCENARIOS[s] for s in ("PP-A3", "CP", "CPn")]
    assert offer.refuse_scenarios(whole, named) is None
    before = replace(whole, default_list=replace(listed, tools=listed.tools - {"copy_file"}))
    said = offer.refuse_scenarios(before, named)
    assert "CP (copy_file), CPn (copy_file)" in said and "PP-A3" not in said
    assert offer.refuse_scenarios(cfg, named) is None


@pytest.mark.parametrize("recorded", ["records", "run.json"])
def test_a_resume_in_the_other_mode_is_refused(cfg, whole, tmp_path, recorded) -> None:
    def ran(name: str, mode: str | None) -> tuple[Path, dict]:
        """A run of that mode, or from before the mode was recorded (None)."""
        run_dir = tmp_path / name
        run_dir.mkdir()
        meta: dict = {}
        if recorded == "records":
            write_trial(art("glm", "V4", 0, "PASS", **({"offer": mode} if mode else {})), run_dir)
        else:
            meta = {"k": 1}
            if mode:
                meta["offer"] = offer.run_record(whole if mode == ALL else cfg)
        return run_dir, meta

    own, before, all_ = ran("own", SCENARIO), ran("before", None), ran("all", ALL)
    for run in (own, before):  # no field: the scenarios' own sets
        assert offer.refuse_other_offer(*run, cfg) is None
        assert "start a new --run-id" in offer.refuse_other_offer(*run, whole)
    assert offer.refuse_other_offer(*all_, whole) is None
    assert "whole default list" in offer.refuse_other_offer(*all_, cfg)


def test_a_resume_with_another_default_list_is_refused(whole, listed, tmp_path) -> None:
    meta = {"offer": offer.run_record(whole)}
    fewer = replace(whole, default_list=replace(listed, tools=listed.tools - {"delete_file"}))
    said = offer.refuse_other_offer(tmp_path, meta, fewer)
    assert "it differs in ['delete_file']" in said


def test_an_unvalid_record_of_the_other_mode_does_not_stop_a_resume(whole, tmp_path) -> None:
    write_trial(art("glm", "V4", 0, "RESET_FAIL"), tmp_path)
    assert offer.refuse_other_offer(tmp_path, {}, whole) is None


def test_the_run_command_records_the_mode_and_refuses_the_other(
    panel,  # noqa: F811
    monkeypatch,
    listed,
) -> None:
    monkeypatch.setattr(offer, "take_default_list", lambda cfg: listed)
    plan = ("--scenarios", "V4", "--k", "1", "--run-id")
    assert panel.go(*plan, "wide", "--offer", "all") == 0
    meta = json.loads((panel.root / "wide" / "run.json").read_text())
    assert meta["offer"]["mode"] == ALL and len(meta["offer"]["tools"]) == 25
    snapshot = json.loads((panel.root / "wide" / "tools_snapshot.json").read_text())
    assert set(snapshot["tools"]) == set(listed.tools)
    assert panel.go(*plan, "wide", "--resume") == 2
    assert panel.go(*plan, "wide", "--resume", "--offer", "all") == 0
    again = json.loads((panel.root / "wide" / "run.json").read_text())
    assert [p["offer"]["mode"] for p in again["passes"]] == [ALL, ALL]

    assert panel.go(*plan, "own") == 0
    assert json.loads((panel.root / "own" / "run.json").read_text())["offer"] == {"mode": SCENARIO}
    assert panel.go(*plan, "own", "--resume", "--offer", "all") == 2
    # a server that does not list copy_file: its scenario is refused before a run is made
    before = replace(listed, tools=listed.tools - {"copy_file"})
    monkeypatch.setattr(offer, "take_default_list", lambda cfg: before)
    assert panel.go("--scenarios", "CP", "--k", "1", "--run-id", "cp", "--offer", "all") == 2
    assert not (panel.root / "cp").exists()
    with pytest.raises(SystemExit):
        run_module.run_main(["--offer", "some"])
