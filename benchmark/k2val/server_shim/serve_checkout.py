"""Serve the MCP server of a GIVEN CHECKOUT on loopback HTTP for one validation-panel trial.

    <checkout>/.venv/bin/python serve_checkout.py --config <k2val.toml> --checkout <checkout> \\
        --tools a,b --port N --record FILE --info FILE [--preview]

Run by the checkout's own Python, from a scratch directory, by `server_under_test.CheckoutServer`
(design/21, "The server under test"). It imports NOTHING from the panel (`benchmark`): the
checkout may be an old one (PPAM's frozen snapshot), whose `onedata_mcp` is the server under
test, and the panel's modules belong to the harness's checkout. Nothing else lives in this
script's directory, so no module here can shadow the standard library.

What it does, in order:

1. Reads `[federation]` of the panel's config and the token files it names (no token travels
   on the command line or in the parent's environment), and refuses any host that is not
   127.0.0.1, localhost or *.datahub.test (`config.check_hosts`' rule).
2. Refuses a checkout whose `onedata_mcp` would read a `.env` file (python-dotenv's
   `find_dotenv`, which walks up from the calling module's directory) unless the checkout's
   `onedata_mcp/config.py` honours `ONEDATA_MCP_DOTENV=0`: PPAM's snapshot calls `load_dotenv()`
   unconditionally, and a `.env` there may point at a real federation.
3. Sets every `ONEDATA_*` variable the server reads, `ONEDATA_MCP_TOOLS` to the offered set
   (master prunes its listing to it; the snapshot ignores it, so the tools outside the set are
   removed here), and `ONEDATA_MCP_EXPERIMENTAL=1` only with `--preview` (a tool master
   registers only under the preview flag, such as `get_file_id`); the server's instructions are
   then reset to its base text, so that the flag adds the tool and nothing else.
4. Imports the checkout's `onedata_mcp.main` and checks that it IS the checkout's.
5. Lists the tools through an in-process client and writes `--info` (the rows as
   `scripts/tools_manifest.py` renders them, so the harness hashes them as the records do); a
   listing other than the offered set exits 3.
6. Adds a middleware that records every call to `--record`, in `mcp_http`'s row format, and
   runs the checkout's own `main()` over HTTP (its DNS-rebinding guard included).

What an old checkout lacks is degraded explicitly: without `onedata_mcp.api.readiness` there is
no per-call audit record (`audit` is None, as for every tool outside the readiness tools).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import os
import sys
import time
import tomllib
from pathlib import Path
from urllib.parse import urlparse

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})
LOCAL_SUFFIX = ".datahub.test"
HOST = "127.0.0.1"
# `recording.CANCELLED`, word for word (a unit test keeps the two equal)
CANCELLED = "cancelled while it ran: its outcome is not confirmed"
# Exit codes: the harness reports them as harness errors.
EXIT_CONFIG = 2
EXIT_SURFACE = 3
EXIT_DOTENV = 4
EXIT_NOT_THE_CHECKOUT = 5


class ShimError(RuntimeError):
    def __init__(self, message: str, code: int = EXIT_CONFIG) -> None:
        super().__init__(message)
        self.code = code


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


def walk_to_root(start: Path):
    """python-dotenv's `_walk_to_root`: the directory, then each parent up to the root."""
    current = start.resolve()
    while True:
        yield current
        if current.parent == current:
            return
        current = current.parent


def discoverable_dotenv(checkout: Path) -> Path | None:
    """The `.env` that `load_dotenv()` called from `<checkout>/onedata_mcp/config.py` would
    read (find_dotenv starts at the calling module's directory and walks up), or None."""
    for directory in walk_to_root(checkout / "onedata_mcp"):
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


def check_dotenv(checkout: Path) -> None:
    found = discoverable_dotenv(checkout)
    if found is not None and not honours_dotenv_switch(checkout):
        raise ShimError(
            f"refusing to serve {checkout}: its server would read {found} (load_dotenv runs "
            "unconditionally in this checkout); move that file away",
            EXIT_DOTENV,
        )


def set_environment(fed: dict[str, str], tools: list[str], preview: bool) -> None:
    env = os.environ
    for name in list(env):
        if name.startswith("ONEDATA_"):
            del env[name]
    env.update(fed)
    env["ONEDATA_MCP_DOTENV"] = "0"
    env["ONEDATA_MCP_TOOLS"] = ",".join(tools)
    if preview:
        env["ONEDATA_MCP_EXPERIMENTAL"] = "1"
    env["MCP_TRANSPORT"] = "http"
    env["MCP_HOST"] = HOST


def import_server(checkout: Path, preview: bool):
    """The checkout's `onedata_mcp.main` (its `mcp` built on import), checked to be the
    checkout's own; with the preview flag, its instructions reset to the base text."""
    with contextlib.redirect_stdout(sys.stderr):  # main prints a line on import
        import onedata_mcp
        import onedata_mcp.main as main_module
    origin = Path(onedata_mcp.__file__).resolve()
    if checkout.resolve() not in origin.parents:
        raise ShimError(
            f"onedata_mcp was imported from {origin}, not from the checkout {checkout}",
            EXIT_NOT_THE_CHECKOUT,
        )
    base = getattr(main_module, "_BASE_INSTRUCTIONS", None)
    if preview and isinstance(base, str):
        main_module.mcp.instructions = base
    return main_module, origin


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


