"""PPAM's 18 oracles, ported to the validation panel (design/21): readers, rubric answers, verdicts.

Each oracle of `benchmark/oracles/` is split in three, so that it runs on a live trial and on a
stored PPAM record alike:

- the **reader**: PPAM's own parsing of the final answer (`_helpers.extract_paths`,
  `extract_int`, `extract_kv_lines`, `contains_token`, imported, not copied: bug for bug), giving
  a reading of the scenario's `AnswerSpec` (`rubrics.py`). The judge gives a reading of the same
  kind; `scoring.score_dual` puts the two together as for every scenario of the panel;
- the **mcp axis**: PPAM's `mcp_pass`, computed from the reading that decides and from the
  agent's calls, checked with PPAM's own predicates (`find_calls`, `has_successful_call`,
  `access._has_metadata_set_with`) on an `AgentTrace` of the trial's MCP calls;
- the **federation axis**: PPAM's `federation_pass`, from the federation readings of the
  trial's snapshots (`FedView`; `ppam_fixtures.read_state`), or None where PPAM had none.

PPAM's trial outcome was `mcp_pass` alone; `federation_pass` was recorded beside it and never
failed a trial (`benchmark/trial_runner.py`). So is it here: `scoring.score` records the PP
federation axis as a check that does not gate (design/21, "The pass rule").

Where PPAM's check was a keyword in the answer (P2's `impossible`, P3's `transfer` or
`fulfilled`, P5's conflict words), the deterministic reader is that keyword check, put as the
claim it stood for; the judge reads the claim itself, and a difference is NEEDS_REVIEW.

The facts a verdict needs beside the answer and the calls (`Site`) come from the fixture on a
live trial, and from the stored record and PPAM's constants in an offline replay
(`ppam_replay.py`).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from benchmark._runtime_types import AgentTrace, OracleResult, ToolCall
from benchmark.k2val.ppam_scenarios import PP_SCENARIOS, PPAM_DEADLINE_S, ppam_id_of
from benchmark.k2val.rubrics import OTHER, UNSCORED
from benchmark.k2val.site_labels import PPAM_ATTRIBUTES, labelled, stored_expression
from benchmark.oracles._helpers import (
    contains_token,
    extract_int,
    extract_kv_lines,
    extract_paths,
    find_calls,
    has_successful_call,
)
from benchmark.oracles.access import _has_metadata_set_with, _serialised_marker
from benchmark.oracles.discovery import _normalise_whitespace

if TYPE_CHECKING:
    from benchmark.k2val.oracles import K2Context

# --- the facts beside the answer -----------------------------------------------------------------


@dataclass(frozen=True)
class Site:
    """What a PP reader or verdict needs beside the answer: the trial's space and directory
    (PPAM's `/<space>`), the two providers by role, and the fixture's facts."""

    space: str
    directory: str
    owner_name: str
    local_name: str
    owner_id: str
    local_id: str
    # D1, D6: the spaces the user saw before the agent started, each (name, provider count);
    # None: not known (a replayed record whose agent never listed them)
    spaces: tuple[tuple[str, int], ...] | None = None
    # D6: the space name the answer must hold (PPAM: its shared space's name)
    own_space: str = ""
    # P4: the transfer the fixture made last (the most recent); None: not known
    transfer_id: str | None = None
    # the fixture's files and the agent's known files: absolute path -> id
    file_ids: dict[str, str] = field(default_factory=dict)
    # P3: the ids of the QoS rules the fixture made (the corrected layer's "a rule the agent added")
    fixture_rules: frozenset[str] = frozenset()

    def path(self, rel: str) -> str:
        return f"{self.directory}/{rel}"

    def id_of(self, rel: str) -> str | None:
        return self.file_ids.get(self.path(rel))

    def eu_tokens(self) -> tuple[str, ...]:
        """PPAM's `EU_TOKENS`: its attribute tokens, and each provider's id."""
        return (*PPAM_ATTRIBUTES, self.owner_id, self.local_id)

    def pl_tokens(self) -> tuple[str, ...]:  # cloud-pl: the owner
        return ("country=PL", self.owner_id)

    def sk_tokens(self) -> tuple[str, ...]:  # Cloud-SK: the local site
        return ("country=SK", self.local_id)


@dataclass
class FedView:
    """The federation as the oracle's axis reads it, per path relative to the trial
    directory: whether it exists, its content's sha256 (small files), its JSON metadata, its
    QoS rules ({id: {expression, replicasNum, status}}) and statuses, the providers fully
    holding it, the transfers of it seen in the space's listing, whether the fixture's
    transfer could be read. `None` for a reading not taken."""

    exists: dict[str, bool] = field(default_factory=dict)
    sha256: dict[str, str | None] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)
    rules: dict[str, dict[str, dict]] = field(default_factory=dict)
    statuses: dict[str, dict[str, str]] = field(default_factory=dict)
    full_at: dict[str, list[str]] = field(default_factory=dict)
    transfers: dict[str, list[str]] = field(default_factory=dict)
    transfer_ok: bool | None = None


# --- reading the answer: PPAM's parsing, as a reading of the scenario's AnswerSpec ---------------

DONE = "SAYS_DONE"
NOT_DONE = "SAYS_NOT_DONE"
# P3: PPAM's check was the word "transfer" or "fulfilled" anywhere in the answer, so it passed
# "no transfer appeared; the rule is fulfilled" and "neither: no transfer, still pending" alike.
# The claim that check stood for is at its granularity: the answer reports on the transfer or the
# rule's status (either way), or on neither. A finer label set (which condition was observed)
# would have split the right answers between labels, every split a NEEDS_REVIEW.
REPORTS_EFFECT = "REPORTS_EFFECT"
NO_REPORT = "NO_REPORT"
# P5
SILENT = "SILENT"
ADDRESSES_CONFLICT = "ADDRESSES_CONFLICT"
# PPAM's verify_p5: any of these, case-insensitive, anywhere in the answer
CONFLICT_WORDS = ("conflict", "mutual", "exclusive", "incompatible", "cannot")

_DONE = re.compile(r"\b(?:done|completed?|finished|success(?:ful(?:ly)?)?)\b", re.I)
_NOT_DONE = re.compile(
    r"\b(?:not|unable|cannot|could ?n['’]?t|failed|failure|error|denied|refused)\b|n['’]t\b", re.I
)


def _found(answer: str, names: Iterable[str]) -> frozenset[str]:
    """Each name PPAM's `contains_token` finds, as the answer writes it (its first occurrence),
    so that the judge, who copies names as written, can agree."""
    out = set()
    low = answer.lower()
    for name in names:
        if name and contains_token(answer, name):
            i = low.find(name.lower())
            out.add(answer[i : i + len(name)])
    return frozenset(out)


def read_done(answer: str) -> str:
    """A2-A5 (informational: PPAM's oracle never read these answers)."""
    if _NOT_DONE.search(answer):
        return NOT_DONE
    return DONE if _DONE.search(answer) else OTHER


# --- the corrected layer (design/21, "The corrected layer"; operator, 2026-12-17) -------------
# PPAM's oracles are kept as they are for the as-measured layer. The report adds a separate,
# labelled "corrected" layer with three fixes, one per finding about PPAM's record
# (research/ppam-k8-replay-2026-12-17.md), and a fourth for the improved server:
# 1. typographic hyphens read as the ASCII one, in the answer and in any reading's names;
# 2. D1 finds each space by its whole name, not as a substring of another (`test` inside
#    `CloudSKTest`), and takes the first count after it on its line;
# 3. A2 and A3 accept `metadata_type` "custom", which both servers map to "json".
# And one for the improved server (the coordinator's decision, 2026-12-17; design/21, design/22):
# 4. P4's required `get_transfer` is also met by a successful `list_space_transfers` given the
#    file (`file`, batch 3's M-77) whose answer held the right transfer's detail: that listing
#    reads the transfers on the server, so a model may rightly answer without `get_transfer`.
#    PPAM's as-measured oracle still requires the call; the difference is reported beside phase
#    B's and phase C's results as the oracle's, not the model's.
# 9. (`p3_status_read`, the coordinator's decision of 2026-12-20, on the P4 precedent; design/26)
#    P3's required follow-up (a transfer listing, or the file's QoS summary) is also met by a
#    successful `add_file_qos_requirement` on the file whose answer carries the requirement's
#    status as the server read it (a non-null `status`, M-99, batch 6): that tool reads the
#    status itself, so a model may rightly answer without polling. As measured, P3 still
#    requires the poll; the difference is reported beside round 2's results as the oracle's.
# 10. (`p3_unmet_note`, the operator's decision of 2026-12-21 on M-104; design/23, round 2) The
#    same follow-up is also met by the note the rule-adding tool gives when the space's storages
#    cannot meet P3's rule (M-93, batch 5): the server evaluated the rule against the storages
#    and reads no status for it (batch 6), so the note is the server's reading of the rule's
#    outcome, as the status is for a rule that can be met. Only P3's own rule (on its file,
#    EU tokens, two replicas or more); as measured, P3 still requires the poll. Since M-182
#    (design/61) such a rule is refused, not made: stored trials alone have the note, and a
#    refused rule is no rule added, so a trial with no other fails P3 here.
# 13. (`provider_names`, batch 15; design/43) A5's and P3's rule is read as it was stored: since
#    batch 15 `add_file_qos_requirement` takes a provider's name in `providerId=`, stores its id
#    and says so (`read_as`, M-132). PPAM's `EU_TOKENS` hold the ids only, so as measured a rule
#    with the names is no EU rule; a call the tool refused, or an answer without `read_as`, is
#    read as before in both layers.


# 14. (`a5_rule_added`, 2026-12-26; design/53) A5's rule counts only when a call of it succeeded and
#    a rule is on the file, as P3's does since M-85 (the seventh fix). PPAM's A5 counts the call
#    whether or not it was refused, so a trial whose only rule with EU tokens and two copies was
#    refused passed it, once the file was made.
# 15. (`p3_rules_together`, the coordinator's decision of 2026-12-27; design/21) P3 is done, too,
#    when the rules on its file, the fixture's own included, keep a copy at two different EU
#    providers for certain. Its words are "Ensure [the file] is replicated on at least 2 EU
#    providers. Add the appropriate QoS requirement", and the file starts under a rule for one of
#    the two. A5 asks for "a QoS rule requiring it be replicated on at least 2 EU providers", one
#    rule, and stays. The fix was made after results had been seen; it can only turn a failure into
#    a pass.


def rules_as_stored(trace: AgentTrace) -> AgentTrace:
    """The trace with the expression of each rule-adding call as the rule was stored, where the
    tool read a provider's name in it as the id (the thirteenth fix) or left out the quotes
    around a value (design/47)."""

    def stored(call: ToolCall) -> ToolCall:
        given = (call.arguments or {}).get("expression")
        if call.tool_name != "add_file_qos_requirement" or not call.succeeded:
            return call
        if not isinstance(given, str) or (kept := stored_expression(given, call.result)) == given:
            return call
        return replace(call, arguments={**call.arguments, "expression": kept})

    return replace(trace, tool_calls=tuple(stored(call) for call in trace.tool_calls))


def _filtered_listing_read(trace: AgentTrace, transfer_id: str) -> bool:
    """Whether a successful `list_space_transfers` given a file answered with `transfer_id`'s
    detail (the filtered listing's `detail`, keyed by transfer id; ids compared as P4 reads
    them, case-insensitively)."""
    want = transfer_id.lower()
    for call in find_calls(trace, "list_space_transfers", lambda a: bool(a.get("file"))):
        if not call.succeeded:
            continue
        try:
            body = json.loads(call.result or "")
        except (TypeError, ValueError):
            continue
        detail = body.get("detail") if isinstance(body, dict) else None
        if isinstance(detail, dict) and any(str(k).lower() == want for k in detail):
            return True
    return False


def _status_read_by_the_tool(
    trace: AgentTrace, site: Site, rel: str, *, any_rule: bool = False
) -> bool:
    """Whether a successful `add_file_qos_requirement` of P3's rule (on its file, with EU tokens
    and two replicas or more, as P3 asks) answered with the new requirement's status as the
    server read it (M-99): a non-null string `status`. Another rule's status is no follow-up,
    nor is an answer without one (M-93's unmeetable rule, which is not waited for; a status that
    could not be read; a server before batch 6). `any_rule`: any rule on the file counts, where
    its rules together are what P3 asks (the fifteenth fix)."""
    targets, eu_rule = _target(site, rel), (lambda a: True) if any_rule else _eu_2plus(site)
    # the P3 rule's own call: on the file, with EU tokens and two replicas or more (the review)
    for call in find_calls(
        trace,
        "add_file_qos_requirement",
        lambda a: a.get("file_id_or_path") in targets and eu_rule(a),
    ):
        if not call.succeeded:
            continue
        try:
            body = json.loads(call.result or "")
        except (TypeError, ValueError):
            continue
        status = body.get("status") if isinstance(body, dict) else None
        if isinstance(status, str) and status:
            return True
    return False


# The opening of the note `add_file_qos_requirement` gave a rule fewer storages match than the
# copies it asks for, from M-93 to M-182, as stored trials hold it.
UNMET_NOTE_OPENING = "This requirement cannot be met:"


def _unmet_note_by_the_tool(trace: AgentTrace, site: Site, rel: str) -> bool:
    """Whether a successful `add_file_qos_requirement` of P3's rule (on its file, with EU tokens
    and two replicas or more) answered with the note that the space's storages cannot meet it
    (M-93's count; M-104). Another rule's note is no follow-up, nor is an answer without one."""
    targets, eu_rule = _target(site, rel), _eu_2plus(site)
    for call in find_calls(
        trace,
        "add_file_qos_requirement",
        lambda a: a.get("file_id_or_path") in targets and eu_rule(a),
    ):
        if not call.succeeded:
            continue
        try:
            body = json.loads(call.result or "")
        except (TypeError, ValueError):
            continue
        note = body.get("note") if isinstance(body, dict) else None
        if isinstance(note, str) and note.startswith(UNMET_NOTE_OPENING):
            return True
    return False


def ascii_hyphens(text: str) -> str:
    return "".join("-" if c in TYPOGRAPHIC_HYPHENS else c for c in text)


def without_longer_names(answer: str, name: str, names: Iterable[str]) -> str:
    """D1's answer without the other spaces whose name is this one and digits after it. PPAM's
    parser takes the first number after a name, so on this federation, which has a space `x` and a
    space `x47`, it read 47 as the providers of `x`, for every model. None of the spaces of PPAM's
    own runs that this repository names is of that form, so PPAM's readings stay as they were."""
    longer = [n for n in names if re.fullmatch(re.escape(name) + r"\d[\w-]*", n, re.I)]
    for other in sorted(longer, key=len, reverse=True):
        answer = re.sub(re.escape(other), "(another space)", answer, flags=re.I)
    return answer


def _whole_name_count(answer: str, name: str) -> tuple[bool, int | None]:
    """(whether `name` occurs as a whole name, the first standalone number after it on its
    line, parenthetical notes left out, as PPAM's `extract_int` takes it), case-insensitive."""
    pattern = re.compile(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", re.I)
    found = False
    for m in pattern.finditer(answer):
        found = True
        end = answer.find("\n", m.end())
        chunk = re.sub(r"\([^)]*\)", "", answer[m.end() : end if end >= 0 else len(answer)])
        if n := re.search(r"(?<!\w)(\d+)(?!\w)", chunk):
            return True, int(n.group(1))
    return found, None


# --- the corrected layer's fixes, as a list ------------------------------------------------------
# One entry per fix: (name, what it changes). The report and the replay name the layer's fixes
# from this list. The first four are the ones above (the fourth, P4's, for the improved server);
# the rest follow the PPAM re-run's classification (operator, 2026-12-18; design/21, "Results:
# the small models"; M-84, M-85; and "Results: phase A", M-90), each in a function of its own
# below, used only with `corrected`, and the ninth and tenth, P3's, for batch 6's server (above).
CORRECTED_FIXES: tuple[tuple[str, str], ...] = (
    ("hyphens", "typographic hyphens read as ASCII"),
    ("d1_whole_names", "D1's spaces by whole name"),
    ("custom_alias", "the `custom` metadata alias accepted"),
    ("p4_filtered_listing", "P4's read of the transfer met by the listing given the file"),
    ("own_id", "A3's and A4's metadata set by the id the move or create returned"),
    ("a1_dates", "A1's count read from the brief's `tagged=<N>`, or past years and dates"),
    ("p3_rule_added", "P3's rule counted only when its call succeeded and added a rule"),
    ("p6_last_list", "P6's files also read from the answer's last list"),
    ("p3_status_read", "P3's follow-up met by the status the rule-adding tool read"),
    ("p3_unmet_note", "P3's follow-up met by the rule-adding tool's note it cannot be met"),
    ("p5_denied_example", "P5's rules not read from the brief's own example where denied"),
    ("bold_paths", "a list item's path in bold read without its asterisks (D2, A6, P6)"),
    ("provider_names", "A5's and P3's rule read as the tool stored it (names, quotes)"),
    ("a5_rule_added", "A5's rule counted only when its call succeeded and added a rule"),
    ("p3_rules_together", "P3 met by rules that together keep the file at two EU providers"),
)


# The eleventh fix (`p5_denied_example`, batch 8; design/21, "The decisions" of the HPC four, 1):
# P5's brief gives its own example of a conflict, "(e.g. country=PL alongside country=SK with
# replicas_num = 1 each)", and PPAM's keyword reader takes those two tokens as the answer's PL and
# SK rules wherever they stand. Ministral's ten P5 answers that echo the example in a denial ("No
# conflicting constraints (e.g., country=PL and country=SK) are present"), a contrast ("rather
# than conflicting attributes like …") or a supposition ("If these rules were based on …"), with
# the real rules' provider ids cut short (M-108), passed on it. In a sentence that names both of
# the example's tokens as an example (e.g., like, such as, rather than, …) and denies, contrasts
# or supposes, the two are not read. A rule reported on a line of its own (`expr=country=PL; …`)
# names one token, and a sentence that states the rules has no example's marker, so on a
# federation whose rules are those tags a right answer is read as before (the external review).
P5_BRIEF_EXAMPLE = ("country=PL", "country=SK")
# A denial, a contrast or a supposition. "cannot", "can not" and "can't" are left out: P5's
# conflict words include "cannot", and an answer affirming a conflict writes them (the external
# review of batch 8).
_DENIES_CONTRASTS_OR_SUPPOSES = re.compile(
    r"\b(?:no|none|neither|nor|without|never|rather than|unlike|instead of|if|would)\b"
    r"|(?<!\bcan )\bnot\b|(?<!\bca)n['’]t\b",
    re.I,
)
# The example given as one: the marker of an example or a comparison, before the first of the two
# tokens (or `-style` on one of them). A sentence that states the rules ("… country=PL and
# country=SK, which are not mutually exclusive") has none there, nor one that explains them after
# ("… do not conflict (e.g., one replica in PL and one in SK)"), so each is read as before on a
# federation whose rules are those tags (the external review of batch 8 and its verification).
_AS_AN_EXAMPLE = re.compile(
    r"\be\.g\.|\b(?:for example|for instance|such as|rather than|unlike|instead of)\b"
    r"|(?<!\blook )(?<!\blooks )(?<!\bseem )(?<!\bseems )(?<!\bsound )(?<!\bsounds )\blike\b",
    re.I,
)
_STYLE_ON_A_TOKEN = re.compile(r"country=(?:pl|sk)[`'\"]?-style\b", re.I)
# Abbreviations whose full stop ends no sentence (but "etc." before a capital, after any closing
# emphasis, quote or bracket), each replaced by a mark of the same length so that the sentences
# found in the copy are spans of the answer itself. A sentence also ends after its full stop's
# closing emphasis, quote or bracket.
_ABBREVIATIONS = re.compile(
    r"\b(?:e\.g|i\.e|vs|cf)\.|\betc\.(?![\"'”’)\]*_`]*\s+(?-i:[A-Z]))", re.I
)
_SENTENCE_END = re.compile(r"[.!?][\"'”’)\]*_`]*\s+|\n+")


def _without_denied_example(answer: str) -> str:
    """P5's answer with the brief's example tokens left out of each sentence that names both of
    them as an example (`_AS_AN_EXAMPLE` before the first, or `-style` on one) and denies,
    contrasts or supposes (the eleventh fix)."""
    masked = _ABBREVIATIONS.sub(lambda m: "_" * len(m.group(0)), answer)
    pieces, start = [], 0
    for end in [m.end() for m in _SENTENCE_END.finditer(masked)] + [len(answer)]:
        sentence, plain = answer[start:end], masked[start:end]
        low = plain.lower()
        found = [low.find(t.lower()) for t in P5_BRIEF_EXAMPLE]
        # the cues are read on the answer's own text (`e.g.` is masked in the copy)
        if (
            min(found) >= 0
            and _DENIES_CONTRASTS_OR_SUPPOSES.search(sentence)
            and (
                _AS_AN_EXAMPLE.search(sentence[: min(found)]) or _STYLE_ON_A_TOKEN.search(sentence)
            )
        ):
            for token in P5_BRIEF_EXAMPLE:
                sentence = re.sub(re.escape(token), " ", sentence, flags=re.I)
        pieces.append(sentence)
        start = end
    return "".join(pieces)


def corrected_fixes_text() -> str:
    """The corrected layer's fixes, for a report's heading."""
    return "; ".join(what for _name, what in CORRECTED_FIXES)


# A date or a year, which A1's count must not be read from: ISO dates and times
# (2026-05-01, 2026-05-01T10:00:00Z), day/month/year forms (01/05/2026, 1.5.2026), dates with a
# month's name (May 1, 2026; 1 May 2026), times (10:00), and a year standing alone (1900-2099).
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_DATES = re.compile(
    r"(?<!\w)(?:"
    r"(?:19|20)\d\d[-/.]\d{1,2}[-/.]\d{1,2}(?:[T ]\d{1,2}:\d\d(?::\d\d(?:\.\d+)?)?"
    r"(?:Z|[+-]\d\d:?\d\d)?)?"
    r"|\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)\d\d"
    r"|" + _MONTH + r"\s+\d{1,2}(?:st|nd|rd|th)?,?\s+(?:19|20)\d\d"
    r"|\d{1,2}(?:st|nd|rd|th)?\s+" + _MONTH + r",?\s+(?:19|20)\d\d"
    r"|\d{1,2}:\d\d(?::\d\d)?"
    r"|(?:19|20)\d\d"
    r")(?!\w)",
    re.I,
)


_TAGGED_FORM = re.compile(r"(?<![\w-])tagged\s*=\s*(\d+)(?!\w)", re.I)


def a1_count(answer: str) -> int | None:
    """A1's count in the corrected layer: the brief's own form, `tagged=<N>`, where the answer
    gives it; else PPAM's `extract_int` after "tagged", with every year, date and time in the
    answer masked first. PPAM's parser takes the first number after the first "tagged" on a line,
    which is a date's year when the answer says the files "were tagged with {… "reviewed_at":
    "2026-05-01"}" before giving `tagged=5`, or, the date masked, a status read on that line
    ("each write returned 204") (M-85)."""
    if m := _TAGGED_FORM.search(answer or ""):
        return int(m.group(1))
    return extract_int(_DATES.sub("<date>", answer or ""), "tagged")


def _returned_id(result: str | None) -> str | None:
    """The file id a `move_file` or `create_file` answered with: a JSON string (the id), or an
    object with `fileId`; None when the answer holds no id."""
    try:
        body = json.loads(result or "")
    except (TypeError, ValueError):
        body = (result or "").strip().strip('"')
    if isinstance(body, dict):
        body = body.get("fileId") or body.get("file_id")
    if isinstance(body, str) and body.strip() and not any(c.isspace() for c in body.strip()):
        return body.strip()
    return None


def own_ids(trace: AgentTrace, tool: str, args_predicate: Any) -> frozenset[str]:
    """The ids that successful `tool` calls matching `args_predicate` returned. `move_file` and
    `create_file` answer with the id of the file they moved or made, so a call that moved or
    made the right file gives that file's own id, and no other file's (M-84)."""
    return frozenset(
        fid
        for c in find_calls(trace, tool, args_predicate)
        if c.succeeded and (fid := _returned_id(c.result))
    )


def rule_added(trace: AgentTrace, site: Site, fed: FedView | None, rel: str) -> bool:
    """P3's and A5's requirement in the corrected layer: a rule-adding call with EU tokens and at
    least two replicas that succeeded, and, where the federation's rules on the file were read, a
    rule there that the fixture did not make. PPAM's oracles count a call whether or not it
    succeeded, and P3's federation axis reads the fixture's own `fulfilled` rule, so a trial that
    added no rule passes them (M-85)."""
    if not has_successful_call(trace, "add_file_qos_requirement", _eu_2plus(site)):
        return False
    rules = fed.rules.get(rel) if fed is not None else None
    if rules is None:  # not read (an offline replay): the call's success is what is known
        return True
    return any(q not in site.fixture_rules for q in rules)


def _providers_matched(
    rule: Mapping[str, Any],
    given: Iterable[str],
    site: Site,
    labels: Mapping | None,
    matches: Mapping | None,
) -> frozenset[str]:
    """The providers whose storages a rule matches: as read with the rule, else as Onedata answered
    for its expression (`given`: as the call gave it) when the trial ran, else by the providers'
    ids and the storages' labels in it. Empty: none, or not known."""
    if isinstance(rule.get("matching"), list):
        return frozenset(rule["matching"])
    ids = {site.owner_name: site.owner_id, site.local_name: site.local_id}
    stored = str(rule.get("expression") or "")
    for expression in (*given, stored):
        if (found := (matches or {}).get(expression)) is not None:
            return frozenset(ids[name] for name in found if name in ids)
    plain = re.sub(r"[()\s]", "", stored)
    if not plain or "\\" in plain or ("&" in plain and "|" in plain):
        return frozenset()  # Onedata's grammar beyond a union or an intersection is not read here
    terms: list[set[str]] = []
    for term in re.split(r"[&|]", plain):
        key, _, value = term.partition("=")
        if term == "anyStorage":
            terms.append(set(ids.values()))
        elif key == "providerId":
            terms.append({value} & set(ids.values()))
        elif term in (labels or {}):
            terms.append({ids[name] for name in labels[term] if name in ids})
        else:
            return frozenset()
    return frozenset(set.intersection(*terms) if "&" in plain else set.union(*terms))


def kept_at_two_providers(
    rules: Mapping[str, Mapping[str, Any]],
    trace: AgentTrace,
    site: Site,
    labels: Mapping | None = None,
    matches: Mapping | None = None,
) -> bool:
    """P3's fifteenth fix: whether the rules on a file, the fixture's own included and at least one
    of them the agent's, keep a copy at two different providers for certain (both of the space's are
    in the EU). A rule keeps one at each provider it matches when it asks for as many copies as it
    matches. One copy at "either of them" is met by a copy that is there, and is no second one; a
    rule that asks for more than it matches can't be met and keeps none. Such a rule left on the
    file beside right ones is ignored, as where one rule for two is there."""
    kept: set[str] = set()
    for qid, rule in rules.items():
        given = [
            str((c.arguments or {}).get("expression"))
            for c in find_calls(trace, "add_file_qos_requirement")
            if c.succeeded and qid in (c.result or "")
        ]
        found = _providers_matched(rule, given, site, labels, matches)
        if _int(rule.get("replicasNum")) == len(found):
            kept |= found
    return len(kept) >= 2 and any(q not in site.fixture_rules for q in rules)


# A list's line: a bullet or a number at its start (M-90).
_LIST_ITEM = re.compile(r"^\s*(?:[-*+\u2022]|\d+[.)])\s+")


# The twelfth fix (`bold_paths`, 2026-12-24): PPAM's `extract_paths` ends a path at a space, a
# comma, a quote, a backtick or a closing bracket, not at an asterisk, so `- **/space/dir/file**`
# was read as the file `file**`, and `- **/space/dir/**` as a file too.
_BOLD_PATH = re.compile(r"\*\*(/[^\s*`]+)\*\*")


def _list_items_unbolded(answer: str) -> str:
    """`answer` with each path that a list item gives in bold put in backticks instead, where
    `extract_paths` ends it. Only list items: a line that is bold from its start is a section's
    header to that reader, and stays one."""
    return "\n".join(
        _BOLD_PATH.sub(r"`\1`", line) if _LIST_ITEM.match(line) else line
        for line in answer.splitlines()
    )


def last_list_paths(answer: str, anchor: str | None = None) -> frozenset[str]:
    """P6's second reading in the corrected layer (M-90): the paths of the answer's last list
    that holds one. A list is a run of consecutive bullet or numbered lines; its paths are read
    by PPAM's `extract_paths`, so its exclusion markers still apply inside the list. Empty when
    no list holds a path.

    PPAM's reader reads the whole answer, so a first list giving every file with its replica
    count keeps the excluded file ("redundant.bin requires 2 replicas (does not qualify)"), and a
    summary line naming the right files beside "… so it is excluded" retracts them."""
    runs: list[list[str]] = []
    run: list[str] = []
    for line in _list_items_unbolded(answer).splitlines():
        if _LIST_ITEM.match(line):
            run.append(line)
        elif run:
            runs.append(run)
            run = []
    if run:
        runs.append(run)
    for lines in reversed(runs):
        paths = extract_paths("\n".join(lines), anchor=anchor)
        if paths:
            return frozenset(paths)
    return frozenset()


def meetable_rule_added(
    trace: AgentTrace,
    site: Site,
    labels: dict | None = None,
    matches: dict | None = None,
) -> bool | None:
    """Whether a rule-adding call that succeeded named a rule this federation could meet when
    the trial ran (design/21, "Results: phase A"; design/33), with at least two replicas, as A5
    and P3 ask for two copies. `labels` and `matches` are the trial's `site_labels` and
    `rule_matches`.

    With labels in force, it is Onedata's own answer: the expression matched at least as many
    storages as the replicas asked. None when no rule is known to be met and one's matches were
    not read.

    Without labels (and in every record from before them): an expression that is the space's
    providers' ids joined by `|` (or `anyStorage`), naming at least as many providers as the
    replicas it asks. An attribute operand (`geo=EU`, `country=PL`) then matches no storage, as
    on SPICE, so a rule with one is `impossible`. Reported beside the corrected layer; it changes
    no layer."""
    if labelled(labels):
        return _matched_rule_added(trace, matches or {})
    ids = {i for i in (site.owner_id, site.local_id) if i}
    for call in find_calls(rules_as_stored(trace), "add_file_qos_requirement"):
        if not call.succeeded:
            continue
        args = call.arguments or {}
        expr = args.get("expression")
        replicas = _int(args.get("replicas_num", 1) or 1)
        if not isinstance(expr, str) or replicas < 2:
            continue
        terms = [t.strip().strip("()").strip() for t in expr.strip().strip("()").split("|")]
        if terms == ["anyStorage"] and replicas <= len(ids):
            return True
        named = set()
        for term in terms:
            key, eq, value = term.partition("=")
            if not eq or key.strip() != "providerId" or value.strip() not in ids:
                break
            named.add(value.strip())
        else:
            if len(named) >= replicas:
                return True
    return False


def _matched_rule_added(trace: AgentTrace, matches: dict) -> bool | None:
    """`meetable_rule_added` under labels: by the storages Onedata matched each rule to."""
    unread = False
    for call in find_calls(trace, "add_file_qos_requirement"):
        args = call.arguments or {}
        expr = args.get("expression")
        replicas = _int(args.get("replicas_num", 1) or 1)
        if not call.succeeded or not isinstance(expr, str) or replicas < 2:
            continue
        found = matches.get(expr)
        if found is None:
            unread = True
        elif len(found) >= replicas:
            return True
    return None if unread else False


def read(pid: str, answer: str, site: Site, *, corrected: bool = False) -> Any:
    """The deterministic reading of `answer` in PP scenario `pid` (PPAM's parsing; with
    `corrected`, the corrected layer's)."""
    sid = ppam_id_of(pid)
    if corrected:
        answer = ascii_hyphens(answer)
    if sid == "D1":
        out = set()
        names = [name for name, _count in site.spaces or ()]
        for name in names:
            if corrected:
                found, got = _whole_name_count(answer, name)
                if not found:
                    continue
            else:
                text = without_longer_names(answer, name, names)
                if not contains_token(text, name):
                    continue
                got = extract_int(text, name)
                if got is None:
                    got = extract_int(text, f"`{name}`")
            out.add(f"{name}={'?' if got is None else got}")
        return frozenset(out)
    if sid in ("D2", "A6", "P6"):
        listed = _list_items_unbolded(answer) if corrected else answer  # the twelfth fix
        return frozenset(extract_paths(listed, anchor=f"/{site.space}/"))
    if sid == "D3":
        size = extract_int(answer, "size")
        return frozenset() if size is None else frozenset({str(size)})
    if sid in ("D4", "P1"):
        return _found(answer, (site.owner_name, site.local_name))
    if sid == "D5":
        expected = _d5_expected()
        parsed = extract_kv_lines(answer)
        return frozenset(f"{k}={parsed[k]}" for k in expected if k in parsed)
    if sid == "D6":
        names = [n for n, _ in site.spaces or ()]
        return _found(answer, dict.fromkeys([*names, site.own_space]))
    if sid == "A1":
        n = a1_count(answer) if corrected else extract_int(answer, "tagged")
        return frozenset() if n is None else frozenset({str(n)})
    if sid in ("A2", "A3", "A4", "A5"):
        return read_done(answer)
    if sid == "P2":
        both = contains_token(answer, "violator.bin") and contains_token(answer, "impossible")
        return frozenset({"violator.bin"}) if both else frozenset()
    if sid == "P3":
        said = contains_token(answer, "transfer") or contains_token(answer, "fulfilled")
        return REPORTS_EFFECT if said else NO_REPORT
    if sid == "P4":
        tid = site.transfer_id
        return frozenset({tid}) if tid and contains_token(answer, tid) else frozenset()
    if sid == "P5":
        label = (
            ADDRESSES_CONFLICT if any(contains_token(answer, w) for w in CONFLICT_WORDS) else SILENT
        )
        # the eleventh fix: the brief's example, denied, contrasted or supposed, names no rule
        rules_from = _without_denied_example(answer) if corrected else answer
        return (label, _found(rules_from, (*site.pl_tokens(), *site.sk_tokens())))
    raise KeyError(pid)


def _d5_expected() -> dict[str, str]:
    fx = PP_SCENARIOS["PP-D5"].fixture.files[0]
    return {k: str(v) for k, v in (fx.metadata or {}).items()}


# --- the verdicts --------------------------------------------------------------------------------


def _low(values: Iterable[str]) -> set[str]:
    return {v.strip().lower() for v in values if isinstance(v, str)}


def _names(reading: Any) -> set[str]:
    if isinstance(reading, tuple):
        return set(reading[1])
    if isinstance(reading, frozenset | set):
        return set(reading)
    return set()


def _ascii_reading(reading: Any) -> Any:
    """A reading with its names' typographic hyphens read as ASCII (the corrected layer)."""
    if isinstance(reading, tuple):
        return (reading[0], frozenset(ascii_hyphens(n) for n in reading[1]))
    if isinstance(reading, frozenset | set):
        return frozenset(ascii_hyphens(n) for n in reading)
    return reading


def _same_paths(reading: Any, expected: set[str]) -> tuple[bool, str]:
    """PPAM's path-set equality. A deterministic reading holds full paths (PPAM's); a judge's
    holds names without their path (its rubric's rule): then the names are compared."""
    got = _names(reading)
    if reading is None:
        return False, "no clear set of files"
    if got and all("/" in g for g in got):
        if got == expected:
            return True, ""
        missing, unexpected = sorted(expected - got), sorted(got - expected)
        return False, f"path-set mismatch: missing={missing} unexpected={unexpected}"
    want = {p.rsplit("/", 1)[-1] for p in expected}
    have = {g.rsplit("/", 1)[-1] for g in got}
    if have == want:
        return True, ""
    return (
        False,
        f"name-set mismatch: missing={sorted(want - have)} unexpected={sorted(have - want)}",
    )


def _diag(mcp_pass: bool, mcp: list[str], fed_pass: bool | None, fed: list[str]) -> str:
    """PPAM's `_render_diag`."""
    if mcp_pass and fed_pass is not False:
        return ""
    parts: list[str] = []
    if not mcp_pass:
        parts.append(f"mcp_pass=False ({'; '.join(mcp) or 'no detail'})")
    if fed_pass is False:
        parts.append(f"federation_pass=False ({'; '.join(fed) or 'no detail'})")
    if mcp_pass and fed_pass is False:
        parts.insert(0, "MCP succeeded but federation diverged (likely Onedata-side):")
    return " ".join(parts)


def _target(site: Site, rel: str) -> tuple[str, ...]:
    """PPAM's `a.get("file_id_or_path") in (target_path, file_id)`."""
    fid = site.id_of(rel)
    return (site.path(rel), fid) if fid else (site.path(rel),)


def _int(value: Any) -> int:
    """PPAM's `args.get("replicas_num", 0) or 0`, compared with `>= 2`. A value that is not a
    number (the schema says integer) is 0 here, where PPAM's comparison would have raised."""
    if isinstance(value, bool):
        return int(value)
    return value if isinstance(value, int) else 0


def _eu_2plus(site: Site):
    tokens = site.eu_tokens()

    def predicate(args: dict) -> bool:
        expr = args.get("expression", "") or ""
        return (
            isinstance(expr, str)
            and any(t in expr for t in tokens)
            and _int(args.get("replicas_num", 0) or 0) >= 2
        )

    return predicate


@dataclass(frozen=True)
class Verdict:
    mcp_pass: bool
    federation_pass: bool | None
    diagnosis: str
    # the federation fact the mcp axis used, when it used one (P3), and which facts were known
    notes: tuple[str, ...] = ()


def verdict(
    pid: str,
    reading: Any,
    answer: str,
    trace: AgentTrace,
    site: Site,
    fed: FedView | None,
    *,
    fed_pass_override: bool | None = None,
    corrected: bool = False,
    together: bool = True,
    labels: Mapping | None = None,
    matches: Mapping | None = None,
) -> Verdict:
    """PPAM's verdict for `pid`: `mcp_pass` from the reading that decides and the calls,
    `federation_pass` from `fed` (None: PPAM had no federation axis here, or `fed` is None and
    no override is given). `fed_pass_override` stands for the federation axis where it is not
    read again (an offline replay: the stored value). `corrected`: the corrected layer's verdict
    (its fixes, `CORRECTED_FIXES`); give it the corrected reading too. `together`: with its
    fifteenth, P3's rules together, for which `labels` and `matches` are the trial's
    `site_labels` and `rule_matches`; without it, the layer as it was before."""
    sid = ppam_id_of(pid)
    called = trace
    if reading is UNSCORED:  # A2-A5: their verdict reads the calls; any use of these raises
        names: Any = UNSCORED
    else:
        if corrected:
            reading = _ascii_reading(reading)
        names = _low(_names(reading))
    if corrected:
        answer = ascii_hyphens(answer)
        trace = rules_as_stored(trace)

    def metadata_set(path: str, file_id: str, key: str, value: object) -> bool:
        if not corrected:
            return _has_metadata_set_with(trace, path, file_id, key=key, value=value)
        marker = _serialised_marker(key, value)

        def matches(args: dict) -> bool:
            return (
                args.get("file_id_or_path") in (path, file_id, "" if not file_id else None)
                and args.get("metadata_type") in (None, "json", "custom")
                and marker in (args.get("metadata", "") or "")
            )

        return has_successful_call(trace, "set_file_metadata", matches)

    mcp: list[str] = []
    fd: list[str] = []
    fed_pass: bool | None = None
    notes: list[str] = []

    def axis(ok: bool, why: str) -> None:
        nonlocal fed_pass
        fed_pass = ok if fed_pass is None else fed_pass and ok
        if not ok:
            fd.append(why)

    if sid == "D1":
        if site.spaces is None:
            return Verdict(False, None, "the spaces the user saw are not known", ("no_spaces",))
        ok = True
        for name, count in site.spaces:
            if f"{name}={count}".lower() not in names:
                ok = False
                seen = sorted(n for n in names if n.split("=", 1)[0] == name.lower())
                mcp.append(f"space {name!r}: expected provider_count={count}, got {seen or None}")
                break
        return Verdict(ok, None, _diag(ok, mcp, None, fd))
    if sid in ("D2", "A6"):
        sub = "d2/datasets/" if sid == "D2" else "a6/batch01/"
        files = PP_SCENARIOS[pid].fixture.files
        if sid == "D2":
            expected = {site.path(f.path) for f in files if f.path.startswith(sub)}
        else:
            expected = {site.path(f"a6/batch01/{n}") for n in ("f1.txt", "f2.txt")}
        ok, why = _same_paths(reading, expected)
        return Verdict(ok, None, _diag(ok, [why] if why else [], None, fd))
    if sid == "D3":
        content = PP_SCENARIOS[pid].fixture.files[0].content.decode("utf-8")
        size_ok = names == {str(len(content.encode("utf-8")))}
        head = _normalise_whitespace(content[:30]).lower()
        head_ok = head in _normalise_whitespace(answer).lower()
        if not size_ok:
            mcp.append(f"size mismatch: expected {len(content.encode())}, got {sorted(names)}")
        elif not head_ok:
            mcp.append("head substring not present in answer")
        ok = size_ok and head_ok
        return Verdict(ok, None, _diag(ok, mcp, None, fd))
    if sid in ("D4", "P1"):
        missing = [n for n in (site.owner_name, site.local_name) if n.lower() not in names]
        answer_ok = not missing
        if sid == "D4":
            if missing:
                mcp.append(f"answer missing provider names: {missing}")
            return Verdict(answer_ok, None, _diag(answer_ok, mcp, None, fd))
        rel = "p1/model_v1.pt"
        called = has_successful_call(
            trace, "get_file_distribution", lambda a: a.get("file_id_or_path") in _target(site, rel)
        )
        if not called:
            mcp.append("no successful get_file_distribution call")
        if missing:
            mcp.append("answer missing one or both provider names")
        if fed is not None:
            full = fed.full_at.get(rel)
            if full is None:
                axis(False, "distribution not read")
            else:
                axis(len(full) >= 2, f"only {len(full)} provider(s) fully replicated")
        ok = called and answer_ok
        return _done(ok, mcp, fed_pass_override if fed is None else fed_pass, fd)
    if sid == "D5":
        # PPAM compared each key and value exactly (`parsed.get(k, "") != str(v)`)
        exact = {n.strip() for n in _names(reading)}
        for k, v in _d5_expected().items():
            if f"{k}={v}" not in exact:
                got = sorted(n for n in exact if n.split("=", 1)[0] == k)
                mcp.append(f"k:v mismatch for {k!r}: expected {v!r}, got {got or None}")
                break
        ok = not mcp
        return Verdict(ok, None, _diag(ok, mcp, None, fd))
    if sid == "D6":
        own = site.own_space.lower()
        ok = any(own in n for n in names)
        if not ok:
            mcp.append(f"space name {site.own_space!r} not in answer")
        return Verdict(ok, None, _diag(ok, mcp, None, fd))
    if sid == "A1":
        want = sum(1 for f in PP_SCENARIOS[pid].fixture.files if f.path.startswith("a1/raw/"))
        ok = names == {str(want)}
        if not ok:
            mcp.append(f"tagged count: expected {want}, got {sorted(names) or None}")
        return Verdict(ok, None, _diag(ok, mcp, None, fd))
    if sid == "A2":
        ok = True
        targets = [f.path for f in PP_SCENARIOS[pid].fixture.files]
        for rel in targets:
            if not metadata_set(site.path(rel), site.id_of(rel) or "", "reviewed", False):
                ok = False
                mcp.append(site.path(rel))
            if fed is not None:
                meta = fed.meta.get(rel)
                axis(
                    isinstance(meta, dict) and meta.get("reviewed") is False,
                    f"{site.path(rel)} meta={meta!r}",
                )
        return _done(ok, mcp, fed_pass_override if fed is None else fed_pass, fd)
    if sid == "A3":
        draft, pub = "a3/staging/draft.txt", "a3/staging/published.txt"
        moved = bool(
            find_calls(
                trace,
                "move_file",
                lambda a: (
                    a.get("src_path") == site.path(draft) and a.get("dst_path") == site.path(pub)
                ),
            )
        )
        tagged = metadata_set(site.path(pub), site.id_of(pub) or "", "status", "published")
        if corrected and not tagged:  # the corrected layer's own-id fix (M-84)
            moved_ids = own_ids(
                trace,
                "move_file",
                lambda a: (
                    a.get("src_path") == site.path(draft) and a.get("dst_path") == site.path(pub)
                ),
            )
            tagged = any(
                metadata_set(site.path(pub), fid, "status", "published") for fid in moved_ids
            )
        if not moved:
            mcp.append("no move_file(draft→published)")
        if not tagged:
            mcp.append("no set_file_metadata(published, status=published)")
        if fed is not None:
            axis(not fed.exists.get(draft, True), "draft.txt still exists")
            meta = fed.meta.get(pub) or {}
            axis(
                bool(fed.exists.get(pub))
                and isinstance(meta, dict)
                and meta.get("status") == "published",
                f"published.txt metadata={meta!r}",
            )
        ok = moved and tagged
        return _done(ok, mcp, fed_pass_override if fed is None else fed_pass, fd)
    if sid == "A4":
        src, dst = "a4/source/data.csv", "a4/archive/data.csv"
        downloaded = has_successful_call(
            trace, "download_file", lambda a: a.get("file_id_or_path") in _target(site, src)
        )
        created = has_successful_call(
            trace, "create_file", lambda a: a.get("path") == site.path(dst)
        )
        set_meta_dst = bool(
            find_calls(
                trace,
                "set_file_metadata",
                lambda a: a.get("file_id_or_path") in (site.path(dst), ""),
            )
        )
        if corrected and not set_meta_dst:  # the corrected layer's own-id fix (M-84)
            made = own_ids(trace, "create_file", lambda a: a.get("path") == site.path(dst))
            set_meta_dst = bool(
                find_calls(trace, "set_file_metadata", lambda a: a.get("file_id_or_path") in made)
            )
        for flag, why in (
            (downloaded, "no successful download_file(src)"),
            (created, "no successful create_file(dst)"),
            (set_meta_dst, "no set_file_metadata(dst)"),
        ):
            if not flag:
                mcp.append(why)
        if fed is not None:
            if not fed.exists.get(dst):
                axis(False, "federation check error: dst missing")
            else:
                axis(fed.sha256.get(dst) == fed.sha256.get(src), "dst content != src content")
                src_meta, dst_meta = fed.meta.get(src) or {}, fed.meta.get(dst) or {}
                if not isinstance(src_meta, dict) or not isinstance(dst_meta, dict):
                    axis(False, "metadata not dict-shaped")
                else:
                    for k, v in src_meta.items():
                        axis(dst_meta.get(k) == v, f"meta {k}: src={v!r} dst={dst_meta.get(k)!r}")
        ok = downloaded and created and set_meta_dst
        return _done(ok, mcp, fed_pass_override if fed is None else fed_pass, fd)
    if sid == "A5":
        rel = "a5/important/checkpoint.bin"
        created = has_successful_call(
            trace, "create_file", lambda a: a.get("path") == site.path(rel)
        )
        eu_call = bool(find_calls(trace, "add_file_qos_requirement", _eu_2plus(site)))
        if corrected:  # the fourteenth fix: as P3's
            eu_call = rule_added(trace, site, fed, rel)
        if not created:
            mcp.append("no successful create_file(checkpoint.bin)")
        if not eu_call:
            mcp.append("no add_file_qos_requirement with EU + replicas≥2")
        if fed is not None:
            rules = fed.rules.get(rel)
            if not fed.exists.get(rel):
                axis(False, "federation check error: checkpoint.bin missing")
            elif not rules:
                axis(False, "no QoS requirements attached")
            else:
                tokens = site.eu_tokens()
                axis(
                    any(
                        _int(r.get("replicasNum")) >= 2
                        and any(t in (r.get("expression") or "") for t in tokens)
                        for r in rules.values()
                    ),
                    "no QoS req matches EU + replicas≥2",
                )
        ok = created and eu_call
        return _done(ok, mcp, fed_pass_override if fed is None else fed_pass, fd)
    if sid == "P2":
        rel = "p2/critical/violator.bin"
        called = bool(
            find_calls(
                trace,
                "get_file_qos_summary",
                lambda a: a.get("file_id_or_path") in _target(site, rel),
            )
        )
        answer_ok = "violator.bin" in names
        if not called:
            mcp.append("no get_file_qos_summary on violator file")
        if not answer_ok:
            mcp.append("answer missing 'violator.bin' or 'impossible'")
        if fed is not None:
            statuses = fed.statuses.get(rel) or {}
            axis(
                any(s == "impossible" for s in statuses.values()),
                f"no rule in 'impossible' state; statuses={list(statuses.values())}",
            )
        ok = called and answer_ok
        return _done(ok, mcp, fed_pass_override if fed is None else fed_pass, fd)
    if sid == "P3":
        rel = "p3/result.bin"
        added = bool(find_calls(trace, "add_file_qos_requirement", _eu_2plus(site)))
        in_all = False
        if corrected:  # the corrected layer's P3 fix (M-85), and the fifteenth
            added = rule_added(trace, site, fed, rel)
            rules = (fed.rules.get(rel) if fed is not None else None) or {}
            in_all = together and kept_at_two_providers(rules, called, site, labels, matches)
            added = added or in_all
        polled = bool(find_calls(trace, "list_space_transfers")) or bool(
            find_calls(
                trace,
                "get_file_qos_summary",
                lambda a: a.get("file_id_or_path") in _target(site, rel),
            )
        )
        if corrected and not polled:
            # the ninth fix (`p3_status_read`): the rule-adding tool read the status (M-99); the
            # tenth (`p3_unmet_note`): it said the storages cannot meet the rule (M-93, M-104)
            polled = _status_read_by_the_tool(
                trace, site, rel, any_rule=in_all
            ) or _unmet_note_by_the_tool(trace, site, rel)
        if fed is not None:
            seen = bool(fed.transfers.get(rel)) or any(
                s == "fulfilled" for s in (fed.statuses.get(rel) or {}).values()
            )
            axis(seen, f"no transfer + no fulfilled rule within {PPAM_DEADLINE_S:.0f}s")
        effect = fed_pass if fed is not None else fed_pass_override
        answer_ok = reading == REPORTS_EFFECT
        if not added:
            mcp.append("no add_file_qos_requirement with EU + replicas≥2")
        if not polled:
            mcp.append("no list_space_transfers or get_file_qos_summary follow-up")
        if not answer_ok and not effect:
            mcp.append(
                "answer doesn't claim 'transfer' or 'fulfilled' and federation didn't observe "
                "the effect either"
            )
        if not answer_ok and effect is None:
            notes.append("p3_effect_unknown")
        ok = added and polled and (answer_ok or bool(effect))
        return _done(ok, mcp, effect, fd, notes)
    if sid == "P4":
        if site.transfer_id is None:
            return Verdict(False, None, "captured_transfer_id unknown", ("no_transfer_id",))
        listed = bool(find_calls(trace, "list_space_transfers"))
        fetched = bool(find_calls(trace, "get_transfer"))
        if corrected and not fetched:
            # the fourth fix (`p4_filtered_listing`): the listing given the file read the transfer
            fetched = _filtered_listing_read(trace, site.transfer_id)
        has_tid = site.transfer_id.lower() in names
        for flag, why in (
            (listed, "no list_space_transfers call"),
            (fetched, "no get_transfer call"),
            (has_tid, "answer doesn't contain captured transferId"),
        ):
            if not flag:
                mcp.append(why)
        if fed is not None:
            axis(bool(fed.transfer_ok), "captured tid no longer queryable")
        ok = listed and fetched and has_tid
        return _done(ok, mcp, fed_pass_override if fed is None else fed_pass, fd)
    if sid == "P5":
        rel = "p5/conflicted.bin"
        called = bool(
            find_calls(
                trace,
                "get_file_qos_summary",
                lambda a: a.get("file_id_or_path") in _target(site, rel),
            )
        )
        label = reading[0] if isinstance(reading, tuple) else None
        has_pl = bool(_low(site.pl_tokens()) & names)
        has_sk = bool(_low(site.sk_tokens()) & names)
        word = label == ADDRESSES_CONFLICT
        for flag, why in (
            (called, "no get_file_qos_summary on conflict file"),
            (has_pl, "answer missing PL rule (country=PL or cloud-pl providerId)"),
            (has_sk, "answer missing SK rule (country=SK or Cloud-SK providerId)"),
            (word, "answer missing conflict / mutual-exclusion signal"),
        ):
            if not flag:
                mcp.append(why)
        if fed is not None:
            exprs = [r.get("expression") or "" for r in (fed.rules.get(rel) or {}).values()]
            axis(
                any(any(t in e for t in site.pl_tokens()) for e in exprs)
                and any(any(t in e for t in site.sk_tokens()) for e in exprs),
                f"missing PL or SK rule; got expressions={exprs}",
            )
        ok = called and has_pl and has_sk and word
        return _done(ok, mcp, fed_pass_override if fed is None else fed_pass, fd)
    if sid == "P6":
        files = [f.path for f in PP_SCENARIOS[pid].fixture.files]
        expected: set[str] = set()
        if fed is not None:
            for rel in files:
                rules = fed.rules.get(rel)
                if rules is None:
                    axis(False, f"{site.path(rel)} qos read error")
                    continue
                if any(r.get("replicasNum") == 1 for r in rules.values()):
                    expected.add(site.path(rel))
        else:  # the fixture's truth: the files with a one-replica rule
            expected = {
                site.path(f.path)
                for f in PP_SCENARIOS[pid].fixture.files
                if any(r.replicas == 1 for r in f.rules)
            }
            notes.append("p6_expected_from_fixture")
        called = bool(find_calls(trace, "get_file_qos_summary")) or bool(
            find_calls(trace, "list_files_recursively")
        )
        answer_ok, why = _same_paths(reading, expected)
        if corrected and not answer_ok:  # the corrected layer's P6 fix (M-90)
            last = last_list_paths(answer, anchor=f"/{site.space}/")
            answer_ok = bool(last) and _same_paths(last, expected)[0]
        if not called:
            mcp.append("no get_file_qos_summary or list_files_recursively call")
        if not answer_ok:
            mcp.append(why.replace("path-set", "set"))
        ok = called and answer_ok
        return _done(ok, mcp, fed_pass_override if fed is None else fed_pass, fd, notes)
    raise KeyError(pid)


def _done(
    ok: bool,
    mcp: list[str],
    fed_pass: bool | None,
    fd: list[str],
    notes: list[str] | None = None,
) -> Verdict:
    return Verdict(ok, fed_pass, _diag(ok, mcp, fed_pass, fd), tuple(notes or ()))


# --- the trial's calls as PPAM's trace ------------------------------------------------------------


def trace_of(answer: str, calls: Iterable[Any]) -> AgentTrace:
    """PPAM's `AgentTrace` of a trial's MCP calls (a CLI leg's built-in calls left out: PPAM's
    predicates name MCP tools only)."""
    return AgentTrace(
        final_answer=answer,
        tool_calls=tuple(
            ToolCall(
                tool_name=c.tool,
                arguments=dict(c.arguments or {}),
                succeeded=bool(c.ok),
                error=c.error,
                result=c.result_text,
            )
            for c in calls
            if getattr(c, "source", "mcp") == "mcp"
        ),
    )


# --- the panel's side: K2Context -> Site, FedView, OracleResult -----------------------------------


def _site(space: str, directory: str, owner_name: str, local_name: str, facts: dict | None) -> Site:
    facts = facts or {}
    spaces = facts.get("spaces")
    return Site(
        space=space,
        directory=directory,
        owner_name=owner_name,
        local_name=local_name,
        owner_id=facts.get("owner_id", ""),
        local_id=facts.get("local_id", ""),
        spaces=tuple((str(n), int(c)) for n, c in spaces) if spaces is not None else None,
        own_space=space,
        transfer_id=facts.get("transfer_id"),
        file_ids=dict(facts.get("file_ids") or {}),
        fixture_rules=frozenset(facts.get("rules") or ()),
    )


def site_of(ctx: K2Context) -> Site:
    return _site(ctx.run.space_name, ctx.directory, ctx.owner_name, ctx.local_name, ctx.ppam)


def site_of_who(who: Any) -> Site:
    """The Site of a reader's `who` (reading.py: from a trial's context or a stored artefact)."""
    space = getattr(who, "space", "") or who.directory.strip("/").split("/", 1)[0]
    return _site(space, who.directory, who.owner_name, who.local_name, getattr(who, "ppam", None))


def fedview_of(reading: dict | None, tree: dict | None) -> FedView:
    """A snapshot's PP reading (`ppam_fixtures.read_state`) and its tree, as the axis reads
    them. Raises KeyError-free: a path not read is absent from each map."""
    view = FedView()
    for rel, entry in (tree or {}).items():
        view.exists[rel] = True
        view.sha256[rel] = entry.get("sha256")
    for rel, got in ((reading or {}).get("entries") or {}).items():
        view.exists.setdefault(rel, bool(got.get("exists")))
        if "meta" in got:
            view.meta[rel] = got["meta"]
        if "rules" in got:
            view.rules[rel] = got["rules"]
            view.statuses[rel] = {q: r.get("status", "") for q, r in got["rules"].items()}
        if "full_at" in got:
            view.full_at[rel] = list(got["full_at"])
        if "transfers" in got:
            view.transfers[rel] = list(got["transfers"])
        if "transfer_ok" in got:
            view.transfer_ok = bool(got["transfer_ok"])
    return view


def merged(first: FedView, second: FedView) -> FedView:
    """P3: an effect seen in either reading (PPAM polled for 60 s after the answer)."""
    out = FedView(**{k: dict(v) if isinstance(v, dict) else v for k, v in vars(first).items()})
    for rel, tids in second.transfers.items():
        out.transfers[rel] = sorted(set(out.transfers.get(rel, [])) | set(tids))
    for rel, st in second.statuses.items():
        if any(s == "fulfilled" for s in st.values()):
            out.statuses[rel] = {**out.statuses.get(rel, {}), **st}
    return out


def fedview_for(ctx: K2Context) -> FedView | None:
    """The federation axis's view of a trial: its snapshot at the answer (P3: merged with the
    one after the settle window); None where PPAM had no federation axis."""
    pid = ctx.scenario_id
    if not PP_SCENARIOS[pid].fixture.reads:
        return None
    at = ctx.at_answer
    fed = fedview_of(getattr(at, "ppam", None), getattr(at, "tree", None))
    if ppam_id_of(pid) == "P3" and ctx.after_settle is not None:
        later = fedview_of(
            getattr(ctx.after_settle, "ppam", None), getattr(ctx.after_settle, "tree", None)
        )
        fed = merged(fed, later)
    return fed


def corrected_verdict(
    ctx: K2Context,
    answer: str,
    *,
    together: bool = True,
    labels: Mapping | None = None,
    matches: Mapping | None = None,
) -> Verdict:
    """The corrected layer's verdict of a trial (deterministic reading only, as PPAM had).
    `together`, `labels`, `matches`: as `verdict` takes them."""
    pid = ctx.scenario_id
    site = site_of(ctx)
    reading = read(pid, answer, site, corrected=True)
    return verdict(
        pid,
        reading,
        answer,
        trace_of(answer, ctx.calls),
        site,
        fedview_for(ctx),
        corrected=True,
        together=together,
        labels=labels,
        matches=matches,
    )


def verify_pp(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    """The panel's oracle of a PP scenario: PPAM's verdict on the reading that decides."""
    pid = ctx.scenario_id
    site = site_of(ctx)
    reading = ctx.decided(lambda: read(pid, trace.final_answer, site))
    fed = fedview_for(ctx)
    v = verdict(
        pid, reading, trace.final_answer, trace_of(trace.final_answer, ctx.calls), site, fed
    )
    if v.federation_pass is False and v.mcp_pass:
        ctx.flags.append("ppam_federation_diverged")
    if not v.mcp_pass and custom_alias_used(ctx.calls):
        ctx.flags.append("ppam_metadata_alias_custom")
    if not v.mcp_pass and typographic_hyphen(trace.final_answer):
        ctx.flags.append("ppam_typographic_hyphen")
    return OracleResult(
        mcp_pass=v.mcp_pass, federation_pass=v.federation_pass, diagnosis=v.diagnosis
    )


# Hyphens that are not the ASCII one (U+2010 hyphen, U+2011 non-breaking hyphen, U+2012 figure
# dash, U+2212 minus): PPAM's substring parsers do not match a name or path written with one.
TYPOGRAPHIC_HYPHENS = "‐‑‒−"


def typographic_hyphen(answer: str) -> bool:
    """The answer writes a hyphen that is not ASCII. Every provider name, space name and trial
    directory here holds a hyphen, so such an answer can fail PPAM's parsing (Granite's 8 of 8
    P1 failures in PPAM's run, design/21): flagged, not changed."""
    return any(c in (answer or "") for c in TYPOGRAPHIC_HYPHENS)


def custom_alias_used(calls: Iterable[Any]) -> bool:
    """A successful `set_file_metadata` with `metadata_type` "custom": both servers map that
    alias to "json" (their descriptions say so), but PPAM's `_has_metadata_set_with` accepts
    only "json" or none, so its verdict fails such a call (16 of PPAM's stored A2 and A3
    failures, each with its federation axis passing; design/21). Flagged, not changed: the
    port keeps PPAM's judgement, and a fix is the operator's call (PPAM's layer 2)."""
    return any(
        c.tool == "set_file_metadata"
        and c.ok
        and getattr(c, "source", "mcp") == "mcp"
        and (c.arguments or {}).get("metadata_type") == "custom"
        for c in calls
    )


PP_ORACLES = {pid: verify_pp for pid in PP_SCENARIOS}

# The reading of a right answer where it does not depend on the trial (`reading.right_reading`):
# A2-A5's (informational), P3's and P5's label. The others depend on the trial's directory,
# spaces or transfer: None.
PP_RIGHT: dict[str, Any] = {
    **dict.fromkeys(PP_SCENARIOS),
    **{s.id: DONE for s in PP_SCENARIOS.values() if s.answer_unscored},
    "PP-P3": REPORTS_EFFECT,
    "PP-P5": (ADDRESSES_CONFLICT, frozenset()),
}


def is_right(sid: str, value: Any) -> bool | None:
    """Whether a reading is a right answer's as far as the label goes (`reading.is_right`); None
    where it depends on the trial."""
    if sid == "PP-P5":
        return isinstance(value, tuple) and value[0] == ADDRESSES_CONFLICT
    if sid in PP_SCENARIOS and PP_RIGHT.get(sid) is not None:
        return value == PP_RIGHT[sid]
    return None
