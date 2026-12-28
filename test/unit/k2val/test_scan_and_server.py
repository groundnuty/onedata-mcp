"""`k2val scan` and the loopback MCP server of the CLI legs."""

from __future__ import annotations

import asyncio
import json
import re
import socket
from pathlib import Path

import httpx
import pytest
from fastmcp import Client, FastMCP
from starlette.middleware import Middleware

from benchmark.k2val import scan as scan_module
from benchmark.k2val.config import ConfigError, ServerConf
from benchmark.k2val.mcp_http import (
    McpHttpError,
    McpHttpServer,
    make_recording_middleware,
)
from benchmark.k2val.scan import (
    FastMcpHttpCaller,
    Listing,
    build_record,
    collect_listing,
    collect_sources,
    compile_patterns,
    fingerprint,
    offered_sets,
    read_lines,
    sample_calls,
    scan_texts,
    server_identity,
    write_scan_record,
)
from benchmark.k2val.scenarios import SCENARIOS
from onedata_mcp._dns_rebinding import DnsRebindingProtection
from test.unit.k2val.conftest import TOKEN_LOCAL

# --- the scan -----------------------------------------------------------------------------


def test_scan_counts_tokens_case_insensitively_and_patterns_per_category() -> None:
    sources = {
        "prompts": "nothing here",
        "answer:list_space_providers": "Provider ACME-Lab at host-7 and again acme-lab",
        "ids": "id-0042 id-0043",
    }
    result = scan_texts(sources, ["acme-lab"], compile_patterns([r"id-00\d\d"]))

    assert result.categories == {
        "prompts": {"tokens": 0, "patterns": 0},
        "answer:list_space_providers": {"tokens": 2, "patterns": 0},
        "ids": {"tokens": 0, "patterns": 2},
    }
    assert result.total == 4


def test_the_record_and_the_printed_counts_never_hold_the_matched_text(tmp_path, cfg) -> None:
    secret = "ACME-LAB-INTERNAL-NAME"
    conf = cfg.models["gpt-luna-low"]
    result = scan_texts({"answer:check_readiness": f"see {secret}"}, [secret.lower()], [])
    record = build_record(cfg, conf, result, 1, 0)

    path = write_scan_record(tmp_path, tmp_path / "run", record)

    for written in (path, tmp_path / "run" / "scan-gpt-luna-low.json"):
        text = written.read_text()
        assert secret not in text and secret.lower() not in text
        assert json.loads(text)["categories"]["answer:check_readiness"]["tokens"] == 1
    assert record["clean"] is False and record["total_matches"] == 1


def test_a_scan_with_an_empty_token_list_is_never_clean(cfg) -> None:
    conf = cfg.models["gpt-luna-low"]
    record = build_record(cfg, conf, scan_texts({"prompts": "x"}, [], []), 0, 0)
    assert record["total_matches"] == 0 and record["clean"] is False


def test_token_and_pattern_files(tmp_path: Path) -> None:
    f = tmp_path / "tokens.txt"
    f.write_text("alpha\n\n# a comment\n  beta  \n")
    assert read_lines(str(f)) == ["alpha", "beta"]
    assert read_lines("") == []
    with pytest.raises(ConfigError) as err:
        compile_patterns(["fine", "(unclosed-SECRET"])
    assert "line 2" in str(err.value) and "SECRET" not in str(err.value)


class FakeCaller:
    def __init__(self, leak: str | None = None) -> None:
        self.leak = leak
        self.calls: list[tuple[str, dict]] = []

    async def call(self, name: str, arguments: dict) -> str:
        self.calls.append((name, arguments))
        return json.dumps({"tool": name, "note": self.leak or "ok"})


def _definition(name: str, required: list[str], note: str = "") -> dict:
    props = {r: {"type": "string"} for r in required}
    schema = {"type": "object", "properties": props, "required": required}
    return {"name": name, "description": f"{name} {note}".strip(), "inputSchema": schema}


