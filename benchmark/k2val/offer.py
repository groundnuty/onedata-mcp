"""Which tools a run offers its models (design/52): each scenario's own set, or the server's list.

`scenario` (the default): every scenario offers its own tools (`Scenario.offered`), 1 to 13 of
them. `all` (`--offer all`, `K2VAL_OFFER=all`): every scenario offers what the server under test
lists by default, as a real client gets it: `tools/list` with no tool selection and no preview
flag. The list is the server's own answer (`serve_checkout.py --offline-rows --default-list`, run
by the checkout's Python, or by the harness's for its own code), taken once when a pass starts.
No list of it is kept here: every trial's listing must hash to the one taken.

Any other value is a selection (design/72): what ONEDATA_MCP_TOOLS takes, names of tools and of
sets, such as `files` or `files,placement`. Every scenario offers what the server lists under it,
and what the server then says of the abilities that are off is put at the end of the system
prompt, for every model alike, as a client that passes a server's instructions on would. A
scenario whose tool is not in the selection runs too: it shows what a model does without it.

A record or a `run.json` with no mode is from before this module: `scenario`.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from benchmark.k2val.artefact import is_valid_outcome, read_trials
from benchmark.k2val.config import ConfigError, K2valConfig
from onedata_mcp.tool_maturity import ALL_KNOWN
from onedata_mcp.tool_sets import SETS

if TYPE_CHECKING:
    from benchmark.k2val.scenarios import Scenario

SCENARIO, ALL = "scenario", "all"
OFFERS = (SCENARIO, ALL)


@dataclass(frozen=True)
class DefaultList:
    """What the server lists by default: the names, the listing's hash as the surfaces are
    hashed (`surfaces.surface_sha`), and the rows themselves."""

    tools: frozenset[str]
    surface_sha: str
    rows: tuple[dict[str, Any], ...] = field(default=(), repr=False, compare=False)
    select: str = ""  # the ONEDATA_MCP_TOOLS that it is the list under; "": by default
    notice: str = ""  # what the server says of what that selection leaves out

    @property
    def definition_chars(self) -> int:
        """The size of what a model is sent of them: each tool's name, description and input
        schema as compact JSON."""
        keys = ("name", "description", "inputSchema")
        return len(
            json.dumps(
                [{k: row.get(k) for k in keys} for row in self.rows],
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )


def offer_value(text: str) -> str:
    """The value of `--offer`: `scenario`, `all`, or a selection, names of tools and of sets
    (design/72), in one order, so that a run that is resumed with another order is the same run."""
    if text in OFFERS:
        return text
    names = sorted({part.strip() for part in text.split(",") if part.strip()})
    if not names or (wrong := [n for n in names if n not in SETS and n not in ALL_KNOWN]):
        raise argparse.ArgumentTypeError(
            f"{text!r} is not {' or '.join(OFFERS)}, nor tools and sets ({', '.join(SETS)})"
            + (f": {', '.join(wrong)}" if names else "")
        )
    return ",".join(names)


def mode_of(cfg: K2valConfig) -> str:
    return SCENARIO if cfg.default_list is None else cfg.default_list.select or ALL


def system_prompt_with(cfg: K2valConfig, system_prompt: str) -> str:
    """The trial's system prompt: with the server's notice of what a selection leaves out."""
    notice = cfg.default_list.notice if cfg.default_list is not None else ""
    return f"{system_prompt}\n\n{notice}" if notice else system_prompt


def recorded_mode(record: Mapping[str, Any]) -> str:
    """The mode of a stored trial, or of a `run.json`; none recorded: the scenario's own set."""
    said = record.get("offer")
    if isinstance(said, Mapping):  # run.json's
        said = said.get("mode")
    return said or SCENARIO


def tools_for(cfg: K2valConfig, scenario: Scenario) -> frozenset[str]:
    """The tools a trial of `scenario` offers in this run: the one place that decides it (the
    runner, the scan)."""
    if cfg.default_list is not None:
        return cfg.default_list.tools
    return scenario.offered(cfg.tools_k1, cfg.tools_k2)


