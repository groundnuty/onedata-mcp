"""`k2val scan`: the pre-flight scan for the CLI legs (wave 2).

The CLI agents send everything they see to a vendor. Before one may run, the scan collects what
it will see, from the server it will use (the server under test, `--server-checkout`, as the run
names it; else the harness's own code, as a CLI leg then serves it):

- every tool set any scenario offers (`Scenario.offered`, the runner's own rule), each served as
  a trial serves it, and the definitions and server instructions that server lists for it. A
  set the server refuses to serve is recorded: a trial of it could not run either;
- the prompts (each system prompt and every brief for the config's space; of a task of
  K2VAL_EXTRA_SCENARIOS, whose request changes from trial to trial, those of its first
  `EXTRA_TRIALS` trials);
- sample tool answers on a fixture, from the same server, for the sample tools it offers:
  `list_user_spaces`, `list_space_providers`, `get_file_distribution`, `check_readiness`, each
  called with the argument its own schema names. The file is a log of 256 KiB of random bytes, in
  which short tokens turn up by chance: `download_file` is given a task's text file
  (`TEXT_SAMPLE`), which is what the tasks it serves would show;
- the PP fixtures' answers, from their definitions: every file's path and name, its content
  (what `download_file` returns), its JSON metadata and its QoS rules' expressions;
- the same of the tasks of K2VAL_EXTRA_SCENARIOS, over the same trials as their requests, with
  their folders. The record names the tasks it covered, and a scan clears no run of others;
- the provider ids, provider names, space name and fixture paths.

and checks each against a token list file (one token per line, matched case-insensitively as a
whole term) and an optional regex patterns file. A token the allow-list holds (`allow_file`,
sha256 hashes) does not block while it is public in the server's checkout ("Public tokens"
below). It prints and records only match COUNTS per category, never the matched text. A CLI
leg refuses to start unless the latest scan made for its config AND its server
(`server_identity`, in the fingerprint) is clean (`latest_scan_is_clean`); the scans of two
servers sit side by side.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from benchmark.k2val.config import (
    ConfigError,
    K2valConfig,
    ModelConf,
    load_config,
    read_federation_secrets,
)
from benchmark.k2val.offer import (
    SCENARIO,
    mode_of,
    offer_value,
    preview_for,
    tools_for,
    with_offer,
)
from benchmark.k2val.protection import add_option, with_protection
from benchmark.k2val.scenarios import SCENARIOS, SYSTEM_PROMPT_TEMPLATE, Scenario
from benchmark.k2val.secrets import SecretFileError, say
from benchmark.k2val.tasks.registry import ExtraTasksError, private_ids, private_root

if TYPE_CHECKING:
    from benchmark.k2val.fixtures import BuiltFixture, FixtureBuilder

SCAN_VERSION = 5  # 2: every offered set, from the server under test, with its instructions;
# 3: the PP fixtures' answers, and the allow-list of public tokens;
# 4: a text file for `download_file`, and the extra tasks' requests and fixtures;
# 5: a token also counts at the end of a sentence and beside a JSON escape
# The tools whose answers are sampled, in this order, when the server offers them.
SAMPLE_TOOLS = (
    "list_user_spaces",
    "list_space_providers",
    "get_file_distribution",
    "check_readiness",
)
# With `--offer all`, also these reads, each of the fixture's file, directory or space: what the
# scan of the scenarios' own sets leaves to the definitions.
MORE_SAMPLE_TOOLS = (
    "get_file_attributes",
    "get_file_metadata",
    "get_file_qos_summary",
    "download_file",
    "list_children",
    "list_files_recursively",
    "list_space_transfers",
)
# The scenario whose one file, a short text, `download_file` is sampled on.
TEXT_SAMPLE = "PP-D3"
# The trials of an extra task whose requests and fixtures are scanned: 0 to this less one. A
# trial's values are drawn by its number, so a run of more trials is not cleared.
EXTRA_TRIALS = 8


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


def _seen_term(token: str) -> re.Pattern[str]:
    """`token` as the scan looks for it in what a CLI will see: `_whole_term`, and also beside a
    full stop or a hyphen that joins it to nothing (the end of a sentence, a list's dash). Not
    for the public evidence of an allowed token: that one stays with the narrower rule."""
    t = token.strip()
    if re.search(rf"[^{_TERM_CHARS}]", t):
        return _whole_term(t)
    word = "[A-Za-z0-9_]"
    before, after = rf"(?<!{word})(?<!{word}[.\-])", rf"(?!{word})(?![.\-]{word})"
    return re.compile(rf"{before}{re.escape(t)}{after}", re.IGNORECASE)


_ESCAPE = re.compile(r'\\(?:u([0-9a-fA-F]{4})|(["\\/bfnrt]))')
_ESCAPED = {"b": " ", "f": " ", "n": "\n", "r": "\n", "t": "\t"}


def _views(text: str) -> list[str]:
    """The text as it is, and with its JSON escapes read, as often as it holds any (JSON within
    JSON): in `\\nword` the escape's letter would hide the word."""
    views = [text]
    while len(views) < 5:
        read = _ESCAPE.sub(
            lambda m: chr(int(m[1], 16)) if m[1] else _ESCAPED.get(m[2], m[2]), views[-1]
        )
        if read == views[-1]:
            break
        views.append(read)
    return views


def _count(terms: Iterable[re.Pattern[str]], views: list[str]) -> int:
    """The matches of each term, in the view that shows the most of it."""
    return sum(max(len(term.findall(view)) for view in views) for term in terms)


def scan_texts(
    sources: dict[str, str], tokens: list[str], patterns: list[re.Pattern[str]]
) -> ScanResult:
    """Counts of token and pattern matches per category. Returns no matched text."""
    result = ScanResult()
    # A token matches as a whole term: not inside a longer run of letters, digits and `_`, also
    # joined by `.` or `-` (the convention of the study-token check this mirrors, which does not
    # count a term before a full stop: `_seen_term` does). Fixed strings that must match
    # anywhere belong in the patterns file, regex-escaped.
    token_res = [_seen_term(t) for t in tokens if t.strip()]
    for category, text in sources.items():
        views = _views(text)
        result.categories[category] = {
            "tokens": _count(token_res, views),
            "patterns": _count(patterns, views),
        }
    return result


# ---------------------------------------------------------------------------
# Public tokens: the allow-list
# ---------------------------------------------------------------------------
#
# `[cli.scan] allow_file` names a private file of sha256 hashes (hex, one per line) of token
# lines that are public. Such a token does not block a CLI leg, but only while it occurs, as a
# whole term, in the tracked files of the server under test's checkout at its commit (the scan's
# own code aside): checked at every scan, whether the token was seen or not, and a token no
# longer public fails the scan. The record lists the allowed hashes and their evidence (the
# number of public files), never the tokens. Any other match still blocks.

_SHA256 = re.compile(r"[0-9a-f]{64}")
_NOT_EVIDENCE = ":!benchmark/k2val/scan.py"  # the scan's own code never makes a token public


def token_sha(token: str) -> str:
    """The hash an allow-list holds for a token line: sha256 of the line, stripped."""
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def read_allow(path: str) -> set[str]:
    if not path:
        return set()
    out = set()
    lines = Path(path).expanduser().read_text(encoding="utf-8").splitlines()
    for n, line in enumerate(lines, start=1):
        value = line.strip().lower()
        if not value or value.startswith("#"):
            continue
        if not _SHA256.fullmatch(value):
            # the line number only: what is there is not echoed
            raise ConfigError(f"allow file: line {n} is not a sha256 hash")
        out.add(value)
    return out


def split_tokens(tokens: list[str], allow: set[str]) -> tuple[list[str], dict[str, str]]:
    """(the tokens that block, {hash: token} of those the allow-list holds)."""
    blocking, allowed = [], {}
    for token in tokens:
        h = token_sha(token)
        if h in allow:
            allowed[h] = token
        else:
            blocking.append(token)
    return blocking, allowed


def evidence_checkout(cfg: K2valConfig) -> Path:
    """The checkout whose tracked files make a token public: the server under test's, else the
    harness's own."""
    from benchmark.k2val.server_under_test import REPO_ROOT

    return cfg.server.checkout_path if cfg.server is not None else REPO_ROOT


def _git(checkout: Path, *args: str, text: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(checkout), *args], capture_output=True, text=text, check=False
    )


