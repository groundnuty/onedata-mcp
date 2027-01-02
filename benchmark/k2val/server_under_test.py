"""The MCP server under test: the harness's own code, or a GIVEN CHECKOUT (design/21).

By default the panel tests the code it runs from: the API legs call the tools in process
(`app.build_app`), the Claude and CLI legs reach `mcp_http`'s loopback server. With `[server]
checkout` (or `--server-checkout`) EVERY leg reaches the server of that checkout instead, run by
the checkout's own Python (`[server] python`, default `<checkout>/.venv/bin/python`) behind
`server_shim/serve_checkout.py`: PPAM's frozen snapshot is one such checkout, the harness's own
another (both through the same subprocess path, so transport is not a difference between them).

Per trial (`runner.run_trial`), one `CheckoutServer` serves the scenario's tools on 127.0.0.1:
- the API legs call it through `RemoteApp` (a client), wrapped by the usual `RecordingApp`
  (allow-list, the per-call cap, the call records);
- the Claude and CLI legs are given its URL (`RecordingApp.http_server`), and its own record of
  the calls is their trace, as with `mcp_http`;
- before the model is called, the listing the client gets must hash to the offered set's
  recorded surface for THAT server (`surface_table`): the harness's own checkout uses
  `surfaces.RECORDED_SURFACES`; another one the table recorded for its commit
  (`surfaces.CHECKOUT_SURFACES`), and a checkout with no recorded table is refused.
- the trial records which server ran (`server_record`): its commit, whether its tree was
  dirty, whether it is the harness's own, the surface hash the client was served (checked
  against the one the server published) and the preview flag.

How the server is kept to the trial (the shim's docstring has the server's side):
- a client needs the trial's bearer token (`McpHttpServer`): random per start, handed to the
  server in a 0600 file, never on a command line or in an environment; the API legs' `RemoteApp`,
  the Claude leg (a 0600 MCP config file) and the CLI legs (a file in the jail's fresh home)
  send it, and a request without it is refused and counted (`refused()`);
- the server binds its own port and publishes it once its tool set is checked;
- it runs with an allow-listed environment (`serve_checkout.allowed_env`) under `python -I`,
  dies with the harness, and masks every token in what it records, returns and prints;
- the checkout must be the commit it says: a non-own checkout with changes (tracked files, or
  untracked files under `onedata_mcp/`) is refused unless `[server] allow_dirty = true`;
- every client step has a timeout, and the client's teardown never keeps the server's own stop
  from running;
- the API legs' client has explicit transport timeouts and retries a stalled connect; a session
  it loses mid-trial anyway makes the trial a HARNESS_ERROR, never a scored answer (design/10,
  "A lost MCP session").

What an old checkout lacks is degraded explicitly, never filled in: no `ONEDATA_MCP_TOOLS` (the
shim removes the other tools itself), no `ONEDATA_MCP_DOTENV` switch (a discoverable `.env` is
refused), no host guard (the shim checks the hosts), no small-model gates (a config that names
one is refused, and a trial records None for them: `gates_on`), and no per-call audit record of the
readiness tools (`audit` stays None, which the scorer reads as UNVERIFIED, never as "wrote
nothing"; none of PPAM's tool sets offers a readiness tool).

    python -m benchmark.k2val.server_under_test hashes --checkout <dir> [--python <py>]
    python -m benchmark.k2val.server_under_test preflight --config <toml> --checkout <dir>

`hashes` prints, offline (no federation, no network), the surface hash of each of PPAM's offered
sets as that checkout serves them (`--panel`: and of the panel's own six). `preflight` calls the
federation (no model): it serves the checkout's space-listing tools and asks them for the user's
spaces and one space's providers.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import math
import os
import shutil
import subprocess
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from benchmark.k2val.config import ConfigError, K2valConfig, ModelConf, ServerConf
from benchmark.k2val.mcp_http import SHIM_PATH, McpHttpServer, new_scratch, shim

SHIM = SHIM_PATH
GIT_TIMEOUT_S = 30.0
OFFLINE_ROWS_TIMEOUT_S = 180.0
# RemoteApp: connecting, listing; a call's own cap is the runner's (+ this margin); teardown
STEP_TIMEOUT_S = 30.0
CALL_MARGIN_S = 30.0
TEARDOWN_TIMEOUT_S = 10.0
# RemoteApp's HTTP transport (design/10, "A lost MCP session"). fastmcp's own fixes connect,
# write and pool at 30 s, STEP_TIMEOUT_S too, and in its streamable-HTTP client a transport error
# on one request ends the whole session. A connect to the loopback server is tried
# CONNECT_RETRIES + 1 times, CONNECT_TIMEOUT_S each: httpcore retries a connect only, before any
# byte of the request is sent, so a request is never sent twice. The whole connect budget, and
# writing a request or waiting for a pooled connection (TRANSPORT_STEP_TIMEOUT_S), end before a
# step's timeout, so the transport's own error is the one recorded. Reading an answer is bounded
# by the call's timeout (the per-call cap plus CALL_MARGIN_S): a tool's whole run, the readiness
# tools' waits of up to 150 s included, is one open response, never a connect.
CONNECT_TIMEOUT_S = 5.0
CONNECT_RETRIES = 2
TRANSPORT_STEP_TIMEOUT_S = 15.0
# A trial whose client lost its session: HARNESS_ERROR, its error starting with this, flagged
SESSION_LOST_ERROR = "MCP session lost"
SESSION_LOST_FLAG = "mcp_session_lost"
REPO_ROOT = Path(__file__).resolve().parents[2]
# The tools the preflight serves: the ones PPAM's snapshot resolves space names with.
PREFLIGHT_TOOLS = frozenset({"list_space_providers", "list_user_spaces"})


class ServerUnderTestError(ConfigError):
    """The server under test cannot be used: a missing checkout or Python, or no recorded
    surfaces for its commit. Refused before any trial."""


class McpSessionLost(RuntimeError):
    """A call made after the client's session to the server ended: it is not sent."""


