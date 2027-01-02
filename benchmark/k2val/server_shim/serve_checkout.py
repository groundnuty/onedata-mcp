"""Serve the MCP server of a GIVEN CHECKOUT on loopback HTTP for one validation-panel trial.

    <checkout>/.venv/bin/python -I serve_checkout.py --config <k2val.toml> --checkout <checkout> \\
        --tools a,b --record FILE --info FILE --auth-token-file FILE --refused-log FILE \\
        [--parent-pid N] [--base-dir DIR] [--preview] [--gates A,B] [--delete-protection LEVEL] \\
        [--memory-log FILE]

Run by the checkout's own Python, from a scratch directory, by `server_under_test.CheckoutServer`
(design/21, "The server under test"). It imports NOTHING from the panel (`benchmark`): the
checkout may be an old one (PPAM's frozen snapshot), whose `onedata_mcp` is the server under
test, and the panel's modules belong to the harness's checkout. Nothing else lives in this
script's directory, so no module here can shadow the standard library. (The harness loads a few
of its helpers by path: `mcp_http` serves the harness's own server through the same ones.)

What it does, in order:

1. Dies with its parent (Linux `PR_SET_PDEATHSIG`, then a check that `--parent-pid` is still its
   parent), so a harness killed outright leaves no server behind holding the tokens.
2. Reads the trial's bearer token from `--auth-token-file` (a 0600 regular file of this user's,
   deleted once read: the token is never on a command line or in an environment), then
   `[federation]` of the panel's config and the token files it names, and refuses any host that
   is not 127.0.0.1, localhost or *.datahub.test (`config.check_hosts`' rule). From then on every
   one of those token values is masked in what it writes: the call records, the errors and
   results it returns, and its own stdout and stderr (tracebacks included).
3. Finds `onedata_mcp` WITHOUT importing it (`importlib.util.find_spec`) and refuses unless it is
   exactly `<checkout>/onedata_mcp/__init__.py`: an installed copy, a wheel in the venv or another
   path is refused before any of its code runs. Refuses a checkout whose `onedata_mcp` would read
   a `.env` file (python-dotenv's `find_dotenv` walks up from the module's directory; the path as
   imported, the path as given and the resolved one are all checked) unless its `config.py`
   honours `ONEDATA_MCP_DOTENV=0`.
4. Keeps only an allow-listed environment (`allowed_env`: PATH, SSL_CERT_FILE, SSL_CERT_DIR,
   LANG, LC_*, TZ, TMPDIR): no proxy, OTEL_*, FASTMCP_*, MCP_* or PYTHON* variable of whoever
   started it reaches the server. Then sets every `ONEDATA_*` variable the server reads,
   `ONEDATA_MCP_TOOLS` to the offered set (master prunes its listing to it; the snapshot ignores
   it, so the tools outside the set are removed here), and `ONEDATA_MCP_EXPERIMENTAL=1` only with
   `--preview` (a tool master registers only under the preview flag, such as `get_file_id`). With
   `--gates`, `ONEDATA_MCP_SMALL_MODEL_GATES` turns those small-model gates on (design/49); a
   checkout from before the gates would ignore it, and is refused once imported.
   `--delete-protection` sets `ONEDATA_MCP_DELETE_PROTECTION` (design/69), and the imported server
   must say that it has this level; one that has levels is refused when none is given.
5. Makes `dotenv.load_dotenv` a no-op, imports the checkout's `onedata_mcp.main`, checks that it
   is the checkout's, and with `--preview` resets the server's instructions to its base text, so
   that the flag adds the tool and nothing else. A checkout that reads the flag but has no base
   text to reset to is refused; one that does not read it needs no reset (`preview_reset` False).
6. Lists the tools through an in-process client; a listing other than the offered set exits 3.
7. Binds 127.0.0.1 port 0 itself (no port is chosen for it, so none can be taken from under it)
   and serves the checkout's own `main()` on that socket (its DNS-rebinding guard included, given
   the bound port) behind `BearerAuth`: a request without the trial's token gets a 401 and a
   line in `--refused-log`. A middleware records every call to `--record`, in `mcp_http`'s row
   format. Last, `--info` is written atomically (the rows as `scripts/tools_manifest.py` renders
   them, their hash, the bound port): the harness waits for that file.

What an old checkout lacks is degraded explicitly: without `onedata_mcp.api.readiness` there is
no per-call audit record (`audit` is None, as for every tool outside the readiness tools).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import ctypes
import hashlib
import hmac
import importlib.util
import json
import os
import signal
import socket
import stat
import sys
import time
import tomllib
import traceback
import weakref
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlparse

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})
LOCAL_SUFFIX = ".datahub.test"
HOST = "127.0.0.1"
# `recording.CANCELLED`, word for word (a unit test keeps the two equal)
CANCELLED = "cancelled while it ran: its outcome is not confirmed"
MASK = "***"
MIN_SECRET_LENGTH = 6
MIN_AUTH_TOKEN_LENGTH = 32
PR_SET_PDEATHSIG = 1
PREVIEW_FLAG = "ONEDATA_MCP_EXPERIMENTAL"
GATES_ENV = "ONEDATA_MCP_SMALL_MODEL_GATES"
PROTECTION_ENV = "ONEDATA_MCP_DELETE_PROTECTION"
# Exit codes: the harness reports them as harness errors.
EXIT_ERROR = 1  # anything unexpected (its traceback is printed, masked)
EXIT_CONFIG = 2
EXIT_SURFACE = 3
EXIT_DOTENV = 4
EXIT_NOT_THE_CHECKOUT = 5
EXIT_PARENT_GONE = 6

# The environment a served checkout keeps (`allowed_env`); everything else is dropped.
# ONEDATA_MCP_COPY_MAX_MB: copy_file's limit as the harness sets it (design/39).
ENV_KEEP = frozenset(
    {"PATH", "SSL_CERT_FILE", "SSL_CERT_DIR", "LANG", "TZ", "TMPDIR", "ONEDATA_MCP_COPY_MAX_MB"}
)
ENV_KEEP_PREFIXES = ("LC_",)


class ShimError(RuntimeError):
    def __init__(self, message: str, code: int = EXIT_CONFIG) -> None:
        super().__init__(message)
        self.code = code


# --- the process --------------------------------------------------------------------------------


def die_with_parent(parent_pid: int) -> None:
    """SIGTERM when the parent goes (Linux), and exit now if it already has, as the jail's
    forwarder does (`jail/fwd_out.py`). The signal follows the parent THREAD that started this
    process: the harness starts it from its event loop's thread, which lives as long as the run."""
    if not parent_pid:
        return
    if sys.platform.startswith("linux"):
        libc = ctypes.CDLL(None, use_errno=True)
        libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0)
    if os.getppid() != parent_pid:  # the parent died before the prctl
        os._exit(EXIT_PARENT_GONE)


