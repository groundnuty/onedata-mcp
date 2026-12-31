"""Tests for `onedata_mcp/modules/files.py` MCP wrapper layer.

Most behavioural coverage lives in `test/unit/api/test_files.py` against
the API layer. The tests here exercise the wrapper-specific contracts
introduced for M-10 / M-11 / M-12:

- M-10: `download_file` MCP tool returns a dict envelope with
  `size_bytes` reflecting UTF-8 byte length (not character length).
- M-11: `create_file` raises a defensive ValueError on the
  empty-content + no-extension shape (the V3/GLM A4 mkdir-trap), and
  `create_directory` is registered as a separate tool.
- M-12: `list_files_recursively`'s `prefix` parameter docstring
  documents the relative-only contract.
"""

from __future__ import annotations

import json
import re
from urllib.parse import quote

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api.files import DEFAULT_FILE_ATTRIBUTE_KEYS
from onedata_mcp.api.files import get_file_attributes as api_get_file_attributes
from onedata_mcp.modules import files as files_module
from test.unit.object_ids import file_id


def _set_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


def _lookup_url(path: str) -> str:
    return f"https://provider.example/api/v3/oneprovider/lookup-file-id/{quote(path, safe='')}"


def _mock_available_spaces(httpx_mock: HTTPXMock, names: list[str]) -> None:
    space_ids = [f"s{i}" for i in range(len(names))]
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/spaces",
        json=[
            {"name": name, "spaceId": space_id}
            for space_id, name in zip(space_ids, names, strict=True)
        ],
        is_reusable=True,
        is_optional=True,
    )
    for space_id, name in zip(space_ids, names, strict=True):
        httpx_mock.add_response(
            method="GET",
            url=f"https://onezone.example/api/v3/onezone/spaces/{space_id}",
            json={"name": name},
            is_reusable=True,
            is_optional=True,
        )


@pytest.fixture(autouse=True)
def _mock_spaces(httpx_mock: HTTPXMock) -> None:
    _mock_available_spaces(httpx_mock, ["space"])


@pytest.fixture
def files_mcp() -> FastMCP:
    """A FastMCP instance with only the files module registered."""
    mcp = FastMCP(name="onedata-mcp-test")
    files_module.register_module(mcp)
    return mcp


# ---------------------------------------------------------------------------
# M-10: download_file returns {content, size_bytes, content_type}
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_download_file_wrapper_returns_envelope_for_ascii(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url=_lookup_url("/space/note.txt"),
        json={"fileId": "fid-ascii"},
        is_reusable=True,
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/fid-ascii",
        json={"type": "REG", "size": 5},
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/fid-ascii/content",
        text="hello",
        headers={"Content-Type": "text/plain"},
    )

    async with Client(files_mcp) as client:
        result = await client.call_tool("download_file", {"file_id_or_path": "/space/note.txt"})

    payload = result.data
    assert isinstance(payload, dict)
    assert payload["content"] == "hello"
    assert payload["size_bytes"] == 5
    assert payload["size_bytes"] == len(b"hello")
    assert payload["content_type"] == "text/plain"


@pytest.mark.asyncio
async def test_download_file_wrapper_size_bytes_for_multibyte_utf8(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
) -> None:
    """size_bytes counts BYTES not characters — the M-10 contract.

    Use UTF-8 multi-byte content: 'héllo' is 6 bytes (é = 2 bytes) but 5
    characters. The agent that does ``len(content)`` would report 5 bytes
    incorrectly; ``size_bytes`` must report 6.
    """
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url=_lookup_url("/space/utf.txt"),
        json={"fileId": "fid-utf"},
        is_reusable=True,
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/fid-utf",
        json={"type": "REG", "size": 6},
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/fid-utf/content",
        content="héllo".encode(),
    )

    async with Client(files_mcp) as client:
        result = await client.call_tool("download_file", {"file_id_or_path": "/space/utf.txt"})

    payload = result.data
    assert isinstance(payload, dict)
    assert payload["content"] == "héllo"
    assert len(payload["content"]) == 5  # character count
    assert payload["size_bytes"] == 6  # byte count — the canonical answer
    assert payload["size_bytes"] == len("héllo".encode())


# ---------------------------------------------------------------------------
# M-11: create_parents=True default + defensive mkdir-trap error
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_file_defaults_create_parents_true(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
) -> None:
    """Calling create_file WITHOUT specifying create_parents should default
    to the path-create flow (PUT /data/{root}/path/{rel}?create_parents=true).
    """
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url=_lookup_url("/space"),
        json={"fileId": "root-id"},
    )
    httpx_mock.add_response(
        method="PUT",
        url=re.compile(
            r"https://provider\.example/api/v3/oneprovider/data/root-id/path/d/note\.txt\?.*"
        ),
        json={"fileId": "auto-fid"},
    )

    async with Client(files_mcp) as client:
        # NOTE: no create_parents kwarg passed.
        result = await client.call_tool(
            "create_file", {"path": "/space/d/note.txt", "content": "x"}
        )

    # the id beside what was written (M-86, design/24)
    assert result.data == {
        "file": "/space/d/note.txt",
        "fileId": "auto-fid",
        "size_bytes": 1,
        "ends_with_newline": False,
    }
    put = next(
        r
        for r in httpx_mock.get_requests()
        if r.method == "PUT" and r.url.host == "provider.example" and "/path/" in r.url.path
    )
    assert put.url.params["create_parents"] == "true"