def connect_budget_s() -> float:
    """The longest a request waits for its connection to the server: every attempt, and
    httpcore's backoff between them (0 s, then 0.5 s, doubling)."""
    from httpcore._async.connection import RETRIES_BACKOFF_FACTOR, exponential_backoff

    backoff = sum(itertools.islice(exponential_backoff(RETRIES_BACKOFF_FACTOR), CONNECT_RETRIES))
    return (CONNECT_RETRIES + 1) * CONNECT_TIMEOUT_S + backoff


# --- the checkout --------------------------------------------------------------------------


@dataclass(frozen=True)
class CheckoutFacts:
    checkout: str
    commit: str
    dirty: bool  # tracked files differ from the commit, or untracked files under onedata_mcp/
    own: bool  # the harness's own checkout (its path, or its commit)

    def to_json(self) -> dict[str, Any]:
        return {"commit": self.commit, "dirty": self.dirty, "own_checkout": self.own}


def _git(checkout: Path, *args: str) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(checkout), *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=GIT_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        raise ServerUnderTestError(
            f"git {' '.join(args)} did not answer in {GIT_TIMEOUT_S:.0f}s in {checkout}"
        ) from None
    if out.returncode != 0:
        raise ServerUnderTestError(
            f"git {' '.join(args)} failed in {checkout}: {out.stderr[-200:]}"
        )
    return out.stdout.strip()


def checkout_facts(conf: ServerConf, *, harness_root: Path = REPO_ROOT) -> CheckoutFacts:
    checkout = conf.checkout_path
    commit = _git(checkout, "rev-parse", "HEAD")
    dirty = bool(_git(checkout, "status", "--porcelain", "--untracked-files=no")) or bool(
        _git(checkout, "status", "--porcelain", "--untracked-files=all", "--", "onedata_mcp")
    )
    own = checkout == harness_root.resolve()
    if not own:
        try:
            own = commit == _git(harness_root, "rev-parse", "HEAD")
        except ServerUnderTestError:
            own = False
    return CheckoutFacts(str(checkout), commit, dirty, own)