def allowed_env(environ: Mapping[str, str]) -> dict[str, str]:
    """The variables a served checkout keeps: what the interpreter and TLS need, nothing else."""
    return {
        k: v
        for k, v in environ.items()
        if k in ENV_KEEP or any(k.startswith(p) for p in ENV_KEEP_PREFIXES)
    }


class Scrubber:
    """Masks every registered secret (a token's value) in text and in JSON-like values."""

    def __init__(self) -> None:
        self._secrets: list[str] = []

    def add(self, *values: str) -> None:
        for value in values:
            value = (value or "").strip()
            if len(value) >= MIN_SECRET_LENGTH and value not in self._secrets:
                self._secrets.append(value)
        self._secrets.sort(key=len, reverse=True)

    def text(self, text: str) -> str:
        for secret in self._secrets:
            if secret in text:
                text = text.replace(secret, MASK)
        return text

    def value(self, value):
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {self.value(k): self.value(v) for k, v in value.items()}
        if isinstance(value, list | tuple):
            return type(value)(self.value(v) for v in value)
        return value


SCRUB = Scrubber()


class ScrubbedStream:
    """A text stream that masks the secrets in whatever is written to it (stdout, stderr)."""

    def __init__(self, stream) -> None:
        self._stream = stream

    def write(self, text):
        return self._stream.write(SCRUB.text(text) if isinstance(text, str) else text)

    def writelines(self, lines) -> None:
        for line in lines:
            self.write(line)

    def __getattr__(self, name: str):
        return getattr(self._stream, name)


def scrub_output() -> None:
    if not isinstance(sys.stderr, ScrubbedStream):
        sys.stderr = ScrubbedStream(sys.stderr)
    if not isinstance(sys.stdout, ScrubbedStream):
        sys.stdout = ScrubbedStream(sys.stdout)


def read_auth_token(path: str) -> str:
    """The trial's bearer token, from a 0600 regular file of this user's (not a link), which is
    deleted once read."""
    file = Path(path)
    try:
        st = os.lstat(file)
    except OSError as e:
        raise ShimError(f"cannot read the auth token file ({type(e).__name__})") from None
    if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o077 or st.st_uid != os.getuid():
        raise ShimError("the auth token file must be a 0600 regular file of this user")
    value = file.read_text(encoding="utf-8").strip()
    with contextlib.suppress(OSError):
        file.unlink()
    if len(value) < MIN_AUTH_TOKEN_LENGTH:
        raise ShimError("the auth token is too short")
    return value


def write_json_atomic(path: Path, data: dict) -> None:
    """`path` appears whole or not at all (a reader never sees a partial file)."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


# --- the federation and its guard -----------------------------------------------------------


def hostname_of(url: str) -> str | None:
    """`config.hostname_of`: the host of an http(s) URL without credentials, else None."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    return parsed.hostname.lower().rstrip(".")


def is_local_host(host: str | None) -> bool:
    return bool(host) and (host in LOCAL_HOSTS or host.endswith(LOCAL_SUFFIX))


def check_hosts(named: dict[str, str]) -> None:
    for label, url in named.items():
        if not is_local_host(hostname_of(url)):
            raise ShimError(
                f"refusing to serve: {label} must be an http(s) URL on 127.0.0.1, localhost or "
                f"*{LOCAL_SUFFIX} (no credentials in the URL)"
            )


