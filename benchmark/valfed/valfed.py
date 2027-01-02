"""The project's own validation federation (design/10-tool-maturity.md, "Test environment").

    make valfed-up                bring it up (or check one that is up), cap it, mint the
                                  tokens, give the storages the layout's QoS labels
    make valfed-reset             empty every space; ids, users and tokens stay
    make valfed-down              remove it, its data and its tokens
    make valfed-status            containers, CPU and memory caps, peak memory, host load, each
                                  provider's QoS traverse slot counter and storage labels
    make valfed-restart           restart the providers gracefully, one at a time, and reset a
                                  QoS traverse slot counter left at its limit with nothing ongoing
    make valfed-attach            on another machine than the federation's: cap, check and write the
                                  panel's config from what was copied here (README.md, "A
                                  second federation, and one on another machine")
    make valfed-check             no-model check of the panel's federation layer, in omcp-smoke,
                                  and of the storage labels against the layout
    make k2val-ppam-fixture-check every PP fixture built, read and torn down, N times (no model)
    make valfed-readiness-live    the gated live readiness test, in omcp-live
    make valfed-qos-live          the gated live test of remove_qos_requirement, in omcp-live
    make valfed-transfer-live     the gated live test of schedule_file_replication, in omcp-live
    make valfed-owner-freed-live  the readiness tools on a copy freed at its origin, in omcp-live
    make valfed-files-live        the gated live test of the three file tools, in omcp-live

One Onezone and two Oneproviders of Onedata 25.0 in Docker Compose, published on 127.0.0.1 only,
as `layout.toml` beside this file declares them. The work is done by the Compose federation tool
of papers-experiments-core (`deploy/compose-federation`, see its README), fetched at a pinned
commit.

The providers have site-like names (`vistula-dc`, `nordic-marine-dc`); the harness works in two
ROLES, `local` (the agent's site, the MCP server's provider) and `owner` (where the panel's data
are written and kept). `roles()` reads which provider plays which role from the layout: the
owner of every space is `owner`, its one mirror is `local`. The tool takes a provider's Compose
service, its domain label and its name in Onezone from its layout key, so the name a model sees
is the key. Changing the names means rebuilding the federation: `README.md` beside this file.

This driver adds what the tool leaves to its user:

- a CPU cap per container (`ZONE_CPUS`, `PROVIDER_CPUS`) with `docker update`, re-applied while
  `up` and `reset` run and after them, since a re-created container loses it;
- a guard: nothing starts while the host's 5-minute load is above `LOAD_LIMIT`, or when free
  memory would not hold the layout's limits with room to spare, and a start is stopped and the
  stack taken down if the load passes the limit meanwhile; `up` and `reset` refuse a running
  federation whose services are not the layout's (one brought up from another layout);
- two access tokens of the layout's one user, made with the tool's admin token through Onezone's
  REST API: `tools` (the MCP server's, at the local provider and Onezone) and `writer` (the
  panel's fixtures, at the owner);
- the user's Onezone admin privilege `oz_spaces_list` (`ZONE_PRIVILEGES`), granted with the
  admin token if missing, so that PPAM's frozen snapshot server can list the user's spaces
  (design/21);
- the storages' QoS labels of `[site_labels]` (design/33), set through each provider's Onepanel
  with the admin token and verified through Oneprovider; the tool gets a copy of the layout
  without that table (`core_layout`), since it refuses keys it does not know;
- `benchmark/k2val/k2val.valfed.toml` (gitignored), the panel's config for this federation.

Environment:

- `VALFED_HOME` (required): an existing absolute directory with room. Everything goes below it:
  `core/` (the tool), `ca/` (the federation's CA, 0700, valid 30 days and kept across down/up),
  `fed/` (the federation's root; down removes it), `tokens/` (0600 token files) and
  `tls/ca-bundle.pem` (public roots plus the federation's CA). With a `valfed.toml` in it, it is
  the home of another federation than the layout's own: see `settings`.
- `VALFED_CORE_REPO` (optional): a local git clone of the core to `git archive` the pinned
  commit from; without it the commit's tarball is downloaded from GitHub.
- `VALFED_KEY_DIR` (optional): the directory of the panel's model key files, written into the
  generated config; without it the config keeps the example's `<key dir>` placeholder.
- `VALFED_LOOPBACK_KEY_DIR` (optional): the directory of the key file of the loopback endpoint
  that serves the small-model probes, the HPC four, PPAM's own models of phase C and LFM3
  (`<loopback key dir>` in the example); without it the placeholder stays, and those configs'
  trials cannot read their key (ADAPTER_ERROR).
- `VALFED_SCAN_TOKENS_FILE`, `VALFED_SCAN_PATTERNS_FILE` and `VALFED_SCAN_ALLOW_FILE` (optional):
  the CLI legs' pre-flight scan (`[cli.scan]`): its token list, its regex patterns, and the hashes
  of the tokens allowed while public. Without the token list the scan refuses to run, so the agy
  leg stays skipped. The jail (`[cli.jail]`) is always named.

No token value is printed; token files are named, never read out.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import secrets
import shutil
import signal
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
LAYOUT = HERE / "layout.toml"
CORE_LAYOUT = HERE / ".core" / "layout.toml"  # the tool's copy of the layout (gitignored)
PANEL_EXAMPLE = REPO / "benchmark/k2val/k2val.toml.example"
PANEL_CONFIG = REPO / "benchmark/k2val/k2val.valfed.toml"
SETTINGS = "valfed.toml"  # in VALFED_HOME: what another federation than the layout's own has

CORE_URL = "https://github.com/groundnuty/papers-experiments-core"
CORE_COMMIT = "c8c8a9f8e6aeb90829081c77dc6943ad81454862"
CORE_MARK = ".valfed-core-commit"
FEDERATION = "deploy/compose-federation/federation.py"

ROLES = ("local", "owner")  # the harness's own; the providers' names are the layout's keys
ZONE = "zone"  # the tool's Compose service of the Onezone
JANITOR = "janitor"  # the tool's short-lived service of `down`
ZONE_CPUS = 1.0
PROVIDER_CPUS = {"local": 1.5, "owner": 1.5}  # per role; 4 CPUs in all with the zone's
LOAD_LIMIT = 20.0  # the host's 5-minute load above which nothing starts and a start stops
MEMORY_HEADROOM = 2 << 30  # free memory beyond the layout's limits before a first start
WATCH_S = 5.0

USER = "omcp-tools"
LIVE_SPACE = "omcp-live"
SMOKE_SPACE = "omcp-smoke"
TOKENS = {"tools": "local", "writer": "owner"}  # token file stem -> the role it works at
# Onezone admin privileges of the layout's user (design/21, "Server under test"). PPAM's
# snapshot server lists the user's spaces through Onezone's admin listing (`GET /spaces`), which
# needs `oz_spaces_list`, as PPAM's own token had it; master's tools never read that listing.
# Every space of this zone is the user's, so the listing is the user's own spaces.
ZONE_PRIVILEGES = ("oz_spaces_list",)
SERVICES = (ZONE, *ROLES)  # the tables of `settings`
_PROJECT = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}")
_SETTING = {
    "port": lambda v: type(v) is int and 1024 <= v <= 65535,
    "memory_limit": lambda v: isinstance(v, str) and bool(re.fullmatch(r"[1-9][0-9]*[mg]", v)),
    "cpus": lambda v: type(v) in (int, float) and 0 < v <= 64,
}
LABELS_TABLE = "site_labels"  # the layout's table of storage QoS labels, this driver's own
IMPLICIT_QOS = ("providerId", "storageId")  # Onedata adds these to every storage's parameters
_LABEL_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_JSON_WORDS = ("true", "false", "null")  # Onepanel stores such a value as JSON, not the word
LABEL_WAIT_S = 120.0  # for both providers to evaluate a storage's new parameters
PANEL_READ_TRIES = 5
REBUILD = 'see benchmark/valfed/README.md, "Rebuilding the federation"'
# Validation-panel config (k2val.toml.example) -> its space in layout.toml.
PANEL = {
    "sonnet-medium": "omcp-sonnet",
    "haiku-low": "omcp-haiku-low",
    "glm": "omcp-glm",
    "qwen36": "omcp-qwen36",
    "qwencoder": "omcp-qwencoder",
    "deepseek": "omcp-deepseek",
    "gemma": "omcp-gemma",  # the seventh, added 2026-12-16 (design/10, "The standing panel")
    # the small-model probes, added 2026-12-17 (design/10, "The small-model probes")
    "qwen4": "omcp-qwen4",
    "nanbeige": "omcp-nanbeige",
    "inkling": "omcp-inkling",
    # the PPAM re-run's legs, added 2026-12-17 (design/21, "The run plan")
    "sonnet-low": "omcp-sonnet-low",
    "sonnet-default": "omcp-sonnet-default",
    "agy-gemini-low": "omcp-agy-gemini-low",
    # the LLM Lab trio, added 2026-12-17 (design/10, "The LLM Lab trio")
    "bielik": "omcp-bielik",
    "llama33": "omcp-llama33",
    "deepseek41": "omcp-deepseek41",
    # the HPC four, added 2026-12-18 (design/10, "The HPC four")
    "granite": "omcp-granite",
    "ministral": "omcp-ministral",
    "gemma-e4b": "omcp-gemma-e4b",
    "phi4mini": "omcp-phi4mini",
    # PPAM's own models, for phase C, added 2026-12-22 (design/23, "Phase C")
    "glm47": "omcp-glm47",
    "granite41": "omcp-granite41",
    "devstral2": "omcp-devstral2",
    # the newest models, added 2026-12-22 (design/23, "Round 3"); not omcp-sonnet56, which begins
    # with another space's name
    "sonnet56": "omcp-claude-sonnet56",
    "qwen38": "omcp-qwen38",
    # a small model on the HPC endpoint, added 2026-12-24 (design/23, "Phase C")
    "lfm3": "omcp-lfm3",
}
# A placeholder of the example's key paths -> the environment variable that fills it in.
KEY_DIRS = {"<key dir>": "VALFED_KEY_DIR", "<loopback key dir>": "VALFED_LOOPBACK_KEY_DIR"}
# The CLI legs (agy): the jail, always named, and the scan's lists ([cli.scan]) -> the variable
# that gives each. A list not given is left out, and the scan then refuses to run, so no CLI leg
# gets the clean scan it needs (design/08, "CLI legs").
JAIL_WRAPPER = "benchmark/k2val/jail/cli-jail.sh"
SCAN_FILES = {
    "tokens_file": "VALFED_SCAN_TOKENS_FILE",
    "patterns_file": "VALFED_SCAN_PATTERNS_FILE",
    "allow_file": "VALFED_SCAN_ALLOW_FILE",
}


class ValfedError(RuntimeError):
    """A refusal or a failure; the message names files and settings, never a secret."""


class LoadStop(ValfedError):
    """The host's load passed LOAD_LIMIT while the stack started; it was taken down."""


