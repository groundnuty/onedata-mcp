"""The server under test (design/21): the shim that serves a checkout's server, the harness side
(the checkout's facts, its surface table, the server process, the client), and the runner's
path through it. No network, no federation: an offline listing runs the shim on this checkout
with a dummy provider, as scripts/tools_manifest.py does."""

from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import json
import os
import subprocess
import sys
import time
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
    PANEL_TOOL_SETS,
    RECORDED_SURFACES,
    manifest_text,
    surface_problem,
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
    found = shim.discoverable_dotenv(checkout / "onedata_mcp")
    assert found is not None and found.resolve() == (tmp_path / ".env").resolve()
    with pytest.raises(shim.ShimError) as e:
        shim.check_dotenv(checkout)
    assert e.value.code == shim.EXIT_DOTENV


def test_a_dotenv_above_the_checkouts_linked_path_is_found_too(tmp_path) -> None:
    """python-dotenv walks up the path the module was imported by, links NOT resolved: a `.env`
    above a link to the checkout counts, though it is not above the checkout itself."""
    real = _checkout(tmp_path / "real", switch=False)
    above = tmp_path / "above"
    above.mkdir()
    (above / ".env").write_text("X=1\n")
    link = above / "repo"
    link.symlink_to(real)
    assert shim.discoverable_dotenv(real.resolve() / "onedata_mcp") is None
    assert shim.discoverable_dotenv(link / "onedata_mcp") == above / ".env"
    shim.check_dotenv(real.resolve())  # the resolved path alone finds nothing
    with pytest.raises(shim.ShimError) as e:  # the path the module is imported by does
        shim.check_dotenv(real.resolve(), link / "onedata_mcp")
    assert e.value.code == shim.EXIT_DOTENV
    # and the other way round: a .env above the target, reached through the link
    (above / ".env").unlink()
    (tmp_path / "real" / ".env").write_text("X=1\n")
    assert shim.discoverable_dotenv(link / "onedata_mcp") == tmp_path / "real" / ".env"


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
    rows, sha = sut.offline_rows(ROOT, Path(sys.executable), tools, preview=preview)
    return {"rows": rows, "surface_sha": sha}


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
    # the six reworded descriptions (design/10, "Transition") show in the sets that hold them,
    # since the fourth batch (design/24, M-86) download_file's and create_file's, and since the
    # fifth (design/25, M-12) list_files_recursively's `prefix` field, and since the sixteenth
    # (design/44, M-142) get_file_metadata's `metadata_types`, and since design/60 (M-180)
    # move_file's and set_file_metadata's
    reworded = {
        "add_file_qos_requirement",
        "get_file_distribution",
        "get_file_qos_summary",
        "get_transfer",
        "list_space_providers",
        "list_space_transfers",
        "download_file",
        "create_file",
        "list_files_recursively",
        "get_file_metadata",
        "move_file",
        "set_file_metadata",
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


PINNED_MASTER = "c5a47c489744da53e4f9bb3c9e3634c12d8bb10f"
# the tree id of onedata_mcp/ at c5a47c4, at e415e8d (where the earlier backfills ran) and at the
# commit this table was recorded on (`git rev-parse <commit>:onedata_mcp`, design/23)
PINNED_TREE = "0d6a72a641e946e95b63c1f900985e438856ceda"
# the panel's six sets, as c5a47c4 serves them: the first 12 characters of each, the values the
# earlier backfills recorded at e415e8d (design/20, "Results")
PINNED_PANEL = {
    "K1": "a8c35f7a5afa",
    "K2": "a93f06217da5",
    "FILE_TOOLS": "c030429d0e04",
    "ST7_TOOLS": "76995017fe99",
    "RC_TOOLS": "99f5acb51507",
    "RE_TOOLS": "6b0a76ea0a99",
}


def test_the_pinned_master_server_is_accepted_as_another_checkout() -> None:
    """The (a) server is pinned to master at #72, c5a47c4 (design/21, design/23), for every
    config, while the harness moves on: there it is not the harness's own checkout, so it needs
    a recorded table. PPAM's sets hash as this code's did (`make k2val-surfaces ROOT=<checkout at
    c5a47c4>`, design/21), and the panel's six sets are recorded for it too (`PANEL=1`): a panel
    scenario offers one of them, and a set with no record is a HARNESS_ERROR. The table is its
    own, not a reference to this code's: master's surfaces may move on, the pinned server's do
    not."""
    pinned = sut.CheckoutFacts("/x", PINNED_MASTER, dirty=False, own=False)
    table = sut.surface_table(pinned)
    assert set(table) == set(PP_TOOL_SETS) | set(PANEL_TOOL_SETS)
    assert all(table[tools][0] == name for tools, name in PP_TOOL_SETS.items())
    assert all(table[tools][0] == name for tools, name in PANEL_TOOL_SETS.items())
    _, snapshot = CHECKOUT_SURFACES[SNAPSHOT]
    by_name = {name: table[tools][1] for tools, name in PP_TOOL_SETS.items()}
    # two sets that differ from the snapshot (reworded descriptions), as c5a47c4 serves them
    assert by_name["PPAM_A5"].startswith("4d971a8cbce9")
    assert by_name["PPAM_P1"].startswith("f1e3f424389b")
    p1 = next(tools for tools, name in PP_TOOL_SETS.items() if name == "PPAM_P1")
    assert by_name["PPAM_P1"] != snapshot[p1][1]
    assert CHECKOUT_SURFACES[PINNED_MASTER][1] is table


def test_the_pinned_servers_table_records_the_panels_six_sets_by_their_own_values() -> None:
    """A panel scenario offers K1, K2, FILE_TOOLS, ST7_TOOLS, RC_TOOLS or RE_TOOLS. Run against
    the pinned checkout from a harness that is not at its commit, each is checked against the
    pinned table; without a record the set is refused (`no recorded surface hash`), and every
    trial of the run ends in a HARNESS_ERROR."""
    table = CHECKOUT_SURFACES[PINNED_MASTER][1]
    assert len(PANEL_TOOL_SETS) == 6 and set(PANEL_TOOL_SETS.values()) == set(PINNED_PANEL)
    assert not set(PANEL_TOOL_SETS) & set(PP_TOOL_SETS)  # no set is in both lists
    for tools, name in PANEL_TOOL_SETS.items():
        assert table[tools][0] == name
        assert table[tools][1].startswith(PINNED_PANEL[name]) and len(table[tools][1]) == 64
    # a set that is not recorded is a problem, whatever the listing says
    listing = [SimpleNamespace(name="x", description="d", inputSchema={}, annotations=None)]
    _, problem = surface_problem(listing, frozenset({"x"}), table)
    assert problem is not None and "no recorded surface hash" in problem


def test_the_pinned_servers_panel_records_do_not_follow_masters(monkeypatch) -> None:
    """Master's own table moves with every accommodation batch (K1, K2 and the file and
    readiness sets); the pinned server's must not, or a newer harness would check the old
    server's surface against the new one's hash."""
    from benchmark.k2val import surfaces

    table = CHECKOUT_SURFACES[PINNED_MASTER][1]
    before = {tools: table[tools][1] for tools in PANEL_TOOL_SETS}
    moved = {tools: (name, "f" * 64) for tools, (name, _) in surfaces.RECORDED_SURFACES.items()}
    monkeypatch.setattr(surfaces, "RECORDED_SURFACES", moved)
    own = sut.CheckoutFacts("/x", "a" * 40, dirty=False, own=True)
    assert sut.surface_table(own) is moved  # master's table is the moved one ...
    pinned = sut.CheckoutFacts("/x", PINNED_MASTER, dirty=False, own=False)
    after = sut.surface_table(pinned)
    assert {tools: after[tools][1] for tools in PANEL_TOOL_SETS} == before  # ... the pinned is not


def _onedata_mcp_tree() -> str | None:
    """This checkout's `onedata_mcp/` tree id, or None when it has changes against it."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True, timeout=30
        ).stdout.strip()

    try:
        if git("status", "--porcelain", "--untracked-files=all", "--", "onedata_mcp"):
            return None
        return git("rev-parse", "HEAD:onedata_mcp")
    except (OSError, subprocess.SubprocessError):
        return None


@pytest.mark.skipif(
    _onedata_mcp_tree() != PINNED_TREE,
    reason="this checkout's onedata_mcp/ is no longer the tree of c5a47c4 (or has changes): the "
    "pinned values cannot be re-derived from here; recompute them from a checkout at c5a47c4 "
    "(`make k2val-surfaces ROOT=<checkout> PANEL=1`)",
)
@pytest.mark.parametrize("name", sorted(PINNED_PANEL))
def test_while_this_code_is_the_pinned_tree_it_serves_the_pinned_panel_surfaces(name) -> None:
    """The recorded values are what the server serves, checked here while `onedata_mcp/` is the
    tree of c5a47c4 (the identity design/23 relies on)."""
    tools = next(t for t, n in PANEL_TOOL_SETS.items() if n == name)
    table = CHECKOUT_SURFACES[PINNED_MASTER][1]
    served = _offline(tools, preview=sut.needs_preview(tools))["surface_sha"]
    assert served == table[tools][1]


def test_the_hashes_command_adds_the_panels_sets_only_on_request(monkeypatch, capsys) -> None:
    seen: list[frozenset[str]] = []

    def fake_rows(checkout, python, tools, *, preview):
        seen.append(frozenset(tools))
        return [], "0" * 64

    monkeypatch.setattr(sut, "offline_rows", fake_rows)
    monkeypatch.setattr(sut, "validate", lambda conf: None)
    monkeypatch.setattr(
        sut, "checkout_facts", lambda conf: sut.CheckoutFacts("/x", "c" * 40, False, False)
    )
    assert sut.hashes_main(["--checkout", "/x", "--python", "/x/py"]) == 0
    assert set(seen) == set(PP_TOOL_SETS)
    seen.clear()
    assert sut.hashes_main(["--checkout", "/x", "--python", "/x/py", "--panel"]) == 0
    assert set(seen) == set(PP_TOOL_SETS) | set(PANEL_TOOL_SETS)
    names = {line.split("\t")[0] for line in capsys.readouterr().out.splitlines()[1:]}
    assert set(PANEL_TOOL_SETS.values()) <= names


def test_another_checkout_needs_a_table_recorded_for_its_commit() -> None:
    snapshot = sut.CheckoutFacts("/x", SNAPSHOT, dirty=False, own=False)
    assert sut.surface_table(snapshot) is CHECKOUT_SURFACES[SNAPSHOT][1]
    with pytest.raises(sut.ServerUnderTestError, match="no recorded surfaces"):
        sut.surface_table(sut.CheckoutFacts("/x", "f" * 40, dirty=False, own=False))


LEAKY_ENV = {
    "ONEDATA_ONEPROVIDER_TOKEN": TOKEN_LOCAL,
    "HTTPS_PROXY": "http://proxy.invalid:1",
    "https_proxy": "http://proxy.invalid:1",
    "ALL_PROXY": "socks5://proxy.invalid:1",
    "PYTHONPATH": "/somewhere/else",
    "PYTHONSTARTUP": "/somewhere/start.py",
    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://otel.invalid",
    "FASTMCP_PORT": "1",
    "MCP_PORT": "1",
    "HOME": "/nonexistent-home",
    "ANTHROPIC_API_KEY": "sk-not-for-the-server",
}
KEPT_ENV = {
    "PATH": "/usr/bin:/bin",
    "SSL_CERT_FILE": "/ca/bundle.pem",
    "LANG": "C.UTF-8",
    "LC_ALL": "C.UTF-8",
    "TMPDIR": "/tmp/x",
    "ONEDATA_MCP_COPY_MAX_MB": "5",  # copy_file's limit in the harness (design/39)
}


def test_the_checkout_servers_command_and_environment(tmp_path, monkeypatch) -> None:
    for k, v in {**LEAKY_ENV, **KEPT_ENV}.items():
        monkeypatch.setenv(k, v)
    conf = ServerConf(str(tmp_path / "co"), str(tmp_path / "py"))
    server = sut.CheckoutServer(
        "rel/k2val.toml", frozenset({"b", "a"}), tmp_path, conf, preview=True, base_dir=tmp_path
    )
    server.port = 4321
    cmd = server.command()
    assert cmd[:3] == [str(tmp_path / "py"), "-I", str(sut.SHIM)]
    assert cmd[cmd.index("--config") + 1] == str(Path("rel/k2val.toml").absolute())
    assert cmd[cmd.index("--checkout") + 1] == str(conf.checkout_path)
    assert cmd[cmd.index("--tools") + 1] == "a,b"
    assert cmd[cmd.index("--base-dir") + 1] == str(tmp_path)
    assert cmd[cmd.index("--auth-token-file") + 1] == str(tmp_path / "mcp-auth-token")
    assert cmd[cmd.index("--parent-pid") + 1] == str(os.getpid())
    assert "--port" not in cmd  # the server binds its own
    assert cmd[-1] == "--preview"
    assert TOKEN_LOCAL not in " ".join(cmd)
    assert server.child_env() == KEPT_ENV  # nothing else of the harness's environment
    assert server.cwd == tmp_path and server.url == "http://127.0.0.1:4321/mcp"
    assert isinstance(server, McpHttpServer)


def test_the_shim_keeps_the_allow_listed_environment_only() -> None:
    assert shim.allowed_env({**LEAKY_ENV, **KEPT_ENV, "LC_CTYPE": "C"}) == {
        **KEPT_ENV,
        "LC_CTYPE": "C",
    }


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


def _span(i: int, tool: str, start: float, end: float, audit=None) -> CallRecord:
    return CallRecord(index=i, tool=tool, arguments={}, started_at=start, ended_at=end, audit=audit)


def test_overlapping_calls_of_one_tool_get_no_audit_rather_than_a_guessed_one() -> None:
    """The server writes a call's record when it ends: a long call A and a short call B of the
    same tool, run at once, are recorded B first. Pairing by order would swap their audits."""
    calls = [
        _span(0, "ensure_readiness", 0.0, 10.0),
        _span(1, "ensure_readiness", 1.0, 2.0),
        _span(2, "check_readiness", 11.0, 12.0),
    ]
    records = [
        _span(0, "ensure_readiness", 1.0, 2.0, {"for": "B"}),
        _span(1, "ensure_readiness", 0.0, 10.0, {"for": "A"}),
        _span(2, "check_readiness", 11.0, 12.0, {"for": "C"}),
    ]
    sut.attach_server_audits(calls, records)
    assert calls[0].audit is None and calls[1].audit is None
    assert calls[2].audit == {"for": "C"}  # another tool's, unambiguous, still paired
    # one after the other, the same tool pairs up as before
    calls = [_span(0, "ensure_readiness", 0.0, 1.0), _span(1, "ensure_readiness", 2.0, 3.0)]
    records = [
        _span(0, "ensure_readiness", 0.0, 1.0, {"n": 1}),
        _span(1, "ensure_readiness", 2.0, 3.0, {"n": 2}),
    ]
    sut.attach_server_audits(calls, records)
    assert [c.audit for c in calls] == [{"n": 1}, {"n": 2}]


@pytest.mark.asyncio
async def test_a_trial_server_given_by_the_runner_is_reused_not_started(tmp_path) -> None:
    class Shared:
        entered = exited = 0

        async def __aenter__(self):
            Shared.entered += 1
            return self

        async def __aexit__(self, *exc):
            Shared.exited += 1

    made = []
    shared = Shared()
    server, serving = trial_server(SimpleNamespace(http_server=shared), lambda: made.append(1))
    assert server is shared and made == []
    # the leg enters `serving`, which neither starts nor stops the runner's server
    assert isinstance(serving, contextlib.nullcontext)
    async with serving as got:
        assert got is shared
    assert Shared.entered == Shared.exited == 0
    own, serving = trial_server(SimpleNamespace(), lambda: "a new one")
    assert own == serving == "a new one"


# --- the runner's path through a server under test ----------------------------------------------


class FakeCheckoutServer:
    started: list[FakeCheckoutServer] = []

    def __init__(
        self, config_path, tools, scratch, server, *, preview=False, base_dir=None, gates=()
    ):
        self.tools = sorted(tools)
        self.gates = gates
        self.preview = preview
        self.url = "http://127.0.0.1:1/mcp"
        self.auth_token = "t" * 43
        self.client_surface_sha = "s" * 64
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
        made: list = []

        def __init__(self, target, **kwargs):
            super().__init__()
            self.target = target
            self.kwargs = kwargs
            FakeRemote.made.append(self)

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
    # the API leg's client is the server's, with the trial's token and a call timeout
    (remote,) = FakeRemote.made
    assert remote.target == server.url
    assert remote.kwargs["auth"] == server.auth_token
    assert remote.kwargs["call_timeout_s"] == cfg.limits.tool_call_cap_s + sut.CALL_MARGIN_S


@pytest.mark.asyncio
async def test_a_trial_runs_on_a_listing_that_matches_the_checkouts_own_table(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    """The positive side of the table check: a server whose surface is NOT the harness's
    (another checkout's descriptions) runs, when its listing hashes to that checkout's table."""
    from benchmark.k2val.runner import run_trial
    from benchmark.k2val.scenarios import SCENARIOS
    from test.unit.k2val.test_runner import FakeToolApp, make_deps, static

    class Reworded(FakeToolApp):
        remote = True

        def __init__(self, target, **kwargs):
            super().__init__()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def list_tools(self):
            return [
                SimpleNamespace(
                    name=t.name, description="older words", inputSchema={}, annotations=None
                )
                for t in await super().list_tools()
            ]

    listing = [t for t in await Reworded("x").list_tools() if t.name in K1_TOOLS]
    theirs = surface_sha(listing)
    assert theirs != RECORDED_SURFACES[frozenset(K1_TOOLS)][1]
    monkeypatch.setattr(sut, "CheckoutServer", FakeCheckoutServer)
    monkeypatch.setattr(sut, "RemoteApp", Reworded)
    table = {frozenset(K1_TOOLS): ("K1", theirs)}
    deps = make_deps(cfg, api, clock, tmp_path, static("x"), server=_fake_sut(table))

    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["V3n"], 0)

    assert art.outcome != "HARNESS_ERROR", art.error
    assert art.offered_surface_sha == theirs


@pytest.mark.asyncio
async def test_a_served_listing_off_the_servers_table_is_a_harness_error(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    from benchmark.k2val.runner import run_trial
    from benchmark.k2val.scenarios import SCENARIOS
    from test.unit.k2val.test_runner import FakeToolApp, make_deps, static

    class FakeRemote(FakeToolApp):
        def __init__(self, target, **kwargs):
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


# --- the review round (2026-12-17): token, origin, masking, state, timeouts ---------------------


def _secret_file(path: Path, value: str, mode: int = 0o600) -> Path:
    path.write_text(value)
    path.chmod(mode)
    return path


def test_the_auth_token_is_read_once_from_a_private_file_only(tmp_path) -> None:
    token = "a" * 43
    good = _secret_file(tmp_path / "t", token)
    assert shim.read_auth_token(str(good)) == token
    assert not good.exists()  # read once: it lives in the two processes only
    for bad, why in (
        (_secret_file(tmp_path / "open", token, 0o644), "0600"),
        (_secret_file(tmp_path / "short", "abc"), "too short"),
    ):
        with pytest.raises(shim.ShimError, match=why):
            shim.read_auth_token(str(bad))
    link = tmp_path / "link"
    link.symlink_to(_secret_file(tmp_path / "target", token))
    with pytest.raises(shim.ShimError, match="0600 regular file"):
        shim.read_auth_token(str(link))
    with pytest.raises(shim.ShimError, match="cannot read"):
        shim.read_auth_token(str(tmp_path / "missing"))


@pytest.mark.asyncio
async def test_bearer_auth_refuses_and_counts_a_request_without_the_token(tmp_path) -> None:
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["type"])
        if scope["type"] == "http":
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

    refused = tmp_path / "refused.jsonl"
    guarded = shim.BearerAuth(app, token="t" * 43, refused=refused)

    async def request(headers):
        sent = []

        async def send(message):
            sent.append(message)

        await guarded({"type": "http", "method": "POST", "path": "/mcp", "headers": headers},
                      None, send)  # fmt: skip
        return sent[0]["status"]

    assert await request([]) == 401
    assert await request([(b"authorization", b"Bearer wrong")]) == 401
    assert await request([(b"Authorization", f"Bearer {'t' * 43}".encode())]) == 200
    await guarded({"type": "lifespan"}, None, None)  # lifespan passes untouched
    assert seen == ["http", "lifespan"]
    rows = [json.loads(line) for line in refused.read_text().splitlines()]
    assert [r["had_header"] for r in rows] == [False, True]
    assert "wrong" not in refused.read_text()  # no header value is kept


@pytest.mark.asyncio
async def test_the_shim_masks_the_tokens_in_records_and_in_what_the_client_gets(
    tmp_path, monkeypatch
) -> None:
    secret = "tok-" + "s3cr3t" * 4
    monkeypatch.setattr(shim, "SCRUB", shim.Scrubber())
    shim.SCRUB.add(secret)
    app = FastMCP("leaky")

    @app.tool
    def fails() -> str:
        raise ValueError(f"upstream said: bad token {secret}")

    @app.tool
    def echoes() -> dict:
        return {"header": f"X-Auth-Token: {secret}", "n": [secret]}

    record = tmp_path / "rec.jsonl"
    app.add_middleware(shim.make_recording_middleware(record))
    async with Client(app) as client:
        failed = await client.call_tool("fails", {}, raise_on_error=False)
        echoed = await client.call_tool("echoes", {})
    seen = json.dumps(
        [
            [getattr(c, "text", "") for c in failed.content],
            [getattr(c, "text", "") for c in echoed.content],
            echoed.structured_content,
        ]
    )
    assert secret not in seen and shim.MASK in seen
    assert secret not in record.read_text() and shim.MASK in record.read_text()
    rows = [json.loads(line) for line in record.read_text().splitlines()]
    assert rows[0]["ok"] is False and "bad token ***" in rows[0]["error"]
    assert rows[1]["ok"] is True and json.loads(rows[1]["result_text"])["n"] == ["***"]


def test_the_shims_streams_mask_what_is_printed(monkeypatch, capsys) -> None:
    monkeypatch.setattr(shim, "SCRUB", shim.Scrubber())
    shim.SCRUB.add("tok-SECRET-123456")
    stream = shim.ScrubbedStream(sys.stdout)
    stream.write("Traceback ... header tok-SECRET-123456\n")
    assert "tok-SECRET-123456" not in capsys.readouterr().out


def test_onedata_mcp_is_located_without_being_imported_and_must_be_the_checkouts(
    tmp_path,
) -> None:
    assert shim.locate_server(ROOT).resolve() == (ROOT / "onedata_mcp" / "__init__.py").resolve()
    other = tmp_path / "other"
    (other / "onedata_mcp").mkdir(parents=True)
    (other / "onedata_mcp" / "__init__.py").write_text("raise SystemExit('ran')\n")
    with pytest.raises(shim.ShimError) as e:
        shim.locate_server(other)
    assert e.value.code == shim.EXIT_NOT_THE_CHECKOUT


def test_the_preview_flag_resets_the_instructions_or_is_refused(tmp_path) -> None:
    mcp = SimpleNamespace(instructions="preview text")
    module = SimpleNamespace(mcp=mcp, _BASE_INSTRUCTIONS="base text")
    assert shim.reset_instructions(module, tmp_path, preview=False) is None
    assert shim.reset_instructions(module, tmp_path, preview=True) is True
    assert mcp.instructions == "base text"
    bare = SimpleNamespace(mcp=SimpleNamespace(instructions="x"))
    (tmp_path / "onedata_mcp").mkdir()
    (tmp_path / "onedata_mcp" / "main.py").write_text("x = 1\n")
    assert shim.reset_instructions(bare, tmp_path, preview=True) is False  # flag not read
    (tmp_path / "onedata_mcp" / "flags.py").write_text("os.environ['ONEDATA_MCP_EXPERIMENTAL']\n")
    with pytest.raises(shim.ShimError) as e:  # read, but no base text to reset to
        shim.reset_instructions(bare, tmp_path, preview=True)
    assert e.value.code == shim.EXIT_SURFACE


def test_master_reads_the_preview_flag_and_has_a_base_text_to_reset_to() -> None:
    """With `--preview`, master's instructions go back to its base text. (PPAM's snapshot reads
    no such flag: its A3 set's `get_file_id` is a plain tool there, and nothing is reset.)"""
    import onedata_mcp.main as master

    assert isinstance(master._BASE_INSTRUCTIONS, str) and shim.reads_preview_flag(ROOT)


def test_a_dirty_checkout_other_than_the_harnesss_is_refused_unless_allowed(
    monkeypatch, tmp_path
) -> None:
    def facts(dirty, own):
        return lambda conf, harness_root=None: sut.CheckoutFacts("/co", SNAPSHOT, dirty, own)

    monkeypatch.setattr(sut, "validate", lambda conf: None)
    monkeypatch.setattr(sut, "checkout_facts", facts(dirty=True, own=False))
    with pytest.raises(sut.ServerUnderTestError, match="allow_dirty"):
        sut.ServerUnderTest.resolve(ServerConf("/co"))
    assert sut.ServerUnderTest.resolve(ServerConf("/co", allow_dirty=True)).facts.dirty
    monkeypatch.setattr(sut, "checkout_facts", facts(dirty=True, own=True))
    sut.ServerUnderTest.resolve(ServerConf("/co"))  # the harness's own: recorded, not refused


def test_untracked_server_files_make_a_checkout_dirty(tmp_path) -> None:
    repo = tmp_path / "repo"
    (repo / "onedata_mcp").mkdir(parents=True)
    (repo / "onedata_mcp" / "main.py").write_text("")
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}  # fmt: skip
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x", "--no-gpg-sign"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True, env=env)
    clean = sut.checkout_facts(ServerConf(str(repo)), harness_root=tmp_path)
    assert not clean.dirty and not clean.own
    (repo / "notes.txt").write_text("not the server")  # untracked elsewhere: not dirty
    assert not sut.checkout_facts(ServerConf(str(repo)), harness_root=tmp_path).dirty
    (repo / "onedata_mcp" / "extra.py").write_text("x = 1\n")  # an untracked server module
    assert sut.checkout_facts(ServerConf(str(repo)), harness_root=tmp_path).dirty


def test_the_server_config_reads_allow_dirty(tmp_path) -> None:
    assert server_conf({"checkout": str(tmp_path), "allow_dirty": True}).allow_dirty
    assert not server_conf({"checkout": str(tmp_path)}).allow_dirty
    with pytest.raises(ConfigError):
        server_conf({"checkout": str(tmp_path), "allow_dirty": "yes"})
    with pytest.raises(ConfigError):
        server_conf({"allow_dirty": True})


def test_git_that_does_not_answer_is_an_error_not_a_hang(monkeypatch, tmp_path) -> None:
    def hang(*args, **kwargs):
        assert kwargs["timeout"] == sut.GIT_TIMEOUT_S
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(sut.subprocess, "run", hang)
    with pytest.raises(sut.ServerUnderTestError, match="did not answer"):
        sut._git(tmp_path, "rev-parse", "HEAD")


@pytest.mark.asyncio
async def test_a_remote_app_gives_up_on_a_server_that_never_answers() -> None:
    async def silent(reader, writer):
        await asyncio.sleep(3600)

    server = await asyncio.start_server(silent, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    t0 = time.monotonic()
    try:
        with pytest.raises(TimeoutError):
            await sut.RemoteApp(
                f"http://127.0.0.1:{port}/mcp", auth="t" * 43, step_timeout_s=0.5
            ).__aenter__()
    finally:
        server.close()
    assert time.monotonic() - t0 < 10


@pytest.mark.asyncio
async def test_a_remote_app_needs_the_token_for_a_url() -> None:
    with pytest.raises(ValueError, match="token"):
        await sut.RemoteApp("http://127.0.0.1:1/mcp").__aenter__()


@pytest.mark.asyncio
async def test_closing_a_remote_app_never_hangs_nor_raises(monkeypatch) -> None:
    class Stuck:
        async def __aexit__(self, *exc):
            await asyncio.sleep(3600)

    class Broken:
        async def __aexit__(self, *exc):
            raise RuntimeError("the session's task group failed")

    monkeypatch.setattr(sut, "TEARDOWN_TIMEOUT_S", 0.2)
    for client in (Stuck(), Broken()):
        app = sut.RemoteApp("http://127.0.0.1:1/mcp", auth="t" * 43)
        app._client = client
        t0 = time.monotonic()
        await app.__aexit__(None, None, None)  # returns: the server's stop runs next
        assert time.monotonic() - t0 < 5


@pytest.mark.asyncio
async def test_a_call_cancelled_while_it_runs_is_recorded_as_such(tmp_path) -> None:
    record = tmp_path / "rec.jsonl"
    middleware = shim.make_recording_middleware(record)
    context = SimpleNamespace(message=SimpleNamespace(name="ping", arguments={"x": 1}))

    async def cancelled(ctx):
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await middleware.on_call_tool(context, cancelled)
    (row,) = [json.loads(line) for line in record.read_text().splitlines()]
    assert row["tool"] == "ping" and row["ok"] is False and row["error"] == shim.CANCELLED
    assert row["started_at"] <= row["ended_at"]


def test_an_unexpected_failure_prints_its_traceback_with_the_tokens_masked(
    tmp_path, monkeypatch, capsys
) -> None:
    """A token of a real length (an Onedata access token is a few hundred characters): the
    traceback the shim prints is plain text, so the token is never wrapped across lines."""
    token = "MDAxY2xvY2F0aW9uIG9uZXpvbmUKMDAzYmlkZW50aWZpZXIg" * 6
    monkeypatch.setattr(shim, "SCRUB", shim.Scrubber())
    monkeypatch.setattr(shim, "scrub_output", lambda: None)

    def boom(args):
        shim.SCRUB.add(token)
        raise RuntimeError(f"the provider refused X-Auth-Token: {token}")

    monkeypatch.setattr(shim, "prepare", boom)
    code = shim.main(
        ["--config", "c", "--checkout", ".", "--tools", "a", "--record", "r", "--info", "i",
         "--auth-token-file", "t"]
    )  # fmt: skip
    err = capsys.readouterr().err
    assert code == shim.EXIT_ERROR
    assert "Traceback" in err and "RuntimeError" in err and token not in err and "***" in err
