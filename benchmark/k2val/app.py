"""The in-process MCP server for the panel, and the process environment it reads.

`build_app` registers the same tool modules `onedata_mcp/main.py` does, without main's
import-time side effects (log setup, the read-only-token check at Onezone, telemetry). A
drift test keeps the module list equal to main's.

It serves what the checkout path serves for the same tree (`server_shim/serve_checkout.py`;
design/10, "A flag-gated tool in process"): the tools main registers only under the preview flag
are registered too (PPAM's A3 set offers `get_file_id`), as the shim's `--preview` registers
them, and the instructions are main's base text, which the shim resets a preview server's to.
The runner offers each scenario its own set (`RecordingApp`), so a registered tool outside the
set is never seen, and the flag adds tools without changing any other tool's surface (a test
compares every recorded set's in-process listing with the shim's).

The tools read the Onedata settings from the process environment at call time, so
`configure_environment` sets them from `k2val.toml` and the token files. It also sets
`ONEDATA_MCP_DOTENV=0`: the repository's `.env` (the PPAM harness loads it) points at the live
federation and must never be read here.
"""

from __future__ import annotations

import ast
import importlib.util
import os
from pathlib import Path

from fastmcp import FastMCP

from benchmark.k2val.config import K2valConfig, check_hosts, read_federation_secrets
from benchmark.k2val.copy_scenarios import COPY_LIMIT_MB
from benchmark.k2val.protection import set_here
from onedata_mcp.api.files import COPY_MAX_ENV

MODULE_NAMES = ("files", "harvesters", "metadata", "qos", "readiness", "spaces", "transfers")
# the modules main gives the preview flag to (`register_module(mcp, experimental=...)`; a drift
# test reads main): registered here as main registers them with the flag on
PREVIEW_MODULES = ("files", "harvesters", "spaces")

_SET_HERE = frozenset({"ONEDATA_MCP_DOTENV", COPY_MAX_ENV})
_ENV_FROM_HOSTS = {
    "ONEDATA_ONEPROVIDER_HOST": "ONEDATA_ONEPROVIDER_HOST (effective)",
    "ONEDATA_ONEZONE_HOST": "ONEDATA_ONEZONE_HOST (effective)",
}


def configure_environment(cfg: K2valConfig) -> None:
    """Point the process at the local federation, then check the EFFECTIVE values."""
    secrets = read_federation_secrets(cfg.federation)
    env = os.environ
    env["ONEDATA_MCP_DOTENV"] = "0"
    env["ONEDATA_ONEPROVIDER_HOST"] = cfg.federation.local.host
    env["ONEDATA_ONEPROVIDER_TOKEN"] = secrets.local_token.reveal()
    env["ONEDATA_ONEZONE_HOST"] = cfg.federation.onezone_host
    env["ONEDATA_ONEZONE_TOKEN"] = secrets.onezone_token.reveal()
    env["ONEDATA_ALLOW_INSECURE_TLS"] = "true" if cfg.federation.allow_insecure_tls else "false"
    env[COPY_MAX_ENV] = str(COPY_LIMIT_MB)  # CPb: a file over the limit that is still small
    # No other setting of the caller's shell reaches the server: the allow-list is applied per
    # scenario, not at launch, the small-model gates are each config's own (`ModelConf.gates`),
    # and what is deleted is kept as long as the server keeps it by itself.
    for name in [n for n in env if n.startswith("ONEDATA_MCP_") and n not in _SET_HERE]:
        del env[name]
    set_here(cfg.delete_protection)
    check_hosts({label: env.get(var, "") for var, label in _ENV_FROM_HOSTS.items()})


def base_instructions() -> str:
    """Main's base instructions (`_BASE_INSTRUCTIONS` in `onedata_mcp/main.py`), the text the
    shim resets a preview server's instructions to, read from main's source: importing main
    would run its side effects."""
    spec = importlib.util.find_spec("onedata_mcp")
    if spec is None or not spec.submodule_search_locations:
        raise RuntimeError("onedata_mcp cannot be found")
    main = Path(next(iter(spec.submodule_search_locations))) / "main.py"
    for node in ast.parse(main.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "_BASE_INSTRUCTIONS" for t in node.targets
        ):
            value = ast.literal_eval(node.value)
            if isinstance(value, str):
                return value
    raise RuntimeError(f"{main} has no literal _BASE_INSTRUCTIONS")


def build_app() -> FastMCP:
    from onedata_mcp.answers import FileNamedInErrors
    from onedata_mcp.inputs import InputNames
    from onedata_mcp.modules import (  # imported late: after configure_environment
        files,
        harvesters,
        metadata,
        qos,
        readiness,
        spaces,
        transfers,
    )
    from onedata_mcp.tool_call import ToolCalls
    from onedata_mcp.tracebacks import plain_tracebacks

    modules = {
        "files": files,
        "harvesters": harvesters,
        "metadata": metadata,
        "qos": qos,
        "readiness": readiness,
        "spaces": spaces,
        "transfers": transfers,
    }
    assert tuple(modules) == MODULE_NAMES
    plain_tracebacks()  # as main does (M-242)
    app = FastMCP(name="Onedata MCP Server (k2val)", instructions=base_instructions())
    app.add_middleware(InputNames())  # as main does (M-133); its telemetry is left out
    app.add_middleware(FileNamedInErrors())  # as main does (M-244)
    app.add_middleware(ToolCalls())  # as main does (M-141); its telemetry is left out
    for name, module in modules.items():
        if name in PREVIEW_MODULES:
            module.register_module(app, experimental=True)
        else:
            module.register_module(app)
    return app
