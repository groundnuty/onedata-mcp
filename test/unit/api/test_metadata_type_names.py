"""M-117 (batch 9, design/29): get_file_metadata takes `custom`, the alias set_file_metadata
takes (M-4), and the type names without regard to case.

Gemma E4B asked the getter for `["custom"]` in PPAM's A4 (8 trials of its phase A, 5 of round 2)
and `["JSON"]` in D5, each refused with "Unsupported metadata type(s): …. Supported types: json,
rdf, xattrs", though the setter takes `custom`; store-wide two more such refusals, Bielik's
`custom` and Gemma 4 31B's `JSON`. The getter now reads `custom` as `json` and each type in any
case, reads a type asked twice once, and keys the result by the type's own name; any other name
is refused as before. The setter is unchanged: no record sends it a type in upper case.

M-142 (batch 16, design/44): `all` is every type, the default's three, and the input's text names
them. Gemma E4B asked the getter for `["all"]`, was refused, and asked the user which type.
"""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import files
from onedata_mcp.modules import files as files_module
from test.unit.object_ids import object_id

API = "https://provider.example/api/v3/oneprovider"
WHOLE = object_id(b"guid#0cb444f249735948f20eaf93a2dfe54bch3e33#s0")
META = f"{API}/data/{WHOLE}/metadata"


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


async def call(mcp: FastMCP, tool: str, arguments: dict) -> tuple[bool, str, object]:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return result.is_error, text, result.structured_content


def metadata_gets(httpx_mock: HTTPXMock) -> list[str]:
    return [
        r.url.path.rsplit("/", 1)[-1]
        for r in httpx_mock.get_requests()
        if r.method == "GET" and "/metadata/" in r.url.path
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("asked", "read"),
    [
        (["custom"], ["json"]),  # Gemma E4B's A4
        (["JSON"], ["json"]),  # Gemma E4B's D5, Gemma 4 31B's
        (["Custom"], ["json"]),
        (["custom", "json"], ["json"]),  # one type, read once
        (["XATTRS", "json"], ["xattrs", "json"]),  # in the order asked
        (["all"], ["json", "rdf", "xattrs"]),  # Gemma E4B's D5 (M-142)
        (["All"], ["json", "rdf", "xattrs"]),
        (["xattrs", "all"], ["xattrs", "json", "rdf"]),
    ],
)
async def test_the_getter_reads_the_setters_alias_and_any_case(
    mcp: FastMCP, httpx_mock: HTTPXMock, asked: list[str], read: list[str]
) -> None:
    for name in read:
        httpx_mock.add_response(method="GET", url=f"{META}/{name}", json={"k": name})

    is_error, text, content = await call(
        mcp, "get_file_metadata", {"file_id_or_path": WHOLE, "metadata_types": asked}
    )

    assert is_error is False, text
    assert metadata_gets(httpx_mock) == read
    # keyed by the type's own name, after the file (M-243)
    assert content == {"file": WHOLE, **{name: {"k": name} for name in read}}


@pytest.mark.asyncio
async def test_rdf_in_upper_case_is_read_as_rdf_with_its_accept_header(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{META}/rdf", text="<rdf/>")

    is_error, text, _ = await call(
        mcp, "get_file_metadata", {"file_id_or_path": WHOLE, "metadata_types": ["RDF"]}
    )

    assert is_error is False, text
    (sent,) = [r for r in httpx_mock.get_requests() if "/metadata/" in r.url.path]
    assert sent.headers["Accept"] == "application/rdf+xml"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("asked", "named"),
    [
        (["everything"], "everything"),
        (["all", "yaml"], "yaml"),
        (["json", "yaml"], "yaml"),
        (["custom ", "rdf"], "custom "),
    ],
)
async def test_any_other_name_is_refused_as_before_and_named_as_given(
    mcp: FastMCP, httpx_mock: HTTPXMock, asked: list[str], named: str
) -> None:
    is_error, text, _ = await call(
        mcp, "get_file_metadata", {"file_id_or_path": WHOLE, "metadata_types": asked}
    )

    assert is_error is True
    assert f"Unsupported metadata type(s): {named}. Supported types: json, rdf, xattrs" in text
    assert metadata_gets(httpx_mock) == []


@pytest.mark.parametrize("name", ["json", "rdf", "xattrs", "custom"])
def test_every_name_the_setter_takes_the_getter_takes(name: str) -> None:
    assert files._metadata_type(name) in {"json", "rdf", "xattrs"}


@pytest.mark.asyncio
async def test_the_setter_is_unchanged_an_upper_case_type_is_refused_there(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """Checked, not changed (design/29): no record sends the setter a type in upper case."""
    is_error, text, _ = await call(
        mcp,
        "set_file_metadata",
        {"file_id_or_path": WHOLE, "metadata_type": "JSON", "metadata": "{}"},
    )

    assert is_error is True and "metadata_type must be one of" in text
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_the_getters_schema_names_the_types_and_no_alias(mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
    getter = tools["get_file_metadata"]
    assert getter.inputSchema["properties"]["metadata_types"] == {
        "default": ["json", "rdf", "xattrs"],
        "description": (
            "List of metadata types to get, any of 'json', 'rdf' and 'xattrs'; all three if you "
            "leave it out"
        ),
        "items": {"type": "string"},
        "type": "array",
    }
    assert "custom" not in (getter.description or "")