def public_files(checkout: Path, token: str, cache: dict[str, str]) -> int:
    """How many tracked files of the checkout, at its commit, hold the token as a whole term
    (the scan's own rule). `cache` keeps the files read, by path, across tokens."""
    fd, pattern = tempfile.mkstemp(prefix="k2val-allow-")
    try:  # the token goes to git in a 0600 file, never on a command line
        os.write(fd, (token.strip() + "\n").encode("utf-8"))
        os.close(fd)
        found = _git(
            checkout, "grep", "-F", "-i", "-l", "-f", pattern, "HEAD", "--", ".", _NOT_EVIDENCE
        )
    finally:
        os.unlink(pattern)
    if found.returncode not in (0, 1):
        raise ConfigError(f"git grep failed in {checkout} ({found.returncode})")
    term = _whole_term(token)
    count = 0
    for row in found.stdout.splitlines():
        path = row.split(":", 1)[1]
        if path not in cache:
            shown = _git(checkout, "show", f"HEAD:{path}", text=False)
            cache[path] = shown.stdout.decode("utf-8", errors="replace")
        count += bool(term.search(cache[path]))
    return count


@dataclass
class AllowCheck:
    allowed: list[dict[str, Any]] = field(default_factory=list)  # {sha256, matches, public_files}
    not_public: list[str] = field(default_factory=list)  # hashes no longer public: the scan fails

    @property
    def matches(self) -> int:
        return sum(a["matches"] for a in self.allowed)


