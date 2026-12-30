"""The limits on what one tool call takes on that a user may set (design/70): how many files, and
for the metadata search how long. Unset, each has its default. They are checked at the start, where
a value that cannot be one stops the server, and read at each call."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

SEARCH_ENV = "ONEDATA_MCP_SEARCH_MAX_FILES"  # find_files_by_metadata reads the metadata of
SITE_CHECK_ENV = "ONEDATA_MCP_SITE_CHECK_FILES"  # of a directory, checked for names of sites
FREE_ENV = "ONEDATA_MCP_FREE_MAX_FILES"  # free_storage_at_site takes on in one call
SEARCH_TIME_ENV = "ONEDATA_MCP_SEARCH_MAX_S"  # seconds that find_files_by_metadata goes on reading
MOST = {SEARCH_ENV: 10_000, SITE_CHECK_ENV: 1000, FREE_ENV: 10_000, SEARCH_TIME_ENV: 3600}


def limit_of(name: str, default: int, environ: Mapping[str, str] | None = None) -> int:
    """The setting `name`, else `default`; ValueError with what a value may be."""
    env = os.environ if environ is None else environ
    if not (text := env.get(name, "").strip()):
        return default
    if not re.fullmatch(r"[1-9][0-9]{0,5}", text) or int(text) > MOST[name]:
        what = "seconds" if name == SEARCH_TIME_ENV else "files"
        raise ValueError(
            f"{name} must be a number of {what} from 1 to {MOST[name]}; it is {env[name]!r}."
        )
    return int(text)


def check(environ: Mapping[str, str] | None = None) -> dict[str, int]:
    """The limits that are set, by name; ValueError for one that cannot be read."""
    env = os.environ if environ is None else environ
    return {name: limit_of(name, 0, env) for name in MOST if env.get(name, "").strip()}
