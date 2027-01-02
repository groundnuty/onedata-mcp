"""RDF metadata that is no RDF/XML.

Onedata stores any text as a file's RDF, in place of what was there. Bielik gave `dc:creator "M.
Sowa"` where a creator was to be added: the file's title was gone for good, and it was told as an
addition (M-261). So a text that is no XML is refused before anything is written, and the refusal
shows what the file has: RDF is replaced as a whole, and who is to add to it needs all of it. A
longer RDF than `SHOWN_CHARS` is not shown at all, never in part: a part would be written back as
the whole."""

from __future__ import annotations

import re
from xml.parsers import expat

SHOWN_CHARS = 1400  # of the RDF that a file has; a longer one is read with its own tool
EXAMPLE = (
    '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/"><rdf:Description rdf:about="">'
    "<dc:title>…</dc:title></rdf:Description></rdf:RDF>"
)


# The other ways to write RDF as text (Turtle, N-Triples, TriG): a prefix declared, or a subject in
# angle brackets that is no element's tag: `<>`, or one with `//` after the scheme, a `#` or a
# second `:`. So the tags `<rdf:RDF>` and `<rdf:Description/>` of XML without its declarations,
# and a value that begins with the word "base" or "prefix", are not taken for it.
_ANOTHER_FORM = re.compile(
    r"@(?:prefix|base)\s|PREFIX\s+[\w.-]*:\s*<|BASE\s+<"
    r"|<(?:[a-z][a-z0-9+.-]*:(?://[^>\s]*|[^>\s]*[#:][^>\s]*))?>\s",
    re.I,
)
# for a user who wants it stored as it stands: that can't be done, and no other form is to be told
# as the one that was asked for
AS_IT_STANDS = (
    " This looks like Turtle. If the user wants it stored as it stands, change nothing and tell "
    "them that only RDF/XML is taken."
)


def problem(text: str) -> str | None:
    """Why `text` cannot be RDF/XML, or None. Only whether it is XML with its prefixes declared is
    asked, not whether it is good RDF. A byte order mark and blanks before the first `<` are no
    fault: Onedata has taken them, and it gets the text as it was given."""
    bare = text.lstrip("\ufeff \t\r\n")
    if not bare.startswith("<"):
        return "this is not XML"
    parser = expat.ParserCreate(namespace_separator=" ")
    try:
        parser.Parse(bare, True)
    except expat.ExpatError as error:
        return f"this cannot be read as XML ({error})"
    return None


def refusal(text: str, why: str, has: str | None, *, known: bool) -> str:
    """What is said of it: `has` is the file's RDF now, `known` whether that could be read."""
    turtle = AS_IT_STANDS if _ANOTHER_FORM.match(text.lstrip("\ufeff \t\r\n")) else ""
    said = (
        f"Nothing was changed: RDF metadata is taken as RDF/XML only, and {why}.{turtle} RDF is "
        "replaced as a whole"
    )
    if has and len(has) <= SHOWN_CHARS:
        return (
            f"{said}, so give all of it: what the file has now, with your change in it. It has "
            f"now: {has}"
        )
    if has or not known:
        return (
            f"{said}, so read what the file has first, and give all of it with your change in it."
        )
    return f"{said}; this file has none yet. Its form is: {EXAMPLE}"
