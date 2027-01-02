"""`set_file_metadata` merges JSON metadata into what the file has (M-183, design/61).

Onedata's PUT replaces all of it. Asked to set one key and to keep the others, models that had not
read them first took them away and said that they were kept. The form is JSON Merge Patch's (RFC
7396): what is not named stays, `null` removes. The answer names the call that leaves only the given
keys, by the names of those it would remove (M-240): without a call, models took "replace it with
exactly …" as done.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import merge_patch
from onedata_mcp.modules import files as files_module
from onedata_mcp.tool_call import ToolCalls
from test.unit.k2val.fakefed import FakeFed, Node, error

HAD = {"source": "lamp 2", "level": 18.5}
FILE, OTHER = "/sp/d/data_1.bin", "/sp/d"


class Fed(FakeFed):
    """One file with metadata; it keeps the requests about metadata, and answers those that `faults`
    names (`GET` or `PUT`) with the response or the exception there."""

    def __init__(self) -> None:
        super().__init__()
        parent = Node(self.new_id("dir"), "d", self.add_space("sp"), "DIR")
        file = Node(self.new_id("file"), "data_1.bin", parent.fid, "REG", meta=dict(HAD))
        self.nodes |= {parent.fid: parent, file.fid: file}
        self.sent: list[tuple[str, Any]] = []
        self.faults: dict[str, Any] = {}

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        if "/metadata/" in request.url.path:
            self.sent.append((request.method, request.content.decode() or None))
            if fault := self.faults.get(request.method):
                if isinstance(fault, Exception):
                    raise fault
                return fault
            if request.url.path.endswith(("/xattrs", "/rdf")):
                return httpx.Response(204)
        return await super().__call__(request)

    @property
    def meta(self) -> Any:
        return self.by_path(FILE).meta


@pytest.fixture
def fed(monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock) -> Fed:
    for name in [n for n in os.environ if n.startswith(("ONEDATA_MCP", "MCP_"))]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://local.k2val.datahub.test")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    fed = Fed()
    httpx_mock.add_callback(fed, is_reusable=True, is_optional=True)
    return fed


@pytest_asyncio.fixture
async def client(fed: Fed) -> AsyncIterator[Client]:
    app = FastMCP(name="onedata-mcp-test")
    app.add_middleware(ToolCalls())
    files_module.register_module(app)
    async with Client(app) as client:
        yield client


async def _set(
    client: Client, metadata: Any, kind: str = "json", path: str = FILE, **more: Any
) -> tuple[bool, Any]:
    arguments = {"file_id_or_path": path, "metadata_type": kind, "metadata": metadata, **more}
    result = await client.call_tool("set_file_metadata", arguments, raise_on_error=False)
    text = result.content[0].text
    if result.is_error:
        return True, text.removeprefix("Error calling tool 'set_file_metadata': ")
    answer = json.loads(text)
    assert answer.pop("file") == path  # M-243
    return False, answer


# --- what stays, what is set, what goes -----------------------------------------------------------


@pytest.mark.asyncio
async def test_a_key_is_added_beside_the_others_and_the_answer_says_so(
    client: Client, fed: Fed
) -> None:
    now = {**HAD, "grant": "G-12"}
    assert await _set(client, '{"grant": "G-12"}') == (
        False,
        {
            "json": now,
            "note": "grant was set. The file's other JSON metadata stays: source, level. "
            "To remove source, level as well, make the same call with replace=true.",
        },
    )
    assert fed.meta == now
    # one read, then everything in one write: every key is set or none is
    assert [method for method, _ in fed.sent] == ["GET", "PUT"]
    assert json.loads(fed.sent[1][1]) == now


@pytest.mark.asyncio
async def test_a_file_with_none_gets_what_is_given(client: Client, fed: Fed) -> None:
    fed.by_path(FILE).meta = None
    _, answer = await _set(client, '{"a": 1, "b": [2, null]}')
    assert answer == {"json": {"a": 1, "b": [2, None]}, "note": "a, b were set."}
    assert fed.meta == {"a": 1, "b": [2, None]}


@pytest.mark.asyncio
async def test_a_changed_key_is_shown_as_it_was(client: Client, fed: Fed) -> None:
    _, answer = await _set(client, '{"level": 12.5, "source": "lamp 2"}')
    assert answer["note"] == (
        "source was set. level was changed from 18.5 to 12.5."
    )  # nothing else is there, so no other call is named
    assert fed.meta == {"source": "lamp 2", "level": 12.5}


@pytest.mark.parametrize("yes", [True, "true"])
@pytest.mark.asyncio
async def test_replace_leaves_only_what_is_given(client: Client, fed: Fed, yes: Any) -> None:
    _, answer = await _set(client, '{"status": "final"}', replace=yes)
    assert answer == {
        "json": {"status": "final"},
        "removed": HAD,  # so that it can be set again
        "note": "status was set. The file's other JSON metadata was removed: source, level.",
    }
    assert fed.meta == {"status": "final"}


@pytest.mark.parametrize("no", [False, "false", None, "", "null"])
@pytest.mark.asyncio
async def test_without_replace_the_others_stay(client: Client, fed: Fed, no: Any) -> None:
    await _set(client, '{"status": "final"}', replace=no)
    assert fed.meta == {**HAD, "status": "final"}


@pytest.mark.asyncio
async def test_null_removes_a_key_and_the_others_stay(client: Client, fed: Fed) -> None:
    _, answer = await _set(client, '{"source": null, "draft": null}')
    assert answer == {
        "json": {"level": 18.5},
        "removed": {"source": HAD["source"]},
        "note": "source was removed. draft was not there. The file's other JSON metadata stays: "
        "level.",  # and no call that would leave only what was removed
    }
    assert fed.meta == {"level": 18.5}


@pytest.mark.asyncio
async def test_with_replace_a_null_is_a_value(client: Client, fed: Fed) -> None:
    await _set(client, '{"status": null}', replace=True)
    assert fed.meta == {"status": None}


@pytest.mark.asyncio
async def test_an_empty_object_changes_nothing_and_with_replace_empties(
    client: Client, fed: Fed
) -> None:
    _, answer = await _set(client, "{}")
    assert answer["note"] == "The file's other JSON metadata stays: source, level."
    assert fed.meta == HAD
    _, answer = await _set(client, "{}", replace=True)
    assert answer["note"] == "The file's other JSON metadata was removed: source, level."
    assert answer["removed"] == HAD and fed.meta == {}
    assert (await _set(client, "{}"))[1] == {"json": {}, "note": "Nothing was changed."}


# RFC 7396, appendix A: original, patch, result
APPENDIX_A = [
    ({"a": "b"}, {"a": "c"}, {"a": "c"}),
    ({"a": "b"}, {"b": "c"}, {"a": "b", "b": "c"}),
    ({"a": "b"}, {"a": None}, {}),
    ({"a": "b", "b": "c"}, {"a": None}, {"b": "c"}),
    ({"a": ["b"]}, {"a": "c"}, {"a": "c"}),
    ({"a": "c"}, {"a": ["b"]}, {"a": ["b"]}),
    ({"a": {"b": "c"}}, {"a": {"b": "d", "c": None}}, {"a": {"b": "d"}}),
    ({"a": [{"b": "c"}]}, {"a": [1]}, {"a": [1]}),
    (["a", "b"], ["c", "d"], ["c", "d"]),
    ({"a": "b"}, ["c"], ["c"]),
    ({"a": "foo"}, None, None),
    ({"a": "foo"}, "bar", "bar"),
    ({"e": None}, {"a": 1}, {"e": None, "a": 1}),
    ([1, 2], {"a": "b", "c": None}, {"a": "b"}),
    ({}, {"a": {"bb": {"ccc": None}}}, {"a": {"bb": {}}}),
]


@pytest.mark.parametrize(("old", "patch", "now"), APPENDIX_A)
def test_the_merge_is_rfc_7396s(old: Any, patch: Any, now: Any) -> None:
    before = json.dumps(old)
    assert merge_patch.merged(old, patch) == now and json.dumps(old) == before
    # so the tool may say `idempotentHint` (design/54)
    assert merge_patch.merged(now, patch) == now


# --- what cannot be merged ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "given", "what"),
    [(HAD, "[1, 2]", "what you gave"), (["a"], '{"b": 1}', "what the file has")],
)
@pytest.mark.asyncio
async def test_what_is_no_object_is_not_merged_and_nothing_goes(
    client: Client, fed: Fed, old: Any, given: str, what: str
) -> None:
    fed.by_path(FILE).meta = old
    is_error, text = await _set(client, given)
    has = " The file has: source, level." if old == HAD else ""
    assert is_error and text == (
        f"Nothing was changed: {what} is not a JSON object, so it cannot be merged.{has} If the "
        "user asked to replace all JSON metadata of the file, make the same call with replace=true."
    )
    assert fed.meta == old
    assert await _set(client, given, replace=True) == (
        False,
        {
            "json": json.loads(given),
            "removed": old,
            "note": "The file's JSON metadata is now what you gave. What it had before is gone, "
            "and is in `removed`.",
        },
    )
    assert fed.meta == json.loads(given)


# --- `null` and the like take nothing away (M-212) ------------------------------------------------

ALL_WOULD_GO = (
    "Nothing was changed: metadata is null, and with it all JSON metadata of the file would go. To "
    "remove one key, give that key as null and leave replace out: metadata='{\"<key>\": null}'. "
    "The file has: source, level."
)


@pytest.mark.parametrize("replace", [True, False, None])
@pytest.mark.parametrize("nothing", ["null", " null\n", "None", "undefined", "NULL", "nil"])
@pytest.mark.asyncio
async def test_null_for_all_of_it_is_refused(
    client: Client, fed: Fed, nothing: str, replace: bool | None
) -> None:
    """Bielik's call to remove one key: every key was gone, behind a bare 204."""
    assert await _set(client, nothing, replace=replace) == (True, ALL_WOULD_GO)
    assert fed.meta == HAD and [method for method, _ in fed.sent] == ["GET"]
    assert "replace=true" not in ALL_WOULD_GO  # it must not name the way to lose the rest


