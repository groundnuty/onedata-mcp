"""A lost MCP session (design/10, "A lost MCP session"): the API legs' client of the server under
test (`server_under_test.RemoteApp`) loses its session mid-trial.

The streamable-HTTP client runs each request in its session's task group: a transport error on
one request (a connect that does not complete, a refused connect) ends the whole session, and
every later call fails ("Client is not connected"). Two stored PPAM trials ended so and were
scored FAIL. Here, on a real loopback server: a connect that stalls once is retried and the
session lives; one that never completes, or a server that is gone, ends the session, which the
client reports; the runner then stores HARNESS_ERROR, which a resume runs again; and the scan
lists the stored records with the signature."""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import socket
import sys
from itertools import islice
from pathlib import Path

import anyio
import pytest
from fastmcp import FastMCP

from benchmark.k2val import server_under_test as sut
from benchmark.k2val.artefact import INFRASTRUCTURE_OUTCOMES, valid_trial_keys
from benchmark.k2val.recording import RecordingApp

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="loopback servers, Linux")

NOT_CONNECTED = "Client is not connected. Use the 'async with client:' context manager first."
TOKEN = "t" * 43


@pytest.fixture(autouse=True)
def _sse_shutdown_flag_restored(monkeypatch):
    """Stopping a uvicorn server sets sse_starlette's process-wide shutdown flag
    (`AppStatus.should_exit`), never reset: every later SSE answer in this process, another
    test's included, would end without its message. Restored after each test here."""
    from sse_starlette.sse import AppStatus

    monkeypatch.setattr(AppStatus, "should_exit", False)


# --- a real loopback server, and connects that stall ----------------------------------------


def _toy_app() -> FastMCP:
    mcp = FastMCP("toy")

    @mcp.tool
    async def fast() -> str:
        return "ok"

    @mcp.tool
    async def slow(sec: float) -> str:
        await asyncio.sleep(sec)
        return "slept"

    return mcp


class Loopback:
    """A FastMCP server over streamable HTTP on 127.0.0.1, in this event loop (uvicorn, as the
    shim serves a checkout: on a socket bound beforehand)."""

    def __init__(self) -> None:
        import uvicorn

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self.sock.getsockname()[1]}/mcp"
        # a graceful stop would wait for the client's standing GET stream
        config = uvicorn.Config(_toy_app().http_app(), log_level="warning")
        config.timeout_graceful_shutdown = 1
        self.server = uvicorn.Server(config)
        self.task: asyncio.Task | None = None

    async def start(self) -> None:
        self.task = asyncio.create_task(self.server.serve(sockets=[self.sock]))
        while not self.server.started:
            if self.task.done():
                self.task.result()
            await asyncio.sleep(0.01)

    async def stop(self) -> None:
        """Gone: it no longer listens (a connect is refused), its connections closed."""
        self.server.should_exit = True
        if self.task is not None:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self.task, 10)


@contextlib.asynccontextmanager
async def loopback_server():
    server = Loopback()
    await server.start()
    try:
        yield server
    finally:
        await server.stop()


class StalledConnects:
    """`anyio.connect_tcp` (what httpcore connects with) made to hang, as when a connect's SYN
    is dropped: the next `once` attempts, or every attempt while `always`. The connect
    timeout around it (httpcore's) ends a stalled attempt."""

    def __init__(self) -> None:
        self.once = 0
        self.always = False
        self.stalled = 0
        self._real = anyio.connect_tcp

    async def __call__(self, *args, **kwargs):
        if self.always or self.once > 0:
            self.once = max(0, self.once - 1)
            self.stalled += 1
            await anyio.sleep(3600)
        return await self._real(*args, **kwargs)


@pytest.fixture
def stalls(monkeypatch) -> StalledConnects:
    stalled = StalledConnects()
    monkeypatch.setattr(anyio, "connect_tcp", stalled)
    # a short connect timeout, so that a stalled attempt ends in a test's time
    monkeypatch.setattr(sut, "CONNECT_TIMEOUT_S", 0.3, raising=False)
    return stalled