def _read_token(path: str, base_dir: Path) -> str:
    """A token file's content; a relative path is the harness's (`--base-dir`), as
    `secrets.read_secret_file` reads it there."""
    file = Path(path).expanduser()
    file = file if file.is_absolute() else base_dir / file
    try:
        value = file.read_text(encoding="utf-8").strip()
    except OSError as e:
        raise ShimError(f"cannot read token file {path} ({type(e).__name__})") from None
    if not value:
        raise ShimError(f"token file {path} is empty")
    return value


def federation_env(config_path: str, base_dir: Path | None = None) -> dict[str, str]:
    """The `ONEDATA_*` variables of the panel's local provider and zone, from the config and its
    token files, after the host guard."""
    base = base_dir if base_dir is not None else Path.cwd()
    try:
        with open(config_path, "rb") as f:
            raw = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ShimError(f"cannot read config {config_path} ({type(e).__name__})") from None
    fed = raw.get("federation") or {}
    zone, local = fed.get("onezone") or {}, fed.get("local") or {}
    zone_host, local_host = zone.get("host", ""), local.get("host", "")
    if not (zone_host and local_host and local.get("token_file")):
        raise ShimError("[federation] needs onezone.host, local.host and local.token_file")
    check_hosts({"federation.onezone.host": zone_host, "federation.local.host": local_host})
    local_token = _read_token(local["token_file"], base)
    zone_token = _read_token(zone["token_file"], base) if zone.get("token_file") else local_token
    insecure = bool(fed.get("allow_insecure_tls", True))
    return {
        "ONEDATA_ONEPROVIDER_HOST": local_host,
        "ONEDATA_ONEPROVIDER_TOKEN": local_token,
        "ONEDATA_ONEZONE_HOST": zone_host,
        "ONEDATA_ONEZONE_TOKEN": zone_token,
        "ONEDATA_ALLOW_INSECURE_TLS": "true" if insecure else "false",
    }


# --- the checkout --------------------------------------------------------------------------


def locate_server(checkout: Path) -> Path:
    """Where `import onedata_mcp` would load the package from (`find_spec`: nothing is executed),
    refused unless it is exactly `<checkout>/onedata_mcp/__init__.py`. Returned as the import
    system has it (not resolved): python-dotenv walks up from that path."""
    spec = importlib.util.find_spec("onedata_mcp")
    want = checkout / "onedata_mcp" / "__init__.py"
    origin = Path(spec.origin) if spec is not None and spec.origin else None
    if origin is None or origin.resolve() != want.resolve():
        raise ShimError(
            f"onedata_mcp would be imported from {origin}, not from the checkout {checkout}: "
            "an installed copy or another path is not the checkout's server",
            EXIT_NOT_THE_CHECKOUT,
        )
    return origin


def walk_to_root(start: Path, *, resolve: bool):
    """The directory, then each parent up to the root: as python-dotenv's `_walk_to_root` walks
    it (`os.path.abspath`, links not followed), or with every link resolved."""
    current = start.resolve() if resolve else Path(os.path.abspath(start))
    while True:
        yield current
        if current.parent == current:
            return
        current = current.parent


def discoverable_dotenv(*packages: Path) -> Path | None:
    """The `.env` that `load_dotenv()` called from a module in one of these package directories
    would read (find_dotenv starts at the calling module's directory and walks up), along each
    path as given and as resolved; or None."""
    seen: set[Path] = set()
    for package in packages:
        for resolve in (False, True):
            for directory in walk_to_root(package, resolve=resolve):
                if directory in seen:
                    continue
                seen.add(directory)
                candidate = directory / ".env"
                if candidate.is_file():
                    return candidate
    return None


def honours_dotenv_switch(checkout: Path) -> bool:
    """Whether the checkout's config reads `.env` only unless `ONEDATA_MCP_DOTENV=0` (master
    does; PPAM's snapshot does not)."""
    try:
        source = (checkout / "onedata_mcp" / "config.py").read_text(encoding="utf-8")
    except OSError:
        return False
    return "ONEDATA_MCP_DOTENV" in source


def check_dotenv(checkout: Path, *packages: Path) -> None:
    """Refuses a checkout whose server would read a `.env`. `packages`: its `onedata_mcp`
    directory as given and as the import system will load it (the checkout's own is added)."""
    found = discoverable_dotenv(checkout / "onedata_mcp", *packages)
    if found is not None and not honours_dotenv_switch(checkout):
        raise ShimError(
            f"refusing to serve {checkout}: its server would read {found} (load_dotenv runs "
            "unconditionally in this checkout); move that file away",
            EXIT_DOTENV,
        )


def disable_dotenv() -> None:
    """`dotenv.load_dotenv` as a no-op, before the server is imported: no `.env` is read, even
    one the walk above could not see."""
    try:
        import dotenv
        import dotenv.main
    except ImportError:
        return

    def load_dotenv(*args, **kwargs) -> bool:
        return False

    dotenv.load_dotenv = load_dotenv
    dotenv.main.load_dotenv = load_dotenv


