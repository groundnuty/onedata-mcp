"""`k2val scan`: the pre-flight scan for the CLI legs (wave 2).

The CLI agents send everything they see to a vendor. Before one may run, the scan collects what
it will see, from the server it will use (the server under test, `--server-checkout`, as the run
names it; else the harness's own code, as a CLI leg then serves it):

- every tool set any scenario offers (`Scenario.offered`, the runner's own rule), each served as
  a trial serves it, and the definitions and server instructions that server lists for it. A
  set the server refuses to serve is recorded: a trial of it could not run either;
- the prompts (each system prompt and every brief for the config's space);
- sample tool answers on a fixture, from the same server, for the sample tools it offers:
  `list_user_spaces`, `list_space_providers`, `get_file_distribution`, `check_readiness`, each
  called with the argument its own schema names;
- the provider ids, provider names, space name and fixture paths.

and checks each against a token list file (one token per line, matched case-insensitively as a
whole term) and an optional regex patterns file. It prints and records only match COUNTS per
category, never the matched text. A CLI leg refuses to start unless the latest scan made for its
config AND its server (`server_identity`, in the fingerprint) is clean (`latest_scan_is_clean`);
the scans of two servers sit side by side.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import shutil
import sys
import time
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from benchmark.k2val.config import (
    ConfigError,
    K2valConfig,
    ModelConf,
    load_config,
    read_federation_secrets,
)
from benchmark.k2val.scenarios import SCENARIOS, SYSTEM_PROMPT_TEMPLATE
from benchmark.k2val.secrets import SecretFileError, say

SCAN_VERSION = 2  # 2: every offered set, from the server under test, with its instructions
# The tools whose answers are sampled, in this order, when the server offers them.
SAMPLE_TOOLS = (
    "list_user_spaces",
    "list_space_providers",
    "get_file_distribution",
    "check_readiness",
)


class ToolCaller(Protocol):
    async def call(self, name: str, arguments: dict[str, Any]) -> str: ...


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------


def read_lines(path: str) -> list[str]:
    if not path:
        return []
    return [
        line.strip()
        for line in Path(path).expanduser().read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def compile_patterns(lines: list[str]) -> list[re.Pattern[str]]:
    out = []
    for n, line in enumerate(lines, start=1):
        try:
            out.append(re.compile(line))
        except re.error:
            # the line number only: the pattern itself is not echoed
            raise ConfigError(f"patterns file: line {n} is not a valid regex") from None
    return out


@dataclass
class ScanResult:
    categories: dict[str, dict[str, int]] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(c["tokens"] + c["patterns"] for c in self.categories.values())


_TERM_CHARS = r"A-Za-z0-9_.\-"


def _whole_term(token: str) -> re.Pattern[str]:
    """`token` as a whole term, case-insensitive. A token holding any other character (a
    space, `=`, `/`...) matches only as an entire line, as in the study-token check."""
    t = token.strip()
    if re.search(rf"[^{_TERM_CHARS}]", t):
        return re.compile(rf"^\s*{re.escape(t)}\s*$", re.IGNORECASE | re.MULTILINE)
    return re.compile(rf"(?<![{_TERM_CHARS}]){re.escape(t)}(?![{_TERM_CHARS}])", re.IGNORECASE)


def scan_texts(
    sources: dict[str, str], tokens: list[str], patterns: list[re.Pattern[str]]
) -> ScanResult:
    """Counts of token and pattern matches per category. Returns no matched text."""
    result = ScanResult()
    # A token matches as a whole term: not inside a longer run of letters, digits, `_`,
    # `.` or `-` (the convention of the study-token check this mirrors). Fixed strings that
    # must match anywhere belong in the patterns file, regex-escaped.
    token_res = [_whole_term(t) for t in tokens if t.strip()]
    for category, text in sources.items():
        result.categories[category] = {
            "tokens": sum(len(r.findall(text)) for r in token_res),
            "patterns": sum(len(p.findall(text)) for p in patterns),
        }
    return result


# ---------------------------------------------------------------------------
# What is served: the offered sets, the server, its listing
# ---------------------------------------------------------------------------


def offered_sets(cfg: K2valConfig) -> list[frozenset[str]]:
    """Every distinct tool set a scenario offers, in a stable order."""
    sets = {s.offered(cfg.tools_k1, cfg.tools_k2) for s in SCENARIOS.values()}
    return sorted(sets, key=sorted)


def server_identity(cfg: K2valConfig) -> dict[str, Any]:
    """The server a CLI leg of this config is served by: the server under test (`[server]`,
    `--server-checkout`) or the harness's own code, at which commit, and whether its tree has
    changes (`server_under_test.checkout_facts`). A scan holds for that server only."""
    from benchmark.k2val.config import ServerConf
    from benchmark.k2val.server_under_test import REPO_ROOT, checkout_facts

    kind = "harness" if cfg.server is None else "checkout"
    facts = checkout_facts(cfg.server or ServerConf(str(REPO_ROOT)))
    return {"kind": kind, "commit": facts.commit, "dirty": facts.dirty}


@dataclass
class Listing:
    """What the server lists across the offered sets: each distinct definition once, each
    distinct instructions text once, and the sets it served or refused."""

    definitions: list[dict[str, Any]] = field(default_factory=list)
    instructions: list[str] = field(default_factory=list)
    served: int = 0
    not_served: list[list[str]] = field(default_factory=list)

    def schemas(self) -> dict[str, dict[str, Any]]:
        return {d["name"]: d.get("inputSchema") or {} for d in self.definitions}


# (definitions, instructions) of the server serving one tool set
Serve = Callable[[frozenset[str]], Awaitable[tuple[list[dict[str, Any]], str | None]]]


async def collect_listing(sets: Iterable[frozenset[str]], serve: Serve) -> Listing:
    """Serve each set as a trial would and keep what its server lists. A server that refuses
    to start for a set (`McpHttpError`) is recorded as not served; any other failure stops the
    scan, as does a server that serves no set at all."""
    from benchmark.k2val.mcp_http import McpHttpError

    listing = Listing()
    seen: set[str] = set()
    for tools in sets:
        try:
            definitions, instructions = await serve(tools)
        except McpHttpError:
            listing.not_served.append(sorted(tools))
            continue
        listing.served += 1
        for definition in definitions:
            key = json.dumps(definition, sort_keys=True)
            if key not in seen:
                seen.add(key)
                listing.definitions.append(definition)
        if instructions and instructions not in listing.instructions:
            listing.instructions.append(instructions)
    if not listing.served:
        raise ConfigError("no offered tool set could be served: nothing a CLI leg sees is known")
    listing.definitions.sort(key=lambda d: (d["name"], json.dumps(d, sort_keys=True)))
    return listing


def _first_required(schema: dict[str, Any], fallback: str) -> str:
    required = schema.get("required") or []
    return str(required[0]) if required else fallback


def sample_calls(
    listing: Listing, *, space: str, sample_file: str, fixture_dir: str
) -> list[tuple[str, dict[str, Any]]]:
    """The sample calls for the sample tools the server offers, each with the argument its own
    schema requires."""
    schemas = listing.schemas()
    calls: list[tuple[str, dict[str, Any]]] = []
    for name in SAMPLE_TOOLS:
        if name not in schemas:
            continue
        schema = schemas[name]
        if name == "list_user_spaces":
            calls.append((name, {}))
        elif name == "list_space_providers":
            calls.append((name, {_first_required(schema, "space_id"): space}))
        elif name == "get_file_distribution":
            calls.append((name, {_first_required(schema, "file_id_or_path"): sample_file}))
        else:  # check_readiness
            calls.append((name, {"extent": [{"dataset": fixture_dir}]}))
    return calls


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------


def _digest(path: str) -> str:
    if not path:
        return ""
    try:
        return hashlib.sha256(Path(path).expanduser().read_bytes()).hexdigest()
    except OSError:
        return "unreadable"


def fingerprint(cfg: K2valConfig, conf: ModelConf) -> str:
    """What a scan is valid for: change any of it and the record no longer clears the leg."""
    basis = {
        "scan_version": SCAN_VERSION,
        "model": [conf.name, conf.backend, conf.api_id, conf.space, conf.binary],
        "tools": [list(cfg.tools_k1), list(cfg.tools_k2)],
        "offered_sets": [sorted(s) for s in offered_sets(cfg)],
        "server": server_identity(cfg),
        "providers": [cfg.federation.local.name, cfg.federation.owner.name],
        "briefs": {k: s.brief for k, s in SCENARIOS.items()},
        "system_prompts": sorted({s.system_prompt for s in SCENARIOS.values() if s.system_prompt}),
        "tokens_sha": _digest(cfg.scan.tokens_file),
        "patterns_sha": _digest(cfg.scan.patterns_file),
    }
    return hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()


def scans_dir(root: Path, config_name: str) -> Path:
    return root / "scans" / config_name


def write_scan_record(root: Path, run_dir: Path | None, record: dict) -> Path:
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime(record["created_at"]))
    # the fingerprint in the name: two servers' scans made in one second both stay
    path = scans_dir(root, record["config"]) / f"{stamp}-{record['fingerprint'][:12]}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(record, indent=2, sort_keys=True)
    path.write_text(text, encoding="utf-8")
    if run_dir is not None:
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / f"scan-{record['config']}.json").write_text(text, encoding="utf-8")
    return path


def latest_scan_is_clean(cfg: K2valConfig, conf: ModelConf, root: Path) -> tuple[bool, str]:
    """The latest scan made for this config with today's inputs and server must be clean. A
    scan of other inputs, or of another server, neither clears nor blocks the leg."""
    files = sorted(scans_dir(root, conf.name).glob("*.json"))
    if not files:
        return False, "no scan record for this config (run `make k2val-scan`)"
    records = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    current = fingerprint(cfg, conf)
    matching = [r for r in records if r.get("fingerprint") == current]
    if not matching:
        return False, (
            "no current scan for this config and server: every scan's inputs differ (stale; "
            "run `make k2val-scan` with the run's server, K2VAL_SERVER_CHECKOUT)"
        )
    record = max(matching, key=lambda r: float(r.get("created_at") or 0))
    if not record.get("clean"):
        return False, f"the latest scan is not clean ({record.get('total_matches')} matches)"
    return True, "clean"


def build_record(
    cfg: K2valConfig,
    conf: ModelConf,
    result: ScanResult,
    n_tokens: int,
    n_patterns: int,
    listing: Listing | None = None,
) -> dict:
    listing = listing or Listing()
    return {
        "config": conf.name,
        "created_at": time.time(),
        "scan_version": SCAN_VERSION,
        "fingerprint": fingerprint(cfg, conf),
        "server": server_identity(cfg),
        "offered_sets": len(offered_sets(cfg)),
        "sets_served": listing.served,
        "sets_not_served": listing.not_served,  # tool names only: a set the server refused
        "tool_definitions": len(listing.definitions),
        "tokens_in_list": n_tokens,
        "patterns_in_list": n_patterns,
        "categories": result.categories,
        "total_matches": result.total,
        # an empty token list proves nothing: such a scan is never clean
        "clean": result.total == 0 and n_tokens > 0,
    }


# ---------------------------------------------------------------------------
# Collecting what a CLI will see
# ---------------------------------------------------------------------------


def prompt_sources(cfg: K2valConfig, conf: ModelConf) -> str:
    sample_dir = f"/{conf.space}/logs-sample"
    local = cfg.federation.local.name
    parts = [SYSTEM_PROMPT_TEMPLATE.format(local=local)]
    # a scenario's own system prompt (PPAM's, design/21)
    parts += sorted({s.system_prompt for s in SCENARIOS.values() if s.system_prompt})
    parts += [
        s.render_brief(directory=sample_dir, local=local, space=conf.space)
        for s in SCENARIOS.values()
    ]
    return "\n".join(parts)


async def collect_sources(
    cfg: K2valConfig,
    conf: ModelConf,
    caller: ToolCaller,
    listing: Listing,
    *,
    fixture_dir: str,
    sample_file: str,
    ids: list[str],
) -> dict[str, str]:
    sources = {
        "prompts": prompt_sources(cfg, conf),
        "tool_definitions": json.dumps(listing.definitions, sort_keys=True),
        "instructions": "\n".join(listing.instructions),
        "ids": "\n".join([*ids, conf.space, fixture_dir, sample_file]),
    }
    calls = sample_calls(
        listing, space=conf.space, sample_file=sample_file, fixture_dir=fixture_dir
    )
    for name, arguments in calls:
        sources[f"answer:{name}"] = await caller.call(name, arguments)
    return sources


class FastMcpHttpCaller:
    """The scan's client: the same loopback HTTP server a CLI would be given, and its token
    (`McpHttpServer.auth_token`; None for a server that asks for none, as in the unit tests)."""

    def __init__(self, url: str, auth: str | None = None) -> None:
        self.url = url
        self.auth = auth

    def _client(self):
        from fastmcp import Client

        return Client(self.url, auth=self.auth) if self.auth else Client(self.url)

    async def listing(self) -> tuple[list[dict[str, Any]], str | None]:
        """The definitions the server lists and the instructions it gives at initialization."""
        async with self._client() as client:
            tools = await client.list_tools()
            init = client.initialize_result
        definitions = [
            {"name": t.name, "description": t.description, "inputSchema": t.inputSchema}
            for t in tools
        ]
        return definitions, getattr(init, "instructions", None)

    async def list_definitions(self) -> str:
        definitions, _ = await self.listing()
        return json.dumps(definitions, sort_keys=True)

    async def call(self, name: str, arguments: dict[str, Any]) -> str:
        async with self._client() as client:
            result = await client.call_tool(name, arguments, raise_on_error=False)
        return "".join(getattr(c, "text", "") for c in result.content)


class _NoCaller:
    async def call(self, name: str, arguments: dict[str, Any]) -> str:
        raise AssertionError(f"no sample tool is offered, yet {name} was called")


def scan_server(cfg: K2valConfig, tools: frozenset[str], scratch: Path) -> Any:
    """The server a trial of `tools` is served by: the server under test's (`CheckoutServer`,
    the preview flag as the runner sets it), else the CLI leg's own (`McpHttpServer`)."""
    from benchmark.k2val.mcp_http import McpHttpServer

    if cfg.server is None:
        return McpHttpServer(cfg.path or "", tools, scratch)
    from benchmark.k2val.server_under_test import CheckoutServer, needs_preview

    return CheckoutServer(cfg.path or "", tools, scratch, cfg.server, preview=needs_preview(tools))


