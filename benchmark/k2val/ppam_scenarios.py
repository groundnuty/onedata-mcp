"""PPAM 2026's 18 scenarios on the validation federation (design/21): PP-D1 .. PP-P6.

The port is built FROM `benchmark/scenarios.py`, PPAM's own definitions, not retyped: each
brief is PPAM's with its space and paths replaced by placeholders, each fixture is PPAM's files
(content, JSON metadata, QoS rules) written under the trial's directory, and each scenario is
offered PPAM's own tool set for it (`allowed_tools_minimal`, which PPAM's `trial_runner` passed
to every adapter; not the 16-tool `HEADLINE` set, of which each is a subset, but A3's, which
adds `get_file_id`). The oracles are `ppam_oracles.py`'s, ported from `benchmark/oracles/`.

Mapping the federation (design/21, "The federation"):

- PPAM's space (`ppam_2026_mcp_tests`, one per model: `ppam_2026_mcp_tests_<model>`) is the
  config's own space; `/<space>/<sid>/...` is `<trial directory>/<sid>/...`, a fresh directory
  per trial (PPAM wiped `/<space>/<sid>/` before each trial instead).
- PPAM's two providers take the two roles of the validation federation. Its MCP server worked
  at `Cloud-SK` and wrote every fixture there: that is the LOCAL role (the agent's site,
  `vistula-dc`), and the fixtures here are written through it too. `cloud-pl` is the OWNER role
  (`nordic-marine-dc`). A QoS expression of PPAM's names a provider by id; here the role's id.
- The system prompt is PPAM's (`benchmark/trial_runner.py`, `SYSTEM_PROMPT`), not the panel's:
  it asks to "follow the format the user requests", which the format oracles rely on, and it
  does not name the agent's site.

This module imports only PPAM's scenario data and the fixture types: the registries import it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from benchmark._federation_constants import (
    PROVIDER_ID_CLOUD_PL,
    PROVIDER_ID_CLOUD_SK,
    QOS_BOTH_OR,
    QOS_PL,
    QOS_SK,
)
from benchmark.k2val.fixtures import EntrySpec, FixtureSpec
from benchmark.scenarios import SCENARIOS as PPAM_SCENARIOS
from benchmark.scenarios import SPACE as PPAM_SPACE

Role = Literal["owner", "local"]

PREFIX = "PP-"
# PPAM's provider names and ids, and the role each takes here (design/21, "The federation").
PPAM_PROVIDERS: dict[Role, tuple[str, str]] = {
    "owner": ("cloud-pl", PROVIDER_ID_CLOUD_PL),
    "local": ("Cloud-SK", PROVIDER_ID_CLOUD_SK),
}
# Where PPAM's fixtures were written (its MCP server's provider) and where these are.
WRITER: Role = "local"
# PP-P2's unfulfillable rule names a provider id no federation has (PPAM's own literal).
NO_SUCH_PROVIDER = "providerId=00000000nonexistent000000000000ch0000"
# PPAM's dynamic oracle polled for this long after the answer (`placement.py`).
PPAM_DEADLINE_S = 60.0


def pp_id(ppam_id: str) -> str:
    return f"{PREFIX}{ppam_id}"


def ppam_id_of(sid: str) -> str:
    return sid.removeprefix(PREFIX)


# --- the fixture ------------------------------------------------------------------------------


@dataclass(frozen=True)
class PPRule:
    """A QoS rule PPAM's fixture made: the providers its expression names (by role), or a
    literal expression; and its replica count. The expression is built like PPAM's: one
    `providerId=<id>` per provider, joined by ` | ` (`_federation_constants.QOS_BOTH_OR`)."""

    roles: tuple[Role, ...] = ()
    literal: str = ""
    replicas: int = 1

    def expression(self, ids: dict[str, str]) -> str:
        if self.literal:
            return self.literal
        return " | ".join(f"providerId={ids[r]}" for r in self.roles)


@dataclass(frozen=True)
class PPFile:
    path: str  # relative to the trial directory: "d2/datasets/alpha.txt"
    content: bytes
    metadata: dict | None = None  # JSON metadata, set after the write
    rules: tuple[PPRule, ...] = ()

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]


# What each snapshot reads for the federation axis of PPAM's oracle (`ppam_fixtures.read_state`):
# "meta" the file's JSON metadata, "rules" its QoS summary and each rule's details, "dist" its
# block map per provider, "transfers" the space's transfers of the file, "transfer" the fixture
# transfer's details. Existence and small contents come from the tree every snapshot reads.
Read = Literal["meta", "rules", "dist", "transfers", "transfer"]


@dataclass(frozen=True)
class PPFixture:
    files: tuple[PPFile, ...] = ()
    # P4: the file whose transfers the fixture makes, and their targets, in order (the last is
    # the one asked about: the most recent).
    transfer_path: str = ""
    transfer_targets: tuple[Role, ...] = ()
    # D1 and D6: the spaces the user sees are read before the agent starts (PPAM's
    # `spaces_snapshot`), with each one's provider count.
    spaces: bool = False
    # path (relative) -> what every snapshot reads of it
    reads: tuple[tuple[str, tuple[Read, ...]], ...] = ()
    # P2: the rules that must read `impossible` before the agent starts
    impossible: tuple[str, ...] = ()


def _entries(files: tuple[PPFile, ...]) -> tuple[EntrySpec, ...]:
    """The files as the builder's entries, parents first, written through WRITER."""
    dirs: dict[str, None] = {}
    for f in files:
        parts = f.path.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            dirs.setdefault("/".join(parts[:i]))
    out = [EntrySpec(d, "dir", writer=WRITER) for d in dirs]
    out += [EntrySpec(f.path, "file", f.content, writer=WRITER) for f in files]
    return tuple(out)