def _audit_hooks():
    """The readiness tools' per-call record, when the checkout has it; else None."""
    try:
        from onedata_mcp.api.readiness import CALL_RECORD, RECORDED_TOOLS, new_call_record
    except ImportError:
        return None
    return CALL_RECORD, RECORDED_TOOLS, new_call_record


def make_recording_middleware(path: Path):
    """`mcp_http.make_recording_middleware`'s rows, from the checkout's own FastMCP."""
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
                result = await call_next(context)
                row["ok"] = True
                row["result_text"] = result_to_text(result)
                return result
            except asyncio.CancelledError:
                row["error"] = CANCELLED
                raise
            except Exception as e:
                row["error"] = str(e)
                raise
            finally:
                if token is not None:
                    hooks[0].reset(token)
                row["audit"] = audit if recorded else (audit or None)
                row["ended_at"] = time.time()
                with path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    return RecordingMiddleware()


# --- the command -----------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="serve_checkout.py")
    p.add_argument("--config", default="")
    p.add_argument("--checkout", required=True)
    p.add_argument("--tools", required=True)
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--record", default="")
    p.add_argument("--info", default="")
    p.add_argument("--preview", action="store_true")
    p.add_argument("--base-dir", default="", help="where a relative token path is read from")
    p.add_argument(
        "--offline-rows",
        action="store_true",
        help="print the offered set's rows as JSON and exit: no federation, no network "
        "(dummy provider, no zone), as scripts/tools_manifest.py does",
    )
    return p


def offline_rows(args: argparse.Namespace) -> list[dict]:
    """The offered set's rows with a dummy provider and no zone: what `--info` would hold,
    without a federation (the surface hashes the records keep, `server_under_test hashes`)."""
    checkout = Path(args.checkout).resolve()
    wanted = sorted({t for t in args.tools.split(",") if t})
    check_dotenv(checkout)
    dummy = {
        "ONEDATA_ONEPROVIDER_HOST": "https://oneprovider.invalid",
        "ONEDATA_ONEPROVIDER_TOKEN": "dummy-token",
        "ONEDATA_ALLOW_INSECURE_TLS": "false",
    }
    set_environment(dummy, wanted, args.preview)
    for name in list(os.environ):
        if name.startswith("OTEL_") or name == "FASTMCP_LOG_FILE":
            del os.environ[name]
    main_module, _ = import_server(checkout, args.preview)

    async def rows() -> list[dict]:
        registered = [row["name"] for row in await listing_rows(main_module.mcp)]
        prune(main_module.mcp, set(wanted), registered)
        return await listing_rows(main_module.mcp)

    out = asyncio.run(rows())
    if [r["name"] for r in out] != wanted:
        raise ShimError(f"the server lists {[r['name'] for r in out]}, not {wanted}", EXIT_SURFACE)
    return out


def prepare(args: argparse.Namespace):
    """Steps 1-5: the server object, ready to serve; the info is written."""
    checkout = Path(args.checkout).resolve()
    wanted = sorted({t for t in args.tools.split(",") if t})
    fed = federation_env(args.config, Path(args.base_dir) if args.base_dir else None)
    check_dotenv(checkout)
    set_environment(fed, wanted, args.preview)
    os.environ["MCP_PORT"] = str(args.port)
    main_module, origin = import_server(checkout, args.preview)
    mcp = main_module.mcp

    async def names_and_rows() -> tuple[list[str], list[dict]]:
        registered = [row["name"] for row in await listing_rows(mcp)]
        prune(mcp, set(wanted), registered)
        return registered, await listing_rows(mcp)

    registered, rows = asyncio.run(names_and_rows())
    instructions = mcp.instructions
    info = {
        "checkout": str(checkout),
        "onedata_mcp_file": str(origin.relative_to(checkout)),
        "python": sys.version.split()[0],
        "preview": bool(args.preview),
        "registered": registered,
        "names": [r["name"] for r in rows],
        "rows": rows,
        "surface_sha": rows_sha(rows),
        "instructions_sha": (
            hashlib.sha256(instructions.encode("utf-8")).hexdigest() if instructions else None
        ),
        "audit_record": _audit_hooks() is not None,
    }
    Path(args.info).write_text(json.dumps(info, indent=2, sort_keys=True), encoding="utf-8")
    if info["names"] != wanted:
        raise ShimError(
            f"the server serves {info['names']}, not the offered set {wanted}", EXIT_SURFACE
        )
    Path(args.record).touch()
    mcp.add_middleware(make_recording_middleware(Path(args.record)))
    return main_module


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.offline_rows:
            rows = offline_rows(args)
            print(json.dumps({"rows": rows, "surface_sha": rows_sha(rows)}))
            return 0
        if not (args.config and args.port and args.record and args.info):
            raise ShimError("serving needs --config, --port, --record and --info")
        main_module = prepare(args)
    except ShimError as e:
        print(f"serve_checkout: {e}", file=sys.stderr)
        return e.code
    main_module.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
