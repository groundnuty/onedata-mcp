"""M-115 (batch 9, design/29): `attributes` given as one name, or names joined by commas, read as
their list.

Gemma E4B sent `attributes` as a bare name (`"posixPermissions"`, `"providerId"`,
`"originProviderId"`, `"name"`) or as names joined by a comma (`"name,type"`): 64 refused calls
over its phase-A runs, the store's only ones of the kind (`hpc4-backfill-files-gemma-e4b` FA #2,
FAn #0 and #1 among them, which ended the turn after the refusals). The validator now reads such
a string as the list of its names, silently, as C-57's JSON text and M-61's one-item extent are;
each name then goes to Onedata as any list's names do (design/31). Any other string keeps the
refusal, and the published schemas do not change.
"""

from __future__ import annotations

import json

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.modules import files as files_module
from test.unit.object_ids import object_id

API = "https://provider.example/api/v3/oneprovider"
WHOLE = object_id(b"guid#0cb444f249735948f20eaf93a2dfe54bch3e33#s0")
REFUSAL = "attributes must be a list of attribute names"


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def mcp() -> FastMCP:
    server = FastMCP(name="onedata-mcp-test")
    files_module.register_module(server)
    return server


async def call(mcp: FastMCP, tool: str, arguments: dict) -> tuple[bool, str]:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    return result.is_error, "\n".join(c.text for c in result.content if hasattr(c, "text"))


def sent_attributes(httpx_mock: HTTPXMock) -> list[list[str]]:
    return [
        json.loads(r.content)["attributes"]
        for r in httpx_mock.get_requests()
        if r.url.host == "provider.example" and "/data/" in r.url.path
    ]


# --- the validator ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "read"),
    [
        # the recorded forms
        ("posixPermissions", ["posixPermissions"]),
        ("originProviderId", ["originProviderId"]),
        ("name", ["name"]),
        ("name,type", ["name", "type"]),
        # spaces around a comma, and around the whole
        ("name, type", ["name", "type"]),
        (" size ", ["size"]),
        ("xattr.my-key", ["xattr.my-key"]),
        ("xattr.dc:title, size", ["xattr.dc:title", "size"]),
        # C-57's JSON text, as before
        ('["size", "mtime"]', ["size", "mtime"]),
    ],
)
def test_a_name_or_names_joined_by_commas_read_as_their_list(value: str, read: list) -> None:
    assert files_module._attribute_list(value) == read


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "name,,type",
        ",name",
        "name,",
        "size mtime",  # a space inside a part: not a name
        "size;mtime",  # a part with a character no name has
        "name,my-size",
        "[size, mtime]",  # brackets: neither JSON nor names
        '"size"',  # JSON, not a list
        "null",
        "123",
        "{size}",
    ],
)
def test_any_other_string_keeps_the_refusal(value: str) -> None:
    with pytest.raises(ValueError, match=REFUSAL):
        files_module._attribute_list(value)


def test_a_list_is_passed_on_unchanged() -> None:
    assert files_module._attribute_list(["size"]) == ["size"]
    assert files_module._attribute_list(None) is None


# --- through the MCP client -----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_file_attributes_reads_gemma_e4bs_bare_name(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{WHOLE}", json={"posixPermissions": "644"}
    )

    is_error, text = await call(
        mcp, "get_file_attributes", {"file_id_or_path": WHOLE, "attributes": "posixPermissions"}
    )

    assert is_error is False, text
    # the tool asks for `name` beside the attributes asked for (M-33)
    assert sent_attributes(httpx_mock) == [["posixPermissions", "name"]]


@pytest.mark.asyncio
async def test_list_children_reads_names_joined_by_a_comma(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="GET",
        url=f"{API}/data/{WHOLE}/children",
        json={"children": [], "isLast": True, "nextPageToken": None},
    )

    is_error, text = await call(
        mcp, "list_children", {"parent_id_or_path": WHOLE, "attributes": "name,type"}
    )

    assert is_error is False, text
    assert sent_attributes(httpx_mock) == [["name", "type"]]


