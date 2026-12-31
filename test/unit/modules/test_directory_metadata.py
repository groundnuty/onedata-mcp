"""`set_file_metadata` on a directory says that the directory's own metadata was set (M-92,
design/25).

PPAM's A2 asks to tag every file under a directory. Bielik-11B-v3.2 made one call, on the
directory itself, in all 15 of its valid A2 trials (and the same in A1's 16), got Onedata's
`{"status_code": 204, "body": ""}` and answered "done": the files had nothing. After a write the
server now reads the target's type, and when it is a directory the answer says so beside the
same fields: a fact the server checked, naming no tool and no step. A regular file's answer
does not say it, nor one whose type cannot be read: the write happened. Since M-183 the answer
also says what became of each key (test_merge_metadata.py), after this note. With the small-model
gate NameDirectoryFiles it counts the files, and names a few (M-195, design/49).
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import unquote

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val import ppam_oracles as po
from onedata_mcp.modules import files as files_module
from onedata_mcp.small_model_gates import GATES, GATES_ENV, written
from test.unit.object_ids import file_id

INBOX = "/omcp-bielik/logs-x/a2/inbox"
MSG = f"{INBOX}/msg00.txt"
FILE_ID = file_id("0cb444f249735948f20eaf93a2dfe54bch3e33", "s0")
WRITTEN = {"json": {"reviewed": False}, "note": "reviewed was set."}
ON_A_DIRECTORY = {
    **WRITTEN,
    "note": f"{files_module.DIRECTORY_METADATA_NOTE} {WRITTEN['note']}",
}


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token-z")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.delenv(GATES_ENV, raising=False)


@pytest.fixture
def files_mcp() -> FastMCP:
    mcp = FastMCP(name="onedata-mcp-test")
    files_module.register_module(mcp)
    return mcp


class Fed:
    """Paths -> (id, type). A PUT of metadata answers 204, or `put_answer`; a read of it, that
    there is none, or `has`; a read of `type` answers the type, or `type_answer` in its place (a
    failure). The listing of a directory's files answers `files`, with `more` as its next page's
    token, and fails without them."""

    def __init__(
        self,
        entries: dict[str, tuple[str, str]],
        *,
        type_answer: httpx.Response | None = None,
        put_answer: httpx.Response | None = None,
        files: list[str] | None = None,
        more: str | None = None,
        has: Any = None,
    ) -> None:
        self.files, self.more, self.has = files, more, has
        self.entries = entries
        self.types = dict(entries.values())
        self.type_answer = type_answer
        self.put_answer = put_answer
        self.requests: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        rel = request.url.raw_path.decode().removeprefix("/api/v3/oneprovider")
        self.requests.append(f"{request.method} {rel.split('?')[0]}")
        if request.method == "POST" and rel.startswith("/lookup-file-id/"):
            path = unquote(rel.removeprefix("/lookup-file-id/")).rstrip("/")
            if path in self.entries:
                return httpx.Response(200, json={"fileId": self.entries[path][0]})
            return httpx.Response(
                400, json={"error": {"id": "posix", "details": {"errno": "enoent"}}}
            )
        if request.method == "PUT" and "/metadata/" in rel:
            return self.put_answer or httpx.Response(204)
        if request.method == "GET" and rel.endswith("/metadata/json") and self.has is not None:
            return httpx.Response(200, json=self.has)
        if request.method == "GET" and rel.endswith("/metadata/json"):
            return httpx.Response(
                400, json={"error": {"id": "posix", "details": {"errno": "enodata"}}}
            )
        if request.method == "GET" and rel.endswith("/files"):
            if self.files is None:
                return httpx.Response(500, json={"error": {"id": "internalServerError"}})
            listed = [{"path": path} for path in self.files]
            return httpx.Response(200, json={"files": listed, "nextPageToken": self.more})
        if request.method == "GET" and rel.startswith("/data/"):
            if self.type_answer is not None:
                return self.type_answer
            asked = json.loads(request.content or b"{}").get("attributes")
            assert asked == ["type"], asked
            return httpx.Response(200, json={"type": self.types[rel.split("/")[2]]})
        raise AssertionError(f"unexpected request {request.method} {rel}")


def _a2() -> dict[str, tuple[str, str]]:
    return {INBOX: ("dirInbox", "DIR"), MSG: ("fileMsg", "REG"), "/omcp-bielik": ("root", "DIR")}


async def _set(mcp: FastMCP, target: str, **extra: Any) -> Any:
    args = {"file_id_or_path": target, "metadata_type": "custom", "metadata": '{"reviewed": false}'}
    async with Client(mcp) as client:
        return await client.call_tool("set_file_metadata", {**args, **extra}, raise_on_error=False)


def _answer(result: Any) -> Any:
    """What the model reads: the text the harness records (`_result_to_text`)."""
    answer = json.loads(result.content[0].text)
    assert next(iter(answer)) == "file"  # M-243: what was written is this file's subject
    del answer["file"]
    return answer


def test_the_note_says_how_to_tag_the_files_and_names_no_tool_path_or_digit() -> None:
    """With the first sentence alone Bielik stopped, the files untagged; the second sentence
    names the step (design/36)."""
    note = files_module.DIRECTORY_METADATA_NOTE
    assert note == (
        "This is a directory: the metadata was set on the directory itself, not on the files in "
        "it. To set it on the files, set it on each file by its own path."
    )
    assert "/" not in note and not any(c.isdigit() for c in note)
    assert "_file" not in note and "list_" not in note


ON_IT = "This is a directory: the metadata was set on the directory itself, not on the"
NAMED = "NameDirectoryFiles"


@pytest.fixture(params=[(NAMED,), tuple(GATES)], ids=["its gate", "every gate"])
def gate(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """On, alone and with all the others: they do not change its answer."""
    monkeypatch.setenv(GATES_ENV, written(request.param))


@pytest.mark.parametrize("on", [(), tuple(set(GATES) - {NAMED})], ids=["none", "the others"])
@pytest.mark.asyncio
async def test_with_the_gate_off_the_files_are_not_looked_at(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch, on: tuple[str, ...]
) -> None:
    """LFM3 set the metadata on files that the note had named, and that it was to leave alone."""
    monkeypatch.setenv(GATES_ENV, written(on))
    fed = Fed(_a2(), files=["msg00.txt"])
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _set(files_mcp, INBOX)
    named = {"file": INBOX, **ON_A_DIRECTORY}
    assert result.content[0].text == json.dumps(named, separators=(",", ":"))
    assert not [request for request in fed.requests if request.endswith("/files")]


@pytest.mark.usefixtures("gate")
@pytest.mark.parametrize("target", [INBOX, f"{INBOX}/"])
@pytest.mark.asyncio
async def test_the_files_of_the_directory_are_counted_and_named(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, target: str
) -> None:
    """M-195: told only that the files were not tagged, Bielik looked for them with the metadata
    search, up to 40 times. The paths come last, so that nothing is read as part of one."""
    httpx_mock.add_callback(Fed(_a2(), files=["msg00.txt", "old/msg01.txt"]), is_reusable=True)
    assert _answer(await _set(files_mcp, target, replace=True))["note"] == (
        f"{ON_IT} 2 files in it. reviewed was set. To set it on the files, set it on each of them "
        f"by its own path: {MSG}, {INBOX}/old/msg01.txt"
    )


@pytest.mark.usefixtures("gate")
@pytest.mark.asyncio
async def test_a_listing_that_fails_leaves_the_plain_note(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    httpx_mock.add_callback(Fed(_a2()), is_reusable=True)
    assert _answer(await _set(files_mcp, INBOX)) == ON_A_DIRECTORY


@pytest.mark.usefixtures("gate")
@pytest.mark.asyncio
async def test_one_file_and_none(httpx_mock: HTTPXMock, files_mcp: FastMCP) -> None:
    fed = Fed(_a2(), files=["msg00.txt"])
    httpx_mock.add_callback(fed, is_reusable=True)
    assert _answer(await _set(files_mcp, INBOX, replace=True))["note"] == (
        f"{ON_IT} one file in it. reviewed was set. To set it on the file, set it by the file's "
        f"path: {MSG}"
    )
    fed.files = []
    assert _answer(await _set(files_mcp, INBOX))["note"] == (
        "This is a directory without files: the metadata was set on the directory itself. "
        "reviewed was set."
    )


@pytest.mark.usefixtures("gate")
@pytest.mark.parametrize(("more", "count"), [(None, "11"), ("next", "more than 11")])
@pytest.mark.asyncio
async def test_many_files_are_counted_not_named(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, more: str | None, count: str
) -> None:
    """The tool that lists them is named only where it is offered: there is no such call here."""
    fed = Fed(_a2(), files=[f"m{i}" for i in range(files_module.FILES_NAMED + 1)], more=more)
    httpx_mock.add_callback(fed, is_reusable=True)
    assert _answer(await _set(files_mcp, INBOX, replace=True))["note"] == (
        f"{ON_IT} {count} files in it. reviewed was set. To set it on the files, set it on each "
        "file by its own path."
    )


@pytest.mark.parametrize("target", [INBOX, f"{INBOX}/"])
@pytest.mark.asyncio
async def test_bielik_s_call_on_the_directory_says_so(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, target: str
) -> None:
    fed = Fed(_a2())
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _set(files_mcp, target)
    assert not result.is_error
    assert _answer(result) == ON_A_DIRECTORY
    # the read that a merge needs, the write, then the type of what was written to, by its id (no
    # second lookup, which could name another entry by then)
    assert fed.requests == [
        f"POST /lookup-file-id/{target.replace('/', '%2F')}",
        "GET /data/dirInbox/metadata/json",
        "PUT /data/dirInbox/metadata/json",
        "GET /data/dirInbox",
    ]


@pytest.mark.asyncio
async def test_a_regular_file_s_answer_does_not_say_so(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = Fed(_a2())
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _set(files_mcp, MSG)
    assert _answer(result) == WRITTEN
    assert "PUT /data/fileMsg/metadata/json" in fed.requests


@pytest.mark.asyncio
async def test_a_directory_given_by_id_says_so_too(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = Fed({"/omcp-bielik/d": (FILE_ID, "DIR")})
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _set(files_mcp, FILE_ID, metadata_type="json")
    assert _answer(result) == ON_A_DIRECTORY
    assert not [r for r in fed.requests if "lookup" in r]


@pytest.mark.parametrize(
    "fed",
    [
        Fed(_a2(), type_answer=httpx.Response(500, json={"error": {"id": "internalServerError"}})),
        Fed(_a2(), type_answer=httpx.Response(200, json={"name": "inbox"})),  # no type
        Fed(_a2(), type_answer=httpx.Response(200, text="not json")),
        Fed(_a2(), type_answer=httpx.Response(400, json={"error": {"id": "notFound"}})),
    ],
)
@pytest.mark.asyncio
async def test_a_type_that_cannot_be_read_leaves_the_answer_as_it_was(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, fed: Fed
) -> None:
    """The write happened: no error, and nothing said about what the target is."""
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _set(files_mcp, INBOX)
    assert not result.is_error
    assert _answer(result) == WRITTEN


@pytest.mark.asyncio
async def test_a_failed_write_raises_as_before_and_reads_no_type(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    fed = Fed(_a2(), put_answer=httpx.Response(403, json={"error": {"id": "forbidden"}}))
    httpx_mock.add_callback(fed, is_reusable=True)
    result = await _set(files_mcp, INBOX)
    assert result.is_error
    assert not [r for r in fed.requests if r.startswith("GET") and "metadata" not in r]


@pytest.mark.asyncio
async def test_a_refused_metadata_type_makes_no_request(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    result = await _set(files_mcp, INBOX, metadata_type="tags")
    assert result.is_error
    assert not httpx_mock.get_requests()


@pytest.mark.asyncio
async def test_the_description_does_not_name_directories(files_mcp: FastMCP) -> None:
    """The note is present only when it applies, like `read_as`: the description does not list the
    answer's fields."""
    async with Client(files_mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
    description = tools["set_file_metadata"].description or ""
    assert description.startswith("Set metadata for a given file id or path by metadata type.")
    assert "directory" not in description


def test_an_a1_answer_that_echoes_the_note_counts_as_before() -> None:
    """A1's reader takes a count; the note has no digit."""
    note = files_module.DIRECTORY_METADATA_NOTE
    assert po.a1_count(f"{note}\n\ntagged=5") == 5
    assert po.a1_count(f"tagged=5\n\n{note}") == 5