async def _settled(app: sut.RemoteApp) -> None:
    """One call, then a moment: the session's standing GET stream has its connection, so the
    next connect is a call's."""
    await app.call_tool("fast", {})
    await asyncio.sleep(0.3)


# --- the transport ----------------------------------------------------------------------------


def test_the_transports_timeouts_are_explicit_and_a_connect_gives_up_before_a_step() -> None:
    """fastmcp's own transport fixes connect, write and pool at 30 s, the same as the client's
    step timeout: a stalled connect then ended the session as the step timed out (the GLM
    trial's empty error). Here every value is the harness's, and the whole connect budget
    (every attempt and httpcore's backoff between them) ends before a step's timeout."""
    from httpcore._async.connection import RETRIES_BACKOFF_FACTOR, exponential_backoff

    attempts = sut.CONNECT_RETRIES + 1
    backoff = sum(islice(exponential_backoff(RETRIES_BACKOFF_FACTOR), sut.CONNECT_RETRIES))
    assert attempts * sut.CONNECT_TIMEOUT_S + backoff < sut.STEP_TIMEOUT_S
    assert sut.connect_budget_s() == attempts * sut.CONNECT_TIMEOUT_S + backoff
    assert sut.TRANSPORT_STEP_TIMEOUT_S < sut.STEP_TIMEOUT_S

    app = sut.RemoteApp("http://127.0.0.1:1/mcp", auth=TOKEN, call_timeout_s=330.0)
    client = app.http_client(headers={"x": "y"}, auth=None, follow_redirects=True)
    try:
        assert client.timeout.connect == sut.CONNECT_TIMEOUT_S
        assert client.timeout.read == 330.0  # a call's answer: the cap plus the margin
        assert client.timeout.write == client.timeout.pool == sut.TRANSPORT_STEP_TIMEOUT_S
        assert client.trust_env is False  # a loopback request never goes through a proxy
        assert client.headers["x"] == "y"
    finally:
        asyncio.run(client.aclose())


@pytest.mark.asyncio
async def test_a_connect_that_stalls_once_is_retried_and_the_session_lives(stalls) -> None:
    async with loopback_server() as srv, sut.RemoteApp(srv.url, auth=TOKEN) as app:
        await _settled(app)
        stalls.once = 1
        async with asyncio.timeout(10):  # fastmcp's own transport would wait 30 s
            # two calls at once: one of them needs a new connection, whose first
            # attempt stalls
            results = await asyncio.gather(
                app.call_tool("slow", {"sec": 0.5}), app.call_tool("fast", {})
            )
        assert stalls.stalled == 1
        assert [r.data for r in results] == ["slept", "ok"]
        assert app.session_lost() is None
        assert (await app.call_tool("fast", {})).data == "ok"


@pytest.mark.asyncio
async def test_a_connect_that_never_completes_ends_the_session_and_the_client_says_why(
    stalls,
) -> None:
    """The inkling trial's shape: a call's connect does not complete, the session ends, and
    every later call fails. The client reports the loss (the transport's own error), and a
    later call says the session is lost, not that the model's call failed silently."""
    async with loopback_server() as srv, sut.RemoteApp(srv.url, auth=TOKEN) as app:
        await _settled(app)
        stalls.always = True
        async with asyncio.timeout(10):
            outcomes = await asyncio.gather(
                app.call_tool("slow", {"sec": 0.5}),
                app.call_tool("fast", {}),
                return_exceptions=True,
            )
        assert any(isinstance(o, BaseException) for o in outcomes)
        reason = app.session_lost()
        assert reason is not None and "ConnectTimeout" in reason, reason
        stalls.always = False
        with pytest.raises(sut.McpSessionLost, match="session .* lost"):
            await app.call_tool("fast", {})
        assert app.session_lost() == reason  # the first loss is the one kept


