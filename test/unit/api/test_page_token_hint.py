"""The hint of `list_children` when the provider fails (5xx) on a page token: one sentence that
reads nothing from the token (design/31, which removed M-110's decoder)."""

from __future__ import annotations

import json
from urllib.parse import quote

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.modules import files as files_module
from test.unit.object_ids import object_id

API = "https://provider.example/api/v3/oneprovider"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
DIR = object_id(f"guid#0cb444f249735948f20eaf93a2dfe54bch3e33#{SPACE_ID}".encode())
DIR_PATH = "/omcp-granite/logs-kkmfcdehbmae"
# The first 72 characters of a recorded token, which Granite sent back (M-110)
CUT = "g2gEZAAQcGFnaW5hdGlvbl90b2tlbmgDZAAKbGlzdF9pbmRleG0AAAAMYWNxXzAwMTAuZGF0"
HINT = (
    "The provider failed on this page token: it must be sent back exactly as the previous page's "
    "nextPageToken gave it. To go on without a token, make the same call without it and with "
    "limit=100: one page then holds up to 100."
)
# Onedata 25.0's answer to a token it cannot decode, as recorded (LCp #0)
SERVER_ERROR = {
    "error": {
        "id": "internalServerError",
        "details": {"reference": None},
        "description": "The server has encountered an error while processing this request.",
    }
}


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


@pytest.mark.asyncio
@pytest.mark.parametrize("token", [CUT, "tok-2"])
@pytest.mark.parametrize("status", [500, 503])
async def test_a_5xx_on_a_page_token_gets_the_one_sentence(
    mcp: FastMCP, httpx_mock: HTTPXMock, token: str, status: int
) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{API}/lookup-file-id/{quote(DIR_PATH, safe='')}",
        json={"fileId": DIR},
    )
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", status_code=status, json=SERVER_ERROR
    )

    async with Client(mcp) as client:
        result = await client.call_tool(
            "list_children",
            {"parent_id_or_path": DIR_PATH, "token": token, "limit": 10},
            raise_on_error=False,
        )

    assert result.is_error is True
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    hint, onedata = text.removeprefix("Error calling tool 'list_children': ").split(" [", 1)
    assert hint == HINT
    assert f"(status={status})" in onedata and "provider.example" not in text
    (listing,) = [r for r in httpx_mock.get_requests() if r.url.path.endswith("/children")]
    assert json.loads(listing.content)["token"] == token