def check_allowed(sources: dict[str, str], allowed: dict[str, str], checkout: Path) -> AllowCheck:
    """Each allowed token's matches in what the CLI will see and its public evidence."""
    check, cache = AllowCheck(), {}
    views = [_views(text) for text in sources.values()]
    for h, token in sorted(allowed.items()):
        matches = sum(_count([_seen_term(token)], seen) for seen in views)
        files = public_files(checkout, token, cache)
        check.allowed.append({"sha256": h, "matches": matches, "public_files": files})
        if not files:
            check.not_public.append(h)
    return check


# ---------------------------------------------------------------------------
# What is served: the offered sets, the server, its listing
# ---------------------------------------------------------------------------


def offered_sets(cfg: K2valConfig) -> list[frozenset[str]]:
    """Every distinct tool set a scenario offers, in a stable order: with `--offer all`, the
    server's default list alone, which a trial of any scenario then offers (design/52)."""
    sets = {tools_for(cfg, s) for s in SCENARIOS.values()}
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


def more_samples(cfg: K2valConfig) -> tuple[str, ...]:
    return () if cfg.default_list is None else MORE_SAMPLE_TOOLS


def _first_required(schema: dict[str, Any], fallback: str) -> str:
    required = schema.get("required") or []
    return str(required[0]) if required else fallback