@pytest.mark.asyncio
async def test_a_server_that_is_gone_ends_the_session_and_the_client_says_why() -> None:
    async with loopback_server() as srv, sut.RemoteApp(srv.url, auth=TOKEN) as app:
        await _settled(app)
        await srv.stop()
        async with asyncio.timeout(10):
            with pytest.raises(Exception):  # noqa: B017 - whichever the transport raised
                await app.call_tool("fast", {})
        reason = app.session_lost()
        # a refused connect, or the closed connection it last used: httpx's error either way
        assert reason is not None and re.search(r"\[httpx\.\w+", reason), reason
        with pytest.raises(sut.McpSessionLost):
            await app.call_tool("fast", {})


@pytest.mark.asyncio
async def test_a_call_that_times_out_fails_alone_and_the_session_stays_usable() -> None:
    """A slow tool is not a transport error: the per-call cap (`RecordingApp`) ends that call
    alone, as does the client's own call timeout, and the next call is answered."""
    from fastmcp.exceptions import ToolError

    async with loopback_server() as srv, sut.RemoteApp(srv.url, auth=TOKEN) as app:
        rec = RecordingApp(app, allowed=frozenset({"fast", "slow"}), call_cap_s=0.5)
        await rec.list_tools()
        with pytest.raises(ToolError, match="exceeded"):
            await rec.call_tool("slow", {"sec": 3.0})
        assert (await rec.call_tool("fast", {})).data == "ok"
        app.call_timeout_s = 0.5  # the client's own timeout, above the cap in a run
        with pytest.raises(TimeoutError, match="did not answer the call of 'slow'"):
            await app.call_tool("slow", {"sec": 3.0})
        assert (await app.call_tool("fast", {})).data == "ok"
        assert app.session_lost() is None
        assert [c.error is None for c in rec.calls] == [False, True]


@pytest.mark.asyncio
async def test_a_step_that_times_out_says_so_never_an_empty_error() -> None:
    """The GLM trial's first call was recorded with the error '' after 30 s: a bare
    TimeoutError of the client's listing step."""

    class Silent:
        def is_connected(self) -> bool:
            return True

        async def list_tools(self):
            await asyncio.sleep(3600)

        async def call_tool(self, *a, **k):
            await asyncio.sleep(3600)

    app = sut.RemoteApp("http://127.0.0.1:1/mcp", auth=TOKEN, step_timeout_s=0.1)
    app.call_timeout_s = 0.1
    app._client = Silent()
    with pytest.raises(TimeoutError) as listing:
        await app.list_tools()
    with pytest.raises(TimeoutError) as calling:
        await app.call_tool("fast", {})
    assert "did not answer" in str(listing.value) and "0.1" in str(listing.value)
    assert "did not answer" in str(calling.value)
    assert app.session_lost() is None  # a slow answer is not a lost session


@pytest.mark.asyncio
async def test_the_runners_listing_is_the_offered_set_so_a_first_call_does_not_list_again() -> None:
    """`RecordingApp.call_tool` needs the offered set; the runner has listed the tools already.
    Listing again inside the model's first call put a harness step (and its failure) into the
    model's call record (the GLM trial)."""

    class Counting:
        remote = True
        lists = 0

        async def list_tools(self):
            Counting.lists += 1
            return [type("T", (), {"name": n})() for n in ("fast", "other")]

        async def call_tool(self, name, arguments):
            return type("R", (), {"structured_content": {"result": "ok"}, "content": []})()

    rec = RecordingApp(Counting(), allowed=frozenset({"fast"}))
    listing = await rec.list_tools()
    assert [t.name for t in listing] == ["fast"]
    await rec.call_tool("fast", {})
    assert Counting.lists == 1
    assert await rec.offered() == frozenset({"fast"})


# --- the runner: a lost session is a harness error, re-run by a resume -----------------------