@pytest.mark.asyncio
async def test_list_files_recursively_reads_them_too(mcp: FastMCP, httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{WHOLE}/files", json={"files": [], "nextPageToken": None}
    )

    is_error, text = await call(
        mcp, "list_files_recursively", {"parent_id_or_path": WHOLE, "attributes": "path,size"}
    )

    assert is_error is False, text
    assert sent_attributes(httpx_mock) == [["path", "size"]]


@pytest.mark.asyncio
async def test_a_name_onedata_does_not_take_is_answered_with_its_list(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """Gemma E4B's `"providerId"`: read as a list of one, sent, and Onedata's refusal passed on
    with the names it allows."""
    httpx_mock.add_response(
        method="GET",
        url=f"{API}/data/{WHOLE}",
        status_code=400,
        json={
            "error": {
                "id": "badValueNotAllowed",
                "details": {"key": "attributes", "allowed": ["name", "originProviderId"]},
            }
        },
    )

    is_error, text = await call(
        mcp, "get_file_attributes", {"file_id_or_path": WHOLE, "attributes": "providerId"}
    )

    assert is_error is True and REFUSAL not in text
    assert "The names it allows are: name, originProviderId." in text
    assert sent_attributes(httpx_mock) == [["providerId", "name"]]


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["get_file_attributes", "list_children", "list_files_recursively"])
async def test_another_string_is_still_refused_by_each_tool(
    mcp: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    first = "file_id_or_path" if tool == "get_file_attributes" else "parent_id_or_path"

    is_error, text = await call(mcp, tool, {first: WHOLE, "attributes": "[size, mtime]"})

    assert is_error is True and REFUSAL in text
    assert sent_attributes(httpx_mock) == []


@pytest.mark.asyncio
async def test_the_published_schemas_are_unchanged(mcp: FastMCP) -> None:
    """The validator adds nothing to a schema: get_file_attributes' and list_children's keep their
    64-name maximum, and list_files_recursively's has none, as before."""
    async with Client(mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
    for name in ("get_file_attributes", "list_children"):
        schema = tools[name].inputSchema["properties"]["attributes"]
        assert schema["anyOf"][0] == {"items": {"type": "string"}, "maxItems": 64, "type": "array"}
    schema = tools["list_files_recursively"].inputSchema["properties"]["attributes"]
    assert schema["anyOf"][0] == {"items": {"type": "string"}, "type": "array"}


# --- the bounds and the other names (the external review) ---------------------------------------


def test_a_long_comma_joined_text_is_refused_before_it_is_read() -> None:
    value = "size," * 2000 + "size"  # longer than MAX_ATTRIBUTES_TEXT
    assert len(value) > files_module.MAX_ATTRIBUTES_TEXT
    with pytest.raises(ValueError, match=REFUSAL):
        files_module._attribute_list(value)


@pytest.mark.parametrize("value", ["true", "false"])
def test_json_booleans_keep_the_refusal(value: str) -> None:
    with pytest.raises(ValueError, match=REFUSAL):
        files_module._attribute_list(value)


@pytest.mark.asyncio
async def test_more_than_64_comma_joined_names_are_refused_by_the_maximum(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    names = ",".join(f"xattr.k{i}" for i in range(65))

    is_error, text = await call(
        mcp, "get_file_attributes", {"file_id_or_path": WHOLE, "attributes": names}
    )

    assert is_error is True and "at most 64" in text
    assert sent_attributes(httpx_mock) == []


@pytest.mark.asyncio
async def test_a_deprecated_bare_name_is_refused_with_its_new_name(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    is_error, text = await call(
        mcp, "get_file_attributes", {"file_id_or_path": WHOLE, "attributes": "mode"}
    )

    assert is_error is True and "Deprecated attribute names are not supported" in text
    assert sent_attributes(httpx_mock) == []


@pytest.mark.asyncio
async def test_list_files_recursively_reads_a_json_list(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{WHOLE}/files", json={"files": [], "nextPageToken": None}
    )

    is_error, text = await call(
        mcp,
        "list_files_recursively",
        {"parent_id_or_path": WHOLE, "attributes": '["path", "size"]'},
    )

    assert is_error is False, text
    assert sent_attributes(httpx_mock) == [["path", "size"]]