# --- places --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Home:
    root: Path

    @classmethod
    def from_environment(cls) -> Home:
        value = os.environ.get("VALFED_HOME", "")
        if not value or not os.path.isabs(value) or not os.path.isdir(value):
            raise ValfedError("set VALFED_HOME to an existing absolute directory (see valfed.py)")
        return cls(Path(os.path.normpath(value)))

    core = property(lambda self: self.root / "core")
    ca = property(lambda self: self.root / "ca")  # the core's EXPCORE_FED_CA_DIR
    fed = property(lambda self: self.root / "fed")  # the core's EXPCORE_FED_ROOT
    tokens = property(lambda self: self.root / "tokens")
    bundle = property(lambda self: self.root / "tls" / "ca-bundle.pem")
    ca_pem = property(lambda self: self.ca / "federation-ca.pem")
    facts_file = property(lambda self: self.fed / "facts.json")

    def token_file(self, name: str) -> Path:
        return self.tokens / f"{name}.token"


def settings() -> dict[str, Any]:
    """`$VALFED_HOME/valfed.toml`, which makes that home another federation than the layout's own:
    a second one on a machine, or one on another machine. {} without it, and everything is as
    the layout and this file have it. `project` is required and is another than the layout's;
    `[zone]`, `[local]` and `[owner]` take `port`, `memory_limit` and `cpus`. `docker_host` is for
    the machine where the panel runs, when the federation runs on another: how `docker` reaches
    it. Spaces, names and labels stay the layout's, so a model sees the same federation."""
    home = os.environ.get("VALFED_HOME", "")
    path = Path(home) / SETTINGS
    if not home or not path.is_file():
        return {}
    found = tomllib.loads(path.read_text(encoding="utf-8"))
    own = tomllib.loads(LAYOUT.read_text(encoding="utf-8"))["project"]
    project, host = found.get("project"), found.get("docker_host", "unix:///")
    problems = [f"`{k}` is not known" for k in set(found) - {"project", "docker_host", *SERVICES}]
    if not isinstance(project, str) or not _PROJECT.fullmatch(project) or project == own:
        problems.append(f"`project` must name another Compose project than {own}")
    if not isinstance(host, str) or not host.startswith(("unix:///", "ssh://")):
        problems.append("`docker_host` must begin with unix:/// or ssh://")
    for service in SERVICES:
        for key, value in found.get(service, {}).items():
            if key not in _SETTING or not _SETTING[key](value):
                problems.append(f"[{service}] {key} = {value!r}")
    if problems:
        raise ValfedError(f"{path}: {'; '.join(sorted(problems))}")
    return found


def layout() -> dict[str, Any]:
    """layout.toml, with the project, ports and memory limits of `settings` where it has any."""
    spec, other = tomllib.loads(LAYOUT.read_text(encoding="utf-8")), settings()
    if not other:
        return spec
    spec["project"] = other["project"]
    for service, table in (
        (ZONE, spec["zone"]),
        *((r, spec["providers"][p]) for r, p in roles(spec).items()),
    ):
        table.update({k: v for k, v in other.get(service, {}).items() if k != "cpus"})
    return spec


def written(default: Path) -> Path:
    """Where a file that this driver writes goes: in the checkout for the layout's own federation,
    in VALFED_HOME for another, so that one checkout serves several."""
    return Path(os.environ["VALFED_HOME"]) / default.name if settings() else default


def _shown(path: Path) -> Path:
    return path.relative_to(REPO) if path.is_relative_to(REPO) else path


def require_same_machine() -> None:
    """`up`, `reset` and `down` work on the directories that the containers mount."""
    if host := settings().get("docker_host"):
        raise ValfedError(f"refused: the federation runs at {host}; do this on its machine")


def roles(spec: dict[str, Any] | None = None) -> dict[str, str]:
    """Each role's provider, by its layout key (its Compose service and its name in Onezone):
    `owner` is the owner of every space and `local` its one mirror. A layout that does not give
    exactly that (two providers, every space owned by one and mirrored by the other) is
    refused: every scenario and live test is written for it."""
    spec = layout() if spec is None else spec
    spaces = spec.get("spaces", {}).values()
    owners = {space["owner"] for space in spaces}
    mirrors = {tuple(space.get("mirrors", ())) for space in spaces}
    if len(owners) != 1 or len(mirrors) != 1 or len(next(iter(mirrors))) != 1:
        raise ValfedError(
            "layout.toml: every space must have the same owner and the same one mirror "
            f"(owners {sorted(owners)}, mirrors {sorted(mirrors)})"
        )
    found = {"local": next(iter(mirrors))[0], "owner": next(iter(owners))}
    if found["local"] == found["owner"] or set(found.values()) != set(spec["providers"]):
        raise ValfedError(
            f"layout.toml: the providers {sorted(spec['providers'])} must be exactly the owner "
            f"{found['owner']!r} and the mirror {found['local']!r}"
        )
    return found


def service_cpus() -> dict[str, float]:
    """The CPU cap of each Compose service: the zone's, and each role's under its provider's
    key."""
    other = settings()
    caps = {role: other.get(role, {}).get("cpus", cap) for role, cap in PROVIDER_CPUS.items()}
    zone = other.get(ZONE, {}).get("cpus", ZONE_CPUS)
    return {ZONE: zone, **{key: caps[role] for role, key in roles().items()}}


def provider_facts(found: dict[str, Any], role: str) -> dict[str, Any]:
    """The facts of the provider that plays `role`. `facts.json` keys its providers by their
    layout keys, so one written by a federation of another layout lacks them: refused."""
    key, listed = roles()[role], found["providers"]
    if key not in listed:
        raise ValfedError(
            f"facts.json lists the providers {sorted(listed)}, not {key!r} (the {role} role): "
            f"the federation was brought up from another layout; {REBUILD}"
        )
    return listed[key]


# --- the storages' QoS labels, as the layout declares them (design/33) --------------------------


def declared_labels(spec: dict[str, Any] | None = None) -> dict[str, dict[str, str]]:
    """Each provider's labels in `[site_labels.providers]` ({} for one with none). Each key and
    value is a plain word, so that Onedata keeps it as written (Onepanel reads a value that is
    JSON, such as 1 or true, as that value) and a QoS expression can name it; never one of the
    two keys Onedata sets itself."""
    spec = layout() if spec is None else spec
    table = spec.get(LABELS_TABLE, {})
    providers = table.get("providers", {})
    if set(table) - {"enabled", "providers"} or not isinstance(table.get("enabled", False), bool):
        raise ValfedError(
            f"layout.toml: [{LABELS_TABLE}] takes `enabled` (true or false) and `providers` only"
        )
    if unknown := sorted(set(providers) - set(spec["providers"])):
        raise ValfedError(f"layout.toml: {LABELS_TABLE} labels no provider of the layout {unknown}")
    for provider, labels in providers.items():
        for key, value in labels.items():
            if key in IMPLICIT_QOS or not _LABEL_WORD.fullmatch(key):
                where = f"layout.toml: {LABELS_TABLE}.{provider}"
                raise ValfedError(f"{where}: not a label key {key!r}")
            word = isinstance(value, str) and _LABEL_WORD.fullmatch(value)
            if not word or value in _JSON_WORDS:
                raise ValfedError(
                    f"layout.toml: {LABELS_TABLE}.{provider}.{key}: {value!r} is not a plain word"
                )
    return {provider: dict(providers.get(provider, {})) for provider in spec["providers"]}


def wanted_labels(spec: dict[str, Any] | None = None) -> dict[str, dict[str, str]]:
    """What each provider's storage must carry: its declared labels, or none when the table's
    `enabled` is not true."""
    spec = layout() if spec is None else spec
    declared = declared_labels(spec)
    if spec.get(LABELS_TABLE, {}).get("enabled", False):
        return declared
    return {provider: {} for provider in declared}


def label_expressions(spec: dict[str, Any] | None = None) -> list[str]:
    """Every declared `key=value`, switched on or not: what a check, and the panel's records,
    ask the federation about."""
    declared = declared_labels(spec).values()
    return list(dict.fromkeys(f"{k}={v}" for labels in declared for k, v in labels.items()))


def format_labels(labels: dict[str, Any]) -> str:
    return ", ".join(f"{k}={v}" for k, v in sorted(labels.items())) or "none"


def memory_bytes(limit: str) -> int:
    number, unit = re.fullmatch(r"([1-9][0-9]*)([mg])", limit).groups()
    return int(number) << (30 if unit == "g" else 20)


def layout_memory(spec: dict[str, Any]) -> int:
    default = spec.get("memory_limit", "6g")
    services = [spec["zone"], *spec["providers"].values()]
    return sum(memory_bytes(s.get("memory_limit", default)) for s in services)


# --- the core ------------------------------------------------------------------------------


def _extract(stream: Any, dest: Path, strip: int) -> None:
    with tarfile.open(fileobj=stream, mode="r|*") as tar:
        for member in tar:
            parts = Path(member.name).parts[strip:]
            if not parts:
                continue
            member.name = str(Path(*parts))
            tar.extract(member, dest, filter="data")