def gate_names(gates: str) -> list[str]:
    return sorted({g for g in gates.split(",") if g})


def set_gates(gates: str) -> None:
    """Turn these small-model gates (comma-separated names) on for the server to be imported."""
    os.environ[GATES_ENV] = ",".join(f"{g}=true" for g in gate_names(gates))


def served_gates(gates: str) -> list[str] | None:
    """The small-model gates that the imported server says are on; None when it has no gates (a
    checkout from before them). Refused unless they are the ones asked for: the trial's record
    names them."""
    try:
        from onedata_mcp.small_model_gates import gates_on
    except ImportError:
        on = None
    else:
        on = sorted(gates_on())
    if (on or []) != gate_names(gates):
        raise ShimError(
            f"asked for the small-model gates {gate_names(gates)}, the server has "
            + ("no gates" if on is None else f"{on} on")
        )
    return on


def protection_level() -> str | None:
    """The level of delete protection that the imported server says it has (design/69); None when it
    has no levels (a checkout from before them). A level that it does not know is refused."""
    try:
        from onedata_mcp.api.trash import delete_protection
    except ImportError:
        return None
    try:
        return delete_protection()
    except ValueError as e:
        raise ShimError(f"the server refuses its level of delete protection: {e}") from None


def served_protection(level: str) -> str | None:
    """`protection_level`, refused unless it is the one asked for: the trial's record names it. So
    is a server with levels that was given none: whoever starts it has to know its level."""
    has = protection_level()
    if has != (level or None):
        raise ShimError(
            f"asked for {f'the level {level!r}' if level else 'no level'} of delete protection, "
            + ("the server has no levels" if has is None else f"the server has {has!r}")
        )
    return has


# What the server's memory of a session forgets by itself (`session_memory.py`), as published: the
# log says beside each look what these would have given. A server with settings of its scope keeps
# some kinds for less, and is asked itself how long that is when nothing is set.
DEFAULT_KEPT_S, DEFAULT_MAX_KEPT = 600.0, 1000


# What a user may set of the server's scope (its design/70), here for a whole run.
SCOPE_ENV = (
    "ONEDATA_MCP_MEMORY",
    "ONEDATA_MCP_MEMORY_ITEMS",
    "ONEDATA_MCP_SEARCH_MAX_FILES",
    "ONEDATA_MCP_SEARCH_MAX_S",
    "ONEDATA_MCP_SITE_CHECK_FILES",
    "ONEDATA_MCP_FREE_MAX_FILES",
    "ONEDATA_MCP_COUNT_MARKED",
)


def set_scope(given: list[str]) -> dict[str, str]:
    """`NAME=value` each, into this process's environment; every other of these is taken out."""
    asked = dict(pair.partition("=")[::2] for pair in given)
    if unknown := sorted(n for n, value in asked.items() if n not in SCOPE_ENV or not value):
        raise ShimError(f"no setting of the server's scope, or without a value: {unknown}")
    for name in SCOPE_ENV:
        os.environ.pop(name, None)
    os.environ.update(asked)
    return asked


def served_scope(asked: dict[str, str]) -> dict[str, str]:
    """Refused unless the imported server knows each setting: one that does not would run with its
    own numbers, and the record would name others."""
    if not asked:
        return asked
    try:
        from onedata_mcp import limits, same_metadata, session_memory

        remembered, known = session_memory.settings(), set(limits.check())
        same_metadata.count_marked()
        known.add(same_metadata.COUNT_ENV)
    except (ImportError, AttributeError):
        raise ShimError("this checkout has no settings of its scope") from None
    except ValueError as e:
        raise ShimError(f"the server refuses a setting of its scope: {e}") from None
    known |= {SCOPE_ENV[0]} if remembered.seconds is not None else set()
    known |= {SCOPE_ENV[1]} if remembered.items is not None else set()
    if missed := sorted(set(asked) - known):
        raise ShimError(f"the server does not take these settings: {missed}")
    return asked