async def serve_listing(cfg: K2valConfig, tools: frozenset[str]) -> tuple[list[dict], str | None]:
    from benchmark.k2val.mcp_http import new_scratch

    scratch = new_scratch("k2val-scan-")
    try:
        async with scan_server(cfg, tools, scratch) as server:
            return await FastMcpHttpCaller(server.url, server.auth_token).listing()
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


# ---------------------------------------------------------------------------
# The command
# ---------------------------------------------------------------------------


async def _scan_one(cfg: K2valConfig, conf: ModelConf, fed, tokens, patterns, root: Path) -> dict:
    from benchmark.k2val.clock import REAL_CLOCK
    from benchmark.k2val.fixtures import FixtureBuilder
    from benchmark.k2val.mcp_http import new_scratch

    listing = await collect_listing(offered_sets(cfg), lambda t: serve_listing(cfg, t))
    builder = FixtureBuilder(fed, conf.space, REAL_CLOCK)
    fixture = await builder.build(SCENARIOS["V4"].fixture, f"logs-scan-{int(time.time())}")
    scratch = new_scratch("k2val-scan-")
    try:
        owner_id = await fed.provider_id("owner")
        local_id = await fed.provider_id("local")
        sample = next(iter(fixture.files.values()))
        samples = frozenset(name for name in SAMPLE_TOOLS if name in listing.schemas())
        ids = [owner_id, local_id, cfg.federation.owner.name, cfg.federation.local.name]
        where = {"fixture_dir": fixture.dir_path, "sample_file": sample.path, "ids": ids}
        if not samples:  # the server offers no sample tool: no answer to sample
            sources = await collect_sources(cfg, conf, _NoCaller(), listing, **where)
        else:
            async with scan_server(cfg, samples, scratch) as server:
                caller = FastMcpHttpCaller(server.url, server.auth_token)
                sources = await collect_sources(cfg, conf, caller, listing, **where)
    finally:
        await builder.teardown(fixture)
        shutil.rmtree(scratch, ignore_errors=True)
    return build_record(
        cfg, conf, scan_texts(sources, tokens, patterns), len(tokens), len(patterns), listing
    )