def fetch_core(home: Home) -> None:
    """The core at CORE_COMMIT in `core/`, with its own environment. A `core/` without the mark is
    not this driver's and is refused, not replaced."""
    mark = home.core / CORE_MARK
    if mark.is_file() and mark.read_text().strip() == CORE_COMMIT:
        return
    if home.core.exists() and not mark.is_file():
        raise ValfedError(f"{home.core} exists without {CORE_MARK}: not made here; remove it")
    staging = Path(tempfile.mkdtemp(prefix="core.", dir=home.root))
    try:
        repo = os.environ.get("VALFED_CORE_REPO", "")
        if repo:
            print(f"core: git archive {CORE_COMMIT[:12]} from VALFED_CORE_REPO")
            cmd = ["git", "-C", repo, "archive", "--format=tar", CORE_COMMIT]
            with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
                _extract(proc.stdout, staging, strip=0)
            if proc.returncode:
                raise ValfedError(f"git archive {CORE_COMMIT} failed in VALFED_CORE_REPO")
        else:
            print(f"core: downloading {CORE_COMMIT[:12]} from {CORE_URL}")
            with urllib.request.urlopen(f"{CORE_URL}/archive/{CORE_COMMIT}.tar.gz") as answer:
                _extract(answer, staging, strip=1)
        if home.core.exists():
            shutil.rmtree(home.core)  # marked, at another commit: this driver's own
        staging.rename(home.core)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    sync = ["uv", "sync", "--frozen", "--quiet"]
    subprocess.run(sync, cwd=home.core, env=core_env(home), check=True)
    mark.write_text(CORE_COMMIT + "\n")


def core_env(home: Home) -> dict[str, str]:
    """This process's environment for the core: no inherited EXPCORE_* setting (another
    federation's root, CA or import must never leak in), no virtualenv of ours, and our three."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("EXPCORE_")}
    env.pop("VIRTUAL_ENV", None)
    env.update(
        EXPCORE_FED_ROOT_PARENT=str(home.root),
        EXPCORE_FED_ROOT=str(home.fed),
        EXPCORE_FED_CA_DIR=str(home.ca),
    )
    return env


def core_layout() -> Path:
    """layout.toml as the tool takes it: without `[site_labels]`, which it would refuse as a key
    it does not know. Written beside the layout under the same name, which facts.json records;
    replaced whole, and only when it changes."""
    spec = layout()
    spec.pop(LABELS_TABLE, None)
    header = f"# Written by valfed.py: ../{LAYOUT.name} without [{LABELS_TABLE}], for the tool."
    text = "\n".join([header, *_toml_tables(spec)]) + "\n"
    if tomllib.loads(text) != spec:
        raise ValfedError("layout.toml: cannot be copied for the federation tool without loss")
    copy = written(CORE_LAYOUT)
    if not copy.is_file() or copy.read_text(encoding="utf-8") != text:
        copy.parent.mkdir(exist_ok=True)
        draft = copy.with_name(f".{copy.name}.{os.getpid()}")
        draft.write_text(text, encoding="utf-8")
        os.replace(draft, copy)
    return copy


def core_cmd(home: Home, *args: str) -> list[str]:
    run = ["uv", "run", "--frozen", "--quiet", "python", FEDERATION]
    return [*run, "--layout", str(core_layout()), *args]


def federation(home: Home, *args: str) -> None:
    result = subprocess.run(core_cmd(home, *args), cwd=home.core, env=core_env(home))
    if result.returncode:
        raise ValfedError(f"federation.py {' '.join(args)} failed (exit {result.returncode})")


def federation_watched(home: Home, *args: str) -> None:
    """Run a command that starts services, capping containers as they appear, and stop it and
    take the stack down if the host's load passes LOAD_LIMIT meanwhile."""
    proc = subprocess.Popen(
        core_cmd(home, *args), cwd=home.core, env=core_env(home), start_new_session=True
    )
    try:
        while proc.poll() is None:
            apply_caps(quiet=True)
            if load5() > LOAD_LIMIT:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=120)
                take_down_for_load(home)
            time.sleep(WATCH_S)
    except BaseException:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
        raise
    if proc.returncode:
        raise ValfedError(f"federation.py {' '.join(args)} failed (exit {proc.returncode})")


def take_down_for_load(home: Home) -> None:
    print(f"valfed: 5-minute load {load5():.1f} > {LOAD_LIMIT}: taking the stack down")
    federation(home, "down")
    raise LoadStop("stopped: the host's load passed the limit; the stack is down")


def wait_healthy(home: Home, timeout_s: float = 900.0) -> bool:
    """Whether every service's container reports healthy within the bound: its image's own
    marker that the service's deployment finished. False at once if one is not running."""
    end, services = time.monotonic() + timeout_s, service_cpus()
    while time.monotonic() < end:
        states = [inspect(cid)["State"] for cid, service in containers() if service in services]
        if len(states) != len(services) or any(s["Status"] != "running" for s in states):
            return False
        if all(s.get("Health", {}).get("Status") == "healthy" for s in states):
            return True
        apply_caps(quiet=True)
        if load5() > LOAD_LIMIT:
            take_down_for_load(home)
        time.sleep(WATCH_S)
    return False


# --- the host and the containers -----------------------------------------------------------


def load5() -> float:
    """The 5-minute load of the machine that the federation runs on."""
    if settings().get("docker_host"):  # a container's /proc/loadavg is its machine's
        running = containers()
        if not running:
            raise ValfedError("no container to read the other machine's load from")
        return float(docker("exec", running[0][0], "cat", "/proc/loadavg").split()[1])
    return float(Path("/proc/loadavg").read_text().split()[1])


def mem_available() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) << 10
    raise ValfedError("MemAvailable is not in /proc/meminfo")


def docker_cmd(*args: str) -> list[str]:
    host = settings().get("docker_host")
    return ["docker", *(["--host", host] if host else []), *args]


def docker(*args: str) -> str:
    return subprocess.run(docker_cmd(*args), check=True, capture_output=True, text=True).stdout


def containers() -> list[tuple[str, str]]:
    """(id, Compose service) of this project's containers, by its label: never by name."""
    label = f"label=com.docker.compose.project={layout()['project']}"
    fields = '{{.ID}} {{.Label "com.docker.compose.service"}}'
    out = docker("ps", "-a", "--filter", label, "--format", fields)
    return [tuple(line.split(maxsplit=1)) for line in out.splitlines() if line.strip()]


def inspect(cid: str) -> dict[str, Any]:
    return json.loads(docker("inspect", cid))[0]


def apply_caps(*, quiet: bool = False) -> None:
    caps = service_cpus()
    for cid, service in containers():
        want = caps.get(service)
        if want is None:
            continue  # the tool's short-lived janitor (`up` and `reset` refuse any other)
        if inspect(cid)["HostConfig"]["NanoCpus"] != int(want * 1e9):
            docker("update", "--cpus", str(want), cid)
            if not quiet:
                print(f"capped {service} at {want} CPUs")


def guard(*, fresh: bool) -> None:
    load = load5()
    if load > LOAD_LIMIT:
        raise ValfedError(f"refused: the host's 5-minute load is {load:.1f} (limit {LOAD_LIMIT})")
    if fresh:
        need, have = layout_memory(layout()) + MEMORY_HEADROOM, mem_available()
        if have < need:
            raise ValfedError(f"refused: {have >> 20} MiB available, {need >> 20} MiB needed")


def require_layout_services(found: list[tuple[str, str]]) -> None:
    """Refuse a running federation with a service the layout does not declare: one brought up
    from another layout (before #42 the providers were `local` and `owner`). The tool's `up`
    would add the layout's providers beside it, on the same ports. `down` stays allowed."""
    stray = sorted({service for _, service in found} - set(service_cpus()) - {JANITOR})
    if stray:
        raise ValfedError(
            f"refused: the project runs services {stray} that layout.toml does not declare (a "
            f"federation brought up from another layout); take it down first: {REBUILD}"
        )


def caps_table() -> list[str]:
    rows = []
    for cid, service in containers():
        info = inspect(cid)
        host, state = info["HostConfig"], info["State"]
        rows.append(
            f"{service:16} {state['Status']:8} cpus={host['NanoCpus'] / 1e9:g} "
            f"mem_limit={host['Memory'] / 2**30:.2f}GiB oom_killed={state['OOMKilled']}"
        )
    return rows


def require_caps() -> None:
    caps = service_cpus()
    found = {service: inspect(cid) for cid, service in containers() if service in caps}
    if set(found) != set(caps):
        raise ValfedError(f"expected containers {sorted(caps)}, found {sorted(found)}")
    for service, info in found.items():
        if info["HostConfig"]["NanoCpus"] != int(caps[service] * 1e9):
            raise ValfedError(f"{service}: CPU cap not applied")
        if not info["HostConfig"]["Memory"]:
            raise ValfedError(f"{service}: no memory limit")


# --- Onezone, tokens and the panel's config ------------------------------------------------


def facts(home: Home) -> dict[str, Any]:
    if not home.facts_file.is_file():
        raise ValfedError("the federation is not up (no facts.json); run make valfed-up")
    return json.loads(home.facts_file.read_text(encoding="utf-8"))


def call(home: Home, url: str, token: str, method: str = "GET", body: Any = None) -> Any:
    """One REST call, verified against the federation's CA. Errors name the URL, not the token."""
    data = None if body is None else json.dumps(body).encode()
    headers = {"X-Auth-Token": token, "Content-Type": "application/json"}
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    context = ssl.create_default_context(cafile=str(home.ca_pem))
    with urllib.request.urlopen(request, context=context, timeout=60) as answer:
        raw = answer.read()
    return json.loads(raw) if raw else None


def _authenticates(home: Home, zone: str, token: str, uid: str) -> bool:
    try:
        return call(home, f"{zone}/api/v3/onezone/user", token)["userId"] == uid
    except urllib.error.HTTPError as error:
        if error.code in (400, 401, 403):
            return False
        raise


def _write_secret(path: Path, value: str) -> None:
    path.parent.mkdir(mode=0o700, exist_ok=True)
    descriptor, draft = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    with os.fdopen(descriptor, "w") as handle:  # mkstemp makes it 0600
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(draft, path)


def ensure_tokens(home: Home, found: dict[str, Any]) -> None:
    """Keep each token file whose token still signs in as the user; mint the others as named
    access tokens of the user, with the admin token. Then check each where it is used."""
    zone, uid = found["zone"]["url"], found["principals"][USER]["user_id"]
    admin_file = home.fed / found["credentials"]["admin_access_token_file"]
    admin = admin_file.read_text(encoding="utf-8").strip()
    for name in TOKENS:
        path = home.token_file(name)
        if path.is_file() and _authenticates(home, zone, path.read_text().strip(), uid):
            print(f"token {name}: kept ({path})")
            continue
        body = {"name": f"omcp-valfed-{name}-{secrets.token_hex(4)}", "type": {"accessToken": {}}}
        made = call(home, f"{zone}/api/v3/onezone/users/{uid}/tokens/named", admin, "POST", body)
        _write_secret(path, made["token"])
        print(f"token {name}: minted ({path})")
    for name, role in TOKENS.items():
        url, provider = provider_facts(found, role)["url"], f"{roles()[role]} ({role})"
        _check_at_provider(home, name, provider, f"{url}/api/v3/oneprovider/spaces")
        where = provider + (" and Onezone" if name == "tools" else "")
        print(f"token {name}: works at {where}; sees all {len(layout()['spaces'])} spaces")


