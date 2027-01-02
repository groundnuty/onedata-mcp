"""RDF that is no RDF/XML is refused before anything is written (M-261). The trials of the refusal
ran on these words, so they are pinned here letter by letter."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP

from onedata_mcp.api import rdf_text
from test.unit import test_lost_writes as lost
from test.unit.k2val.fakefed import error
from test.unit.test_lost_writes import FILE, Fed

fed = lost.fed
app = lost.app

OPENS = "Nothing was changed: RDF metadata is taken as RDF/XML only, and "
WHOLE = " RDF is replaced as a whole"
SHOWN = ", so give all of it: what the file has now, with your change in it. It has now: "
READ = ", so read what the file has first, and give all of it with your change in it."
NONE = "; this file has none yet. Its form is: "
TURTLE = (
    " This looks like Turtle. If the user wants it stored as it stands, change nothing and tell "
    "them that only RDF/XML is taken."
)
HAS = (
    '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/"><rdf:Description rdf:about="">'
    "<dc:title>Survey</dc:title></rdf:Description></rdf:RDF>"
)


@pytest_asyncio.fixture
async def client(fed: Fed, app: FastMCP) -> AsyncIterator[Client]:
    async with Client(app) as client:
        yield client


def stored(fed: Fed) -> str:
    return f"/data/{fed.file}/metadata/rdf"


async def give(client: Client, metadata: object) -> tuple[bool, str]:
    arguments = {"file_id_or_path": FILE, "metadata_type": "rdf", "metadata": metadata}
    return await lost._call(client, "set_file_metadata", arguments)


def rdf_of(length: int) -> str:
    return f"<a>{'y' * (length - len('<a></a>'))}</a>"


@pytest.mark.asyncio
async def test_a_bare_value_is_refused_and_what_the_file_has_is_shown(
    client: Client, fed: Fed
) -> None:
    fed.other[stored(fed)] = HAS
    assert await give(client, "M. Sowa") == (
        True,
        f"{OPENS}this is not XML.{WHOLE}{SHOWN}{HAS}",
    )
    assert fed.sent == [] and fed.other[stored(fed)] == HAS


@pytest.mark.asyncio
async def test_a_loose_element_is_refused_with_the_reason(client: Client, fed: Fed) -> None:
    fed.other[stored(fed)] = HAS
    is_error, text = await give(client, "<dc:creator>M. Sowa</dc:creator>")
    assert is_error
    assert text == (
        f"{OPENS}this cannot be read as XML (unbound prefix: line 1, column 0).{WHOLE}{SHOWN}{HAS}"
    )
    assert fed.sent == [] and fed.other[stored(fed)] == HAS


@pytest.mark.asyncio
@pytest.mark.parametrize("length", [rdf_text.SHOWN_CHARS, rdf_text.SHOWN_CHARS + 1, 20_000])
async def test_a_long_rdf_is_not_shown_in_part(client: Client, fed: Fed, length: int) -> None:
    has = fed.other[stored(fed)] = rdf_of(length)
    _, text = await give(client, "M. Sowa")
    if length <= rdf_text.SHOWN_CHARS:
        assert text == f"{OPENS}this is not XML.{WHOLE}{SHOWN}{has}"
    else:  # a cut text would be written back as the whole
        assert text == f"{OPENS}this is not XML.{WHOLE}{READ}"
    assert fed.sent == []


@pytest.mark.asyncio
async def test_a_file_without_rdf_is_given_the_form(client: Client, fed: Fed) -> None:
    assert await give(client, "M. Sowa") == (
        True,
        f"{OPENS}this is not XML.{WHOLE}{NONE}{rdf_text.EXAMPLE}",
    )
    assert fed.sent == []
    assert rdf_text.problem(rdf_text.EXAMPLE) is None  # what is shown is taken


@pytest.mark.asyncio
async def test_rdf_that_cannot_be_read_is_not_written_over(
    client: Client, fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fed, "_other_metadata", lambda path, sent: error(403, "eacces"))
    assert await give(client, "M. Sowa") == (True, f"{OPENS}this is not XML.{WHOLE}{READ}")
    assert fed.sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "given",
    [
        HAS,
        f'<?xml version="1.0" encoding="ISO-8859-2"?>\n{HAS}',
        f"\ufeff  \n<!-- by hand -->\n{HAS}",
        '<!DOCTYPE a [<!ENTITY n "x">]><a>&n;</a>',
        "<a><![CDATA[<not a tag>]]></a>",
    ],
)
async def test_rdf_xml_is_taken_as_it_is_given(client: Client, fed: Fed, given: str) -> None:
    is_error, text = await give(client, given)
    assert not is_error, text
    assert fed.other[stored(fed)] == given


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("given", "turtle"),
    [
        ('@prefix dc: <http://purl.org/dc/elements/1.1/> .\n<> dc:creator "M" .', True),
        ('PREFIX dc: <http://purl.org/dc/elements/1.1/>\n<> dc:creator "M" .', True),
        ('<> <http://purl.org/dc/elements/1.1/creator> "M" .', True),
        ('<urn:isbn:9780000000000> <http://purl.org/dc/elements/1.1/title> "T" .', True),
        ('<file:///tmp/a.csv> <http://purl.org/dc/elements/1.1/title> "T" .', True),
        ('<http://example.org/> <http://purl.org/dc/elements/1.1/title> "T" .', True),
        ("<rdf:RDF>\n  <rdf:Description/>\n</rdf:RDF>", False),  # XML without its declarations
        ("<rdf:Description/>\n<dc:creator>M</dc:creator>", False),
        ("<dc:creator/> ", False),
        ("<rdf:RDF>\n  <rdf:Description>", False),
        ("Base camp survey", False),
        ("Prefix all titles", False),
    ],
)
async def test_turtle_alone_is_told_apart(
    client: Client, fed: Fed, given: str, turtle: bool
) -> None:
    is_error, text = await give(client, given)
    assert is_error and text.startswith(OPENS)
    assert (TURTLE in text) is turtle
    assert fed.sent == []
