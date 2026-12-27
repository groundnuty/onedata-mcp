"""`query_by_metadata` asked for what is no metadata (M-191, M-192, design/62).

With the server's whole list on offer, models take this tool for a search over anything. Bielik
asked it for `effectiveQosReplicas=1` and `qosStatus=impossible`, read `matches: []` as "there are
none" and said so; Ministral and GLM asked for `path='/…/inbox/'` to list the files. A predicate
such as `true` was refused without a word on the tool that lists files, and sent up to 40 times.
Through the MCP layer, on the fake federation, with the tools that the client is offered.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pytest_httpx import HTTPXMock

from benchmark.k2val.app import build_app
from benchmark.k2val.recording import RecordingApp
from onedata_mcp.tool_maturity import ALL_KNOWN
from test.unit.k2val.fakefed import LOCAL_HOST, ZONE_HOST, FakeFed, Node

HERE = "/sp/d/"
LISTS = 'call list_files_recursively(parent_id_or_path="/sp/d/").'
WAYS = (
    "Files are listed with list_files_recursively, a file's QoS rules read with "
    "get_file_qos_summary."
)
RULES = "A file's QoS rules are read with get_file_qos_summary, one file at a time."


class Fed(FakeFed):
    def __init__(self) -> None:
        super().__init__()
        self.dir = self.new_id("dir")
        self.nodes[self.dir] = Node(self.dir, "d", self.add_space("sp"), "DIR")

    def add(self, name: str, meta: Any = None) -> None:
        fid = self.new_id("file")
        self.nodes[fid] = Node(fid, name, self.dir, "REG", meta=meta)

    def _lookup(self, provider: str, path: str) -> Any:
        return super()._lookup(provider, path.rstrip("/"))


@pytest.fixture
def fed(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> Fed:
    caplog.set_level(logging.CRITICAL, logger="fastmcp")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", ZONE_HOST)
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    fake = Fed()
    httpx_mock.add_callback(fake, is_reusable=True, is_optional=True)
    return fake


@pytest.fixture(scope="module")
def app() -> FastMCP:
    return build_app()


async def _ask(
    app: FastMCP, predicate: str, *, offered: frozenset[str] = ALL_KNOWN, **more: Any
) -> dict[str, Any]:
    client = RecordingApp(app, allowed=offered | {"query_by_metadata"})
    arguments = {"space": "sp", "path": HERE, "predicate": predicate, **more}
    return (await client.call_tool("query_by_metadata", arguments)).structured_content


# --- an answer without a match (M-191) -----------------------------------------------------------


@pytest.mark.asyncio
async def test_a_key_that_no_file_has_is_said_with_what_the_tool_does_not_look_at(
    app: FastMCP, fed: Fed
) -> None:
    fed.add("a", {"stage": "raw", "owner": "x"})
    fed.add("b", {"stage": "raw"})
    fed.add("c")

    answer = await _ask(app, "effectiveQosReplicas=1")

    assert answer["matches"] == []
    assert answer["note"] == (
        "None of the 3 files read has a JSON metadata key 'effectiveQosReplicas', so this says "
        f"nothing about their QoS rules, copies, names or sizes. {WAYS}"
    )


@pytest.mark.asyncio
async def test_files_without_any_metadata(app: FastMCP, fed: Fed) -> None:
    fed.add("a")
    fed.add("b", {})
    note = (await _ask(app, "path=/sp/d/ & type=file"))["note"]
    assert note.startswith("None of the 2 files read has a JSON metadata key 'path' or 'type', so")


@pytest.mark.asyncio
async def test_one_file(app: FastMCP, fed: Fed) -> None:
    fed.add("a")
    note = (await _ask(app, "k=*"))["note"]
    assert note.startswith(
        "The one file read has no JSON metadata key 'k', so this says nothing about its QoS rules, "
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("predicate", ["stage=raw", "stage=*", "stage=raw & owner=x"])
async def test_a_match_is_answered_as_before(app: FastMCP, fed: Fed, predicate: str) -> None:
    fed.add("a", {"stage": "raw", "owner": "x"})
    answer = await _ask(app, predicate)
    assert len(answer["matches"]) == 1 and "note" not in answer


@pytest.mark.asyncio
async def test_a_key_that_is_there_with_other_values_is_answered_as_before(
    app: FastMCP, fed: Fed
) -> None:
    """A question about metadata, and "none" is its answer: nothing leads away from it."""
    fed.add("a", {"stage": "raw"})
    answer = await _ask(app, "stage=final")
    assert answer["matches"] == [] and "note" not in answer


@pytest.mark.asyncio
async def test_only_the_key_that_no_file_has_is_named(app: FastMCP, fed: Fed) -> None:
    fed.add("a", {"stage": "raw"})
    fed.add("b", {"stage": "raw"})
    note = (await _ask(app, "stage=raw & copies=1"))["note"]
    assert note.startswith("None of the 2 files read has a JSON metadata key 'copies', so")


@pytest.mark.asyncio
async def test_no_file_read_nothing_said_of_their_keys(app: FastMCP, fed: Fed) -> None:
    answer = await _ask(app, "k=v")
    assert (answer["matches"], answer["files_visited"]) == ([], 0) and "note" not in answer


@pytest.mark.asyncio
async def test_a_long_key_of_the_caller_is_cut(app: FastMCP, fed: Fed) -> None:
    fed.add("a")
    note = (await _ask(app, f"{'q' * 500}=1"))["note"]
    assert f"'{'q' * 60}…'" in note and "q" * 61 not in note


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("offered", "ends"),
    [
        (frozenset(), "copies, names or sizes."),
        (frozenset({"list_files_recursively"}), "Files are listed with list_files_recursively."),
        (
            frozenset({"get_file_qos_summary"}),
            "sizes. A file's QoS rules are read with get_file_qos_summary.",
        ),
    ],
)
async def test_a_tool_is_named_only_where_it_is_offered(
    app: FastMCP, fed: Fed, offered: frozenset[str], ends: str
) -> None:
    fed.add("a")
    fed.add("b")
    note = (await _ask(app, "k=v", offered=offered))["note"]
    assert note.endswith(ends)


# --- what is no predicate (M-192) ----------------------------------------------------------------


async def _refused(app: FastMCP, predicate: str, **more: Any) -> str:
    with pytest.raises(ToolError) as refused:
        await _ask(app, predicate, **more)
    return str(refused.value).removeprefix("Error calling tool 'query_by_metadata': ")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("predicate", "what"),
    [
        ("", "predicate must be a non-empty string"),
        (
            "true",
            "predicate clause 'true' must be 'key=value' or 'key=*' (use single '=', not '==')",
        ),
    ],
)
async def test_the_refusal_names_the_tools_that_do_what_was_meant(
    app: FastMCP, fed: Fed, predicate: str, what: str
) -> None:
    assert await _refused(app, predicate) == (
        f"Nothing was searched: {what}. This tool finds files by the JSON metadata set on them. "
        f"To list the files under a directory, {LISTS} {RULES}"
    )
    assert fed.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("space", "path", "shown"),
    [
        ("sp", "/sp/d/", "/sp/d/"),  # an absolute path
        ("/sp/d/", "/sp/d/", "/sp/d/"),  # in both inputs
        ("sp", "d", "/sp/d"),
        ("/sp/d", "/", "/sp/d"),
        ("sp", "/", "/sp"),
    ],
)
async def test_the_call_shown_has_the_path_that_was_given(
    app: FastMCP, fed: Fed, space: str, path: str, shown: str
) -> None:
    said = await _refused(app, "true", space=space, path=path)
    assert f'call list_files_recursively(parent_id_or_path="{shown}").' in said


@pytest.mark.asyncio
async def test_a_path_that_cannot_be_read_is_not_shown(app: FastMCP, fed: Fed) -> None:
    said = await _refused(app, "true", path="/../x")
    assert "To list the files under a directory, call list_files_recursively. " in said


@pytest.mark.asyncio
async def test_the_refusal_names_no_tool_that_is_not_offered(app: FastMCP, fed: Fed) -> None:
    said = await _refused(app, "true", offered=frozenset())
    assert said.endswith("This tool finds files by the JSON metadata set on them.")


# --- another sign than one "=" (M-227, design/68) ------------------------------------------------


@pytest.mark.asyncio
async def test_two_equals_signs_are_refused_with_the_call(app: FastMCP, fed: Fed) -> None:
    fed.add("a", {"stage": "raw"})
    fed.add("b", {"stage": "=raw"})
    assert await _refused(app, "stage==raw") == (
        "Nothing was searched: 'stage==raw' has more than one '='. A value that itself begins with "
        "'=' is given in quotes. With one '=', the call is: predicate=\"stage=raw\"."
    )
    assert fed.requests == []
    for predicate, name in (("stage=raw", "a"), ('stage="=raw"', "b")):
        found = (await _ask(app, predicate))["matches"]
        assert [match["path"] for match in found] == [f"/sp/d/{name}"]


@pytest.mark.asyncio
async def test_a_colon_is_refused_with_the_call(app: FastMCP, fed: Fed) -> None:
    assert await _refused(app, "stage: raw") == (
        "Nothing was searched: 'stage: raw' has ':' in place of '='. With '=', the call is: "
        'predicate="stage=raw".'
    )
    assert fed.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("predicate", "sign"), [("stage!=raw", "!="), ("size>100", ">"), ("replicas>=2", ">=")]
)
async def test_a_comparison_is_refused_with_the_ways_to_what_is_no_metadata_too(
    app: FastMCP, fed: Fed, predicate: str, sign: str
) -> None:
    """`size>100` may be meant of the file, not of its metadata, as in M-191 and M-192."""
    form = (
        f"Nothing was searched: '{predicate}' asks with '{sign}', and this tool cannot compare. In "
        "the JSON metadata set on files, 'key=value' finds those with exactly that value and "
        "'key=*' those with any."
    )
    reads = "The value itself is read with get_file_metadata, one file at a time."
    listing = f"To list the files under a directory, {LISTS}"
    assert await _refused(app, predicate) == f"{form} {reads} {listing} {RULES}"
    assert await _refused(app, predicate, offered=frozenset()) == form
    assert fed.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("predicate", "note"),
    [
        (
            'stage="raw"',
            "The quotes in 'stage=\"raw\"' were looked for as part of the value. Without them, the "
            'call is: predicate="stage=raw".',
        ),
        (
            "owner=x & stage='raw'",
            "The quotes in \"stage='raw'\" were looked for as part of the value. Without them, the "
            'call is: predicate="owner=x & stage=raw".',
        ),
        (
            "stage=raw and owner=x",
            "'raw and owner=x' was looked for as one value. Clauses are joined by '&', so the call "
            'is: predicate="stage=raw & owner=x".',
        ),
        (
            "stage='raw' AND owner = x and size=*",
            "\"'raw' AND owner = x and size=*\" was looked for as one value. Clauses are joined by "
            "'&', so the call is: predicate=\"stage=raw & owner=x & size=*\".",
        ),
        (
            "stage=raw or stage=final",
            "'raw or stage=final' was looked for as one value. This tool has no 'or': each side of "
            "it is a search of its own.",
        ),
        (
            "stage=raw and owner==x",
            "'raw and owner==x' was looked for as one value. Clauses are joined by '&'.",
        ),
    ],
)
async def test_an_empty_answer_says_what_was_read_as_the_value(
    app: FastMCP, fed: Fed, predicate: str, note: str
) -> None:
    """Nothing in the answer said why there was no match: the key is there."""
    fed.add("a", {"stage": "raw", "owner": "x", "size": 1})
    answer = await _ask(app, predicate)
    assert answer["matches"] == [] and answer["note"] == note
    if "the call is: predicate=" in note:
        call = json.loads(answer["note"].partition("the call is: predicate=")[2].removesuffix("."))
        assert len((await _ask(app, call))["matches"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("meta", "predicate"),
    [
        ({"stage": '"raw"'}, 'stage="raw"'),  # the quotes are the value's own
        ({"stage": "raw and owner=x"}, "stage=raw and owner=x"),
    ],
)
async def test_a_value_that_is_so_written_is_found_as_before(
    app: FastMCP, fed: Fed, meta: dict[str, str], predicate: str
) -> None:
    fed.add("a", meta)
    answer = await _ask(app, predicate)
    assert len(answer["matches"]) == 1 and "note" not in answer


@pytest.mark.asyncio
async def test_nothing_is_said_of_an_empty_answer_to_a_plain_value(app: FastMCP, fed: Fed) -> None:
    fed.add("a", {"stage": "raw", "title": "x"})
    for predicate in (
        "stage=final",
        "title=salt and water",
        "title=do or die",
        "stage='",
        "stage=",
    ):
        answer = await _ask(app, predicate)
        assert answer["matches"] == [] and "note" not in answer
    # a key that is on no file is the first thing to say (M-191)
    assert "has no JSON metadata key 'owner'" in (await _ask(app, 'owner="x"'))["note"]
