"""The one path resolver (issue #33), seen through every path-taking tool.

The request sequences of valid calls (a whole path, a whole file id, a relative path under an
MCP root) are pinned here before the resolver changed, so the change can be shown to leave every
happy path's requests as they were.
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.modules import files as files_module
from onedata_mcp.modules import metadata as metadata_module
from onedata_mcp.modules import qos as qos_module
from test.unit.object_ids import file_id

FID = file_id("0cb444f249735948f20eaf93a2dfe54bch3e33", "s0")
API = "/api/v3/oneprovider"
ROOT = "file:///Alpha"
ATTRS = {"name": "a.dat", "type": "REG", "size": 3, "path": "/Alpha/a.dat"}


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def server() -> FastMCP:
    mcp = FastMCP(name="onedata-mcp-test")
    files_module.register_module(mcp)
    qos_module.register_module(mcp)
    metadata_module.register_module(mcp)
    return mcp


def _ok(request: httpx.Request) -> httpx.Response:
    """A federation where every path resolves to FID and every request succeeds."""
    if request.url.host == "onezone.example":
        return httpx.Response(200, json={"name": "Alpha", "spaceId": "s0"})
    path = request.url.path
    rel = path.removeprefix(API)
    method = request.method
    if method == "POST" and rel.startswith("/lookup-file-id/"):
        return httpx.Response(200, json={"fileId": FID})
    if method == "GET" and rel == "/spaces":
        return httpx.Response(200, json=[{"name": "Alpha", "spaceId": "s0"}])
    if rel.startswith("/spaces/"):
        return httpx.Response(200, json={"name": "Alpha", "providers": {}})
    if path.startswith("/cdmi/"):
        return httpx.Response(201, json={})
    if method == "POST" and rel == "/qos_requirements":
        return httpx.Response(201, json={"qosRequirementId": "q1"})
    sub = rel.removeprefix(f"/data/{FID}").lstrip("/")
    answers: dict[tuple[str, str], httpx.Response] = {
        ("GET", ""): httpx.Response(200, json=ATTRS),
        ("GET", "content"): httpx.Response(
            200, content=b"abc", headers={"Content-Type": "text/plain"}
        ),
        ("GET", "files"): httpx.Response(200, json={"files": [], "isLast": True}),
        ("GET", "children"): httpx.Response(200, json={"children": [], "isLast": True}),
        ("GET", "metadata/json"): httpx.Response(200, json={}),
        ("GET", "distribution"): httpx.Response(
            200, json={"type": "REG", "distributionPerProvider": {}}
        ),
        ("GET", "qos/summary"): httpx.Response(
            200, json={"requirements": {}, "status": "fulfilled"}
        ),
        ("DELETE", ""): httpx.Response(204),
        ("PUT", "metadata/json"): httpx.Response(204),
        ("POST", "children"): httpx.Response(201, json={"fileId": "new"}),
    }
    if method == "PUT" and sub.startswith("path/"):
        return httpx.Response(201, json={"fileId": "new"})
    if rel.startswith(f"/data/{FID}") and (method, sub) in answers:
        return answers[(method, sub)]
    return httpx.Response(599, json={"error": {"id": "unrouted"}})


def _sent(httpx_mock: HTTPXMock) -> list[tuple[str, str]]:
    """Each request as (method, its path and query, the provider's API prefix dropped), with the
    whole file id shown as FID; the Onezone ones keep their host's prefix."""
    out = []
    for r in httpx_mock.get_requests():
        raw = r.url.raw_path.decode().replace(FID, "FID")
        out.append((r.method, raw.removeprefix(API) if r.url.host == "provider.example" else raw))
    return out


async def _call(server: FastMCP, tool: str, arguments: dict[str, Any], roots: Any = None) -> None:
    kwargs = {} if roots is None else {"roots": roots}
    async with Client(server, **kwargs) as client:
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    texts = [c.text for c in result.content if hasattr(c, "text")]
    assert not result.is_error, texts


# --- valid calls: the request sequence of each path-taking tool -----------------------------------

LOOKUP = ("POST", "/lookup-file-id/%2FAlpha%2Fa.dat")
UNDER_ROOT = ("POST", "/lookup-file-id/%2FAlpha%2Fsub%2Fa.dat")  # `sub/a.dat` under /Alpha
DISTRIBUTION_NAMES = [  # the provider names added to a distribution, best effort
    ("GET", "/spaces"),
    ("GET", "/api/v3/onezone/spaces/s0"),
    ("GET", "/spaces/s0"),
]

# tool -> (its arguments for a value, the requests after the value is resolved to FID)
BY_ID_OR_PATH: dict[str, tuple[Any, list[tuple[str, str]]]] = {
    "list_files_recursively": (
        lambda v: {"parent_id_or_path": v},
        [("GET", "/data/FID/files")],
    ),
    "download_file": (
        lambda v: {"file_id_or_path": v},
        [("GET", "/data/FID"), ("GET", "/data/FID/content")],
    ),
    "delete_file": (lambda v: {"file_id_or_path": v}, [("DELETE", "/data/FID")]),
    "get_file_metadata": (
        lambda v: {"file_id_or_path": v, "metadata_types": ["json"]},
        [("GET", "/data/FID/metadata/json")],
    ),
    "set_file_metadata": (
        lambda v: {"file_id_or_path": v, "metadata_type": "json", "metadata": "{}"},
        [("PUT", "/data/FID/metadata/json")],
    ),
    "get_file_distribution": (
        lambda v: {"file_id_or_path": v},
        [("GET", "/data/FID/distribution"), *DISTRIBUTION_NAMES],
    ),
    "get_file_qos_summary": (
        lambda v: {"file_id_or_path": v},
        [("GET", "/data/FID/qos/summary")],
    ),
    "add_file_qos_requirement": (
        lambda v: {"file_id_or_path": v, "expression": "anyStorage"},
        [("POST", "/qos_requirements")],
    ),
    "get_file_attributes": (lambda v: {"file_id_or_path": v}, [("GET", "/data/FID")]),
    "list_children": (lambda v: {"parent_id_or_path": v}, [("GET", "/data/FID/children")]),
}
# download_file resolves a path twice: once itself, once in the attributes read it makes.
LOOKUPS_PER_PATH = {"download_file": 2}


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", list(BY_ID_OR_PATH))
async def test_a_whole_path_is_looked_up_then_used(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    arguments, after = BY_ID_OR_PATH[tool]
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, tool, arguments("/Alpha/a.dat"))

    assert _sent(httpx_mock) == [LOOKUP] * LOOKUPS_PER_PATH.get(tool, 1) + after


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", list(BY_ID_OR_PATH))
async def test_a_whole_id_is_used_as_is_without_a_lookup(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    arguments, after = BY_ID_OR_PATH[tool]
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, tool, arguments(FID))

    assert _sent(httpx_mock) == after


# The QoS tools took no MCP context before #33, so a relative path never reached a root there.
ROOT_RESOLVED_BEFORE = [t for t in BY_ID_OR_PATH if "qos" not in t]


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ROOT_RESOLVED_BEFORE)
async def test_a_relative_path_is_looked_up_under_the_mcp_root(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    arguments, after = BY_ID_OR_PATH[tool]
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, tool, arguments("sub/a.dat"), roots=[ROOT])

    assert _sent(httpx_mock) == [UNDER_ROOT] * LOOKUPS_PER_PATH.get(tool, 1) + after


