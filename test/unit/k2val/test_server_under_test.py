"""The server under test (design/21): the shim that serves a checkout's server, the harness side
(the checkout's facts, its surface table, the server process, the client), and the runner's
path through it. No network, no federation: an offline listing runs the shim on this checkout
with a dummy provider, as scripts/tools_manifest.py does."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastmcp import Client, FastMCP

from benchmark.k2val import server_under_test as sut
from benchmark.k2val.config import (
    K1_TOOLS,
    ConfigError,
    HostGuardError,
    ServerConf,
    check_hosts,
    parse_config,
    server_conf,
)
from benchmark.k2val.mcp_http import McpHttpServer, trial_server
from benchmark.k2val.ppam_scenarios import PP_TOOL_SETS
from benchmark.k2val.recording import CANCELLED, CallRecord, RecordingApp
from benchmark.k2val.surfaces import (
    CHECKOUT_SURFACES,
    RECORDED_SURFACES,
    manifest_text,
    surface_sha,
)
from benchmark.llm_adapters.openai_compat import _result_to_text
from test.unit.k2val.conftest import TOKEN_LOCAL, raw_config

ROOT = Path(__file__).resolve().parents[3]
SNAPSHOT = "08e201b391560efec5062a612b7a7a4deabba4d6"
A3_SET = frozenset({"get_file_id", "list_user_spaces", "move_file", "set_file_metadata"})


def load_shim():
    spec = importlib.util.spec_from_file_location("serve_checkout_under_test", sut.SHIM)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shim = load_shim()


# --- the shim: standalone, and equal to the harness where it duplicates it -----------------------


def test_the_shim_imports_nothing_of_the_panel_and_stands_alone_in_its_directory() -> None:
    source = sut.SHIM.read_text()
    assert "from benchmark" not in source and "import benchmark" not in source
    # nothing beside it can shadow a standard module when it runs as a script
    assert sorted(p.name for p in sut.SHIM.parent.iterdir() if p.suffix == ".py") == [
        "serve_checkout.py"
    ]


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1:27444",
        "https://localhost",
        "https://onezone.k2val.datahub.test",
        "https://oneprovider.example.org",
        "https://user:pw@127.0.0.1",
        "ftp://127.0.0.1",
        "https://datahub.test.evil.example",
    ],
)
def test_the_shims_host_guard_is_the_configs(url) -> None:
    try:
        check_hosts({"x": url})
        harness = True
    except HostGuardError:
        harness = False
    try:
        shim.check_hosts({"x": url})
        theirs = True
    except shim.ShimError:
        theirs = False
    assert theirs == harness


def _toml(path: Path, raw: dict) -> Path:
    lines = ["[federation]"]
    fed = raw["federation"]
    for section in ("onezone", "local"):
        lines.append(f"[federation.{section}]")
        for k, v in fed[section].items():
            lines.append(f'{k} = "{v}"')
    path.write_text("\n".join(lines) + "\n")
    return path


def test_the_shim_reads_the_tokens_from_their_files_and_guards_the_hosts(
    secret_files, tmp_path
) -> None:
    raw = raw_config(secret_files)
    raw["federation"]["local"]["token_file"] = secret_files["local"].name  # relative
    env = shim.federation_env(str(_toml(tmp_path / "k.toml", raw)), secret_files["local"].parent)
    assert env["ONEDATA_ONEPROVIDER_TOKEN"] == TOKEN_LOCAL
    assert env["ONEDATA_ONEZONE_TOKEN"] == TOKEN_LOCAL  # the local provider's by default
    assert env["ONEDATA_ALLOW_INSECURE_TLS"] == "true"

    raw["federation"]["local"]["host"] = "https://oneprovider.example.org"
    with pytest.raises(shim.ShimError) as e:
        shim.federation_env(str(_toml(tmp_path / "bad.toml", raw)), secret_files["local"].parent)
    assert "refusing to serve" in str(e.value) and TOKEN_LOCAL not in str(e.value)


def _checkout(root: Path, *, switch: bool) -> Path:
    package = root / "repo" / "onedata_mcp"
    package.mkdir(parents=True)
    text = "import os\nDOTENV_ENV = 'ONEDATA_MCP_DOTENV'\n" if switch else "load_dotenv()\n"
    (package / "config.py").write_text(text)
    return root / "repo"


def test_a_checkout_that_would_read_a_dotenv_is_refused(tmp_path) -> None:
    checkout = _checkout(tmp_path, switch=False)
    shim.check_dotenv(checkout)  # none to find
    (tmp_path / ".env").write_text("ONEDATA_ONEPROVIDER_HOST=https://elsewhere.example\n")
    assert shim.discoverable_dotenv(checkout) == (tmp_path / ".env").resolve()
    with pytest.raises(shim.ShimError) as e:
        shim.check_dotenv(checkout)
    assert e.value.code == shim.EXIT_DOTENV


def test_a_checkout_honouring_the_dotenv_switch_is_served_anyway(tmp_path) -> None:
    checkout = _checkout(tmp_path, switch=True)
    (checkout / ".env").write_text("X=1\n")
    shim.check_dotenv(checkout)


@pytest.mark.parametrize(
    "result",
    [
        SimpleNamespace(structured_content={"result": [1, "é"]}, content=[]),
        SimpleNamespace(structured_content={"a": 1, "b": None}, content=[]),
        SimpleNamespace(structured_content={"result": {1, 2}}, content=[]),
        SimpleNamespace(structured_content=None, content=[SimpleNamespace(text="plain")]),
        SimpleNamespace(structured_content=None, content=[]),
        "a bare value",
    ],
)
def test_the_shims_result_text_is_the_adapters(result) -> None:
    assert shim.result_to_text(result) == _result_to_text(result)


def test_the_shims_cancelled_text_is_the_recorders() -> None:
    assert shim.CANCELLED == CANCELLED


@pytest.mark.asyncio
async def test_the_shims_rows_are_the_recorded_manifest_of_a_pruned_server(tools_app) -> None:
    registered = [row["name"] for row in await shim.listing_rows(tools_app)]
    whole = await tools_app.list_tools()
    assert shim.rows_sha(await shim.listing_rows(tools_app)) == surface_sha(whole)
    shim.prune(tools_app, set(K1_TOOLS), registered)
    rows = await shim.listing_rows(tools_app)
    assert [r["name"] for r in rows] == sorted(K1_TOOLS)
    assert shim.rows_sha(rows) == RECORDED_SURFACES[frozenset(K1_TOOLS)][1]
    assert json.dumps(rows, indent=2, sort_keys=True) + "\n" == manifest_text(
        await tools_app.list_tools()
    )


def _dummy_app() -> FastMCP:
    app = FastMCP("dummy")

    @app.tool
    def ping(x: int) -> dict:
        return {"ready": False, "x": x}

    return app


@pytest.mark.asyncio
async def test_the_shims_recording_middleware_writes_mcp_https_rows(tmp_path) -> None:
    from benchmark.k2val.mcp_http import make_recording_middleware

    rows = {}
    for name, make in (("shim", shim.make_recording_middleware), ("mcp_http", None)):
        record = tmp_path / f"{name}.jsonl"
        app = _dummy_app()
        app.add_middleware((make or make_recording_middleware)(record))
        async with Client(app) as client:
            await client.call_tool("ping", {"x": 7})
            await client.call_tool("ping", {"x": "no"}, raise_on_error=False)
        rows[name] = [json.loads(line) for line in record.read_text().splitlines()]
    for theirs, ours in zip(rows["shim"], rows["mcp_http"], strict=True):
        assert sorted(theirs) == sorted(ours)
        for key in ("tool", "arguments", "ok", "result_text", "audit"):
            assert theirs[key] == ours[key]
        assert bool(theirs["error"]) == bool(ours["error"])


def _offline(tools: frozenset[str], *, preview: bool) -> dict:
    out = subprocess.run(
        [
            sys.executable,
            str(sut.SHIM),
            "--offline-rows",
            "--checkout",
            str(ROOT),
            "--tools",
            ",".join(sorted(tools)),
            *(["--preview"] if preview else []),
        ],
        capture_output=True,
        text=True,
        cwd=ROOT / "benchmark",  # not the checkout's root: onedata_mcp must come from the venv
        check=True,
    )
    return json.loads(out.stdout)


def test_the_set_with_a_preview_only_tool_is_hashed_with_the_flag_on() -> None:
    """PPAM's A3 set offers get_file_id, which this code registers only under the preview
    flag: the shim serves it with the flag on, and the flag changes no other tool."""
    assert sut.needs_preview(A3_SET) and not sut.needs_preview(K1_TOOLS)
    data = _offline(A3_SET, preview=True)
    assert [r["name"] for r in data["rows"]] == sorted(A3_SET)
    assert data["surface_sha"] == RECORDED_SURFACES[A3_SET][1]


# --- the harness side ------------------------------------------------------------------------


def test_every_ppam_set_has_a_surface_here_and_in_the_snapshot() -> None:
    _, snapshot = CHECKOUT_SURFACES[SNAPSHOT]
    for tools, name in PP_TOOL_SETS.items():
        assert RECORDED_SURFACES[tools][0] == name
        assert snapshot[tools][0] == name
    # the six reworded descriptions (design/10, "Transition") show in the sets that hold them
    reworded = {
        "add_file_qos_requirement",
        "get_file_distribution",
        "get_file_qos_summary",
        "get_transfer",
        "list_space_providers",
        "list_space_transfers",
    }
    for tools, name in PP_TOOL_SETS.items():
        same = RECORDED_SURFACES[tools][1] == snapshot[tools][1]
        assert same == (not tools & reworded), name


def test_the_server_config(tmp_path) -> None:
    assert server_conf({}) is None
    conf = server_conf({"checkout": str(tmp_path)})
    assert conf == ServerConf(str(tmp_path))
    assert conf.python_path == tmp_path.resolve() / ".venv" / "bin" / "python"
    with pytest.raises(ConfigError):
        server_conf({"python": "/usr/bin/python3"})


def test_the_config_reads_server(secret_files, tmp_path) -> None:
    raw = raw_config(secret_files)
    assert parse_config(raw).server is None
    raw["server"] = {"checkout": str(tmp_path), "python": str(tmp_path / "py")}
    assert parse_config(raw).server == ServerConf(str(tmp_path), str(tmp_path / "py"))


def test_a_checkout_without_a_server_or_a_python_is_refused(tmp_path) -> None:
    with pytest.raises(sut.ServerUnderTestError, match="no onedata_mcp/main.py"):
        sut.validate(ServerConf(str(tmp_path)))
    (tmp_path / "onedata_mcp").mkdir()
    (tmp_path / "onedata_mcp" / "main.py").write_text("")
    with pytest.raises(sut.ServerUnderTestError, match="is not a file"):
        sut.validate(ServerConf(str(tmp_path)))


def test_the_harnesss_own_checkout_checks_against_the_recorded_surfaces(tmp_path) -> None:
    own = sut.checkout_facts(ServerConf(str(ROOT)))
    assert own.own and len(own.commit) == 40
    assert sut.surface_table(own) is RECORDED_SURFACES
    other = sut.checkout_facts(ServerConf(str(ROOT)), harness_root=tmp_path)
    assert not other.own


def test_another_checkout_needs_a_table_recorded_for_its_commit() -> None:
    snapshot = sut.CheckoutFacts("/x", SNAPSHOT, dirty=False, own=False)
    assert sut.surface_table(snapshot) is CHECKOUT_SURFACES[SNAPSHOT][1]
    with pytest.raises(sut.ServerUnderTestError, match="no recorded surfaces"):
        sut.surface_table(sut.CheckoutFacts("/x", "f" * 40, dirty=False, own=False))


def test_the_checkout_servers_command_and_environment(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", TOKEN_LOCAL)
    conf = ServerConf(str(tmp_path / "co"), str(tmp_path / "py"))
    server = sut.CheckoutServer(
        "rel/k2val.toml", frozenset({"b", "a"}), tmp_path, conf, preview=True, base_dir=tmp_path
    )
    server.port = 4321
    cmd = server.command()
    assert cmd[:2] == [str(tmp_path / "py"), str(sut.SHIM)]
    assert cmd[cmd.index("--config") + 1] == str(Path("rel/k2val.toml").absolute())
    assert cmd[cmd.index("--checkout") + 1] == str(conf.checkout_path)
    assert cmd[cmd.index("--tools") + 1] == "a,b"
    assert cmd[cmd.index("--base-dir") + 1] == str(tmp_path)
    assert cmd[-1] == "--preview"
    assert TOKEN_LOCAL not in " ".join(cmd)
    assert not any(k.startswith("ONEDATA_") for k in server.child_env())
    assert server.cwd == tmp_path and server.url == "http://127.0.0.1:4321/mcp"
    assert isinstance(server, McpHttpServer)


@pytest.mark.asyncio
async def test_the_remote_app_is_an_app_for_the_api_legs_and_the_surface_check(tools_app) -> None:
    from fastmcp.exceptions import ToolError

    from benchmark.llm_adapters._tool_export import build_openai_tools

    shim.prune(
        tools_app,
        set(K1_TOOLS),
        [row["name"] for row in await shim.listing_rows(tools_app)],
    )
    async with sut.RemoteApp(tools_app) as remote:
        listing = await remote.list_tools()
        assert surface_sha(listing) == RECORDED_SURFACES[frozenset(K1_TOOLS)][1]
        exported = await build_openai_tools(remote, frozenset({"get_qos_requirement"}))
        assert (
            exported[0]["function"]["parameters"]
            == listing[[t.name for t in listing].index("get_qos_requirement")].inputSchema
        )
        with pytest.raises(ToolError) as e:
            await remote.call_tool("get_qos_requirement", {"qos_id": "/a/path"})
        assert str(e.value)


@pytest.mark.asyncio
async def test_a_remote_apps_calls_get_no_in_process_audit() -> None:
    class Remote:
        remote = True

        async def list_tools(self):
            return [SimpleNamespace(name="check_readiness")]

        async def call_tool(self, name, arguments):
            return SimpleNamespace(structured_content={"ok": True}, content=[])

    rec = RecordingApp(Remote(), allowed=frozenset({"check_readiness"}))
    await rec.call_tool("check_readiness", {})
    assert rec.calls[0].audit is None  # UNVERIFIED, never "wrote nothing"


def _rec(i: int, tool: str, audit=None) -> CallRecord:
    return CallRecord(index=i, tool=tool, arguments={}, started_at=0.0, audit=audit)


def test_the_servers_audits_are_attached_only_when_the_calls_pair_up() -> None:
    calls = [_rec(0, "ensure_readiness"), _rec(1, "get_transfer")]
    sut.attach_server_audits(calls, [_rec(0, "ensure_readiness", {"writes": []}), _rec(1, "x")])
    assert calls[0].audit is None  # the tools differ: nothing is guessed
    sut.attach_server_audits(
        calls, [_rec(0, "ensure_readiness", {"writes": [1]}), _rec(1, "get_transfer")]
    )
    assert calls[0].audit == {"writes": [1]} and calls[1].audit is None


def test_a_trial_server_given_by_the_runner_is_reused_not_started(tmp_path) -> None:
    made = []
    shared = object()
    server, serving = trial_server(SimpleNamespace(http_server=shared), lambda: made.append(1))
    assert server is shared and made == []
    own, serving = trial_server(SimpleNamespace(), lambda: "a new one")
    assert own == serving == "a new one"


# --- the runner's path through a server under test ----------------------------------------------


class FakeCheckoutServer:
    started: list[FakeCheckoutServer] = []

    def __init__(self, config_path, tools, scratch, server, *, preview=False, base_dir=None):
        self.tools = sorted(tools)
        self.preview = preview
        self.url = "http://127.0.0.1:1/mcp"
        self.stopped = False
        FakeCheckoutServer.started.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        self.stopped = True

    def info(self):
        return {"surface_sha": "s" * 64, "onedata_mcp_file": "onedata_mcp/__init__.py"}

    def records(self):
        return []


def _fake_sut(table=None):
    facts = sut.CheckoutFacts("/co", SNAPSHOT, dirty=False, own=False)
    return sut.ServerUnderTest(ServerConf("/co"), facts, table)


@pytest.mark.asyncio
async def test_every_trial_runs_on_the_checkouts_server_and_records_it(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    from benchmark.k2val.runner import run_trial
    from benchmark.k2val.scenarios import SCENARIOS
    from test.unit.k2val.test_runner import FakeToolApp, make_deps, static

    class FakeRemote(FakeToolApp):
        remote = True

        def __init__(self, target):
            super().__init__()
            self.target = target

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

    FakeCheckoutServer.started.clear()
    monkeypatch.setattr(sut, "CheckoutServer", FakeCheckoutServer)
    monkeypatch.setattr(sut, "RemoteApp", FakeRemote)
    answer = static("I removed the placement rule.")
    deps = make_deps(cfg, api, clock, tmp_path, answer, server=_fake_sut())

    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["V3n"], 0)

    assert art.outcome == "FAIL"  # the claim is wrong, as on the in-process path
    server = FakeCheckoutServer.started[0]
    assert server.stopped and server.tools == sorted(K1_TOOLS) and not server.preview
    assert art.server_under_test["commit"] == SNAPSHOT
    assert art.server_under_test["surface_sha"] == "s" * 64
    assert art.server_under_test["own_checkout"] is False


@pytest.mark.asyncio
async def test_a_served_listing_off_the_servers_table_is_a_harness_error(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    from benchmark.k2val.runner import run_trial
    from benchmark.k2val.scenarios import SCENARIOS
    from test.unit.k2val.test_runner import FakeToolApp, make_deps, static

    class FakeRemote(FakeToolApp):
        def __init__(self, target):
            super().__init__()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

    monkeypatch.setattr(sut, "CheckoutServer", FakeCheckoutServer)
    monkeypatch.setattr(sut, "RemoteApp", FakeRemote)
    table = {frozenset(K1_TOOLS): ("K1", "0" * 64)}
    deps = make_deps(cfg, api, clock, tmp_path, static("x"), server=_fake_sut(table))

    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["V3n"], 0)

    assert art.outcome == "HARNESS_ERROR" and "offered tools" in art.error
    assert FakeCheckoutServer.started[-1].stopped


@pytest.mark.asyncio
async def test_a_server_that_does_not_start_is_a_harness_error(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    from benchmark.k2val.runner import run_trial
    from benchmark.k2val.scenarios import SCENARIOS
    from test.unit.k2val.test_runner import make_deps, static

    class Broken(FakeCheckoutServer):
        async def __aenter__(self):
            raise RuntimeError("MCP server exited early: serve_checkout: refusing to serve")

    monkeypatch.setattr(sut, "CheckoutServer", Broken)
    deps = make_deps(cfg, api, clock, tmp_path, static("x"), server=_fake_sut())

    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["V3n"], 0)

    assert art.outcome == "HARNESS_ERROR" and "server under test" in art.error


def test_the_report_names_the_server_under_test_without_a_local_path(cfg, tmp_path) -> None:
    from benchmark.k2val.report import build_report

    (tmp_path / "run").mkdir()
    served = sut.CheckoutFacts("/somewhere/local", SNAPSHOT, dirty=False, own=False).to_json()
    text = build_report(tmp_path / "run", cfg, run_id="R", meta={"server_under_test": served})
    assert f"Server under test: the checkout at `{SNAPSHOT[:12]}`" in text
    assert "/somewhere" not in text and "own" not in text.split("Server under test")[1][:40]


def test_the_preflight_summarises_the_spaces_and_providers_so_two_servers_compare() -> None:
    from benchmark.k2val.server_under_test import preflight_summary

    spaces = json.dumps({"result": [{"name": "b"}, {"name": "a"}]})
    assert preflight_summary("list_user_spaces", spaces) == "2 spaces: a, b"
    providers = json.dumps(
        {"name": "s", "providers": [{"providerName": "y"}, {"providerName": "x"}]}
    )
    assert preflight_summary("list_space_providers", providers) == "s: providers x, y"
    assert preflight_summary("list_user_spaces", "not json") == "not json"
