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
  dirty, whether it is the harness's own, the surface hash and the preview flag.

What an old checkout lacks is degraded explicitly, never filled in: no `ONEDATA_MCP_TOOLS` (the
shim removes the other tools itself), no `ONEDATA_MCP_DOTENV` switch (a discoverable `.env` is
refused), no host guard (the shim checks the hosts), and no per-call audit record of the
readiness tools (`audit` stays None, which the scorer reads as UNVERIFIED, never as "wrote
nothing"; none of PPAM's tool sets offers a readiness tool).

    python -m benchmark.k2val.server_under_test hashes --checkout <dir> [--python <py>]
    python -m benchmark.k2val.server_under_test preflight --config <toml> --checkout <dir>

`hashes` prints, offline (no federation, no network), the surface hash of each of PPAM's offered
sets as that checkout serves them. `preflight` calls the federation (no model): it serves the
checkout's space-listing tools and asks them for the user's spaces and one space's providers.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmark.k2val.config import ConfigError, K2valConfig, ServerConf
from benchmark.k2val.mcp_http import McpHttpServer, new_scratch

SHIM = Path(__file__).resolve().parent / "server_shim" / "serve_checkout.py"
REPO_ROOT = Path(__file__).resolve().parents[2]
# The tools the preflight serves: the ones PPAM's snapshot resolves space names with.
PREFLIGHT_TOOLS = frozenset({"list_space_providers", "list_user_spaces"})


class ServerUnderTestError(ConfigError):
    """The server under test cannot be used: a missing checkout or Python, or no recorded
    surfaces for its commit. Refused before any trial."""


# --- the checkout --------------------------------------------------------------------------


@dataclass(frozen=True)
class CheckoutFacts:
    checkout: str
    commit: str
    dirty: bool  # tracked files differ from the commit
    own: bool  # the harness's own checkout (its path, or its commit)

    def to_json(self) -> dict[str, Any]:
        return {"commit": self.commit, "dirty": self.dirty, "own_checkout": self.own}


def _git(checkout: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(checkout), *args], capture_output=True, text=True, check=False
    )
    if out.returncode != 0:
        raise ServerUnderTestError(
            f"git {' '.join(args)} failed in {checkout}: {out.stderr[-200:]}"
        )
    return out.stdout.strip()


def checkout_facts(conf: ServerConf, *, harness_root: Path = REPO_ROOT) -> CheckoutFacts:
    checkout = conf.checkout_path
    commit = _git(checkout, "rev-parse", "HEAD")
    dirty = bool(_git(checkout, "status", "--porcelain", "--untracked-files=no"))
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
    facts: CheckoutFacts,
) -> Mapping[frozenset[str], tuple[str, str]]:
    """The recorded surfaces the served listings are checked against."""
    from benchmark.k2val.surfaces import CHECKOUT_SURFACES, RECORDED_SURFACES

    if facts.own:
        return RECORDED_SURFACES
    for commit, (_, table) in CHECKOUT_SURFACES.items():
        if facts.commit == commit:
            return table
    raise ServerUnderTestError(
        f"no recorded surfaces for the checkout at {facts.commit[:12]}: record them in "
        "surfaces.CHECKOUT_SURFACES (`make k2val-surfaces ROOT=<checkout>`) or run from it"
    )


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
    def resolve(cls, conf: ServerConf, *, harness_root: Path = REPO_ROOT) -> ServerUnderTest:
        validate(conf)
        facts = checkout_facts(conf, harness_root=harness_root)
        return cls(conf, facts, surface_table(facts))

    def to_json(self) -> dict[str, Any]:
        """What run.json records (no local path: a report may quote it)."""
        return self.facts.to_json()


# --- one trial's server --------------------------------------------------------------------