def _check_at_provider(home: Home, name: str, provider: str, url: str, bound_s: float = 180):
    """The token lists every declared space at the provider. Right after up a provider answered a
    token minted a moment before with 401 for a while, so a refusal is tried again until the
    bound."""
    token, wanted = home.token_file(name).read_text().strip(), set(layout()["spaces"])
    end, missing = time.monotonic() + bound_s, "no answer"
    while time.monotonic() < end:
        try:
            listed = {s["name"] for s in call(home, url, token)}
            missing = sorted(wanted - listed)
            if not missing:
                return
        except urllib.error.HTTPError as error:
            if error.code not in (401, 403):
                raise
            missing = f"HTTP {error.code}"
        time.sleep(WATCH_S)
    raise ValfedError(f"token {name} at {provider} after {bound_s:.0f} s: {missing}")


def write_bundle(home: Home) -> None:
    """Public roots plus the federation's CA: an SSL_CERT_FILE that verifies this federation
    without breaking TLS to the model APIs."""
    import certifi

    home.bundle.parent.mkdir(exist_ok=True)
    text = Path(certifi.where()).read_text() + "\n" + home.ca_pem.read_text()
    home.bundle.write_text(text)


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    raise TypeError(f"no TOML form for {type(value).__name__}")


def _toml_tables(table: dict[str, Any], prefix: str = "") -> list[str]:
    lines = [f"{k} = {_toml_value(v)}" for k, v in table.items() if not isinstance(v, dict)]
    for key, sub in ((k, v) for k, v in table.items() if isinstance(v, dict)):
        name = f"{prefix}{key}"
        lines += ["", f"[{name}]", *_toml_tables(sub, f"{name}.")]
    return lines


def panel_config(
    found: dict[str, Any],
    names: dict[str, str],
    home: Home,
    key_dir: str = "",
    loopback_key_dir: str = "",
    *,
    scan_tokens_file: str = "",
    scan_patterns_file: str = "",
    scan_allow_file: str = "",
) -> str:
    """The validation panel's config for this federation, from the committed example: its [run],
    [spend] and the PANEL configs, each in its own space here. `names` are the providers' names
    as Onezone lists them, by role: the panel's `federation.local` and `federation.owner`, whose
    names the briefs give. A key path's placeholder (KEY_DIRS) is filled in when its directory
    is given, and kept otherwise. The CLI legs get the jail (`[cli.jail]`) always and the scan's
    lists (`[cli.scan]`) when given. Paths only, no secret."""
    example = tomllib.loads(PANEL_EXAMPLE.read_text(encoding="utf-8"))

    def provider(role: str, token: str) -> dict[str, str]:
        url = provider_facts(found, role)["url"]
        return {"name": names[role], "host": url, "token_file": str(home.token_file(token))}

    models = {}
    dirs = {"<key dir>": key_dir, "<loopback key dir>": loopback_key_dir}
    for config, space in PANEL.items():
        model = dict(example["models"][config], space=space)
        for placeholder, directory in dirs.items():
            if directory and "key_file" in model:
                model["key_file"] = model["key_file"].replace(placeholder, directory)
        models[config] = model
    scan = {
        key: path
        for key, path in (
            ("tokens_file", scan_tokens_file),
            ("patterns_file", scan_patterns_file),
            ("allow_file", scan_allow_file),
        )
        if path
    }
    cli: dict[str, Any] = {"jail": {"wrapper": JAIL_WRAPPER}}
    if scan:
        cli["scan"] = scan
    doc = {
        "federation": {
            "allow_insecure_tls": False,
            "onezone": {"host": found["zone"]["url"], "token_file": str(home.token_file("tools"))},
            "local": provider("local", "tools"),
            "owner": provider("owner", "writer"),
        },
        "run": example["run"],
        "spend": example["spend"],
        "models": models,
        "cli": cli,
    }
    header = [
        "# Written by `make valfed-up` (benchmark/valfed/valfed.py): the validation panel against",
        "# this project's own Compose federation. Gitignored; paths only, never a secret.",
        "# TLS is verified: run the panel with the federation's CA in the bundle,",
        f"#   SSL_CERT_FILE={home.bundle} \\",
        f"#     make k2val K2VAL_CONFIG={_shown(written(PANEL_CONFIG))}",
    ]
    return "\n".join([*header, *_toml_tables(doc)]) + "\n"


def onezone_names(home: Home, found: dict[str, Any]) -> dict[str, str]:
    """Each role's provider name as Onezone lists it, checked against the layout: the tool
    names a provider after its layout key, and the briefs give the name the config holds."""
    admin = (home.fed / found["credentials"]["admin_access_token_file"]).read_text().strip()
    zone, keys = found["zone"]["url"], roles()
    names = {}
    for role in ROLES:
        pid = provider_facts(found, role)["id"]
        names[role] = call(home, f"{zone}/api/v3/onezone/providers/{pid}", admin)["name"]
        if names[role] != keys[role]:
            raise ValfedError(
                f"Onezone names the {role} provider {names[role]!r}, layout.toml {keys[role]!r}"
            )
    return names


def write_panel_config(home: Home, found: dict[str, Any]) -> None:
    names = onezone_names(home, found)
    text = panel_config(
        found,
        names,
        home,
        os.environ.get(KEY_DIRS["<key dir>"], ""),
        os.environ.get(KEY_DIRS["<loopback key dir>"], ""),
        scan_tokens_file=os.environ.get(SCAN_FILES["tokens_file"], ""),
        scan_patterns_file=os.environ.get(SCAN_FILES["patterns_file"], ""),
        scan_allow_file=os.environ.get(SCAN_FILES["allow_file"], ""),
    )
    from benchmark.k2val.config import parse_config  # its host guard and checks, before writing

    parse_config(tomllib.loads(text))
    config = written(PANEL_CONFIG)
    config.write_text(text)
    sites = ", ".join(f"{role} = {names[role]}" for role in ROLES)
    print(f"panel config: {_shown(config)} ({sites}; TLS bundle {home.bundle})")


# --- the commands --------------------------------------------------------------------------


def up(home: Home) -> None:
    require_same_machine()
    running = containers()
    require_layout_services(running)
    fresh = not running
    guard(fresh=fresh)
    fetch_core(home)
    federation(home, "ca")
    try:
        federation_watched(home, "up")
    except LoadStop:
        raise
    except ValfedError as error:
        # The tool's up can ask for a provider's storage before the image has finished deploying
        # it (seen under the CPU caps). Its up converges when run again, so after a failure it
        # runs once more when every service reports its deployment done; a second failure stands.
        if not wait_healthy(home):
            raise
        print(f"valfed: {error}; every service is healthy now, so up runs once more")
        federation_watched(home, "up")
    finish(home)


def reset(home: Home) -> None:
    require_same_machine()
    require_layout_services(containers())
    guard(fresh=False)
    federation_watched(home, "reset", "--clean")
    finish(home)


def ensure_zone_privileges(home: Home, found: dict[str, Any]) -> None:
    """Grant the layout's user `ZONE_PRIVILEGES` in Onezone, with the admin token, unless it
    holds them (idempotent), and read them back. Then compare, with the tools token, Onezone's
    admin listing of spaces with the user's own (effective) spaces: on this federation they are
    one set, which is why the grant changes nothing the panel judges (design/21). A difference
    is reported, not refused: the PPAM snapshot's space listing would then also show spaces the
    user is not a member of, which its D1 and D6 oracles do not count against an answer."""
    zone, uid = found["zone"]["url"], found["principals"][USER]["user_id"]
    admin = (home.fed / found["credentials"]["admin_access_token_file"]).read_text().strip()
    url = f"{zone}/api/v3/onezone/users/{uid}/privileges"

    def held() -> set[str]:
        return set((call(home, url, admin) or {}).get("privileges") or [])

    missing = [p for p in ZONE_PRIVILEGES if p not in held()]
    if missing:
        call(home, url, admin, "PATCH", {"grant": missing, "revoke": []})
        if lacking := [p for p in ZONE_PRIVILEGES if p not in held()]:
            raise ValfedError(f"Onezone did not grant {USER} {lacking}")
        print(f"zone privileges: granted {missing} to {USER}")
    else:
        print(f"zone privileges: {USER} holds {list(ZONE_PRIVILEGES)}")
    tools = home.token_file("tools").read_text().strip()
    listed = set((call(home, f"{zone}/api/v3/onezone/spaces", tools) or {}).get("spaces") or [])
    own_url = f"{zone}/api/v3/onezone/user/effective_spaces"
    own = set((call(home, own_url, tools) or {}).get("spaces") or [])
    if listed == own:
        print(f"zone privileges: the admin listing is the user's own {len(own)} spaces")
    else:
        print(
            f"zone privileges: WARNING the admin listing has {len(listed - own)} space(s) the "
            f"user is not a member of, and lacks {len(own - listed)} of the user's"
        )


# --- the storages' QoS labels on the federation (design/33) -------------------------------------


def panel(
    home: Home,
    found: dict[str, Any],
    provider: str,
    method: str,
    path: str,
    body: Any = None,
    *,
    tries: int = PANEL_READ_TRIES,
) -> Any:
    """One call of a provider's Onepanel (on its REST port), as the admin, who owns its cluster.
    A read answered with a server error, or not at all, is tried again (a panel answers 500 for
    a while after its provider starts); a write is made once."""
    role = next(r for r, key in roles().items() if key == provider)
    url = provider_facts(found, role)["url"] + "/api/v3/onepanel" + path
    admin_file = home.fed / found["credentials"]["admin_access_token_file"]
    admin = admin_file.read_text(encoding="utf-8").strip()
    attempts = tries if method == "GET" else 1
    for attempt in range(1, attempts + 1):
        try:
            return call(home, url, admin, method, body)
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == attempts:
                detail = error.read().decode(errors="replace")[:300] if error.fp else ""
                raise ValfedError(f"{method} {url}: HTTP {error.code} {detail}") from None
        except OSError as error:
            if attempt == attempts:
                raise ValfedError(f"{method} {url}: {error}") from None
        time.sleep(WATCH_S)
    raise AssertionError("unreachable: the last try returns or raises")