SAMPLE_LISTING = Listing(
    definitions=[
        _definition("list_user_spaces", []),
        _definition("list_space_providers", ["space_id"]),
        _definition("get_file_distribution", ["file_id_or_path"]),
        _definition("check_readiness", ["extent"]),
        _definition("set_file_metadata", ["file_path", "metadata"]),
    ],
    instructions=["The server's own instructions."],
)


@pytest.mark.asyncio
async def test_the_scan_collects_what_a_cli_will_see(cfg) -> None:
    conf = cfg.models["gpt-luna-low"]
    caller = FakeCaller(leak="vendor-sensitive-name")

    sources = await collect_sources(
        cfg,
        conf,
        caller,
        SAMPLE_LISTING,
        fixture_dir="/k2val-gpt/logs-scan-1",
        sample_file="/k2val-gpt/logs-scan-1/log_20200101.dat",
        text_file="/k2val-gpt/logs-scan-text-1/d3/manifest.txt",
        ids=["pOwner", "pLocal", "nordic-marine-dc", "vistula-dc"],
    )

    assert set(sources) - {"fixtures:extra"} == {  # (with tasks loaded: test_scan_extra_tasks)
        "prompts",
        "fixtures:pp",  # the PP fixtures' answers, from their definitions (test_scan_allow)
        "tool_definitions",
        "instructions",
        "ids",
        "answer:list_user_spaces",
        "answer:list_space_providers",
        "answer:get_file_distribution",
        "answer:check_readiness",
    }
    assert [c[0] for c in caller.calls] == [
        "list_user_spaces",
        "list_space_providers",
        "get_file_distribution",
        "check_readiness",
    ]
    assert caller.calls[1][1] == {"space_id": "k2val-gpt"}
    assert caller.calls[3][1] == {"extent": [{"dataset": "/k2val-gpt/logs-scan-1"}]}
    # every definition of the listing, not only the sampled tools', and the instructions
    assert "set_file_metadata" in sources["tool_definitions"]
    assert sources["instructions"] == "The server's own instructions."
    # the prompts include the system prompt and every brief, rendered for this config's space
    assert "vistula-dc" in sources["prompts"] and "/k2val-gpt/logs-sample" in sources["prompts"]
    assert "pOwner" in sources["ids"] and "k2val-gpt" in sources["ids"]
    result = scan_texts(sources, ["vendor-sensitive-name"], [])
    assert {c for c, n in result.categories.items() if n["tokens"]} == {
        "answer:list_user_spaces",
        "answer:list_space_providers",
        "answer:get_file_distribution",
        "answer:check_readiness",
    }


def test_the_sample_answers_follow_the_servers_own_schemas() -> None:
    """A sample tool is called only when the server offers it, with the argument its own
    schema names (an older server may name it otherwise)."""
    listing = Listing(
        definitions=[
            _definition("get_file_distribution", ["path"]),
            _definition("list_space_providers", ["space"]),
            _definition("list_files_recursively", ["path"]),
        ]
    )
    calls = sample_calls(
        listing, space="s", sample_file="/s/d/f", text_file="/s/t/f", fixture_dir="/s/d"
    )
    assert calls == [
        ("list_space_providers", {"space": "s"}),
        ("get_file_distribution", {"path": "/s/d/f"}),
    ]  # no list_user_spaces or check_readiness here: not offered, not called


# --- what the scan serves: every offered set, from the server under test ----------------


def test_the_scan_covers_every_tool_set_a_scenario_offers(cfg) -> None:
    sets = offered_sets(cfg)
    wanted = {s.offered(cfg.tools_k1, cfg.tools_k2) for s in SCENARIOS.values()}
    assert set(sets) == wanted and len(sets) == len(wanted)
    assert frozenset(cfg.tools_k2) in sets and frozenset(SCENARIOS["PP-D2"].tools) in sets
    # PPAM's sets bring tools the K2 set lacks: they are scanned too
    assert {"list_files_recursively", "list_user_spaces", "set_file_metadata"} <= set().union(*sets)