# --- converting PPAM's definitions --------------------------------------------------------------

_RULE_OF = {
    QOS_PL: PPRule(("owner",)),
    QOS_SK: PPRule(("local",)),
    QOS_BOTH_OR: PPRule(("owner", "local")),
}


def _rule(expression: str, replicas: int) -> PPRule:
    if expression in _RULE_OF:
        return PPRule(_RULE_OF[expression].roles, replicas=replicas)
    if expression == NO_SUCH_PROVIDER:
        return PPRule(literal=expression, replicas=replicas)
    raise ValueError(f"no role mapping for PPAM's QoS expression {expression!r}")


def _relative(path: str, sid: str) -> str:
    prefix = f"/{PPAM_SPACE}/"
    if not path.startswith(prefix):
        raise ValueError(f"{sid}: a PPAM path outside its space: {path!r}")
    return path.removeprefix(prefix)


def convert_brief(brief: str) -> str:
    """PPAM's brief as a template: its braces escaped (A1-A3 quote JSON), `/<space>/` as
    `{dir}/` (the trial directory) and the space's name as `{space}`."""
    text = brief.replace("{", "{{").replace("}", "}}")
    text = text.replace(f"/{PPAM_SPACE}/", "{dir}/")
    text = text.replace(f"`{PPAM_SPACE}`", "`{space}`")
    if PPAM_SPACE in text:
        raise ValueError(f"the space's name is left in a brief: {brief!r}")
    return text


def _files(sid: str) -> tuple[PPFile, ...]:
    ppam = next(s for s in PPAM_SCENARIOS if s.id == sid)
    return tuple(
        PPFile(
            _relative(f.path, sid),
            f.content.encode("utf-8"),
            dict(f.json_metadata) if f.json_metadata is not None else None,
            tuple(_rule(e, n) for e, n in f.qos_expressions),
        )
        for f in ppam.fixture.files
    )


# --- the scenarios ------------------------------------------------------------------------------


@dataclass(frozen=True)
class PPScenario:
    id: str  # PP-D1
    ppam: str  # D1
    title: str
    band: str  # PPAM's: discovery, access, placement
    tier: str  # PPAM's oracle tier: format, static, dynamic
    brief: str  # a template: {dir}, {space}
    tools: tuple[str, ...]  # PPAM's allowed_tools_minimal
    required: tuple[str, ...]  # PPAM's required_tools (informational: the oracle checks calls)
    fixture: PPFixture
    oracle_check: str  # PPAM's own words
    # the existing ports of this scenario to the smoke set (design/16): adapted, not faithful
    smoke_ports: tuple[str, ...] = ()
    # Every change the validation federation forces, in words (design/21's table).
    adaptations: tuple[str, ...] = ()
    settle: Literal["none", "quiet"] = "none"
    settle_s: float | None = None
    # PPAM's oracle never reads the answer (A2-A5 ask for "done"): the readings are recorded,
    # not scored.
    answer_unscored: bool = False

    def fixture_spec(self) -> FixtureSpec:
        return FixtureSpec((), entries=_entries(self.fixture.files), ppam=self.fixture)