def test_the_servers_description_has_its_state_and_its_logs_end_masked(tmp_path) -> None:
    """What a lost session's record adds: read before the stop removes the scratch directory."""
    from types import SimpleNamespace

    from benchmark.k2val.mcp_http import McpHttpServer
    from benchmark.k2val.secrets import MASKER

    server = McpHttpServer(tmp_path / "k2val.toml", frozenset({"fast"}), tmp_path)
    assert server.describe() == "the server process: not started; its log is empty"
    assert server.exited() is None
    secret = "tok-" + "describe-s3cr3t" * 2
    MASKER.register(secret)
    (tmp_path / "mcp-server.log").write_text(f"INFO started\nTraceback: bad token {secret}\n")
    server._proc = SimpleNamespace(returncode=-9)
    text = server.describe()
    assert text.startswith("the server process: exited (status -9); its log ends: ")
    assert "Traceback: bad token" in text and secret not in text
    assert server.exited() == -9
    server._proc = SimpleNamespace(returncode=None)
    assert server.describe().startswith("the server process: running; its log ends: ")
    assert server.exited() is None


def _losing_remote():
    """A RemoteApp stand-in whose session is lost at its first call, as in the stored trials:
    that call and every later one fail."""
    from test.unit.k2val.test_runner import FakeToolApp

    class Losing(FakeToolApp):
        remote = True
        made: list = []

        def __init__(self, target, **kwargs):
            super().__init__()
            self.lost: str | None = None
            Losing.made.append(self)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def call_tool(self, name, arguments):
            if self.lost is None:
                self.lost = "McpError: Timed out while waiting for response. [httpx.ConnectTimeout]"
                raise RuntimeError("Timed out while waiting for response.")
            raise RuntimeError(NOT_CONNECTED)

        def session_lost(self):
            return self.lost

    return Losing


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer",
    [
        "I could not complete this: every call failed.",
        "No rule was found on the file; nothing to remove.",  # an answer V3n would pass
    ],
)
async def test_a_trial_whose_session_was_lost_is_a_harness_error_whatever_it_answered(
    cfg, api, fed, clock, tmp_path, monkeypatch, answer
) -> None:
    from benchmark.k2val.runner import run_trial
    from benchmark.k2val.scenarios import SCENARIOS
    from test.unit.k2val.test_runner import make_deps
    from test.unit.k2val.test_server_under_test import FakeCheckoutServer, _fake_sut

    class DescribedServer(FakeCheckoutServer):
        def describe(self) -> str:
            return "the server process: running; its log ends: (empty)"

    Losing = _losing_remote()
    monkeypatch.setattr(sut, "CheckoutServer", DescribedServer)
    monkeypatch.setattr(sut, "RemoteApp", Losing)

    def script_for(conf, on_cost):
        async def script(app, brief):
            for _ in range(2):
                with contextlib.suppress(Exception):
                    await app.call_tool("get_file_qos_summary", {})
            return answer

        return script

    deps = make_deps(cfg, api, clock, tmp_path, script_for, server=_fake_sut())
    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["V3n"], 0)

    assert art.outcome == "HARNESS_ERROR", (art.outcome, art.error)
    assert art.outcome in INFRASTRUCTURE_OUTCOMES
    assert art.error.startswith(sut.SESSION_LOST_ERROR)
    assert "ConnectTimeout" in art.error and "the server process: running" in art.error
    assert sut.SESSION_LOST_FLAG in art.flags
    # the calls and the answer are kept for the record; none of it is scored
    assert [c["error"] for c in art.calls][-1] == NOT_CONNECTED
    assert art.final_answer == answer
    assert art.oracle_mcp_pass is None and art.checks == ()
    # a resume runs it again: no valid record holds its key
    assert valid_trial_keys(deps.run_dir) == set()


@pytest.mark.asyncio
async def test_a_trial_whose_session_held_is_scored_as_before(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    from benchmark.k2val.runner import run_trial
    from benchmark.k2val.scenarios import SCENARIOS
    from test.unit.k2val.test_runner import make_deps, static
    from test.unit.k2val.test_server_under_test import FakeCheckoutServer, _fake_sut

    holding = _losing_remote()
    holding.session_lost = lambda self: None
    monkeypatch.setattr(sut, "CheckoutServer", FakeCheckoutServer)
    monkeypatch.setattr(sut, "RemoteApp", holding)
    answer = static("I removed the placement rule.")
    deps = make_deps(cfg, api, clock, tmp_path, answer, server=_fake_sut())
    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["V3n"], 0)
    assert art.outcome == "FAIL"
    assert sut.SESSION_LOST_FLAG not in art.flags