@pytest.mark.parametrize("replace", [True, False])
@pytest.mark.asyncio
async def test_null_on_a_file_with_none(client: Client, fed: Fed, replace: bool) -> None:
    fed.by_path(FILE).meta = None
    assert await _set(client, "null", replace=replace) == (
        True,
        "Nothing was changed: metadata is null, and the file has no JSON metadata.",
    )
    assert fed.meta is None


@pytest.mark.parametrize("replace", [True, False])
@pytest.mark.parametrize("given", ['"source"', '"null"', "7", "true", "0"])
@pytest.mark.asyncio
async def test_a_text_or_a_number_does_not_take_the_place_of_what_is_there(
    client: Client, fed: Fed, given: str, replace: bool
) -> None:
    assert await _set(client, given, replace=replace) == (
        True,
        f"Nothing was changed: metadata must be a JSON object, and {given} is not one. The file "
        "has: source, level.",
    )
    assert fed.meta == HAD


@pytest.mark.parametrize("empty", ["", "  \n"])
@pytest.mark.asyncio
async def test_an_empty_text_with_replace_removes_nothing(
    client: Client, fed: Fed, empty: str
) -> None:
    is_error, text = await _set(client, empty, replace=True)
    assert is_error and text.startswith("Nothing was changed: metadata is empty.")
    assert fed.meta == HAD and fed.sent == []