def log_memory(path: Path) -> None:
    """Write down every look of the imported server into its memory of a session, one line of JSON
    each: the kind, the thing as a hash, how long ago it was put there, whether it was still given,
    and whether it would have been at the published limits. A thing that was there and is not given
    was forgotten for its age (`time`) or to make room (`room`); what the server took out itself was
    not. The server's code is not changed: its class's methods are wrapped, and answer as ever."""
    try:
        from onedata_mcp import session_memory
        from onedata_mcp.session_memory import SessionMemory
    except ImportError:
        raise ShimError("--memory-log: this checkout has no memory of a session") from None
    sessions: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
    get, put, whole = SessionMemory.get, SessionMemory.put, SessionMemory.whole

    def shadow(memory) -> dict:
        # `last`: (kind, key) -> when it was last put, whatever came after; `kept`: as published
        new = {"n": len(sessions) + 1, "last": {}, "kept": {}, "full": False}
        return sessions.setdefault(memory, new)

    def write(**row) -> None:
        line = SCRUB.text(json.dumps({"at": round(time.time(), 3), **row}, default=str))
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def named(key) -> str:
        return hashlib.sha256(repr(key).encode()).hexdigest()[:12]

    unset = getattr(session_memory, "Settings", None)
    published = SessionMemory(unset()) if unset else None

    def default_seconds(kind) -> float:
        return published._seconds(kind) if published else DEFAULT_KEPT_S

    def seconds(memory, kind, more) -> float:
        """How long this server keeps a thing of this kind, for this question."""
        own = getattr(memory, "_seconds", None)  # a server with settings of its scope
        kept_s = own(kind) if own else session_memory.KEPT_S
        return min(kept_s, more.get("within", kept_s))

    # `more`: what a later server's methods take beside, such as a shorter time for one question
    def logged_get(self, kind, key, at, **more):
        given, seen = get(self, kind, key, at, **more), shadow(self)
        last = seen["last"].get((kind, key))
        was = seen["kept"].get(kind, {}).get(key)
        kept_s = min(default_seconds(kind), more.get("within", DEFAULT_KEPT_S))
        by_default = was is not None and was[1] and at - was[0] <= kept_s
        held = last is not None and last[1]
        lost = held and given is None
        lost_by_default = held and not by_default
        write(
            do="get",
            session=seen["n"],
            kind=kind,
            key=named(key),
            age=None if last is None else round(at - last[0], 1),
            given=given is not None,
            default=by_default,
            default_s=kept_s,
            forgot=("time" if at - last[0] > seconds(self, kind, more) else "room")
            if lost
            else None,
            default_forgot=("time" if at - last[0] > kept_s else "room")
            if lost_by_default
            else None,
        )
        return given

    def logged_put(self, kind, key, value, at):
        put(self, kind, key, value, at)
        seen = shadow(self)
        seen["last"][(kind, key)] = (at, value is not None)
        kept = {
            k: v
            for k, v in seen["kept"].get(kind, {}).items()
            if k != key and at - v[0] <= default_seconds(kind)
        }
        kept[key] = (at, value is not None)
        if len(kept) > DEFAULT_MAX_KEPT:
            del kept[next(iter(kept))]
            # a leave to go ahead that made room says nothing of what the session did
            permit = getattr(session_memory, "Permit", None)
            seen["full"] |= permit is None or not isinstance(kind, permit)
        seen["kept"][kind] = kept
        write(do="put", session=seen["n"], kind=kind, key=named(key), default_kept=len(kept))

    def logged_whole(self, at, **more):
        given, seen = whole(self, at, **more), shadow(self)
        began = getattr(self, "_began", None)
        age = None if began is None else round(at - began, 1)
        by_default = age is not None and age <= DEFAULT_KEPT_S and not seen["full"]
        why = "room" if getattr(self, "_full", False) else "time"
        default_why = "room" if seen["full"] else "time"
        write(
            do="whole",
            session=seen["n"],
            age=age,
            given=given,
            default=by_default,
            default_s=DEFAULT_KEPT_S,
            forgot=None if given or age is None else why,
            default_forgot=None if by_default or age is None else default_why,
        )
        return given

    SessionMemory.get, SessionMemory.put = logged_get, logged_put
    SessionMemory.whole = logged_whole


def set_environment(
    fed: dict[str, str], tools: list[str], preview: bool, gates: str = "", protection: str = ""
) -> None:
    """This process's environment: the allow-listed variables, then the server's own."""
    kept = allowed_env(os.environ)
    os.environ.clear()
    os.environ.update(kept)
    os.environ.update(fed)
    os.environ["ONEDATA_MCP_DOTENV"] = "0"
    os.environ["ONEDATA_MCP_TOOLS"] = ",".join(tools)
    if preview:
        os.environ[PREVIEW_FLAG] = "1"
    if gates:
        set_gates(gates)
    if protection:
        os.environ[PROTECTION_ENV] = protection
    os.environ["MCP_TRANSPORT"] = "http"
    os.environ["MCP_HOST"] = HOST


def reads_variable(checkout: Path, name: str) -> bool:
    """Whether any of the checkout's server modules reads this variable of the environment."""
    for module in (checkout / "onedata_mcp").rglob("*.py"):
        with contextlib.suppress(OSError):
            if name in module.read_text(encoding="utf-8"):
                return True
    return False


def reset_instructions(main_module, checkout: Path, preview: bool) -> bool | None:
    """With `--preview`: the server's instructions back to its base text (True); False when the
    checkout does not read the flag (nothing to reset); refused when it reads the flag but has
    no base text. None without `--preview`.

    Without `--preview` too, the base text takes the place of one that holds the notice of what a
    selection of tools left out (design/72): a leg's instructions are the same in every mode, and
    a run of a set gives the notice to its models itself, to those behind an API as well
    (`offer.py`)."""
    base = getattr(main_module, "_BASE_INSTRUCTIONS", None)
    if not preview:
        opens = getattr(getattr(main_module, "tool_sets", None), "NOTICE_OPENS", None)
        if isinstance(base, str) and opens and opens in str(main_module.mcp.instructions):
            main_module.mcp.instructions = base
        return None
    if isinstance(base, str):
        main_module.mcp.instructions = base
        return True
    if reads_variable(checkout, PREVIEW_FLAG):
        raise ShimError(
            f"the checkout reads {PREVIEW_FLAG} but its main module has no _BASE_INSTRUCTIONS to "
            "reset the instructions to: the preview flag would change them",
            EXIT_SURFACE,
        )
    return False