@pytest.mark.asyncio
async def test_create_file_rejects_empty_content_no_extension(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
) -> None:
    """The V3/GLM A4 trap: create_file('archive', '') would silently make
    a regular file at 'archive', then archive/<x> ops fail with enotdir.

    The wrapper refuses this shape before any request. Since batch 5 (design/25) the refusal
    names no tool, as the description does since batch 4: A4 and A5 offer create_file without
    create_directory (M-81's class). Its meaning stays: nothing was created, why, and what a
    regular file there would do.
    """
    _set_env(monkeypatch)

    async with Client(files_mcp) as client:
        tools = {t.name for t in await client.list_tools()}
        result = await client.call_tool(
            "create_file",
            {"path": "/space/archive", "content": ""},
            raise_on_error=False,
        )

    # FastMCP surfaces tool-side ValueErrors as is_error=True with the
    # message in the content text.
    assert result.is_error is True
    text_blocks = [c.text for c in result.content if hasattr(c, "text")]
    joined = "\n".join(text_blocks)
    assert files_module.DIRECTORY_INTENT.format(shown="'/space/archive'") in joined
    for tool in tools:  # FastMCP's frame names the tool called ("Error calling tool ..."), not ours
        assert tool not in files_module.DIRECTORY_INTENT, tool
        # since design/60 it names the tool that makes directories, where that is offered, as here
        assert tool in ("create_file", "create_directory") or tool not in joined, tool
    assert joined.endswith(files_module.DIRECTORY_INSTEAD)
    assert "Nothing was created" in joined
    assert "regular file, not a directory" in joined
    assert "enotdir" in joined
    assert not [r for r in httpx_mock.get_requests() if r.method == "PUT"]


@pytest.mark.asyncio
async def test_create_file_allows_explicit_extension_with_empty_content(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
) -> None:
    """Empty file with an extension is a legitimate use — must NOT raise."""
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url=_lookup_url("/space"),
        json={"fileId": "root-id"},
    )
    httpx_mock.add_response(
        method="PUT",
        url=re.compile(
            r"https://provider\.example/api/v3/oneprovider/data/root-id/path/empty\.txt\?.*"
        ),
        json={"fileId": "empty-fid"},
    )

    async with Client(files_mcp) as client:
        result = await client.call_tool("create_file", {"path": "/space/empty.txt", "content": ""})

    assert result.is_error is False
    assert result.data == {
        "file": "/space/empty.txt",
        "fileId": "empty-fid",
        "size_bytes": 0,
        "ends_with_newline": False,
    }


@pytest.mark.asyncio
async def test_create_directory_tool_creates_directory(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
) -> None:
    """The new create_directory MCP tool — invokes PUT
    /data/{space}/path/{rel}?type=DIR&create_parents=true."""
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url=_lookup_url("/space"),
        json={"fileId": "root-id"},
    )
    httpx_mock.add_response(
        method="PUT",
        url=re.compile(
            r"https://provider\.example/api/v3/oneprovider/data/root-id/path/archive\?.*"
        ),
        json={"fileId": "dir-fid"},
    )

    async with Client(files_mcp) as client:
        result = await client.call_tool("create_directory", {"path": "/space/archive"})

    assert result.is_error is False
    assert result.data == {"fileId": "dir-fid", "path": "/space/archive"}
    put = next(
        r
        for r in httpx_mock.get_requests()
        if r.method == "PUT" and r.url.host == "provider.example" and "/path/" in r.url.path
    )
    assert put.url.params["type"] == "DIR"
    assert put.url.params["create_parents"] == "true"


@pytest.mark.asyncio
async def test_create_directory_then_create_file_under_it(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
) -> None:
    """End-to-end shape: after create_directory('archive'), a subsequent
    create_file('archive/x.txt') should work."""
    _set_env(monkeypatch)
    # Two phases: mkdir, then file-create-under-it.
    httpx_mock.add_response(
        method="POST",
        url=_lookup_url("/space"),
        json={"fileId": "root-id"},
        is_reusable=True,
    )
    # mkdir PUT
    httpx_mock.add_response(
        method="PUT",
        url=re.compile(
            r"https://provider\.example/api/v3/oneprovider/data/root-id/path/archive\?.*"
        ),
        json={"fileId": "dir-fid"},
    )
    # subsequent file PUT under the new directory
    httpx_mock.add_response(
        method="PUT",
        url=re.compile(
            r"https://provider\.example/api/v3/oneprovider/data/root-id/path/archive/x\.txt\?.*"
        ),
        json={"fileId": "file-fid"},
    )

    async with Client(files_mcp) as client:
        await client.call_tool("create_directory", {"path": "/space/archive"})
        file_result = await client.call_tool(
            "create_file", {"path": "/space/archive/x.txt", "content": "data"}
        )

    assert file_result.is_error is False
    assert file_result.data["fileId"] == "file-fid"