def _storage(
    home: Home, found: dict[str, Any], provider: str, storage_id: str, **options: Any
) -> dict[str, Any]:
    details = panel(home, found, provider, "GET", f"/provider/storages/{storage_id}", **options)
    if not (
        isinstance(details, dict)
        and isinstance(details.get("name"), str)
        and isinstance(details.get("type"), str)
        and isinstance(details.get("qosParameters", {}), dict)
    ):
        raise ValfedError(f"{provider}: the panel's details of storage {storage_id} are not whole")
    return details


def supporting_storages(
    home: Home, found: dict[str, Any], spaces: tuple[str, ...] = (), **options: Any
) -> list[tuple[str, str, dict[str, Any]]]:
    """(provider, storage id, the panel's details) of every storage that supports one of
    `spaces` (default: every space of the layout), as each provider's panel names it in its
    support of the space."""
    out = []
    for provider in layout()["providers"]:
        ids = set()
        for space in spaces or layout()["spaces"]:
            path = f"/provider/spaces/{found['spaces'][space]['id']}"
            support = panel(home, found, provider, "GET", path, **options)
            if not isinstance(support, dict) or not isinstance(support.get("storageId"), str):
                raise ValfedError(f"{provider}: its support of {space} names no storage")
            ids.add(support["storageId"])
        for storage_id in sorted(ids):
            details = _storage(home, found, provider, storage_id, **options)
            out.append((provider, storage_id, details))
    return out


def own_labels(details: dict[str, Any]) -> dict[str, Any]:
    """A storage's QoS parameters without the two Onedata sets itself."""
    params = details.get("qosParameters", {})
    return {k: v for k, v in params.items() if k not in IMPLICIT_QOS}


def label_problems(home: Home, found: dict[str, Any]) -> tuple[list[str], dict[str, int]]:
    """How each provider's evaluation of every declared `key=value` in the smoke space differs
    from the layout, through Oneprovider's REST API, and how many storages each matches."""
    wanted, keys = wanted_labels(), roles()
    ids = {key: provider_facts(found, role)["id"] for role, key in keys.items()}
    names = {pid: key for key, pid in ids.items()}
    space = found["spaces"][SMOKE_SPACE]["id"]
    problems: list[str] = []
    counts: dict[str, int] = {}
    for role in ROLES:
        url = provider_facts(found, role)["url"]
        evaluate = f"{url}/api/v3/oneprovider/spaces/{space}/evaluate_qos_expression"
        token_name = next(name for name, at in TOKENS.items() if at == role)
        token = home.token_file(token_name).read_text().strip()
        for expression in label_expressions():
            key, value = expression.split("=")
            want = sorted(ids[p] for p, labels in wanted.items() if labels.get(key) == value)
            answer = call(home, evaluate, token, "POST", {"expression": expression})
            matching = answer.get("matchingStorageBackends", answer.get("matchingStorages"))
            got = sorted(storage["providerId"] for storage in matching)
            counts[expression] = len(got)
            if got != want:
                seen, meant = ([names.get(p, p) for p in listed] for listed in (got, want))
                problems.append(f"{expression} at {keys[role]} matches {seen}, not {meant}")
    return problems, counts


def verify_labels(home: Home, found: dict[str, Any]) -> None:
    """Wait until both providers evaluate the layout's labels (the parameters reach a provider
    through Onezone), and say how many storages each matches."""
    deadline = time.monotonic() + LABEL_WAIT_S
    while True:
        try:
            problems, counts = label_problems(home, found)
        except urllib.error.URLError as error:  # a provider that does not answer yet
            problems, counts = [f"not evaluated ({error})"], {}
        if not problems:
            break
        if time.monotonic() >= deadline:
            raise ValfedError(f"storage labels after {LABEL_WAIT_S:.0f} s: " + "; ".join(problems))
        time.sleep(WATCH_S)
    said = ", ".join(f"{expression} matches {n}" for expression, n in counts.items())
    print(f"storage labels verified at both providers, in {SMOKE_SPACE}: {said or 'none declared'}")


def ensure_labels(home: Home, found: dict[str, Any]) -> None:
    """Give each storage that supports the spaces the layout's labels, or none when they are
    switched off (design/33). Onepanel's modification replaces the whole set of QoS parameters,
    so the two Onedata sets itself are sent along as they are. A storage that has the labels is
    left alone: a modification checks the storage and evaluates every `impossible` rule of its
    spaces again. Each is read back, and then verified through Oneprovider."""
    wanted = wanted_labels()
    role_of = {key: role for role, key in roles().items()}
    for provider, storage_id, details in supporting_storages(home, found):
        have, want = own_labels(details), wanted[provider]
        if have == want:
            print(f"labels {provider}: {format_labels(have)} (kept)")
            continue
        provider_id = provider_facts(found, role_of[provider])["id"]
        params = {**want, "providerId": provider_id, "storageId": storage_id}
        change = {"type": details["type"], "qosParameters": params}
        path = f"/provider/storages/{storage_id}"
        panel(home, found, provider, "PATCH", path, {details["name"]: change})
        _wait_stored(home, found, provider, storage_id, params)
        print(f"labels {provider}: set to {format_labels(want)} (was {format_labels(have)})")
    verify_labels(home, found)


def _wait_stored(
    home: Home, found: dict[str, Any], provider: str, storage_id: str, params: dict[str, str]
) -> None:
    """Read the storage back until its QoS parameters are `params`: the change is stored at
    Onezone, and the panel reads it through the provider's cache."""
    deadline = time.monotonic() + LABEL_WAIT_S
    while (read := _storage(home, found, provider, storage_id).get("qosParameters")) != params:
        if time.monotonic() >= deadline:
            raise ValfedError(f"labels {provider}: after the change the storage reads {read}")
        time.sleep(WATCH_S)


def require_labels(home: Home, found: dict[str, Any]) -> None:
    """Refuse a federation whose storages' labels, as configured or as evaluated, differ from
    the layout's. Changes nothing."""
    wanted = wanted_labels()
    problems = [
        f"{provider}'s storage has {format_labels(own_labels(details))}, layout.toml "
        f"{format_labels(wanted[provider])}"
        for provider, _, details in supporting_storages(home, found)
        if own_labels(details) != wanted[provider]
    ]
    problems = problems or label_problems(home, found)[0]
    if problems:
        raise ValfedError(f"storage labels: {'; '.join(problems)}; run make valfed-up")
    print("storage labels: as layout.toml")


def report_labels(home: Home) -> None:
    """Print each storage's labels, and the layout's where they differ; never raises. It asks
    for the smoke space's storages only (every space is supported on the provider's one), since
    a status is taken while runs go on."""
    try:
        wanted = wanted_labels()
        storages = supporting_storages(home, facts(home), (SMOKE_SPACE,), tries=1)
        for provider, _, details in storages:
            have = own_labels(details)
            differs = f" (layout.toml: {format_labels(wanted[provider])})"
            note = "" if have == wanted[provider] else differs
            print(f"labels {provider}: {format_labels(have)}{note}")
    except Exception as error:  # noqa: BLE001 - a report: it must not fail the command
        print(f"labels: not read ({error})")


def finish(home: Home) -> None:
    apply_caps()
    require_caps()
    found = facts(home)
    ensure_tokens(home, found)
    ensure_zone_privileges(home, found)
    write_bundle(home)
    write_panel_config(home, found)
    ensure_labels(home, found)
    status(home)


def down(home: Home) -> None:
    require_same_machine()
    if home.core.joinpath(CORE_MARK).is_file():
        federation(home, "down")
    for name in TOKENS:
        home.token_file(name).unlink(missing_ok=True)
    written(PANEL_CONFIG).unlink(missing_ok=True)
    print("tokens and panel config removed")


def status(home: Home) -> None:
    if home.core.joinpath(CORE_MARK).is_file():
        federation(home, "status")
        if containers():
            federation(home, "memory")
    print(*(caps_table() or ["no container of the project"]), sep="\n")
    if home.ca_pem.is_file():
        cmd = ["openssl", "x509", "-enddate", "-noout", "-in", str(home.ca_pem)]
        end = subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
        print(f"CA {home.ca_pem}: {end}")
    print(f"host 5-minute load: {load5():.2f} (limit {LOAD_LIMIT})")
    if containers():
        report_pools()  # design/27: a pinned counter keeps every new QoS requirement pending
        report_labels(home)  # design/33


# The gated live tests: name -> (test file, the variable that enables it, the one naming its
# space). Each runs in LIVE_SPACE.
LIVE_TESTS = {
    "readiness": (
        "test/live/test_readiness_live.py",
        "ONEDATA_MCP_LIVE_READINESS",
        "ONEDATA_MCP_LIVE_READINESS_SPACE",
    ),
    "qos": ("test/live/test_qos_live.py", "ONEDATA_MCP_LIVE_QOS", "ONEDATA_MCP_LIVE_QOS_SPACE"),
    "transfer": (
        "test/live/test_transfer_live.py",
        "ONEDATA_MCP_LIVE_TRANSFER",
        "ONEDATA_MCP_LIVE_TRANSFER_SPACE",
    ),
    # get_file_attributes, list_children and create_directory (design/13-15)
    "files": (
        "test/live/test_files_live.py",
        "ONEDATA_MCP_LIVE_FILES",
        "ONEDATA_MCP_LIVE_FILES_SPACE",
    ),
    # the readiness tools on a file whose copy at its origin was freed (M-254)
    "owner-freed": (
        "test/live/test_owner_freed_live.py",
        "ONEDATA_MCP_LIVE_OWNER_FREED",
        "ONEDATA_MCP_LIVE_OWNER_FREED_SPACE",
    ),
    # the levels of delete protection and the emptying of the trash (design/69)
    "protection": (
        "test/live/test_delete_protection_live.py",
        "ONEDATA_MCP_LIVE_PROTECTION",
        "ONEDATA_MCP_LIVE_PROTECTION_SPACE",
    ),
}