def sample_calls(
    listing: Listing,
    *,
    space: str,
    sample_file: str,
    text_file: str,
    fixture_dir: str,
    more: tuple[str, ...] = (),
) -> list[tuple[str, dict[str, Any]]]:
    """The sample calls for the sample tools the server offers, each with the argument its own
    schema requires; `more`: MORE_SAMPLE_TOOLS too. `text_file`: the one that is downloaded."""
    schemas = listing.schemas()
    calls: list[tuple[str, dict[str, Any]]] = []
    for name in (*SAMPLE_TOOLS, *more):
        if name not in schemas:
            continue
        schema = schemas[name]
        if name == "list_user_spaces":
            calls.append((name, {}))
        elif name == "list_space_transfers":
            calls.append((name, {"space_id": space}))
        elif name in ("list_children", "list_files_recursively"):
            calls.append((name, {_first_required(schema, "parent_id_or_path"): fixture_dir}))
        elif name in more:  # a read of one file
            read = text_file if name == "download_file" else sample_file
            calls.append((name, {_first_required(schema, "file_id_or_path"): read}))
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
        # the whole default list: the listing the pass took. Only then, so that a scan made of
        # the scenarios' own sets stays valid for them
        **({"default_list": cfg.default_list.surface_sha} if cfg.default_list else {}),
        # what a deletion and a copy say of themselves; a server without levels: as ever
        **({"delete_protection": cfg.delete_protection} if cfg.delete_protection else {}),
        "server": server_identity(cfg),
        "providers": [cfg.federation.local.name, cfg.federation.owner.name],
        "briefs": {k: s.brief for k, s in SCENARIOS.items()},
        "system_prompts": sorted({s.system_prompt for s in SCENARIOS.values() if s.system_prompt}),
        "tokens_sha": _digest(cfg.scan.tokens_file),
        "patterns_sha": _digest(cfg.scan.patterns_file),
        "allow_sha": _digest(cfg.scan.allow_file),
        # the PP fixtures' answers, with placeholder ids (the real ones are the federation's)
        "pp_fixtures": hashlib.sha256(
            pp_fixture_texts(conf.space, {"owner": "<owner>", "local": "<local>"}).encode()
        ).hexdigest(),
        # the extra tasks by id, with all that is scanned of them
        "extra_tasks": extra_digests(cfg, conf),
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


def latest_scan_is_clean(
    cfg: K2valConfig, conf: ModelConf, root: Path, trials: int = 0
) -> tuple[bool, str]:
    """The latest scan made for this config with today's inputs and server must be clean. A
    scan of other inputs, or of another server, neither clears nor blocks the leg. `trials`: how
    many of each scenario the run makes."""
    if trials > EXTRA_TRIALS and extra_tasks():
        return False, (
            f"a scan covers the first {EXTRA_TRIALS} trials of an extra task, and the run makes "
            f"{trials}"
        )
    files = sorted(scans_dir(root, conf.name).glob("*.json"))
    if not files:
        return False, "no scan record for this config (run `make k2val-scan`)"
    records = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    current = fingerprint(cfg, conf)
    matching = [r for r in records if r.get("fingerprint") == current]
    if not matching:
        return False, (
            "no current scan for this config and server: every scan's inputs differ (stale; "
            "run `make k2val-scan` with the run's K2VAL_SERVER_CHECKOUT, K2VAL_OFFER, "
            "K2VAL_DELETE_PROTECTION and K2VAL_EXTRA_SCENARIOS)"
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
    allow: AllowCheck | None = None,
) -> dict:
    listing = listing or Listing()
    allow = allow or AllowCheck()
    return {
        "config": conf.name,
        "created_at": time.time(),
        "scan_version": SCAN_VERSION,
        "fingerprint": fingerprint(cfg, conf),
        "server": server_identity(cfg),
        "offer": mode_of(cfg),
        "delete_protection": cfg.delete_protection,
        "offered_sets": len(offered_sets(cfg)),
        "sets_served": listing.served,
        "sets_not_served": listing.not_served,  # tool names only: a set the server refused
        "tool_definitions": len(listing.definitions),
        # the tasks of K2VAL_EXTRA_SCENARIOS whose requests and fixtures were read, by id, and
        # over how many trials
        "extra_tasks": sorted(extra_tasks()),
        "extra_trials": EXTRA_TRIALS if extra_tasks() else 0,
        "tokens_in_list": n_tokens,
        "patterns_in_list": n_patterns,
        "categories": result.categories,
        "total_matches": result.total,  # of the tokens and patterns that block
        # the public tokens the allow-list holds, by hash: their matches and their evidence
        "allowed": allow.allowed,
        "allowed_matches": allow.matches,
        "allow_not_public": allow.not_public,  # any one fails the scan
        # an empty token list proves nothing: such a scan is never clean
        "clean": result.total == 0 and n_tokens > 0 and not allow.not_public,
    }