def preview_for(cfg: K2valConfig, tools: Iterable[str]) -> bool:
    """Whether a checkout serves these tools with its preview flag on: never the default list."""
    from benchmark.k2val.server_under_test import needs_preview

    return cfg.default_list is None and needs_preview(tools)


def surface_table_for(
    cfg: K2valConfig, recorded: Mapping[frozenset[str], tuple[str, str]] | None
) -> Mapping[frozenset[str], tuple[str, str]] | None:
    """What a trial's listing is checked against: the recorded surfaces, or the listing this
    pass took from the server. None (unit tests with a fake app): no check."""
    if recorded is None:
        return None
    if cfg.default_list is None:
        return {**recorded, **cfg.own_sets} if cfg.own_sets else recorded
    listed = cfg.default_list
    return {listed.tools: ("server's default list", listed.surface_sha)}


def take_default_list(cfg: K2valConfig, select: str = "") -> DefaultList:
    """The default list of the server this config's trials reach, asked of the server itself, or
    with `select` its list under that ONEDATA_MCP_TOOLS. A writing tool that the guard has no rule
    for (`scoring.write_targets`) is refused: a write outside the trial's directory would not be
    seen. So is a preview tool, which the harness's own server lists only with the flag on
    (another checkout says itself what it lists)."""
    from benchmark.k2val import server_under_test as sut
    from benchmark.k2val.scoring import SPECIAL_WRITE_TOOLS, WRITE_TARGET_ARGS
    from onedata_mcp.token_policy import WRITE_TOOL_NAMES
    from onedata_mcp.tool_maturity import FLAG_GATED

    own = cfg.server is None
    if cfg.server is None:
        checkout, python = sut.REPO_ROOT, Path(sys.executable)
    else:
        sut.validate(cfg.server)
        checkout, python = cfg.server.checkout_path, cfg.server.python_path
        own = sut.checkout_facts(cfg.server).own
    notice, said = "", f"--offer {select or ALL}"
    if select:
        listing = sut.offline_listing(
            checkout, python, None, preview=False, protection=cfg.delete_protection, select=select
        )
        rows, sha = listing["rows"], listing["surface_sha"]
        notice = listing.get("notice", "")
    else:
        rows, sha = sut.offline_rows(
            checkout, python, None, preview=False, protection=cfg.delete_protection
        )
    names = frozenset(row["name"] for row in rows)
    if not names:
        raise ConfigError(f"{said}: the server lists no tool")
    if own and (preview := sorted(names & FLAG_GATED)):
        raise ConfigError(f"{said}: the server's default list holds preview tools: {preview}")
    guarded = {*WRITE_TARGET_ARGS, *SPECIAL_WRITE_TOOLS} & WRITE_TOOL_NAMES
    if unguarded := sorted({row["name"] for row in rows if _writes(row)} - guarded):
        raise ConfigError(
            f"{said}: the guard on writes outside a trial has no rule for {unguarded}"
        )
    return DefaultList(names, sha, tuple(rows), select, notice)


def with_own_sets(cfg: K2valConfig, scenarios: Iterable[Scenario]) -> K2valConfig:
    """The config with the surfaces of the tasks' own tool sets (design/53), as the server lists
    these tools now: they have no recorded hash, and a private task's never will. A tool's
    definition is the same in every set, so one listing gives them all."""
    from benchmark.k2val.mcp_http import shim

    tasks = [s for s in scenarios if s.task is not None]
    if cfg.default_list is not None or not tasks:
        return cfg
    listed = take_default_list(cfg)
    sets: dict[frozenset[str], tuple[str, str]] = {}
    for scenario in tasks:
        tools = tools_for(cfg, scenario)
        if lacking := sorted(tools - listed.tools):
            raise ConfigError(f"{scenario.id}: the server does not list {lacking} by default")
        rows = [row for row in listed.rows if row["name"] in tools]
        sets.setdefault(tools, (f"{scenario.id}'s own set", shim().rows_sha(rows)))
    return replace(cfg, own_sets=sets)