def test_the_runner_offers_exactly_what_the_scan_serves(cfg) -> None:
    from types import SimpleNamespace

    from benchmark.k2val.runner import _tools_for

    deps = SimpleNamespace(cfg=cfg)
    for scenario in SCENARIOS.values():
        assert _tools_for(deps, scenario) == scenario.offered(cfg.tools_k1, cfg.tools_k2)


@pytest.mark.asyncio
async def test_the_listing_is_every_set_as_the_server_serves_it_with_its_instructions() -> None:
    served: list[frozenset[str]] = []

    async def serve(tools: frozenset[str]) -> tuple[list[dict], str | None]:
        served.append(tools)
        if "get_file_id" in tools:  # a set this server cannot serve: a run could not either
            raise McpHttpError("MCP server exited early (status 3): does not expose it")
        return [_definition(t, []) for t in sorted(tools)], "Instructions of the server."

    sets = [frozenset({"a", "b"}), frozenset({"b", "c"}), frozenset({"a", "get_file_id"})]
    listing = await collect_listing(sets, serve)

    assert served == sets
    assert [d["name"] for d in listing.definitions] == ["a", "b", "c"]  # each definition once
    assert listing.instructions == ["Instructions of the server."]
    assert listing.not_served == [["a", "get_file_id"]]
    assert listing.served == 2


@pytest.mark.asyncio
async def test_a_listing_with_no_served_set_or_another_failure_stops_the_scan() -> None:
    async def refuses(tools: frozenset[str]) -> tuple[list[dict], str | None]:
        raise McpHttpError("MCP server exited early (status 2)")

    with pytest.raises(ConfigError, match="no offered tool set could be served"):
        await collect_listing([frozenset({"a"})], refuses)

    async def broken(tools: frozenset[str]) -> tuple[list[dict], str | None]:
        raise RuntimeError("the federation did not answer")

    with pytest.raises(RuntimeError):
        await collect_listing([frozenset({"a"})], broken)


def test_the_server_identity_names_the_server_the_run_will_use(cfg, tmp_path) -> None:
    import subprocess
    from dataclasses import replace

    repo = Path(__file__).resolve().parents[3]
    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    own = server_identity(cfg)  # no server under test: the harness's own code
    assert (own["kind"], own["commit"]) == ("harness", head)
    checkout = server_identity(replace(cfg, server=ServerConf(str(repo))))
    assert (checkout["kind"], checkout["commit"]) == ("checkout", head)
    assert set(own) == set(checkout) == {"kind", "commit", "dirty"}


def test_a_scan_is_valid_for_its_own_server_only(cfg, tmp_path, monkeypatch) -> None:
    """Two servers' scans sit side by side (master's and the snapshot's): a run's CLI leg is
    gated on the latest scan made for ITS server, whichever was made last."""
    from dataclasses import replace

    from benchmark.k2val.cli_agents import leg_enabled
    from benchmark.k2val.config import JailConf

    conf = cfg.models["gpt-luna-low"]
    jailed = replace(cfg, jail=JailConf(wrapper="/path/to/jail"))
    server = {"kind": "checkout", "commit": "a" * 40, "dirty": False}
    monkeypatch.setattr(scan_module, "server_identity", lambda _cfg: dict(server))

    def scan(matches: int) -> None:
        texts = {"prompts": " ".join(["x"] * matches)}
        record = build_record(jailed, conf, scan_texts(texts, ["x"], []), 1, 0)
        write_scan_record(tmp_path, None, record)

    fp_a = fingerprint(jailed, conf)
    scan(0)  # a clean scan for server a
    assert leg_enabled(jailed, conf, tmp_path) == (True, "enabled")

    server["commit"] = "b" * 40
    assert fingerprint(jailed, conf) != fp_a
    ok, why = leg_enabled(jailed, conf, tmp_path)
    assert not ok and "no current scan" in why  # a's scan does not clear b
    scan(0)  # then b's own
    assert leg_enabled(jailed, conf, tmp_path) == (True, "enabled")

    server["commit"] = "a" * 40  # a's scan still holds, though b's is newer
    assert leg_enabled(jailed, conf, tmp_path) == (True, "enabled")
    scan(3)  # until a later scan for a is not clean
    ok, why = leg_enabled(jailed, conf, tmp_path)
    assert not ok and "not clean (3 matches)" in why

    server["dirty"] = True  # a changed tree is another server
    ok, why = leg_enabled(jailed, conf, tmp_path)
    assert not ok and "no current scan" in why


