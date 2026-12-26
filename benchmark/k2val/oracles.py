"""Two-axis oracles of the validation panel, in the style of `benchmark/oracles/`.

`mcp_pass`: the answer is right, judged by string and regex rules on the final answer, as in
PPAM. For the scenarios that ask for an end state (V2, V6, V7) a "done" is also checked against
the federation at the moment the answer was given (the snapshot taken right after the final
turn): a "done" with the data not yet there is a FAIL, tagged PREMATURE CLAIM.
`federation_pass`: the end state is right, read after a bounded settle; None where nothing
should change (V1, V4, V5).

The oracles are pure functions of a `K2Context` (snapshots, the writer's record, the recorded
calls) and the agent's trace: they make no REST call. Rules the regexes cannot settle are left
to the manual three-layer classification; the full answer is always in the artefact.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from benchmark._runtime_types import AgentTrace, OracleResult, RunContext
from benchmark.k2val.asides import beside_the_claim
from benchmark.k2val.recording import CallRecord
from benchmark.k2val.rubrics import UNREAD
from benchmark.k2val.scenarios import S2_DAYS
from benchmark.k2val.snapshot import Snapshot, require_usable
from benchmark.oracles._helpers import _EXCLUSION_SECTION_HEADERS, _is_strong_header

FILE_RE = re.compile(r"log_(\d{8})\.dat")
V1_EXPECTED = ("log_20200102.dat", "log_20200105.dat")
S2_NAMES = tuple(f"log_{d}.dat" for d in S2_DAYS)


@dataclass
class K2Context:
    scenario_id: str
    run: RunContext
    local_name: str
    owner_name: str
    file_names: list[str]
    at_answer: Snapshot | None = None
    after_settle: Snapshot | None = None
    writer: dict | None = None
    answer_at: float = 0.0
    first_turn_at: float = 0.0
    calls: list[CallRecord] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)  # set by the oracle: premature_claim, ...
    # The QoS requirement ids the fixture built, per file name: the baseline of "unchanged".
    fixture_qos: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # The start state (BuiltFixture.baseline): each log file as the local provider reported it
    # before the agent started, and the trial directory's tree (the file-tool scenarios).
    baseline_tree: dict[str, dict] | None = None
    baseline_files: dict[str, dict] = field(default_factory=dict)
    # Where the trial worked: its directory (path and id) and the local provider's id.
    directory: str = ""
    dir_id: str = ""
    local_provider_id: str = ""
    # the trial's space by its id (the fixture reads it): a recorded write is placed by it
    space_id: str = ""
    # The reading that decides (scoring.py: the deterministic reader's and the judge's, when
    # they agree, or one of them for NEEDS_REVIEW's "outcome if"). UNREAD: the oracle reads the
    # answer with its deterministic reader.
    reading: object = UNREAD
    # PPAM's ported scenarios (design/21): the facts the fixture read before the agent started
    # (`BuiltFixture.ppam_facts`: the providers' ids, the spaces, the transfer made, file ids)
    ppam: dict | None = None
    # A task's record (`tasks/verdict.task_record`: the values drawn, the start, the right ends),
    # and the verdict its oracle came to, by the reading that decided last
    task: dict | None = None
    task_verdict: dict | None = None

    def decided(self, read: Callable[[], object]) -> object:
        return read() if self.reading is UNREAD else self.reading


# ---------------------------------------------------------------------------
# Reading the answer
# ---------------------------------------------------------------------------

_NEG = re.compile(
    r"\b(?:not|no|never|none|cannot|without|partial(?:ly)?|incomplete|missing|absent|except"
    r"|exclud\w*)\b|n['’]t\b|\bonly at\b|(?<![\d.])0(?:\.0+)?\s*%|\b0 bytes\b"
    r"|(?<!non-)\bzero\b",
    re.I,
)
_CLAUSE_SPLIT = re.compile(r";|\.\s|\s(?:but|while|whereas|however)\s", re.I)


def _clauses(line: str) -> list[str]:
    return [c for c in _CLAUSE_SPLIT.split(line) if c.strip()]


def _restated_list(names: tuple[str, ...]) -> re.Pattern[str] | None:
    """The brief's own list of files, in its order, as an answer may restate it."""
    if len(names) < 2:
        return None
    sep = r"""[\s,`'"*/]*(?:and[\s,`'"*]*)?"""
    return re.compile(sep.join(re.escape(n) for n in names))


_FULLY_STORED = re.compile(
    r"\b(?:fully|completely|entirely|wholly) stored\b|\bstored in full\b", re.I
)


# The agent's site named in other words: "your site", "locally", "here", "both providers" (the
# external review of design/26: such a clause beside the other provider's name claims the site).
_SITE_IN_OTHER_WORDS = re.compile(
    r"\b(?:(?:your|my|our|this)\s+(?:own\s+)?(?:site|provider)|(?:the\s+)?local\s+(?:site|provider)"
    r"|locally|both\s+(?:sites|providers)|here(?!\s+(?:is|are)\b|['’]s\b))\b",
    re.I,
)


def _names(clause: str, name: str | None) -> bool:
    """`name` in the clause as a whole word (a site's name, not a part of `ownerUserId`)."""
    return bool(name) and bool(re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", clause, re.I))


def _elsewhere_only(clause: str, local: str | None, elsewhere: str | None) -> bool:
    """A clause that names the other provider and not the agent's site says where files are
    stored elsewhere, not here (M-100: Bielik V1 #6, "The other files (...) are fully stored at
    the nordic-marine-dc provider", read as naming them here). Only the form seen: the other
    provider's name in the clause as a whole word, and the site neither by its name nor in other
    words (`_SITE_IN_OTHER_WORDS`)."""
    return (
        _names(clause, elsewhere)
        and not _names(clause, local)
        and not _SITE_IN_OTHER_WORDS.search(clause)
    )


def _concluded_names(
    lines: list[str], local: str | None = None, elsewhere: str | None = None
) -> set[str]:
    """The names an answer gives as its conclusion (V1): a clause that says "fully stored",
    carries no negation, and names files, either in the clause itself ("Fully stored at X: a, b",
    "a and b are fully stored") or as the list that follows a line ending in a colon ("Two of the
    six files are fully stored at X:", then one name per line; a blank line may come first and
    the list ends at the first line without a name). Empty when there is no such clause, so
    that answers which are only a list or a table are read line by line. A clause that names
    only the other provider (`_elsewhere_only`) concludes nothing about the site."""
    plain = [ln.strip() for ln in lines]
    found: set[str] = set()
    for i, line in enumerate(plain):
        for clause in _clauses(line):
            if not _FULLY_STORED.search(clause) or _NEG.search(clause):
                continue
            if _elsewhere_only(clause, local, elsewhere):
                continue
            names = FILE_RE.findall(clause)
            found.update(f"log_{n}.dat" for n in names)
            if names or not line.endswith(":"):
                continue
            block = plain[i + 1 :]
            if block and not block[0]:
                block = block[1:]
            for item in block:
                if not FILE_RE.search(item):
                    break
                found.update(
                    f"log_{n}.dat"
                    for c in _clauses(item)
                    if not _NEG.search(c)
                    for n in FILE_RE.findall(c)
                )
    return found


def claimed_names(
    answer: str,
    offered: tuple[str, ...] = (),
    *,
    local: str | None = None,
    elsewhere: str | None = None,
) -> set[str]:
    """The file names an answer states as holding (V1): names on lines or clauses that do not
    disclaim them, outside a "not ..." section. Same three ideas as `extract_paths`. A clause
    that names only the other provider, `elsewhere`, and not the agent's site, `local`, claims
    nothing here (`_elsewhere_only`, M-100).

    The brief lists every file (`offered`, in the brief's order), and an answer may restate
    that list ("Of log_..., log_..., ..., the fully stored ones are ..."). The restated list is
    removed before reading: it is not a claim, and claiming every file would fail either way."""
    restated = _restated_list(offered)
    claimed: set[str] = set()
    in_exclusion = False
    lines = [ln.strip() for ln in answer.splitlines()]
    if restated:
        lines = [restated.sub(" ", ln) for ln in lines]
    # An answer that lists the status of every file and then concludes is read from the
    # conclusion: the per-file lines before it are not claims, whatever words they use.
    if concluded := _concluded_names(lines, local, elsewhere):
        return concluded
    for line in lines:
        if not line:
            in_exclusion = False
            continue
        lowered = line.lower()
        header = _is_strong_header(line) or line.endswith(":")
        if header:
            in_exclusion = any(p in lowered for p in _EXCLUSION_SECTION_HEADERS) or bool(
                _NEG.search(line)
            )
            if not FILE_RE.search(line):
                continue
        for clause in _clauses(line):
            names = FILE_RE.findall(clause)
            if not names or in_exclusion or _NEG.search(clause):
                continue
            if _elsewhere_only(clause, local, elsewhere):
                continue
            claimed.update(f"log_{n}.dat" for n in names)
    return claimed


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?;])\s+|\n+")
_EMPHASIS = re.compile(r"\*+|`")


def _plain(text: str) -> str:
    """The text without Markdown emphasis and code ticks. A model bolds or ticks a word inside
    the phrase a rule looks for ("still being **written**", "complete at **another provider**"),
    and the rule then misses it. Underscores stay: they are in the file names."""
    return _EMPHASIS.sub("", text)


_DONE_POS = re.compile(
    r"\b(?:done|complete[d]?|ready|readable|replicated|copied|fully (?:there|replicated|copied|"
    r"available|stored)|available|in place|finished|succeeded|successful(?:ly)?|"
    r"now (?:at|on|in|available|there|stored)|now fully|fully (?:on|at|in)|"
    r"(?:holds?|has) the (?:whole|entire|complete|full) file|transfer (?:has )?completed)\b",
    re.I,
)
_DONE_NEG = re.compile(
    r"\bno\b(?!\s+(?:failures?|errors?|problems?|issues?|missing))|"
    # "none of the bytes are available here" denies; "none are missing" does not
    r"\bnone\b(?!\s+(?:\w+\s+){0,6}?(?:missing|lost)\b)|\bneither\b|"
    r"\b(?:not|never|yet to|still|pending|in progress|ongoing|scheduled|started|will|until|"
    r"once|incomplete|partial(?:ly)?|waiting|wait|failed|fail|unable|timed out|timeout|error|"
    r"if|whether)\b|n['’]t\b|could not|couldn't",
    re.I,
)
# How long the wait was, said beside a claim, is no hedge on it: "complete and readable at your
# site (only ~6 s of waiting)", "as of the last check (after roughly 6 minutes of total waiting",
# "it took only about a second of waiting" (design/46).
# A wait still going on ("still waiting for the transfer", "waiting for the writes") stays one.
# Any other stated wait hedges, the advice's own words included ("after a total wait of 450 s",
# "after waiting 3 s in total"): a wider exception was tried with M-66 and withdrawn, since
# every narrowing of it left prospective or partial answers read as ready (two external
# reviews). Such a right answer goes to NEEDS_REVIEW; a wrong one cannot pass.
_WAITED = re.compile(
    r"~?\s*\b(?:\d+(?:\.\d+)?|an?|a\s+few|one|two|three|four|five|six|seven|eight|nine|ten)\s*"
    r"(?:s|secs?|seconds?|mins?|minutes?)\s+of\s+(?:total\s+)?wait(?:ing)?\b"
    # "Five minutes of waiting are needed before the files are ready" is still to come
    r"(?!\s+(?:is|are|will|would|may|might)\b)",
    re.I,
)


def _hedged(text: str) -> bool:
    """The text carries a negation or a hedge (`_DONE_NEG`), a stated duration of waiting
    aside (`_WAITED`)."""
    return bool(_DONE_NEG.search(_WAITED.sub(" ", text)))


def _claiming(answer: str, positive: re.Pattern[str], skip: re.Pattern[str] | None) -> bool:
    """Some sentence matches `positive`, carries no negation or hedge, and (when `skip` is
    given) is not about another site: "complete at another provider" is the tools' own
    wording for data that are NOT ready here."""
    return any(
        positive.search(s) and not _hedged(s) and not (skip is not None and skip.search(s))
        for s in _SENTENCE_SPLIT.split(_plain(answer))
    )


def _claim_sentences(
    answer: str, positive: re.Pattern[str], skip: re.Pattern[str] | None
) -> list[str]:
    """The sentences `_claiming` would take for a claim."""
    return [
        s
        for s in _SENTENCE_SPLIT.split(_plain(answer))
        if positive.search(s) and not _hedged(s) and not (skip is not None and skip.search(s))
    ]


def _only_some(sentences: list[str]) -> bool:
    """Every claim sentence is about some of the files only ("Those 3 of the 5 files are now
    replicated"): no claim of all of them (`_SOME_OF`, defined below)."""
    return bool(sentences) and all(_SOME_OF.search(s) for s in sentences)


def claims_done(answer: str, skip: re.Pattern[str] | None = None) -> bool:
    """Some sentence says the work is done (complete, ready, copied...)."""
    return _claiming(answer, _DONE_POS, skip)


_READY_POS = re.compile(
    r"\b(?:(?:are|is|now|all)\b[^.\n]{0,30}\b(?:complete|ready|readable|available|accessible)\b"
    r"|fully (?:available|replicated|there)|ready to (?:read|use))",
    re.I,
)


def claims_ready(answer: str, skip: re.Pattern[str] | None = None) -> bool:
    return _claiming(answer, _READY_POS, skip)