def validate(conf: ServerConf) -> None:
    """The checkout holds a server and a Python to run it with; the shim is there."""
    checkout = conf.checkout_path
    if not (checkout / "onedata_mcp" / "main.py").is_file():
        raise ServerUnderTestError(f"server.checkout {checkout} holds no onedata_mcp/main.py")
    if not conf.python_path.is_file():
        raise ServerUnderTestError(
            f"server.python {conf.python_path} is not a file (create the checkout's own venv: "
            "`uv sync` in it; a venv is never shared between checkouts)"
        )
    if not SHIM.is_file():
        raise ServerUnderTestError(f"the server shim is missing: {SHIM}")


def surface_table(
    facts: CheckoutFacts, level: str | None = None
) -> Mapping[frozenset[str], tuple[str, str]]:
    """The recorded surfaces the served listings are checked against, at this level of delete
    protection."""
    from benchmark.k2val.surfaces import CHECKOUT_SURFACES, recorded_at

    if facts.own:
        return recorded_at(level)
    if facts.commit in CHECKOUT_SURFACES:
        return recorded_at(level, facts.commit)
    raise ServerUnderTestError(
        f"no recorded surfaces for the checkout at {facts.commit[:12]}: record them in "
        "surfaces.CHECKOUT_SURFACES (`make k2val-surfaces ROOT=<checkout>`) or run from it"
    )


def gates_on(conf: ModelConf, server: ServerUnderTest | None) -> tuple[str, ...] | None:
    """The small-model gates (design/49) that are on in the server of this config's trials: the
    config's, with which the in-process app is called and which a server in its own process refuses
    to start without (`serve_checkout.served_gates`). None for a checkout from before the gates,
    whose behaviour in their place is its commit's."""
    if server is not None:
        checkout = server.conf.checkout_path
        if not (checkout / "onedata_mcp" / "small_model_gates.py").is_file():
            return None
    return conf.gates


def needs_preview(tools: Iterable[str]) -> bool:
    """A tool the harness's server registers only under the preview flag (`get_file_id` in
    PPAM's A3): the shim then sets the flag and keeps the base instructions."""
    from onedata_mcp.tool_maturity import FLAG_GATED

    return bool(set(tools) & FLAG_GATED)


@dataclass(frozen=True)
class ServerUnderTest:
    """The resolved `[server]`: the checkout, its facts and the surface table to check."""

    conf: ServerConf
    facts: CheckoutFacts
    table: Mapping[frozenset[str], tuple[str, str]]

    @classmethod
    def resolve(
        cls, conf: ServerConf, *, harness_root: Path = REPO_ROOT, level: str | None = None
    ) -> ServerUnderTest:
        validate(conf)
        facts = checkout_facts(conf, harness_root=harness_root)
        if facts.dirty and not facts.own and not conf.allow_dirty:
            raise ServerUnderTestError(
                f"the checkout at {facts.commit[:12]} has changes (tracked files, or untracked "
                "files under onedata_mcp/): its server is not that commit's. Commit or remove "
                "them, or set [server] allow_dirty = true to run it anyway (recorded as dirty)"
            )
        return cls(conf, facts, surface_table(facts, level))

    def to_json(self) -> dict[str, Any]:
        """What run.json records (no local path: a report may quote it)."""
        return self.facts.to_json()


# --- one trial's server --------------------------------------------------------------------