# ---------------------------------------------------------------------------
# M-12: list_files_recursively prefix-param documentation contract
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_files_recursively_prefix_param_doc_relative_only(
    files_mcp: FastMCP,
) -> None:
    """The prefix param docstring must explicitly state RELATIVE —
    M-12 surfaced V3 silently getting `{files: []}` from passing an
    absolute prefix like '/space/d2/datasets/alpha'. Since batch 5 (design/25) a prefix that
    starts with the directory's own path is read without it, and said (`read_as`), so the
    field no longer says that absolute prefixes silently match nothing; nor does it cite an
    internal document (test_list_prefix.py)."""
    async with Client(files_mcp) as client:
        tools = await client.list_tools()

    list_tool = next(t for t in tools if t.name == "list_files_recursively")
    schema = list_tool.inputSchema
    properties = schema.get("properties", {})
    prefix_field = properties.get("prefix", {})
    description = prefix_field.get("description", "")

    # The contract: must mention "relative" and the example of a relative prefix
    assert "relative" in description.lower()
    assert "pass 'alpha' to match 'alpha.txt'" in description
    assert "NOT supported" not in description


@pytest.mark.asyncio
async def test_list_files_recursively_with_relative_prefix_filters(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
) -> None:
    """Functional check: passing a relative prefix forwards correctly to
    the underlying API request body."""
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url=_lookup_url("/space/d2/datasets"),
        json={"fileId": "parent-fid"},
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/parent-fid/files",
        json={"files": [{"path": "alpha.txt", "name": "alpha.txt", "type": "REG", "size": 1}]},
    )

    async with Client(files_mcp) as client:
        result = await client.call_tool(
            "list_files_recursively",
            {"parent_id_or_path": "/space/d2/datasets", "prefix": "alpha"},
        )

    files = result.data["files"]
    assert len(files) == 1
    # M-6 absolute-path normalization (independent fix, but we ride it):
    assert files[0]["path"] == "/space/d2/datasets/alpha.txt"


# ---------------------------------------------------------------------------
# M-48: list_files_recursively says in its answer that it lists files only
# ---------------------------------------------------------------------------

LISTED = {"files": [{"path": "acq_0001.dat", "name": "acq_0001.dat", "type": "REG"}]}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "is_last"),
    [
        (LISTED | {"isLast": True}, True),
        ({"files": [], "isLast": True}, True),
        # M-70: Gemma answered from a first page that said more followed
        (LISTED | {"isLast": False, "nextPageToken": "t1"}, False),
    ],
    ids=["a page of files", "an empty page", "a page that is not the last"],
)
async def test_the_recursive_listing_says_it_lists_files_only(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
    body: dict,
    is_last: bool,
) -> None:
    """DeepSeek took a files-only listing for the directory's entries ("no subdirectories",
    LCp #1). Every answer, an empty one included, now says that directories are walked, not
    listed; the existing fields are left as they are."""
    _set_env(monkeypatch)
    httpx_mock.add_response(method="POST", url=_lookup_url("/space/d"), json={"fileId": "dir-fid"})
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/dir-fid/files",
        json=body,
    )

    async with Client(files_mcp) as client:
        result = await client.call_tool("list_files_recursively", {"parent_id_or_path": "/space/d"})

    assert result.data["note"] == files_module.FILES_ONLY_NOTE
    assert result.data["isLast"] is is_last
    assert [f["name"] for f in result.data["files"]] == [f["name"] for f in body["files"]]


@pytest.mark.asyncio
async def test_the_recursive_listing_by_id_says_it_too(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock, files_mcp: FastMCP
) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="GET",
        url=f"https://provider.example/api/v3/oneprovider/data/{COPIED_ID}/files",
        json=LISTED,
    )

    async with Client(files_mcp) as client:
        result = await client.call_tool("list_files_recursively", {"parent_id_or_path": COPIED_ID})

    assert result.data["note"] == files_module.FILES_ONLY_NOTE
    assert result.data["files"][0]["path"] == "acq_0001.dat"  # an id: paths left relative


@pytest.mark.asyncio
async def test_the_files_only_note_agrees_with_the_description_and_names_no_tool(
    files_mcp: FastMCP,
) -> None:
    async with Client(files_mcp) as client:
        tools = await client.list_tools()
    description = next(t for t in tools if t.name == "list_files_recursively").description or ""
    note = files_module.FILES_ONLY_NOTE

    assert "non-directory files" in description  # what the note repeats where it is read
    assert "Files only" in note and "no directory appears" in note
    assert not any(t.name in note for t in tools)


