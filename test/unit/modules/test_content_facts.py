"""What the read and the write of a file's content state about it (M-86, design/24).

PPAM's A4 offers no copy: the model reads the file with `download_file` and writes it with
`create_file`, so the content passes through the model. Qwen4 (16 of 16), Qwen3.6 (16 of 16) and,
in PPAM's own run, GLM-4.7 and Qwen3.6 wrote it back without the source's trailing newline, 18
bytes for 19, and Qwen4 answered "content identical, 19 bytes". Onedata 25.0 has no copy of a file
in its REST API. So both tools state, from the bytes themselves, the content's size and whether it
ends with a newline: `download_file` of what it read (`size_bytes` was there; `ends_with_newline`
is new), and `create_file` of what it wrote, beside the new file's id. A model can compare the two;
the server claims nothing it has not counted.
"""

from __future__ import annotations

import json
import re
from urllib.parse import quote

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.modules import files as files_module

API = "https://provider.example/api/v3/oneprovider"
A4_SOURCE = b"id,value\n1,42\n2,13\n"  # PPAM A4's fixture, 19 bytes


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def files_mcp() -> FastMCP:
    mcp = FastMCP(name="onedata-mcp-test")
    files_module.register_module(mcp)
    return mcp


def _lookup_url(path: str) -> str:
    return f"{API}/lookup-file-id/{quote(path, safe='')}"


def _file(httpx_mock: HTTPXMock, raw: bytes) -> None:
    httpx_mock.add_response(
        method="POST", url=_lookup_url("/space/data.csv"), json={"fileId": "fid"}, is_reusable=True
    )
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/fid", json={"type": "REG", "size": len(raw)}
    )
    httpx_mock.add_response(method="GET", url=f"{API}/data/fid/content", content=raw)


async def _download(files_mcp: FastMCP) -> dict:
    async with Client(files_mcp) as client:
        result = await client.call_tool("download_file", {"file_id_or_path": "/space/data.csv"})
    assert isinstance(result.data, dict)
    return result.data


# --- download_file: the content read -------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("raw", "size", "newline"),
    [
        (A4_SOURCE, 19, True),  # A4's source
        (A4_SOURCE[:-1], 18, False),  # the copy the models made: no trailing newline
        (b"", 0, False),  # empty
        (b"\n", 1, True),
        (b"a\r\n", 3, True),  # a CRLF line still ends with a newline byte
        (b"a\r", 2, False),
        ("héllo\n".encode(), 7, True),  # multi-byte: bytes, not characters
        (b"\xff\xfe\n", 3, True),  # not UTF-8: read from the bytes, not the decoded text
        (b"\xff\xfe", 2, False),
    ],
)
async def test_download_file_states_size_and_trailing_newline_from_the_bytes(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, raw: bytes, size: int, newline: bool
) -> None:
    _file(httpx_mock, raw)

    payload = await _download(files_mcp)

    assert payload["size_bytes"] == size
    assert payload["ends_with_newline"] is newline
    assert payload["content"] == raw.decode("utf-8", errors="replace")