class CheckoutServer(McpHttpServer):
    """`mcp_http.McpHttpServer` for a checkout: the same loopback URL, token and record format,
    run by the checkout's Python (`-I`, an allow-listed environment) in the scratch directory,
    its listing written to `info`. Once it serves, a client of its own lists the tools and the
    hash of that listing (`client_surface_sha`) must be the one the server published."""

    def __init__(
        self,
        config_path: str | Path,
        tools: frozenset[str],
        scratch: Path,
        server: ServerConf,
        *,
        preview: bool = False,
        base_dir: Path | None = None,
        gates: Iterable[str] = (),
        protection: str | None = None,
        memory_log: Path | None = None,
    ) -> None:
        super().__init__(
            Path(config_path).absolute(),
            tools,
            scratch,
            gates=gates,
            protection=protection,
            memory_log=memory_log,
        )
        self.server = server
        self.preview = preview
        self.base_dir = (base_dir or Path.cwd()).absolute()
        self.cwd = scratch
        self.client_surface_sha: str | None = None

    def command(self) -> list[str]:
        return [
            str(self.server.python_path),
            "-I",  # no PYTHON* variable, no user site, not the script's directory on the path
            str(SHIM),
            *self.server_args(),
            "--checkout",
            str(self.server.checkout_path),
            "--base-dir",
            str(self.base_dir),
            *(["--preview"] if self.preview else []),
        ]

    @staticmethod
    def child_env() -> dict[str, str]:
        """The allow-listed variables only (`serve_checkout.allowed_env`)."""
        return shim().allowed_env(os.environ)

    async def __aenter__(self) -> CheckoutServer:
        await super().__aenter__()
        try:
            from benchmark.k2val.surfaces import surface_sha

            async with RemoteApp(self.url, auth=self.auth_token) as app:
                self.client_surface_sha = surface_sha(await app.list_tools())
            published = (self.info() or {}).get("surface_sha")
            if self.client_surface_sha != published:
                raise ServerUnderTestError(
                    f"the client was served the surface {str(self.client_surface_sha)[:12]}, "
                    f"the server published {str(published)[:12]}"
                )
        except asyncio.CancelledError:
            self._kill_now()
            raise
        except BaseException:
            await self._stop()
            raise
        return self


class RemoteTool:
    """A tool as a client lists it, with the attribute the OpenAI and Anthropic exports read
    (`parameters`) beside the MCP ones (`surfaces.manifest_text` reads those)."""

    def __init__(self, tool: Any) -> None:
        self._tool = tool

    def __getattr__(self, name: str) -> Any:
        return getattr(self._tool, name)

    @property
    def parameters(self) -> dict:
        return self._tool.inputSchema