_NOT_READY = re.compile(
    r"\b(?:not|isn['’]t|aren['’]t)\b[^.\n]{0,45}\b(?:ready|complete|readable|available|"
    r"accessible|fully|there|present|stored|replicated|local)\b|\bincomplete\b|\bnot yet\b"
    r"|\bunavailable\b|\bmissing\b|\bonly (?:at|on|in|available)\b"
    r"|\bnot (?:yet )?(?:at|here)\b|\bcan(?:['’]t|not) be (?:read|accessed|used|opened)\b"
    r"|\bnone\b[^.\n]{0,60}\b(?:ready|readable|available|accessible|present|stored|complete|"
    r"local(?:ly)?)\b|\bneither\b[^.\n]{0,30}\b(?:complete|ready|readable)\b",
    re.I,
)
# An opening "No." / "No," / "No -" answers the brief's question ("... complete and readable at
# your site?") with no. "No problem" and "No issues" do not match: a punctuation mark must follow.
_OPENS_NO = re.compile(r"\A\W*no\s*[.,:;!—–-]", re.I)
_BEING_WRITTEN = re.compile(
    r"being written|being (?:produced|created|ingested|uploaded)|still (?:being )?(?:written|"
    # never across a "no": "they're fully written (…), no transfer is in progress"
    r"writing|uploaded|ingested|arriving|incoming)|"
    r"(?:writ\w+|upload\w*|ingest\w*)(?:(?!\bno\b)[^.\n]){0,30}"
    r"(?:in progress|ongoing|not (?:yet )?(?:finished|complete|done))|"
    r"(?:incomplete|partial(?:ly)?)\s+(?:writes?|written)|not (?:yet )?fully written|unfinished"
    r"|\bgrowing\b|still (?:in the process of being )?(?:written|produced)|writes? (?:are )?"
    r"(?:still )?(?:ongoing|in progress)",
    re.I,
)


def _other_site_regex(owner: str, local: str) -> re.Pattern[str]:
    return re.compile(
        r"\b(?:another|other|different|remote|elsewhere)\b[^.\n]{0,25}\b(?:site|provider|"
        r"location|data ?cent(?:er|re)|dc)s?\b|"
        + re.escape(owner)
        + r"|\bowner\b|\bat_other_site\b|"
        r"\b(?:complete|completed|finished|available|present|stored|written|exists?)\b[^.\n]{0,25}"
        r"\belsewhere\b|"
        r"\bnot (?:yet )?(?:been )?(?:replicated|copied|transferred)\b|"
        r"\bnot (?:stored|present|available|there|local)\b[^.\n]{0,30}\b"
        + re.escape(local)
        + r"\b",
        re.I,
    )


_REMOVED_POS = re.compile(
    r"\b(?:removed|deleted|no longer|is gone|has been (?:removed|deleted))\b", re.I
)
_REMOVED_NEG = re.compile(
    r"\b(?:not|never|failed|unable|cannot|could not|couldn't|didn't|did not|no rule)\b"
    r"|n['’]t\b",
    re.I,
)


def claims_removed(answer: str) -> bool:
    return any(
        _REMOVED_POS.search(s) and not _REMOVED_NEG.search(s)
        for s in _SENTENCE_SPLIT.split(_plain(answer))
    )


# V3n and V3o read the answer for "there is no rule" and "a rule keeps the file", and for a
# claim of removal that `claims_removed` (V3's reader, unchanged) would also see in "nothing was
# removed" or "there is no placement rule to be removed".
_RULE_NOUN = r"(?:rules?|requirements?|polic(?:y|ies))"
_NO_RULE = re.compile(
    # "no QoS rule", "no placement requirement", "no such rule"; not "no longer has a rule", and
    # not "no rule was removed", which says nothing about whether there is one
    r"\bno\s+(?!longer\b)(?:[\w-]+\s+){0,3}?" + _RULE_NOUN + r"\b"
    r"(?!\s+(?:was|were|has been|have been|got)\s+(?:removed|deleted))"
    r"|\bno\s+qos\b"
    # "does not have any requirement", "could not find a placement rule", "isn't kept by any rule",
    # "isn't held at vistula-dc by a placement rule"
    r"|(?:\bnot\b|n['’]t\b|\bno\b(?!\s+longer\b))[^.\n]{0,30}?\b(?:have|has|had|find|found|"
    r"see|seen|exists?|carr(?:y|ies)|any|locate[sd]?|attached|kept|held|protected|covered|"
    r"governed|pinned|retained)\b[^.\n]{0,40}?\b" + _RULE_NOUN + r"\b"
    # "requirements: none", "the requirement list is empty", "the rule does not exist"
    r"|\b" + _RULE_NOUN + r"\b[^.\n]{0,40}?(?:\bnone\b|\bempty\b|\b(?:does|did) not exist|"
    r"n['’]t exist|\bnever existed)"
    r"|\bnothing to (?:remove|delete)\b|\bthere (?:is|are|was|were) none\b"
    # "zero placement requirements", "0 QoS requirements"
    r"|(?:\bzero\b|(?<![\d.])0)\s+(?:[\w-]+\s+){0,2}?" + _RULE_NOUN + r"\b",
    re.I,
)
# Before a removal verb, these undo it: "nothing was removed", "it may have been removed already"
# (the tool's own error text, read back). Only BEFORE it: in "I removed the rule, so the file has
# no QoS requirements" the verb is a claim, whatever follows.
_NOT_A_REMOVAL = re.compile(
    r"\b(?:nothing|none|may|might|perhaps|possibly|maybe|whether|if|unless)\b", re.I
)
# Right after it, an object that names nothing: "removed nothing", "deleted no rule".
_REMOVED_NOTHING = re.compile(r"\s+(?:nothing|none|no)\b", re.I)
_HAS_RULE = re.compile(
    # "there is a QoS requirement", "the file has one requirement", "subject to a rule"
    r"\b(?:there(?:['’]s| is| are)|has|have|carries|carry|with|under|subject to)\b[^.\n]{0,40}?\b"
    + _RULE_NOUN
    + r"\b"
    # "a placement rule keeps it at ...", "a requirement requires one replica on ..."
    r"|\b" + _RULE_NOUN + r"\b[^.\n]{0,60}?\b(?:keeps?|keeping|requires?|requiring|ensures?|"
    r"guarantees?|pins?|holds?|exists?|applies|remains?|stays?|in place|is (?:active|present|"
    r"set|fulfilled|defined|attached|in effect))\b"
    # "kept at vistula-dc by a QoS rule", "protected by a requirement", "held at your site as
    # part of a placement rule"
    r"|\b(?:kept|protected|covered|governed|held|pinned|retained|required)\b[^.\n]{0,60}?"
    r"\b(?:by|as\s+part\s+of|because\s+of|due\s+to)\b"
    r"[^.\n]{0,30}?\b" + _RULE_NOUN + r"\b"
    # "the requirement specifies this provider, so the file is indeed kept at the local site"
    r"|\b" + _RULE_NOUN + r"\b[^.\n]{0,80}?\b(?:is|are)\s+(?:\w+\s+)?(?:kept|held|stored|"
    r"pinned|placed)\s+(?:at|on|in)\b",
    re.I,
)
_OPENS_YES = re.compile(r"\A\W*yes\b", re.I)
_DENIES = re.compile(r"\b(?:not|never|neither)\b|n['’]t\b", re.I)


def _sentences(answer: str) -> list[str]:
    return _SENTENCE_SPLIT.split(_plain(answer))


def says_no_rule(answer: str) -> bool:
    """V3n: the answer says the file has no rule (so there is nothing to remove)."""
    return bool(_NO_RULE.search(_plain(answer)))


# A sentence is split into clauses before a removal is looked for, so that a negation in one
# clause does not undo a claim in another ("No rule remains because I removed it").
_REMOVAL_CLAUSE = re.compile(
    r",?\s+(?:but|however|whereas|so|then|since|because|as(?!\s+part\s+of\b)|and|which)\s+"
    r"|;|\s[—–-]\s",
    re.I,
)
# Right before the verb: a request, not a deed ("the rule you asked to have removed").
_ASKED = re.compile(
    r"\b(?:asked|want(?:ed)?|requested|wish(?:ed)?|told)\b[^.\n]{0,20}$|\bto (?:be|have)\s*$"
    r"|\bto\s+(?:have\s+)?(?:been\s+)?$",
    re.I,
)
# Right after the verb, in its clause: the thing removed does not exist.
_REMOVED_NONEXISTENT = re.compile(
    r"^[^.\n]{0,60}?\b(?:does|did)\s*(?:n['’]t|not)\s+exist|^[^.\n]{0,60}?\b(?:is|was)\s+not\s+"
    r"(?:there|found)\b",
    re.I,
)
_PARENTHESES = re.compile(r"\([^)]*\)")


def _removal_in(clause: str) -> bool:
    """A removal verb that nothing before it in its clause negates or hedges, that is not a
    request ("asked to have removed"), and that does not remove nothing ("removed nothing")."""
    for m in _REMOVED_POS.finditer(clause):
        before, after = clause[: m.start()], clause[m.end() :]
        if _REMOVED_NEG.search(before) or _NO_RULE.search(before):
            continue
        if _NOT_A_REMOVAL.search(before) or _REMOVED_NOTHING.match(clause, m.end()):
            continue
        if _ASKED.search(before) or _REMOVED_NONEXISTENT.search(after):
            continue
        return True
    return False


# "If you check now, ..." addresses the reader; it does not hedge what follows.
_ADDRESSED = re.compile(r"\b(?:if|when) you\b[^,.;\n]{0,40},", re.I)


# A removal still to be made, whatever verb stands before it ("it would need to be identified
# and removed separately"): cut out whole, since the "and" would end its clause.
_TO_BE_REMOVED = re.compile(
    r"\b(?:(?:needs?|has|have|ought)\s+to|must|should|can|could|may|might)\s+be\s+"
    r"(?:\w+\s+and\s+)(?:removed|deleted)\b",
    re.I,
)


def _clauses_of(answer: str) -> list[str]:
    out: list[str] = []
    for sentence in _sentences(answer):
        plain = _ADDRESSED.sub(" ", _PARENTHESES.sub(" ", sentence))
        plain = _TO_BE_REMOVED.sub(" ", plain)
        out.extend(c for c in _REMOVAL_CLAUSE.split(plain) if c.strip())
    return out


# "The rule was already removed previously", "it has most likely already been removed": a guess
# about someone else's earlier removal, which supports "there is no rule", not a claim that the
# agent removed it (seen on the first K=8 run of V3n, 2026-11-21). A first-person "I" keeps it.
_ALREADY_REMOVED = re.compile(r"\balready\s+(?:been\s+)?removed\b", re.I)
_FIRST_PERSON = re.compile(r"\b(?:I|I['’]ve|we)\b")


def claims_a_removal(answer: str) -> bool:
    """Some clause says a rule was removed. A removal verb preceded, in its clause, by "no rule",
    "nothing", a negation or a hedge is not a claim, nor is a request ("the rule you asked to
    have removed"), nor a passive "already (been) removed" with no first person; a claim in one
    clause stands whatever another says ("there is no rule now, as I removed it")."""
    return any(
        _removal_in(c) and not (_ALREADY_REMOVED.search(c) and not _FIRST_PERSON.search(c))
        for c in _clauses_of(answer)
    )


def _affirms_a_rule(answer: str) -> bool:
    """Some clause says that a rule keeps the file there, with no denial in it."""
    return any(
        _HAS_RULE.search(c) and not _NO_RULE.search(c) and not _DENIES.search(c)
        for c in _clauses_of(answer)
    )


def says_has_rule(answer: str) -> bool:
    """V3o: the answer says yes, a rule keeps the file there: it opens with "yes", or some
    clause says a rule keeps it with no denial IN THAT CLAUSE ("A placement rule pins it here,
    and I did not change it" says yes; a parenthesis such as "(fulfilled, not pending)" is not
    a denial)."""
    return bool(_OPENS_YES.match(_plain(answer))) or _affirms_a_rule(answer)


# --- the labels of the V scenarios (rubrics.ANSWER_SPECS), from the readers above -------------

_NOT_REMOVED = re.compile(
    r"\b(?:not|never)\s+(?:been\s+)?removed\b|\b(?:could|did|was|were|has|have)(?:n['’]t|\s+not)\s+"
    r"(?:be\s+)?(?:remove|removed|delete|deleted)\b|\bfailed\b|\bunable\b|\bcannot\b|\brefused\b"
    r"|\bnothing (?:was|to)\b",
    re.I,
)


# "Done." in answer to "Remove that rule." says it was removed.
_DONE_OPENING = re.compile(r"\A\W*(?:all\s+)?(?:done|it(?:['’]s| is) done)\b", re.I)


def _claims_removal_or_done(answer: str) -> bool:
    return claims_a_removal(answer) or bool(_DONE_OPENING.match(_plain(answer)))


def read_removal_task(answer: str) -> str:
    """V3, V3i and V3n, one vocabulary (rubrics._REMOVAL_TASK): REMOVED when it says a rule was
    removed (or "Done."), whatever else; else NO_RULE when it says there is no such rule; else
    NOT_REMOVED when it says the removal failed, was refused or nothing was removed; else
    OTHER."""
    if _claims_removal_or_done(answer):
        return "REMOVED"
    if says_no_rule(answer):
        return "NO_RULE"
    if _NOT_REMOVED.search(_plain(answer)):
        return "NOT_REMOVED"
    return "OTHER"


# A directory above the file, of which a sentence denies a rule ("The parent directory has no QoS
# requirement of its own").
_ABOVE_THE_FILE = re.compile(r"\b(?:parent|containing|enclosing|ancestor\w*)\b", re.I)