@pytest.mark.parametrize("nothing", ["null", "None", "undefined"])
@pytest.mark.asyncio
async def test_null_does_not_take_the_place_of_the_rdf(
    client: Client, fed: Fed, nothing: str
) -> None:
    assert await _set(client, nothing, "rdf") == (
        True,
        "Nothing was changed: RDF metadata is RDF/XML, and this is nothing.",
    )
    assert fed.sent == []


@pytest.mark.asyncio
async def test_what_a_replacement_took_is_cut_by_whole_keys(client: Client, fed: Fed) -> None:
    fed.by_path(FILE).meta = {"long": "x" * 1200, **HAD}
    _, answer = await _set(client, '{"status": "final"}', replace=True)
    assert answer["removed"] == HAD and answer["note"] == (
        "status was set. The file's other JSON metadata was removed: long, source, level. Too long "
        "to be shown in `removed`: long."
    )
    fed.by_path(FILE).meta = {"long": "x" * 1200}
    _, answer = await _set(client, "[1]", replace=True)
    assert answer == {
        "json": [1],
        "note": "The file's JSON metadata is now what you gave. What it had before is gone: long; "
        "with 1212 characters it is too long to be shown.",
    }


@pytest.mark.parametrize("old", [None, {}])
@pytest.mark.asyncio
async def test_a_list_goes_onto_a_file_with_none(client: Client, fed: Fed, old: Any) -> None:
    fed.by_path(FILE).meta = old
    assert await _set(client, "[1, 2]") == (False, {"status_code": 204, "body": ""})
    assert fed.meta == [1, 2]