@pytest.mark.asyncio
async def test_download_file_states_the_facts_before_the_content(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    """Batch 14 (design/42): with the size and the final newline read first, LFM3 copied the
    content exactly in 23 of 29 next messages, from 10. In the text a model reads, too."""
    _file(httpx_mock, A4_SOURCE)

    async with Client(files_mcp) as client:
        result = await client.call_tool("download_file", {"file_id_or_path": "/space/data.csv"})

    order = ["file", "size_bytes", "ends_with_newline", "content", "content_type"]
    assert list(result.data) == order
    assert list(json.loads(result.content[0].text)) == list(result.data)


# --- create_file: the content written ------------------------------------------------------------


def _create_at_path(httpx_mock: HTTPXMock) -> None:
    """create_parents true (the default): the space's root, then a PUT of the path."""
    httpx_mock.add_response(method="POST", url=_lookup_url("/space"), json={"fileId": "root-id"})
    httpx_mock.add_response(
        method="PUT",
        url=re.compile(re.escape(f"{API}/data/root-id/path/") + r"archive/data\.csv\?.*"),
        json={"fileId": "new-fid"},
    )


def _create_as_child(httpx_mock: HTTPXMock) -> None:
    """create_parents false: the parent's lookup, then a POST of the child."""
    httpx_mock.add_response(
        method="POST", url=_lookup_url("/space/archive"), json={"fileId": "dir-id"}
    )
    httpx_mock.add_response(
        method="POST",
        url=re.compile(re.escape(f"{API}/data/dir-id/children") + r"\?.*"),
        json={"fileId": "new-fid"},
    )


async def _create(files_mcp: FastMCP, content: str, **extra: object) -> dict:
    async with Client(files_mcp) as client:
        result = await client.call_tool(
            "create_file", {"path": "/space/archive/data.csv", "content": content, **extra}
        )
    assert not result.is_error
    assert isinstance(result.data, dict)
    answer = dict(result.data)
    assert answer.pop("file") == "/space/archive/data.csv"  # M-243
    return answer


def _body_sent(httpx_mock: HTTPXMock) -> bytes:
    """The body of the one write request (the PUT of a path or the POST of a child), empty
    bodies included: never a lookup's."""
    writes = [
        r
        for r in httpx_mock.get_requests()
        if (r.method == "PUT" and "/path/" in r.url.path)
        or (r.method == "POST" and r.url.path.endswith("/children"))
    ]
    assert len(writes) == 1
    return writes[0].content


CREATED = [
    (A4_SOURCE.decode(), 19, True),
    (A4_SOURCE.decode()[:-1], 18, False),  # the models' copy: the newline dropped
    ("héllo\n", 7, True),  # bytes as written (UTF-8), not characters
    ("a\r\n", 3, True),
    ("", 0, False),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("create_parents", [True, False])
@pytest.mark.parametrize(("content", "size", "newline"), CREATED)
async def test_create_file_states_what_it_wrote_beside_the_id(
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
    content: str,
    size: int,
    newline: bool,
    create_parents: bool,
) -> None:
    """On both request paths (create_parents true: the PUT of the path; false: the POST of a
    child), the facts are of exactly the bytes sent (the external review)."""
    (_create_at_path if create_parents else _create_as_child)(httpx_mock)

    payload = await _create(files_mcp, content, create_parents=create_parents)

    assert payload == {"fileId": "new-fid", "size_bytes": size, "ends_with_newline": newline}
    sent = _body_sent(httpx_mock)
    assert sent == content.encode("utf-8")
    assert len(sent) == size  # the count is of the bytes sent, not of the text
    assert sent.endswith(b"\n") is newline


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("content", "extra", "added"),
    [
        ("92.5\\n", {}, ""),
        ("a,b\n1,2\\n", {}, ""),  # real line breaks before it do not make it one
        ("92.5\\n", {"ends_with_newline": True}, files_module.NEWLINE_ADDED + " "),
    ],
)
async def test_a_backslash_and_n_at_the_end_are_said_and_kept(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, content: str, extra: dict, added: str
) -> None:
    """M-241: written as given, and the answer says what the content ends with."""
    _create_at_path(httpx_mock)

    payload = await _create(files_mcp, content, **extra)

    assert payload["note"] == added + files_module.ENDS_IN_BACKSLASH_N
    assert _body_sent(httpx_mock) == (content + ("\n" if extra else "")).encode("utf-8")


@pytest.mark.asyncio
@pytest.mark.parametrize("content", ["92.5\n", "a\\nb", 'print("a\\n")', "n"])
async def test_nothing_is_said_of_a_content_that_does_not_end_so(
    httpx_mock: HTTPXMock, files_mcp: FastMCP, content: str
) -> None:
    _create_at_path(httpx_mock)

    assert "note" not in await _create(files_mcp, content)


@pytest.mark.asyncio
async def test_a_read_and_a_write_of_the_same_bytes_state_the_same(
    httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    """The comparison a model can make: the copy's facts equal the source's only when the bytes
    do (for UTF-8 content, which `download_file` gives back unchanged)."""
    _file(httpx_mock, A4_SOURCE)
    _create_at_path(httpx_mock)

    read = await _download(files_mcp)
    written = await _create(files_mcp, read["content"])

    assert (written["size_bytes"], written["ends_with_newline"]) == (
        read["size_bytes"],
        read["ends_with_newline"],
    )


# --- the descriptions name every field of the result ---------------------------------------------


@pytest.mark.asyncio
async def test_the_descriptions_name_the_fields_returned(files_mcp: FastMCP) -> None:
    async with Client(files_mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}

    download = tools["download_file"].description or ""
    create = tools["create_file"].description or ""
    assert "Returns ``{content, size_bytes, ends_with_newline, content_type}``." in download
    assert "Returns ``{fileId, size_bytes, ends_with_newline}``" in create
    assert "Returns the file id of the created file." not in create


@pytest.mark.asyncio
async def test_create_file_s_description_names_no_other_tool(files_mcp: FastMCP) -> None:
    """M-81's class (design/10, gate 2): a description names no other tool, since a scenario may
    not offer it (A4 and A5 offer create_file without create_directory). The coordinator's
    decision on design/24: the sentence pointing to create_directory goes, the warning stays."""
    async with Client(files_mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}

    create = tools["create_file"].description or ""
    for other in set(tools) - {"create_file"}:
        assert other not in create, other
    assert "Do NOT use this to create a directory" in create