# The path-only tools: their valid calls, by a whole path and under a root.
PATH_ONLY: dict[str, tuple[dict[str, Any], list[tuple[str, str]]]] = {
    "create_file": (
        {"path": "/Alpha/a.dat", "content": "x"},
        [
            ("POST", "/lookup-file-id/%2FAlpha"),
            ("PUT", "/data/FID/path/a.dat?create_parents=true"),
        ],
    ),
    "create_file, create_parents false": (
        {"path": "/Alpha/a.dat", "content": "x", "create_parents": False},
        [
            ("POST", "/lookup-file-id/%2FAlpha"),
            ("POST", "/data/FID/children?name=a.dat&type=REG"),
        ],
    ),
    "create_directory": (
        {"path": "/Alpha/newdir"},
        [
            ("POST", "/lookup-file-id/%2FAlpha"),
            ("PUT", "/data/FID/path/newdir?type=DIR&create_parents=true"),
        ],
    ),
    "move_file": (
        {"src_path": "/Alpha/a.dat", "dst_path": "/Alpha/b.dat"},
        [("PUT", "/cdmi/Alpha/b.dat"), ("POST", "/lookup-file-id/%2FAlpha%2Fb.dat")],
    ),
    "query_by_metadata": (
        {"space": "Alpha", "predicate": "k=v"},
        [("POST", "/lookup-file-id/%2FAlpha"), ("GET", "/data/FID/files")],
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(PATH_ONLY))
async def test_a_path_only_tool_sends_what_it_sent(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    arguments, expected = PATH_ONLY[case]
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, case.split(",")[0], arguments)

    assert _sent(httpx_mock) == expected


PATH_ONLY_UNDER_ROOT: dict[str, tuple[dict[str, Any], list[tuple[str, str]]]] = {
    "create_file": (
        {"path": "sub/a.dat", "content": "x"},
        [
            ("POST", "/lookup-file-id/%2FAlpha"),
            ("PUT", "/data/FID/path/sub/a.dat?create_parents=true"),
        ],
    ),
    "create_directory": (
        {"path": "sub/newdir"},
        [
            ("POST", "/lookup-file-id/%2FAlpha"),
            ("PUT", "/data/FID/path/sub/newdir?type=DIR&create_parents=true"),
        ],
    ),
    "move_file": (
        {"src_path": "sub/a.dat", "dst_path": "sub/b.dat"},
        [("PUT", "/cdmi/Alpha/sub/b.dat"), ("POST", "/lookup-file-id/%2FAlpha%2Fsub%2Fb.dat")],
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", list(PATH_ONLY_UNDER_ROOT))
async def test_a_path_only_tool_resolves_a_relative_path_under_the_root_as_it_did(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    arguments, expected = PATH_ONLY_UNDER_ROOT[tool]
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, tool, arguments, roots=[ROOT])

    assert _sent(httpx_mock) == expected