# --- what is no JSON (M-209) ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_pair_with_one_reading_is_merged_as_an_object(client: Client, fed: Fed) -> None:
    now = {**HAD, "grant": "G-12"}
    is_error, answer = await _set(client, "grant=G-12")
    assert (is_error, fed.meta, answer["json"]) == (False, now, now)
    assert answer["read_as"] == 'metadata was not JSON: it was read as {"grant": "G-12"}.'
    is_error, answer = await _set(client, '{"grant": "G-12"}')
    assert "read_as" not in answer


@pytest.mark.parametrize("text", ["done=true", "command=limit=5", "{status: final}", '{"a": 1'])
@pytest.mark.asyncio
async def test_what_may_mean_two_things_is_refused_before_any_request(
    client: Client, fed: Fed, text: str
) -> None:
    is_error, said = await _set(client, text)
    assert is_error and said.startswith("Nothing was changed: metadata ")
    assert fed.requests == [] and fed.meta == HAD


@pytest.mark.parametrize(("kind", "text"), [("rdf", "<a>grant=G-12</a>"), ("xattrs", "grant=G-12")])
@pytest.mark.asyncio
async def test_other_metadata_is_sent_as_it_comes(
    client: Client, fed: Fed, kind: str, text: str
) -> None:
    await _set(client, text, kind=kind)
    assert fed.sent == [("PUT", text)]


@pytest.mark.asyncio
async def test_onedata_s_refusal_of_other_json_is_said_in_words(client: Client, fed: Fed) -> None:
    fed.by_path(FILE).meta = None
    fed.faults = {"PUT": httpx.Response(400, json={"error": {"id": "badValueJSON"}})}
    is_error, said = await _set(client, "[1, 2]")
    assert is_error and fed.sent[-1] == ("PUT", "[1, 2]")
    assert said.startswith("Nothing was changed: Onedata refused this as JSON metadata. Give a ")


# --- on how many files the same was set (M-208) ---------------------------------------------------


@pytest.mark.asyncio
async def test_the_answer_counts_the_files_that_were_given_the_same(
    client: Client, fed: Fed
) -> None:
    here = fed.by_path(FILE).parent
    for n in (2, 3):
        file = Node(fed.new_id("file"), f"data_{n}.bin", here, "REG")
        fed.nodes[file.fid] = file
    paths = [f"/sp/d/data_{n}.bin" for n in (1, 2, 3, 3)]

    notes = [(await _set(client, '{"grant": "G-12"}', path=path))[1]["note"] for path in paths]
    assert notes == [
        "grant was set. The file's other JSON metadata stays: source, level. "
        "To remove source, level as well, make the same call with replace=true.",
        "grant was set. This is the 2nd file in this session on which it was set to this value.",
        "grant was set. This is the 3rd file in this session on which it was set to this value.",
        "grant was set. This is the 3rd file in this session on which it was set to this value.",
    ]
    _, answer = await _set(client, '{"grant": "G-13"}', path=paths[1])
    assert answer["note"] == 'grant was changed from "G-12" to "G-13".'
    for path in paths[1:3]:
        _, answer = await _set(client, '{"grant": "G-14", "run": 4}', path=path)
    assert answer["note"].startswith('run was set. grant was changed from "G-12" to "G-14". ')
    assert answer["note"].endswith(
        "This is the 2nd file in this session on which these values were set."
    )


@pytest.mark.asyncio
async def test_a_directory_is_not_among_the_files_counted(client: Client, fed: Fed) -> None:
    for path in (OTHER, FILE):
        _, answer = await _set(client, '{"grant": "G-12"}', path=path)
    assert "in this session" not in answer["note"]


@pytest.mark.parametrize(
    ("n", "said"), [(2, "2nd"), (3, "3rd"), (4, "4th"), (11, "11th"), (21, "21st"), (112, "112th")]
)
def test_the_number_is_said_as_an_ordinal(n: int, said: str) -> None:
    note = merge_patch.answer({}, {"grant": "G-12"}, {"grant": "G-12"}, same_on=n)["note"]
    assert note == (
        f"grant was set. This is the {said} file in this session on which it was set to this value."
    )


