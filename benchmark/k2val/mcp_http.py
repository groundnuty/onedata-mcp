"""The MCP server of a CLI leg: onedata-mcp over streamable HTTP on 127.0.0.1, OUTSIDE the jail.

Two halves.

`python -m benchmark.k2val.mcp_http --config k2val.toml --tools a,b --record FILE --info FILE
--auth-token-file FILE --refused-log FILE --parent-pid N` is the server process. It dies with
its parent, reads the trial's bearer token (a 0600 file, deleted once read) and the token files
itself, sets the `ONEDATA_*` variables and `ONEDATA_MCP_TOOLS` (the scenario's tool set) in its
own environment, adds a middleware that records every tool call (name, arguments, start and end
time, the full answer) to FILE, binds 127.0.0.1 port 0 itself and runs `onedata_mcp.main.main()`
with `MCP_TRANSPORT=http` on that socket, whose launcher puts the DNS-rebinding guard in front (a
request must carry `Host: 127.0.0.1:<port>` or `localhost:<port>`), and in front of everything
the trial's bearer token: a request without it gets a 401 and a line in the refused log. The
bound port is published in the info file, written atomically once the surface is checked. No
token is ever on its command line or in its environment; the client is given the loopback URL
and the token. The socket, the token check, the masking and parent death are the server shim's
(`server_shim/serve_checkout.py`, loaded by path), so the harness's own server and a checkout's
are served the same way.

The served server is the checkout path's for the same tree (`load_served_server`): a set with a
tool main registers only under the preview flag (PPAM's A3 offers `get_file_id`) is served with
`ONEDATA_MCP_EXPERIMENTAL=1` and main's base instructions, as the shim's `--preview` serves it;
any other set with the flag off.

`McpHttpServer` is the harness side: it writes a fresh token, spawns the process (without any
token in its environment or on its command line), waits for the info file, checks that the port
answers and that a request without the token is refused, and reads the records back.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import functools
import hashlib
import importlib.util
import json
import os
import secrets
import sys
import tempfile
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from types import ModuleType
from typing import Any

from benchmark.k2val.recording import CallRecord
from benchmark.k2val.secrets import MASKER, redact

HOST = "127.0.0.1"
START_TIMEOUT_S = 40.0
STOP_TIMEOUT_S = 10.0
PROBE_TIMEOUT_S = 5.0
DESCRIBE_LOG_CHARS = 1500  # the end of the server's log a trial's error keeps (`describe`)
SHIM_PATH = Path(__file__).resolve().parent / "server_shim" / "serve_checkout.py"


@functools.cache
def shim() -> ModuleType:
    """The server shim's module, loaded by path (it is a script beside nothing else, run by a
    checkout's own Python; the harness uses its socket, token and parent-death helpers too)."""
    spec = importlib.util.spec_from_file_location("k2val_serve_checkout", SHIM_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_secret(path: Path, value: str) -> None:
    """A new 0600 file holding `value` (refused if anything is already there)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(value)


def make_recording_middleware(path: Path):
    """Records every call to `path`; every secret the server process knows (`shim().SCRUB`:
    its tokens, in `serve`) is masked in the row and in what the client gets, as the shim does
    for a checkout's server."""
    from fastmcp.exceptions import ToolError
    from fastmcp.server.middleware import Middleware

    from benchmark.k2val.recording import CANCELLED
    from benchmark.llm_adapters.openai_compat import _result_to_text
    from onedata_mcp.api.readiness import CALL_RECORD, RECORDED_TOOLS, new_call_record

    scrub = shim().SCRUB

    class RecordingMiddleware(Middleware):
        async def on_call_tool(self, context, call_next):
            message = context.message
            row = {
                "tool": getattr(message, "name", "unknown"),
                "arguments": dict(getattr(message, "arguments", None) or {}),
                "started_at": time.time(),
                "ok": False,
                "result_text": None,
                "error": None,
            }
            # what a readiness tool records of its own call (recording.py): always a record
            audit: dict = new_call_record() if row["tool"] in RECORDED_TOOLS else {}
            recording = CALL_RECORD.set(audit)
            try:
                result = shim().scrub_result(await call_next(context))
                row["ok"] = True
                row["result_text"] = _result_to_text(result)
                return result
            except asyncio.CancelledError:
                row["error"] = CANCELLED
                raise
            except Exception as e:
                text = str(e)
                row["error"] = scrub.text(text)
                if row["error"] != text:  # the client gets the masked message, not the secret
                    raise ToolError(row["error"]) from None
                raise
            finally:
                CALL_RECORD.reset(recording)
                row["audit"] = audit if row["tool"] in RECORDED_TOOLS else (audit or None)
                row["ended_at"] = time.time()
                line = scrub.text(json.dumps(row, ensure_ascii=False, default=str))
                with path.open("a", encoding="utf-8") as f:
                    f.write(line + "\n")

    return RecordingMiddleware()


def serve(argv: list[str]) -> int:
    os.environ["ONEDATA_MCP_DOTENV"] = "0"  # the repository's `.env` is never read here
    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.mcp_http")
    p.add_argument("--config", required=True)
    p.add_argument("--tools", required=True, help="comma-separated tool names to expose")
    p.add_argument("--record", required=True, help="JSONL file of recorded tool calls")
    p.add_argument("--info", required=True, help="where the bound port is published")
    p.add_argument("--auth-token-file", required=True, help="the trial's bearer token (0600)")
    p.add_argument("--refused-log", required=True, help="one line per refused request")
    p.add_argument("--parent-pid", type=int, default=0)
    p.add_argument("--gates", default="", help="small-model gates to turn on, comma-separated")
    p.add_argument(
        "--delete-protection", default="", help="the server's level of delete protection"
    )
    p.add_argument(
        "--set", action="append", default=[], help="NAME=value: a setting of the server's scope"
    )
    p.add_argument("--memory-log", default="", help="where each look into its memory is written")
    p.add_argument(
        "--surface-sha", default="", help="the listing must hash to this (else: as recorded)"
    )
    a = p.parse_args(argv)
    helpers = shim()
    helpers.die_with_parent(a.parent_pid)
    try:
        token = helpers.read_auth_token(a.auth_token_file)
    except helpers.ShimError as e:
        print(f"mcp_http: {e}", file=sys.stderr)
        return e.code

    from benchmark.k2val.app import configure_environment
    from benchmark.k2val.config import load_config
    from benchmark.k2val.protection import set_here

    cfg = load_config(a.config)  # the host guard runs here
    configure_environment(cfg)  # reads the token files, sets ONEDATA_*, re-checks the hosts
    helpers.SCRUB.add(
        token, os.environ["ONEDATA_ONEPROVIDER_TOKEN"], os.environ["ONEDATA_ONEZONE_TOKEN"]
    )
    helpers.scrub_output()  # its records, results, errors and output hold no token
    os.environ["ONEDATA_MCP_TOOLS"] = a.tools
    helpers.set_gates(a.gates)
    set_here(a.delete_protection or None)
    os.environ["MCP_TRANSPORT"] = "http"
    os.environ["MCP_HOST"] = HOST
    sock = helpers.bind_loopback()
    port = sock.getsockname()[1]
    os.environ["MCP_PORT"] = str(port)  # what the DNS-rebinding guard allows
    Path(a.record).touch()

    wanted = {t for t in a.tools.split(",") if t}
    try:
        # here, and not before: `configure_environment` takes every setting of the server out
        scope = helpers.set_scope(a.set)
        main_module, preview, reset = load_served_server(wanted)
        gates = helpers.served_gates(a.gates)
        protection = helpers.served_protection(a.delete_protection)
        helpers.served_scope(scope)
        if a.memory_log:
            helpers.log_memory(Path(a.memory_log))
    except helpers.ShimError as e:
        print(f"mcp_http: {e}", file=sys.stderr)
        return e.code
    mcp = main_module.mcp

    # The surface the model will see must be the scenario's set exactly: a server that would
    # expose another tool (or miss one) refuses to start, and the trial is a harness error.
    listing = asyncio.run(mcp.list_tools())
    if problem := served_surface_problem(listing, wanted, a.surface_sha, protection):
        print(f"mcp_http: {problem}", file=sys.stderr)
        return 3
    from benchmark.k2val.surfaces import surface_sha

    # First, so outermost: a row then holds what the client gets, the other middlewares' words for
    # an error included (M-133, M-141).
    mcp.middleware.insert(0, make_recording_middleware(Path(a.record)))
    helpers.install_serving(sock, token, Path(a.refused_log))
    instructions = mcp.instructions
    info = {
        "port": port,
        "pid": os.getpid(),
        "surface_sha": surface_sha(listing),
        "preview": preview,
        "preview_reset": reset,
        "instructions_sha": (
            hashlib.sha256(instructions.encode("utf-8")).hexdigest() if instructions else None
        ),
        "small_model_gates": gates,
        "delete_protection": protection,
        **({"scope": scope} if scope else {}),
    }
    helpers.write_json_atomic(Path(a.info), info)
    main_module.main()
    return 0


def load_served_server(wanted: set[str]):
    """(this checkout's `onedata_mcp.main`, its `mcp` built on import; whether the preview flag
    was set; whether the instructions were reset), as the shim builds a checkout's server
    (`serve_checkout.import_server`): the flag on exactly when the set has a tool main registers
    only under it (`server_under_test.needs_preview`), then the instructions back to main's base
    text, so the flag adds the tool and nothing else. Call it once per process, with the
    `ONEDATA_*` settings and `ONEDATA_MCP_TOOLS` already in the environment."""
    from benchmark.k2val.server_under_test import REPO_ROOT, needs_preview

    helpers = shim()
    preview = needs_preview(wanted)
    if preview:
        os.environ[helpers.PREVIEW_FLAG] = "1"
    else:
        os.environ.pop(helpers.PREVIEW_FLAG, None)
    import onedata_mcp.main as main_module

    return main_module, preview, helpers.reset_instructions(main_module, REPO_ROOT, preview)


def served_surface_problem(
    listing: list, wanted: set[str], expected: str = "", level: str | None = None
) -> str | None:
    """Why the listing a server would serve is not the scenario's: other names, or, for a set
    with a recorded hash, other descriptions or schemas (the runner checks the in-process
    listing before dispatch; this checks the one the Claude and CLI legs are served).
    `expected`: the hash to hold it to instead, the default list's (`--offer all`). `level`: the
    server's level of delete protection, whose surfaces they are."""
    if problem := surface_mismatch(wanted, {t.name for t in listing}):
        return problem
    from benchmark.k2val.surfaces import recorded_at, surface_problem

    if expected:
        table = {frozenset(wanted): ("server's default list", expected)}
        return surface_problem(listing, frozenset(wanted), table)[1]
    if frozenset(wanted) in (recorded := recorded_at(level)):
        return surface_problem(listing, frozenset(wanted), recorded)[1]
    return None


def surface_mismatch(wanted: set[str], exposed: set[str]) -> str | None:
    problems = []
    if missing := sorted(wanted - exposed):
        problems.append(f"the server does not expose {missing}")
    if extra := sorted(exposed - wanted):
        problems.append(f"the server would also expose {extra}")
    return "; ".join(problems) or None


class McpHttpError(RuntimeError):
    pass


class McpHttpServer:
    """Async context manager around the server process of one trial (the Claude and CLI legs;
    `server_under_test.CheckoutServer` for every leg on a given checkout).

    Each start writes a fresh bearer token (`auth_token`, 32 random bytes) to a 0600 file in the
    scratch directory, which the server reads and deletes; a client must send it
    (`Authorization: Bearer <auth_token>`). The server binds its own port and publishes it in
    `info_path`; the start waits for that file, for the port to answer, and for a request
    without the token to be refused (else the server is stopped and the start fails).
    `refused_requests()` lists the requests refused since then (method, path, whether a header
    was sent; never its value)."""

    def __init__(
        self,
        config_path: str | Path,
        tools: frozenset[str],
        scratch: Path,
        *,
        gates: Iterable[str] = (),
        surface_sha: str = "",
        protection: str | None = None,
        memory_log: Path | None = None,
        scope: dict[str, str] | None = None,
    ) -> None:
        self.config_path = str(config_path)
        # the hash its listing must have, when the set has no recorded one (`--offer all`)
        self.surface_sha = surface_sha
        self.tools = sorted(tools)
        # the small-model gates of the trial's model (design/49): the server refuses to start with
        # others on, and publishes the ones it has (`info`)
        self.gates = sorted(gates)
        # the run's level of delete protection (design/69): the server refuses to start with
        # another, and one that has levels refuses to start without
        self.protection = protection
        # where the server's looks into its memory of the session are written (the long job)
        self.memory_log = memory_log
        # settings of the server's scope by name; it refuses to start with one that it does not know
        self.scope = dict(scope or {})
        self.scratch = scratch
        self.port = 0
        self.auth_token = ""
        self.record_path = scratch / "mcp-calls.jsonl"
        self.info_path = scratch / "server-info.json"
        self.token_path = scratch / "mcp-auth-token"
        self.refused_path = scratch / "mcp-auth-refused.jsonl"
        self._log = scratch / "mcp-server.log"
        self._proc: asyncio.subprocess.Process | None = None
        self._refused_at_start = 0
        # the process's working directory (None: the harness's); a checkout's server runs in
        # the scratch directory (`server_under_test.CheckoutServer`)
        self.cwd: Path | None = None

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}/mcp"

    def server_args(self) -> list[str]:
        """The arguments every server process takes (no token: only the file it is in)."""
        return [
            "--config",
            self.config_path,
            "--tools",
            ",".join(self.tools),
            "--record",
            str(self.record_path),
            "--info",
            str(self.info_path),
            "--auth-token-file",
            str(self.token_path),
            "--refused-log",
            str(self.refused_path),
            "--parent-pid",
            str(os.getpid()),
            *(["--gates", ",".join(self.gates)] if self.gates else []),
            *(["--delete-protection", self.protection] if self.protection else []),
            *(["--memory-log", str(self.memory_log)] if self.memory_log else []),
            *(f"--set={name}={value}" for name, value in self.scope.items()),
        ]

    def command(self) -> list[str]:
        held_to = ["--surface-sha", self.surface_sha] if self.surface_sha else []
        return [sys.executable, "-m", "benchmark.k2val.mcp_http", *self.server_args(), *held_to]

    @staticmethod
    def child_env() -> dict[str, str]:
        """The server reads the token files itself: none travels in the environment."""
        return {k: v for k, v in os.environ.items() if not k.startswith("ONEDATA_")}

    async def __aenter__(self) -> McpHttpServer:
        self.auth_token = secrets.token_urlsafe(32)
        MASKER.register(self.auth_token)
        write_secret(self.token_path, self.auth_token)
        with self._log.open("wb") as log:
            self._proc = await asyncio.create_subprocess_exec(
                *self.command(), stdout=log, stderr=log, env=self.child_env(), cwd=self.cwd
            )
        try:
            await self._wait_until_served()
        except asyncio.CancelledError:
            self._kill_now()
            raise
        except BaseException:
            await self._stop()
            raise
        return self

    async def _wait_until_served(self) -> None:
        deadline = time.monotonic() + START_TIMEOUT_S
        while True:
            assert self._proc is not None
            if self._proc.returncode is not None:
                raise McpHttpError(
                    f"MCP server exited early (status {self._proc.returncode}): {self._tail()}"
                )
            info = self.info()
            if info is not None:
                self.port = int(info["port"])
                if await self._answers():
                    await self._check_the_token_is_required()
                    self._refused_at_start = self._refused_lines()
                    return
            if time.monotonic() > deadline:
                where = f"{HOST}:{self.port}" if self.port else "its port"
                raise McpHttpError(f"MCP server did not listen on {where}: {self._tail()}")
            await asyncio.sleep(0.2)

    async def _answers(self) -> bool:
        try:
            _, writer = await asyncio.open_connection(HOST, self.port)
        except OSError:
            return False
        writer.close()
        return True

    async def _check_the_token_is_required(self) -> None:
        """A request without the token must get a 401, one with it must not (the server's own
        port and guard: a 403 there is a server that is not this one's)."""
        import httpx

        headers = {"Accept": "application/json, text/event-stream"}
        async with httpx.AsyncClient(timeout=PROBE_TIMEOUT_S, trust_env=False) as client:
            without = await client.post(self.url, json={}, headers=headers)
            with_token = await client.post(
                self.url, json={}, headers={**headers, "Authorization": f"Bearer {self.auth_token}"}
            )
        if without.status_code != 401:
            raise McpHttpError(
                f"the MCP server answered a request without the trial's token with "
                f"{without.status_code}, not 401: refusing to use it"
            )
        if with_token.status_code in (401, 403):
            raise McpHttpError(
                f"the MCP server refused the trial's token ({with_token.status_code})"
            )

    def info(self) -> dict[str, Any] | None:
        """What the server published once ready (its port, its surface), or None before."""
        try:
            return json.loads(self.info_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _refused_rows(self) -> list[dict[str, Any]]:
        try:
            lines = self.refused_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        rows = []
        for line in lines:
            with contextlib.suppress(ValueError):
                rows.append(json.loads(line))
        return rows

    def _refused_lines(self) -> int:
        return len(self._refused_rows())

    def refused_requests(self) -> list[dict[str, Any]]:
        """The requests refused for want of the trial's token since the server was ready."""
        return self._refused_rows()[self._refused_at_start :]

    def refused(self) -> int:
        return len(self.refused_requests())

    def _tail(self) -> str:
        try:
            lines = self._log.read_text(errors="replace").splitlines()[-15:]
        except OSError:
            return ""
        return redact(" | ".join(lines))

    def exited(self) -> int | None:
        """The server process's exit status once it has exited, else None (not started, or
        running)."""
        proc = self._proc
        return None if proc is None else proc.returncode

    def describe(self) -> str:
        """The server process's state and its log's last lines, masked: what a trial records
        when its client lost the session, read before the stop removes the scratch directory
        that holds the log (design/10, "A lost MCP session")."""
        proc = self._proc
        if proc is None:
            state = "not started"
        elif proc.returncode is None:
            state = "running"
        else:
            state = f"exited (status {proc.returncode})"
        tail = self._tail()
        log = f"its log ends: {tail[-DESCRIBE_LOG_CHARS:]}" if tail else "its log is empty"
        return f"the server process: {state}; {log}"

    def _kill_now(self) -> None:
        """No await: a cancelled task may not get another one."""
        proc = self._proc
        if proc is not None and proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()

    async def _stop(self) -> None:
        proc = self._proc
        if proc is None or proc.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), STOP_TIMEOUT_S)
        except TimeoutError:
            self._kill_now()
            await proc.wait()
        except asyncio.CancelledError:
            self._kill_now()
            raise

    async def __aexit__(self, *exc) -> None:
        await self._stop()

    def records(self) -> list[CallRecord]:
        out: list[CallRecord] = []
        if not self.record_path.exists():
            return out
        for i, line in enumerate(self.record_path.read_text(encoding="utf-8").splitlines()):
            if not line.strip():
                continue
            row = json.loads(line)
            out.append(
                CallRecord(
                    index=i,
                    tool=row["tool"],
                    arguments=row["arguments"],
                    started_at=row["started_at"],
                    ended_at=row.get("ended_at", 0.0),
                    ok=row["ok"],
                    result_text=row.get("result_text"),
                    error=row.get("error"),
                    source="mcp",
                    audit=row.get("audit"),
                )
            )
        return out


