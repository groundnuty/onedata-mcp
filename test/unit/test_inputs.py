"""Inputs that are not as published but mean something clear (`onedata_mcp/inputs.py`, design/43):
a page token given as the text `null` (M-134). The published schemas do not change:
`test/unit/k2val` holds their hashes."""

from __future__ import annotations

import json

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.modules import files, transfers
from test.unit.object_ids import object_id

SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
DIR = object_id(f"guid#0cb444f249735948f20eaf93a2dfe54bch3e33#{SPACE_ID}".encode())


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


# --- the page token given as text (M-134) -------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("token", ["null", "None", "NULL", "", " null "])
@pytest.mark.parametrize("tool", ["list_children", "list_files_recursively"])
async def test_a_token_that_says_none_starts_the_listing(
    httpx_mock: HTTPXMock, tool: str, token: str
) -> None:
    httpx_mock.add_response(method="GET", json={"children": [], "files": [], "isLast": True})
    app = FastMCP(name="t")
    files.register_module(app)
    async with Client(app) as client:
        await client.call_tool(tool, {"parent_id_or_path": DIR, "token": token})
    (listing,) = httpx_mock.get_requests()
    assert "token" not in json.loads(listing.content or b"{}")


@pytest.mark.asyncio
@pytest.mark.parametrize(("token", "sent"), [("None", None), ("82020310534de6a4", True)])
async def test_the_transfer_listings_token_too(
    monkeypatch: pytest.MonkeyPatch, token: str, sent: bool | None
) -> None:
    seen: list[str | None] = []

    async def listing(_space: str, *, page_token: str | None, **_: object) -> dict:
        seen.append(page_token)
        return {"transfers": ["t"]}

    async def resolved(space: str) -> tuple[str, None]:
        return space, None

    monkeypatch.setattr(transfers, "list_space_transfers", listing)
    monkeypatch.setattr(transfers, "resolve_space_argument", resolved)
    app = FastMCP(name="t")
    transfers.register_module(app)
    async with Client(app) as client:
        await client.call_tool("list_space_transfers", {"space_id": "s", "page_token": token})
    assert seen == [token if sent else None]