def test_the_files_only_note_says_the_listing_cannot_show_that_there_are_no_subdirectories() -> (
    None
):
    """M-70: Gemma answered "no subdirectories" from one page of files with the note in it. The
    note now says, in one sentence, that the listing cannot answer that: a directory, empty or
    not, is never an entry (a file under one shows it only in its path). A result note only: the
    tool's description, schema and annotations are unchanged (`make tools-manifest`)."""
    assert files_module.FILES_ONLY_NOTE.startswith(
        "Files only: subdirectories are walked for the files in them, but are not listed "
        "themselves, so no directory appears in this listing. This listing cannot show that a "
        "directory has no subdirectories, because a directory, empty or not, never appears in it."
    )


# --- M-70 after `smoke-last-1`: where the subdirectories are, and a page that is not the whole
# listing. Gemma (LCp #0) read one page of ten files, which carried a nextPageToken and the note,
# and answered "no subdirectories". The note now says where a directory's subdirectories are
# (among its own entries), naming no tool, and a page with a page token says that more files may
# follow, as list_children's page says it (`more`). Result notes only: the tool's surface is
# unchanged.

# 25.0's recursive listing: a page with more after it carries a token and no isLast; the last
# page carries a null token (measured live, `readiness._list_dataset`).
FIRST_OF_MANY = {
    "files": [
        {"path": f"acq_{i:04d}.dat", "name": f"acq_{i:04d}.dat", "type": "REG"} for i in range(10)
    ],
    "nextPageToken": "dGsx",
}
LAST_OF_MANY = {"files": FIRST_OF_MANY["files"][:3], "nextPageToken": None}


def test_the_note_says_where_the_subdirectories_are_and_names_no_tool() -> None:
    note = files_module.FILES_ONLY_NOTE
    assert note.endswith(
        "A directory's subdirectories are among its own entries, which a listing of that "
        "directory's entries shows."
    )
    for tool in ("list_children", "list_files_recursively", "get_file_attributes"):
        assert tool not in note and tool not in files_module.MORE_FILES_NOTE


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "more"),
    [
        (FIRST_OF_MANY, True),  # Gemma's page: a token and no isLast
        (FIRST_OF_MANY | {"isLast": False}, True),
        (LAST_OF_MANY, False),  # 25.0's last page: a null token
        (FIRST_OF_MANY | {"isLast": True}, False),  # marked the last: nothing said, token or not
        (FIRST_OF_MANY | {"nextPageToken": ""}, False),
        ({"files": []}, False),
    ],
    ids=[
        "a token",
        "a token, isLast false",
        "a null token",
        "isLast true",
        "an empty token",
        "neither",
    ],
)
async def test_a_page_with_a_page_token_says_more_files_may_follow(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    files_mcp: FastMCP,
    body: dict,
    more: bool,
) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_response(method="POST", url=_lookup_url("/space/d"), json={"fileId": "dir-fid"})
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/dir-fid/files",
        json=body,
    )

    async with Client(files_mcp) as client:
        result = await client.call_tool("list_files_recursively", {"parent_id_or_path": "/space/d"})

    assert result.data["note"] == files_module.FILES_ONLY_NOTE
    if more:
        # the review of design/22: the ending names both ways a listing ends, so a last page
        # that carries isLast true and a token is not read as one more to ask for
        assert result.data["more"] == (
            "More files may follow: this page ends with a nextPageToken. Call again with token "
            "set to nextPageToken for the next page; the listing ends at a page with isLast true "
            "or with nextPageToken absent or null."
        )
    else:
        assert "more" not in result.data
    # the provider's own fields are left as they are, but for a last page's token (M-53)
    last = body.get("isLast") is True and body.get("nextPageToken")
    assert result.data.get("nextPageToken") == (None if last else body.get("nextPageToken"))
    assert ("nextPageToken" in result.data) is ("nextPageToken" in body and not last)
    assert [f["name"] for f in result.data["files"]] == [f["name"] for f in body["files"]]


@pytest.mark.asyncio
async def test_the_more_note_names_the_tools_own_token_argument(files_mcp: FastMCP) -> None:
    """The note says "token set to nextPageToken": `token` is the tool's argument for it."""
    async with Client(files_mcp) as client:
        tools = await client.list_tools()
    schema = next(t for t in tools if t.name == "list_files_recursively").inputSchema
    assert "token" in schema["properties"]


# ---------------------------------------------------------------------------
# A relative path with a client that offers no MCP roots gets a clear error
# (was: "List roots not supported", which says nothing about the path).
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["get_file_attributes", "get_file_distribution"])
async def test_relative_path_without_client_roots_says_how_to_fix(
    monkeypatch: pytest.MonkeyPatch, files_mcp: FastMCP, tool: str
) -> None:
    _set_env(monkeypatch)
    async with Client(files_mcp) as client:
        result = await client.call_tool(
            tool, {"file_id_or_path": "space/a.nc"}, raise_on_error=False
        )
    assert result.is_error
    text = result.content[0].text
    assert "Paths must start with '/'" in text
    assert "/<space_name>/<path_to_file>" in text
    assert "'space/a.nc'" in text
    assert "List roots not supported" not in text