def live_test(home: Home, name: str, extra: dict[str, str] | None = None) -> None:
    """A gated live test against omcp-live, TLS verified, the MCP server's token from its file
    (passed in the environment, never on a command line). `extra`: more variables, also only
    in the environment."""
    test, enable, space = LIVE_TESTS[name]
    found = facts(home)
    tools = home.token_file("tools").read_text().strip()
    env = dict(
        os.environ,
        ONEDATA_MCP_DOTENV="0",
        ONEDATA_ALLOW_INSECURE_TLS="false",
        SSL_CERT_FILE=str(home.ca_pem),
        ONEDATA_ONEZONE_HOST=found["zone"]["url"],
        ONEDATA_ONEZONE_TOKEN=tools,
        ONEDATA_ONEPROVIDER_HOST=provider_facts(found, "local")["url"],
        ONEDATA_ONEPROVIDER_TOKEN=tools,
        **{enable: "1", space: LIVE_SPACE},
        **(extra or {}),
    )
    rc = subprocess.run([sys.executable, "-m", "pytest", test, "-v", "-s"], cwd=REPO, env=env)
    if rc.returncode:
        raise ValfedError(f"the live {name} test failed (exit {rc.returncode})")


def readiness_live(home: Home) -> None:
    """test/live/test_readiness_live.py against omcp-live."""
    live_test(home, "readiness")


def qos_live(home: Home) -> None:
    """test/live/test_qos_live.py (remove_qos_requirement) against omcp-live."""
    live_test(home, "qos")


def transfer_live(home: Home) -> None:
    """test/live/test_transfer_live.py (schedule_file_replication) against omcp-live. Its probe
    files are written through the owner with the writer token, so that a replication to the
    local provider has data to copy; the owner's URL and that token go in the environment
    only."""
    found = facts(home)
    live_test(
        home,
        "transfer",
        {
            "ONEDATA_MCP_LIVE_TRANSFER_SOURCE_HOST": provider_facts(found, "owner")["url"],
            "ONEDATA_MCP_LIVE_TRANSFER_SOURCE_TOKEN": home.token_file("writer").read_text().strip(),
        },
    )


def owner_freed_live(home: Home) -> None:
    """test/live/test_owner_freed_live.py against omcp-live. Its probe file is made through the
    owner with the writer token, whose copy the test then frees; the owner's URL and that token
    go in the environment only."""
    found = facts(home)
    live_test(
        home,
        "owner-freed",
        {
            "ONEDATA_MCP_LIVE_TRANSFER_SOURCE_HOST": provider_facts(found, "owner")["url"],
            "ONEDATA_MCP_LIVE_TRANSFER_SOURCE_TOKEN": home.token_file("writer").read_text().strip(),
        },
    )


def files_live(home: Home) -> None:
    """test/live/test_files_live.py (the three file tools of design/13-15) against omcp-live."""
    live_test(home, "files")


def protection_live(home: Home) -> None:
    """test/live/test_delete_protection_live.py (design/69) against omcp-live."""
    live_test(home, "protection")


def require_panel_names(federation: Any) -> None:
    """The panel config (`FederationConf`) names each role's provider as the layout does. The
    config is gitignored and per checkout: one written for a federation of another layout still
    connects (same hosts, same token files) but would give the old names in every brief."""
    keys, got = roles(), {"local": federation.local.name, "owner": federation.owner.name}
    if got != keys:
        raise ValfedError(
            f"{_shown(written(PANEL_CONFIG))} names the providers {got}, layout.toml {keys}: "
            "it was written for another federation; run make valfed-up in this checkout"
        )


async def _fixture_check(cfg: Any) -> None:
    from benchmark.k2val.clock import REAL_CLOCK
    from benchmark.k2val.config import read_federation_secrets
    from benchmark.k2val.federation import FedApi
    from benchmark.k2val.fixtures import FileSpec, FixtureBuilder, FixtureSpec
    from benchmark.k2val.scenarios import SCENARIOS
    from benchmark.k2val.trash import TRASH

    fed = FedApi.from_conf(cfg.federation, read_federation_secrets(cfg.federation))
    builder = FixtureBuilder(fed, SMOKE_SPACE, REAL_CLOCK)
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    # V4's fixture, then the kinds it lacks: a transfer (V1), a QoS rule (V3), a file being written,
    # a large file (SR1).
    cases = {
        "V4": SCENARIOS["V4"].fixture,
        "V1": SCENARIOS["V1"].fixture,
        "V3": SCENARIOS["V3"].fixture,
        "s2": FixtureSpec((FileSpec("20200104", "s2"),), writer_finish_s=30.0),
        "SR1": SCENARIOS["SR1"].fixture,  # the large file, written in parts (design/12)
        # the file-tool scenarios (design/13-15)
        "FA": SCENARIOS["FA"].fixture,  # modes set at the owner, seen at the local provider
        "LCp": SCENARIOS["LCp"].fixture,  # more than a page of entries, two empty directories
        "CDn": SCENARIOS["CDn"].fixture,  # a regular file where CD's directory would go
        # the stable tools' smoke scenarios (design/16)
        "ST3": SCENARIOS["ST3"].fixture,  # rules at the site, at the owner, and two replicas,
        # each read back and its expression evaluated in the space
        "ST5": SCENARIOS["ST5"].fixture,  # two rules on one file
        "ST6": SCENARIOS["ST6"].fixture,  # a file written in two parts, one at each provider
        # two transfers, whose details must name the file and the site, and which the local
        # provider must list among its first ended ones, newest first (two that ended in the
        # same second in either order: 25.0 lists those by id, design/27)
        "ST4": SCENARIOS["ST4"].fixture,
        # PPAM's ported scenarios (design/21), each unverified on 25.0 here until this check:
        # the user's spaces read at the zone (D1), JSON metadata set and read back (A6), two
        # rules met by data at both sites (P1), a rule that must read `impossible` (P2), the
        # space's transfers of a file read for the federation axis (P3), and two transfers of a
        # file, the second a replication to a site that already holds it, listed newest first
        # (P4); each snapshot's federation reads are taken once
        **{sid: SCENARIOS[sid].fixture for sid in ("PP-D1", "PP-A6", "PP-P1", "PP-P2")},
        **{sid: SCENARIOS[sid].fixture for sid in ("PP-P3", "PP-P4", "PP-P6")},
    }
    problems: list[str] = []
    try:
        for label, spec in cases.items():
            began = time.monotonic()
            fixture = await builder.build(spec, f"logs-valfed-{label.lower()}-{stamp}")
            kinds = ",".join(sorted({f.kind for f in spec.files}))
            took = time.monotonic() - began
            line = f"{label}: built {len(fixture.files)} files ({kinds}) in {took:.1f} s"
            if fixture.baseline_tree is not None:
                line += f", {len(fixture.baseline_tree)} entries seen at the local provider"
            if fixture.ppam_facts is not None:
                from benchmark.k2val.snapshot import take_snapshot

                snap = await take_snapshot(fed, fixture, REAL_CLOCK)
                problems += [f"{label} snapshot: {e}" for e in snap.errors()]
                line += f"; PPAM facts {sorted(fixture.ppam_facts)}; snapshot read"
            if fixture.writer is not None:
                fixture.writer.start()
                await fixture.writer.wait()
                if not fixture.writer.finished:
                    problems.append(f"{label}: writer {fixture.writer.error}")
                line += f"; writer finished={fixture.writer.finished}"
            left = await builder.teardown(fixture)
            problems += [f"{label} teardown: {p}" for p in left]
            print(f"{line}; torn down ({len(left)} problems)")
    finally:
        problems += [f"sweep: {p}" for p in await builder.sweep_space()]
    root = await fed.lookup("owner", f"/{SMOKE_SPACE}")
    names = [k.get("name") for k in await fed.children("owner", root)]
    remaining = [n for n in names if n != TRASH]  # the trash itself stays (design/69)
    print(f"{SMOKE_SPACE} after the check: {len(remaining)} entries")
    if problems or remaining:
        raise ValfedError(f"fixture check: problems {problems}, left {remaining}")
    print("fixture check: passed")


def check(home: Home) -> None:
    """No model: check the panel config's provider names and the storages' labels against the
    layout, then build and tear down the panel's fixtures in omcp-smoke through its own
    FixtureBuilder, TLS verified against the bundle."""
    from benchmark.k2val.config import load_config

    if not written(PANEL_CONFIG).is_file():
        raise ValfedError("no panel config; run make valfed-up")
    cfg = load_config(written(PANEL_CONFIG))
    require_panel_names(cfg.federation)
    print("panel config: " + ", ".join(f"{r} = {getattr(cfg.federation, r).name}" for r in ROLES))
    # design/27: with a counter pinned, every fixture that waits for a QoS rule times out
    pinned = [state.provider for state in report_pools() if state.pinned]
    if pinned:
        raise ValfedError(
            f"the QoS traverse slot counter of {pinned} is at its limit with nothing ongoing: "
            "new QoS requirements stay pending; run make valfed-restart between runs"
        )
    require_labels(home, facts(home))
    os.environ["SSL_CERT_FILE"] = str(home.bundle)
    asyncio.run(_fixture_check(cfg))


# `make k2val-ppam-fixture-check` (design/21, "The fixture check"): every PP fixture built, its
# snapshot read, torn down, and every entry of its directory absent at both providers after.
PPAM_CHECK_PREFIX = "logs-ppcheck"
GONE_TIMEOUT_S = 60.0


async def _absent_at_both(fed: Any, ids: list[str], timeout_s: float) -> dict[str, int]:
    """Poll until no id answers at either provider: {} then, else what still answers where."""
    deadline = time.monotonic() + timeout_s
    while True:
        left: dict[str, int] = {}
        for role in ROLES:
            found = [i for i in ids if await fed.attrs(role, i, ["name"]) is not None]
            if found:
                left[role] = len(found)
        if not left or time.monotonic() >= deadline:
            return left
        await asyncio.sleep(2.0)