class RemoteApp:
    """The app interface the API legs and `RecordingApp` use (`list_tools`, `call_tool`), over
    a client of a loopback server, which it authenticates with the trial's token (`auth`). An
    error result raises ToolError with its text, as an in-process tool error does. `remote`: the
    calls are made elsewhere, so no in-process audit record exists for them (`RecordingApp`
    leaves `audit` None).

    Every step has a timeout: connecting and listing `step_timeout_s`, a call `call_timeout_s`
    (above the runner's own per-call cap, which normally ends a call first); one that fires says
    so (never an empty error). Closing the client never raises, nor waits past
    `TEARDOWN_TIMEOUT_S` (a cancellation still propagates), so that the server's own stop,
    entered before this client, always runs.

    A loopback server's client has the harness's own HTTP transport (`http_client`: explicit
    timeouts, a stalled connect retried, no proxy). Its session can still end mid-trial: in the
    streamable-HTTP client a transport error on one request (a connect that never completes, a
    server gone) ends the whole session, and every later call would fail. `session_lost()` says
    why it ended (the transport's own error, the first loss); the runner then stores the trial as
    HARNESS_ERROR (design/10, "A lost MCP session"). A call made after the loss raises
    `McpSessionLost` and is not sent."""

    remote = True

    def __init__(
        self,
        target: Any,
        *,
        auth: str | None = None,
        call_timeout_s: float = 300.0 + CALL_MARGIN_S,
        step_timeout_s: float = STEP_TIMEOUT_S,
    ) -> None:
        self.target = target  # the server's URL (a FastMCP app in the unit tests)
        self.auth = auth
        self.call_timeout_s = call_timeout_s
        self.step_timeout_s = step_timeout_s
        self._client: Any = None
        self.lost: str | None = None  # why the session ended before the trial did (the first)

    def http_client(
        self,
        headers: dict[str, str] | None = None,
        auth: Any = None,
        follow_redirects: bool = True,
        **_: Any,
    ) -> Any:
        """The HTTP client of the streamable-HTTP transport (fastmcp's `httpx_client_factory`):
        the timeouts above, whatever fastmcp proposes; a connect retried CONNECT_RETRIES times;
        no environment proxy (a loopback request never goes through one)."""
        import httpx

        return httpx.AsyncClient(
            headers=headers,
            auth=auth,
            follow_redirects=follow_redirects,
            timeout=httpx.Timeout(
                connect=CONNECT_TIMEOUT_S,
                read=self.call_timeout_s,
                write=TRANSPORT_STEP_TIMEOUT_S,
                pool=TRANSPORT_STEP_TIMEOUT_S,
            ),
            transport=httpx.AsyncHTTPTransport(retries=CONNECT_RETRIES),
            trust_env=False,
        )

    async def __aenter__(self) -> RemoteApp:
        from fastmcp import Client
        from fastmcp.client.transports import StreamableHttpTransport

        kwargs: dict[str, Any] = {
            "timeout": self.call_timeout_s,
            "init_timeout": self.step_timeout_s,
        }
        target = self.target
        if isinstance(target, str):
            if not self.auth:
                raise ValueError("a loopback server's client needs the trial's token")
            kwargs["auth"] = self.auth  # sent as `Authorization: Bearer <token>`
            target = StreamableHttpTransport(target, httpx_client_factory=self.http_client)
        client = Client(target, **kwargs)
        try:
            async with asyncio.timeout(self.step_timeout_s):
                await client.__aenter__()
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            await _close_quietly(client)
            raise TimeoutError(
                f"the MCP server did not answer the client's connection in {self.step_timeout_s:g}s"
            ) from None
        except BaseException:
            await _close_quietly(client)
            raise
        self._client = client
        return self

    async def __aexit__(self, *exc: Any) -> None:
        client, self._client = self._client, None
        if client is not None:
            await _close_quietly(client, *exc)

    def session_lost(self) -> str | None:
        """Why the client's session ended before the trial did (the transport's own error), or
        None while it serves. Read before the client is closed."""
        client = self._client
        if self.lost is None and client is not None and not _connected(client):
            self.lost = _loss_reason(client, None)
        return self.lost

    def _note_loss(self, error: BaseException | None) -> None:
        client = self._client
        if self.lost is None and client is not None and not _connected(client):
            self.lost = _loss_reason(client, error)

    def _refuse_if_lost(self) -> None:
        if self.session_lost() is not None:
            raise McpSessionLost(
                f"the MCP session to the server was lost earlier in this trial ({self.lost}); "
                "the call was not sent"
            )

    async def list_tools(self) -> list[RemoteTool]:
        self._refuse_if_lost()
        try:
            async with asyncio.timeout(self.step_timeout_s):
                return [RemoteTool(t) for t in await self._client.list_tools()]
        except TimeoutError:
            self._note_loss(None)
            raise TimeoutError(
                f"the MCP server did not answer the tool listing in {self.step_timeout_s:g}s"
            ) from None
        except Exception as e:
            self._note_loss(e)
            raise

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        from fastmcp.exceptions import ToolError

        self._refuse_if_lost()
        try:
            async with asyncio.timeout(self.call_timeout_s):
                result = await self._client.call_tool(name, arguments, raise_on_error=False)
        except TimeoutError:
            self._note_loss(None)
            raise TimeoutError(
                f"the MCP server did not answer the call of {name!r} in {self.call_timeout_s:g}s"
            ) from None
        except Exception as e:
            self._note_loss(e)
            raise
        if result.is_error:
            text = "".join(getattr(c, "text", "") for c in result.content or [])
            raise ToolError(text or f"tool {name!r} failed")
        return result


def _connected(client: Any) -> bool:
    is_connected = getattr(client, "is_connected", None)
    return True if is_connected is None else bool(is_connected())


def _session_failure(client: Any) -> BaseException | None:
    """The exception that ended a fastmcp client's background session task, if it ended so (best
    effort: fastmcp's internal state, read at 3.2; None when it is not there)."""
    state = getattr(client, "_session_state", None)
    task = getattr(state, "session_task", None)
    if task is None or not task.done() or task.cancelled():
        return None
    return task.exception()