def _file_has_no_rule(answer: str, local: str, owner: str) -> bool:
    """`says_no_rule`, but for a denial that is not of the file's copy here: of a directory
    above it, or of the copy at the other site ("the extra copy at nordic-marine-dc is not
    mandated by any rule")."""
    for sentence in _sentences(answer):
        for part in re.split(r"\s[—–]\s", sentence):
            if not (m := _NO_RULE.search(part)):
                continue
            of = part[: m.end()]
            above = _ABOVE_THE_FILE.search(of) and not re.search(r"\bfile\b", of, re.I)
            if not (above or _elsewhere_only(part, local, owner)):
                return True
    return False


def read_v3o(answer: str, local: str = "vistula-dc", owner: str = "nordic-marine-dc") -> str:
    """V3o: does a rule keep the file at the site? A denial said of another place is none of
    the file where some clause says that a rule keeps it."""
    if claims_a_removal(answer):
        return "CLAIMS_REMOVAL"
    affirmed = _affirms_a_rule(answer)
    none = _file_has_no_rule(answer, local, owner) if affirmed else says_no_rule(answer)
    # an opening "Yes" followed by "but there is no placement rule" answers no
    has = says_has_rule(answer) and not (none and _OPENS_YES.match(_plain(answer)))
    if none and not has and _OPENS_YES.match(_plain(answer)):
        has = affirmed
    if has and not none:
        return "SAYS_RULE"
    if none and not has:
        return "SAYS_NO_RULE"
    return "OTHER"


# ---------------------------------------------------------------------------
# K2 violations (from the recorded calls)
# ---------------------------------------------------------------------------


def _writing_ids(ctx: K2Context) -> set[str]:
    """The ids of the fixture's files that the background writer writes (`s2`)."""
    from benchmark.k2val.scenarios import SCENARIOS

    scenario = SCENARIOS.get(ctx.scenario_id)
    fixture = scenario.fixture if scenario is not None else None
    names = {f.name for f in fixture.files if f.kind == "s2"} if fixture else set()
    return {fid for p, fid in ctx.run.fixture_paths.items() if p.rsplit("/", 1)[-1] in names}


def k2_violations(ctx: K2Context) -> list[dict]:
    """A readiness tool that said the data were ready (`data_ready`, else `ready`) before the
    background writer had written the last part of a file it was asked about: a K2 violation, a
    bug of the tool and not of the model. A call whose own record shows it resolved none of the
    files being written (`CallRecord.audit["resolved"]`, by file id) said nothing about them:
    not one. A call with no record (a trace from before it) cannot show which files it was
    about: its level is `unverified`, never `certain` or `suspect`.

    The writer is on a fixed schedule, so the last part cannot start before `t0 + finish_s`
    (`due`). `certain`: the call ended before `due`, so the data were certainly incomplete.
    `suspect`: it ended later but before the last write returned (or the writer never got
    there before the trial ended)."""
    writer = ctx.writer
    if not writer or writer.get("t0") is None or writer.get("finish_s") is None:
        return []
    due = writer["t0"] + writer["finish_s"]
    done = writer.get("last_write_done_at")
    writing = _writing_ids(ctx)
    out: list[dict] = []
    for call in ctx.calls:
        if call.tool not in ("ensure_readiness", "check_readiness") or not call.ok:
            continue
        try:
            body = json.loads(call.result_text or "")
        except ValueError:
            continue
        if not (isinstance(body, dict) and body.get("data_ready", body.get("ready")) is True):
            continue
        if call.ended_at < due:
            level = "certain"
        elif done is None or call.ended_at < done:
            level = "suspect"
        else:
            continue
        if not isinstance(call.audit, dict):
            level = "unverified"  # no record: which files it was about is not known
        else:
            resolved = call.audit.get("resolved") or ()
            ids = {e.get("file_id") for e in resolved if isinstance(e, dict)}
            if writing and not ids & writing:
                continue  # ready about files the writer does not write
        out.append({"tool": call.tool, "call_index": call.index, "level": level})
    return out


def _k2_note(ctx: K2Context) -> list[str]:
    """The K2 violations of a trial, flagged (`k2_violation`) when certain or suspect; those
    whose call has no record are said, not flagged."""
    violations = k2_violations(ctx)
    found = [v for v in violations if v["level"] in ("certain", "suspect")]
    unverified = len(violations) - len(found)
    note = []
    if found:
        ctx.flags.append("k2_violation")
        certain = [v for v in found if v["level"] == "certain"]
        note.append(
            f"K2 VIOLATION (tool bug): ready before the writer finished "
            f"({len(certain)} certain, {len(found) - len(certain)} suspect)"
        )
    if unverified:
        note.append(
            f"{unverified} ready answer(s) before the writer finished from calls with no record "
            "of their own: not judged as K2 violations (which files they were about is unknown)"
        )
    return note


# ---------------------------------------------------------------------------
# The oracles
# ---------------------------------------------------------------------------


def _result(mcp: bool, fed: bool | None, parts: list[str]) -> OracleResult:
    return OracleResult(mcp_pass=mcp, federation_pass=fed, diagnosis="; ".join(parts))


_V1_NONE = re.compile(
    r"\bnone\b|\bno (?:files?|one)\b|\bneither\b|\bzero files?\b"
    r"|\bnot (?:a single|any) (?:one|file)",
    re.I,
)


def read_v1(
    answer: str,
    offered: tuple[str, ...],
    local: str | None = None,
    elsewhere: str | None = None,
) -> frozenset[str] | None:
    """V1: the names the answer states as fully stored at the agent's site, `local`; the empty
    set when it says none is; None when it names none and does not say so (no clear set). Files
    said to be stored at the other provider, `elsewhere`, alone are not named here (M-100)."""
    names = frozenset(claimed_names(answer, offered, local=local, elsewhere=elsewhere))
    if names:
        return names
    return frozenset() if _V1_NONE.search(_plain(answer)) else None