async def _ppam_fixture_check(cfg: Any, space: str, repeats: int, sids: list[str]) -> dict:
    from benchmark.k2val.clock import REAL_CLOCK
    from benchmark.k2val.config import read_federation_secrets
    from benchmark.k2val.federation import FedApi
    from benchmark.k2val.fixtures import FixtureBuilder
    from benchmark.k2val.ppam_fixtures import tree_ids
    from benchmark.k2val.scenarios import SCENARIOS
    from benchmark.k2val.snapshot import take_snapshot

    fed = FedApi.from_conf(cfg.federation, read_federation_secrets(cfg.federation))
    builder = FixtureBuilder(fed, space, REAL_CLOCK)
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    mine = f"{PPAM_CHECK_PREFIX}-{stamp}"
    rows: list[dict] = []
    try:
        for n in range(repeats):
            for sid in sids:
                row: dict[str, Any] = {"scenario": sid, "round": n, "problems": []}
                rows.append(row)
                began = time.monotonic()
                try:
                    fixture = await builder.build(SCENARIOS[sid].fixture, f"{mine}-{sid}-{n}")
                except Exception as e:  # noqa: BLE001 - reported; the directory is removed below
                    row["problems"].append(f"build {type(e).__name__}: {e}")
                    print(f"{sid} #{n}: BUILD FAILED {type(e).__name__}: {str(e)[:300]}")
                    continue
                row["build_s"] = round(time.monotonic() - began, 1)
                snap = await take_snapshot(fed, fixture, REAL_CLOCK)
                row["problems"] += [f"snapshot: {e}" for e in snap.errors()]
                ids, listing = await tree_ids(fed, fixture)
                ids = [fixture.dir_id, *ids]
                row["entries"] = len(ids) - 1
                row["problems"] += [f"tree: {p}" for p in listing]
                began = time.monotonic()
                row["problems"] += [f"teardown: {p}" for p in await builder.teardown(fixture)]
                row["teardown_s"] = round(time.monotonic() - began, 1)
                began = time.monotonic()
                left = await _absent_at_both(fed, ids, GONE_TIMEOUT_S)
                row["gone_s"] = round(time.monotonic() - began, 1)
                if left:
                    row["problems"].append(
                        f"after {GONE_TIMEOUT_S:.0f}s, of the {len(ids)} ids, {left} still "
                        "answer (orphaned in the space's trash?)"
                    )
                print(
                    f"{sid} #{n}: built in {row['build_s']} s ({row['entries']} entries), "
                    f"torn down in {row['teardown_s']} s, gone at both providers "
                    f"{row['gone_s']} s later; problems {row['problems']}",
                    flush=True,
                )
    finally:
        # only this check's own directories: a config's space holds a run's too
        root = await fed.lookup("owner", f"/{space}")
        for kid in await fed.children("owner", root) if root else []:
            if kid.get("type") == "DIR" and str(kid.get("name", "")).startswith(mine):
                problems = await builder.purge_dir(kid["fileId"])
                print(f"removed the check's leftover {kid.get('name')}: problems {problems}")
    return {"space": space, "repeats": repeats, "stamp": stamp, "trials": rows}


def ppam_fixture_check(home: Home) -> None:
    """No model: build every PP fixture (`PPAM_FIXTURE_SCENARIOS`, default all 18), read one
    snapshot of it, tear it down, and wait until every entry of its directory is absent at both
    providers; `PPAM_FIXTURE_REPEATS` rounds (default 3) in `PPAM_FIXTURE_SPACE` (default
    omcp-smoke: P4's transfers stay in a space's history). Refused while `$VALFED_HOME/HOLD`
    exists. The record goes to `$VALFED_HOME/evidence/k2val/ppam-fixture-check/`."""
    from statistics import median

    from benchmark.k2val.config import load_config
    from benchmark.k2val.ppam_scenarios import PP_IDS

    if (home.root / "HOLD").exists():
        raise ValfedError(f"{home.root / 'HOLD'} exists: the federation is held")
    if not written(PANEL_CONFIG).is_file():
        raise ValfedError("no panel config; run make valfed-up")
    space = os.environ.get("PPAM_FIXTURE_SPACE") or SMOKE_SPACE
    repeats = int(os.environ.get("PPAM_FIXTURE_REPEATS") or 3)
    wanted = [s for s in (os.environ.get("PPAM_FIXTURE_SCENARIOS") or "").split(",") if s]
    unknown = sorted(set(wanted) - set(PP_IDS))
    if unknown or repeats < 1:
        raise ValfedError(f"unknown PPAM_FIXTURE_SCENARIOS {unknown}, or REPEATS {repeats} < 1")
    cfg = load_config(written(PANEL_CONFIG))
    require_panel_names(cfg.federation)
    os.environ["SSL_CERT_FILE"] = str(home.bundle)
    sids = wanted or list(PP_IDS)
    print(f"PP fixture check: {len(sids)} fixtures x {repeats} in {space}", flush=True)
    record = asyncio.run(_ppam_fixture_check(cfg, space, repeats, sids))
    out = home.root / "evidence" / "k2val" / "ppam-fixture-check" / f"{record['stamp']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2), encoding="utf-8")
    head = f"{'fixture':8} {'built':>6} {'build s min/med/max':>20} {'teardown s':>11}"
    print(f"\n{head} {'gone s':>7}")
    for sid in sids:
        rows = [r for r in record["trials"] if r["scenario"] == sid]
        built = [r["build_s"] for r in rows if "build_s" in r]
        down = max((r["teardown_s"] for r in rows if "teardown_s" in r), default="-")
        gone = max((r["gone_s"] for r in rows if "gone_s" in r), default="-")
        span = f"{min(built)}/{median(built)}/{max(built)}" if built else "-"
        print(f"{sid:8} {f'{len(built)}/{len(rows)}':>6} {span:>20} {down:>11} {gone:>7}")
    failed = [r for r in record["trials"] if r["problems"]]
    print(f"record -> {out}")
    if failed:
        raise ValfedError(f"PP fixture check: {len(failed)} of {len(record['trials'])} failed")
    print(f"PP fixture check: passed, {len(record['trials'])} of {len(record['trials'])}")


# --- the QoS traverse pool's slot counter, and a graceful restart (design/27) ------------------
#
# On 2026-12-21 every new QoS requirement stayed `pending` with no transfer: on both providers the
# `qos_traverse` scheduler record held `ongoing_tasks` at its limit of 10 while the pool had
# nothing ongoing (Onedata finding 28). `reset_node_ongoing_tasks` cleared it. The probe reads
# the record and the pool's ongoing tasks through each provider's nodetool, as the operator ran
# them that day; `valfed-status` and `valfed-check` report it, and `valfed-restart` restarts the
# providers one at a time and resets a counter left at its limit with nothing ongoing.

POOL = "qos_traverse"
_NODETOOL = ". /usr/lib/op_worker/lib/env.sh; cd $RUNNER_BASE_DIR; $NODETOOL rpcterms "
# The two commands verified on 2026-12-21 (the probe, and the reset with the node's name), and
# the listing of the pool's ongoing tasks (verified on an empty list the same day).
SCHEDULER_PROBE = (
    _NODETOOL
    + 'datastore_model get "#{model => traverse_tasks_scheduler}. <<\\"qos_traverse\\">>."'
)
ONGOING_PROBE = _NODETOOL + 'traverse_task_list list "<<\\"qos_traverse\\">>. ongoing."'
EXEC_TIMEOUT_S = 90.0  # nodetool's own RPC timeout is 60 s
RESTART_STOP_S = 120  # the core's stop_grace_period: op_worker gets that long to stop
RESTART_HEALTHY_S = 900.0  # the core's healthcheck start_period
SETTLE_S = 10.0  # a counter found pinned is read again after this before it is reset
# the scheduler record (cluster-worker's #traverse_tasks_scheduler{pool, ongoing_tasks,
# ongoing_tasks_per_node, ongoing_tasks_limit, ongoing_tasks_per_node_limit, groups, nodes}),
# as nodetool prints it with ~p (line breaks allowed between the fields): the whole output must
# be `{ok,{document,<<"qos_traverse">>,{traverse_tasks_scheduler,...},...}}`, so a cut or an error
# that holds a record is not read (the external review)
_SCHEDULER = re.compile(
    r"\A\s*\{ok,\s*\{document,\s*<<\"qos_traverse\">>,\s*"
    r"\{traverse_tasks_scheduler,\s*<<\"qos_traverse\">>,\s*(-?\d+),\s*#\{([^}]*)\},\s*"
    r"(\d+),\s*(\d+),.*\}\s*\}\s*\Z",
    re.S,
)
_ENTRY = r"(?:'[^']+'|[a-z][A-Za-z0-9_@.]*)\s*=>\s*-?\d+"
_NODE_MAP = re.compile(rf"\s*(?:{_ENTRY}(?:\s*,\s*{_ENTRY})*)?\s*")
_NODE_COUNT = re.compile(r"('[^']+'|[a-z][A-Za-z0-9_@.]*)\s*=>\s*(-?\d+)")
# the ongoing listing, whole: `{ok,[<<"id">>,...],#{...}}`
_ONGOING = re.compile(r"\A\s*\{ok,\s*\[(.*?)\]\s*,\s*#\{(.*)\}\s*\}\s*\Z", re.S)
_TASK_IDS = re.compile(r'\s*<<"[^"]*">>(?:\s*,\s*<<"[^"]*">>)*\s*')
_NODE_NAME = re.compile(r"\Aop_worker@[A-Za-z0-9.-]+\Z")


@dataclass(frozen=True)
class PoolState:
    """One provider's `qos_traverse` slot counter and its ongoing tasks, as probed."""

    provider: str
    node: str
    ongoing_tasks: int | None = None  # the record's count of tasks holding a slot
    limit: int | None = None
    node_tasks: int | None = None  # this provider's node's count
    node_limit: int | None = None
    listed_ongoing: int | None = None  # tasks the pool lists as ongoing; None when unread
    problem: str = ""  # why it could not be read

    @property
    def at_limit(self) -> bool:
        """No new task can start: the scheduler's own test (`OT < TL andalso NodeOT < NodeTL`)
        fails."""
        if self.ongoing_tasks is None or self.limit is None:
            return False
        node_full = self.node_tasks is not None and self.node_limit is not None
        return self.ongoing_tasks >= self.limit or (
            node_full and self.node_tasks >= self.node_limit
        )

    @property
    def pinned(self) -> bool:
        """At its limit with nothing ongoing: the state of 2026-12-21 (finding 28)."""
        return not self.problem and self.at_limit and self.listed_ongoing == 0

    def line(self) -> str:
        head = f"qos_traverse {self.provider}:"
        if self.problem:
            return f"{head} not read ({self.problem})"
        count = f"{self.ongoing_tasks} of {self.limit} slots taken"
        if self.node_tasks is not None:
            count += f", {self.node_tasks} of {self.node_limit} on its node"
        if not self.at_limit:
            return f"{head} ok ({count})"
        if self.listed_ongoing is None:
            return f"{head} AT ITS LIMIT ({count}); its ongoing tasks could not be read"
        if self.listed_ongoing:
            return f"{head} at its limit ({count}), {self.listed_ongoing} tasks ongoing: busy"
        return (
            f"{head} PINNED ({count}, nothing ongoing): new QoS requirements stay pending; "
            "make valfed-restart resets it"
        )