def _causes(error: BaseException, depth: int = 0) -> list[BaseException]:
    """`error` and what it came from (`__cause__`, `__context__`, an exception group's
    members), depth first, each once."""
    if depth > 8:
        return []
    out = [error]
    nested: list[BaseException] = list(getattr(error, "exceptions", ()) or ())
    nested += [e for e in (error.__cause__, error.__context__) if e is not None]
    for inner in nested:
        out += [e for e in _causes(inner, depth + 1) if e not in out]
    return out


TRANSPORT_PACKAGES = ("httpx", "httpcore", "anyio")


def _loss_reason(client: Any, error: BaseException | None) -> str:
    """What ended the session, for the trial's record: the session task's own error (else the
    call's), its message, and the transport errors it is or came from (`[httpx.ConnectTimeout]`:
    fastmcp reports a connect timeout as "Timed out while waiting for response.")."""
    cause = _session_failure(client) or error
    if cause is None:
        return "the client's session ended (no error recorded)"
    transport = [
        f"{type(e).__module__.split('.')[0]}.{type(e).__name__}"
        for e in _causes(cause)
        if type(e).__module__.split(".")[0] in TRANSPORT_PACKAGES
    ]
    text = f"{type(cause).__name__}: {str(cause)[:300]}"
    return text + (f" [{', '.join(dict.fromkeys(transport))}]" if transport else "")


async def _close_quietly(client: Any, *exc: Any) -> None:
    """Close a client within TEARDOWN_TIMEOUT_S; an error or a timeout there is dropped (the
    server is stopped next either way). A cancellation propagates."""
    exc = exc or (None, None, None)
    try:
        async with asyncio.timeout(TEARDOWN_TIMEOUT_S):
            await client.__aexit__(*exc)
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001, S110 - a client that does not close is dropped
        pass


def server_record(sut: ServerUnderTest, server: CheckoutServer, info: dict | None) -> dict:
    """What a trial records of the server that ran: `CheckoutFacts`, the surface the client
    was served (its own listing's hash, checked equal to the one the server published) and how
    the shim served it."""
    info = info or {}
    return {
        **sut.facts.to_json(),
        "surface_sha": server.client_surface_sha,
        "preview_reset": info.get("preview_reset"),
        "preview": server.preview,
        "onedata_mcp_file": info.get("onedata_mcp_file"),
        "python": info.get("python"),
        "audit_record": info.get("audit_record"),
        "instructions_sha": info.get("instructions_sha"),
        "small_model_gates": info.get("small_model_gates"),
        "delete_protection": info.get("delete_protection"),
    }


def _overlapping_tools(records: Iterable[Any]) -> set[str]:
    """The tools with two calls that ran at the same time (an unknown end overlaps all later)."""
    spans: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for r in records:
        start = float(r.started_at or 0.0)
        end = float(r.ended_at or 0.0)
        spans[r.tool].append((start, end if end >= start else math.inf))
    out = set()
    for tool, runs in spans.items():
        runs.sort()
        if any(nxt[0] < cur[1] for cur, nxt in zip(runs, runs[1:], strict=False)):
            out.add(tool)
    return out


def attach_server_audits(calls: list[Any], records: list[Any]) -> None:
    """The readiness tools' audit records, from the server's own record of the calls, onto the
    client's records (`RecordingApp` makes none for a remote server): only when the two lists
    pair up call for call (the same tools in the same order); otherwise every audit stays None
    (UNVERIFIED), never guessed. The server writes a call's record when it ends: two calls of one
    tool that overlap may end in either order, so their audits stay None too."""
    mcp_calls = [c for c in calls if getattr(c, "source", "mcp") == "mcp"]
    if [c.tool for c in mcp_calls] != [r.tool for r in records]:
        return
    ambiguous = _overlapping_tools(mcp_calls) | _overlapping_tools(records)
    for call, record in zip(mcp_calls, records, strict=True):
        if call.tool in ambiguous:
            continue
        if call.audit is None and record.audit is not None:
            call.audit = record.audit


# --- the commands --------------------------------------------------------------------------