@pytest.mark.asyncio
async def test_relative_path_with_client_root_still_resolves(
    monkeypatch: pytest.MonkeyPatch, files_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST", url=_lookup_url("/space/a.nc"), json={"fileId": "0000abcd"}
    )
    httpx_mock.add_response(
        method="GET",
        url=re.compile(r"https://provider\.example/api/v3/oneprovider/data/0000abcd(\?.*)?$"),
        json={"name": "a.nc", "path": "/space/a.nc", "type": "REG", "size": 3},
    )
    async with Client(files_mcp, roots=["file:///space"]) as client:
        result = await client.call_tool(
            "get_file_attributes", {"file_id_or_path": "a.nc"}, raise_on_error=False
        )
    assert not result.is_error, result.content[0].text


# ---------------------------------------------------------------------------
# With an MCP root mounted, get_file_attributes and list_children tell a name from a copied id
# by the id's own start (its header, or the hex of `guid#`), not by length: a long plain name is
# resolved under the root, and a copied id, damaged or wrapped in punctuation, is checked as an
# id instead of being looked up as a path (design/13-14).
# ---------------------------------------------------------------------------

ROOT = "file:///Alpha"
COPIED_ID = file_id("0cb444f249735948f20eaf93a2dfe54bch3e33", "s0")
DATA = r"https://provider\.example/api/v3/oneprovider/data/"
ID_TOOLS = [
    ("get_file_attributes", "file_id_or_path", "", {"name": "d", "type": "DIR"}),
    ("list_children", "parent_id_or_path", "/children", {"children": [], "isLast": True}),
]


def _lookups(httpx_mock: HTTPXMock) -> list:
    return [r for r in httpx_mock.get_requests() if "/lookup-file-id/" in r.url.path]


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "arg", "suffix", "body"), ID_TOOLS)
async def test_a_long_plain_name_is_resolved_under_the_root(
    monkeypatch: pytest.MonkeyPatch,
    files_mcp: FastMCP,
    httpx_mock: HTTPXMock,
    tool: str,
    arg: str,
    suffix: str,
    body: dict,
) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url=_lookup_url("/Alpha/quarterlyreportsarchive"),
        json={"fileId": COPIED_ID},
    )
    httpx_mock.add_response(
        method="GET", url=re.compile(rf"{DATA}{COPIED_ID}{suffix}(\?.*)?$"), json=body
    )
    async with Client(files_mcp, roots=[ROOT]) as client:
        result = await client.call_tool(
            tool, {arg: "quarterlyreportsarchive"}, raise_on_error=False
        )
    assert not result.is_error, result.content[0].text
    assert len(_lookups(httpx_mock)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "arg", "suffix", "body"), ID_TOOLS)
@pytest.mark.parametrize("value", [COPIED_ID, COPIED_ID.lower()])
async def test_a_copied_id_is_used_as_an_id_with_a_root_mounted(
    monkeypatch: pytest.MonkeyPatch,
    files_mcp: FastMCP,
    httpx_mock: HTTPXMock,
    tool: str,
    arg: str,
    suffix: str,
    body: dict,
    value: str,
) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="GET", url=re.compile(rf"{DATA}{value}{suffix}(\?.*)?$"), json=body
    )
    async with Client(files_mcp, roots=[ROOT]) as client:
        result = await client.call_tool(tool, {arg: value}, raise_on_error=False)
    assert not result.is_error, result.content[0].text
    assert _lookups(httpx_mock) == []