class CheckoutServer(McpHttpServer):
    """`mcp_http.McpHttpServer` for a checkout: the same loopback URL, the same record format,
    run by the checkout's Python in the scratch directory, its listing written to `info`."""

    def __init__(
        self,
        config_path: str | Path,
        tools: frozenset[str],
        scratch: Path,
        server: ServerConf,
        *,
        preview: bool = False,
        base_dir: Path | None = None,
    ) -> None:
        super().__init__(Path(config_path).absolute(), tools, scratch)
        self.server = server
        self.preview = preview
        self.base_dir = (base_dir or Path.cwd()).absolute()
        self.info_path = scratch / "server-info.json"
        self.cwd = scratch

    def command(self) -> list[str]:
        return [
            str(self.server.python_path),
            str(SHIM),
            "--config",
            self.config_path,
            "--checkout",
            str(self.server.checkout_path),
            "--tools",
            ",".join(self.tools),
            "--port",
            str(self.port),
            "--record",
            str(self.record_path),
            "--info",
            str(self.info_path),
            "--base-dir",
            str(self.base_dir),
            *(["--preview"] if self.preview else []),
        ]

    def info(self) -> dict[str, Any]:
        """What the shim wrote of the server it serves (the rows, their hash, the module)."""
        return json.loads(self.info_path.read_text(encoding="utf-8"))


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
    a client of a loopback server. An error result raises ToolError with its text, as an
    in-process tool error does. `remote`: the calls are made elsewhere, so no in-process audit
    record exists for them (`RecordingApp` leaves `audit` None)."""

    remote = True

    def __init__(self, target: Any) -> None:
        self.target = target  # the server's URL (a FastMCP app in the unit tests)
        self._client: Any = None

    async def __aenter__(self) -> RemoteApp:
        from fastmcp import Client

        self._client = Client(self.target)
        await self._client.__aenter__()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        if self._client is not None:
            await self._client.__aexit__(*exc)
            self._client = None

    async def list_tools(self) -> list[RemoteTool]:
        return [RemoteTool(t) for t in await self._client.list_tools()]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        from fastmcp.exceptions import ToolError

        result = await self._client.call_tool(name, arguments, raise_on_error=False)
        if result.is_error:
            text = "".join(getattr(c, "text", "") for c in result.content or [])
            raise ToolError(text or f"tool {name!r} failed")
        return result


def server_record(sut: ServerUnderTest, server: CheckoutServer, info: dict | None) -> dict:
    """What a trial records of the server that ran: `CheckoutFacts`, the surface the client
    was served and how the shim served it."""
    info = info or {}
    return {
        **sut.facts.to_json(),
        "surface_sha": info.get("surface_sha"),
        "preview": server.preview,
        "onedata_mcp_file": info.get("onedata_mcp_file"),
        "python": info.get("python"),
        "audit_record": info.get("audit_record"),
        "instructions_sha": info.get("instructions_sha"),
    }


def attach_server_audits(calls: list[Any], records: list[Any]) -> None:
    """The readiness tools' audit records, from the server's own record of the calls, onto the
    client's records (`RecordingApp` makes none for a remote server): only when the two lists
    pair up call for call (the same tools in the same order); otherwise every audit stays None
    (UNVERIFIED), never guessed."""
    mcp_calls = [c for c in calls if getattr(c, "source", "mcp") == "mcp"]
    if [c.tool for c in mcp_calls] != [r.tool for r in records]:
        return
    for call, record in zip(mcp_calls, records, strict=True):
        if call.audit is None and record.audit is not None:
            call.audit = record.audit


# --- the commands --------------------------------------------------------------------------


def offline_rows(
    checkout: Path, python: Path, tools: Iterable[str], *, preview: bool
) -> tuple[list[dict], str]:
    """(the rows, their surface hash) of an offered set as the checkout serves it, computed
    without a federation (`serve_checkout.py --offline-rows`)."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="k2val-sut-rows-") as scratch:
        out = subprocess.run(
            [
                str(python),
                str(SHIM),
                "--offline-rows",
                "--checkout",
                str(checkout),
                "--tools",
                ",".join(sorted(tools)),
                *(["--preview"] if preview else []),
            ],
            capture_output=True,
            text=True,
            cwd=scratch,
            check=False,
        )
    if out.returncode != 0:
        raise ServerUnderTestError(f"offline listing failed: {out.stderr[-400:]}")
    data = json.loads(out.stdout)
    return data["rows"], data["surface_sha"]


def hashes_main(argv: list[str]) -> int:
    from benchmark.k2val.ppam_scenarios import PP_TOOL_SETS

    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.server_under_test hashes")
    p.add_argument("--checkout", required=True)
    p.add_argument("--python", default="")
    a = p.parse_args(argv)
    conf = ServerConf(a.checkout, a.python)
    validate(conf)
    facts = checkout_facts(conf)
    print(f"# checkout commit {facts.commit} (dirty: {facts.dirty})")
    for tools, name in sorted(PP_TOOL_SETS.items(), key=lambda kv: kv[1]):
        preview = needs_preview(tools)
        _, sha = offline_rows(conf.checkout_path, conf.python_path, tools, preview=preview)
        flag = " (preview)" if preview else ""
        print(f"{name}\t{sha}\t{','.join(sorted(tools))}{flag}")
    return 0


async def _preflight(cfg: K2valConfig, conf: ServerConf, space: str) -> list[str]:
    lines: list[str] = []
    scratch = new_scratch("k2val-sut-preflight-")
    try:
        server = CheckoutServer(cfg.path or "", PREFLIGHT_TOOLS, scratch, conf)
        async with server, RemoteApp(server.url) as app:
            lines.append(f"served: {server.info().get('names')}")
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
    from benchmark.k2val.secrets import say

    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.server_under_test preflight")
    p.add_argument("--config", required=True)
    p.add_argument("--checkout", required=True)
    p.add_argument("--python", default="")
    p.add_argument("--space", default="", help="default: the first config's space")
    a = p.parse_args(argv)
    cfg = load_config(a.config)  # the host guard runs here
    configure_environment(cfg)  # registers the tokens with the masker (redaction)
    conf = ServerConf(a.checkout, a.python)
    sut = ServerUnderTest.resolve(conf)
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
