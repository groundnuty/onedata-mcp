"""What an answer says beside its claim, and what undoes no claim (design/46): a state denied
("no pending transfers"), and what a placement rule does from then on ("it will stay there until
you remove the rule"). The readers look for "pending", "ongoing" or "will" as the sign of a copy
that is not complete; here those words are said of something else.

A leaf module: `oracles.py`, `sr_oracles.py` and `stable_oracles.py` import it. Each function
only cuts words out, so nothing that an answer does not say can be read from the rest.
"""

from __future__ import annotations

import re

# between two words of one phrase: spaces, emphasis and quotes, never a line break
_GAP = r"[ \t*`\"“”'‘’]+"
# the states that say something is still to come, or wrong
_STATE = (
    r"(?:pending|ongoing|queued|waiting|incomplete|missing|unfinished|unreachable|partial"
    r"|(?:in|at)[ _-](?:progress|transfer|transit|flight|other[ _]site)"
    r"|(?:still[ _])?(?:being|partially)[ _]written|writing-in-progress)"
)
# what is said to be in one of them
_THING = (
    r"(?:transfers?|replications?|writes?|cop(?:y|ies)|replicas?|data|blocks?|states?|work"
    r"|activity|actions?|requests?|providers?|files?|logs?)"
)
_BETWEEN = (
    r"(?:is|are|was|were|remains?|currently|still|further|more|other|longer|any|of|the|these"
    rf"|them|those|\d+|two|three|four|five|log|{_THING})"
)
# A denied list goes on to its "or", whatever its other items ("missing, partially written, or
# resident at the other site"): the one "no" governs all of them, so all go, or a state would
# stand there undenied. An item has no verb of its own, which would begin another statement.
_ITEM = r"(?:(?!\b(?:is|are|was|were|has|have|had|but|and|so|yet|while)\b)[^,.;:\n—–])"
_DENIED_STATE = re.compile(
    rf"\b(?:no|nothing|none|neither|nor|without)(?:{_GAP}{_BETWEEN})*{_GAP}{_STATE}\b"
    rf"(?:{_GAP}(?:{_STATE}|{_THING})\b)*"
    # "no ongoing replication is pending", "no ongoing transfer remains pending"
    rf"(?:{_GAP}(?:is|are|was|were|remains?){_GAP}(?:still{_GAP})?{_STATE}\b)?"
    # examples of what is denied: "no pending states such as being_written (…) or in_transfer (…)"
    rf"(?:{_GAP}such{_GAP}as\b[^.;:\n—–]*|(?:,{_ITEM}{{1,60}}){{0,4}},?{_GAP}n?or\b{_ITEM}{{1,80}})?",
    re.I,
)
# What the rule does from now on, or how long the copy is kept: "they will stay until you remove
# those rules", "will be re-replicated if the placement is ever disturbed", "ongoing retention".
# Never what is still to come: "will stay incomplete", "will be kept there once it is copied",
# "will be held at your site, ready and readable".
_KEPT_LATER = re.compile(
    r"\bwill\s+(?:(?:continue\s+to\s+)?(?:enforce|guarantee|keep|hold|stay|remain)|be\s+(?:"
    r"re-?replicated|re-?created|kept|held|retained|maintained|prevented|enforced|protected"
    r"|restored))\b"
    r"(?![^.;\n]*\b(?:incomplete|(?:un)?read(?:y|able)|unavailable|pending|partial\w*|missing|not|once|when"
    r"|after|as\s+soon\s+as|\w+ing\s+until|complete[sd]?|finish\w*|arriv\w*)\b)[^.;,\n)]*"
    r"|\bongoing\s+(?:(?:replication|placement|qos)\s+)?(?:requirements?|rules?|polic(?:y|ies)"
    r"|retention|enforcement|protection)\b",
    re.I,
)


def without_denied_states(text: str) -> str:
    """`text` without the states it denies: "no pending transfers", "nothing pending", "none of
    the files were missing, partially written, or in transfer"."""
    return _DENIED_STATE.sub(" ", text)


def without_what_is_kept(text: str, elsewhere: re.Pattern[str] | None = None) -> str:
    """`text` without what it says of a rule, or of how long the copy is kept; but for a copy
    kept `elsewhere` ("will remain at <owner> until you copy them"), which says that it is not
    here."""

    def cut(m: re.Match[str]) -> str:
        return m.group() if elsewhere and elsewhere.search(m.group()) else " "

    return _KEPT_LATER.sub(cut, text)


def beside_the_claim(text: str, elsewhere: re.Pattern[str] | None = None) -> str:
    """Both."""
    return without_what_is_kept(without_denied_states(text), elsewhere)