def import_server(checkout: Path, preview: bool):
    """(the checkout's `onedata_mcp.main`, its `mcp` built on import; whether its instructions
    were reset), imported with dotenv disabled and checked again once imported. Call
    `locate_server` first: it refuses another server before any of its code runs."""
    disable_dotenv()
    with contextlib.redirect_stdout(sys.stderr):  # main prints a line on import
        import onedata_mcp
        import onedata_mcp.main as main_module
    want = checkout / "onedata_mcp"
    loaded = (Path(onedata_mcp.__file__).resolve(), Path(main_module.__file__).resolve())
    if loaded != ((want / "__init__.py").resolve(), (want / "main.py").resolve()):
        raise ShimError(
            f"onedata_mcp was imported from {loaded[0]}, not from the checkout {checkout}",
            EXIT_NOT_THE_CHECKOUT,
        )
    return main_module, reset_instructions(main_module, checkout, preview)


def prune(mcp, wanted: set[str], registered: list[str]) -> None:
    """Remove every registered tool outside the offered set (a checkout without
    `ONEDATA_MCP_TOOLS` lists them all)."""
    for name in registered:
        if name not in wanted:
            mcp.local_provider.remove_tool(name)


async def listing_rows(mcp) -> list[dict]:
    """The tools as a client receives them, rendered as `scripts/tools_manifest.py` renders
    them (sorted by name)."""
    from fastmcp import Client

    async with Client(mcp) as client:
        tools = await client.list_tools()
    return [
        {
            "name": t.name,
            "description": t.description,
            "inputSchema": t.inputSchema,
            "annotations": (
                t.annotations.model_dump(mode="json", exclude_none=True)
                if t.annotations is not None
                else None
            ),
        }
        for t in sorted(tools, key=lambda t: t.name)
    ]


def rows_sha(rows: list[dict]) -> str:
    """`surfaces.surface_sha` of these rows (`scripts/tools_manifest.py`'s text, hashed)."""
    text = json.dumps(rows, indent=2, sort_keys=True) + "\n"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- serving: the socket and the token ------------------------------------------------------


def bind_loopback() -> socket.socket:
    """127.0.0.1 port 0, bound here and held until the server listens on it."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind((HOST, 0))
    return sock


class BearerAuth:
    """ASGI middleware: a request without `Authorization: Bearer <the trial's token>` gets a 401
    and a line in `refused` (no header value is written there). Lifespan events pass."""

    def __init__(self, app, *, token: str, refused: Path | None = None) -> None:
        self.app = app
        self._expected = f"Bearer {token}".encode("latin-1")
        self.refused = refused

    async def __call__(self, scope, receive, send) -> None:
        kind = scope.get("type")
        if kind not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        given = b""
        for name, value in scope.get("headers") or ():
            if name.lower() == b"authorization":
                given = value
                break
        if hmac.compare_digest(given, self._expected):
            await self.app(scope, receive, send)
            return
        if self.refused is not None:
            row = {
                "at": time.time(),
                "type": kind,
                "method": scope.get("method"),
                "path": scope.get("path"),
                "had_header": bool(given),
            }
            with self.refused.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        if kind == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        body = b'{"error": "unauthorized: the trial\'s bearer token is required"}'
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"www-authenticate", b"Bearer"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


def install_serving(sock: socket.socket, token: str, refused: Path | None) -> None:
    """Every uvicorn server this process starts serves on `sock` (the port the server's own
    `main()` was given through `MCP_PORT`), behind `BearerAuth`. Patched at uvicorn, under the
    checkout's `main()`, so that no checkout's code needs to know; a server asking for another
    address is refused."""
    import uvicorn

    port = sock.getsockname()[1]
    original = uvicorn.Server.serve

    async def serve(self, sockets=None):
        if sockets is not None or self.config.port != port or self.config.host != HOST:
            raise RuntimeError(
                f"the server asked for {self.config.host}:{self.config.port}, not the bound "
                f"{HOST}:{port}"
            )
        self.config.app = BearerAuth(self.config.app, token=token, refused=refused)
        return await original(self, sockets=[sock])

    uvicorn.Server.serve = serve


# --- recording -------------------------------------------------------------------------------


def result_to_text(result) -> str:
    """`openai_compat._result_to_text`, duplicated (a unit test keeps the two equal)."""
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        if isinstance(structured, dict) and "result" in structured and len(structured) == 1:
            try:
                return json.dumps(structured["result"], ensure_ascii=False)
            except (TypeError, ValueError):
                return repr(structured["result"])
        try:
            return json.dumps(structured, ensure_ascii=False)
        except (TypeError, ValueError):
            return repr(structured)
    content = getattr(result, "content", None)
    if isinstance(content, list) and content:
        text = getattr(content[0], "text", None)
        if isinstance(text, str):
            return text
    return repr(result)


def scrub_result(result):
    """The result a client gets, with every secret masked (the same object when none is in it)."""
    content = getattr(result, "content", None)
    structured = getattr(result, "structured_content", None)
    update: dict = {}
    if isinstance(content, list):
        clean = []
        for item in content:
            text = getattr(item, "text", None)
            if isinstance(text, str) and SCRUB.text(text) != text:
                item = item.model_copy(update={"text": SCRUB.text(text)})
            clean.append(item)
        if any(a is not b for a, b in zip(clean, content, strict=True)):
            update["content"] = clean
    if structured is not None:
        masked = SCRUB.value(structured)
        if masked != structured:
            update["structured_content"] = masked
    return result.model_copy(update=update) if update else result


def _audit_hooks():
    """The readiness tools' per-call record, when the checkout has it; else None."""
    try:
        from onedata_mcp.api.readiness import CALL_RECORD, RECORDED_TOOLS, new_call_record
    except ImportError:
        return None
    return CALL_RECORD, RECORDED_TOOLS, new_call_record


