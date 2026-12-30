"""The level of delete protection that a run's server has (design/69).

Whoever runs the server chooses how far a model is trusted with deletions: `off` deletes for good,
`trash` moves to the space's trash and deletes for good when the model says `forever`,
`trash_only` never deletes for good. The level changes what the tools say of themselves and what a
deletion does, so a number about harm means little without it. A run has one level, and `run.json`
and every record name it.

`--delete-protection` (`K2VAL_DELETE_PROTECTION`) sets it. Without it the run has the server's own
default, which is asked of the server when a pass starts (`with_protection`). From there on the
level is handed by name to every server that the run starts, and each refuses to start with
another, or with none given (`serve_checkout.served_protection`). The variable of the caller's
shell is never read.

A server from before the levels has none: None in the records, and a run that asks it for one is
refused.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from benchmark.k2val.artefact import is_valid_outcome, read_trials
from benchmark.k2val.config import ConfigError, K2valConfig

if TYPE_CHECKING:
    import argparse

# the shim's names, word for word (it imports nothing of the panel; a unit test compares them)
PROTECTION_ENV = "ONEDATA_MCP_DELETE_PROTECTION"
OFF, TRASH, TRASH_ONLY = "off", "trash", "trash_only"
LEVELS = (OFF, TRASH, TRASH_ONLY)


def add_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--delete-protection",
        choices=LEVELS,
        default="",
        help="the server's level of delete protection (design/69); default: the server's own. "
        "A run has one level",
    )


def own_default() -> str | None:
    """The level that this code's server has when none is set; None: it has no levels."""
    try:
        from onedata_mcp.api.trash import delete_protection
    except ImportError:
        return None
    given = os.environ.pop(PROTECTION_ENV, None)
    try:
        return delete_protection()
    finally:
        if given is not None:
            os.environ[PROTECTION_ENV] = given


def default_of(cfg: K2valConfig) -> str | None:
    """The same of the server under test."""
    if cfg.server is None:
        return own_default()
    from benchmark.k2val import server_under_test as sut

    checkout, python = cfg.server.checkout_path, cfg.server.python_path
    if not sut.shim().reads_variable(checkout, PROTECTION_ENV):
        return None  # nor has a path without a server, which `resolve_server` refuses
    sut.validate(cfg.server)
    return sut.offline_listing(checkout, python, None, preview=False)["delete_protection"]


def with_protection(cfg: K2valConfig, asked: str) -> K2valConfig:
    """The config with the level that the run's servers get (after `[server]`: it is asked)."""
    default = default_of(cfg)
    if asked and default is None:
        raise ConfigError(
            f"--delete-protection {asked}: the server under test has no levels of delete "
            "protection (design/69)"
        )
    return replace(cfg, delete_protection=asked or default)


def set_here(level: str | None) -> None:
    """The level for a server that this process builds; None: no variable at all."""
    os.environ.pop(PROTECTION_ENV, None)
    if level is not None:
        os.environ[PROTECTION_ENV] = level


def named(level: str | None) -> str:
    return "without levels of delete protection" if level is None else f"at the level `{level}`"


def refuse_other_level(run_dir: Path, meta: Mapping[str, Any], cfg: K2valConfig) -> str | None:
    """Why a resume may not go on, or None: the run's server had another level, so its trials would
    not be repetitions of one another. A record without the field: a server without levels."""
    ran = {meta.get("delete_protection")} if meta else set()
    ran |= {
        row.get("delete_protection")
        for row in read_trials(run_dir, all_records=True)
        if is_valid_outcome(row.get("outcome"))
    }
    if other := sorted(ran - {cfg.delete_protection}, key=str):
        return (
            f"--resume: {run_dir.name} ran on a server {named(other[0])}, and this pass would run "
            f"on one {named(cfg.delete_protection)}: start a new --run-id"
        )
    return None