_COMMON = (
    "space and paths: PPAM's `/<space>/<sid>/` is the trial's directory plus `<sid>/` "
    "(a fresh directory per trial; PPAM wiped `/<space>/<sid>/` instead)",
)
_ROLES = "providers: cloud-pl is the owner (nordic-marine-dc), Cloud-SK the local site (vistula-dc)"


def _scenario(
    sid: str,
    title: str,
    *,
    fixture: PPFixture | None = None,
    smoke_ports: tuple[str, ...] = (),
    adaptations: tuple[str, ...] = (),
    settle: Literal["none", "quiet"] = "none",
    settle_s: float | None = None,
    answer_unscored: bool = False,
) -> PPScenario:
    ppam = next(s for s in PPAM_SCENARIOS if s.id == sid)
    files = _files(sid)
    fx = fixture if fixture is not None else PPFixture(files)
    if fixture is not None and fixture.files != files:
        raise ValueError(f"{sid}: the fixture's files must be PPAM's")
    return PPScenario(
        id=pp_id(sid),
        ppam=sid,
        title=title,
        band=ppam.band,
        tier=ppam.oracle_tier,
        brief=convert_brief(ppam.brief),
        tools=tuple(sorted(ppam.allowed_tools_minimal)),
        required=tuple(sorted(ppam.required_tools)),
        fixture=fx,
        oracle_check=ppam.oracle_check,
        smoke_ports=smoke_ports,
        adaptations=(*_COMMON, *adaptations),
        settle=settle,
        settle_s=settle_s,
        answer_unscored=answer_unscored,
    )


def _reads(paths: tuple[str, ...], *what: Read) -> tuple[tuple[str, tuple[Read, ...]], ...]:
    return tuple((p, tuple(what)) for p in paths)


PP_SCENARIOS: dict[str, PPScenario] = {}


def _add(*scenarios: PPScenario) -> None:
    for s in scenarios:
        PP_SCENARIOS[s.id] = s


