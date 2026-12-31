"""A tool's error is logged with a plain traceback (M-242).

FastMCP logs every error of a tool with a traceback, a refusal of ours among them, and by default
draws it with `rich`, which colours the source files it names. That is done on the server's loop:
a refused call took most of a second, and refusals that came together waited for each other."""

from __future__ import annotations

import fastmcp
from fastmcp.utilities.logging import configure_logging


def plain_tracebacks() -> None:
    """Turn the rich tracebacks off. Who has set FASTMCP_ENABLE_RICH_TRACEBACKS (in the
    environment or in FastMCP's env file) keeps what was set."""
    if "enable_rich_tracebacks" in fastmcp.settings.model_fields_set:
        return
    # in the settings too: FastMCP configures its log again from them, as for a run's log level
    fastmcp.settings.enable_rich_tracebacks = False
    if fastmcp.settings.log_enabled:
        configure_logging(level=fastmcp.settings.log_level, enable_rich_tracebacks=False)