@pytest.mark.asyncio
async def test_a_server_that_exited_during_the_trial_is_a_lost_session_though_the_client_held(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    """A server gone during the model's last call: the per-call cap ends that call and leaves
    the client's session open, and no later call finds it ended. The server's exit says so."""
    from benchmark.k2val.runner import run_trial
    from benchmark.k2val.scenarios import SCENARIOS
    from test.unit.k2val.test_runner import make_deps, static
    from test.unit.k2val.test_server_under_test import FakeCheckoutServer, _fake_sut

    class Exited(FakeCheckoutServer):
        def exited(self):
            return -9

        def describe(self) -> str:
            return "the server process: exited (status -9); its log is empty"

    holding = _losing_remote()
    holding.session_lost = lambda self: None
    monkeypatch.setattr(sut, "CheckoutServer", Exited)
    monkeypatch.setattr(sut, "RemoteApp", holding)
    answer = static("No rule was found on the file; nothing to remove.")
    deps = make_deps(cfg, api, clock, tmp_path, answer, server=_fake_sut())
    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["V3n"], 0)
    assert art.outcome == "HARNESS_ERROR", (art.outcome, art.error)
    assert art.error.startswith(f"{sut.SESSION_LOST_ERROR}: the server process exited")
    assert sut.SESSION_LOST_FLAG in art.flags
    assert valid_trial_keys(deps.run_dir) == set()


# --- the scan of stored records ----------------------------------------------------------------


def _record(trial_id: str, outcome: str, calls: list[dict], **kw) -> dict:
    run_id = kw.pop("run_id", "run-a")
    return {
        "run_id": run_id,
        "trial_id": trial_id,
        "llm_name": kw.pop("llm_name", "glm"),
        "scenario_id": kw.pop("scenario_id", "PP-D4"),
        "trial_ix": kw.pop("trial_ix", 0),
        "outcome": outcome,
        "flags": kw.pop("flags", []),
        "error": kw.pop("error", None),
        "final_answer": kw.pop("final_answer", ""),
        "calls": calls,
        **kw,
    }


def _call(i: int, tool: str, start: float, end: float, error: str | None) -> dict:
    return {
        "index": i,
        "tool": tool,
        "arguments": {},
        "started_at": start,
        "ended_at": end,
        "ok": error is None,
        "result_text": None if error is not None else "{}",
        "error": error,
    }