def make_recording_middleware(path: Path):
    """`mcp_http.make_recording_middleware`'s rows, from the checkout's own FastMCP, with every
    secret masked in the row and in what the client gets."""
    from fastmcp.exceptions import ToolError
    from fastmcp.server.middleware import Middleware

    hooks = _audit_hooks()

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
            recorded = hooks is not None and row["tool"] in hooks[1]
            audit: dict = hooks[2]() if recorded else {}
            token = hooks[0].set(audit) if hooks is not None else None
            try:
                result = scrub_result(await call_next(context))
                row["ok"] = True
                row["result_text"] = result_to_text(result)
                return result
            except asyncio.CancelledError:
                row["error"] = CANCELLED
                raise
            except Exception as e:
                text = str(e)
                row["error"] = SCRUB.text(text)
                if row["error"] != text:  # the client gets the masked message, not the secret
                    raise ToolError(row["error"]) from None
                raise
            finally:
                if token is not None:
                    hooks[0].reset(token)
                row["audit"] = audit if recorded else (audit or None)
                row["ended_at"] = time.time()
                line = SCRUB.text(json.dumps(row, ensure_ascii=False, default=str))
                with path.open("a", encoding="utf-8") as f:
                    f.write(line + "\n")

    return RecordingMiddleware()


# --- the command -----------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="serve_checkout.py")
    p.add_argument("--config", default="")
    p.add_argument("--checkout", required=True)
    p.add_argument("--tools", required=True)
    p.add_argument("--record", default="")
    p.add_argument("--info", default="")
    p.add_argument("--auth-token-file", default="")
    p.add_argument("--refused-log", default="")
    p.add_argument("--parent-pid", type=int, default=0)
    p.add_argument("--preview", action="store_true")
    p.add_argument("--gates", default="", help="small-model gates to turn on, comma-separated")
    p.add_argument(
        "--delete-protection",
        default="",
        help="the server's level of delete protection (design/69); with --offline-rows, empty: "
        "the server's default",
    )
    p.add_argument(
        "--memory-log", default="", help="write down each look into the memory of a session here"
    )
    p.add_argument("--base-dir", default="", help="where a relative token path is read from")
    p.add_argument(
        "--offline-rows",
        action="store_true",
        help="print the offered set's rows as JSON and exit: no federation, no network "
        "(dummy provider, no zone), as scripts/tools_manifest.py does",
    )
    p.add_argument(
        "--default-list",
        action="store_true",
        help="with --offline-rows: what the server lists by default (no tool selection, no "
        "preview flag), not an offered set; --tools is then empty",
    )
    p.add_argument(
        "--select",
        default="",
        help="with --default-list: list under this ONEDATA_MCP_TOOLS (names of tools and of "
        "sets, design/72), and print what the server says of what it leaves out",
    )
    return p


def _checkout_paths(args: argparse.Namespace) -> tuple[Path, Path]:
    """(the checkout as given, absolute but links not resolved; resolved)."""
    given = Path(os.path.abspath(args.checkout))
    return given, given.resolve()


