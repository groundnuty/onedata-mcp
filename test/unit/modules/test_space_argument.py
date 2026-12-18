"""A path or a directory's name given where a space is asked (M-76), as a model sees it.

Nanbeige passed a directory's name (33 calls) or a path (31: `/omcp-nanbeige/logs-x`,
`/omcp-nanbeige/`, `omcp-nanbeige/logs-x`) as `space_id` to list_space_providers and
list_space_transfers, 67 refused calls in 66 trials; Inkling 10. The refusal listed every space's
name and did not say where the space is in what the model held. Now a path whose first part names
a space is read as that space, and the answer says so; anything else is refused with where a
space is in a path. A bare directory name is never searched for.
"""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api.spaces import SPACE_IS_FIRST_PART
from onedata_mcp.modules import spaces as spaces_module
from onedata_mcp.modules import transfers as transfers_module

BASE = "https://provider.example/api/v3/oneprovider"
MINE = "sp-nanbeige"
LISTING = [
    {"spaceId": MINE, "name": "omcp-nanbeige"},
    {"spaceId": "sp-other", "name": "omcp-other"},
]
PROVIDERS = {
    "name": "omcp-nanbeige",
    "spaceId": MINE,
    "providers": [{"providerId": "p1", "providerName": "vistula-dc"}],
}


@pytest.fixture
def mcp(monkeypatch: pytest.MonkeyPatch) -> FastMCP:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://zone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    app = FastMCP(name="onedata-mcp-test")
    spaces_module.register_module(app)
    transfers_module.register_module(app)
    return app


async def _call(app: FastMCP, tool: str, space_id: str) -> tuple[bool, object]:
    async with Client(app) as client:
        result = await client.call_tool(tool, {"space_id": space_id}, raise_on_error=False)
    if result.is_error:
        return False, result.content[0].text
    return True, result.data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "given",
    ["/omcp-nanbeige/logs-x", "omcp-nanbeige/logs-x", "/omcp-nanbeige/", "/omcp-nanbeige"],
)
async def test_a_path_is_read_as_its_first_part_and_the_answer_says_so(
    mcp: FastMCP, httpx_mock: HTTPXMock, given: str
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces/{MINE}", json=PROVIDERS)

    ok, answer = await _call(mcp, "list_space_providers", given)

    assert ok, answer
    assert answer["providers"] == PROVIDERS["providers"]
    assert answer["read_as"] == (
        f"space_id {given!r} was read as the space 'omcp-nanbeige', its path's first part."
    )


@pytest.mark.asyncio
async def test_the_transfer_listing_reads_a_path_as_its_space_too(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{MINE}/transfers?state=ongoing&limit=100",
        json={"transfers": ["t1"], "nextPageToken": None},
    )

    ok, answer = await _call(mcp, "list_space_transfers", "/omcp-nanbeige/logs-x")

    assert ok, answer
    assert answer["transfers"] == ["t1"]
    assert "'omcp-nanbeige', its path's first part" in answer["read_as"]


@pytest.mark.asyncio
async def test_a_space_given_by_its_name_has_no_reading_to_report(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces/{MINE}", json=PROVIDERS)

    ok, answer = await _call(mcp, "list_space_providers", "omcp-nanbeige")

    assert ok and "read_as" not in answer


@pytest.mark.asyncio
async def test_a_directory_name_is_refused_with_where_a_space_is_in_a_path(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)

    ok, text = await _call(mcp, "list_space_providers", "logs-lcnhkcodpnia")

    assert not ok
    assert "Space 'logs-lcnhkcodpnia' not found." in text
    assert SPACE_IS_FIRST_PART in text
    assert "Available names: ['omcp-nanbeige', 'omcp-other']" in text
    assert len(httpx_mock.get_requests()) == 1  # no space's providers were read


@pytest.mark.asyncio
async def test_a_path_whose_first_part_is_no_space_says_which_part_was_tried(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)

    ok, text = await _call(mcp, "list_space_transfers", "/logs-x/data.nc")

    assert not ok
    assert "nor a space named 'logs-x', its first part" in text
    assert SPACE_IS_FIRST_PART in text
    assert len(httpx_mock.get_requests()) == 1  # no space's transfers were listed


# --- after the external review of batches 2 and 3 ------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "given", ["/omcp-other/../omcp-nanbeige/f.dat", "/omcp-nanbeige/./logs", "omcp-nanbeige/.."]
)
async def test_a_path_with_dot_parts_is_refused_not_read_as_its_first_part(
    mcp: FastMCP, httpx_mock: HTTPXMock, given: str
) -> None:
    """'/omcp-a/../omcp-b/f' leaves omcp-a: read as omcp-a it would act on a space the path
    does not end in. A path with '.' or '..' parts is refused, and nothing is listed."""
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=LISTING)

    ok, text = await _call(mcp, "list_space_providers", given)

    assert not ok
    assert "'.' or '..'" in text
    assert len(httpx_mock.get_requests()) == 1  # no space's providers were read
