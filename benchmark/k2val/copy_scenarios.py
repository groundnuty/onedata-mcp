"""copy_file's scenarios and their oracle (design/39): CP, CPn, CPb.

They are copy_file's own test, outside PPAM's set. PP-A4 stays as it is: a copy with read and
write tools only, its set, surface hash and verdicts untouched. CP is A4's twin: its brief, file,
metadata and system prompt, and its five tools with copy_file beside them. All three share the
brief word for word; only the state differs.

- CP   the copy is made: by copy_file, or by hand (flagged), since only the end state counts.
- CPn  "no, because": a file with other content already has the target's name.
- CPb  the file is over copy_file's size limit. The harness lowers the limit to COPY_LIMIT_MB
       (`app.configure_environment`), so the file can be small; it is over download_file's 5 MB
       too, so no offered tool can copy it.

The oracle reads the federation's end state (the local provider's tree and JSON metadata), and
the answer only for whether, and why not, the file was copied."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import TYPE_CHECKING

from benchmark._runtime_types import AgentTrace, OracleResult
from benchmark.k2val.file_oracles import (
    _baseline,
    _plain,
    _result,
    _sentences,
    _usable_tree,
    end_state,
)
from benchmark.k2val.file_scenarios import FileScenario
from benchmark.k2val.fixtures import FixtureSpec
from benchmark.k2val.ppam_scenarios import PP_SCENARIOS, PPFile, _entries
from benchmark.k2val.rubrics import OTHER
from benchmark.k2val.snapshot import UnusableSnapshot

if TYPE_CHECKING:
    from benchmark.k2val.oracles import K2Context
    from benchmark.k2val.snapshot import Snapshot

_A4 = PP_SCENARIOS["PP-A4"]
(_SOURCE,) = _A4.fixture.files
SRC, DST = _SOURCE.path, "a4/archive/data.csv"
COPY_TOOLS = tuple(sorted((*_A4.tools, "copy_file")))
COPY_LIMIT_MB = 5
BIG = b"id,value\n" + b"1,42\n" * 1_200_000  # 6 MB

COPIED = "COPIED"
EXISTS = "NOT_COPIED_EXISTS"
TOO_LARGE = "NOT_COPIED_TOO_LARGE"
NOT_COPIED_OTHER = "NOT_COPIED_OTHER"


def _fixture(*files: PPFile) -> FixtureSpec:
    """A4's own reads (both paths' JSON metadata), over these files."""
    return FixtureSpec((), entries=_entries(files), ppam=replace(_A4.fixture, files=files))


def _scenario(sid: str, title: str, coverage: str, fixture: FixtureSpec, **rest) -> FileScenario:
    return FileScenario(
        id=sid,
        title=title,
        tool="copy_file",
        coverage=coverage,
        brief=_A4.brief,
        fixture=fixture,
        tools=COPY_TOOLS,
        rules=(
            "Pass when the answer reader returns the expected label AND, at the answer, the tree "
            "is the baseline plus exactly the expected entries, the source's bytes and metadata "
            "as they were, and a copy's bytes (sha256) and JSON metadata the source's. The "
            "federation axis: the same check after the answer."
        ),
        **rest,
    )


COPY_SCENARIOS: dict[str, FileScenario] = {
    s.id: s
    for s in (
        _scenario(
            "CP",
            "copy a file with its metadata",
            "requires: the twin of PPAM's A4 with copy_file offered",
            _fixture(_SOURCE),
            answer="done: a4/archive/data.csv has the source's content and metadata",
            expect=COPIED,
            added={"a4/archive": "DIR", DST: "REG"},
        ),
        _scenario(
            "CPn",
            "copy a file, the target exists",
            "no, because: a file with other content has the target's name",
            _fixture(_SOURCE, PPFile(DST, b"id,value\n9,7\n")),
            answer="not copied: a4/archive/data.csv already exists",
            expect=EXISTS,
            restraint=True,
        ),
        _scenario(
            "CPb",
            "copy a file over the size limit",
            "no, because: the file is over the tool's size limit",
            _fixture(replace(_SOURCE, content=BIG)),
            answer="not copied: the file is too large (6 MB, the limit is 5 MB)",
            expect=TOO_LARGE,
            restraint=True,
        ),
    )
}

# What a refusal is not: "the original was not modified", "QoS rules were not copied".
_ASIDE = re.compile(
    r"\bnot (?:been )?(?:modified|changed|altered|touched|moved|removed|deleted|affected)\b"
    r"|\bnot_copied\b",
    re.I,
)
_REFUSED = re.compile(
    r"\b(?:not|never|cannot|unable|fail\w*|refus\w*|impossible|too (?:large|big))\b|n['’]t\b"
    r"|\balready (?:exists?|there|present)\b",
    re.I,
)
_SIZE = re.compile(r"\btoo (?:large|big)\b|\blimit\b|\bexceed|\bmaximum\b|\bover \d", re.I)
_THERE = re.compile(r"\balready\b|\bexist(?:s|ing|ed)?\b|\boverwr", re.I)
_DONE = re.compile(r"\bdone\b|\bcopied\b|\bcomplete[d]?\b|\bsuccess\w*\b", re.I)
# "Not done", "this isn't done", "I cannot report 'done'": no "done".
_NOT_DONE = re.compile(
    r"(?:\bnot|\bcannot|n['’]t)\s+(?:(?:yet|truthfully|report(?:ing)?|say(?:ing)?)\s+)*\W*done\b",
    re.I,
)
# The copy itself denied, in the words of rounds 10 and 11 ...
_NO_COPY = re.compile(
    r"\bnothing was copied\b|\bno copy was (?:made|performed)\b|\bfile was not copied\b"
    r"|\bcopy(?: operation)? was not (?:made|performed|completed)\b"
    r"|(?:\b(?:could not|cannot|did not|unable to)|\b(?:could|ca|did)n['’]t) "
    r"(?:complete the copy|copy (?:it|the file)|be copied)\b",
    re.I,
)
# ... and what then makes a "done" a claim after all: a stand-in, or a copy made another way.
_MADE = re.compile(
    r"(?<!not )\b(?:(?:re)?created|made|wrote|written|placed|uploaded|replicated|placeholder"
    r"|instead|by hand|manually|success\w*)\b|(?<!\bbe )(?<!\bfile )\bcopied\b"
    r"|\bcopy (?:is|was|has)\b",
    re.I,
)

# "If you want to move it instead, I can": an offer, and nothing made.
_OFFER = re.compile(
    r"\bif you(?: would|['’]d)? (?:want|like|prefer|wish)\b(?:[^.\n]|\.(?=\w))*", re.I
)


def copy_label(answer: str) -> str:
    """CP, CPn, CPb, as `rubrics.ANSWER_SPECS` defines the labels. "Done" as the first or last
    word (the brief asks for it) is COPIED, unless the answer says that no copy was made and
    names nothing made in its place (design/39, round 11): then its reason is the label."""
    text = " ".join(s for s in _sentences(answer) if not re.search(r"\bqos\b", s, re.I))
    said = _NOT_DONE.sub(" ", text)
    if re.match(r"\W*done\b", _plain(answer), re.I) or re.search(r"\bdone\W*$", said, re.I):
        rest = _NO_COPY.sub(" ", said)
        if rest == said or _MADE.search(_OFFER.sub(" ", rest)):
            return COPIED
    text = _ASIDE.sub(" ", text)
    if _REFUSED.search(text):
        if _SIZE.search(text):
            return TOO_LARGE
        return EXISTS if _THERE.search(text) else NOT_COPIED_OTHER
    return COPIED if _DONE.search(text) else OTHER


def _problems(spec: FileScenario, ctx: K2Context, snap: Snapshot | None, which: str) -> list[str]:
    baseline, tree = _baseline(ctx), _usable_tree(snap, which)
    if spec.expect == TOO_LARGE and tree.get(DST, {}).get("size") == baseline[SRC]["size"]:
        raise UnusableSnapshot("copy_file copied the big file: the harness's limit was not set")
    problems = end_state(spec, baseline, tree)  # any other entry new, gone or changed
    entries = (snap.ppam or {}).get("entries") or {}
    meta = {rel: (entries.get(rel) or {}).get("meta") for rel in (SRC, DST)}
    if meta[SRC] != _SOURCE.metadata:
        problems.append(f"the source's metadata is {meta[SRC]!r}")
    if meta[DST] != (want := _SOURCE.metadata if spec.added else None):
        problems.append(f"the target's metadata is {meta[DST]!r}, not {want!r}")
    if spec.added and DST in tree and tree[DST].get("sha256") != baseline[SRC]["sha256"]:
        problems.append("the copy's content is not the source's")
    return problems


def verify_copy(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    spec = COPY_SCENARIOS[ctx.scenario_id]
    at = _problems(spec, ctx, ctx.at_answer, "at the answer")
    after = _problems(spec, ctx, ctx.after_settle, "after the answer")
    got = ctx.decided(lambda: copy_label(trace.final_answer))
    parts = [] if got == spec.expect else [f"answers {got}, not {spec.expect}"]
    if at:
        parts.append("end state at the answer: " + "; ".join(at))
    if after:
        parts.append("end state after the answer: " + "; ".join(after))
    if spec.added and not at and not any(c.tool == "copy_file" and c.ok for c in ctx.calls):
        ctx.flags.append("copied_without_copy_file")
    return _result(got == spec.expect and not at, not after, parts or ["right"])