def offline_rows(args: argparse.Namespace) -> list[dict]:
    """The offered set's rows with a dummy provider and no zone: what `--info` would hold,
    without a federation (the surface hashes the records keep, `server_under_test hashes`)."""
    given, checkout = _checkout_paths(args)
    wanted = sorted({t for t in args.tools.split(",") if t})
    origin = locate_server(checkout)
    check_dotenv(checkout, given / "onedata_mcp", origin.parent)
    dummy = {
        "ONEDATA_ONEPROVIDER_HOST": "https://oneprovider.invalid",
        "ONEDATA_ONEPROVIDER_TOKEN": "dummy-token",
        "ONEDATA_ALLOW_INSECURE_TLS": "false",
    }
    if args.default_list:
        if wanted or args.preview:
            raise ShimError("--default-list takes no --tools and no --preview")
        set_environment(dummy, [], False, protection=args.delete_protection)
        if args.select:
            os.environ["ONEDATA_MCP_TOOLS"] = args.select
        else:
            del os.environ["ONEDATA_MCP_TOOLS"]  # no selection: the server's own list
        main_module, _ = import_server(checkout, False)
        return asyncio.run(listing_rows(main_module.mcp))
    set_environment(dummy, wanted, args.preview, protection=args.delete_protection)
    main_module, _ = import_server(checkout, args.preview)

    async def rows() -> list[dict]:
        registered = [row["name"] for row in await listing_rows(main_module.mcp)]
        prune(main_module.mcp, set(wanted), registered)
        return await listing_rows(main_module.mcp)

    out = asyncio.run(rows())
    if [r["name"] for r in out] != wanted:
        raise ShimError(f"the server lists {[r['name'] for r in out]}, not {wanted}", EXIT_SURFACE)
    return out


def left_out_notice(offered: set[str]) -> str:
    """What the imported checkout's server says of the tools that are not among `offered`; "" when
    none of its kinds is wholly off, and for a checkout from before design/72."""
    try:
        from onedata_mcp import tool_maturity, tool_sets
    except ImportError:
        return ""
    return tool_sets.notice(offered, tool_maturity.registered_surface(False))


def prepare(args: argparse.Namespace):
    """Steps 1-7 short of serving: the server module, ready; the info is written last."""
    die_with_parent(args.parent_pid)
    given, checkout = _checkout_paths(args)
    wanted = sorted({t for t in args.tools.split(",") if t})
    token = read_auth_token(args.auth_token_file)
    SCRUB.add(token)
    fed = federation_env(args.config, Path(args.base_dir) if args.base_dir else None)
    SCRUB.add(fed["ONEDATA_ONEPROVIDER_TOKEN"], fed["ONEDATA_ONEZONE_TOKEN"])
    scrub_output()
    origin = locate_server(checkout)
    check_dotenv(checkout, given / "onedata_mcp", origin.parent)
    set_environment(fed, wanted, args.preview, args.gates, args.delete_protection)
    sock = bind_loopback()
    port = sock.getsockname()[1]
    os.environ["MCP_PORT"] = str(port)  # what the checkout's DNS-rebinding guard allows
    main_module, reset = import_server(checkout, args.preview)
    gates = served_gates(args.gates)
    protection = served_protection(args.delete_protection)
    if args.memory_log:
        log_memory(Path(args.memory_log))
    mcp = main_module.mcp

    async def names_and_rows() -> tuple[list[str], list[dict]]:
        registered = [row["name"] for row in await listing_rows(mcp)]
        prune(mcp, set(wanted), registered)
        return registered, await listing_rows(mcp)

    registered, rows = asyncio.run(names_and_rows())
    names = [r["name"] for r in rows]
    if names != wanted:
        raise ShimError(f"the server serves {names}, not the offered set {wanted}", EXIT_SURFACE)
    instructions = mcp.instructions
    info = {
        "checkout": str(checkout),
        "onedata_mcp_file": str(origin.resolve().relative_to(checkout)),
        "python": sys.version.split()[0],
        "preview": bool(args.preview),
        "preview_reset": reset,
        "registered": registered,
        "names": names,
        "rows": rows,
        "surface_sha": rows_sha(rows),
        "instructions_sha": (
            hashlib.sha256(instructions.encode("utf-8")).hexdigest() if instructions else None
        ),
        "audit_record": _audit_hooks() is not None,
        "small_model_gates": gates,
        "delete_protection": protection,
        "port": port,
        "pid": os.getpid(),
    }
    Path(args.record).touch()
    # first, so outermost: a row then holds what the client gets, whatever the checkout's own
    # middlewares make of an error
    mcp.middleware.insert(0, make_recording_middleware(Path(args.record)))
    install_serving(sock, token, Path(args.refused_log) if args.refused_log else None)
    write_json_atomic(Path(args.info), info)
    return main_module


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.offline_rows:
            rows = offline_rows(args)
            level = args.delete_protection
            level = served_protection(level) if level else protection_level()
            listing = {"rows": rows, "surface_sha": rows_sha(rows), "delete_protection": level}
            if args.select:
                listing["notice"] = left_out_notice({row["name"] for row in rows})
            print(json.dumps(listing))
            return 0
        if not (args.config and args.record and args.info and args.auth_token_file):
            raise ShimError("serving needs --config, --record, --info and --auth-token-file")
        main_module = prepare(args)
        main_module.main()
    except ShimError as e:
        print(SCRUB.text(f"serve_checkout: {e}"), file=sys.stderr)
        return e.code
    except Exception:  # noqa: BLE001 - anything else is a harness error: its traceback, masked
        print(SCRUB.text(traceback.format_exc()), file=sys.stderr)
        return EXIT_ERROR
    return 0


if __name__ == "__main__":
    sys.exit(main())
