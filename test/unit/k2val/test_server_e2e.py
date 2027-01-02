"""The trial's MCP server end to end: the real server process on loopback and a real client over
HTTP, for a checkout's server (`server_under_test.CheckoutServer`, the shim run by this checkout's
Python) and for the harness's own (`mcp_http.McpHttpServer`). No federation: the config points
at a closed local port, so a call fails before its request or because of it."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastmcp.exceptions import ToolError

from benchmark.k2val import server_under_test as sut
from benchmark.k2val.config import ServerConf
from benchmark.k2val.copy_scenarios import COPY_TOOLS
from benchmark.k2val.mcp_http import McpHttpError, McpHttpServer
from benchmark.k2val.protection import own_default
from benchmark.k2val.surfaces import RECORDED_SURFACES
from onedata_mcp.small_model_gates import GATES_ENV
from onedata_mcp.tool_call import NOTHING, ONCE_MORE
from test.unit.k2val.conftest import TOKEN_LOCAL, raw_config

ROOT = Path(__file__).resolve().parents[3]
SECRET = "tok-" + "e2e-s3cr3t" * 3
LEVEL = own_default()  # of delete protection: a server with levels refuses to start without one
NOWHERE = "https://127.0.0.1:9"  # passes the host guard; nothing listens there
A3_SET = frozenset({"get_file_id", "list_user_spaces", "move_file", "set_file_metadata"})
ACCEPT = {"Accept": "application/json, text/event-stream"}
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "e2e", "version": "0"},
    },
}

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="loopback servers, Linux")


async def _refusal(app: sut.RemoteApp, tool: str, arguments: dict) -> str:
    with pytest.raises(ToolError) as refused:
        await app.call_tool(tool, arguments)
    return str(refused.value)


def _token_file(tmp_path: Path) -> Path:
    token = tmp_path / "local.token"
    token.write_text(SECRET)
    token.chmod(0o600)
    return token


def _shim_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "k2val.toml"
    cfg.write_text(
        f'[federation]\n[federation.onezone]\nhost = "{NOWHERE}"\n'
        f'[federation.local]\nhost = "{NOWHERE}"\ntoken_file = "{_token_file(tmp_path)}"\n'
    )
    return cfg


def _scratch(tmp_path: Path, name: str = "scratch") -> Path:
    scratch = tmp_path / name
    scratch.mkdir(mode=0o700)
    return scratch


def _checkout_server(tmp_path: Path, tools=A3_SET, *, preview=True, name="scratch", gates=()):
    return sut.CheckoutServer(
        _shim_config(tmp_path),
        frozenset(tools),
        _scratch(tmp_path, name),
        ServerConf(str(ROOT), sys.executable),
        preview=preview,
        base_dir=tmp_path,
        gates=gates,
        protection=LEVEL,
    )


def _ended(server) -> bool:
    return server._proc is not None and server._proc.returncode is not None


def _alive(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except OSError:
        return False
    return state != "Z"


@pytest.mark.asyncio
async def test_a_checkout_server_serves_the_trials_token_only_and_writes_no_token(
    tmp_path, monkeypatch
) -> None:
    import onedata_mcp.main as master

    monkeypatch.setenv(GATES_ENV, "UnquoteRuleValues=true")  # not the server's: its own are given
    server = _checkout_server(tmp_path, gates=("CompleteOwnFile",))
    async with server:
        info = server.info()
        assert info["small_model_gates"] == ["CompleteOwnFile"]  # design/49, as it says itself
        # the port is the one the server bound and published, once its tool set was checked
        assert info["port"] == server.port and info["pid"] == server._proc.pid
        assert server.client_surface_sha == info["surface_sha"] == RECORDED_SURFACES[A3_SET][1]
        # the preview flag served get_file_id and nothing else: the base instructions
        assert info["preview"] is True and info["preview_reset"] is True
        base = hashlib.sha256(master._BASE_INSTRUCTIONS.encode()).hexdigest()
        assert info["instructions_sha"] == base
        assert not server.token_path.exists()  # read once, by the server
        async with httpx.AsyncClient(trust_env=False) as http:
            bare = await http.post(server.url, json=INITIALIZE, headers=ACCEPT)
            wrong = await http.post(
                server.url, json=INITIALIZE, headers={**ACCEPT, "Authorization": "Bearer nope"}
            )
        assert bare.status_code == wrong.status_code == 401
        assert server.refused() == 2
        async with sut.RemoteApp(server.url, auth=server.auth_token) as app:
            assert sorted(t.name for t in await app.list_tools()) == sorted(A3_SET)
            told = [
                await _refusal(app, "get_file_id", arguments)
                for arguments in ({}, {"file_path": "/s/f"}, {"path": "/s/f"})
            ]
        assert server.refused() == 2  # the client with the token was never refused
    assert _ended(server)
    calls = server.records()
    assert [(c.tool, c.ok) for c in calls] == [("get_file_id", False)] * 3
    # each row holds the error as the client got it, whichever middleware worded it
    assert [c.error for c in calls] == told
    assert "get_file_id has no input file_path" in told[1]
    assert told[2].endswith(f"connection_error (service: oneprovider). {NOTHING}{ONCE_MORE}")
    written = server.record_path.read_text() + (server.scratch / "mcp-server.log").read_text()
    assert SECRET not in written and server.auth_token not in written


@pytest.mark.asyncio
async def test_the_server_stops_when_the_trial_fails_or_is_cancelled(tmp_path) -> None:
    failing = _checkout_server(tmp_path, name="a")
    with pytest.raises(RuntimeError, match="the trial failed"):
        async with failing, sut.RemoteApp(failing.url, auth=failing.auth_token):
            raise RuntimeError("the trial failed")
    assert _ended(failing)

    cancelled = _checkout_server(tmp_path, name="b")
    started = asyncio.Event()

    async def trial() -> None:
        async with cancelled, sut.RemoteApp(cancelled.url, auth=cancelled.auth_token):
            started.set()
            await asyncio.sleep(3600)

    task = asyncio.create_task(trial())
    await asyncio.wait_for(started.wait(), 60)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert _ended(cancelled)

    # cancelled while it starts: the process is killed at once, not left behind
    starting = _checkout_server(tmp_path, name="c")
    task = asyncio.create_task(starting.__aenter__())
    for _ in range(200):
        if starting._proc is not None:
            break
        await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.wait_for(starting._proc.wait(), 10)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "status", "said"),
    [
        # a preview tool without the flag is warned about and left out, and the shim misses it
        ("get_file_id", 3, "not the offered set"),
        # a name that is no tool stops the server itself (design/72)
        ("no_such_tool", 1, "neither is: no_such_tool"),
    ],
    ids=["not served", "no tool"],
)
async def test_a_set_the_server_does_not_serve_publishes_nothing(
    tmp_path, name: str, status: int, said: str
) -> None:
    server = _checkout_server(tmp_path, {"list_user_spaces", name}, preview=False)
    with pytest.raises(McpHttpError, match=rf"status {status}\)"):
        await server.__aenter__()
    assert server.info() is None  # nothing published: the harness never got a port
    assert said in (server.scratch / "mcp-server.log").read_text()


def _planted(tmp_path: Path) -> tuple[Path, Path]:
    """A directory holding another `onedata_mcp`, whose import would leave a marker."""
    planted = tmp_path / "planted"
    (planted / "onedata_mcp").mkdir(parents=True)
    marker = tmp_path / "planted-ran"
    (planted / "onedata_mcp" / "__init__.py").write_text(
        f"open({str(marker)!r}, 'w').write('ran')\n"
    )
    (planted / "onedata_mcp" / "main.py").write_text("")
    return planted, marker


def test_another_onedata_mcp_is_refused_before_any_of_its_code_runs(tmp_path) -> None:
    planted, marker = _planted(tmp_path)
    shim_run = [sys.executable, str(sut.SHIM), "--offline-rows", "--tools", "list_user_spaces"]
    # (a) found ahead of the checkout's on the path (here PYTHONPATH, which `-I` also ignores)
    out = subprocess.run(
        [*shim_run, "--checkout", str(ROOT)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(planted)},
        timeout=120,
    )
    assert out.returncode == 5 and "not from the checkout" in out.stderr
    assert not marker.exists()
    # (b) the checkout named is not where the importable server is
    out = subprocess.run(
        [*shim_run, "--checkout", str(planted)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        timeout=120,
    )
    assert out.returncode == 5 and not marker.exists()


def test_the_offline_listing_runs_isolated_from_the_callers_environment(
    tmp_path, monkeypatch
) -> None:
    planted, marker = _planted(tmp_path)
    monkeypatch.setenv("PYTHONPATH", str(planted))
    rows, sha = sut.offline_rows(ROOT, Path(sys.executable), A3_SET, preview=True, protection=LEVEL)
    assert sha == RECORDED_SURFACES[A3_SET][1] and not marker.exists()


def test_the_server_dies_with_its_parent(tmp_path) -> None:
    scratch = _scratch(tmp_path)
    token = scratch / "token"
    token.write_text("t" * 43)
    token.chmod(0o600)
    info = scratch / "info.json"
    argv = [
        sys.executable,
        "-I",
        str(sut.SHIM),
        "--config",
        str(_shim_config(tmp_path)),
        "--checkout",
        str(ROOT),
        "--tools",
        "list_user_spaces",
        "--record",
        str(scratch / "rec.jsonl"),
        "--info",
        str(info),
        "--auth-token-file",
        str(token),
        *(["--delete-protection", LEVEL] if LEVEL else []),
    ]
    parent = tmp_path / "parent.py"
    parent.write_text(
        "import os, subprocess, sys, time\n"
        f"argv = {argv!r} + ['--parent-pid', str(os.getpid())]\n"
        f"p = subprocess.Popen(argv, cwd={str(scratch)!r}, stdout=subprocess.DEVNULL,"
        " stderr=subprocess.DEVNULL)\n"
        "print(p.pid, flush=True)\n"
        f"while not os.path.exists({str(info)!r}): time.sleep(0.1)\n"
        "os._exit(0)\n"
    )
    out = subprocess.run(
        [sys.executable, str(parent)], capture_output=True, text=True, timeout=120, check=True
    )
    pid = int(out.stdout.strip())
    deadline = time.monotonic() + 15
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    alive = _alive(pid)
    if alive:
        os.kill(pid, 9)
    assert not alive, "the server outlived the process that started it"


def _toml(table: dict, prefix: str = "") -> str:
    """Enough TOML for the panel's config (strings, numbers, booleans, lists, tables)."""
    scalars, tables = [], []
    for key, value in table.items():
        if isinstance(value, dict):
            tables.append(_toml(value, f"{prefix}{key}."))
        elif isinstance(value, bool):
            scalars.append(f"{key} = {'true' if value else 'false'}")
        else:
            scalars.append(f"{key} = {json.dumps(value)}")
    head = [f"[{prefix[:-1]}]"] if prefix and scalars else []
    return "\n".join([*head, *scalars, *tables]) + "\n"


