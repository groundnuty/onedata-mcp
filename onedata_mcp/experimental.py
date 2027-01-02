"""Opt-in gate for un-validated MCP-exposed features.

Two kinds of feature are registered ONLY when this flag is on: candidates adapted
from later commits of the upstream base that change the model-facing surface (new
tools, enriched tool docstrings, enriched server instructions), and tools moved
off the default list because they are redundant or cannot be validated (see
design/10-tool-maturity.md, "Leaving the default surface"). None has been through
the multi-LLM hardening sweep that the headline surface has (see onedata-mcp#1),
so exposing them by default could regress weaker models. Off by default. The tool
sets are classified in ``onedata_mcp/tool_maturity.py`` (``FLAG_GATED``).

Enable with ``ONEDATA_MCP_EXPERIMENTAL=1``. The words for on and off are read in any case; any
other word stops the server, as with the other switches (M-263).
"""

from __future__ import annotations

import os

EXPERIMENTAL_ENV = "ONEDATA_MCP_EXPERIMENTAL"
_ON = ("1", "true", "yes", "on")
_OFF = ("", "0", "false", "no", "off")


def experimental_enabled() -> bool:
    """Whether the preview features are on; ValueError with what the value may be."""
    raw = os.getenv(EXPERIMENTAL_ENV, "")
    word = raw.strip().lower()
    if word not in _ON + _OFF:
        raise ValueError(f"{EXPERIMENTAL_ENV} must be on or off; it is {raw!r}.")
    return word in _ON