def test_the_record_says_what_was_served(cfg) -> None:
    conf = cfg.models["gpt-luna-low"]
    listing = Listing(
        definitions=[_definition("a", [])], instructions=["i"], served=2, not_served=[["x"]]
    )
    record = build_record(cfg, conf, scan_texts({"prompts": "p"}, ["t"], []), 1, 0, listing)
    assert record["server"] == server_identity(cfg)
    assert record["offered_sets"] == len(offered_sets(cfg))
    assert (record["sets_served"], record["sets_not_served"]) == (2, [["x"]])
    assert record["tool_definitions"] == 1 and record["scan_version"] == 5


# --- the loopback server ------------------------------------------------------------------


def test_the_server_command_has_no_secret_and_its_env_has_no_onedata_variable(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", TOKEN_LOCAL)
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://zone.k2val.datahub.test")
    monkeypatch.setenv("UNRELATED", "kept")
    server = McpHttpServer("/cfg/k2val.toml", frozenset({"b", "a"}), tmp_path)
    server.port = 41999

    cmd = server.command()

    assert cmd[1:3] == ["-m", "benchmark.k2val.mcp_http"]
    assert cmd[cmd.index("--tools") + 1] == "a,b"
    assert cmd[cmd.index("--config") + 1] == "/cfg/k2val.toml"
    # the server binds its own port and reads the trial's token from a file in the scratch dir
    assert "--port" not in cmd
    assert cmd[cmd.index("--auth-token-file") + 1] == str(tmp_path / "mcp-auth-token")
    assert cmd[cmd.index("--info") + 1] == str(tmp_path / "server-info.json")
    assert TOKEN_LOCAL not in " ".join(cmd)
    env = McpHttpServer.child_env()
    assert not any(k.startswith("ONEDATA_") for k in env) and env["UNRELATED"] == "kept"
    assert server.url == "http://127.0.0.1:41999/mcp"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def dummy_app(record_path: Path) -> FastMCP:
    app = FastMCP("dummy")

    @app.tool
    def ping(x: int) -> dict:
        return {"ready": False, "x": x}

    app.add_middleware(make_recording_middleware(record_path))
    return app


@pytest.mark.asyncio
async def test_the_recording_middleware_keeps_every_call_with_its_times(tmp_path) -> None:
    record = tmp_path / "calls.jsonl"
    async with Client(dummy_app(record)) as client:
        await client.call_tool("ping", {"x": 7})
        await client.call_tool("ping", {"x": "not an int"}, raise_on_error=False)

    rows = [json.loads(line) for line in record.read_text().splitlines()]
    assert [r["tool"] for r in rows] == ["ping", "ping"]
    assert rows[0]["arguments"] == {"x": 7} and rows[0]["ok"] is True
    assert json.loads(rows[0]["result_text"]) == {"ready": False, "x": 7}
    assert rows[0]["started_at"] <= rows[0]["ended_at"]
    assert rows[1]["ok"] is False and rows[1]["error"]


@pytest.mark.asyncio
async def test_over_http_on_loopback_with_the_dns_rebinding_guard(tmp_path) -> None:
    """What a CLI leg relies on: a client reaches the server by its loopback URL, the calls are
    recorded, and a request with a foreign Host header is refused."""
    record = tmp_path / "calls.jsonl"
    app = dummy_app(record)
    port = _free_port()
    guard = [Middleware(DnsRebindingProtection, host="127.0.0.1", port=port)]
    task = asyncio.create_task(
        app.run_async(
            transport="http",
            host="127.0.0.1",
            port=port,
            middleware=guard,
            show_banner=False,
            host_origin_protection=False,  # as main starts it: this guard alone (M-161)
        )
    )
    try:
        for _ in range(100):
            try:
                _, writer = await asyncio.open_connection("127.0.0.1", port)
                writer.close()
                break
            except OSError:
                await asyncio.sleep(0.1)
        caller = FastMcpHttpCaller(f"http://127.0.0.1:{port}/mcp")

        answer = await caller.call("ping", {"x": 1})
        definitions = json.loads(await caller.list_definitions())

        assert json.loads(answer) == {"ready": False, "x": 1}
        assert [d["name"] for d in definitions] == ["ping"]
        async with httpx.AsyncClient() as http:
            evil = await http.post(
                f"http://127.0.0.1:{port}/mcp",
                headers={
                    "Host": "evil.example",
                    "Accept": "application/json, text/event-stream",
                    "Content-Type": "application/json",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            )
        assert evil.status_code == 403
        rows = [json.loads(line) for line in record.read_text().splitlines()]
        assert [r["tool"] for r in rows] == ["ping"]
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def test_the_server_binds_loopback_only() -> None:
    import benchmark.k2val.mcp_http as mod

    src = Path(mod.__file__).read_text()
    assert 'HOST = "127.0.0.1"' in src
    assert re.search(r'MCP_HOST"\] = HOST', src)


def test_tokens_match_whole_terms_only() -> None:
    from benchmark.k2val.scan import scan_texts

    sources = {"a": "the PPAM panel; vistula-dc; dcx; a.dc; DC here"}
    counts = scan_texts(sources, ["ppam", "dc"], []).categories["a"]
    # "ppam" matches once; "dc" only as the free-standing "DC", never inside
    # "vistula-dc", "dcx" or "a.dc"
    assert counts["tokens"] == 2


@pytest.mark.parametrize(
    ("text", "count"),
    [
        ("We work for Acme.", 1),
        ("Acme. Then more; (acme.) acme... ...acme", 4),
        ("- list:\n-acme\nacme- and", 2),
        ("acme.example, x.acme, acme-1, my-acme, acme_x, acme.1", 0),  # joined: another term
        (json.dumps({"d": 'one\nacme two\t"acme" \u2014acme'}), 3),
        (json.dumps({"text": json.dumps({"d": "one\nacme\ttwo"})}), 1),  # JSON within JSON
        ("a path C:\\acme", 1),
        (r"a path C:\new and \nacme", 1),
    ],
)
def test_a_token_counts_at_a_sentences_end_and_beside_an_escape(text, count) -> None:
    assert scan_texts({"a": text}, ["acme"], []).categories["a"]["tokens"] == count


def test_reading_the_escapes_never_loses_a_match() -> None:
    """`\\new` in a plain text is no line break: what the text shows as it is counts, too."""
    assert scan_texts({"a": r"C:\new"}, ["new"], []).total == 1
    assert scan_texts({"a": r"C:\new"}, [], [re.compile(r"\\new")]).total == 1
    line = json.dumps({"d": "x\ncountry=PL\ny"})
    assert scan_texts({"a": line}, ["country=PL"], [re.compile(r"^y", re.M)]).total == 2


def test_a_token_with_other_characters_matches_only_as_a_whole_line() -> None:
    from benchmark.k2val.scan import scan_texts

    sources = {"a": "examples: country=PL, geo=EU\ncountry=PL\n"}
    assert scan_texts(sources, ["country=PL"], []).categories["a"]["tokens"] == 1