@pytest.mark.asyncio
async def test_the_harnesss_own_server_requires_the_token_too(
    secret_files, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv(GATES_ENV, "UnquoteRuleValues=true")  # not the server's: it is given none
    raw = raw_config(secret_files)
    for site in ("onezone", "local", "owner"):
        raw["federation"][site]["host"] = NOWHERE
    config = tmp_path / "k2val.toml"
    config.write_text(_toml(raw))
    tools = frozenset({"list_user_spaces"})
    server = McpHttpServer(config, tools, _scratch(tmp_path), protection=LEVEL)
    async with server:
        assert server.info()["port"] == server.port
        assert server.info()["small_model_gates"] == []
        async with httpx.AsyncClient(trust_env=False) as http:
            bare = await http.post(server.url, json=INITIALIZE, headers=ACCEPT)
        assert bare.status_code == 401 and server.refused() == 1
        async with sut.RemoteApp(server.url, auth=server.auth_token) as app:
            assert [t.name for t in await app.list_tools()] == ["list_user_spaces"]
            told = await _refusal(app, "list_user_spaces", {})
    assert _ended(server)
    (call,) = server.records()
    assert call.error == told and told.endswith(NOTHING + ONCE_MORE)
    written = server.record_path.read_text() + (server.scratch / "mcp-server.log").read_text()
    assert TOKEN_LOCAL not in written and server.auth_token not in written


@pytest.mark.asyncio
@pytest.mark.parametrize("offered", [A3_SET, frozenset(COPY_TOOLS)], ids=["A3", "copy_file"])
async def test_the_harnesss_own_server_serves_a_preview_set_as_a_checkouts_server_does(
    secret_files, tmp_path, offered: frozenset[str]
) -> None:
    """The Claude and CLI legs' server (`mcp_http`) serves a set with a preview tool, PPAM's A3
    (`get_file_id`), under the preview flag and with main's base instructions, as the shim does
    for the same tree. Phase B round 1's A3 trials of those legs would have met a server that
    refused it. copy_file's set (design/39) needs no flag since 2026-12-26."""
    import onedata_mcp.main as master

    raw = raw_config(secret_files)
    for site in ("onezone", "local", "owner"):
        raw["federation"][site]["host"] = NOWHERE
    config = tmp_path / "k2val.toml"
    config.write_text(_toml(raw))
    gates = ("CompleteOwnFile", "UnquoteRuleValues")
    server = McpHttpServer(config, offered, _scratch(tmp_path), gates=gates, protection=LEVEL)
    async with server:
        info = server.info()
        assert info["small_model_gates"] == list(gates)  # design/49; the surface is the same
        assert info["surface_sha"] == RECORDED_SURFACES[offered][1]
        flagged = offered == A3_SET
        assert (info["preview"], info["preview_reset"]) == (flagged, True if flagged else None)
        base = hashlib.sha256(master._BASE_INSTRUCTIONS.encode()).hexdigest()
        assert info["instructions_sha"] == base
        async with sut.RemoteApp(server.url, auth=server.auth_token) as app:
            assert sorted(t.name for t in await app.list_tools()) == sorted(offered)
    assert _ended(server)


# --- what `k2val scan` serves (scan.serve_listing): the run's own server, for real ----------


@pytest.mark.asyncio
async def test_the_scan_lists_a_checkouts_server_as_a_trial_is_served(tmp_path) -> None:
    """A set with a preview tool (A3's), from a checkout's server: the scan gets the listing
    and the instructions the CLI leg would get, through the trial's token."""
    from types import SimpleNamespace

    import onedata_mcp.main as master
    from benchmark.k2val.scan import serve_listing

    cfg = SimpleNamespace(
        path=_shim_config(tmp_path),
        server=ServerConf(str(ROOT), sys.executable),
        default_list=None,
        delete_protection=LEVEL,
    )
    definitions, instructions = await serve_listing(cfg, A3_SET)

    assert sorted(d["name"] for d in definitions) == sorted(A3_SET)
    assert all(d["description"] and d["inputSchema"] for d in definitions)
    assert instructions == master._BASE_INSTRUCTIONS  # the preview flag's reset, as in a trial


@pytest.mark.asyncio
@pytest.mark.parametrize("checkout", [True, False])
async def test_the_whole_default_list_is_served_as_the_server_gave_it(
    secret_files, tmp_path, checkout
) -> None:
    """`--offer all` (design/52): from a checkout, and from the server a Claude or CLI leg starts
    itself, which refuses to start when its listing is not the one the pass took."""
    from types import SimpleNamespace

    from benchmark.k2val.mcp_http import McpHttpError, McpHttpServer
    from benchmark.k2val.offer import take_default_list
    from benchmark.k2val.scan import serve_listing

    server = ServerConf(str(ROOT), sys.executable) if checkout else None
    listed = take_default_list(SimpleNamespace(server=server, delete_protection=LEVEL))
    path = _shim_config(tmp_path)
    if not checkout:  # the leg's own server reads the whole panel config
        raw = raw_config(secret_files)
        for site in ("onezone", "local", "owner"):
            raw["federation"][site]["host"] = NOWHERE
        path = tmp_path / "own.toml"
        path.write_text(_toml(raw))
    cfg = SimpleNamespace(path=path, server=server, default_list=listed, delete_protection=LEVEL)
    definitions, _ = await serve_listing(cfg, listed.tools)
    assert {d["name"]: d["description"] for d in definitions} == {
        r["name"]: r["description"] for r in listed.rows
    }
    if checkout:
        return
    for sha, starts in ((listed.surface_sha, True), ("0" * 64, False)):
        scratch = tmp_path / sha[:8]
        scratch.mkdir()
        own = McpHttpServer(cfg.path, listed.tools, scratch, surface_sha=sha, protection=LEVEL)
        if starts:
            async with own:
                assert own.info()["surface_sha"] == sha
        else:
            with pytest.raises(McpHttpError, match="server's default list"):
                async with own:
                    pass


@pytest.mark.asyncio
async def test_the_scan_lists_the_harnesss_own_server_and_records_a_refused_set(
    secret_files, tmp_path
) -> None:
    from types import SimpleNamespace

    from benchmark.k2val.scan import collect_listing, serve_listing

    raw = raw_config(secret_files)
    for site in ("onezone", "local", "owner"):
        raw["federation"][site]["host"] = NOWHERE
    config = tmp_path / "k2val.toml"
    config.write_text(_toml(raw))
    cfg = SimpleNamespace(path=config, server=None, delete_protection=LEVEL)

    import onedata_mcp.main as master

    unknown = frozenset({"list_user_spaces", "no_such_tool"})  # no server has it
    listing = await collect_listing(
        [frozenset({"list_user_spaces"}), A3_SET, unknown],
        lambda tools: serve_listing(cfg, tools),
    )

    # A3's preview tool is served, as a checkout's server serves it, with the base instructions
    assert sorted({d["name"] for d in listing.definitions}) == sorted(A3_SET)
    assert listing.instructions == [master._BASE_INSTRUCTIONS]
    assert (listing.served, listing.not_served) == (2, [sorted(unknown)])