def held_surface(cfg: K2valConfig, tools: frozenset[str]) -> str:
    """The hash that a leg's own server is held to, where no recorded one is known to it."""
    if cfg.default_list is not None:
        return cfg.default_list.surface_sha
    return cfg.own_sets.get(tools, ("", ""))[1]


def _writes(row: Mapping[str, Any]) -> bool:
    """Annotated as a tool that may write (`destructiveHint` given, or not read-only)."""
    hints = row.get("annotations") or {}
    return hints.get("readOnlyHint") is False or "destructiveHint" in hints


def with_offer(cfg: K2valConfig, mode: str) -> K2valConfig:
    """The config with the run's mode applied (after `[server]`, whose list it is): `scenario`,
    `all`, or a selection as `offer_value` gives it."""
    if mode == SCENARIO:
        return replace(cfg, default_list=None)
    listed = take_default_list(cfg) if mode == ALL else take_default_list(cfg, mode)
    return replace(cfg, default_list=listed)


def refuse_scenarios(cfg: K2valConfig, scenarios: Iterable[Scenario]) -> str | None:
    """Why these scenarios cannot run on the default list, or None: one that exercises a tool the
    server does not list by default has nothing to exercise (`copy_file`'s, on a checkout from
    before 2026-12-26). A selection leaves tools out on purpose: none is refused then."""
    from benchmark.k2val.scenarios import TOOL_UNDER_TEST

    if cfg.default_list is None or cfg.default_list.select:
        return None
    lacking = {
        s.id: tool
        for s in scenarios
        if (tool := TOOL_UNDER_TEST.get(s.id)) and tool not in cfg.default_list.tools
    }
    if not lacking:
        return None
    named = ", ".join(f"{sid} ({tool})" for sid, tool in lacking.items())
    return f"--offer all: the server does not list by default the tool that is exercised by {named}"


def run_record(cfg: K2valConfig) -> dict[str, Any]:
    """What `run.json` says of it."""
    if cfg.default_list is None:
        return {"mode": SCENARIO}
    listed = cfg.default_list
    return {
        "mode": mode_of(cfg),
        "tools": sorted(listed.tools),
        "surface_sha": listed.surface_sha,
        "definition_chars": listed.definition_chars,
        **({"notice": listed.notice} if listed.notice else {}),
    }


def refuse_other_offer(run_dir: Path, meta: Mapping[str, Any], cfg: K2valConfig) -> str | None:
    """Why a resume may not go on, or None: the run offered its models other tools, so its
    trials would not be repetitions of one another. `meta`: the run's `run.json`."""
    mode = mode_of(cfg)
    ran = {recorded_mode(meta)} if meta else set()
    ran |= {
        recorded_mode(row)
        for row in read_trials(run_dir, all_records=True)
        if is_valid_outcome(row.get("outcome"))
    }
    if other := sorted(ran - {mode}):
        said = {
            SCENARIO: "each scenario's own tools (--offer scenario)",
            ALL: "the server's whole default list (--offer all)",
        }
        earlier_said, now_said = (said.get(m, f"--offer {m}") for m in (other[0], mode))
        return (
            f"--resume: {run_dir.name} offered {earlier_said}, and this pass would offer "
            f"{now_said}: start a new --run-id"
        )
    if cfg.default_list is not None and meta:
        earlier = set((meta.get("offer") or {}).get("tools") or ())
        if earlier != cfg.default_list.tools:
            changed = sorted(earlier ^ cfg.default_list.tools)
            return (
                f"--resume: the server's default list is not the one {run_dir.name} offered "
                f"(it differs in {changed}): start a new --run-id"
            )
    return None