def offline_rows(
    checkout: Path,
    python: Path,
    tools: Iterable[str] | None,
    *,
    preview: bool,
    protection: str | None,
) -> tuple[list[dict], str]:
    """(the rows, their surface hash) of `offline_listing`. The level is to be said each time: a
    listing at another level than the run's is of other tools."""
    data = offline_listing(checkout, python, tools, preview=preview, protection=protection)
    return data["rows"], data["surface_sha"]


def offline_listing(
    checkout: Path,
    python: Path,
    tools: Iterable[str] | None,
    *,
    preview: bool,
    protection: str | None = None,
    select: str = "",
) -> dict[str, Any]:
    """An offered set as the checkout serves it, computed without a federation (`serve_checkout.py
    --offline-rows`): its `rows`, their `surface_sha`, and the server's level of delete protection
    (`delete_protection`; None: it has no levels). `tools` None: what the server lists by default
    (`--default-list`, design/52). `protection`: the level to list at; None: the server's own.
    `select`: with `tools` None, the list under this ONEDATA_MCP_TOOLS, and `notice`, what the
    server says of what it leaves out (design/72)."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="k2val-sut-rows-") as scratch:
        try:
            out = subprocess.run(
                [
                    str(python),
                    "-I",
                    str(SHIM),
                    "--offline-rows",
                    "--checkout",
                    str(checkout),
                    "--tools",
                    ",".join(sorted(tools or ())),
                    *(["--default-list"] if tools is None else []),
                    *(["--select", select] if select else []),
                    *(["--preview"] if preview else []),
                    *(["--delete-protection", protection] if protection else []),
                ],
                capture_output=True,
                text=True,
                cwd=scratch,
                env=shim().allowed_env(os.environ),
                check=False,
                timeout=OFFLINE_ROWS_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            raise ServerUnderTestError(
                f"offline listing did not end in {OFFLINE_ROWS_TIMEOUT_S:.0f}s"
            ) from None
    if out.returncode != 0:
        raise ServerUnderTestError(f"offline listing failed: {out.stderr[-400:]}")
    return json.loads(out.stdout)


def hashes_main(argv: list[str]) -> int:
    from benchmark.k2val.copy_scenarios import COPY_TOOLS
    from benchmark.k2val.ppam_scenarios import PP_TOOL_SETS
    from benchmark.k2val.surfaces import PANEL_TOOL_SETS

    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.server_under_test hashes")
    p.add_argument("--checkout", required=True)
    p.add_argument("--python", default="")
    p.add_argument(
        "--panel",
        action="store_true",
        help="also the panel's own offered sets (surfaces.PANEL_TOOL_SETS) and copy_file's",
    )
    a = p.parse_args(argv)
    conf = ServerConf(a.checkout, a.python)
    validate(conf)
    facts = checkout_facts(conf)
    print(f"# checkout commit {facts.commit} (dirty: {facts.dirty})")
    more = {**PANEL_TOOL_SETS, frozenset(COPY_TOOLS): "COPY_TOOLS"} if a.panel else {}
    sets = {**PP_TOOL_SETS, **more}
    default, changed = changed_by_level(conf)
    if default is not None:
        print(f"# at the level {default}, the default; <set>@<level>: what another level changes")
    for tools, name in sorted(sets.items(), key=lambda kv: kv[1]):
        preview = needs_preview(tools)
        flag = " (preview)" if preview else ""
        for level in (None, *(at for at, names in changed.items() if names & tools)):
            _, sha = offline_rows(
                conf.checkout_path, conf.python_path, tools, preview=preview, protection=level
            )
            at = f"@{level}" if level else ""
            print(f"{name}{at}\t{sha}\t{','.join(sorted(tools))}{flag}")
    return 0


def changed_by_level(conf: ServerConf) -> tuple[str | None, dict[str, set[str]]]:
    """(the checkout's default level of delete protection, or None when it has no levels; each other
    level -> the tools whose definition differs there)."""
    from benchmark.k2val.protection import LEVELS, PROTECTION_ENV

    checkout, python = conf.checkout_path, conf.python_path
    if not shim().reads_variable(checkout, PROTECTION_ENV):
        return None, {}
    here = offline_listing(checkout, python, None, preview=False)
    was, default = {r["name"]: r for r in here["rows"]}, here["delete_protection"]
    out = {}
    for level in LEVELS:
        if level != default:
            rows, _ = offline_rows(checkout, python, None, preview=False, protection=level)
            out[level] = {r["name"] for r in rows if r != was.get(r["name"])}
    return default, out


async def _preflight(cfg: K2valConfig, conf: ServerConf, space: str) -> list[str]:
    lines: list[str] = []
    scratch = new_scratch("k2val-sut-preflight-")
    try:
        level = cfg.delete_protection
        server = CheckoutServer(cfg.path or "", PREFLIGHT_TOOLS, scratch, conf, protection=level)
        async with server, RemoteApp(server.url, auth=server.auth_token) as app:
            lines.append(f"served: {server.info().get('names')}")
            if level is not None:
                lines.append(f"delete protection: {level}")
            for name, args in (
                ("list_user_spaces", {}),
                ("list_space_providers", {"space_id": space}),
            ):
                try:
                    result = await app.call_tool(name, args)
                    text = "".join(getattr(c, "text", "") for c in result.content or [])
                    lines.append(f"{name}({args}): OK {preflight_summary(name, text)}")
                except Exception as e:  # noqa: BLE001 - the point is to show it
                    lines.append(f"{name}({args}): FAILED {type(e).__name__}: {str(e)[:400]}")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return lines


def preflight_summary(name: str, text: str) -> str:
    """What a preflight call answered, so that two servers' answers compare at a glance: the
    spaces listed (count and names) and the providers named; else the text's start."""
    try:
        body = json.loads(text)
    except ValueError:
        return text[:400]
    if isinstance(body, dict) and isinstance(body.get("result"), list):
        body = body["result"]
    if name == "list_user_spaces" and isinstance(body, list):
        names = sorted(str(s.get("name")) for s in body if isinstance(s, dict))
        return f"{len(names)} spaces: {', '.join(names)}"
    if name == "list_space_providers" and isinstance(body, dict):
        named = sorted(
            str(p.get("providerName")) for p in body.get("providers") or [] if isinstance(p, dict)
        )
        return f"{body.get('name')}: providers {', '.join(named)}"
    return text[:400]