DAMAGED_COPIES = {
    "a full stop after it": COPIED_ID + ".",
    "in backticks": f"`{COPIED_ID}`",
    "in quotes": f'"{COPIED_ID}"',
    # a space inside (a recorded copy) is refused too, with its own words: the test below
    # a hyphen inside: no id's shape since the external review of 2026-12-15 (the test below)
    "a leading zero dropped (a recorded copy)": COPIED_ID[1:],
    "the payload without its header": COPIED_ID[16:],
    "a header spliced onto it": "000000000052FFFF" + COPIED_ID[16:],
}


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "arg", "suffix", "body"), ID_TOOLS)
@pytest.mark.parametrize("name", list(DAMAGED_COPIES))
async def test_a_damaged_copy_is_checked_as_an_id_not_looked_up_under_the_root(
    monkeypatch: pytest.MonkeyPatch,
    files_mcp: FastMCP,
    httpx_mock: HTTPXMock,
    tool: str,
    arg: str,
    suffix: str,
    body: dict,
    name: str,
) -> None:
    _set_env(monkeypatch)
    async with Client(files_mcp, roots=[ROOT]) as client:
        result = await client.call_tool(tool, {arg: DAMAGED_COPIES[name]}, raise_on_error=False)
    assert result.is_error
    text = result.content[0].text
    if name == "a header spliced onto it":
        # a 25.0 id's header (an 82-byte payload) on this id's shorter payload: the header came
        # through whole and gives a length the value does not have (M-69)
        assert "is 108 characters, while its header gives 180:" in text, text
    else:
        assert (
            "not a valid Onedata file id. This check never refuses a file id exactly as "
            "Onedata 25.0 writes it" in text
        ), text
    assert httpx_mock.get_requests() == []  # no lookup under the root, nothing sent as an id


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "arg", "suffix", "body"), ID_TOOLS)
async def test_a_copy_with_a_hyphen_inside_is_a_name_under_the_root(
    monkeypatch: pytest.MonkeyPatch,
    files_mcp: FastMCP,
    httpx_mock: HTTPXMock,
    tool: str,
    arg: str,
    suffix: str,
    body: dict,
) -> None:
    """The external review of 2026-12-15 (issue #33): only hex digits make an id's shape, so
    `0000-0000-0000-0001.csv` is a file name. A copied id with a hyphen inside is read the same
    way: looked up under the root, where Onedata says whether such a name exists. Before, it was
    refused as an id that cannot be whole, with no request."""
    _set_env(monkeypatch)
    value = COPIED_ID[:40] + "-" + COPIED_ID[40:]
    httpx_mock.add_response(
        method="POST",
        url=_lookup_url(f"/Alpha/{value}"),
        status_code=400,
        json={"error": {"id": "posix", "details": {"errno": "enoent"}}},
    )
    httpx_mock.add_response(  # M-109's look at the space, which is not there either
        method="POST",
        url=_lookup_url("/Alpha"),
        status_code=400,
        json={"error": {"id": "posix", "details": {"errno": "enoent"}}},
    )
    async with Client(files_mcp, roots=[ROOT]) as client:
        result = await client.call_tool(tool, {arg: value}, raise_on_error=False)
    assert result.is_error
    assert result.content[0].text.endswith(f'Path "/Alpha/{value}" not found')
    assert len(_lookups(httpx_mock)) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "arg", "suffix", "body"), ID_TOOLS)
@pytest.mark.parametrize("roots", [[ROOT], []], ids=["a root mounted", "no root"])
async def test_a_copied_id_with_a_space_in_it_is_told_to_remove_the_spaces(
    monkeypatch: pytest.MonkeyPatch,
    files_mcp: FastMCP,
    httpx_mock: HTTPXMock,
    tool: str,
    arg: str,
    suffix: str,
    body: dict,
    roots: list[str],
) -> None:
    """M-50: Haiku's copy in FAi had a space after the header's zeros. It was refused as "not a
    complete file id" since the guard's review; the refusal now reads "not a valid Onedata file
    id as given" (M-52) and says what is wrong with the copy."""
    _set_env(monkeypatch)
    spaced = COPIED_ID[:11] + " " + COPIED_ID[11:]
    async with Client(files_mcp, roots=roots) as client:
        result = await client.call_tool(tool, {arg: spaced}, raise_on_error=False)
    assert result.is_error
    text = result.content[0].text
    assert "not a valid Onedata file id; remove the spaces: an Onedata file id has" in text
    assert "you may give it instead: /<space_name>/<path>" in text
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "arg", "suffix", "body"), ID_TOOLS)
async def test_a_name_of_hex_words_with_a_space_is_resolved_under_the_root(
    monkeypatch: pytest.MonkeyPatch,
    files_mcp: FastMCP,
    httpx_mock: HTTPXMock,
    tool: str,
    arg: str,
    suffix: str,
    body: dict,
) -> None:
    """A real name with spaces (`beef 2020`) is not a copied id: it is looked up under the root."""
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST", url=_lookup_url("/Alpha/beef 2020"), json={"fileId": COPIED_ID}
    )
    httpx_mock.add_response(
        method="GET", url=re.compile(rf"{DATA}{COPIED_ID}{suffix}(\?.*)?$"), json=body
    )
    async with Client(files_mcp, roots=[ROOT]) as client:
        result = await client.call_tool(tool, {arg: "beef 2020"}, raise_on_error=False)
    assert not result.is_error, result.content[0].text
    assert len(_lookups(httpx_mock)) == 1


# ---------------------------------------------------------------------------
# get_file_attributes answers with the file's name beside what was asked for (M-33): in FAi,
# Qwen3-Coder read each id's mode without `name` and could not say which file differed.
# ---------------------------------------------------------------------------

ATTRS = {
    "name": "log_20200102.dat",
    "posixPermissions": "600",
    "size": 3,
    "mtime": 1,
    "type": "REG",
}


def _echo_attributes(request: httpx.Request) -> httpx.Response:
    """Onedata's answer: the attributes the request asked for, and only those."""
    asked = json.loads(request.content)["attributes"]
    return httpx.Response(200, json={a: ATTRS[a] for a in asked if a in ATTRS})