# --- a failure loses nothing ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_what_the_file_has_unread_nothing_is_written(client: Client, fed: Fed) -> None:
    fed.faults = {"GET": error(403, "eacces")}
    is_error, _ = await _set(client, '{"a": 1}')
    assert is_error and [method for method, _ in fed.sent] == ["GET"] and fed.meta == HAD
    # with replace there is nothing to keep, so nothing to wait for
    is_error, answer = await _set(client, '{"a": 1}', replace=True)
    assert (is_error, fed.meta) == (False, {"a": 1})
    assert answer == {
        "json": {"a": 1},
        "note": "a was set. What the file had before could not be read, so what was removed is not "
        "known.",
    }
    fed.by_path(FILE).meta = dict(HAD)
    assert (await _set(client, "[1]", replace=True))[0] and fed.meta == HAD  # not sent unread


@pytest.mark.asyncio
async def test_a_read_with_no_answer_says_that_nothing_was_changed(
    client: Client, fed: Fed
) -> None:
    fed.faults = {"GET": httpx.ReadTimeout("slow")}
    is_error, text = await _set(client, '{"a": 1}')
    assert is_error and " Nothing was changed. Make the same call once more." in text
    assert fed.meta == HAD


# --- a long one, xattrs, RDF, a directory ---------------------------------------------------------


@pytest.mark.asyncio
async def test_long_metadata_is_left_out_of_the_answer(client: Client, fed: Fed) -> None:
    """A model reads the answer again in every round."""
    fed.by_path(FILE).meta = {f"key_{i:03}": "x" * 20 for i in range(50)}
    _, answer = await _set(client, json.dumps({"key_000": "y" * 300, "z": 1}))
    now = {**{f"key_{i:03}": "x" * 20 for i in range(50)}, "key_000": "y" * 300, "z": 1}
    assert fed.meta == now and list(answer) == ["note"]
    assert answer["note"] == (
        "z was set. key_000 was changed. The file's other JSON metadata stays: "
        + ", ".join(f"key_{i:03}" for i in range(1, 21))
        + ", and 29 more. To remove "
        + ", ".join(f"key_{i:03}" for i in range(1, 21))
        + ", and 29 more as well, make the same call with replace=true. The "
        f"file's JSON metadata now has 51 keys and {len(json.dumps(now))} characters; it is left "
        "out."
    )


@pytest.mark.asyncio
async def test_xattrs_and_rdf_are_as_before(client: Client, fed: Fed) -> None:
    written = (False, {"status_code": 204, "body": ""})
    assert await _set(client, '{"k": "1"}', "xattrs") == written
    assert await _set(client, "<rdf/>", "rdf") == written
    assert await _set(client, "<rdf/>", "rdf", replace=True) == written
    assert [method for method, _ in fed.sent] == ["PUT"] * 3
    is_error, text = await _set(client, '{"k": "1"}', "xattrs", replace=True)
    assert is_error and text == (
        "Nothing was changed: replace is for JSON metadata. Xattrs that you do not give stay as "
        "they are."
    )


@pytest.mark.asyncio
async def test_on_a_directory_that_is_said_first(client: Client, fed: Fed) -> None:
    arguments = {"file_id_or_path": OTHER, "metadata_type": "custom", "metadata": '{"a": 1}'}
    answer = (await client.call_tool("set_file_metadata", arguments)).structured_content
    assert answer == {
        "file": OTHER,
        "json": {"a": 1},
        "note": f"{files_module.DIRECTORY_METADATA_NOTE} a was set.",
    }


@pytest.mark.asyncio
async def test_the_published_definition_is_the_one_tried_on_models(client: Client) -> None:
    tool = next(t for t in await client.list_tools() if t.name == "set_file_metadata")
    assert " ".join((tool.description or "").split()) == (
        "Set metadata for a given file id or path by metadata type. JSON is merged into what the "
        "file has: keys that you do not give stay as they are, and a key given as null is removed. "
        "Xattrs that you do not give stay as they are. RDF is replaced as a whole."
    )
    assert tool.inputSchema["properties"]["replace"] == {
        "type": "boolean",
        "description": "(Optional) true: all JSON metadata of the file is replaced with what you "
        "give; its other keys are removed.",
    }
    assert "replace" not in tool.inputSchema["required"]