MCP_PATH = "/mcp"


def _on_mcp_path(row: dict[str, Any]) -> bool:
    path = str(row.get("path") or "")
    return path == MCP_PATH or path.startswith(MCP_PATH + "/")


def refused_error(server: Any) -> str | None:
    """A trial's error when its MCP server refused a request to the MCP endpoint for want of the
    trial's token: the client did not send it there, so its tools were not reachable, and its
    answer is no model's failure. A refused request elsewhere (a client's discovery probe, say)
    does not fail the trial; it is named in the message when the trial fails, and kept in the
    leg's `raw_trace` (`refused_without_token`) either way, so a first run explains itself."""
    rows = server.refused_requests()
    on_mcp = [r for r in rows if _on_mcp_path(r)]
    if not on_mcp:
        return None
    seen = sorted({f"{r.get('method')} {r.get('path')}" for r in rows})
    sent = "a wrong token" if any(r.get("had_header") for r in on_mcp) else "no token"
    return (
        f"the MCP server refused {len(on_mcp)} request(s) to {MCP_PATH} without the trial's "
        f"bearer token (the client sent {sent}; refused: {', '.join(seen)}), so its tools "
        "were not reachable"
    )


def bearer_header(server: Any) -> dict[str, str]:
    """The header a client of `server` sends (its token is the trial's, never logged)."""
    return {"Authorization": f"Bearer {server.auth_token}"}


def trial_server(mcp_app: object, make: Callable[[], Any]) -> tuple[Any, Any]:
    """(the server of a Claude or CLI trial, the async context to enter around its use). The
    runner's own when it gave one (`RecordingApp.http_server`: a server under test, which the
    runner starts and stops), else `make()`, the leg's own `McpHttpServer`."""
    shared = getattr(mcp_app, "http_server", None)
    if shared is not None:
        return shared, contextlib.nullcontext(shared)
    server = make()
    return server, server


def held_to(mcp_app: object) -> dict[str, str]:
    """The listing a leg's own server must have, when the run offers the server's whole default
    list (`RecordingApp.surface_sha`, set by the runner; design/52); else nothing: its set's
    recorded hash decides (`served_surface_problem`)."""
    sha = getattr(mcp_app, "surface_sha", "")
    return {"surface_sha": sha} if sha else {}


def new_scratch(prefix: str = "k2val-cli-") -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))


if __name__ == "__main__":
    sys.exit(serve(sys.argv[1:]))