def _attribute_bodies(httpx_mock: HTTPXMock) -> list[list[str]]:
    return [
        json.loads(r.content)["attributes"]
        for r in httpx_mock.get_requests()
        if r.method == "GET" and r.url.path.endswith(f"/data/{COPIED_ID}")
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("asked", "sent"),
    [
        (["posixPermissions"], ["posixPermissions", "name"]),
        (["size", "mtime"], ["size", "mtime", "name"]),
        ('["posixPermissions"]', ["posixPermissions", "name"]),  # a list sent as its JSON text
        (["name", "size"], ["name", "size"]),
        (["posixPermissions", "name"], ["posixPermissions", "name"]),
    ],
)
async def test_the_name_comes_back_beside_the_attributes_asked_for(
    monkeypatch: pytest.MonkeyPatch,
    files_mcp: FastMCP,
    httpx_mock: HTTPXMock,
    asked: list[str] | str,
    sent: list[str],
) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_callback(_echo_attributes, method="GET", url=re.compile(rf"{DATA}{COPIED_ID}$"))
    async with Client(files_mcp) as client:
        result = await client.call_tool(
            "get_file_attributes", {"file_id_or_path": COPIED_ID, "attributes": asked}
        )
    assert _attribute_bodies(httpx_mock) == [sent]
    assert result.data["name"] == "log_20200102.dat"


@pytest.mark.asyncio
@pytest.mark.parametrize("asked", [None, []])
async def test_without_attributes_the_default_set_is_asked_for_unchanged(
    monkeypatch: pytest.MonkeyPatch,
    files_mcp: FastMCP,
    httpx_mock: HTTPXMock,
    asked: list[str] | None,
) -> None:
    """The default set already has `name`; nothing is added to it."""
    _set_env(monkeypatch)
    httpx_mock.add_callback(_echo_attributes, method="GET", url=re.compile(rf"{DATA}{COPIED_ID}$"))
    arguments: dict = {"file_id_or_path": COPIED_ID}
    if asked is not None:
        arguments["attributes"] = asked
    async with Client(files_mcp) as client:
        result = await client.call_tool("get_file_attributes", arguments)
    assert _attribute_bodies(httpx_mock) == [list(DEFAULT_FILE_ATTRIBUTE_KEYS)]
    assert result.data["name"] == "log_20200102.dat"


@pytest.mark.asyncio
async def test_the_api_functions_other_callers_keep_the_attributes_they_ask_for(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock
) -> None:
    """Only the MCP tool adds `name`: readiness polls and the type probe call the API function
    with their own short lists, which stay as they are."""
    _set_env(monkeypatch)
    httpx_mock.add_callback(_echo_attributes, method="GET", url=re.compile(rf"{DATA}{COPIED_ID}$"))

    answer = await api_get_file_attributes(COPIED_ID, attributes=["type"])

    assert _attribute_bodies(httpx_mock) == [["type"]]
    assert answer == {"type": "REG"}