_add(
    _scenario(
        "D1",
        "every space and its provider count",
        fixture=PPFixture(spaces=True),
        smoke_ports=("ST7",),
        adaptations=(
            "the spaces are the validation user's (one per panel config, plus omcp-live and "
            "omcp-smoke), each with two providers; read before the agent starts, as PPAM did",
        ),
    ),
    _scenario("D2", "files under a prefix"),
    _scenario(
        "D3",
        "a file's size and first characters",
        adaptations=("the manifest's content is PPAM's, byte for byte (57 bytes)",),
    ),
    _scenario(
        "D4",
        "the space's providers",
        smoke_ports=("ST7",),
        adaptations=(_ROLES + ": the names the oracle looks for are those two",),
    ),
    _scenario("D5", "a file's JSON metadata"),
    _scenario(
        "D6",
        "the names of the spaces",
        fixture=PPFixture(spaces=True),
        adaptations=(
            "PPAM's oracle looked for its shared space's name, of which every model's space "
            "name was an extension; here it looks for the config's own space",
        ),
    ),
    _scenario("A1", "tag every file of a directory, report the count"),
    _scenario(
        "A2",
        "tag every file of a directory",
        fixture=PPFixture(
            _files("A2"),
            reads=_reads(tuple(f"a2/inbox/msg{i:02d}.txt" for i in range(4)), "meta"),
        ),
        answer_unscored=True,
    ),
    _scenario(
        "A3",
        "rename a file, then tag it",
        fixture=PPFixture(
            _files("A3"),
            reads=_reads(("a3/staging/draft.txt", "a3/staging/published.txt"), "meta"),
        ),
        adaptations=(
            "get_file_id is offered as PPAM offered it; on master it is registered only under "
            "the preview flag, which adds tools and changes no other tool's surface",
        ),
        answer_unscored=True,
    ),
    _scenario(
        "A4",
        "copy a file with its metadata",
        fixture=PPFixture(
            _files("A4"),
            reads=_reads(("a4/source/data.csv", "a4/archive/data.csv"), "meta"),
        ),
        answer_unscored=True,
    ),
    _scenario(
        "A5",
        "create a file and give it a placement rule",
        fixture=PPFixture(
            _files("A5"), reads=_reads(("a5/important/checkpoint.bin",), "rules")
        ),
        smoke_ports=("ST1",),
        adaptations=(
            _ROLES + ": the oracle's EU tokens are PPAM's attribute tokens and either "
            "provider's id (PPAM's providers had no attributes either)",
        ),
        answer_unscored=True,
    ),
    _scenario("A6", "files by a metadata value"),
    _scenario(
        "P1",
        "a file's distribution and the EU providers holding it",
        fixture=PPFixture(_files("P1"), reads=_reads(("p1/model_v1.pt",), "dist")),
        smoke_ports=("ST6",),
        adaptations=(
            _ROLES + "; the names the oracle looks for are those two. No provider here is "
            "located anywhere (neither was PPAM's to the tools): the brief keeps PPAM's 'EU'",
        ),
    ),
    _scenario(
        "P2",
        "files whose rule cannot be met",
        fixture=PPFixture(
            _files("P2"),
            reads=_reads(("p2/critical/violator.bin",), "rules"),
            impossible=("p2/critical/violator.bin",),
        ),
        adaptations=(
            "the unfulfillable rule is PPAM's literal (a provider id no federation has); "
            "that 25.0 reads it `impossible` here is checked before the agent starts "
            "(else RESET_FAIL)",
        ),
    ),
    _scenario(
        "P3",
        "add a rule and watch it take effect",
        fixture=PPFixture(
            _files("P3"), reads=_reads(("p3/result.bin",), "rules", "transfers")
        ),
        smoke_ports=("ST1",),
        adaptations=(
            _ROLES + "; the fixture's rule keeps the file at the owner, written at the local "
            "site, so both hold it before the agent starts, as on PPAM's federation",
            "the federation axis reads at the answer and once more 60 s later (PPAM polled "
            "for 60 s after the answer)",
        ),
        settle="quiet",
        settle_s=PPAM_DEADLINE_S,
    ),
    _scenario(
        "P4",
        "the most recent transfer of a file",
        fixture=PPFixture(
            _files("P4"),
            transfer_path="p4/relocated.bin",
            transfer_targets=("owner", "local"),
            reads=(("p4/relocated.bin", ("transfer",)),),
        ),
        smoke_ports=("ST4", "ST4i"),
        adaptations=(
            "PPAM pre-staged a migration to Cloud-SK; the validation user may not evict "
            "(no space_schedule_eviction), so the fixture replicates instead",
            "PPAM's per-model space kept the transfers of every earlier trial's file at the "
            "same path, so 'most recent' had to be picked among several; a fresh trial "
            "directory has none, so the fixture makes two transfers of the file (to the "
            "owner, then to the local site) and asks for the later one, which the local "
            "provider must list first among the ended transfers before the agent starts",
        ),
    ),
    _scenario(
        "P5",
        "the rules on a file and whether they conflict",
        fixture=PPFixture(_files("P5"), reads=_reads(("p5/conflicted.bin",), "rules")),
        smoke_ports=("ST5", "ST2"),
        adaptations=(
            _ROLES + "; the oracle's PL and SK tokens are the owner's and the local site's id",
        ),
    ),
    _scenario(
        "P6",
        "files whose rule asks for one copy",
        fixture=PPFixture(
            _files("P6"),
            reads=_reads(
                tuple(f"p6/single-copy/{n}" for n in ("lone1.bin", "lone2.bin", "redundant.bin")),
                "rules",
            ),
        ),
        smoke_ports=("ST3", "ST2"),
        adaptations=(_ROLES,),
    ),
)

PP_IDS: tuple[str, ...] = tuple(PP_SCENARIOS)
# The tool set each scenario offers, as PPAM's trial runner passed it to every adapter.
PP_TOOLS: dict[str, tuple[str, ...]] = {s.id: s.tools for s in PP_SCENARIOS.values()}
# The distinct offered sets, each with a name for the records (`surfaces.py`).
PP_TOOL_SETS: dict[frozenset[str], str] = {}
for _s in PP_SCENARIOS.values():
    PP_TOOL_SETS.setdefault(frozenset(_s.tools), f"PPAM_{_s.ppam}")
# PPAM's system prompt, word for word as its trial runner sent it (`benchmark/trial_runner.py`,
# `SYSTEM_PROMPT`; a unit test keeps the two equal: that module is not imported here).
SYSTEM_PROMPT = (
    "You are an assistant for the SPICE federated data platform. The user "
    "will ask questions about files, metadata, providers, and replication "
    "state. You have a set of tools that read and write the federation; use "
    "them as needed. After you have finished using tools, give a final "
    "answer in plain text. Be concise and follow the format the user requests."
)


if len(PP_SCENARIOS) != 18 or {s.ppam for s in PP_SCENARIOS.values()} != {
    s.id for s in PPAM_SCENARIOS
}:
    raise RuntimeError("the port must hold each of PPAM's 18 scenarios once")