def scan_main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="python -m benchmark.k2val.run scan",
        description="Pre-flight scan of what a CLI leg will see. Prints match counts only.",
    )
    p.add_argument("--config", default="benchmark/k2val/k2val.toml")
    p.add_argument("--models", default="", help="CLI configs to scan; empty = all of them")
    p.add_argument("--run-id", default="", help="also copy the record into this run directory")
    p.add_argument("--artefact-root", default="")
    p.add_argument(
        "--server-checkout",
        default="",
        help="scan what THIS checkout's server shows, as `run --server-checkout` serves it "
        "(design/21); default: [server], else the harness's own code",
    )
    p.add_argument("--server-python", default="", help="the Python of --server-checkout")
    p.add_argument("--server-allow-dirty", action="store_true")
    a = p.parse_args(argv)
    try:
        from benchmark.k2val.run import resolve_server

        cfg = load_config(a.config)
        cfg, _ = resolve_server(cfg, a)  # its checks, as for a run
        names = [n.strip() for n in a.models.split(",") if n.strip()] or [
            m.name for m in cfg.models.values() if m.is_cli
        ]
        confs = [cfg.models[n] for n in names]
        if not cfg.scan.tokens_file:
            raise ConfigError("[cli.scan] tokens_file is required: a scan without tokens is empty")
        tokens = read_lines(cfg.scan.tokens_file)
        patterns = compile_patterns(read_lines(cfg.scan.patterns_file))
        if not tokens:
            raise ConfigError("the tokens file is empty: such a scan proves nothing")
        import os

        from benchmark.k2val.app import configure_environment
        from benchmark.k2val.federation import FedApi

        os.environ["ONEDATA_MCP_DOTENV"] = "0"
        configure_environment(cfg)
        fed = FedApi.from_conf(cfg.federation, read_federation_secrets(cfg.federation))
    except (ConfigError, SecretFileError, KeyError, OSError) as e:
        say(f"[k2val scan] {e}", file=sys.stderr)
        return 2

    root = Path(a.artefact_root) if a.artefact_root else cfg.artefact_root
    run_dir = root / a.run_id if a.run_id else None
    exit_code = 0
    for conf in confs:
        record = asyncio.run(_scan_one(cfg, conf, fed, tokens, patterns, root))
        path = write_scan_record(root, run_dir, record)
        server = record["server"]
        say(
            f"[k2val scan] {conf.name}: {'CLEAN' if record['clean'] else 'NOT CLEAN'} -> {path}"
            f" (server: {server['kind']} {server['commit'][:12]}"
            f"{', dirty' if server['dirty'] else ''}; sets served {record['sets_served']} of "
            f"{record['offered_sets']}, {record['tool_definitions']} tool definitions)"
        )
        for tools in record["sets_not_served"]:
            say(f"    not served by this server (a trial of it cannot run either): {tools}")
        for category, counts in record["categories"].items():
            say(
                f"    {category}: token matches {counts['tokens']}, "
                f"pattern matches {counts['patterns']}"
            )
        exit_code = exit_code or (0 if record["clean"] else 1)
    return exit_code