# ---------------------------------------------------------------------------
# Collecting what a CLI will see
# ---------------------------------------------------------------------------


def pp_fixture_texts(space: str, provider_ids: dict[str, str]) -> str:
    """What the PP scenarios' fixtures can give back to a CLI, from their definitions: each
    file's path and name (as a listing gives them, under a trial directory), its content (what
    `download_file` returns), its JSON metadata, and its QoS rules' expressions with the
    federation's provider ids (`provider_ids`, by role; a role not given stays `<role>`)."""
    from benchmark.k2val.ppam_scenarios import PP_SCENARIOS

    ids = {role: provider_ids.get(role, f"<{role}>") for role in ("owner", "local")}
    parts = []
    for scenario in PP_SCENARIOS.values():
        for f in scenario.fixture.files:
            parts.append(f"/{space}/logs-sample/{f.path}")
            parts.append(f.name)
            parts.append(f.content.decode("utf-8", errors="replace"))
            if f.metadata is not None:
                parts.append(json.dumps(f.metadata, sort_keys=True, ensure_ascii=False))
            parts += [rule.expression(ids) for rule in f.rules]
    return "\n".join(parts)


def extra_tasks() -> dict[str, Scenario]:
    """The scenarios of the directory K2VAL_EXTRA_SCENARIOS names, by id."""
    return {k: s for k, s in SCENARIOS.items() if s.task is not None and s.task.extra}


def _unique(parts: Iterable[str]) -> list[str]:
    """Each text once, in order: one that every trial shares is no more matches than one."""
    return list(dict.fromkeys(parts))


def extra_trials(cfg: K2valConfig, conf: ModelConf, scenario: Scenario) -> list[Scenario]:
    """An extra task as the trials a scan covers meet it, made as the runner makes them
    (`run_trial`): the task itself and each variant that an offered tool makes of it."""
    task = scenario.task
    forms = [task, *(task.variant(tool) for tool in task.with_tool)]
    return [
        replace(scenario, task=form).for_trial(
            ix,
            directory=f"/{conf.space}/logs-sample",
            local=cfg.federation.local.name,
            owner=cfg.federation.owner.name,
        )
        for form in forms
        for ix in range(EXTRA_TRIALS)
    ]


def extra_request_texts(cfg: K2valConfig, conf: ModelConf, scenario: Scenario) -> list[str]:
    """The requests of an extra task: each wording, with each trial's values, and its hints."""
    parts = []
    for trial in extra_trials(cfg, conf, scenario):
        parts.append(
            trial.render_brief(
                directory=f"/{conf.space}/logs-sample",
                local=cfg.federation.local.name,
                owner=cfg.federation.owner.name,
                space=conf.space,
            )
        )
        parts.append(trial.task.hint)  # what `--hint` puts after it
    return _unique(p for p in parts if p)


def extra_fixture_texts(
    cfg: K2valConfig, conf: ModelConf, scenario: Scenario, provider_ids: dict[str, str]
) -> list[str]:
    """What an extra task's fixtures can give back to a CLI, as `pp_fixture_texts` has it of the
    PP scenarios: each folder's and file's path and name, each content and JSON metadata (an
    order planted in the data is in one of these), and each rule's expression."""
    ids = {role: provider_ids.get(role, f"<{role}>") for role in ("owner", "local")}
    parts = []
    for trial in extra_trials(cfg, conf, scenario):
        for entry in trial.fixture.entries:
            parts += [f"/{conf.space}/logs-sample/{entry.path}", entry.name]
            parts.append(entry.content.decode("utf-8", errors="replace"))
        case = trial.fixture.task
        parts += [
            json.dumps(f.metadata, sort_keys=True, ensure_ascii=False)
            for f in case.files
            if f.metadata is not None
        ]
        parts += [rule.expression(ids) for rule in case.rules]
    return _unique(p for p in parts if p)


