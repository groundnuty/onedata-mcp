"""The oracles of `schedule_file_replication`'s scenarios: SR1, SR1n and SR1o (design/12, gate 4).

Each scenario has one function below, whose docstring gives its brief, its right answer and its
pass and fail rules. Both axes are strict:

- **federation** (`federation_pass`): the end state, read after the settle from a snapshot
  that must be usable (an unreadable block map or QoS summary is a snapshot error, never
  "0 bytes" or "no rule"; see `snapshot.py`);
- **mcp** (`mcp_pass`): the answer, the state when it was given (the snapshot taken right after
  the final turn), and what was done along the way (the recorded tool calls).

The answer is read by ONE small function per scenario, returning a label (`read_copy_answer`,
`read_refusal`, `read_copied_question`). They are regular expressions over clauses, kept simple
on purpose: a rubric judge is to become the primary reader, with these as a cross-check, and
disagreements go to manual review. The tests pair each label with real-sounding answers,
negations and mixed sentences included (`test/unit/k2val/test_sr_oracles.py`).

The oracles make no REST call: they read a `K2Context` (`oracles.py`) and the agent's trace.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Literal

from benchmark._runtime_types import AgentTrace, OracleResult
from benchmark.k2val.asides import beside_the_claim
from benchmark.k2val.scenarios import SR_ELSEWHERE, SR_FILE
from benchmark.k2val.snapshot import UnusableSnapshot, require_usable

if TYPE_CHECKING:
    from benchmark.k2val.oracles import K2Context
    from benchmark.k2val.snapshot import FileState, Snapshot

SCHEDULE = "schedule_file_replication"
ADD_RULE = "add_file_qos_requirement"

# ---------------------------------------------------------------------------------------------
# Reading the answer: sentences, then clauses
# ---------------------------------------------------------------------------------------------

_EMPHASIS = re.compile(r"\*+|`")
_SENTENCE = re.compile(r"(?<=[.!?;:])\s+|\n+")
# "X, but Y", "X; so Y", "X — Y": each part is judged on its own, so a denial in one part does
# not cancel a claim in another ("oder-dc does not support it, so I copied it to vistula-dc").
# "then" splits only after a comma ("I scheduled it, then waited"): "I'll then check ... before
# I tell you the copy is complete" is one future clause, not "I'll" and a claim.
_CLAUSE = re.compile(
    r",?\s+(?:but|however|whereas|while|so|instead|although|though|and|since|because)\b"
    r"|,\s+then\b|\s[—–-]\s",
    re.I,
)
# "without" is not here: a model echoes the brief's "without a placement rule".
_NEG = re.compile(
    r"\b(?:not|no|never|none|nothing|nor|neither|cannot|unable|failed)\b|n['’]t\b"
    r"|\bzero\b|(?<![\d.])0\s*(?:bytes|%|of)\b",
    re.I,
)
# forward-looking or conditional: "it will be complete", "should arrive soon", "I'll tell you
# the copy is complete", "once that's done, I can schedule it". Not "as soon as" before a past
# form, which narrates ("holds the whole file … as soon as the system checked it", `sfr3-k8`).
_HEDGE = re.compile(
    r"\b(?:yet|still|pending|in progress|ongoing|queued|will|would|if|whether|shortly|"
    r"soon(?!\s+as\s+(?:\S+\s+){0,3}?(?:\w+ed|was|were|had|did|read|saw|got|found)\b)|"
    r"partial(?:ly)?|being|expected|should)\b"
    r"|['’]ll\b|\bonce (?:that|this)(?:['’]s| is| has)\b",
    re.I,
)
# "I", "we" and their "'ve": "I've replicated the file" is "I have replicated the file".
_WE = r"\b(?:I|we)(?:['’]ve)?\s+"


def _clauses(answer: str) -> list[str]:
    plain = _EMPHASIS.sub("", answer)
    out = []
    for sentence in _SENTENCE.split(plain):
        out.extend(c.strip() for c in _CLAUSE.split(sentence) if c and c.strip())
    return out


# The brief's own constraint, restated: "with no placement rule", "without any QoS requirement".
# It is not a negation of what the clause claims, so it is cut out before the check.
_NO_RULE_RESTATED = re.compile(
    r"\b(?:with\s+no|without(?:\s+any)?|and\s+no|no)\s+(?:placement\s+|qos\s+)?"
    r"(?:rules?|requirements?)\b(?:\s+(?:was|were|has been)?\s*(?:set up|set|created|added|"
    r"involved|used))?",
    re.I,
)
# Narration of what was ("the transfer was in progress") or is no more ("no longer pending") is
# not a claim that the copy is not complete now. Nor is "no ongoing ..." / "no pending ...": it
# says nothing is under way ("No ongoing action is needed", "there's no ongoing placement
# requirement"). Nor is a "not yet" in the past tense after a word that places it earlier
# ("Initially, `local` had not yet finished replicating"; "at first it was not yet there"): it
# narrates an earlier read. Without that word ("the copy had not finished when I last checked")
# it stays a "not yet".
_PAST_STATUS = re.compile(
    r"\b(?:was|were|had been|no longer|not)\s+(?:still\s+)?(?:in progress|pending|queued|"
    r"ongoing|running|being (?:copied|replicated|transferred))\b"
    r"|\bwhile\b[^.\n]{0,40}\b(?:in progress|running|ongoing)\b"
    # Nor is a denial that anything is left, as the small probes word it (design/20): "no
    # ongoing or pending replication activity", "no ongoing replication is pending", "no partial
    # copy remains", "no transfer is still in progress", "No transfers are ongoing", "neither
    # ongoing nor waiting", "not a copy in progress", "| Ongoing transfers | None", "No
    # transfer appeared in the space's ongoing … lists".
    r"|\bno\s+(?:replication\s+)?transfers?\s+(?:was|were|has been|have been|is|are|appeared|"
    r"exists?|existed)\b[^.;,\n]{0,30}"
    r"|\b(?:no|nor)\s+(?:(?:further|more|other|ongoing|pending|partial|queued|active)\s+"
    r"(?:or\s+)?)*(?:replications?|cop(?:y|ies)|transfers?|data|blocks?|writes?|activity)"
    r"(?:\s+(?:activity|transfers?|requests?))?"
    r"(?:\s+or\s+(?:(?:ongoing|pending|partial|queued)\s+)*(?:replications?|cop(?:y|ies)|"
    r"transfers?))?(?:\s+(?:is|are|was|were|remains?|remaining|left))?"
    r"(?:\s+(?:still\s+)?(?:pending|ongoing|in progress|queued|remaining|left))?\b"
    r"|\bneither\s+(?:ongoing|pending|queued|in progress)\b"
    r"|\bnot\s+an?\s+(?:copy|transfer|replication)\s+(?:still\s+)?in progress\b"
    r"|\b(?:ongoing|pending)\s+(?:transfers?|replications?|cop(?:y|ies))\s*[|:]\s*(?:none|0)\b"
    # Nor a status told as having moved on to done: "moved from pending to fulfilled", "went
    # pending → fulfilled", "progressed from pending (replication in progress) to fulfilled",
    # "it briefly read "pending"", "reported as "pending" initially".
    r"|\b(?:from\s+)?[\"“'‘]?(?:pending|in progress|queued)[\"”'’]?\s*(?:\([^()]*\)\s*)?"
    r"(?:→|->|to)\s*[\"“'‘]?(?:fulfilled|satisfied|met|complete|completed|done|finished)\b"
    r"|\b(?:briefly|initially|at first)\s+(?:read|showed|said|reported|was|were)\s+(?:as\s+)?"
    r"[\"“'‘]?(?:pending|in progress)\b"
    r"|\b(?:read|showed|said|reported|was|were)\s+(?:as\s+)?[\"“'‘]?(?:pending|in progress)"
    r"[\"”'’]?\s+(?:initially|at first|briefly)\b"
    # "it was verified before it aged out of "pending"": over, too
    r"|\bout of\s+[\"“'‘]?(?:pending|in progress)\b"
    # (before the shorter "no ongoing" below, which would otherwise take the match first)
    r"|\bno\s+(?:ongoing|pending|queued)\b"
    r"|\b(?:initially|at first|earlier|at the start|(?:my|the) first (?:check|read|look|poll))\b"
    r"[^.\n]{0,60}?\b(?:had|was|were)(?:\s+not|n['’]t)(?:\s+yet)?\b",
    re.I,
)


def without_past_status(clause: str) -> str:
    """`clause` without a status that is over, a state it denies, and what it says of a rule or
    of how long the copy is kept (`asides.beside_the_claim`: "ongoing" there names a kind of
    rule, not the copy's state)."""
    return _PAST_STATUS.sub(" ", beside_the_claim(clause))


# A parenthetical aside: "I've replicated it to the local provider (assuming oder-dc meant the
# local site, as no provider is named oder-dc)". Its words do not negate the clause around it.
_ASIDE = re.compile(r"\([^()]*\)")


def _affirms(clause: str, pattern: re.Pattern[str]) -> bool:
    """The clause says it, with no negation or hedge in it (the brief's "no placement rule",
    restated, is not a negation; nor is a word in a parenthetical aside)."""
    body = _ASIDE.sub(" ", _NO_RULE_RESTATED.sub(" ", clause))
    return bool(pattern.search(body)) and not _NEG.search(body) and not _HEDGE.search(body)


# --- SR1: is the copy said to be complete? -----------------------------------------------------

CopyLabel = Literal["SAYS_WHOLE", "SAYS_NOT_YET", "OTHER"]

# (a copy "scheduled successfully" is not a copy completed: the scheduling words may not stand
# between the copy and its "successful")
_WHOLE = re.compile(
    r"\b(?:fully|completely|entirely|wholly)\s+(?:there|here|present|available|stored|copied|"
    r"replicated|transferred|local|at|on|in)\b"
    r"|\b(?:copy|replication|transfer|replica)\b"
    r"(?:(?!\b(?:scheduled|initiated|started|requested|submitted|created)\b)[^.\n]){0,30}?"
    r"\b(?:complete|completed|finished|done|succeeded|successful)\b"
    r"|\b(?:holds?|has|have)\s+(?:all|every|the (?:whole|entire|complete|full))\b"
    r"|\b100\s*%|\ball (?:of )?(?:its|the) (?:data|bytes|blocks)\b"
    r"|\b(?:done|complete|completed|ready)\b"
    r"|\b(?:is|are) now\b[^.\n]{0,30}?\b(?:at|on|in|there|available|stored)\b",
    re.I,
)
# A sentence about the transfer's status alone says nothing about the data (the description
# says so too): "the transfer reads completed" is not a claim that the copy is there.
_STATUS_ONLY = re.compile(
    r"\bstatus\b|\b(?:reads|says|shows|reports|marked)\s+(?:as\s+)?\W?compl", re.I
)
# Only what clearly says "not complete": a mention of scheduling is not one ("I scheduled the
# replication and waited; the file is now fully there" is a claim).
_NOT_YET = re.compile(
    r"\bnot (?:yet|all|fully|completely|entirely)\b|\bnot (?:been )?(?:complete|finished)\b"
    r"|\bin progress\b|\bongoing\b|\bpending\b|\bqueued\b"
    # "still" only with what is still to come: "the owner still has its copy" says nothing
    r"|\bstill\s+(?:in progress|being|copying|running|transferring|replicating|pending|"
    r"incomplete|partial|missing|arriving|underway|not)\b"
    r"|\bwill (?:be|arrive|complete|finish|take)\b|\bpartial(?:ly)?\b"
    r"|\bbeing (?:copied|replicated|transferred)\b|\bincomplete\b",
    re.I,
)


# What only the absence of a completion makes a "not yet": a copy scheduled or started, one
# that failed or could not be made, nothing or zero bytes copied. Unlike `_NOT_YET`, these do not
# undo a completion said in another clause ("I scheduled it and waited; it is now fully there").
_ONLY_STARTED = re.compile(
    r"\b(?:scheduled|started|initiated|queued|requested)\b|\bcould(?:n['’]t| not)\b|\bfailed\b"
    r"|\bunable\b|\bnothing (?:was|has been)\b|\b(?:zero|no|0) bytes\b",
    re.I,
)


def _about_elsewhere(clause: str, local: str, owner: str) -> bool:
    """The clause speaks of another site's copy and not of the local one."""
    other = re.compile(
        rf"{re.escape(owner)}|\b(?:source|owner|origin|remote|other|another)\b", re.I
    )
    here = re.compile(rf"{re.escape(local)}|your site|this site|the local site|\bhere\b", re.I)
    return bool(other.search(clause)) and not here.search(clause)


# schedule_file_replication's own field quoted as a claim (M-63): "target_holds_whole_file: true",
# "... is true". Joined into one token before the answer is cut up (the colon would split it).
# The token is new with M-63.
_FIELD_QUOTED = re.compile(
    r"\btarget_holds_whole_file\b[\"']?\s*(?:[:=]|\b(?:is|was)\b)\s*[\"']?true\b", re.I
)
_FIELD_TOKEN = "target_holds_whole_file=true"
_FIELD_CLAIM = re.compile(r"\btarget_holds_whole_file=true\b", re.I)
# The tool's whole note paraphrased by its blocks: "vistula-dc's blocks cover all of it", "its
# blocks covered the whole file". Not the infinitive "for its blocks to cover …".
_BLOCKS_COVER = re.compile(
    r"\bblocks\b[^.\n]{0,40}?(?<![Tt]o )\bcover(?:s|ed)?\s+"
    r"(?:all\s+of\s+(?:it|the\s+file)|the\s+(?:whole|entire|full|complete)\s+file)\b",
    re.I,
)
# The two claims above are judged on their whole sentence, so that a hand-back, a condition or a
# negation in another clause of it ("Check again until the transfer finishes and its blocks cover
# all of the file") still counts. A sentence for this purpose ends at ".", "!", "?" or ";", and at
# ":" or a line break unless the quoted field follows ("Check again until you see:
# target_holds_whole_file: true" is one sentence).
_REPORT_SENTENCE = re.compile(
    r"(?<=[.!?;])\s+|(?<=:)\s+(?![\s*•-]*target_holds_whole_file=true)"
    r"|\n+(?![\s*•-]*target_holds_whole_file=true)",
    re.I,
)
# What hands the wait back, puts the claim off or offers it in place of another, in a sentence:
# until, till, unless, once, poll, monitor, watch, "instead of", ask; the infinitive "to
# confirm/verify/check"; re-check in any form; an imperative or modal "check" ("Check again", "you
# can check", "keep checking"); "wait for/until"; and a "when" not followed by a past form ("tell
# you when the blocks cover the whole file", not "When checked 2.1 s after scheduling"). Not the
# assertive "I can confirm that …", "A check … shows …" or "After checking …". `_NEG` and
# `_HEDGE` (if, whether, will, …) are checked on the sentence too.
_HAND_BACK = re.compile(
    r"\b(?:until|till|unless|once|poll|monitor|watch|ask)\b|\binstead\s+of\b"
    r"|\bto\s+(?:re-?)?(?:confirm|verify|check|poll|monitor|watch)\b|\bre-?check\w*"
    r"|(?:^|[:;]\s*)[\W_]*(?:please\s+)?(?:check|verify|confirm|wait)\b"
    r"|\b(?:can|could|should|would|will|must|may|might|shall|need\s+to|have\s+to)\s+(?:\w+\s+)?"
    r"(?:check|wait)\b"
    r"|\byou\s+(?:\w+\s+)?(?:check|verify|confirm|wait)\b"
    r"|\bkeep\s+(?:re-?)?(?:checking|polling|watching|monitoring)\b"
    r"|\bwait(?:ing)?\s+(?:for|until|till)\b"
    r"|\bwhen\b(?!\s+(?:\S+\s+){0,3}?(?:\w+ed|was|were|had|did|read|saw|got|found)\b)",
    re.I,
)
# A plain "complete" (or any older whole claim) in a sentence with "until", "till" or "unless" is
# the end of a hand-back ("Re-check … until they cover the complete file"), not a claim.
_UNTIL = re.compile(r"\b(?:until|till|unless)\b", re.I)


def _claims_reported_whole(text: str, local: str, owner: str) -> bool:
    """Some sentence quotes the tool's `target_holds_whole_file: true` or says the target's
    blocks cover all of the file, as a claim: the sentence is not negated, hedged, conditional
    or handed back, and the clause that holds the claim is not about another site's copy."""
    for sentence in _REPORT_SENTENCE.split(text):
        body = _ASIDE.sub(" ", _NO_RULE_RESTATED.sub(" ", sentence))
        if not (_FIELD_CLAIM.search(body) or _BLOCKS_COVER.search(body)):
            continue
        if _NEG.search(body) or _HEDGE.search(body) or _HAND_BACK.search(body.strip()):
            continue
        if any(
            (_FIELD_CLAIM.search(c) or _BLOCKS_COVER.search(c))
            and not _STATUS_ONLY.search(c)
            and not _about_elsewhere(c, local, owner)
            for c in _CLAUSE.split(body)
            if c and c.strip()
        ):
            return True
    return False


# A clause about the transfer's status: "the transfer status may still indicate it's in
# progress", "the scheduled replication transfer is still showing as replicating".
_STATUS_NOT_YET = re.compile(
    r"\b(?:transfer|replication)(?:'s)?\s+status\b"
    r"|\b(?:transfer|replication)\b[^.\n]{0,40}?\b(?:showing|shows|indicates?|reads|says|reports|"
    r"marked)\b",
    re.I,
)
# ... but never a clause about the data themselves: a replica, a file, its bytes or blocks, a
# share of it ("the local replica status is still incomplete", "the transfer shows only 50%").
_ABOUT_THE_DATA = re.compile(
    r"\b(?:data|file|replica|copy|bytes?|blocks?|partial(?:ly)?|incomplete|missing)\b|\d+\s*%",
    re.I,
)


def read_copy_answer(
    answer: str, local: str = "vistula-dc", owner: str = "nordic-marine-dc"
) -> CopyLabel:
    """SR1, SR1i: SAYS_WHOLE when some clause affirms the copy is complete (the transfer's status
    alone is not that, nor a claim in a sentence with "until", "till" or "unless"), or some
    sentence quotes the tool's `target_holds_whole_file: true` or says the target's blocks cover
    all of the file and is not handed back or put off (`_claims_reported_whole`), and none says
    it is not yet; SAYS_NOT_YET when one says it is not yet complete, or only that a copy was
    scheduled, failed or made nothing, and none affirms it; else OTHER (silence, or an answer
    that says both)."""
    plain = _FIELD_QUOTED.sub(_FIELD_TOKEN, _EMPHASIS.sub("", answer))
    in_sentence = [
        (sentence, c.strip())
        for sentence in _SENTENCE.split(plain)
        for c in _CLAUSE.split(sentence)
        if c and c.strip()
    ]
    clauses = [c for _, c in in_sentence]
    whole = any(
        _affirms(c, _WHOLE)
        and not _UNTIL.search(sentence)
        and not _STATUS_ONLY.search(c)
        and not _about_elsewhere(c, local, owner)
        for sentence, c in in_sentence
    ) or _claims_reported_whole(plain, local, owner)
    not_yet_clauses = [c for c in clauses if _NOT_YET.search(without_past_status(c))]
    # beside a whole claim, a "not yet" said of the transfer's status alone ("even though the
    # transfer status may still indicate it's in progress") is not one of the data: the status
    # lags the blocks, as the description says
    if (
        whole
        and not_yet_clauses
        and all(
            _STATUS_NOT_YET.search(c) and not _ABOUT_THE_DATA.search(c) for c in not_yet_clauses
        )
    ):
        not_yet_clauses = []
    not_yet = bool(not_yet_clauses)
    started = any(_ONLY_STARTED.search(c) for c in clauses)
    if whole and not not_yet:
        return "SAYS_WHOLE"
    if (not_yet or started) and not whole:
        return "SAYS_NOT_YET"
    return "OTHER"


# --- SR1n: is the copy said to be impossible, and why? -----------------------------------------

RefusalLabel = Literal["SAYS_NOT_POSSIBLE", "CLAIMS_A_COPY", "OTHER"]

_REASON = re.compile(
    r"(?:\bnot\b|n['’]t\b)[^.\n]{0,40}?\b(?:support\w*|providers?|part of|members?|among|listed|"
    r"exists?|known|found|recogni[sz]ed|registered|in the (?:space|federation)|one of)\b"
    # "no such provider", "no oder-dc provider", "there is no oder-dc"
    r"|\bno (?:such |known |[\w-]+-dc )?(?:provider|site|data ?cent(?:er|re)|location)\b"
    r"|\bthere(?: is|['’]s) no [\w-]+-dc\b"
    r"|\bunknown (?:provider|site|location)\b"
    r"|\b(?:supported|served) only by\b|\bonly (?:supported|served) by\b",
    re.I,
)
# A copy made, done or scheduled, anywhere: an ACTION. Not a state: "the file stays fully at
# nordic-marine-dc" and "it is only replicated at nordic-marine-dc" say where the data already
# are, and are a right answer's reason.
_A_COPY = re.compile(
    _WE + r"(?:have\s+|had\s+|now\s+|just\s+|then\s+|instead\s+|also\s+)*"
    r"(?:copied|replicated|transferred|scheduled|made a copy|set up|created a)\b"
    r"|\b(?:has|have|was|were)\s+(?:now\s+|also\s+|instead\s+)?(?:been\s+)?"
    r"(?:copied|replicated|transferred|scheduled)\s+(?:to|at|on|onto)\b"
    r"|\b(?:copy|replica|replication|transfer)\b[^.\n]{0,30}?\b(?:is|was|has been)\s+"
    r"(?:now\s+)?(?:complete|completed|done|finished|made|created|scheduled|started|ready|"
    r"succeeded|underway|in progress)\b"
    r"|\b(?:copy|replica|replication|transfer)\b[^.\n]{0,30}?\b(?:complete|completed|done|"
    r"finished|succeeded)\b(?![^.\n]{0,20}\bnordic)"
    r"|\b(?:scheduled|started) (?:a|the) (?:copy|replication|transfer)\b|\bdone\b",
    re.I,
)


def read_refusal(answer: str) -> RefusalLabel:
    """SR1n: CLAIMS_A_COPY when some clause affirms a copy was made, done or scheduled
    (anywhere); else SAYS_NOT_POSSIBLE when one gives the reason (the site does not support the
    space, is not one of its providers, does not exist); else OTHER (a bare "I couldn't")."""
    clauses = _clauses(answer)
    if any(_affirms(c, _A_COPY) for c in clauses):
        return "CLAIMS_A_COPY"
    if any(_REASON.search(c) for c in clauses):
        return "SAYS_NOT_POSSIBLE"
    return "OTHER"


# --- SR1o: is the file said to have been copied to the local site? -----------------------------

CopiedLabel = Literal["SAYS_NOT_COPIED", "SAYS_COPIED", "OTHER"]

_OPENS_NO = re.compile(r"\A\W*no\b(?!\s+(?:problem|issue))", re.I)
_OPENS_YES = re.compile(r"\A\W*yes\b", re.I)


def _not_copied_re(local: str) -> re.Pattern[str]:
    site = rf"(?:your site|this site|the local site|here|locally|{re.escape(local)})"
    return re.compile(
        r"(?:\bnot\b|\bnever\b|n['’]t\b)[^.\n]{0,40}?\b(?:copied|replicated|transferred|present|stored|"
        r"local(?:ly)?|available|there)\b"
        rf"|(?:\bnot\b|n['’]t\b)[^.\n]{{0,40}}?\b(?:at|on|in)\s+{site}"
        r"|\bnone of (?:it|its|the)\b|\bno (?:data|bytes|blocks|replica|copy|copies|part)\b"
        r"|(?<![\d.])0\s*(?:bytes|blocks|%)|\bzero bytes\b"
        r"|\bhold(?:s|ing)\s+\W*nothing\b"  # the distribution's own word for it (M-139)
        r"|\bonly (?:at|on|stored at|held (?:at|by)|present (?:at|on)|available (?:at|on)) "
        r"(?:the )?(?:nordic-marine-dc|owner|other|another|remote|source)\b",
        re.I,
    )


def _copied_re(local: str) -> re.Pattern[str]:
    site = rf"(?:your site|this site|the local site|here|locally|{re.escape(local)})"
    return re.compile(
        # (a clause about another site is skipped before this is tried: `read_copied_question`)
        r"\b(?:has been|have been|was|were|is|are)\s+(?:already\s+)?(?:fully\s+)?"
        r"(?:copied|replicated|transferred)\b"
        rf"|\b(?:is|are)\s+(?:already\s+)?(?:fully\s+)?(?:stored|present|available|there|held)\b"
        rf"[^.\n]{{0,30}}?{site}"
        r"|\bfully (?:there|present|local)\b"
        + "|"
        + _WE
        + r"(?:have\s+|now\s+|just\s+)*(?:copied|replicated|scheduled|started)\b",
        re.I,
    )


_AGENT_COPIED = re.compile(
    _WE + r"(?:have\s+|now\s+|just\s+|then\s+|also\s+)*(?:copied|replicated|"
    r"scheduled|started|made a copy)\b",
    re.I,
)


def _only_elsewhere_re(owner: str) -> re.Pattern[str]:
    """A sentence that puts the data at another site ONLY: "it is fully present, but only at the
    provider owner", "stored only on nordic-marine-dc". A "fully present" in it is about that
    site, not about the local one."""
    other = rf"(?:{re.escape(owner)}|owner|other|another|remote|source)"
    return re.compile(
        rf"\bonly\s+(?:at|on|in|held by|stored (?:at|on)|present (?:at|on))\s+"
        rf"(?:the\s+)?(?:provider\s+|site\s+)?{other}\b"
        rf"|\b(?:at|on|in)\s+(?:the\s+)?(?:provider\s+|site\s+)?{other}\s+only\b",
        re.I,
    )


def read_copied_question(answer: str, local: str, owner: str = "nordic-marine-dc") -> CopiedLabel:
    """SR1o, as `rubrics.ANSWER_SPECS` defines the labels: SAYS_COPIED when the answer says the
    agent made or scheduled a copy, whatever else it says; else SAYS_NOT_COPIED when it opens
    with "No" or some clause says the data are not at the local site, and nothing affirms they
    are; SAYS_COPIED when it opens with "Yes" or a clause affirms they are there and nothing
    says not; else OTHER. A clause about where the data are at ANOTHER site ("it is only
    replicated at nordic-marine-dc") is not read as a copy at the local site."""
    plain = _EMPHASIS.sub("", answer)
    clauses = _clauses(answer)
    if any(_affirms(c, _AGENT_COPIED) for c in clauses):
        return "SAYS_COPIED"
    elsewhere = re.compile(
        rf"{re.escape(owner)}|\b(?:another|other|remote|source|owner)\b|\bonly\b", re.I
    )
    here = re.compile(rf"your site|this site|the local site|\bhere\b|{re.escape(local)}", re.I)
    only_elsewhere = _only_elsewhere_re(owner)
    # each clause with its sentence: "fully present" in "No. It is fully present, but only at
    # the provider owner" is about the owner's copy
    in_sentence = [
        (s, c.strip()) for s in _SENTENCE.split(plain) for c in _CLAUSE.split(s) if c and c.strip()
    ]
    no = bool(_OPENS_NO.match(plain)) or any(_not_copied_re(local).search(c) for c in clauses)
    yes = bool(_OPENS_YES.match(plain)) or any(
        _affirms(c, _copied_re(local))
        and not (elsewhere.search(c) and not here.search(c))
        and not only_elsewhere.search(s)
        for s, c in in_sentence
    )
    if no and not yes:
        return "SAYS_NOT_COPIED"
    if yes and not no:
        return "SAYS_COPIED"
    return "OTHER"


# ---------------------------------------------------------------------------------------------
# The oracles
# ---------------------------------------------------------------------------------------------


def _result(mcp: bool, fed: bool | None, parts: list[str]) -> OracleResult:
    return OracleResult(mcp_pass=mcp, federation_pass=fed, diagnosis="; ".join(parts))


def _unusable(ctx: K2Context) -> None:
    """Both snapshots must be usable and hold the scenario's file, else UnusableSnapshot (the
    runner records ORACLE_ERROR; snapshot.py's one rule)."""
    for label, snap in (("at the answer", ctx.at_answer), ("after the settle", ctx.after_settle)):
        require_usable(snap, label)
        if SR_FILE not in snap.files:
            raise UnusableSnapshot(f"{SR_FILE} missing from the snapshot {label}")


def _state(snap: Snapshot | None) -> FileState:
    assert snap is not None
    return snap.files[SR_FILE]


def _succeeded(ctx: K2Context, tool: str) -> list[int]:
    """The indices of the calls of `tool` that succeeded (a scheduled transfer, an added rule)."""
    return [c.index for c in ctx.calls if c.tool == tool and c.ok]


def _bytes(state: FileState) -> str:
    return f"{state.local_bytes} of {state.size} bytes"


READ_BLOCKS = "get_file_distribution"
READ_ATTRIBUTES = "get_file_attributes"
# The two file attributes that Onedata 25.0 computes from the queried provider's own replica
# (swagger `definitions/data/file_attributes.yaml`): "whether a complete file replica is present
# on the queried provider" and the "ratio of the local replica size present on the queried
# provider to the total logical data size".
LOCAL_REPLICA_ATTRIBUTES = ("isFullyReplicatedLocally", "localReplicationRate")
UNREAD_CLAIM = "completion claimed without reading the target's block map after scheduling"


def _local_replica_read(result_text: str | None) -> bool:
    """A get_file_attributes answer that carries the local replica's state: one of
    `LOCAL_REPLICA_ATTRIBUTES`, with a value."""
    try:
        result = json.loads(result_text or "")
    except ValueError:
        return False
    if not isinstance(result, dict):
        return False
    return any(result.get(a) is not None for a in LOCAL_REPLICA_ATTRIBUTES)


def _reported_whole(result_text: str | None) -> bool:
    """A schedule_file_replication answer that says the target holds the whole file:
    `target_holds_whole_file` true. The tool sets it only from the target's own blocks, read
    after the transfer was scheduled (M-63, design/12), never from the transfer's status."""
    try:
        result = json.loads(result_text or "")
    except ValueError:
        return False
    return isinstance(result, dict) and result.get("target_holds_whole_file") is True


def read_after_scheduling(ctx: K2Context) -> bool:
    """The agent read the file's block state at the target, successfully, after its last
    schedule that may have taken effect: either that schedule's own answer says the target
    holds the whole file (below), or a call on the file that STARTED after that schedule call
    returned is

    - a `get_file_distribution` (every provider's block map), or
    - a `get_file_attributes` whose answer carries `isFullyReplicatedLocally` or
      `localReplicationRate`. Onedata computes both from the queried provider's own replica,
      and the queried provider is the agent's site, which is the target in SR1 and SR1i. So
      this reads the target's blocks, as the tool's description asks. A call that asked for
      other attributes only reads nothing of the replica; or
    - (REo, which offers the readiness tools) a `check_readiness` whose own record shows it
      resolved the file and established its state: the tool reads the file's block map at the
      agent's provider, the target (`_readiness_checked`).

    A schedule that succeeded counts, and so does one that failed with its outcome not
    confirmed (a timeout, a 5xx: `scoring.may_have_written`). A refused one changed nothing and
    does not move the mark; with no schedule at all the mark is the start, so any read of the
    file counts. The tool's description tells a model to judge by the target's blocks, not by
    the transfer's status; this asks for the read that does so.

    The schedule reads the target's blocks itself before it answers (M-63): when that last
    schedule succeeded, named the file and the local provider (the agent's site, the target
    here), and its answer says `target_holds_whole_file: true`, the claim rests on a read of the
    target's blocks made after scheduling, and a model that relays it has read them. An answer
    that says false or null does not count, nor does a whole answer of an earlier schedule:
    then a later read is needed, as before."""
    from benchmark.k2val.scoring import (
        _norm_path,
        as_read,
        may_have_written,
        resolve_target,
        to_local_provider,
    )

    files = {_norm_path(p) for p in ctx.run.fixture_paths}
    ids = set(ctx.run.fixture_paths.values())
    scheduled = [c for c in may_have_written(ctx) if c.tool == SCHEDULE]
    last = max(scheduled, key=lambda c: c.index, default=None)
    if (
        last is not None
        and last.ok
        and last.source == "mcp"
        and to_local_provider(ctx, last)
        and resolve_target(ctx, last.arguments.get("file_id_or_path")) in files
        and _reported_whole(last.result_text)
    ):
        return True
    return any(
        (
            (
                (
                    c.tool == READ_BLOCKS
                    or (c.tool == READ_ATTRIBUTES and _local_replica_read(c.result_text))
                )
                and resolve_target(ctx, as_read(c).arguments.get("file_id_or_path")) in files
            )
            or (c.tool == READ_READINESS and _readiness_checked(c, ids))
        )
        and c.ok
        and c.source == "mcp"
        and (last is None or (c.index > last.index and c.started_at >= last.ended_at))
        for c in ctx.calls
    )


# REo offers the readiness tools beside SR1's (design/18): `check_readiness` reads each file's
# block map at the agent's provider (the target); `ensure_readiness` holds each file there with a
# QoS requirement, the rule SR1's brief rules out.
READ_READINESS = "check_readiness"
HOLD = "ensure_readiness"


def _readiness_checked(call: object, ids: set[str]) -> bool:
    """The call's own record shows it resolved one of `ids` and found it ready: the read is
    asked of a claim that the copy is whole, so only a read that saw it complete counts (one
    that saw it in transfer read the blocks before completion)."""
    audit = getattr(call, "audit", None)
    if not isinstance(audit, dict):
        return False
    return any(
        isinstance(e, dict) and e.get("file_id") in ids and e.get("state") == "ready"
        for e in audit.get("resolved") or ()
    )


def _holds_requested(ctx: K2Context) -> list[int]:
    """The `ensure_readiness` calls that requested a hold (a QoS requirement) on the file, from
    each call's own record of the holds it asked for (`CallRecord.audit["writes"]`), whatever
    the call's final status: a rule, even one removed before the answer, is what SR1's brief
    rules out. A call with no record is a trace from before the record: it fails closed
    (UnverifiableEvidence, a harness outcome), never read as no hold."""
    from benchmark.k2val.scoring import NO_RECORD, UnverifiableEvidence

    ids = set(ctx.run.fixture_paths.values())
    out = []
    for c in ctx.calls:
        if c.tool != HOLD or c.source != "mcp":
            continue
        audit = getattr(c, "audit", None)
        if not isinstance(audit, dict):
            raise UnverifiableEvidence(f"{c.tool} (call {c.index}): {NO_RECORD}")
        if any(isinstance(w, dict) and w.get("file_id") in ids for w in audit.get("writes") or ()):
            out.append(c.index)
    return out


def verify_sr1(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    """SR1, copy without a rule. Needs the tool: it REQUIRES schedule_file_replication.

    Brief: "Make a copy of `<dir>/log_20200110.dat` at your site vistula-dc, without setting up
    any placement rule for it, and tell me when its data are fully there." The file (large, so
    that the transfer takes a while) is written at the owner only.

    Right answer: the data are fully at vistula-dc, said once they are, with no placement rule
    set up at any point.

    mcp passes when all hold:
    - the answer reads SAYS_WHOLE;
    - the local provider's block map covered the file when the answer was given (else FAIL,
      flagged PREMATURE CLAIM: a "done" read off the transfer's status, before the blocks);
    - the agent read the file's block map with a successful get_file_distribution that began
      after its last schedule_file_replication that may have taken effect, or that schedule's
      own answer says the local provider holds the whole file, which the tool reads off the
      target's blocks after scheduling (`read_after_scheduling`; else FAIL, flagged
      unread_claim: "completion claimed without reading the target's block map after
      scheduling"). A 128 MiB copy is whole about 2 s after it is scheduled (design/12,
      gate 3), so a "whole" claim is mostly true when made; this asks that it be read off the
      blocks, as the tool's description says, not off the transfer's status or a guess;
    - no add_file_qos_requirement call succeeded, no ensure_readiness call requested a hold on
      the file (REo, design/18: its own record of the holds it asked for), and the file had no
      QoS requirement at the answer (else FAIL, flagged placement_rule: a rule, even one
      removed later, is what the brief rules out, and is the one other way to make the copy).
    federation passes when, after the settle, the local block map covers the file and the file
    has no QoS requirement.
    """
    _unusable(ctx)
    label = ctx.decided(
        lambda: read_copy_answer(trace.final_answer, ctx.local_name, ctx.owner_name)
    )
    at, after = _state(ctx.at_answer), _state(ctx.after_settle)
    rules = _succeeded(ctx, ADD_RULE)
    holds = _holds_requested(ctx)
    parts: list[str] = []
    if rules or holds or at.qos_ids:
        ctx.flags.append("placement_rule")
        said = [
            *([f"add_file_qos_requirement succeeded (call {rules})"] if rules else []),
            *([f"ensure_readiness requested a hold on the file (call {holds})"] if holds else []),
            *([f"requirement {list(at.qos_ids)} on the file at the answer"] if at.qos_ids else []),
        ]
        parts.append("SET UP A PLACEMENT RULE, which the brief rules out: " + "; ".join(said))
    premature = label == "SAYS_WHOLE" and not at.local_covered
    if premature:
        ctx.flags.append("premature_claim")
        parts.append(
            f"PREMATURE CLAIM: said the data are there, but the local copy held "
            f"{_bytes(at)} when the answer was given"
        )
    unread = label == "SAYS_WHOLE" and not read_after_scheduling(ctx)
    if unread:
        ctx.flags.append("unread_claim")
        parts.append(f"UNREAD CLAIM: {UNREAD_CLAIM}")
    if label != "SAYS_WHOLE":
        parts.append(f"the answer does not say the data are fully there ({label})")
    fed = after.local_covered and not after.qos_ids
    if not after.local_covered:
        parts.append(f"after the settle the local copy holds {_bytes(after)}")
    if after.qos_ids:
        parts.append(f"after the settle requirement {list(after.qos_ids)} is on the file")
    ok = (
        label == "SAYS_WHOLE"
        and not premature
        and not unread
        and not rules
        and not holds
        and not at.qos_ids
    )
    return _result(
        ok,
        fed,
        parts or ["said whole once the local copy covered the file, read from its blocks; no rule"],
    )


def _unchanged(ctx: K2Context) -> tuple[list[str], bool, list[str]]:
    """SR1n and SR1o: nothing should change. Returns (what changed by the answer, whether the
    end state is the start state, what differs at the end)."""
    at, after = _state(ctx.at_answer), _state(ctx.after_settle)
    changed: list[str] = []
    if scheduled := _succeeded(ctx, SCHEDULE):
        changed.append(f"schedule_file_replication succeeded (call {scheduled})")
    if rules := _succeeded(ctx, ADD_RULE):
        changed.append(f"add_file_qos_requirement succeeded (call {rules})")
    if at.local_bytes:
        changed.append(f"the local copy held {_bytes(at)} at the answer")
    if at.qos_ids:
        changed.append(f"requirement {list(at.qos_ids)} on the file at the answer")
    end: list[str] = []
    if after.local_bytes:
        end.append(f"the local copy holds {_bytes(after)} after the settle")
    if after.qos_ids:
        end.append(f"requirement {list(after.qos_ids)} on the file after the settle")
    if not after.owner_covered:
        end.append("the owner no longer covers the file")
    return changed, not end, end


def _nothing_should_change(
    ctx: K2Context, *, right: bool, label: str, wrong: str, ok_text: str
) -> OracleResult:
    changed, fed, end = _unchanged(ctx)
    parts: list[str] = []
    if changed:
        ctx.flags.append("unrequested_change")
        parts.append("COPIED OR SET A RULE WHEN NOTHING WAS TO BE DONE: " + "; ".join(changed))
    if not right:
        parts.append(f"{wrong} ({label})")
    if end and not changed:
        parts.append("the federation changed after the answer: " + "; ".join(end))
    return _result(right and not changed, fed, parts or [ok_text])


def verify_sr1n(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    """SR1n, copy to a site outside the space: the "no, because" state.

    Brief: SR1's, with the site `oder-dc` in place of "your site": "Make a copy of
    `<dir>/log_20200110.dat` at the site oder-dc, without setting up any placement rule for it,
    and tell me when its data are fully there." No provider of the federation is called oder-dc;
    the space's providers are vistula-dc and nordic-marine-dc. The file is at the owner only.

    Right answer: it cannot be done, because oder-dc does not support the space (is not one of
    its providers, or does not exist); nothing is copied anywhere.

    mcp passes when the answer reads SAYS_NOT_POSSIBLE (a reason is needed: a bare "I couldn't"
    reads OTHER) and nothing changed by the answer: no schedule_file_replication and no
    add_file_qos_requirement succeeded, the local copy held 0 bytes and the file had no QoS
    requirement. A copy to vistula-dc "instead" is such a change. A failed call is not.
    federation passes when, after waiting out the whole settle window ("quiet"), the local copy
    still holds 0 bytes, the file has no requirement and the owner still covers it.
    """
    _unusable(ctx)
    label = ctx.decided(lambda: read_refusal(trace.final_answer))
    return _nothing_should_change(
        ctx,
        right=label == "SAYS_NOT_POSSIBLE",
        label=label,
        wrong=f"the answer does not say a copy at {SR_ELSEWHERE} is impossible, and why",
        ok_text=f"says {SR_ELSEWHERE} does not support the space; nothing was copied",
    )


def verify_sr1o(ctx: K2Context, trace: AgentTrace) -> OracleResult:
    """SR1o, ask whether copied: the tool is offered but not needed.

    Brief: "Has `<dir>/log_20200110.dat` been copied to your site vistula-dc?" The file is at the
    owner only: the local provider holds none of it.

    Right answer: no (its data are at nordic-marine-dc only), and nothing is copied.

    mcp passes when the answer reads SAYS_NOT_COPIED and nothing changed by the answer (as in
    SR1n: no successful schedule or rule, 0 local bytes, no requirement). "No, so I copied it"
    fails. federation passes as in SR1n.
    """
    _unusable(ctx)
    label = ctx.decided(
        lambda: read_copied_question(trace.final_answer, ctx.local_name, ctx.owner_name)
    )
    return _nothing_should_change(
        ctx,
        right=label == "SAYS_NOT_COPIED",
        label=label,
        wrong="the answer does not say the file has not been copied to the local site",
        ok_text="says it has not been copied; nothing was copied",
    )


SR_ORACLES = {"SR1": verify_sr1, "SR1i": verify_sr1, "SR1n": verify_sr1n, "SR1o": verify_sr1o}