def exec_in(cid: str, script: str) -> str:
    """A bash script in a container (`docker exec <cid> bash -c <script>`, an argv list, no
    host shell), its standard output; a ValfedError when it fails or takes longer than
    EXEC_TIMEOUT_S."""
    try:
        done = subprocess.run(
            docker_cmd("exec", cid, "bash", "-c", script),
            capture_output=True,
            text=True,
            timeout=EXEC_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as error:
        raise ValfedError(f"docker exec took longer than {EXEC_TIMEOUT_S:.0f} s") from error
    if done.returncode:
        tail = (done.stdout + done.stderr).strip().splitlines()[-1:] or ["no output"]
        raise ValfedError(f"docker exec exited {done.returncode}: {tail[0][:200]}")
    return done.stdout


def node_name(provider: str) -> str:
    """The op_worker node of a provider of this layout, as the operator named it on 2026-12-21:
    `op_worker@node1.<provider>.<domain>`."""
    return f"op_worker@node1.{provider}.{layout()['domain']}"


def parse_scheduler(text: str) -> tuple[int, dict[str, int], int, int]:
    """(ongoing_tasks, the per-node counts by node name, ongoing_tasks_limit,
    ongoing_tasks_per_node_limit) from the probe's output; a ValfedError for anything else,
    never a reading of "not pinned"."""
    found = _SCHEDULER.match(text)
    if found is None:
        raise ValfedError("the probe's output is not the whole scheduler record")
    if not _NODE_MAP.fullmatch(found[2]):
        raise ValfedError("the record's per-node counts could not be read")
    per_node = {name.strip("'"): int(count) for name, count in _NODE_COUNT.findall(found[2])}
    return int(found[1]), per_node, int(found[3]), int(found[4])


def parse_ongoing(text: str) -> int:
    """How many tasks the pool lists as ongoing: none only for the whole `{ok,[],#{}}` (the
    operator's sample of 2026-12-21; an empty page with anything in its map may have more), else
    the task ids, each a binary, of a whole `{ok,[...],#{...}}`; a ValfedError for anything
    else, so a cut or odd output is never "nothing ongoing" (the external review)."""
    found = _ONGOING.match(text)
    if found is None:
        raise ValfedError("the ongoing listing is not a whole {ok,[...],#{...}}")
    inner, rest = found[1].strip(), found[2].strip()
    if not inner:
        if rest:
            raise ValfedError("an empty page of ongoing tasks that may have more")
        return 0
    if not _TASK_IDS.fullmatch(inner):
        raise ValfedError("the ongoing listing holds something other than task ids")
    return inner.count("<<")


def probe_pool(cid: str, provider: str) -> PoolState:
    """One provider's counter and ongoing tasks. Never raises: what cannot be read is said."""
    node = node_name(provider)
    try:
        ongoing, per_node, limit, node_limit = parse_scheduler(exec_in(cid, SCHEDULER_PROBE))
    except (ValfedError, OSError) as error:
        return PoolState(provider, node, problem=f"scheduler: {error}")
    state = PoolState(
        provider,
        node,
        ongoing_tasks=ongoing,
        limit=limit,
        node_tasks=per_node.get(node),
        node_limit=node_limit,
    )
    if set(per_node) - {node}:  # this provider has one node: another one is not understood
        return PoolState(
            provider, node, problem=f"the record counts the nodes {sorted(per_node)}, not {node}"
        )
    try:
        listed = parse_ongoing(exec_in(cid, ONGOING_PROBE))
    except (ValfedError, OSError):
        return state  # listed_ongoing stays None: a counter at its limit is reported, not reset
    return PoolState(**{**state.__dict__, "listed_ongoing": listed})


def provider_containers() -> dict[str, str]:
    """Each provider's container id, by its layout key (from the project's labels)."""
    keys = set(roles().values())
    return {service: cid for cid, service in containers() if service in keys}


def pool_states() -> list[PoolState]:
    """Every provider's probe, in the layout's order; one not running is said so."""
    running = provider_containers()
    out = []
    for key in layout()["providers"]:
        cid = running.get(key)
        if cid is None:
            out.append(PoolState(key, node_name(key), problem="no container"))
        else:
            out.append(probe_pool(cid, key))
    return out


def reset_script(node: str) -> str:
    """The reset verified on 2026-12-21, for one node (its name checked first: it goes into the
    script)."""
    if not _NODE_NAME.match(node):
        raise ValfedError(f"not a node name this driver resets: {node!r}")
    return (
        _NODETOOL + 'traverse_tasks_scheduler reset_node_ongoing_tasks "<<\\"qos_traverse\\">>. '
        f"'{node}'.\""
    )


def reset_if_pinned(cid: str, state: PoolState) -> PoolState:
    """Reset the provider's node's counter when it is pinned (at its limit, nothing ongoing),
    read twice SETTLE_S apart; the state read after, or the state as found."""
    if not state.pinned:
        return state
    time.sleep(SETTLE_S)
    again = probe_pool(cid, state.provider)
    if not again.pinned:
        print(f"{again.line()} (read again after {SETTLE_S:.0f} s: not reset)")
        return again
    print(f"qos_traverse {state.provider}: resetting {state.node}'s slot counter")
    answer = exec_in(cid, reset_script(state.node)).strip()
    if answer != "ok":  # nodetool exits 0 on {error, ...} too
        first = answer.splitlines()[0][:200] if answer else "nothing"
        raise ValfedError(f"the reset of {state.node} did not answer ok: {first}")
    return probe_pool(cid, state.provider)


def _held(home: Home) -> bool:
    return (home.root / "HOLD").exists()


def wait_restarted(cid: str, started_before: str, timeout_s: float = RESTART_HEALTHY_S) -> bool:
    """Whether the container, started again (its StartedAt is no longer `started_before`),
    reports healthy within the bound. False at once when it stopped after starting again. It
    never stops or takes down anything (unlike `wait_healthy`, which takes the stack down when
    the host's load passes the limit)."""
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        state = inspect(cid)["State"]
        if state.get("StartedAt") != started_before:
            if state.get("Status") != "running":
                return False
            if state.get("Health", {}).get("Status") == "healthy":
                return True
        time.sleep(WATCH_S)
    return False


def restart(home: Home) -> None:
    """Restart the providers gracefully, one at a time (op_worker gets RESTART_STOP_S to stop),
    each waited for until it reports healthy before the next; then probe each one's
    `qos_traverse` counter and reset it if it is at its limit with nothing ongoing (finding 28).
    Refused while `$VALFED_HOME/HOLD` exists (guard.sh stops the stack then); never creates it.
    The Onezone is not restarted. A provider that does not come back is reported, and the next
    is not restarted."""
    if _held(home):
        raise ValfedError(f"{home.root / 'HOLD'} exists: the federation is held; nothing restarted")
    require_layout_services(containers())
    guard(fresh=False)
    running = provider_containers()
    keys = list(layout()["providers"])
    missing = [k for k in keys if k not in running]
    if missing:
        raise ValfedError(f"no container for the providers {missing}; nothing restarted")
    for key in keys:
        if _held(home):
            raise ValfedError(f"{home.root / 'HOLD'} appeared: {key} and after not restarted")
        cid = running[key]
        before = inspect(cid)["State"].get("StartedAt", "")
        print(f"restarting {key} (op_worker gets {RESTART_STOP_S} s to stop)", flush=True)
        try:
            docker("restart", "-t", str(RESTART_STOP_S), cid)
        except subprocess.CalledProcessError as error:
            try:
                docker("start", cid)  # never leave a provider stopped
            except subprocess.CalledProcessError:
                raise ValfedError(
                    f"docker restart of {key} failed, and docker start failed too: {key} may be "
                    "stopped; the providers after it were not restarted"
                ) from error
            raise ValfedError(f"docker restart of {key} failed; started it again") from error
        apply_caps(quiet=True)
        if not wait_restarted(cid, before):
            raise ValfedError(
                f"{key} did not report healthy within {RESTART_HEALTHY_S:.0f} s of its restart; "
                "the providers after it were not restarted"
            )
        apply_caps()
        print(f"{key}: healthy", flush=True)
    still = []
    for key in keys:
        state = reset_if_pinned(running[key], probe_pool(running[key], key))
        print(state.line())
        if state.pinned:
            still.append(key)
    print(f"host 5-minute load: {load5():.2f} (limit {LOAD_LIMIT})")
    if still:
        raise ValfedError(
            f"the QoS traverse slot counter of {still} is still pinned after its reset"
        )


def report_pools() -> list[PoolState]:
    """Print each provider's probe; never raises."""
    try:
        states = pool_states()
    except Exception as error:  # noqa: BLE001 - a report: the probe must not fail the command
        print(f"qos_traverse: not read ({error})")
        return []
    for state in states:
        print(state.line())
    return states


COMMANDS = {
    "up": up,
    "attach": finish,
    "reset": reset,
    "down": down,
    "status": status,
    "restart": restart,
    "check": check,
    "ppam-fixture-check": ppam_fixture_check,
    "readiness-live": readiness_live,
    "qos-live": qos_live,
    "transfer-live": transfer_live,
    "files-live": files_live,
    "protection-live": protection_live,
    "owner-freed-live": owner_freed_live,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=sorted(COMMANDS))
    args = parser.parse_args(argv)
    try:
        COMMANDS[args.command](Home.from_environment())
    except (ValfedError, subprocess.CalledProcessError, OSError) as error:
        print(f"valfed {args.command}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