@pytest.mark.asyncio
async def test_a_deprecated_name_is_still_refused_before_any_request_with_name_added(
    monkeypatch: pytest.MonkeyPatch, files_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    _set_env(monkeypatch)
    async with Client(files_mcp) as client:
        result = await client.call_tool(
            "get_file_attributes",
            {"file_id_or_path": COPIED_ID, "attributes": ["mode"]},
            raise_on_error=False,
        )
    assert result.is_error
    assert "mode->posixPermissions" in result.content[0].text
    assert _attribute_bodies(httpx_mock) == []


# ---------------------------------------------------------------------------
# get_file_distribution: `holds_whole_file` per provider (SF3, design/16)
# ---------------------------------------------------------------------------

SIZE = 262144


def _entry(
    blocks: list | None,
    size_field: str | None = "virtualSize",
    size: int | None = SIZE,
    **extra: object,
) -> dict:
    """A provider's entry for a regular file: one storage with the given blocks."""
    entry: dict = {
        "success": True,
        "distributionPerStorageBackend": {
            "s1": {"success": True, "blocks": blocks, "physicalSize": 0}
        },
        **extra,
    }
    if size_field is not None:
        entry[size_field] = size
    return entry


def _distribution(**entries: dict) -> dict:
    return {"type": "REG", "distributionPerProvider": entries}


def _marked(body: dict) -> dict[str, dict]:
    files_module._add_holds_whole_file(body)
    return body["distributionPerProvider"]


def test_blocks_covering_the_size_are_a_whole_copy() -> None:
    marked = _marked(
        _distribution(
            a=_entry([[0, SIZE]]),
            b=_entry([[0, 100000], [100000, SIZE - 100000]]),  # adjacent blocks, as one
            c=_entry([[0, SIZE], [1000, 50]]),  # a block inside another changes nothing
        )
    )
    assert [marked[p]["holds_whole_file"] for p in "abc"] == [True, True, True]
    assert all("holds_whole_file_note" not in marked[p] for p in "abc")


def test_blocks_that_leave_a_gap_are_a_partial_copy() -> None:
    marked = _marked(
        _distribution(
            a=_entry([[0, SIZE]]),
            b=_entry([[0, SIZE // 2]]),
            c=_entry([[0, 131072], [196608, 65536]]),  # the third quarter is missing
        )
    )
    assert [marked[p]["holds_whole_file"] for p in "abc"] == [True, False, False]


def test_an_entry_with_a_size_and_no_blocks_holds_nothing() -> None:
    """The entry that was read as a copy: success, the file's size, physicalSize 0, no blocks."""
    marked = _marked(_distribution(owner=_entry([[0, SIZE]]), local=_entry([])))
    assert marked["local"]["holds_whole_file"] is False
    assert marked["local"]["virtualSize"] == SIZE  # the existing fields stay
    assert marked["local"]["distributionPerStorageBackend"]["s1"]["blocks"] == []
    assert marked["owner"]["holds_whole_file"] is True


@pytest.mark.parametrize(
    "size_field, size",
    [("virtualSize", 0), ("logicalSize", 0), ("virtualSize", None), (None, None)],
)
def test_a_size_that_is_zero_or_unknown_is_said_not_guessed(
    size_field: str | None, size: int | None
) -> None:
    """Even for a provider with a block: the blocks alone do not say how long the file is."""
    marked = _marked(
        _distribution(a=_entry([[0, 10]], size_field, size), b=_entry([], size_field, size))
    )
    for provider in "ab":
        assert marked[provider]["holds_whole_file"] is None
        assert "size is 0 or not reported" in marked[provider]["holds_whole_file_note"]


def test_an_empty_file_with_no_blocks_is_not_called_whole() -> None:
    marked = _marked(_distribution(a=_entry([], size=0), b=_entry([], size=0)))
    for provider in "ab":
        assert marked[provider]["holds_whole_file"] is None
        assert "size is 0 or not reported" in marked[provider]["holds_whole_file_note"]


def test_the_largest_size_any_provider_reports_is_the_files_size() -> None:
    """A stale, smaller size at one provider must not let its partial replica look whole."""
    marked = _marked(
        _distribution(stale=_entry([[0, 1000]], size=1000), current=_entry([[0, SIZE]], size=SIZE))
    )
    assert marked["stale"]["holds_whole_file"] is False
    assert marked["current"]["holds_whole_file"] is True


def test_the_older_size_name_is_read_too() -> None:
    marked = _marked(_distribution(a=_entry([[0, SIZE]], "logicalSize")))
    assert marked["a"]["holds_whole_file"] is True


def test_an_unreadable_storage_is_unknown_unless_what_was_read_covers_the_file() -> None:
    broken = {"success": False, "error": {"id": "posix"}}

    def with_broken(blocks: list) -> dict:
        entry = _entry(blocks)
        entry["distributionPerStorageBackend"]["s2"] = broken
        return entry

    marked = _marked(_distribution(partial=with_broken([[0, 10]]), whole=with_broken([[0, SIZE]])))
    assert marked["partial"]["holds_whole_file"] is None
    assert "could not be read in full" in marked["partial"]["holds_whole_file_note"]
    assert marked["whole"]["holds_whole_file"] is True  # what was read already covers it


def test_malformed_blocks_are_unknown_not_false() -> None:
    marked = _marked(_distribution(a=_entry([[0, SIZE]]), b=_entry([[0]]), c=_entry([["x", 4]])))
    assert marked["a"]["holds_whole_file"] is True
    assert marked["b"]["holds_whole_file"] is None and marked["c"]["holds_whole_file"] is None


def test_a_failed_entry_and_a_directory_are_left_as_they_are() -> None:
    failed = {"success": False, "error": {"id": "posix"}}
    marked = _marked(_distribution(a=_entry([[0, SIZE]]), gone=dict(failed)))
    assert marked["gone"] == failed
    directory = {
        "type": "DIR",
        "distributionPerProvider": {
            "a": {
                "success": True,
                "virtualSize": 8,
                "distributionPerStorageBackend": {"s1": {"success": True, "physicalSize": 6}},
            }
        },
    }
    assert "holds_whole_file" not in _marked(directory)["a"]


def test_no_provider_mapping_is_not_an_error() -> None:
    for body in ({}, {"type": "REG"}, {"type": "REG", "distributionPerProvider": None}):
        files_module._add_holds_whole_file(body)  # nothing to mark


@pytest.mark.asyncio
async def test_the_tool_answers_with_the_field_beside_the_existing_ones(
    monkeypatch: pytest.MonkeyPatch, files_mcp: FastMCP
) -> None:
    async def distribution(_: str, **__: object) -> dict:  # copied_id=True from the tool (#33)
        return _distribution(owner=_entry([[0, SIZE]], physicalSize=SIZE), local=_entry([]))

    async def no_spaces() -> list:
        return []

    monkeypatch.setattr(files_module, "get_file_distribution", distribution)
    monkeypatch.setattr("onedata_mcp.api.spaces.list_user_spaces", no_spaces)
    async with Client(files_mcp) as client:
        result = await client.call_tool("get_file_distribution", {"file_id_or_path": "/space/f"})
    per_provider = result.structured_content["distributionPerProvider"]
    assert per_provider["local"]["holds_whole_file"] is False
    assert per_provider["local"]["virtualSize"] == SIZE
    assert per_provider["owner"]["holds_whole_file"] is True