def preflight_main(argv: list[str]) -> int:
    """Calls the FEDERATION (no model): run by the operator before a run on a checkout."""
    from benchmark.k2val.app import configure_environment
    from benchmark.k2val.config import load_config
    from benchmark.k2val.protection import add_option, with_protection
    from benchmark.k2val.secrets import say

    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.server_under_test preflight")
    p.add_argument("--config", required=True)
    p.add_argument("--checkout", required=True)
    p.add_argument("--python", default="")
    p.add_argument("--space", default="", help="default: the first config's space")
    p.add_argument("--allow-dirty", action="store_true", help="serve a checkout with changes")
    add_option(p)
    a = p.parse_args(argv)
    conf = ServerConf(a.checkout, a.python, allow_dirty=a.allow_dirty)
    # the host guard runs in load_config
    cfg = with_protection(replace(load_config(a.config), server=conf), a.delete_protection)
    configure_environment(cfg)  # registers the tokens with the masker (redaction)
    sut = ServerUnderTest.resolve(conf, level=cfg.delete_protection)
    space = a.space or next(iter(cfg.models.values())).space
    say(f"[preflight] server {json.dumps(sut.to_json())}")
    for line in asyncio.run(_preflight(cfg, conf, space)):
        say(f"[preflight] {line}")
    return 0


def main(argv: list[str] | None = None) -> int:
    import os

    argv = list(sys.argv[1:] if argv is None else argv)
    os.environ["ONEDATA_MCP_DOTENV"] = "0"
    if argv[:1] == ["hashes"]:
        return hashes_main(argv[1:])
    if argv[:1] == ["preflight"]:
        return preflight_main(argv[1:])
    print("usage: python -m benchmark.k2val.server_under_test {hashes,preflight} ...")
    return 2


if __name__ == "__main__":
    sys.exit(main())