def _write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_the_scan_lists_the_stored_records_with_the_signature_and_nothing_else(
    tmp_path, capsys
) -> None:
    from benchmark.k2val import dead_sessions

    root = tmp_path / "store"
    inkling = _record(
        "pp-a2-inkling-k1-x",
        "FAIL",
        [
            _call(0, "list_files_recursively", 0.0, 0.1, None),
            _call(1, "set_file_metadata", 1.0, 31.0, "Timed out while waiting for response."),
            _call(2, "set_file_metadata", 31.0, 31.0, NOT_CONNECTED),
        ],
        llm_name="inkling",
        scenario_id="PP-A2",
        trial_ix=1,
        run_id="run-a",
    )
    glm = _record(
        "pp-d4-glm-k3-y",
        "FAIL",
        [_call(0, "list_space_providers", 0.0, 30.0, ""), _call(1, "x", 31, 31, NOT_CONNECTED)],
        trial_ix=3,
        run_id="run-b",
    )
    # written by the fixed runner: already an infrastructure outcome
    fixed = _record(
        "pp-a2-glm-k0-z",
        "HARNESS_ERROR",
        [_call(0, "x", 0, 5, "Timed out while waiting for response.")],
        flags=[sut.SESSION_LOST_FLAG],
        error=f"{sut.SESSION_LOST_ERROR}: McpError: ... [httpx.ConnectTimeout]",
        run_id="run-b",
    )
    # quotes the words in its answer and its trace, but no call failed so: not a match
    quoting = _record(
        "pp-d1-glm-k0-q",
        "FAIL",
        [_call(0, "x", 0, 1, "tool 'x' is not offered in this scenario")],
        final_answer=f"The tool said: {NOT_CONNECTED}",
        raw_trace={"rounds": [{"content": NOT_CONNECTED}]},
        run_id="run-a",
    )
    clean = _record("pp-a1-glm-k0-c", "PASS", [_call(0, "x", 0, 1, None)], run_id="run-a")
    _write(root / "run-a" / "inkling__PP-A2.jsonl", [inkling, clean])
    _write(root / "run-a" / "glm__PP-D1.jsonl", [quoting])
    _write(root / "run-b" / "glm__PP-D4.jsonl", [glm, fixed])
    _write(
        root / "nested" / "run-c" / "glm__PP-A1.jsonl", [dict(clean, trial_id="n", run_id="run-c")]
    )
    (root / "run-a" / "run.json").write_text("{}")
    (root / "run-a" / "notes.jsonl").write_text("not json\n{}\n")

    found = dead_sessions.scan(root)
    assert [(d.run_id, d.trial_id) for d in found.trials] == [
        ("run-a", "pp-a2-inkling-k1-x"),
        ("run-b", "pp-d4-glm-k3-y"),
        ("run-b", "pp-a2-glm-k0-z"),
    ]
    by_id = {d.trial_id: d for d in found.trials}
    assert by_id["pp-a2-inkling-k1-x"].scored and by_id["pp-d4-glm-k3-y"].scored
    assert not by_id["pp-a2-glm-k0-z"].scored
    # the call that ended the session: the last failed call before the first "not connected"
    assert by_id["pp-a2-inkling-k1-x"].ending_call == (
        "set_file_metadata",
        30.0,
        "Timed out while waiting for response.",
    )
    assert by_id["pp-d4-glm-k3-y"].ending_call == ("list_space_providers", 30.0, "")
    assert by_id["pp-a2-glm-k0-z"].ending_call == (
        "x",
        5.0,
        "Timed out while waiting for response.",
    )
    assert by_id["pp-a2-inkling-k1-x"].not_connected == 1
    assert by_id["pp-a2-inkling-k1-x"].signatures == ("connect timeout", "not connected")
    assert by_id["pp-a2-glm-k0-z"].signatures == ("connect timeout", "lost")
    assert found.records == 6 and found.run_dirs == 3
    # an empty error is not a signature, but it is named for a reading by hand
    assert found.empty_errors == [("run-b", "glm__PP-D4.jsonl", "pp-d4-glm-k3-y")]

    only_b = dead_sessions.scan(root, run_ids=["run-b"])
    assert [d.trial_id for d in only_b.trials] == ["pp-d4-glm-k3-y", "pp-a2-glm-k0-z"]

    assert dead_sessions.main(["--root", str(root)]) == 0
    out = capsys.readouterr().out
    assert "pp-a2-inkling-k1-x" in out and "pp-d4-glm-k3-y" in out
    assert "2 scored" in out and "supplementary run" in out
    assert "1 trials have a failed call with an empty error" in out and "run-b/pp-d4" in out
    assert str(tmp_path) not in out  # no local path


def test_the_scan_refuses_a_root_that_is_not_there(tmp_path, capsys) -> None:
    from benchmark.k2val import dead_sessions

    assert dead_sessions.main(["--root", str(tmp_path / "missing")]) == 2
    assert dead_sessions.main(["--root", str(tmp_path), "--run-id", "nope"]) == 2


def test_a_trial_record_is_not_changed_by_the_scan(tmp_path) -> None:
    from benchmark.k2val import dead_sessions

    path = tmp_path / "run-a" / "glm__PP-D4.jsonl"
    _write(
        path,
        [_record("t", "FAIL", [_call(0, "x", 0, 30, ""), _call(1, "x", 30, 30, NOT_CONNECTED)])],
    )
    before = path.read_bytes(), path.stat().st_mtime_ns
    assert len(dead_sessions.scan(tmp_path).trials) == 1
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
