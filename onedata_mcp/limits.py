"""The limits on how many files one tool call takes on that a user may set (design/70). Unset, each
is the number it was before it could be set. They are checked at the start, where a value that
cannot be one stops the server, and read at each call."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

SEARCH_ENV = "ONEDATA_MCP_SEARCH_MAX_FILES"  # find_files_by_metadata reads the metadata of
SITE_CHECK_ENV = "ONEDATA_MCP_SITE_CHECK_FILES"  # of a directory, checked for names of sites
FREE_ENV = "ONEDATA_MCP_FREE_MAX_FILES"  # free_storage_at_site takes on in one call
# the search reads one file after another and has no time limit of its own; 1000 is one page
MOST = {SEARCH_ENV: 10_000, SITE_CHECK_ENV: 1000, FREE_ENV: 10_000}


def files_limit(name: str, default: int, environ: Mapping[str, str] | None = None) -> int:
    """The setting `name`, else `default`; ValueError with what a value may be."""
    env = os.environ if environ is None else environ
    if not (text := env.get(name, "").strip()):
        return default
    if not re.fullmatch(r"[1-9][0-9]{0,5}", text) or int(text) > MOST[name]:
        raise ValueError(
            f"{name} must be a number of files from 1 to {MOST[name]}; it is {env[name]!r}."
        )
    return int(text)


def check(environ: Mapping[str, str] | None = None) -> dict[str, int]:
    """The limits that are set, by name; ValueError for one that cannot be read."""
    env = os.environ if environ is None else environ
    return {name: files_limit(name, 0, env) for name in MOST if env.get(name, "").strip()}