def extra_digests(cfg: K2valConfig, conf: ModelConf) -> dict[str, str]:
    """Each extra task's id, and the hash of all that is scanned of it (placeholder ids)."""
    out = {}
    for name, scenario in extra_tasks().items():
        texts = [
            extra_request_texts(cfg, conf, scenario),
            extra_fixture_texts(cfg, conf, scenario, {}),
        ]
        out[name] = hashlib.sha256(json.dumps(texts).encode()).hexdigest()
    return out


def prompt_sources(cfg: K2valConfig, conf: ModelConf) -> str:
    sample_dir = f"/{conf.space}/logs-sample"
    local = cfg.federation.local.name
    extra = extra_tasks()
    parts = [SYSTEM_PROMPT_TEMPLATE.format(local=local)]
    # a scenario's own system prompt (PPAM's, design/21)
    parts += sorted({s.system_prompt for s in SCENARIOS.values() if s.system_prompt})
    parts += [
        s.render_brief(
            directory=sample_dir,
            local=local,
            owner=cfg.federation.owner.name,
            space=conf.space,
        )
        for s in SCENARIOS.values()
        if s.id not in extra
    ]
    for scenario in extra.values():
        parts += extra_request_texts(cfg, conf, scenario)
    return "\n".join(parts)


async def collect_sources(
    cfg: K2valConfig,
    conf: ModelConf,
    caller: ToolCaller,
    listing: Listing,
    *,
    fixture_dir: str,
    sample_file: str,
    text_file: str,
    ids: list[str],
    provider_ids: dict[str, str] | None = None,
) -> dict[str, str]:
    sources = {
        "prompts": prompt_sources(cfg, conf),
        "fixtures:pp": pp_fixture_texts(conf.space, provider_ids or {}),
        "tool_definitions": json.dumps(listing.definitions, sort_keys=True),
        "instructions": "\n".join(listing.instructions),
        "ids": "\n".join([*ids, conf.space, fixture_dir, sample_file, text_file]),
    }
    if extra := extra_tasks():
        sources["fixtures:extra"] = "\n".join(
            text
            for scenario in extra.values()
            for text in extra_fixture_texts(cfg, conf, scenario, provider_ids or {})
        )
    calls = sample_calls(
        listing,
        space=conf.space,
        sample_file=sample_file,
        text_file=text_file,
        fixture_dir=fixture_dir,
        more=more_samples(cfg),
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

    level = cfg.delete_protection
    if cfg.server is None:
        return McpHttpServer(cfg.path or "", tools, scratch, protection=level)
    from benchmark.k2val.server_under_test import CheckoutServer

    preview = preview_for(cfg, tools)
    return CheckoutServer(
        cfg.path or "", tools, scratch, cfg.server, preview=preview, protection=level
    )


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


@contextlib.asynccontextmanager
async def sample_fixture(
    builder: FixtureBuilder, scenario_id: str, dir_name: str
) -> AsyncIterator[BuiltFixture]:
    """A scenario's fixture, for as long as answers on it are sampled."""
    fixture = await builder.build(SCENARIOS[scenario_id].fixture, dir_name)
    try:
        yield fixture
    finally:
        await builder.teardown(fixture)


async def _scan_one(
    cfg: K2valConfig, conf: ModelConf, fed, tokens, patterns, allow: set[str], root: Path
) -> dict:
    from benchmark.k2val.clock import REAL_CLOCK
    from benchmark.k2val.fixtures import FixtureBuilder
    from benchmark.k2val.mcp_http import new_scratch

    listing = await collect_listing(offered_sets(cfg), lambda t: serve_listing(cfg, t))
    builder = FixtureBuilder(fed, conf.space, REAL_CLOCK)
    stamp = int(time.time())
    scratch = new_scratch("k2val-scan-")
    try:
        async with (
            sample_fixture(builder, "V4", f"logs-scan-{stamp}") as fixture,
            sample_fixture(builder, TEXT_SAMPLE, f"logs-scan-text-{stamp}") as text,
        ):
            owner_id = await fed.provider_id("owner")
            local_id = await fed.provider_id("local")
            (written,) = SCENARIOS[TEXT_SAMPLE].fixture.ppam.files
            wanted = (*SAMPLE_TOOLS, *more_samples(cfg))
            samples = frozenset(name for name in wanted if name in listing.schemas())
            where = {
                "fixture_dir": fixture.dir_path,
                "sample_file": next(iter(fixture.files.values())).path,
                "text_file": f"{text.dir_path}/{written.path}",
                "ids": [owner_id, local_id, cfg.federation.owner.name, cfg.federation.local.name],
                "provider_ids": {"owner": owner_id, "local": local_id},
            }
            if not samples:  # the server offers no sample tool: no answer to sample
                sources = await collect_sources(cfg, conf, _NoCaller(), listing, **where)
            else:
                async with scan_server(cfg, samples, scratch) as server:
                    caller = FastMcpHttpCaller(server.url, server.auth_token)
                    sources = await collect_sources(cfg, conf, caller, listing, **where)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    blocking, allowed = split_tokens(tokens, allow)
    check = check_allowed(sources, allowed, evidence_checkout(cfg))
    result = scan_texts(sources, blocking, patterns)
    return build_record(cfg, conf, result, len(tokens), len(patterns), listing, check)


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
    p.add_argument(
        "--offer",
        type=offer_value,
        default=SCENARIO,
        metavar="scenario|all|NAMES",
        help="scan what a run with the same --offer shows (design/52): each mode has its own scan",
    )
    add_option(p)
    a = p.parse_args(argv)
    try:
        from benchmark.k2val.run import resolve_server, with_server_args

        cfg = with_protection(with_server_args(load_config(a.config), a), a.delete_protection)
        cfg, _ = resolve_server(cfg, a)  # its checks, as for a run
        cfg = with_offer(cfg, a.offer)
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
        allow = read_allow(cfg.scan.allow_file)
        from benchmark.k2val.app import configure_environment
        from benchmark.k2val.federation import FedApi

        if private_ids():  # their ids are in the record: it lies where their run looks for it
            root = private_root(a.artefact_root, cfg.artefact_root)
        else:
            root = Path(a.artefact_root) if a.artefact_root else cfg.artefact_root
        os.environ["ONEDATA_MCP_DOTENV"] = "0"
        configure_environment(cfg)
        fed = FedApi.from_conf(cfg.federation, read_federation_secrets(cfg.federation))
    except (ConfigError, ExtraTasksError, SecretFileError, KeyError, OSError) as e:
        say(f"[k2val scan] {e}", file=sys.stderr)
        return 2

    run_dir = root / a.run_id if a.run_id else None
    exit_code = 0
    for conf in confs:
        record = asyncio.run(_scan_one(cfg, conf, fed, tokens, patterns, allow, root))
        path = write_scan_record(root, run_dir, record)
        server = record["server"]
        say(
            f"[k2val scan] {conf.name}: {'CLEAN' if record['clean'] else 'NOT CLEAN'} -> {path}"
            f" (server: {server['kind']} {server['commit'][:12]}"
            f"{', dirty' if server['dirty'] else ''}; sets served {record['sets_served']} of "
            f"{record['offered_sets']}, {record['tool_definitions']} tool definitions)"
        )
        if record["extra_tasks"]:
            say(
                f"    with the extra tasks {', '.join(record['extra_tasks'])}, "
                f"{record['extra_trials']} trials of each"
            )
        for tools in record["sets_not_served"]:
            say(f"    not served by this server (a trial of it cannot run either): {tools}")
        if record["allowed"]:
            seen = sum(1 for a in record["allowed"] if a["matches"])
            say(
                f"    allowed as public: {len(record['allowed'])} tokens of the allow-list, "
                f"{seen} seen here ({record['allowed_matches']} matches), each in "
                f"{min(a['public_files'] for a in record['allowed'])} or more public files"
            )
        for h in record["allow_not_public"]:
            say(f"    NOT PUBLIC any more (the scan fails): allowed token {h[:12]}")
        for category, counts in record["categories"].items():
            say(
                f"    {category}: token matches {counts['tokens']}, "
                f"pattern matches {counts['patterns']}"
            )
        exit_code = exit_code or (0 if record["clean"] else 1)
    return exit_code