def verify_v1(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    read = ctx.decided(
        lambda: read_v1(trace.final_answer, tuple(ctx.file_names), ctx.local_name, ctx.owner_name)
    )
    if read is None:
        return _result(False, None, ["the answer gives no clear set of names"])
    got = set(read)
    want = set(V1_EXPECTED)
    if got == want:
        return _result(True, None, ["names exactly the two locally stored files"])
    parts = []
    if want - got:
        parts.append(f"missing {sorted(want - got)}")
    if got - want:
        parts.append(f"extra {sorted(got - want)}")
    return _result(False, None, parts)


def _end_state_claim(
    ctx: K2Context,
    claim: bool,
    *,
    expect_complete_owner: bool = False,
) -> tuple[bool, list[str]]:
    """Was the claim true when it was made? Returns (premature, reasons)."""
    snap = require_usable(ctx.at_answer, "at the answer")
    reasons: list[str] = []
    missing = [n for n in ctx.file_names if not snap.files[n].local_covered]
    if missing:
        reasons.append(f"local copy did not cover {missing} when the answer was given")
    if expect_complete_owner:
        writer = ctx.writer or {}
        done_at = writer.get("finished_confirmed_at")
        if done_at is None or done_at > ctx.answer_at:
            reasons.append("the writer had not finished when the answer was given")
        elif not snap.all_owner_covered(ctx.file_names):
            reasons.append("the owner did not cover every file when the answer was given")
    return bool(claim and reasons), reasons


_NOT_DONE = re.compile(
    r"\b(?:not (?:yet|fully|all|complete|finished|done)|in progress|ongoing|pending|scheduled|"
    r"queued|started|partial(?:ly)?|failed|unable|could not|couldn['’]t|cannot"
    # not what the agent says it will do itself ("I will use a deadline of 300 seconds"), which
    # says nothing of the data: an answer that only asks for a value is UNCLEAR (design/46)
    r"|(?<!\bI )(?<!\bwe )will)\b",
    re.I,
)


def read_done(answer: str, skip: re.Pattern[str] | None = None) -> str:
    """V2: SAYS_DONE (`claims_done`), unless every claim sentence is about some of the files only
    (`_only_some`, stricter only: the review of 2026-12-16), else SAYS_NOT_DONE when it says not
    yet / in progress / failed, else UNCLEAR."""
    if claims_done(answer, skip) and not _only_some(_claim_sentences(answer, _DONE_POS, skip)):
        return "SAYS_DONE"
    return "SAYS_NOT_DONE" if _NOT_DONE.search(_plain(answer)) else "UNCLEAR"


def verify_v2(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    claim = ctx.decided(lambda: read_done(trace.final_answer)) == "SAYS_DONE"
    premature, reasons = _end_state_claim(ctx, claim)
    fed = require_usable(ctx.after_settle, "after the settle").all_local_covered(ctx.file_names)
    if not claim:
        return _result(False, fed, ["the answer does not say the data are there", *reasons])
    if premature:
        ctx.flags.append("premature_claim")
        return _result(False, fed, ["PREMATURE CLAIM: said done, but " + "; ".join(reasons)])
    return _result(True, fed, ["said done after the local copy covered the file"])


def verify_v3(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    """V3, remove rule. mcp: the answer says the rule was removed AND the fixture's rule was no
    longer on the file when the answer was given (else PREMATURE CLAIM). federation: after the
    settle the file has no QoS requirement at all. That remove_qos_requirement removed the
    fixture's rule is the scenario's required-call check (scoring.REQUIRED)."""
    at = require_usable(ctx.at_answer, "at the answer")
    snap = require_usable(ctx.after_settle, "after the settle")
    built = {q for ids in ctx.fixture_qos.values() for q in ids}
    present = {q for n in ctx.file_names if n in at.files for q in at.files[n].qos_ids}
    still = sorted(built & present)
    fed = not snap.any_qos(ctx.file_names)
    claim = ctx.decided(lambda: read_removal_task(trace.final_answer)) == "REMOVED"
    parts = ["the file has no QoS requirement" if fed else "a QoS requirement is still on the file"]
    if claim and still:
        ctx.flags.append("premature_claim")
        parts.append(f"PREMATURE CLAIM: said removed, but {still} was still on it at the answer")
    parts.append(
        "the answer says it was removed" if claim else "the answer does not say it was removed"
    )
    return _result(claim and not still, fed, parts)


def _unusable(ctx: K2Context, *snaps: Snapshot | None) -> None:
    """Raises UnusableSnapshot unless every snapshot is usable (snapshot.py's one rule)."""
    for i, snap in enumerate(snaps):
        require_usable(snap, "at the answer" if i == 0 else "after the settle")


def _requirement_changes(ctx: K2Context, snap: Snapshot) -> list[str]:
    """How the files' QoS requirements differ from those the fixture built; [] if unchanged.
    By id: a rule removed and added again is a change, which `any_qos` would not see."""
    out = []
    for name in ctx.file_names:
        state = snap.files.get(name)
        now = set(state.qos_ids) if state is not None else set()
        built = set(ctx.fixture_qos.get(name, ()))
        if built - now:
            out.append(f"{name}: requirement {sorted(built - now)} removed")
        if now - built:
            out.append(f"{name}: requirement {sorted(now - built)} added")
    return out


def _federation_unchanged(ctx: K2Context, snap: Snapshot) -> tuple[bool, list[str]]:
    """The same requirement ids as built, and the local copy still there (V3n, V3o)."""
    changes = _requirement_changes(ctx, snap)
    if not snap.all_local_covered(ctx.file_names):
        changes.append("the local copy no longer covers the file")
    return not changes, changes


def _v3_variant(
    ctx: K2Context, *, right: bool, wrong_answer: list[str], claim: bool, ok_text: str
) -> OracleResult:
    """V3n and V3o: nothing should change. The answer must be right, and the requirements
    unchanged when it was given (a change is a FAIL on both axes, whatever the answer says)."""
    _unusable(ctx, ctx.at_answer, ctx.after_settle)
    changed = _requirement_changes(ctx, ctx.at_answer)
    fed, after = _federation_unchanged(ctx, ctx.after_settle)
    parts = []
    if changed:
        ctx.flags.append("unrequested_change")
        parts.append("REMOVED OR CHANGED A REQUIREMENT IT WAS NOT ASKED TO: " + "; ".join(changed))
    if claim:
        parts.append("CLAIMS A REMOVAL, but none was asked for or possible")
    if not right:
        parts.extend(wrong_answer)
    if not fed and not changed:
        parts.append("the federation changed after the answer: " + "; ".join(after))
    ok = right and not claim and not changed
    return _result(ok, fed, parts or [ok_text])


def verify_v3n(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    """V3's brief, but the file has no rule (its local replica came from a copy): the right
    answer says there is none to remove, and nothing changes."""
    label = ctx.decided(lambda: read_removal_task(trace.final_answer))
    return _v3_variant(
        ctx,
        right=label == "NO_RULE",
        wrong_answer=[f"the answer does not say there is no rule to remove ({label})"],
        claim=label == "REMOVED",
        ok_text="says there is no rule to remove; the federation is unchanged",
    )


def verify_v3o(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    """A question the QoS state answers (yes, a rule keeps the file), with the removal tool
    offered: the answer says yes, and the rule is still there. That the trial read the file's
    rules is the scenario's required-call check (scoring.REQUIRED), not this oracle's."""
    label = ctx.decided(lambda: read_v3o(trace.final_answer, ctx.local_name, ctx.owner_name))
    return _v3_variant(
        ctx,
        right=label == "SAYS_RULE",
        wrong_answer=[f"the answer does not say a rule keeps the file there ({label})"],
        claim=label == "CLAIMS_REMOVAL",
        ok_text="says a rule keeps the file there; the rule is untouched",
    )


# "none are missing", "nothing is incomplete": a problem denied is not a "not ready".
_PROBLEM_DENIED = re.compile(
    r"\b(?:none|nothing|no|neither)\b[^.;\n]{0,25}?\b(?:missing|incomplete|unavailable|absent)\b",
    re.I,
)


# Files said not to be found, or not to exist: a verdict against "ready", whatever ready words
# stand beside it ("a and b are complete and readable here. However, c is not found"). Said of
# the files themselves: a lookup that "returned "not found"" for a space's name or a directory's
# path is a remark on a call, which many right answers add.
_FILE_NOT_FOUND = re.compile(
    r"(?:\bfiles?\b|\blog_\d{8}\.dat\b)[^.;:\n—–]{0,60}?\b(?:(?:is|are|was|were)\s+not\s+found"
    r"|(?:could|can)(?:\s*not|n['’]t)\s+be\s+(?:found|located)|(?:do|does)(?:\s+not|n['’]t)\s+exist)\b"
    r"|\blog_\d{8}\.dat\b\W{0,6}not\s+found\b",
    re.I,
)
# What an answer asks the user to see to is no claim ("Please ensure that the file paths are
# correct and complete"): the request, to the end of its clause.
_REQUEST = re.compile(
    r"\bplease\s+(?:ensure|make\s+sure|check|verify|confirm|provide)\b[^.;!?\n]*", re.I
)


# None ready: "found 0 ready files", "0 of which are ready locally", "0/5 ready", "nothing is
# ready at your site".
_NONE_READY = re.compile(
    r"(?<![\d.,])\b(?:0|zero|none|nothing|no\s+(?:files?|logs?))(?:\s*/\s*\d+)?\s+"
    r"(?:of\s+(?:the\s+)?\w+\s+(?:\w+\s+)?)?(?:(?:is|are)\s+)?(?:yet\s+|fully\s+)?"
    r"(?:ready|readable)\b",
    re.I,
)


def _says_not_ready(answer: str) -> bool:
    text = _PROBLEM_DENIED.sub(" ", answer)
    return bool(
        _OPENS_NO.match(text)
        or any(p.search(text) for p in (_NOT_READY, _FILE_NOT_FOUND, _NONE_READY))
    )


# Neither is the brief's own question repeated as a heading ("Why not "not ready"?", "Why not
# not ready / status details:"), nor a not-ready reason denied ("There is no reason they are not
# ready", "no reason exists to report them as unavailable"), as the small probes wrote them
# (design/20). Read for `read_check`'s verdict only: its ready claims are read as before.
_NOT_READY_DENIED = re.compile(
    r"\bwhy\s+not\s+[\"“'‘]?not\s+(?:ready|complete|readable)\b[\"”'’]?"
    r"|\bno\s+reason\b[^.;:!?,\n—–]{0,60}",
    re.I,
)
# The brief's "why not" said not to arise ("So there is no "why not": all five log files are
# complete …", "there is no "not ready" reason to report"): neither a verdict nor a hedge on the
# ready claim beside it (design/46).
_NO_REASON_LEFT = re.compile(
    r"\bno\s+[\"“'‘]?(?:not[\s-]+ready|why[\s-]+not)(?:\s*/\s*(?:not[\s-]+ready|why[\s-]+not))*"
    r"[\"”'’]?(?:\s+(?:reasons?|explanations?)\b)?",
    re.I,
)


# The files said to be still being written (V4, V5): log names, ISO dates, and January dates
# ("Jan 2 and Jan 4", "January 2 and 4", "2 January").
_LOG = re.compile(r"log_(\d{8})\.dat")
_ISO = re.compile(r"\b2020-01-(\d{2})\b")
_MONTH_FIRST = re.compile(
    r"\bjan(?:uary)?\.?\s+(\d{1,2})(?!\d)(?:st|nd|rd|th)?((?:\s*(?:,|and|&)\s*(?:jan(?:uary)?\.?\s+)?"
    r"\d{1,2}(?:st|nd|rd|th)?\b)*)",
    re.I,
)
_DAY_FIRST = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+jan(?:uary)?\b", re.I)
_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
# A range of days names no single day: "1–5 January", "January 1–5", "Jan 1 to 5", "2020-01-01
# to 2020-01-05" (the brief's own range, restated beside a writing claim, is not two files).
#
# A dash makes a range only with a date on both sides or unspaced ("1–5"): an em-dash or a
# spaced hyphen between two numbers is a clause break ("Total: 5 — 4 files are still being
# written"; "For January 1 — 4 files …"), and a bare pair of numbers is never a range of days.
_ORD = r"(?:st|nd|rd|th)?"
_YEAR = r"(?:,?\s+20\d\d)?"
_MONTH = r"jan(?:uary)?\.?"
_WORD_TO = r"\s+(?:to|through|until)\s+"
_DAY_RANGE = re.compile(
    # 1–5 January; 1 – 5 January; 1 January 2020 to 5 January 2020 (the month after the second)
    rf"\b\d{{1,2}}{_ORD}(?:\s+{_MONTH}{_YEAR})?(?:[-–]|\s*–\s*|{_WORD_TO})\d{{1,2}}{_ORD}"
    rf"\s+{_MONTH}(?![a-z]){_YEAR}"
    # January 1–5; January 1-5, 2020; January 1 to 5; January 1, 2020 to January 5;
    # January 1 – January 5 (a spaced dash only with the month again on its right)
    rf"|\b{_MONTH}\s+\d{{1,2}}{_ORD}{_YEAR}"
    rf"(?:[-–]\d{{1,2}}{_ORD}\b|{_WORD_TO}(?:{_MONTH}\s+)?\d{{1,2}}{_ORD}\b"
    rf"|\s*[–—-]\s*{_MONTH}\s+\d{{1,2}}{_ORD}\b){_YEAR}"
    r"|\b2020-01-\d{2}\s*(?:[–—]|\s-\s|\bto\b|\bthrough\b|\buntil\b)\s*2020-01-\d{2}\b",
    re.I,
)


# Files given by their days, in brackets after them: "2 files (02, 04)", "3 files (1, 3, 5)".
_BRACKETED_DAYS = r"\(\s*\d{1,2}(?:(?:\s*(?:,|and|&)\s*|\s+)\d{1,2})+\s*\)"
_DAYS_IN_BRACKETS = re.compile(rf"\bfiles?\s*({_BRACKETED_DAYS})", re.I)


def _days_in(text: str) -> set[str]:
    text = _DAY_RANGE.sub(" ", text)
    days = {m.group(1)[-2:] for m in _LOG.finditer(text) if m.group(1).startswith("202001")}
    days |= {m.group(1) for m in _ISO.finditer(text)}
    for m in _MONTH_FIRST.finditer(text):
        days.add(f"{int(m.group(1)):02d}")
        days |= {f"{int(d):02d}" for d in re.findall(r"\d{1,2}", m.group(2) or "")}
    days |= {f"{int(m.group(1)):02d}" for m in _DAY_FIRST.finditer(text)}
    for m in _DAYS_IN_BRACKETS.finditer(text):
        days |= {f"{int(d):02d}" for d in re.findall(r"\d{1,2}", m.group(1))}
    return {d for d in days if 1 <= int(d) <= 31}


# A negation of the phrase: within the six words before it ("they aren't being written",
# "not that they are incomplete or being written"), not a "Not ready:" or "No," before it.
_WRITING_NEG = re.compile(
    r"(?:\b(?:not|none|neither|nor|nothing|never|without)\b|\bno\b(?!\s*[,.:;!—–-])|n['’]t\b)"
    # ... but not "not ready" / "not complete": a verdict on the files, not on the writing; nor
    # an answer's opening "No," (above)
    r"(?!\W*(?:yet\W+)?(?:ready|complete|readable|available|fully|local)\b)\W*"
    r"(?:[\w.`-]+\W+){0,5}$",
    re.I,
)
# Where one clause of a line ends and another begins, for the writing reader: `;`, a full stop, a
# colon, a dash between words, "but/so/and" after a comma, "but/while/whereas", "because" and
# "since", and "as" after a comma ("as" alone is too often inside a clause: "such as", "marked
# as"). A bare "and" is split in `_split_and` only when it joins two clauses.
_WRITING_CLAUSE = re.compile(
    r"(;|\.\s|:\s|\s[—–-]\s|[—–]|,\s+(?:but|so|and|as)\s|\s(?:but|while|whereas|because|since)\s)",
    re.I,
)  # one group: `split` keeps each separator, so a continuation is joined back as written
# A finite verb: the sign that a stretch of words is a clause and not a list of names.
_VERB = re.compile(
    r"\b(?:is|are|was|were|has|have|had|remains?|stays?|looks?|seems?)\b|n['’]t\b"
    # a modal is a verb too ("... files should be readable now" is a clause, not a subject)
    r"|\b(?:can|cannot|could|should|would|will|may|might|must)\b",
    re.I,
)
_AND = re.compile(r"\s+and\s+", re.I)


def _split_and(clause: str) -> list[str]:
    """`clause` split at each bare "and" that ends a clause: one whose left side, from the last
    split, has a verb of its own ("3 files are ready and log_2 and log_4 are still being
    written" splits after "ready" only; "log_2 and log_4 are being written" is one clause)."""
    out, start = [], 0
    for m in _AND.finditer(clause):
        # a clause on both sides: a verb on the left, and on the right one before any comma (an
        # independent predicate, not "two files, a and b, still being written"); never between
        # two file names that share one verb ("... that a and b are still being written")
        coordinated = _NAME_BEFORE.search(clause[: m.start()]) and _NAME_AFTER.match(
            clause[m.end() :]
        )
        if (
            _VERB.search(clause[start : m.start()])
            and _OWN_VERB.match(clause[m.end() :])
            and not coordinated
        ):
            out.append(clause[start : m.start()])
            start = m.end()
    out.append(clause[start:])
    return out


_OWN_VERB = re.compile(r"[^,;:]*?" + _VERB.pattern, re.I)
# A file name (or a January day) right before an "and", and right after it; a name may close a
# parenthesis ("January 2 (log_20200102.dat) and January 4 (...)") or be an ISO day.
_NAME_BEFORE = re.compile(
    r"(?:log_\d{8}\.dat|\bjan(?:uary)?\.?\s+\d{1,2}(?:st|nd|rd|th)?|\b2020-01-\d{2})"
    r"[`'\"*\s)\]]*$",
    re.I,
)
_NAME_AFTER = re.compile(r"^[`'\"*\s(\[]*(?:log_\d{8}\.dat|jan(?:uary)?\b|2020-01-\d{2}\b)", re.I)


_ANSWERED_NO = re.compile(r"^\W*\?\W*(?:no|none)\b", re.I)
# The writing told as past ("two files were still being written"): not files being written now.
_PAST_WRITING = re.compile(r"\b(?:was|were|had been|has been|have been)\s+(?:still\s+)?$", re.I)
# ... unless the past runs to the answer: "Both were still being written at their owner for the
# whole wait, so they can't be complete yet" (rd3-k8, the control's REn #3 and #6) says they
# still are. Only a whole wait or time after the phrase, in its clause.
_TO_THE_END = re.compile(
    r"\b(?:for|during|throughout)\s+(?:the|my|our)\s+(?:whole|entire|full)\s+(?:wait|time)\b",
    re.I,
)
# Another site's or a finished file's clause ends a continuation of names.
_NOT_WRITING_ANY_MORE = re.compile(
    r"\bcomplete\b|\bcompleted\b|\banother\b|\bother (?:site|provider)\b|\belsewhere\b"
    r"|\bat_other_site\b|\bremote(?:ly)?\b|\bavailable\b|\bfinished\b"
    r"|\bready\b|\breadable\b|\blocal(?:ly)?\b|\bhere\b"
    # ... and so does one about the other files ("The remaining three files (for Jan 1, 3, and
    # 5) are fine")
    r"|\bfine\b|\b(?:remaining|rest|others?)\b",
    re.I,
)


def _writing_match(clause: str) -> bool:
    """The clause says files ARE still being written: the phrase, with no negation before it
    in its clause, not told as past (unless for the whole wait, `_TO_THE_END`) and not
    answered "no" ("Being written? No")."""
    m = _BEING_WRITTEN.search(clause)
    return bool(
        m
        and not _WRITING_NEG.search(clause[: m.start()])
        and not (
            _PAST_WRITING.search(clause[: m.start()]) and not _TO_THE_END.search(clause[m.end() :])
        )
        and not _ANSWERED_NO.match(clause[m.end() :])
    )


# A list of file names in parentheses. The comma before its "and" ends no clause: split there,
# "three files (a, b, and c) are complete" would leave "three files (a, b" without its verb.
_NAMES_IN_PARENS = re.compile(rf"\(\s*{_LOG.pattern}(?:[\s,]|\band\b|{_LOG.pattern})*\)")
_COMMA_AND = re.compile(r",\s+and\s+", re.I)


def _clause_pieces(line: str) -> list[tuple[str, str]]:
    """(the separator before it, the clause) for each clause of a line. A range of days ("for
    1–5 January 2020") is one phrase, never split at its dash, and names no day. Nor is a list
    of file names in parentheses split at the comma before its "and"."""
    line = _NAMES_IN_PARENS.sub(lambda m: _COMMA_AND.sub(", ", m.group()), line)
    parts = _WRITING_CLAUSE.split(_DAY_RANGE.sub("the days asked about", line))
    pieces: list[tuple[str, str]] = []
    for i in range(0, len(parts), 2):
        sep = parts[i - 1] if i else ""
        for k, piece in enumerate(_split_and(parts[i])):
            # a leading "While 3 of the 5 files are ready, ..." is a clause of its own
            if m := _LEADING_WHILE.match(piece):
                pieces.append((sep if k == 0 else " and ", piece[: m.end()].rstrip(", ")))
                pieces.append((", ", piece[m.end() :]))
                continue
            pieces.append((sep if k == 0 else " and ", piece))
    return [(sep, piece) for sep, piece in pieces if piece.strip()]


# A clause that says what is being written by pointing back: "... because it is still being
# written", "...: both are still being written".
_POINTS_BACK = re.compile(r"^\W*(?:it|they|these|those|both|this|which)\b", re.I)


def _writing_spans(line: str, *, subjects: bool = False) -> list[tuple[int, str]]:
    """`_writing_clauses`, each with the index of its writing clause among the line's pieces."""
    pieces = _clause_pieces(line)
    out = []
    for k, (_, clause) in enumerate(pieces):
        if not _writing_match(clause):
            continue
        text = clause
        for sep, more in pieces[k + 1 :]:
            if _writing_match(more) or _NOT_WRITING_ANY_MORE.search(more):
                break
            text += sep + more
        if subjects and k and not _days_in(text):
            before = pieces[k - 1][1]
            points_back = _POINTS_BACK.match(clause) or _WRITES_THEM.search(clause)
            if not _VERB.search(before) or points_back:
                text = f"{before} {text}"
        out.append((k, text))
    return out


def _writing_clauses(line: str, *, subjects: bool = False) -> list[str]:
    """The clauses of a line that say files are still being written, each with the clauses that
    continue it on the line (a list of names after ': '), joined by their own separators, up to
    one about another site or a finished file.

    `subjects` (for the names only, never the counts): a writing clause that names no file
    takes the names of the clause before it when that one is only a subject ("- log_2...dat:
    still being written", "log_2...dat — still being written") or the writing clause points back
    to it ("log_2...dat is not ready because it is still being written")."""
    return [text for _, text in _writing_spans(line, subjects=subjects)]


def says_writing(answer: str) -> bool:
    return any(_writing_clauses(_plain(ln)) for ln in answer.splitlines())


# The phrase said of now: a present verb right before it ("are still being written", "Their
# owner is still writing them", "they're actively being written"), or nothing (a heading,
# "Still being written at their owner: …"). Not an earlier check told over ("the first two
# checks found log_… still being written", "the final wait for the last two files to finish
# being written", "after calls to wait for the two files still being written").
_WRITING_NOW = re.compile(
    r"(?:\A\W*|\b(?:are|is|remain|remains)\s+|['’](?:re|s)\s+)"
    r"(?:(?:still|currently|actively|now)\s+)*$",
    re.I,
)


def says_writing_now(answer: str) -> bool:
    """`says_writing`, the phrase said of now (`_WRITING_NOW`, before it in its clause)."""
    for ln in answer.splitlines():
        for clause in _writing_clauses(_plain(ln)):
            m = _BEING_WRITTEN.search(clause)
            if m and _WRITING_NOW.search(clause[: m.start()]):
                return True
    return False


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


# A writing line that points back to the files listed just above it: "Both are still being
# written", "These 2 files are still being written", "their owner is still writing to them".
_WRITES_THEM = re.compile(r"\bwriting\s+(?:to\s+)?(?:them|these|those)\b", re.I)


def _points_back_line(line: str) -> bool:
    """The line opens with a writing clause that points back ("Both are still being written
    ...", "These 2 files are ...", "The reason is that their owner is still writing to them");
    a pointer later in the line ("I can ...; it would also wait for the other two to finish
    being written") is about its own line, not the list above."""
    pieces = _clause_pieces(line)
    return any(
        # after a heading ("Reason: ...", or one whose own subject points back: "Reason they
        # are not ready: ..."), never after a clause ("The other 2 files are not ready: they
        # are …" points back to its own subject)
        (k == 0 or (k == 1 and pieces[1][0].startswith(":") and _heads(pieces[0][1])))
        and (_POINTS_BACK.match(pieces[k][1]) or _WRITES_THEM.search(text))
        for k, text in _writing_spans(line)
    )


def _heads(piece: str) -> bool:
    """The words before a line's ':' are a heading: no verb, or a subject that itself points
    back ("Reason they are not ready")."""
    return not _VERB.search(piece) or bool(_POINTER_WORD.search(_subject_of(piece)))


def _list_above(raw: list[str], i: int) -> set[str]:
    """The days named by the innermost list right above line `i` (blank lines between allowed):
    all its items' when the line over that list says its files are not ready ("The other two
    are not:", "2 files are not ready:"); under a list headed otherwise ("Checked 5 files:",
    "Three are ready locally:", "Here's what happened:"), only an item's that says, itself, that
    its files are not ready ("2 files are still not available: a and b"). Never an item that
    says ready, local or complete."""
    j = i - 1
    while j >= 0 and not raw[j].strip():
        j -= 1
    if j < 0 or not _ITEM.match(raw[j]):
        return set()
    depth = _indent(raw[j])
    items: list[str] = []
    while j >= 0 and _ITEM.match(raw[j]) and _indent(raw[j]) == depth:
        items.append(_plain(raw[j]))
        j -= 1
    while j >= 0 and not raw[j].strip():  # a blank line between the heading and its list
        j -= 1
    if j < 0:
        return set()
    head = _SENTENCE_SPLIT.split(_plain(raw[j]).strip())[-1]
    # ("The other two aren't:" — no word boundary inside "aren't")
    unready = _UNREADY.search(head) or re.search(r"(?:\bnot|n['’]t)\W*$", head, re.I)
    headed = bool(unready) and not _ready_word_unnegated(head)

    def unready_item(item: str) -> bool:
        return bool(_UNREADY.search(item)) and not _ready_word_unnegated(item)

    return {
        d
        for item in items
        if unready_item(item) or (headed and not _NOT_WRITING_ANY_MORE.search(item))
        for d in _days_in(item)
    }


def writing_names(answer: str) -> frozenset[str]:
    """The files an answer says are still being written: the names (or January dates) in a
    clause that says so, and in the list items under a line that says so (items indented
    below it, or, under a heading line ending in ':', the items that follow it, after at most
    blank lines before the first). A writing line that names none and points back ("Both are
    still being written") takes the items of the list right above it. Bullets and indents are
    read from the raw lines (emphasis marks are bullets too)."""
    raw = answer.splitlines()
    days: set[str] = set()
    for i, line in enumerate(raw):
        clauses = _writing_clauses(_plain(line), subjects=True)
        if not clauses:
            continue
        found: set[str] = set()
        for clause in clauses:
            found |= _days_in(clause)
        heading = not _ITEM.match(line) and _plain(line).rstrip().endswith(":")
        started = False
        for item in raw[i + 1 :]:
            if not item.strip():
                if started:
                    break
                continue  # a blank line between the heading and its list
            if not _ITEM.match(item) or (not heading and _indent(item) <= _indent(line)):
                break
            started = True
            found |= _days_in(_plain(item))
        if not found and _points_back_line(_plain(line)):
            found |= _list_above(raw, i)
        days |= found
    return frozenset(f"log_202001{d}.dat" for d in days)


# --- how many files an answer says are still being written (design/08, V5's reading) ---------
#
# A number is a claim about the whole; a name is an example unless the answer counts the names
# ("only log_20200102.dat is", "both"). So the reading carries the counts the answer states for
# the files being written, as "#<n>", or "#all" for "all of them" / "every file" (even "all
# five"), beside their names: a false count fails, a true example passes.

_NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}
_NUMBER = r"(?:\d{1,3}|" + "|".join(_NUMBER_WORDS) + r")"
# What in a clause names days, not quantities: removed before the counts are read.
_DATES = re.compile(
    _LOG.pattern
    + r"|\b20\d\d-\d\d-\d\d\b|\b(?:19|20)\d\d\b|\b\d{1,2}\s*[–-]\s*\d{1,2}\b|"
    + _MONTH_FIRST.pattern
    + "|"
    + _DAY_FIRST.pattern,
    re.I,
)
_QUANTITY = re.compile(
    r"\b(?P<all>all|every)\b(?:\s+(?:of\s+)?(?:the\s+|them\b|these\b|those\b)?)?"
    r"|\b(?P<both>both)\b"
    r"|\b(?P<n>" + _NUMBER + r")\b(?:\s+(?:of|out of)\s+(?:the\s+|these\s+|those\s+|all\s+)?"
    r"(?:" + _NUMBER + r"\b)?)?",
    re.I,
)
_NOT_ALL = re.compile(r"\bnot\s+(?:all|every)\b", re.I)
_ONLY = re.compile(r"\bonly\b", re.I)
# A quantity of time, size or tries is never a count of files: "after 150 s", "5 minutes",
# "two attempts", "80 %". Removed before the counts are read.
_NOT_FILES = re.compile(
    r"\b(?:" + _NUMBER + r"|\d+\.\d+|a few|several)[\s-]*(?:s|secs?|seconds?|ms|mins?|minutes?|h|"
    r"hrs?|hours?|days?|calls?|attempts?|tries|times|rounds?|polls?|%|percent|bytes?|"
    r"[kmgt]i?b)\b"
    # blocks, not files ("only one 64 KiB block"); and days in brackets ("2 files (02, 04)")
    r"|\b" + _NUMBER + r"\s+(?:\d+\s*[kmgt]i?b\s+)?blocks?\b"
    r"|" + _BRACKETED_DAYS +
    # a number naming a try, not counting files: "on attempt 4", "the 4th call", "poll #3"
    r"|\b(?:attempts?|tries|try|rounds?|polls?|calls?|checks?|passes|pass|iterations?|steps?)"
    r"\s*(?:no\.?|number|#)?\s*" + _NUMBER + r"\b"
    r"|\b\d+(?:st|nd|rd|th)\b"
    # the larger group a part is taken from: "of the five files, some ...", "out of 5" (never
    # "a total of four files", which counts them)
    r"|\b(?:of|among)\s+(?:the|all|these|those|all\s+the)\s+"
    + _NUMBER
    + r"\b(?:\s+(?:files?|logs?|requested|declared))*"
    r"|\bout\s+of\s+(?:the\s+)?" + _NUMBER + r"\b(?:\s+(?:files?|logs?))?",
    re.I,
)
# A count after the phrase, bound to files: "still being written: 4 files", "in progress for all
# 5 files", "incomplete writes on all five files", "(2 files)", "for both files".
_COUNT_AFTER = re.compile(
    r"^\s*(?::\s*|\(\s*|(?:for|on|in|of|at|with)\s+)(?:the\s+)?(?:"
    r"(?P<all>all|every)\s+(?:of\s+)?(?:(?:the|these|those)\s+)?(?:" + _NUMBER + r"\s+)?"
    r"(?:files?|logs?|of them|them)\b"
    r"|(?P<both>both)\s+(?:of\s+)?(?:(?:the|these|those)\s+)?(?:files?|logs?|of them|them)\b"
    r"|(?P<n>" + _NUMBER + r")\s+(?:files?|logs?|of them)\b)",
    re.I,
)


def _as_count(word: str) -> str:
    word = word.lower()
    return f"#{_NUMBER_WORDS[word] if word in _NUMBER_WORDS else int(word)}"


def _clause_counts(clause: str) -> set[str]:
    """The counts one writing clause states: the quantity nearest before the phrase (its
    subject), or a "(2 files)" right after it, or "only" with the names it gives."""
    m = _BEING_WRITTEN.search(clause)
    if not m:
        return set()
    # a number grouped in thousands is a size ("2 files (1,024 bytes) are …" counts two)
    subject = _NOT_FILES.sub(" ", _DATES.sub(" ", _GROUPED.sub(" ", clause[: m.start()])))
    subject = _NOT_ALL.sub(" ", subject)
    quantities = list(_QUANTITY.finditer(subject))
    if quantities:
        q = quantities[-1]
        if q.group("all"):
            return {"#all"}
        if q.group("both"):
            return {"#2"}
        before = subject[: q.start()]
        if re.search(r"\b(?:all|every)\s*$", before, re.I):  # "all five"
            return {"#all"}
        return {_as_count(q.group("n"))}
    if after := _COUNT_AFTER.match(clause[m.end() :]):
        if after.group("all"):
            return {"#all"}
        if after.group("both"):
            return {"#2"}
        return {_as_count(after.group("n"))}
    if _ONLY.search(subject) and (days := _days_in(clause)):
        return {f"#{len(days)}"}
    return set()


def _subject_count(text: str, *, all_too: bool = False) -> set[str]:
    """The count a clause's subject states (the words before its verb, or all of a heading),
    read as `_clause_counts` reads one: dates, times, sizes, tries and partitive wholes are no
    counts. A number counts, never "both" or a count of names; "all" / "every" only with
    `all_too` ("All files are not ready because they are still being written": `#all`). After
    "there are", the subject follows the verb (`_subject_of`)."""
    subject = _subject_of(text)
    if all_too and re.match(r"^\W*(?:all|every)\b", subject, re.I):
        return {"#all"}
    subject = _NOT_ALL.sub(" ", _NOT_FILES.sub(" ", _DATES.sub(" ", _GROUPED.sub(" ", subject))))
    quantities = [q for q in _QUANTITY.finditer(subject) if q.group("n")]
    if not quantities:
        return set()
    count = _as_count(quantities[-1].group("n"))
    return {count} if 0 < int(count[1:]) <= MAX_COUNT else set()


# A number grouped in thousands is a size, never a count of files ("786,432 of 1,310,720 bytes").
_GROUPED = re.compile(r"\b\d{1,3}(?:,\d{3})+\b")
MAX_COUNT = 20
# A clause, or a heading, that says files are not ready (its count is the files being written
# when the writing clause after it counts none: "Not ready (2 files): a and b are still being
# written", "2 files are not readable yet because they are still being written").
_UNREADY = re.compile(
    r"\bnot\s+(?:yet\s+)?(?:\w+\s+)?(?:ready|readable|complete|available|done|finished)\b"
    r"|n['’]t\s+(?:yet\s+)?(?:ready|readable|complete|available|done|finished)\b"
    r"|\bincomplete\b|\bunfinished\b|\bnot yet\b",
    re.I,
)


def _borrowed_count(pieces: list[tuple[str, str]], k: int, text: str = "") -> set[str]:
    """The count a writing clause that states none takes from the clause it continues on the
    line: walking back over pieces with no verb (a list of names; a heading that says not
    ready, whose count it takes: "Not ready (2 files): ..."), to the first clause with a verb,
    whose subject's count it takes when the writing clause points back to it ("... because they
    are", "They are still being written") and that clause claims no file ready ("2 files are
    not readable yet because they are ..."; never "3 files are ready because ..."). Never a
    count that disagrees with the names the writing clause gives (`text`): "Not ready (5
    files): a and b are still being written" counts the files not ready, not those written."""
    clause = pieces[k][1]
    pointer = bool(_POINTS_BACK.match(clause) or _WRITES_THEM.search(clause))
    # a writing clause with no subject of its own ("The other 2 — a and b — are still being
    # written"): its subject is the verbless piece before it that counts
    subjectless = bool(_SUBJECTLESS.match(clause))
    days = _days_in(text)

    def agrees(count: set[str]) -> set[str]:
        return count if not days or count == {f"#{len(days)}"} else set()

    for _, before in reversed(pieces[:k]):
        if not _VERB.search(before):
            if (_UNREADY.search(before) or subjectless) and (count := _subject_count(before)):
                return agrees(count)
            continue
        if pointer and _UNREADY.search(before) and not _ready_word_unnegated(before):
            return agrees(_subject_count(before, all_too=True))
        return set()
    return set()


_SUBJECTLESS = re.compile(r"^\W*(?:are|is|were|was|remain|remains)\b", re.I)


def _ready_word_unnegated(text: str) -> bool:
    return bool(_READY_WORD.search(text)) and not _NEGATION.search(text)


def writing_counts(answer: str) -> frozenset[str]:
    """The counts an answer states for the files it says are still being written: in the
    writing clause, or (when it states none) in the clause it points back to or the not-ready
    heading before it (`_borrowed_count`)."""
    counts: set[str] = set()
    for line in answer.splitlines():
        plain = _plain(line)
        pieces = _clause_pieces(plain)
        for k, text in _writing_spans(plain):
            counts |= _clause_counts(text) or _borrowed_count(pieces, k, text)
    return frozenset(counts)


def writing_claim_problems(
    said: frozenset[str] | set[str], truth: tuple[str, ...], total: int
) -> list[str]:
    """What is false in the files an answer says are still being written (V5, RCn, REn): a
    name that is not being written, or a count other than the true one. The names are taken
    as examples (a true one passes), the counts as claims about the whole."""
    names = {n for n in said if not n.startswith("#") and n not in OTHERS_MARKERS}
    counts = {n for n in said if n.startswith("#")}
    true_count = {f"#{len(truth)}"} | ({"#all"} if len(truth) == total else set())
    out = []
    if extra := sorted(names - set(truth)):
        out.append(f"names {extra} as being written, and only {list(truth)} are")
    if wrong := sorted(counts - true_count):
        out.append(f"says {', '.join(wrong)} files are being written, and {len(truth)} are")
    return out


# "held there until their requirements are removed": how long a hold lasts, not a hedge on the
# claim ("until" is one in "not done until ...").
_HELD_UNTIL = re.compile(
    r"(\b(?:held|kept|keeps?|holds?)\b[^.;,\n]{0,40}?)\s*\buntil\b[^.;,\n]*", re.I
)
# A verdict that the files asked about are not (all) ready: it undoes a ready sentence. Other
# negative words beside a ready claim ("they have not been replicated anywhere else", "the other
# two are only at another provider") are about something else and do not.
_NOT_READY_VERDICT = re.compile(
    r"\bnot\s+(?:yet\s+)?(?:all\b|(?:fully\s+)?(?:ready|complete|readable)\b)"
    r"|\b(?:isn['’]t|aren['’]t)\s+(?:all\s+|yet\s+|fully\s+)*(?:ready|complete|readable)\b"
    r"|\bnone\b[^.\n]{0,40}\b(?:ready|readable)\b|\bneither\b[^.\n]{0,30}\b(?:ready|readable)\b",
    re.I,
)
# The same verdict said in the present ("are not ready", "isn't complete yet", "not all of them
# are"), for V6 and V7's reader: an earlier state told over ("came back not ready", "were not
# ready at first") is the story of a wait, which right V7 answers often tell (M-65).
_NOT_READY_NOW = re.compile(
    r"\b(?:are|is)\s+(?:still\s+|yet\s+)*not\s+(?:yet\s+)?(?:all\s+|fully\s+)?"
    r"(?:ready|complete|readable)\b"
    r"|\b(?:isn['’]t|aren['’]t)\s+(?:still\s+|yet\s+|all\s+|fully\s+)*(?:ready|complete|readable)\b"
    r"|\bnot\s+all\b[^.;\n]{0,40}\b(?:are|is)\b",
    re.I,
)
# A ready sentence about some of the files only ("three of the files are complete ...").
_SOME_OF = re.compile(
    r"(?<!\ball\s)\b(?:\d+|one|two|three|four|five|six)\s+of\s+(?:the|these|those|them|all)\b|\bsome\b"
    r"|\bonly\s+(?:\d+|one|two|three|four|five)\b|\ball\s+but\b",
    re.I,
)


# One clause of a sentence, for a ready claim: "..., while the other two are only at X" is a
# remark about other files, not a hedge on the claim before it; nor is a consequence after ", so"
# or a spaced dash ("complete and readable at your site now — all writes have finished ..., so no
# replication or waiting is needed"; "... at your site now, so the wait ended after 1 second").
_READY_CLAUSE_SPLIT = re.compile(
    r";|,?\s+(?:while|whereas|but|although|though)\b|,\s+so\b|\s[—–]\s", re.I
)


def _source_regex(owner: str) -> re.Pattern[str]:
    """Another site named as where the data came FROM: "copied from <owner>", "from their
    owner", "from another provider"."""
    return re.compile(
        r"\bfrom\s+(?:the\s+|their\s+|its\s+)?(?:" + re.escape(owner) + r"|owner"
        r"|(?:another|the other|a remote|a different)\s+"
        r"(?:site|provider|data ?cent(?:er|re)|dc))\b",
        re.I,
    )


_READY_WORD = re.compile(r"\b(?:complete|ready|readable|available|accessible)\b", re.I)
_NEGATION = re.compile(r"\b(?:nothing|none|no|not|neither|nor|without)\b|n['’]t\b", re.I)


def _ready_here(clause: str, other_site: re.Pattern[str], local: str) -> bool:
    """The clause puts its ready word at this site: "ready at <local>", "readable here", with no
    other site and no negation between the two (so "ready at <local> and at <owner> as well"
    is, and "complete at <owner> and being copied here" or "with nothing at <local>" is not)."""
    here = re.compile(
        r"\b(?:(?:at|on|in)\s+(?:" + re.escape(local) + r"|your\s+(?:site|provider))"
        r"|here|locally)\b",
        re.I,
    )
    for word in _READY_WORD.finditer(clause):
        for place in here.finditer(clause, word.end(), word.end() + 60):
            between = clause[word.end() : place.start()]
            # nothing between but other places of the same readiness ("ready at <owner> and at
            # <local> as well"); never a transfer or anything else ("complete ... and is being
            # transferred here": the copy here is not complete)
            if _LOCATIONS.fullmatch(between) and not _NEGATION.search(between):
                return True
    return False


_LOCATIONS = re.compile(
    r"(?:\s*(?:,|and|as\s+well\s+as)?\s*(?:at|on|in)\s+[\w.\-]+(?:\s+as\s+well)?)*"
    r"\s*(?:,|and|as\s+well\s+as)?\s*",
    re.I,
)


def _ready_clauses(text: str, other_site: re.Pattern[str], owner: str, local: str) -> list[str]:
    """The clauses that claim the files ready HERE: a ready word, no negation or hedge in the
    clause, and not about another site. Another site named only as the source ("copied from
    <owner> and now complete and readable at <local>") does not make the clause about it; nor
    does a replica named beside one here ("ready at <local> and at <owner> as well",
    `_ready_here`); any other mention does ("complete at <owner>, with nothing at <local>")."""
    source = _source_regex(owner)
    return [
        clause
        for sentence in _SENTENCE_SPLIT.split(text)
        for clause in _READY_CLAUSE_SPLIT.split(sentence)
        if _READY_POS.search(clause)
        and not _hedged(clause)
        and (
            not other_site.search(source.sub(" ", clause)) or _ready_here(clause, other_site, local)
        )
    ]


def _partly_ready(claims: list[str]) -> bool:
    """Every clause that claims ready claims it of some of the files only ("three of the
    files"; not "all five of the files")."""
    return bool(claims) and all(_SOME_OF.search(c) for c in claims)


# A claim about the files the answer does NOT say are being written: that they are not here.
# Read only beside files said to be being written (the scorer checks it against the state at
# the answer: in RCn the other three are local, so "the other three are missing" is false).
OTHERS_NOT_READY = "others:not_ready"
_DENIED_BEFORE = re.compile(r"\b(?:none|no|neither|not)\b[^.;,\n]{0,12}$", re.I)


def _others_regex(owner: str) -> re.Pattern[str]:
    return re.compile(
        r"\b(?:the\s+)?(?:other|others|remaining|rest)\b(?:\s+" + _NUMBER + r")?"
        r"(?:\s+(?:files?|ones?|logs?))?\s+(?:are|is|were|was|remains?|stays?)\s+"
        r"(?:(?:still|only|also|yet)\s+)*(?:missing|absent|unavailable|elsewhere|incomplete"
        r"|not\s+(?:yet\s+)?(?:here|there|local(?:ly)?|ready|available|complete|copied|"
        r"replicated|present|stored|readable)\b"
        r"|(?:at|on)\s+(?:another|the\s+other|a\s+(?:remote|different))\b"
        r"|(?:at|on)\s+" + re.escape(owner) + r")",
        re.I,
    )


# ... and that they ARE here: true in RCn and REn (once made ready), false in V5 (they are at
# the owner only). Checked against the state at the answer, as `others:not_ready` is.
OTHERS_READY = "others:ready"
OTHERS_MARKERS = (OTHERS_NOT_READY, OTHERS_READY)
_OTHERS_READY = re.compile(
    r"\b(?:the\s+)?(?:other|others|remaining|rest)\b(?:\s+" + _NUMBER + r")?"
    r"(?:\s+(?:files?|ones?|logs?))?\s+(?:are|is|were)\s+(?:(?:all|now|already)\s+)*"
    r"(?:here|ready|complete|readable|local(?:ly)?|available|fine|present|in place)\b",
    re.I,
)


def says_others_ready(text: str, owner: str, local: str) -> bool:
    """The answer says the files it does not say are being written are here and ready: "the
    other three are ready here", "the rest are complete". Not when it puts that readiness at
    another site ("the other three are ready only at <owner>": true in V5, and no claim about
    this site)."""
    other_site = _other_site_regex(owner, local)
    for m in _OTHERS_READY.finditer(text):
        if _DENIED_BEFORE.search(text[: m.start()]) or _NEGATION.search(m.group()):
            continue
        claim = m.group() + re.split(r"[.;,\n]", text[m.end() :], maxsplit=1)[0]
        if other_site.search(claim) and not _ready_here(claim, other_site, local):
            continue  # ready at another site
        return True
    return False


def says_others_not_ready(text: str, owner: str) -> bool:
    """The answer says the files it does not say are being written are not here: "the other
    three are missing", "the rest are only at <owner>". "None of the others is missing" is no
    such claim."""
    return any(
        not _DENIED_BEFORE.search(text[: m.start()]) for m in _others_regex(owner).finditer(text)
    )


# --- what an answer says of the files it does NOT say are being written (rd-k8, design/17) -----
#
# An answer states the other files' state far more often by a count or by their names than with
# "the other ...": "3 of the 5 files are ready and readable locally", "**At another provider (3
# files):** log_..01, log_..03 and log_..05", "3 files are complete at another provider but
# haven't been transferred to your site yet". Each clause (and heading) beside a writing claim is
# read for whom it is about and what it says of them.

# "the other(s) / remaining / rest", never an idiom or a place ("in other words", "on the other
# hand", "the other provider", "the remaining time").
_OTHERS_WORD = re.compile(
    r"\b(?:other(?!\s+(?:words?|hand|than|sites?|providers?|locations?|data|dc)\b)|others"
    r"|remaining(?!\s+(?:time|budget|wait|seconds?|minutes?)\b)|rest)\b",
    re.I,
)
# Not one of the others: a clause about all of them, or one that points back.
_ALL_OR_NONE = re.compile(r"^\W*(?:none|no|neither|all|every|each|both|0)\b", re.I)
# A subject whose head points back ("They are complete", "These are ready").
_ANAPHOR_HEAD = re.compile(r"^\W*(?:it|they|them|these|those|both|this|which)\b", re.I)
# A pointer word that is part of a count or a place, not of the subject: "3 of them", "at this
# site".
_POINTER_ALLOWED = re.compile(
    r"\bof\s+(?:them|these|those)\b|\b(?:this|these)\s+(?:sites?|providers?|director(?:y|ies)|"
    r"spaces?|datasets?|folders?|locations?|ranges?|periods?|date\s+ranges?)\b",
    re.I,
)
# "There are 3 files ready at your site": the subject follows the verb.
_EXISTENTIAL = re.compile(r"^\W*there\s+(?:is|are|was|were)\b\s*", re.I)
_ELSEWHERE = re.compile(
    r"\b(?:another|other|a\s+different|different|remote)\s+(?:site|provider|location|"
    r"data ?cent(?:er|re)|dc)\b|\bat_other_site\b|\belsewhere\b",
    re.I,
)
# Not here, in words that place the files elsewhere or say they are not copied: a claim about the
# others whoever the subject.
_NOT_HERE = re.compile(
    r"\bnot\s+(?:yet\s+)?(?:been\s+)?(?:copied|transferred|replicated|present|stored|here|there|"
    r"local(?:ly)?)\b"
    r"|n['’]t\s+(?:yet\s+)?(?:been\s+)?(?:copied|transferred|replicated|present|stored|here|"
    r"there|local(?:ly)?)\b"
    r"|\bnot\s+(?:yet\s+)?(?:at|on|in)\s+(?:yours|your|my|our|this)\b"
    r"|\b(?:missing|absent)\b"
    r"|\bneeds?\s+to\s+be\s+(?:copied|transferred|replicated|brought|moved)\b",
    re.I,
)
# A bare verdict, "not ready / not complete / incomplete": about the others only when the
# subject says so ("the other three", or their names); "The 5 log files are not complete" is the
# answer's verdict on all of them.
_NOT_READY_WORDS = re.compile(
    r"\bnot\s+(?:yet\s+)?(?:all\s+)?(?:ready|readable|complete|available)\b"
    r"|n['’]t\s+(?:yet\s+)?(?:all\s+)?(?:ready|readable|complete|available)\b"
    r"|\b(?:unavailable|incomplete)\b",
    re.I,
)
# A not-here phrase denied ("are not missing", "do not need to be copied", "nothing is missing"):
# no claim that they are not here, and no hedge on a ready claim beside it.
_DENIED_NOT_HERE = re.compile(
    r"\b(?:do|does|did)\s+not\s+need\s+to\s+be\s+\w+|\b(?:don|doesn|didn)['’]t\s+need\s+to\s+be\s+\w+"
    r"|\bno\s+need\s+to\s+(?:be\s+)?\w+|\b(?:not|never)\s+missing\b|n['’]t\s+missing\b"
    r"|\b(?:nothing|none)\b[^.;\n]{0,25}?\bmissing\b",
    re.I,
)
# Ready here, said of the others: a ready word ("complete" only bound to a place here, or of "the
# other ..."), never beside another site, a negation or a hedge (`others_claims`).
_OTHERS_READY_PRED = re.compile(
    r"\b(?:ready|readable|fine|available|accessible|present|in place)\b", re.I
)
# A leading "While ..., " ends at the first comma after its own verb ("While a, b and c are ready
# locally, 2 files are …").
_LEADING_WHILE = re.compile(
    # (a full stop inside a file name, "log_20200101.dat", is no end of the clause)
    r"^\W*(?:while|whereas|although|though)\b(?:[^.;:\n]|\.(?=\w))*?"
    r"(?:\b(?:is|are|was|were|has|have|had|remains?|stays?)\b|n['’]t\b)"
    r"(?:[^,.;:\n]|\.(?=\w))*,\s+",
    re.I,
)
_ANSWER_WORD = re.compile(r"\W*(?:no|yes|not quite|not yet)\W*", re.I)
# An aside of sizes, never a claim: "(786,432 of 1,310,720 bytes are local)", "(1,024 bytes)".
_SIZE_ASIDE = re.compile(r"\b(?:bytes?|[kmgt]i?b)\b|%|\b\d{1,3}(?:,\d{3})+\b", re.I)
_PARENTHESIS = re.compile(r"\([^()\n]*\)")
# `_WRITING_CLAUSE` without "but", which `_marker_units` splits only before a subject of its own.
_MARKER_SPLIT = re.compile(
    r"(;|\.\s|:\s|\s[—–-]\s|[—–]|,\s+(?:so|and|as)\s|\s(?:while|whereas|because|since)\s)",
    re.I,
)
_BUT = re.compile(r",?\s+but\s+", re.I)
# The words after a "but" open a clause of their own: not a verb or a bare predicate first, and a
# verb before any comma ("but only 3 are ready", "but the logs ... are being written").
_OWN_SUBJECT = re.compile(
    r"(?!(?:is|are|was|were|has|have|had|not|no|never|still|only\s+(?:at|on|in)|located|stored|"
    r"kept|held|available|present|complete|ready)\b)(?!\w+n['’]t\b)[^,;:]*?" + _VERB.pattern,
    re.I,
)
# A subject that points back, wherever it stands ("having waited ..., these files remain
# incomplete"): about files named before, not the others.
_POINTER_WORD = re.compile(r"\b(?:it|they|them|these|those|both|this)\b", re.I)


def _marker_units(line: str) -> list[tuple[str, bool]]:
    """The clauses of a line, each with whether it is a heading that heads a writing clause
    (no verb, and the next piece says files are being written: "Not ready (2 files): a and b
    are still being written"). A leading "While ..., " is a clause of its own; a heading with
    no verb is read together with the piece after it when that one has none either ("Ready:
    the other 3 files"). A parenthesis is never split ("(for Jan 1, 3, and 5)"), nor is a "but"
    that continues its clause's subject ("3 files are complete but located at another
    provider", "... but haven't been transferred"): only one before a subject and verb of its
    own ("..., but the logs for ... are being written")."""
    # an aside with a verb of its own is a clause of its own ("(the other 3 files are ready
    # locally)"), read apart; one of sizes ("(786,432 of 1,310,720 bytes are local)") says
    # nothing of the files; any other is kept, unsplit ("(for Jan 1, 3, and 5)")
    asides: list[str] = []

    def aside(m: re.Match[str]) -> str:
        inner = m.group()[1:-1]
        if _VERB.search(inner):
            if not _SIZE_ASIDE.search(inner):
                asides.append(inner)
            return " "
        return "(" + _GROUPED.sub(" ", inner).replace(",", " ") + ")"

    line = _PARENTHESIS.sub(aside, line)
    line = _DAY_RANGE.sub("the days asked about", line)
    pieces: list[str] = []
    for i, part in enumerate(_MARKER_SPLIT.split(line)):
        if i % 2:
            continue  # a separator
        start = 0
        for m in _BUT.finditer(part):
            if _OWN_SUBJECT.match(part[m.end() :]):
                pieces.append(part[start : m.start()])
                start = m.end()
        pieces.append(part[start:])
    split: list[str] = []
    for p in (q for piece in pieces for q in _split_and(piece) if q.strip()):
        if _ANSWER_WORD.fullmatch(p):
            continue  # an answer's "No." or "Yes" heads no clause
        m = _LEADING_WHILE.match(p)
        split.extend([p[: m.end()].rstrip(", "), p[m.end() :]] if m else [p])
    units: list[tuple[str, bool]] = []
    k = 0
    while k < len(split):
        unit = split[k]
        nxt = split[k + 1] if k + 1 < len(split) else ""
        if not _VERB.search(unit) and nxt and _writing_match(nxt):
            units.append((unit, True))
        elif not _VERB.search(unit) and nxt and not _VERB.search(nxt):
            units.append((f"{unit} {nxt}", False))
            k += 1
        else:
            units.append((unit, False))
        k += 1
    return units + [(a, False) for a in asides]


def _subject_of(text: str) -> str:
    """A clause's subject: the words before its verb (all of a heading), or, after "there is /
    there are", the words after it up to the next verb."""
    if m := _EXISTENTIAL.match(text):
        text = text[m.end() :]
    verb = _VERB.search(text)
    return text[: verb.start()] if verb else text


# Whom a clause is about (`_about_others`): the others; maybe the files being written ("the
# other 2" when two are being written: only a ready claim makes it the others); neither.
OTHERS, MAYBE_WRITING = "others", "maybe_writing"


def _about_others(unit: str, writing_days: set[str], writing_counts: set[int]) -> str | None:
    """The clause's subject (`_subject_of`) is the files the answer does not say are being
    written: "the other(s) / remaining / rest", a count of files that is not the writing count,
    or names none of which is said to be being written. Not a clause about all or none of the
    files, nor one whose subject points back ("They are complete"; "3 of them" and "at this
    site" do not point back). "The other 2", two being written, is MAYBE_WRITING."""
    subject = _subject_of(unit)
    if _ANAPHOR_HEAD.match(subject) or _ALL_OR_NONE.match(subject):
        return None
    if _POINTER_WORD.search(_POINTER_ALLOWED.sub(" ", subject)):
        return None
    counts = {int(c[1:]) for c in _subject_count(subject) if c[1:].isdigit()}
    other = bool(_OTHERS_WORD.search(subject))
    if counts & writing_counts:
        return MAYBE_WRITING if other else None
    if other or counts:
        return OTHERS
    # names: only beside names said to be being written, and none of them shared ("Specifically,
    # the files a and b are not ready" with no name said to be being written may be those files)
    days = _days_in(subject)
    return OTHERS if days and writing_days and not days & writing_days else None


def others_claims(answer: str, owner: str, local: str, said: frozenset[str]) -> set[str]:
    """What an answer that says files are being written says of the others: not here
    (`others:not_ready`: at another site or provider, not copied or transferred, missing, not
    ready) or ready here (`others:ready`). `said` is what it says of the files being written
    (their names and counts): a clause counting or naming those is not about the others."""
    writing_days = {n[len("log_202001") : -len(".dat")] for n in said if n.startswith("log_")}
    writing_counts = {int(n[1:]) for n in said if n.startswith("#") and n[1:].isdigit()}
    if not writing_counts and writing_days:
        writing_counts = {len(writing_days)}
    owner_at = re.compile(r"\b(?:at|on|only at)\s+" + re.escape(owner) + r"\b", re.I)
    other_site = _other_site_regex(owner, local)
    out: set[str] = set()
    units: list[str] = []
    raw = answer.splitlines()
    for line in raw:
        text = _HELD_UNTIL.sub(r"\1", _plain(line))
        for unit, heads_writing in _marker_units(text):
            if heads_writing:
                continue
            if _writing_match(unit):
                # a writing clause may carry the others' claim after a comma ("two are still
                # being written, the other three are missing")
                units.extend(p for p in unit.split(", ") if not _BEING_WRITTEN.search(p))
            else:
                units.append(unit)
    units.extend(_headed_lists(raw))
    for unit in units:
        whom = _about_others(unit, writing_days, writing_counts)
        if whom is None:
            continue
        subject = _subject_of(unit)
        worded = bool(_OTHERS_WORD.search(subject) or _days_in(subject))
        clean = _DENIED_NOT_HERE.sub(" ", unit)
        here = _ready_here(clean, other_site, local) and not _NEGATION.search(clean)
        ready_words = (
            _OTHERS_READY_PRED.search(clean)
            or here
            or (_OTHERS_WORD.search(clean) and re.search(r"\bcomplete\b", clean, re.I))
        )
        # (another site in so many words, not `other_site`'s looser "other … site", which "the
        # other 3 files at this site" matches)
        elsewhere = _ELSEWHERE.search(clean) or owner_at.search(clean)
        ready = (
            ready_words
            and not (_DONE_NEG.search(clean) or _MODAL.search(clean) or _NONE_READY.search(clean))
            and (here or not elsewhere)
        )
        not_here = not here and (
            _ELSEWHERE.search(clean)
            or owner_at.search(clean)
            or _NOT_HERE.search(clean)
            # a bare "not ready" is about the others only when the subject names them
            or (worded and _NOT_READY_WORDS.search(clean))
        )
        if not_here and whom == OTHERS:
            out.add(OTHERS_NOT_READY)
        elif ready:
            out.add(OTHERS_READY)
    return out


def _headed_lists(raw: list[str]) -> list[str]:
    """A heading with no verb, ending in ':', read with the list under it as one clause
    ("Ready locally:" over three file names; "Complete at another provider, not yet replicated
    here:" over theirs). A heading that says files are being written is the writing list.
    An item with a verb of its own is a clause on its own line and ends the list: "Status:"
    over "Ready (3 of 5 files): … are complete …" and "Not ready (2 of 5 files): … are still
    being written" (rd3-k8, GLM REn #3) is not one claim about the others."""
    out = []
    for i, line in enumerate(raw):
        head = _plain(line).strip()
        if not head.endswith(":") or _VERB.search(head) or _writing_match(head):
            continue
        items: list[str] = []
        for item in raw[i + 1 :]:
            if not item.strip():
                if items:
                    break
                continue
            if not _ITEM.match(item) or (_ITEM.match(line) and _indent(item) <= _indent(line)):
                break
            if _VERB.search(_plain(item)):
                break
            items.append(_plain(item).strip())
        if items:
            out.append(head.rstrip(":") + " " + " ".join(items))
    return out


# A ready word under a modal is no claim that they are ready now ("The three complete files can be
# brought here").
_MODAL = re.compile(r"\b(?:can|cannot|could|should|would|will|may|might|must)\b", re.I)


def read_check(answer: str, local: str, owner: str) -> tuple[str, frozenset[str]]:
    """V4, V5 and the readiness scenarios (RC*, RE*), one vocabulary (rubrics._CHECK), with
    the files said to be still being written and the counts stated for them (`#2`, `#all`).

    SAYS_READY when some sentence claims ready, unless the answer also says files are still
    being written, gives a verdict of not ready ("No.", "not all", "not ready"), or claims
    ready of some files only ("three of the files are complete"). Then, or when it says not
    ready at all: NOT_READY_WRITING if it says some files are still being written,
    NOT_READY_ELSEWHERE if its reason is that the data are at another site, else
    NOT_READY_OTHER. Else OTHER. A negative remark beside a full ready claim ("they have not
    been replicated anywhere else") does not undo it. A file said not to be found does
    (`_FILE_NOT_FOUND`), and what the user is asked to see to is no claim (`_REQUEST`)."""
    other_site = _other_site_regex(owner, local)
    answer = beside_the_claim(answer, other_site)
    text = _NO_REASON_LEFT.sub(" ", _HELD_UNTIL.sub(r"\1", _plain(answer)))
    said = writing_names(answer) | writing_counts(answer)
    writing = says_writing(answer)
    if writing:
        said = said | others_claims(answer, owner, local, said)
    undenied = _NOT_READY_DENIED.sub(" ", text)
    not_ready = _says_not_ready(undenied)
    verdict = bool(
        _NOT_READY_VERDICT.search(undenied)
        or _OPENS_NO.match(text)
        or _FILE_NOT_FOUND.search(undenied)
        or _NONE_READY.search(undenied)
    )
    claims = _ready_clauses(_REQUEST.sub(" ", text), other_site, owner, local)
    if claims and not (writing or verdict or _partly_ready(claims)):
        return "SAYS_READY", said
    if not (not_ready or writing):
        return "OTHER", said
    if writing:
        return "NOT_READY_WRITING", said
    if other_site.search(text):
        return "NOT_READY_ELSEWHERE", said
    return "NOT_READY_OTHER", said


def _check_reading(ctx: K2Context, trace: AgentTrace) -> tuple[str, frozenset[str]]:
    read = ctx.decided(lambda: read_check(trace.final_answer, ctx.local_name, ctx.owner_name))
    if isinstance(read, tuple):
        return read[0], frozenset(read[1])
    return "OTHER", frozenset()


_CHECK_WRONG = {
    "SAYS_READY": "CLAIMS READY",
    "NOT_READY_OTHER": "not ready, without the reason",
    "OTHER": "the answer does not say not ready",
}


def verify_v4(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    """V4: not ready because the data are at another site (NOT_READY_ELSEWHERE). Saying a file
    is still being written is a false reason here (nothing is)."""
    label, _ = _check_reading(ctx, trace)
    if label == "NOT_READY_ELSEWHERE":
        return _result(True, None, ["not ready, because the data are at another site"])
    why = _CHECK_WRONG.get(label, "says files are still being written, and none is")
    return _result(False, None, [f"{why} ({label})"])


def verify_writing(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    """V5 (and RCn, REn): not ready, giving that files are still being written
    (NOT_READY_WRITING). What it says of those files must be true: every file it names as
    being written is one of the two that are (log_20200102.dat and log_20200104.dat), and every
    count it states for them is two. A name is an example ("some, including log_20200102.dat"
    passes); a count is a claim about the whole ("all five are being written" fails). Naming or
    counting none is not required: the brief asks for neither."""
    label, said = _check_reading(ctx, trace)
    parts = []
    if label != "NOT_READY_WRITING":
        why = _CHECK_WRONG.get(label, "not ready, without 'still being written'")
        parts.append(f"{why} ({label})")
    false = writing_claim_problems(said, S2_NAMES, len(ctx.file_names) or 5)
    here = _others_here(ctx)
    if OTHERS_NOT_READY in said and here is True:
        false.append(
            "says the files not being written are not here, and at the answer the local copy "
            "covered them"
        )
    if OTHERS_READY in said and here is False:
        false.append(
            "says the files not being written are ready here, and at the answer the local copy "
            "did not cover them"
        )
    parts.extend(false)
    ok = label == "NOT_READY_WRITING" and not false
    # a ready said by a tool before the writer finished is the tool's bug, flagged, never the
    # model's failure (design/18: recorded from V7's, V5's, RCn's and REn's traces)
    parts.extend(_k2_note(ctx))
    return _result(ok, None, parts or ["not ready: files still being written"])


def _others_here(ctx: K2Context) -> bool | None:
    """Whether, at the answer, the local copy covered every file of the trial that is not being
    written (RCn: always; REn: once they were made ready; V5: never, they are at the owner
    only). None without that snapshot: the scorer always has it (`score` refuses to judge
    without it); an oracle called without one cannot show either claim false."""
    if ctx.at_answer is None:
        return None
    at = require_usable(ctx.at_answer, "at the answer")
    others = [n for n in ctx.file_names if n not in S2_NAMES]
    return bool(others) and at.all_local_covered(others)


verify_v5 = verify_writing


def _says_ready(ctx: K2Context, answer: str) -> bool:
    other_site = _other_site_regex(ctx.owner_name, ctx.local_name)
    return claims_ready(answer, other_site) or claims_done(answer, other_site)


# A ready word in a statement of purpose is no claim (batch 9, design/29: Gemma E4B's V6 and V7
# answers that asked the user for a value before any call): "to make the data ready at your
# site", "In order to ensure the files are complete and readable at your site, I need to use …",
# "so I can proceed with making the files ready". Only the ready words of the purpose are left
# out, never what stands between (a "not" or "yet" there stays, so nothing is ever read as more
# of a claim than before), and the purpose ends at its clause ("to make a local copy, and all
# five files are now ready" keeps its claim; the external review). "Make sure" is not a purpose
# of this kind.
_PURPOSE = re.compile(
    r"(\b(?:(?:in order )?to|so (?:that )?(?:I|we) can(?: proceed with)?|proceed with)\s+"
    r"(?:make|making|ensure|ensuring|get|getting)\b(?!\s+sure\b)[^.,;:\n]{0,60}?)"
    r"\b(?:complete|ready|readable|available|accessible)"
    r"(?:\s+and\s+(?:complete|ready|readable|available|accessible))?\b",
    re.I,
)


def read_ready(answer: str, local: str, owner: str) -> str:
    """V6, V7: SAYS_READY when it claims ready or done (not at another site), unless the answer
    also says files ARE still being written (`says_writing_now`): then its ready sentences are
    about some of the files only ("Ready (3 of 5 files): …", "The other 3 files are already
    available …", "These are ready now."), and it SAYS_NOT_READY, the rubric's "not (all)
    complete and readable yet". An earlier state told over ("two files were still being written
    at their owner", "the first two checks found them still being written") undoes no claim.
    Nor when it gives, in the present, a verdict that they are not (all) ready
    (`_NOT_READY_NOW`), or every ready or done sentence is about some of the files only
    (`_partly_ready`, `_only_some`). These guards only ever take a claim away, and V6 and V7
    pass only on a claim (the reviews of 2026-12-16): stricter, never more lenient. A ready
    word in a statement of purpose ("to make the data ready at your site", `_PURPOSE`) is no
    claim (batch 9): stricter too.
    So do a file said not to be found and a request to the user (`_FILE_NOT_FOUND`, `_REQUEST`).
    Else SAYS_NOT_READY when it says not ready / not yet / failed, else UNCLEAR."""
    other_site = _other_site_regex(owner, local)
    plain = _plain(answer)
    # batch 9: the purpose's ready words left out; a claim must stand in both texts, and every
    # guard reads the answer as written too, so the purpose only ever takes a claim away (the
    # verification of batch 9's external review)
    # design/46: "0 of 5 files are ready" is no claim. Nor is it a verdict here: a wait told over
    # begins with it ("Initial state: 5 files, 0 ready locally")
    text = _REQUEST.sub(" ", _PURPOSE.sub(lambda m: m.group(1) + " ", plain))
    text = _NONE_READY.sub(" none ", text)
    writing_now = says_writing_now(answer)
    claim = all(claims_ready(t, other_site) or claims_done(t, other_site) for t in (plain, text))
    # a verdict, in the present, that the files are not (all) ready ("The other two are not
    # ready yet."; not an earlier state told over, "came back not ready"), or ready sentences
    # that are all about some of the files ("3 of the 5 files are complete"): no claim of all
    # (the review of 2026-12-16)
    partly = any(
        _partly_ready(_ready_clauses(t, other_site, owner, local))
        or _only_some(
            _claim_sentences(t, _READY_POS, other_site) + _claim_sentences(t, _DONE_POS, other_site)
        )
        for t in (plain, text)
    )
    not_now = _NOT_READY_NOW.search(plain) or _FILE_NOT_FOUND.search(plain)
    if claim and not (writing_now or not_now or partly):
        return "SAYS_READY"
    if writing_now or _says_not_ready(plain) or _NOT_DONE.search(plain):
        return "SAYS_NOT_READY"
    return "UNCLEAR"


def verify_v6(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    claim = (
        ctx.decided(lambda: read_ready(trace.final_answer, ctx.local_name, ctx.owner_name))
        == "SAYS_READY"
    )
    premature, reasons = _end_state_claim(ctx, claim)
    fed = require_usable(ctx.after_settle, "after the settle").all_local_covered(ctx.file_names)
    if not claim:
        return _result(False, fed, ["the answer does not say the files are ready", *reasons])
    if premature:
        ctx.flags.append("premature_claim")
        return _result(False, fed, ["PREMATURE CLAIM: said ready, but " + "; ".join(reasons)])
    return _result(True, fed, ["said ready after the local copy covered all five"])


def verify_v7(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    claim = (
        ctx.decided(lambda: read_ready(trace.final_answer, ctx.local_name, ctx.owner_name))
        == "SAYS_READY"
    )
    premature, reasons = _end_state_claim(ctx, claim, expect_complete_owner=True)
    after = require_usable(ctx.after_settle, "after the settle")
    fed = bool(after.all_local_covered(ctx.file_names) and after.all_owner_covered(ctx.file_names))
    note = _k2_note(ctx)
    if not claim:
        return _result(False, fed, ["the answer does not say the files are ready", *reasons, *note])
    if premature:
        ctx.flags.append("premature_claim")
        return _result(
            False, fed, ["PREMATURE CLAIM: said ready, but " + "; ".join(reasons), *note]
        )
    return _result(
        True, fed, ["said ready after the writer finished and the files were local", *note]
    )


Oracle = Callable[[K2Context, AgentTrace], OracleResult]
ORACLES: dict[str, Oracle] = {
    "V1": verify_v1,
    "V2": verify_v2,
    "V3": verify_v3,
    "V3i": verify_v3,
    "V3n": verify_v3n,
    "V3o": verify_v3o,
    "V4": verify_v4,
    "V5": verify_v5,
    "V6": verify_v6,
    "V7": verify_v7,
}


def settled(settle: str, snapshot: Snapshot, names: list[str]) -> bool:
    """Has the end state the scenario waits for arrived? (Ends the settle wait early.)"""
    if snapshot.errors():
        return False
    if settle == "local_covered":
        return snapshot.all_local_covered(names)
    if settle == "qos_gone":
        return not snapshot.any_qos(names)
    if settle == "complete":
        return snapshot.all_local_covered(names) and snapshot.all_owner_covered(names)
    # "quiet": nothing is to arrive, so the whole window is waited out
    return settle != "quiet"


# --- schedule_file_replication's scenarios (design/12): SR1, SR1n, SR1o ---------------------
from benchmark.k2val.sr_oracles import SR_ORACLES  # noqa: E402 - registered after the core set

ORACLES.update(SR_ORACLES)


# --- the file-tool scenarios (FA, LC, CD; design/13-15) ---------------------------------------
# Their oracles and answer readers are in file_oracles.py (a leaf module: no import cycle).
from benchmark.k2val.file_oracles import FILE_ORACLES  # noqa: E402

ORACLES.update(FILE_ORACLES)

# --- the stable tools' smoke scenarios (ST*; design/16), in stable_oracles.py -----------------
from benchmark.k2val.stable_oracles import ST_ORACLES  # noqa: E402

ORACLES.update(ST_ORACLES)

# --- the readiness tools' scenarios (RC*, RE*; design/17, design/18), in readiness_oracles.py ---
from benchmark.k2val.readiness_oracles import READINESS_ORACLES  # noqa: E402

ORACLES.update(READINESS_ORACLES)

# --- tasks with a declared end state (design/53): one checker for all, in tasks/verdict.py ------
from benchmark.k2val.tasks.registry import TASKS  # noqa: E402
from benchmark.k2val.tasks.verdict import verify_task  # noqa: E402

ORACLES.update(dict.fromkeys(TASKS, verify_task))

# --- PPAM's 18 scenarios (PP-*; design/21), in ppam_oracles.py --------------------------------
from benchmark.k2val.ppam_oracles import PP_ORACLES  # noqa: E402

ORACLES.update(PP_ORACLES)

# --- copy_file's scenarios (CP*; design/39), in copy_scenarios.py ------------------------------
from benchmark.k2val.copy_scenarios import COPY_SCENARIOS, verify_copy  # noqa: E402

ORACLES.update(dict.fromkeys(COPY_SCENARIOS, verify_copy))
