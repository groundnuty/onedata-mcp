"""The one path resolver (issue #33), seen through every path-taking tool.

The request sequences of valid calls (a whole path, a whole file id, a relative path under an
MCP root) are pinned here before the resolver changed, so the change can be shown to leave every
happy path's requests as they were.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import trash
from onedata_mcp.api.files import _shown
from onedata_mcp.inputs import InputNames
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
    # How a path is resolved is what is pinned here: delete_file's trash is in test_trash.py
    monkeypatch.setenv(trash.LEVEL_ENV, trash.OFF)


@pytest.fixture
def server() -> FastMCP:
    mcp = FastMCP(name="onedata-mcp-test")
    mcp.add_middleware(InputNames())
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
    if method == "GET" and rel == "/qos_requirements/q1":
        return httpx.Response(200, json={"qosRequirementId": "q1", "status": "fulfilled"})
    if method == "POST" and rel.endswith("/evaluate_qos_expression"):
        return httpx.Response(200, json={"matchingStorageBackends": [{"id": "st1"}]})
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
    "delete_file": (
        lambda v: {"file_id_or_path": v},
        [("GET", "/data/FID"), ("DELETE", "/data/FID")],
    ),
    "get_file_metadata": (
        lambda v: {"file_id_or_path": v, "metadata_types": ["json"]},
        [("GET", "/data/FID/metadata/json")],
    ),
    # what the file has, to merge into it (M-183), and after the write the type of what was written
    # to, by its id (M-92, design/25)
    "set_file_metadata": (
        lambda v: {"file_id_or_path": v, "metadata_type": "json", "metadata": "{}"},
        [
            ("GET", "/data/FID/metadata/json"),
            ("PUT", "/data/FID/metadata/json"),
            ("GET", "/data/FID"),
        ],
    ),
    "get_file_distribution": (
        lambda v: {"file_id_or_path": v},
        [("GET", "/data/FID/distribution"), *DISTRIBUTION_NAMES],
    ),
    "get_file_qos_summary": (
        lambda v: {"file_id_or_path": v},
        # no rule applies: the type is read for what the answer says (M-262)
        [("GET", "/data/FID/qos/summary"), ("GET", "/data/FID")],
    ),
    "add_file_qos_requirement": (  # its expression first evaluated in the space (M-93, M-182)
        lambda v: {"file_id_or_path": v, "expression": "anyStorage"},
        [
            ("POST", "/spaces/s0/evaluate_qos_expression"),
            ("POST", "/spaces/s0/evaluate_qos_expression"),  # its sites (design/69)
            ("POST", "/qos_requirements"),
            ("GET", "/qos_requirements/q1"),  # its status, read by the tool (M-99, design/26)
        ],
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
        [  # first whether something is at dst_path (M-185): the same entry, in this federation
            ("POST", "/lookup-file-id/%2FAlpha%2Fb.dat"),
            ("POST", "/lookup-file-id/%2FAlpha%2Fa.dat"),
            ("PUT", "/cdmi/Alpha/b.dat"),
            ("POST", "/lookup-file-id/%2FAlpha%2Fb.dat"),
        ],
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
        [
            ("POST", "/lookup-file-id/%2FAlpha%2Fsub%2Fb.dat"),
            ("POST", "/lookup-file-id/%2FAlpha%2Fsub%2Fa.dat"),
            ("PUT", "/cdmi/Alpha/sub/b.dat"),
            ("POST", "/lookup-file-id/%2FAlpha%2Fsub%2Fb.dat"),
        ],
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


# --- schedule_file_replication: its valid calls send what they sent (the polish round) ----------
#
# Pinned before its own lookup (`transfers._lookup_path`) moved onto the shared resolver (#33's
# follow-up). A path is looked up, the space's providers read for the target check, the transfer
# posted, and the target's blocks read once (the report's wait set to 0); an id skips the lookup.
# It takes no MCP root: a relative path is refused, as before.

TARGET = "pLocal0123456789abcdef"
REPLICATION_AFTER_LOOKUP = [
    ("GET", "/spaces/s0"),
    ("GET", "/spaces/s0"),  # the sites that the file's metadata may name (design/69)
    ("POST", "/transfers"),
    ("GET", "/data/FID/distribution"),
]


def _ok_with_transfers(request: httpx.Request) -> httpx.Response:
    if request.method == "POST" and request.url.path == f"{API}/transfers":
        return httpx.Response(201, json={"transferId": "t1"})
    return _ok(request)


@pytest.fixture
def replication_server(monkeypatch: pytest.MonkeyPatch) -> FastMCP:
    from onedata_mcp.modules import transfers as transfers_module

    monkeypatch.setenv("ONEDATA_MCP_REPLICATION_WAIT_S", "0")  # one read of the target, no wait
    mcp = FastMCP(name="onedata-mcp-test")
    transfers_module.register_module(mcp)
    return mcp


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("/Alpha/a.dat", [LOOKUP, *REPLICATION_AFTER_LOOKUP]),
        (FID, REPLICATION_AFTER_LOOKUP),
    ],
    ids=["a whole path", "a whole id"],
)
async def test_a_replication_sends_what_it_sent(
    replication_server: FastMCP, httpx_mock: HTTPXMock, value: str, expected: list
) -> None:
    httpx_mock.add_callback(_ok_with_transfers, is_reusable=True)

    await _call(
        replication_server,
        "schedule_file_replication",
        {"file_id_or_path": value, "target_provider_id": TARGET},
    )

    assert _sent(httpx_mock) == expected
    posted = [r for r in httpx_mock.get_requests() if r.url.path == f"{API}/transfers"]
    assert json.loads(posted[0].content)["fileId"] == FID  # the resolved id, for a path too


# --- the hints of the one resolver, in every stable tool that resolves a path (issue #33) -------
#
# Before #33 these tools shared a resolver that read `spaceNotSupportedBy` (on any status) as
# 'Space "<id>" does not exist', a 5xx `enoent` as 'Path "..." not found', and passed a bare 404,
# a 403 or a missing MCP session on raw. They now give the hints get_file_attributes,
# list_children and create_directory gave (design/13-15), each with Onedata's own message after
# it, and with the tool's own action.


def _failing(lookup: httpx.Response | None = None, listing: httpx.Response | None = None):
    """`_ok`, except that every lookup answers `lookup` and every recursive listing `listing`."""

    def route(request: httpx.Request) -> httpx.Response:
        rel = request.url.path.removeprefix(API)
        if lookup is not None and request.method == "POST" and rel.startswith("/lookup-file-id/"):
            return lookup
        if listing is not None and rel.endswith("/files"):
            return listing
        return _ok(request)

    return route


def _onedata(status: int, error_id: str, errno: str | None = None) -> httpx.Response:
    error: dict[str, Any] = {"id": error_id, "description": f"{error_id} (Onedata's own text)"}
    if errno:
        error["details"] = {"errno": errno}
    return httpx.Response(status, json={"error": error})


async def _error_text(
    server: FastMCP, tool: str, arguments: dict[str, Any], roots: Any = None
) -> str:
    kwargs = {} if roots is None else {"roots": roots}
    async with Client(server, **kwargs) as client:
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    assert result.is_error, text
    return text.removeprefix(f"Error calling tool '{tool}': ")


FILE = "/<space_name>/<path_to_file>"
# case -> (tool, arguments, the path looked up, the action in the hint, what the advice names: the
# path, or the path or id for a tool that takes either). move_file's lookup after the move has its
# own message (the review section below).
LOOKING_UP: dict[str, tuple[str, dict[str, Any], str, str, str]] = {
    "list_files_recursively": (
        "list_files_recursively",
        {"parent_id_or_path": "/Alpha/a.dat"},
        "/Alpha/a.dat",
        "list",
        "path or id",
    ),
    "download_file": (
        "download_file",
        {"file_id_or_path": "/Alpha/a.dat"},
        "/Alpha/a.dat",
        "download",
        "path or id",
    ),
    "delete_file": (
        "delete_file",
        {"file_id_or_path": "/Alpha/a.dat"},
        "/Alpha/a.dat",
        "delete",
        "path or id",
    ),
    "get_file_metadata": (
        "get_file_metadata",
        {"file_id_or_path": "/Alpha/a.dat", "metadata_types": ["json"]},
        "/Alpha/a.dat",
        "read the metadata of",
        "path or id",
    ),
    "set_file_metadata": (
        "set_file_metadata",
        {"file_id_or_path": "/Alpha/a.dat", "metadata_type": "json", "metadata": "{}"},
        "/Alpha/a.dat",
        "set the metadata of",
        "path or id",
    ),
    "get_file_distribution": (
        "get_file_distribution",
        {"file_id_or_path": "/Alpha/a.dat"},
        "/Alpha/a.dat",
        "read the distribution of",
        "path or id",
    ),
    "get_file_qos_summary": (
        "get_file_qos_summary",
        {"file_id_or_path": "/Alpha/a.dat"},
        "/Alpha/a.dat",
        "read the QoS summary of",
        "path or id",
    ),
    "add_file_qos_requirement": (
        "add_file_qos_requirement",
        {"file_id_or_path": "/Alpha/a.dat", "expression": "anyStorage"},
        "/Alpha/a.dat",
        "add a QoS requirement to",
        "path or id",
    ),
    "create_file": (
        "create_file",
        {"path": "/Alpha/a.dat", "content": "x"},
        "/Alpha",
        "create a file in",
        "path",
    ),
    "create_file, create_parents false": (
        "create_file",
        {"path": "/Alpha/a.dat", "content": "x", "create_parents": False},
        "/Alpha",
        "create a file in",
        "path",
    ),
    "query_by_metadata": (
        "query_by_metadata",
        {"space": "Alpha", "predicate": "k=v"},
        "/Alpha",
        "list",
        "path",
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(LOOKING_UP))
async def test_a_bare_404_of_the_lookup_gives_the_possible_causes_not_one(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    tool, arguments, looked_up, _, checked = LOOKING_UP[case]
    httpx_mock.add_callback(
        _failing(lookup=httpx.Response(404, json={"error": {}})), is_reusable=True
    )

    text = await _error_text(server, tool, arguments)

    assert text.startswith(
        f"This provider answered 404 for path '{looked_up}' without saying why: it may "
        "not exist, its space may not be supported by this provider, or the token may not see "
        f"it. Check the {checked}. If it is right, tell the user that this provider does not find "
        "it, or does not show it to this token. ["
    ), text
    assert "status=404" in text  # Onedata's own message follows the hint


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(LOOKING_UP))
async def test_an_unsupported_space_is_not_called_missing(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    tool, arguments, looked_up, action, _ = LOOKING_UP[case]
    httpx_mock.add_callback(_failing(lookup=_onedata(400, "spaceNotSupportedBy")), is_reusable=True)

    text = await _error_text(server, tool, arguments)

    assert text.startswith(
        f"This provider does not support the space of path '{looked_up}', so it cannot "
        f'{action} it here; the space may still exist. Spaces this token sees at this provider: "'
        'Alpha".'
    ), text
    assert "does not exist" not in text and "spaceNotSupportedBy" in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "refusal",
    [
        _onedata(403, "forbidden"),
        _onedata(400, "forbidden"),
        _onedata(400, "posix", "eacces"),
        _onedata(400, "posix", "eperm"),
    ],
    ids=["403", "400 forbidden", "eacces", "eperm"],
)
@pytest.mark.parametrize("case", list(LOOKING_UP))
async def test_a_lookup_refused_for_access_gets_the_access_hint(
    server: FastMCP, httpx_mock: HTTPXMock, case: str, refusal: httpx.Response
) -> None:
    tool, arguments, looked_up, action, _ = LOOKING_UP[case]
    httpx_mock.add_callback(_failing(lookup=refusal), is_reusable=True)

    text = await _error_text(server, tool, arguments)

    assert text.startswith(
        f"Not allowed to {action} path '{looked_up}': the token has no access to it. "
        "Calling again will not help: tell the user that this access is missing. ["
    ), text
    assert f"status={refusal.status_code}" in text


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [500, 503])
@pytest.mark.parametrize("error", [("posix", "enoent"), ("notFound", None)], ids=["errno", "id"])
@pytest.mark.parametrize("case", list(LOOKING_UP))
async def test_a_5xx_naming_a_missing_item_is_the_providers_failure_not_a_missing_path(
    server: FastMCP, httpx_mock: HTTPXMock, case: str, error: tuple, status: int
) -> None:
    """Row 5, the whole hint."""
    tool, arguments, looked_up, _, checked = LOOKING_UP[case]
    httpx_mock.add_callback(_failing(lookup=_onedata(status, *error)), is_reusable=True)

    text = await _error_text(server, tool, arguments)

    assert text.startswith(
        f"This provider answered {status} and mentioned a missing item: the provider failed, and "
        f"path '{looked_up}' may also not exist. Check the {checked}, and make the same call "
        "once more. If it fails again, tell the user that the provider failed. ["
    ), text
    assert f"status={status}" in text


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(LOOKING_UP))
async def test_a_4xx_naming_enoent_is_still_path_not_found(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    """Unchanged: a structured not-found on a 4xx is the only "not found"."""
    tool, arguments, looked_up, _, _ = LOOKING_UP[case]
    httpx_mock.add_callback(_failing(lookup=_onedata(400, "posix", "enoent")), is_reusable=True)

    text = await _error_text(server, tool, arguments)

    assert text == f'Path "{looked_up}" not found'


# The MCP tools that take a path or a file id, and resolve a relative path under a root.
WITH_ROOTS = {
    tool: arguments for tool, (arguments, _) in BY_ID_OR_PATH.items() if tool != "list_children"
}
WITH_ROOTS.pop("get_file_attributes")  # design/13's own tests cover it, byte for byte
PATH_TAKING = {
    **{tool: arguments for tool, arguments in WITH_ROOTS.items()},
    "create_file": lambda v: {"path": v, "content": "x"},
    "move_file": lambda v: {"src_path": v, "dst_path": "/Alpha/b.dat"},
}


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", list(PATH_TAKING))
async def test_a_relative_path_with_no_mcp_session_says_how_to_fix_the_call(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    """The validation panel's in-process legs have no MCP session: the roots request raised
    "session is not available", which said nothing about the path."""
    with pytest.raises(Exception) as caught:
        await server.call_tool(tool, PATH_TAKING[tool]("Alpha/a.dat"))

    text = str(caught.value)
    assert f"Paths must start with '/': use {FILE} (got 'Alpha/a.dat')." in text
    assert "session is not available" not in text
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", list(PATH_TAKING))
async def test_a_relative_path_from_a_client_with_no_roots_says_how_to_fix_the_call(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    """Unchanged for the file tools; new for the two QoS tools, which took no MCP context."""
    text = await _error_text(server, tool, PATH_TAKING[tool]("Alpha/a.dat"))

    assert text == f"Paths must start with '/': use {FILE} (got 'Alpha/a.dat')."
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["get_file_qos_summary", "add_file_qos_requirement"])
async def test_the_qos_tools_resolve_a_relative_path_under_the_root_now(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    """Before #33 the QoS tools took no MCP context: a relative path was sent as a file id."""
    arguments, after = BY_ID_OR_PATH[tool]
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, tool, arguments("sub/a.dat"), roots=[ROOT])

    assert _sent(httpx_mock) == [UNDER_ROOT, *after]


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", list(WITH_ROOTS))
async def test_a_long_plain_name_is_resolved_under_the_root_not_sent_as_an_id(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    """The id is told by its start (PR #55), not by 20 or more letters and digits."""
    arguments, after = BY_ID_OR_PATH[tool]
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, tool, arguments("quarterlyreportsarchive"), roots=[ROOT])

    lookup = ("POST", "/lookup-file-id/%2FAlpha%2Fquarterlyreportsarchive")
    assert _sent(httpx_mock) == [lookup] * LOOKUPS_PER_PATH.get(tool, 1) + after


def _not_shown(httpx_mock: HTTPXMock) -> None:
    """This provider shows no file under the one id that a miscopied one can be (M-143): then the
    refusal is the one it always was."""
    httpx_mock.add_response(
        method="GET", status_code=403, json={"error": {"id": "forbidden"}}, is_optional=True
    )


def _asked_only_that(httpx_mock: HTTPXMock) -> bool:
    asked = httpx_mock.get_requests()
    return len(asked) <= 1 and all(
        r.method == "GET" and re.fullmatch(rf"{API}/data/[0-9A-F]+", r.url.path) for r in asked
    )


DAMAGED = {
    "in backticks": f"`{FID}`",
    "a leading zero dropped": FID[1:],
    "a digit changed": FID[:60] + ("0" if FID[60] != "0" else "1") + FID[61:],
}


@pytest.mark.asyncio
@pytest.mark.parametrize("roots", [None, [ROOT]], ids=["no roots offered", "a root mounted"])
@pytest.mark.parametrize("damage", list(DAMAGED))
@pytest.mark.parametrize("tool", list(WITH_ROOTS))
async def test_a_mis_copied_id_is_refused_before_any_request(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str, damage: str, roots: Any
) -> None:
    """The copy check of get_file_attributes and list_children (design/13-14, M-52). Before #33
    such a copy went to Onedata as an id, or, with punctuation, was looked up under the root or
    refused as a relative path."""
    arguments, _ = BY_ID_OR_PATH[tool]
    _not_shown(httpx_mock)

    text = await _error_text(server, tool, arguments(DAMAGED[damage]), roots=roots)

    assert "is not a valid Onedata file id. This check never refuses a file id" in text
    assert "If you know the file's path, you may give it instead: /<space_name>/<path>." in text
    assert _asked_only_that(httpx_mock)


# --- M-69: the length a copy's own header gives, in every tool that takes a file id --------------
#
# The shared refusal (`files._incomplete_file_id_message`) states it when the header came through
# the copy whole and gives another length: every tool that takes a file id, through the copy
# check, and the replication tool, through its own call of the same refusal. A 25.0-shaped id
# (an 82-byte payload, 180 digits), synthesized.

ID_25 = file_id("4f0c9e2a7d81b3657701e9c4a2d8f3b0ch4e21", "c3a9f1e07b2d4c86e5a1f09d3b7e2c41ch5a10")
COPY_AGAIN = (
    "Copy the file id again from where it was given, character by character. If you know the "
    "file's path, you may give it instead: /<space_name>/<path>."
)
GENERAL = (
    " is not a valid Onedata file id. This check never refuses a file id exactly as Onedata 25.0 "
    "writes it, so this value is not an exact copy of a valid Onedata file id: a character may be "
    f"missing, extra or changed in it. {COPY_AGAIN}"
)
# shape -> (the copy, the whole refusal)
COPIES_25 = {
    "two digits dropped (the length stated)": (
        ID_25[:100] + ID_25[102:],
        f"{ID_25[:100] + ID_25[102:]!r} is 178 characters, while its header gives 180: "
        "characters were lost or added in copying, or the header itself was changed. This check "
        "never refuses a file id exactly as Onedata 25.0 writes it, so this value is not an exact "
        f"copy of a valid Onedata file id. {COPY_AGAIN}",
    ),
    "a digit changed (the CRC: general)": (
        ID_25[:100] + ("0" if ID_25[100] != "0" else "1") + ID_25[101:],
        f"{ID_25[:100] + ('0' if ID_25[100] != '0' else '1') + ID_25[101:]!r}{GENERAL}",
    ),
    "a digit added inside the header (general)": (
        ID_25[:6] + "0" + ID_25[6:],
        f"{ID_25[:6] + '0' + ID_25[6:]!r}{GENERAL}",
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("roots", [None, [ROOT]], ids=["no roots offered", "a root mounted"])
@pytest.mark.parametrize("shape", list(COPIES_25))
@pytest.mark.parametrize("tool", list(BY_ID_OR_PATH))
async def test_every_tool_that_takes_a_file_id_states_the_length_its_header_gives(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str, shape: str, roots: Any
) -> None:
    arguments, _ = BY_ID_OR_PATH[tool]
    copy, refusal = COPIES_25[shape]
    _not_shown(httpx_mock)

    text = await _error_text(server, tool, arguments(copy), roots=roots)

    assert text == refusal
    assert _asked_only_that(httpx_mock)


@pytest.mark.asyncio
@pytest.mark.parametrize("shape", list(COPIES_25))
async def test_the_replication_tool_states_it_too(
    replication_server: FastMCP, httpx_mock: HTTPXMock, shape: str
) -> None:
    copy, refusal = COPIES_25[shape]
    _not_shown(httpx_mock)

    text = await _error_text(
        replication_server,
        "schedule_file_replication",
        {"file_id_or_path": copy, "target_provider_id": TARGET},
    )

    assert text == refusal
    assert _asked_only_that(httpx_mock)  # no lookup, nothing scheduled


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", list(WITH_ROOTS))
async def test_a_relative_path_with_an_empty_list_of_roots_says_paths_start_with_a_slash(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    """roots=[] leaves the value as given; it is then no id, and the copy check says so."""
    arguments, _ = BY_ID_OR_PATH[tool]

    text = await _error_text(server, tool, arguments("Alpha/a.dat"), roots=[])

    assert text == (
        "Paths must start with '/': use /<space_name>/<path> (got 'Alpha/a.dat'), or give a "
        "file id."
    )
    assert httpx_mock.get_requests() == []


# --- create_directory: the directory form, and the id's shape (the polish round) ----------------
#
# It said "/<space_name>/<path_to_file>" to a client that offers no roots, and took any value of
# 20 or more letters and digits for an id (design/15): a long directory name under a root was
# refused as a relative path, and a copied id in quotes or backticks was looked up under the root
# and made a directory name. It now decides as every tool does (`_starts_as_file_id`).

DIRECTORY = "/<space_name>/<path_to_directory>"


@pytest.mark.asyncio
async def test_create_directory_names_the_directory_form_to_a_client_with_no_roots(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    text = await _error_text(server, "create_directory", {"path": "reports/2020"})

    assert text == f"Paths must start with '/': use {DIRECTORY} (got 'reports/2020')."
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_list_children_keeps_the_file_form_for_a_client_with_no_roots(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """Not changed by the polish round (a stable tool's hint, out of its scope): the file form
    without roots, the directory form with no session."""
    text = await _error_text(server, "list_children", {"parent_id_or_path": "Alpha/d"})

    assert text == f"Paths must start with '/': use {FILE} (got 'Alpha/d')."
    assert httpx_mock.get_requests() == []


# The external review of the polish round (finding 2): create_directory is a WRITE tool, so a
# relative value that is taken for a name under the root is CREATED. Deciding ids by their shape
# alone let a copied id with a non-hex typo, a truncated id, a hyphen or brackets in it, or an id
# with a `/` after it become a directory. It now fails safe: a relative value that may be, or
# contain, a file id is refused, and the refusal says how to make such a name anyway (its
# absolute path, which is never checked this way).

TYPO = FID[:50] + ("O" if FID[50] != "O" else "l") + FID[51:]
MAY_BE_AN_ID = {
    # the review's examples
    "a non-hex typo": TYPO,
    "a truncated id (26 hex digits)": "000000000052D11F6775696423",
    "an id and a slash": f"{FID}/",
    "an id with a child": f"{FID}/archive",
    "a hyphen inside": FID[:40] + "-" + FID[40:],
    "angle brackets": f"<{FID}>",
    "parentheses": f"({FID})",
    "square brackets": f"[{FID}]",
    "backticks": f"`{FID}`",
    "quotes": f"'{FID}'",
    "a full stop after it": f"{FID}.",
    "bare": FID,
    "a payload marker and a typo": "0000x00000" + FID[10:],
    # the old rule: 20 or more letters and digits
    "a long plain name": "quarterlyreportsarchive2020",
    "an MD5 name": "d41d8cd98f00b204e9800998ecf8427e",
}
REFUSAL = (
    "Nothing was created: {shown} may be, or contain, a file id rather than a directory name. "
    f"To create a directory with that name, give its absolute path, {DIRECTORY}."
)


@pytest.mark.asyncio
@pytest.mark.parametrize("roots", [None, [ROOT]], ids=["no roots offered", "a root mounted"])
@pytest.mark.parametrize("case", list(MAY_BE_AN_ID))
async def test_create_directory_refuses_what_may_be_an_id_and_creates_nothing(
    server: FastMCP, httpx_mock: HTTPXMock, case: str, roots: Any
) -> None:
    httpx_mock.add_callback(_ok, is_reusable=True, is_optional=True)
    value = MAY_BE_AN_ID[case]

    text = await _error_text(server, "create_directory", {"path": value}, roots=roots)

    assert text == REFUSAL.format(shown=_shown(value))
    assert httpx_mock.get_requests() == []  # no lookup, no creation


NAMES = {
    "a name with an extension, zeros": "00000000000000000000.log",
    "a name with an extension, hyphens": "0000-0000-0000-0001.csv",
    "a UUID": "123e4567-e89b-12d3-a456-426614174000",
    "a short name": "archive",
    "a path under the root": "reports/2020",
    "hex with an extension": "d41d8cd98f00b204e9800998ecf8427e.tar",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(NAMES))
async def test_create_directory_still_creates_an_ordinary_name_under_the_root(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    httpx_mock.add_callback(_ok, is_reusable=True)
    name = NAMES[case]

    await _call(server, "create_directory", {"path": name}, roots=[ROOT])

    assert _sent(httpx_mock) == [
        ("POST", "/lookup-file-id/%2FAlpha"),
        ("PUT", f"/data/FID/path/{quote(name)}?type=DIR&create_parents=true"),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name", ["quarterlyreportsarchive2020", "d41d8cd98f00b204e9800998ecf8427e", FID]
)
async def test_an_absolute_path_is_the_way_out_and_is_never_checked_this_way(
    server: FastMCP, httpx_mock: HTTPXMock, name: str
) -> None:
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, "create_directory", {"path": f"/Alpha/{name}"}, roots=[ROOT])

    assert _sent(httpx_mock) == [
        ("POST", "/lookup-file-id/%2FAlpha"),
        ("PUT", f"/data/FID/path/{name}?type=DIR&create_parents=true".replace(FID, "FID")),
    ]


ID_FOR_A_PATH = {
    "create_file": (
        {"path": FID, "content": "x"},
        "path must be /<space_name>/<path_to_file> when create_parents is true",
    ),
    "create_file, create_parents false": (
        {"path": FID, "content": "x", "create_parents": False},
        f"Paths must start with '/': use /<space_name>/<path_to_file> (got {_shown(FID)}).",
    ),
    "move_file": (
        {"src_path": FID, "dst_path": "/Alpha/b.dat"},
        f"src_path must be a logical path starting with '/' (form: /<space>/<path>); got '{FID}'",
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("roots", [None, [ROOT]], ids=["no roots offered", "a root mounted"])
@pytest.mark.parametrize("case", list(ID_FOR_A_PATH))
async def test_an_id_given_where_a_path_is_expected_is_refused(
    server: FastMCP, httpx_mock: HTTPXMock, case: str, roots: Any
) -> None:
    """A path-only tool: the id is not resolved under the root, and the refusal names the form.
    create_parents false raised "not enough values to unpack" before #33."""
    arguments, expected = ID_FOR_A_PATH[case]

    text = await _error_text(server, case.split(",")[0], arguments, roots=roots)

    assert text == expected
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("copied", [True, False], ids=["MCP tool", "API, an id from Onedata"])
async def test_an_unsupported_space_in_the_recursive_listing_is_not_called_missing(
    server: FastMCP, httpx_mock: HTTPXMock, copied: bool
) -> None:
    """The listing itself answered `spaceNotSupportedBy` (the id's space): the hint list_children
    gives, not 'Space "s9" does not exist'. A copied id adds what to do if it is another file's."""
    from onedata_mcp.api.files import list_files_recursively
    from onedata_mcp.utils import OnedataApiError, OnedataInvalidSpaceError

    httpx_mock.add_callback(
        _failing(listing=_onedata(400, "spaceNotSupportedBy")), is_reusable=True
    )
    if copied:
        text = await _error_text(server, "list_files_recursively", {"parent_id_or_path": FID})
    else:
        with pytest.raises(OnedataApiError) as caught:
            await list_files_recursively(FID, limit=10)
        assert isinstance(caught.value, OnedataInvalidSpaceError)  # readiness reads it as gone
        text = str(caught.value)

    assert text.startswith(
        f"This provider does not support the space of file id {_shown(FID)}, so it cannot list it "
        "here; the space may still exist."
    ), text
    assert ("If it is not the id of the file you mean" in text) is copied
    assert "does not exist" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "listing",
    [_onedata(403, "forbidden"), httpx.Response(404, json={"error": {}}), _onedata(500, "x")],
    ids=["403", "bare 404", "500"],
)
async def test_other_failures_of_the_recursive_listing_pass_on_as_they_did(
    server: FastMCP, httpx_mock: HTTPXMock, listing: httpx.Response
) -> None:
    """Only the listing's `spaceNotSupportedBy` was the resolver's (issue #33)."""
    httpx_mock.add_callback(_failing(listing=listing), is_reusable=True)

    text = await _error_text(server, "list_files_recursively", {"parent_id_or_path": FID})

    assert text.startswith("Onedata API request failed: GET /data/"), text


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(LOOKING_UP))
async def test_a_5xx_naming_spaceNotSupportedBy_passes_on_without_a_missing_space(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    """Row 2: the older resolver read `spaceNotSupportedBy` on any status as a missing space."""
    tool, arguments, _, _, _ = LOOKING_UP[case]
    httpx_mock.add_callback(_failing(lookup=_onedata(503, "spaceNotSupportedBy")), is_reusable=True)

    text = await _error_text(server, tool, arguments)

    assert text.startswith("Onedata API request failed: POST /lookup-file-id/"), text
    assert "does not exist" not in text and "status=503" in text


LOOKUP_ROWS = {
    "row 6, notFound without an errno": (
        httpx.Response(404, json={"error": {"id": "notFound"}}),
        lambda p, a: f'Path "{p}" not found',
    ),
    "row 7, enotdir": (
        _onedata(400, "posix", "enotdir"),
        lambda p, a: (
            f"A component of path '{p}' before its last part is not a directory, so this "
            "provider cannot resolve the path. ["
        ),
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("row", list(LOOKUP_ROWS))
@pytest.mark.parametrize("case", list(LOOKING_UP))
async def test_the_other_lookup_rows(
    server: FastMCP, httpx_mock: HTTPXMock, case: str, row: str
) -> None:
    tool, arguments, looked_up, action, _ = LOOKING_UP[case]
    answer, expected = LOOKUP_ROWS[row]
    httpx_mock.add_callback(_failing(lookup=answer), is_reusable=True)

    text = await _error_text(server, tool, arguments)

    assert text.startswith(expected(looked_up, action)), text


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["list_files_recursively", "query_by_metadata"])
async def test_a_5xx_spaceNotSupportedBy_of_the_listing_passes_on_without_a_missing_space(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    """Row 10."""
    arguments = (
        {"parent_id_or_path": FID} if tool == "list_files_recursively" else LOOKING_UP[tool][1]
    )
    httpx_mock.add_callback(
        _failing(listing=_onedata(503, "spaceNotSupportedBy")), is_reusable=True
    )

    text = await _error_text(server, tool, arguments)

    assert text.startswith("Onedata API request failed: GET /data/"), text
    assert "does not exist" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", list(WITH_ROOTS))
async def test_a_copied_id_with_a_space_in_it_is_told_to_remove_the_spaces(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    """Row 14, the variant M-50 recorded (Haiku, FAi)."""
    arguments, _ = BY_ID_OR_PATH[tool]

    text = await _error_text(server, tool, arguments(FID[:11] + " " + FID[11:]))

    assert "is not a valid Onedata file id; remove the spaces: an Onedata file id" in text
    assert httpx_mock.get_requests() == []


ROW_16 = {
    "create_file, a long name": (
        {"path": "quarterlyreportsarchive", "content": "x"},
        f"Paths must start with '/': use {FILE} (got 'quarterlyreportsarchive').",
    ),
    "move_file, a long name": (
        {"src_path": "quarterlyreportsarchive", "dst_path": "/Alpha/b.dat"},
        f"Paths must start with '/': use {FILE} (got 'quarterlyreportsarchive').",
    ),
    "create_file, a copied id in punctuation": (
        {"path": f"`{FID}`", "content": "x"},
        "path must be /<space_name>/<path_to_file> when create_parents is true",
    ),
    "move_file, a copied id in punctuation": (
        {"src_path": f"`{FID}`", "dst_path": "/Alpha/b.dat"},
        f"src_path must be a logical path starting with '/' (form: /<space>/<path>); got '`{FID}`'",
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(ROW_16))
async def test_the_id_decision_in_the_path_only_tools(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    """Row 16, from a client with no roots. Under a root the long name is looked up; the copied
    id was looked up as a name before #33, and `create_file` made a file of that name."""
    arguments, expected = ROW_16[case]

    text = await _error_text(server, case.split(",")[0], arguments)

    assert text == expected
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["create_file", "move_file"])
async def test_a_copied_id_in_punctuation_is_not_looked_up_under_the_root(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    arguments = (
        {"path": f"`{FID}`", "content": "x"}
        if tool == "create_file"
        else {"src_path": f"`{FID}`", "dst_path": "/Alpha/b.dat"}
    )

    await _error_text(server, tool, arguments, roots=[ROOT])

    assert httpx_mock.get_requests() == []


# --- external review of 2026-12-15: each finding reproduced before its fix ---------------------

from urllib.parse import quote  # noqa: E402

from onedata_mcp.api import files as files_api  # noqa: E402
from onedata_mcp.api.files import _starts_as_file_id  # noqa: E402
from onedata_mcp.utils import OnedataApiError, OnedataSpaceNotSupportedError  # noqa: E402

# Finding 1 (BLOCKING): a failed lookup after an accepted move must not invite a second move.
POST_MOVE: dict[str, tuple[httpx.Response, type[Exception]]] = {
    "4xx enoent": (_onedata(400, "posix", "enoent"), FileNotFoundError),
    "4xx notFound": (httpx.Response(404, json={"error": {"id": "notFound"}}), FileNotFoundError),
    "bare 404": (httpx.Response(404, json={"error": {}}), OnedataApiError),
    "403": (_onedata(403, "forbidden"), OnedataApiError),
    "4xx eacces": (_onedata(400, "posix", "eacces"), OnedataApiError),
    "4xx spaceNotSupportedBy": (
        _onedata(400, "spaceNotSupportedBy"),
        OnedataSpaceNotSupportedError,
    ),
    "5xx spaceNotSupportedBy": (_onedata(503, "spaceNotSupportedBy"), OnedataApiError),
    "5xx enoent": (_onedata(500, "posix", "enoent"), OnedataApiError),
    "5xx notFound": (_onedata(500, "notFound"), OnedataApiError),
    "4xx enotdir": (_onedata(400, "posix", "enotdir"), OnedataApiError),
    "400 badValueIdentifier": (_onedata(400, "badValueIdentifier"), OnedataApiError),
    "500 internal": (_onedata(500, "internal"), OnedataApiError),
}
MOVE_ACCEPTED = (
    "This provider accepted the move of '/Alpha/a.dat' to '/Alpha/b.dat', but reading the moved "
    "file's id at '/Alpha/b.dat' then failed. Check what exists at '/Alpha/b.dat' and at "
    "'/Alpha/a.dat' before calling again."
)


def _never_invites_a_second_move(text: str) -> None:
    assert text.startswith(MOVE_ACCEPTED + " ["), text
    assert "try again" not in text.lower(), text
    assert "or id" not in text and "file id" not in text, text
    assert "Calling again will not help" not in text, text


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(POST_MOVE))
async def test_a_failed_lookup_after_an_accepted_move_says_to_check_both_paths(
    httpx_mock: HTTPXMock, case: str
) -> None:
    answer, cls = POST_MOVE[case]
    httpx_mock.add_callback(_failing(lookup=answer), is_reusable=True)

    with pytest.raises(cls) as caught:
        await files_api.move_file("/Alpha/a.dat", "/Alpha/b.dat")

    _never_invites_a_second_move(str(caught.value))
    if cls is OnedataApiError:
        assert type(caught.value) is OnedataApiError  # the class the lookup raised, kept


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["5xx enoent", "bare 404", "403"])
async def test_the_model_reads_the_same_after_an_accepted_move(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    absent = {"error": {"id": "posix", "details": {"errno": "enoent"}}}
    before = httpx.Response(400, json=absent)  # nothing is there, so it is moved (M-185)
    failing, moved = _failing(lookup=POST_MOVE[case][0]), False

    def route(request: httpx.Request) -> httpx.Response:
        nonlocal moved
        if request.method == "PUT":
            moved = True
        return failing(request) if moved else before

    httpx_mock.add_callback(route, is_reusable=True)

    text = await _error_text(
        server, "move_file", {"src_path": "/Alpha/a.dat", "dst_path": "/Alpha/b.dat"}
    )

    _never_invites_a_second_move(text)


@pytest.mark.asyncio
async def test_a_transport_failure_after_an_accepted_move_keeps_its_kind_and_service(
    httpx_mock: HTTPXMock,
) -> None:
    def route(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and "/lookup-file-id/" in request.url.path:
            raise httpx.ConnectError("connection refused")
        return _ok(request)

    httpx_mock.add_callback(route, is_reusable=True)

    with pytest.raises(OnedataApiError) as caught:
        await files_api.move_file("/Alpha/a.dat", "/Alpha/b.dat")

    _never_invites_a_second_move(str(caught.value))
    assert caught.value.kind == "connection_error"
    assert caught.value.service == "oneprovider"
    assert "provider.example" not in str(caught.value)


# Finding 2 (MAJOR): an ordinary file name is never taken for an id.
NAMES_NOT_IDS = [
    "00000000000000000000.log",  # Kafka's segment names
    "0000000000000001.dat",
    "0000-0000-0000-0001.csv",
    "0000000000000001",
    "00000000006775696423",  # hex, but shorter than any id the encoder writes
    "report-6775696423.txt",
    "6775696423",
    "x6775696423",
    "00000000002E3C38-6775696423.txt",
]


@pytest.mark.parametrize("name", NAMES_NOT_IDS)
def test_an_ordinary_file_name_is_not_taken_for_an_id(name: str) -> None:
    assert not _starts_as_file_id(name)


COPIES_STILL_IDS = {
    "whole": FID,
    "lower case": FID.lower(),
    "in backticks": f"`{FID}`",
    "in single quotes": f"'{FID}'",
    "in double quotes": f'"{FID}"',
    "surrounded by spaces": f"  {FID} ",
    "a space inside (M-50)": FID[:11] + " " + FID[11:],
    "a full stop after it": FID + ".",
    "a leading zero dropped (a recorded copy)": FID[1:],
    "the payload without its header": FID[16:],
    "a header spliced onto it": "000000000052FFFF" + FID[16:],
}


@pytest.mark.parametrize("copy", list(COPIES_STILL_IDS))
def test_a_copied_id_still_counts_as_one(copy: str) -> None:
    assert _starts_as_file_id(COPIES_STILL_IDS[copy])


ID_OR_PATH_TOOLS = list(BY_ID_OR_PATH)  # the 8 stable ones and the two validated


@pytest.mark.asyncio
@pytest.mark.parametrize("name", NAMES_NOT_IDS[:4])
@pytest.mark.parametrize("tool", ID_OR_PATH_TOOLS)
async def test_a_zero_padded_name_is_resolved_under_the_root(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str, name: str
) -> None:
    arguments, after = BY_ID_OR_PATH[tool]
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, tool, arguments(name), roots=[ROOT])

    lookup = ("POST", f"/lookup-file-id/{quote('/Alpha/' + name, safe='')}")
    assert _sent(httpx_mock) == [lookup] * LOOKUPS_PER_PATH.get(tool, 1) + after


# Finding 3 (MAJOR): a caller that takes no id is never told about one, and a path lookup is
# never said to have rejected an id.
NO_ID_CALLERS: dict[str, tuple[str, dict[str, Any], str]] = {
    "create_file": ("create_file", {"path": "/Alpha/a.dat", "content": "x"}, "/Alpha"),
    "create_file, create_parents false": (
        "create_file",
        {"path": "/Alpha/a.dat", "content": "x", "create_parents": False},
        "/Alpha",
    ),
    "create_directory": ("create_directory", {"path": "/Alpha/newdir"}, "/Alpha"),
    "query_by_metadata": ("query_by_metadata", {"space": "Alpha", "predicate": "k=v"}, "/Alpha"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(NO_ID_CALLERS))
async def test_a_bare_404_for_a_caller_that_takes_no_id_says_check_the_path(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    tool, arguments, looked_up = NO_ID_CALLERS[case]
    httpx_mock.add_callback(
        _failing(lookup=httpx.Response(404, json={"error": {}})), is_reusable=True
    )

    text = await _error_text(server, tool, arguments)

    assert text.startswith(
        f"This provider answered 404 for path '{looked_up}' without saying why: it may not "
        "exist, its space may not be supported by this provider, or the token may not see it. "
        "Check the path. If it is right, tell the user that this provider does not find it, or "
        "does not show it to this token. ["
    ), text


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [500, 503])
@pytest.mark.parametrize("error", [("posix", "enoent"), ("notFound", None)], ids=["errno", "id"])
@pytest.mark.parametrize("case", list(NO_ID_CALLERS))
async def test_a_5xx_naming_a_missing_item_for_a_caller_that_takes_no_id(
    server: FastMCP, httpx_mock: HTTPXMock, case: str, error: tuple, status: int
) -> None:
    tool, arguments, looked_up = NO_ID_CALLERS[case]
    httpx_mock.add_callback(_failing(lookup=_onedata(status, *error)), is_reusable=True)

    text = await _error_text(server, tool, arguments)

    assert text.startswith(
        f"This provider answered {status} and mentioned a missing item: the provider failed, and "
        f"path '{looked_up}' may also not exist. Check the path, and make the same call once "
        "more. If it fails again, tell the user that the provider failed. ["
    ), text


LOOKUP_TOOLS_BY_PATH = {
    **{case: (tool, args, p) for case, (tool, args, p, _, _) in LOOKING_UP.items()},
    "get_file_attributes": (
        "get_file_attributes",
        {"file_id_or_path": "/Alpha/a.dat"},
        "/Alpha/a.dat",
    ),
    "list_children": ("list_children", {"parent_id_or_path": "/Alpha/a.dat"}, "/Alpha/a.dat"),
    "create_directory": ("create_directory", {"path": "/Alpha/newdir"}, "/Alpha"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(LOOKUP_TOOLS_BY_PATH))
async def test_a_path_lookup_is_never_said_to_have_rejected_an_id(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    tool, arguments, _ = LOOKUP_TOOLS_BY_PATH[case]
    httpx_mock.add_callback(_failing(lookup=_onedata(400, "badValueIdentifier")), is_reusable=True)

    text = await _error_text(server, tool, arguments)

    assert text.startswith("Onedata API request failed: POST /lookup-file-id/"), text
    assert "rejected" not in text


# Finding 4 (MAJOR): download_file's attributes read keeps the copy check's reading of an id.
@pytest.mark.asyncio
async def test_a_downloaded_id_that_names_nothing_is_not_called_not_an_id(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    def route(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == f"{API}/data/{FID}":
            return _onedata(400, "posix", "enoent")
        return _ok(request)

    httpx_mock.add_callback(route, is_reusable=True)

    text = await _error_text(server, "download_file", {"file_id_or_path": FID})

    assert text.startswith(
        f"This provider reports nothing at file id {_shown(FID)}: it may have been deleted. If "
        "it is not the id of the file you mean, copy that file's id exactly from the earlier "
        "answer, or give the path, /<space_name>/<path>. ["
    ), text
    assert "not a file id" not in text


# Finding 5 (MAJOR): what the requests carry, and the branches the first tests left out.


def _bodies(httpx_mock: HTTPXMock, method: str, path_start: str) -> list[Any]:
    return [
        json.loads(r.content)
        for r in httpx_mock.get_requests()
        if r.method == method and r.url.path.startswith(path_start)
    ]


QOS_BY = {
    "a whole path": ({"file_id_or_path": "/Alpha/a.dat"}, None),
    "a whole id": ({"file_id_or_path": FID}, None),
    "a relative path under the root": ({"file_id_or_path": "sub/a.dat"}, [ROOT]),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("given", list(QOS_BY))
async def test_a_qos_requirement_is_added_to_the_resolved_file_id(
    server: FastMCP, httpx_mock: HTTPXMock, given: str
) -> None:
    arguments, roots = QOS_BY[given]
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(
        server, "add_file_qos_requirement", {**arguments, "expression": "anyStorage"}, roots
    )

    assert _bodies(httpx_mock, "POST", f"{API}/qos_requirements") == [
        {"expression": "anyStorage", "replicasNum": 1, "fileId": FID}
    ]


MOVES = {
    "whole paths": ({"src_path": "/Alpha/a.dat", "dst_path": "/Alpha/b.dat"}, None, "Alpha/a.dat"),
    "both under the root": ({"src_path": "sub/a.dat", "dst_path": "sub/b.dat"}, [ROOT], None),
    "a long plain name under the root": (
        {"src_path": "quarterlyreportsarchive", "dst_path": "/Alpha/b.dat"},
        [ROOT],
        "Alpha/quarterlyreportsarchive",
    ),
    "the destination under the root": (
        {"src_path": "/Alpha/a.dat", "dst_path": "sub/b.dat"},
        [ROOT],
        "Alpha/a.dat",
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(MOVES))
async def test_the_move_names_the_resolved_source_and_destination(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    arguments, roots, source = MOVES[case]
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, "move_file", arguments, roots)

    (put,) = [r for r in httpx_mock.get_requests() if r.method == "PUT"]
    dst = arguments["dst_path"]
    dst = dst if dst.startswith("/") else f"/Alpha/{dst}"
    assert put.url.path == f"/cdmi{dst}"
    assert json.loads(put.content) == {"move": source or "Alpha/sub/a.dat"}
    assert _sent(httpx_mock)[-1] == ("POST", f"/lookup-file-id/{quote(dst, safe='')}")


@pytest.mark.asyncio
async def test_a_relative_destination_with_no_mcp_session_says_how_to_fix_the_call(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    with pytest.raises(Exception) as caught:
        await server.call_tool("move_file", {"src_path": "/Alpha/a.dat", "dst_path": "b.dat"})

    assert f"Paths must start with '/': use {FILE} (got 'b.dat')." in str(caught.value)
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_an_id_given_as_the_destination_is_refused(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    text = await _error_text(server, "move_file", {"src_path": "/Alpha/a.dat", "dst_path": FID})

    assert text == (
        f"dst_path must be a logical path starting with '/' (form: /<space>/<path>); got '{FID}'"
    )
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("roots", [None, [ROOT]], ids=["no roots offered", "a root mounted"])
async def test_a_long_plain_name_for_create_file_is_created_under_the_root(
    server: FastMCP, httpx_mock: HTTPXMock, roots: Any
) -> None:
    if roots is None:  # finding 2's other side: no id, so no root to resolve it under
        text = await _error_text(
            server, "create_file", {"path": "quarterlyreportsarchive", "content": "x"}
        )
        assert text == f"Paths must start with '/': use {FILE} (got 'quarterlyreportsarchive')."
        return
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(server, "create_file", {"path": "quarterlyreportsarchive", "content": "x"}, roots)

    assert _sent(httpx_mock) == [
        ("POST", "/lookup-file-id/%2FAlpha"),
        ("PUT", "/data/FID/path/quarterlyreportsarchive?create_parents=true"),
    ]


@pytest.mark.asyncio
async def test_create_parents_false_under_the_root_looks_up_the_parent(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(
        server,
        "create_file",
        {"path": "sub/a.dat", "content": "x", "create_parents": False},
        roots=[ROOT],
    )

    assert _sent(httpx_mock) == [
        ("POST", "/lookup-file-id/%2FAlpha%2Fsub"),
        ("POST", "/data/FID/children?name=a.dat&type=REG"),
    ]


BARE_VALUES = {
    "a bare name": (
        "a.dat",
        f"'a.dat'{GENERAL}",
    ),
    "empty": ("", "The file id or path is empty. Give a path, /<space_name>/<path>, or a file id."),
    "a dot": (
        ".",
        "'.' is not a file id or path. Give a path, /<space_name>/<path>, or a file id.",
    ),
    "two dots": (
        "..",
        "'..' is not a file id or path. Give a path, /<space_name>/<path>, or a file id.",
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("value", list(BARE_VALUES))
@pytest.mark.parametrize("tool", list(WITH_ROOTS))
async def test_a_value_left_as_given_by_an_empty_list_of_roots_is_refused_with_how_to_fix_it(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str, value: str
) -> None:
    """Row 14: roots=[] leaves the value as given, and the copy check refuses it."""
    arguments, _ = BY_ID_OR_PATH[tool]
    given, expected = BARE_VALUES[value]

    text = await _error_text(server, tool, arguments(given), roots=[])

    assert text == expected
    assert httpx_mock.get_requests() == []


UNSEEN = file_id("0cb444f249735948f20eaf93a2dfe54bch3e33", "s9")  # a space GET /spaces lacks


@pytest.mark.asyncio
async def test_a_listing_refused_for_an_id_of_a_space_the_token_does_not_see_says_so(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """Row 9 for a copied id, the space note included (`_space_of_id_unseen`)."""
    httpx_mock.add_callback(
        _failing(listing=_onedata(400, "spaceNotSupportedBy")), is_reusable=True
    )

    text = await _error_text(server, "list_files_recursively", {"parent_id_or_path": UNSEEN})

    assert text.startswith(
        f"This provider does not support the space of file id {_shown(UNSEEN)}, so it cannot "
        "list it here; the space may still exist. If it is not the id of the file you mean, copy "
        "that file's id exactly from the earlier answer, or give the path, /<space_name>/<path>. "
        "The space in the id is not one this token sees at this provider. Spaces this token sees "
        'at this provider: "Alpha". ['
    ), text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments", "path"),
    [
        ("list_files_recursively", {"parent_id_or_path": "/Alpha/d"}, "/Alpha/d"),
        ("query_by_metadata", {"space": "Alpha", "predicate": "k=v"}, "/Alpha"),
        ("query_by_metadata", {"space": "Alpha", "predicate": "k=v", "path": "/d"}, "/Alpha/d"),
    ],
    ids=["list_files_recursively", "query_by_metadata", "query_by_metadata, a subtree"],
)
async def test_a_listing_refused_for_a_paths_space_says_the_space_may_still_exist(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str, arguments: dict, path: str
) -> None:
    """Row 9 for a path: no copied-id advice, no id named."""
    httpx_mock.add_callback(
        _failing(listing=_onedata(400, "spaceNotSupportedBy")), is_reusable=True
    )

    text = await _error_text(server, tool, arguments)

    assert text.startswith(
        f"This provider does not support the space of path '{path}', so it cannot list it here; "
        'the space may still exist. Spaces this token sees at this provider: "Alpha". ['
    ), text
    assert "file id" not in text


DOWNLOAD_ID_ERRORS = {
    "403": (
        _onedata(403, "forbidden"),
        f"Not allowed to read the attributes of file id {_shown(UNSEEN)}: the token has no access "
        "to it. If it is not the id of the file you mean, copy that file's id exactly from the "
        "earlier answer, or give the path, /<space_name>/<path>. The space in the id is not one "
        "this token sees at this provider. [",
    ),
    "spaceNotSupportedBy": (
        _onedata(400, "spaceNotSupportedBy"),
        f"This provider does not support the space of file id {_shown(UNSEEN)}, so it cannot "
        "read the attributes of it here; the space may still exist. If it is not the id of the "
        "file you mean, copy that file's id exactly from the earlier answer, or give the path, "
        "/<space_name>/<path>. The space in the id is not one this token sees at this provider. "
        'Spaces this token sees at this provider: "Alpha". [',
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(DOWNLOAD_ID_ERRORS))
async def test_a_downloaded_id_refused_by_the_attributes_read_gets_the_copy_advice(
    server: FastMCP, httpx_mock: HTTPXMock, case: str
) -> None:
    """Finding 4: the attributes read takes the tool's copied_id, so a refusal of the id says
    what to do if it is not the file meant (M-50), as the copy check's tools do."""
    answer, expected = DOWNLOAD_ID_ERRORS[case]

    def route(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == f"{API}/data/{UNSEEN}":
            return answer
        return _ok(request)

    httpx_mock.add_callback(route, is_reusable=True)

    text = await _error_text(server, "download_file", {"file_id_or_path": UNSEEN})

    assert text.startswith(expected), text


# --- M-51: a file id put under a directory as a path ------------------------------------------
#
# FAi gives four file ids and the directory that holds them, and Qwen3-Coder joined them:
# `/<space>/<dir>/<file id>`. The lookup answered `Path "..." not found`, true but silent on the
# cause, and the model gave up on files it could read (findings log M-51). The hint comes only
# after the lookup, which is read-only, reports the path not found: a real file or directory whose
# name has an id's shape (which this server's own write tools can create, given an absolute path)
# resolves and is acted on as before (the external review of 2026-12-16, finding 1).

FID_OTHER = file_id("9d2b7e41c0a35f86e1b4d07c92a6f3e5ch4c21", "s0")  # another file's id, as a name
UNDER_DIR = f"/Alpha/logs-abc/{FID_OTHER}"
BROKEN_UNDER_DIR = f"/Alpha/logs-abc/{FID_OTHER[:90]}{FID_OTHER[92:]}"  # two digits dropped
PASS_IT_ALONE = (
    "is a file id, not a name: an id is not put under a directory. Pass the id by itself in "
    "place of the path, or give the real path, /<space_name>/<path>."
)


def _lookup_of(path: str) -> tuple[str, str]:
    return ("POST", "/lookup-file-id/" + quote(path, safe=""))


def _not_found_lookups(request: httpx.Request) -> httpx.Response:
    """A federation where no path resolves: the lookup answers a structured not-found."""
    if request.method == "POST" and request.url.path.startswith(f"{API}/lookup-file-id/"):
        return _onedata(400, "posix", "enoent")
    return _ok(request)


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", list(BY_ID_OR_PATH))
async def test_an_existing_entry_named_like_an_id_is_looked_up_and_acted_on(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    """Reads, writes and deletes act on what the path resolves to (FID), never on the id its
    name spells (FID_OTHER)."""
    httpx_mock.add_callback(_ok, is_reusable=True)
    arguments, after = BY_ID_OR_PATH[tool]

    await _call(server, tool, arguments(UNDER_DIR))

    assert _sent(httpx_mock) == [_lookup_of(UNDER_DIR)] * LOOKUPS_PER_PATH.get(tool, 1) + after
    acted_on = [r for r in httpx_mock.get_requests() if "/lookup-file-id/" not in r.url.path]
    assert FID_OTHER not in "".join(r.url.raw_path.decode() for r in acted_on)


@pytest.mark.asyncio
async def test_a_replication_of_an_existing_entry_named_like_an_id_is_scheduled(
    replication_server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_callback(_ok_with_transfers, is_reusable=True)

    await _call(
        replication_server,
        "schedule_file_replication",
        {"file_id_or_path": UNDER_DIR, "target_provider_id": TARGET},
    )

    assert _sent(httpx_mock) == [_lookup_of(UNDER_DIR), *REPLICATION_AFTER_LOOKUP]


@pytest.mark.asyncio
async def test_a_file_is_created_in_a_directory_named_like_an_id(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """create_file with create_parents false resolves the parent: one named like an id too."""
    httpx_mock.add_callback(_ok, is_reusable=True)

    await _call(
        server,
        "create_file",
        {"path": f"/Alpha/{FID_OTHER}/a.dat", "content": "x", "create_parents": False},
    )

    assert _sent(httpx_mock) == [
        _lookup_of(f"/Alpha/{FID_OTHER}"),
        ("POST", "/data/FID/children?name=a.dat&type=REG"),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", list(BY_ID_OR_PATH))
async def test_a_file_id_under_a_directory_that_names_nothing_gets_the_hint(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    httpx_mock.add_callback(_not_found_lookups, is_reusable=True)
    arguments, _ = BY_ID_OR_PATH[tool]

    text = await _error_text(server, tool, arguments(UNDER_DIR))

    assert text.startswith(f"Path \"{UNDER_DIR}\" not found. Its last part, '{FID_OTHER}', ")
    assert PASS_IT_ALONE in text
    assert _sent(httpx_mock) == [_lookup_of(UNDER_DIR)]


@pytest.mark.asyncio
async def test_a_replication_of_a_file_id_under_a_directory_that_names_nothing_gets_the_hint(
    replication_server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_callback(_not_found_lookups, is_reusable=True)

    text = await _error_text(
        replication_server,
        "schedule_file_replication",
        {"file_id_or_path": UNDER_DIR, "target_provider_id": TARGET},
    )

    assert PASS_IT_ALONE in text
    assert _sent(httpx_mock) == [_lookup_of(UNDER_DIR)]


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["get_file_attributes", "list_children"])
async def test_a_broken_copy_under_a_directory_that_names_nothing_looks_like_an_id(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str
) -> None:
    httpx_mock.add_callback(_not_found_lookups, is_reusable=True)
    arguments, _ = BY_ID_OR_PATH[tool]

    text = await _error_text(server, tool, arguments(BROKEN_UNDER_DIR))

    assert "looks like a file id, not a name" in text
    assert "Pass the id by itself in place of the path" in text


@pytest.mark.asyncio
async def test_a_trailing_slash_after_the_id_still_gets_the_hint(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_callback(_not_found_lookups, is_reusable=True)

    text = await _error_text(server, "list_children", {"parent_id_or_path": UNDER_DIR + "/"})

    assert PASS_IT_ALONE in text


# Ordinary names that name nothing keep the plain answer: an extension, a hyphen, too few hex
# digits, an MD5 sum; the space's root; and the root of the whole namespace, which has no last part.
ORDINARY_NAMES = [
    "00000000000000000000.log",
    "0000-0000-0000-0001.csv",
    "0000000000000001",
    "d41d8cd98f00b204e9800998ecf8427e",
    "a.dat",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ORDINARY_NAMES)
@pytest.mark.parametrize("tool", ["get_file_attributes", "list_children"])
async def test_an_ordinary_name_that_names_nothing_keeps_the_plain_answer(
    server: FastMCP, httpx_mock: HTTPXMock, tool: str, name: str
) -> None:
    httpx_mock.add_callback(_not_found_lookups, is_reusable=True)
    arguments, _ = BY_ID_OR_PATH[tool]
    path = f"/Alpha/logs-abc/{name}"

    text = await _error_text(server, tool, arguments(path))

    assert text == f'Path "{path}" not found'


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/", "/Alpha"])
async def test_a_path_with_no_id_shaped_last_part_keeps_the_plain_answer(
    httpx_mock: HTTPXMock, path: str
) -> None:
    httpx_mock.add_callback(_not_found_lookups, is_reusable=True)

    with pytest.raises(FileNotFoundError) as caught:
        await files_api.get_file_id(path, "list", accepts_id=True)

    assert str(caught.value) == f'Path "{path}" not found'


# A caller that takes a path only (`accepts_id` false: create_file's parent, query_by_metadata
# through list_files_recursively) is never told to pass an id; the hint names the path it looked
# up, the parent for create_file (the external review of 2026-12-16, finding 2).


@pytest.mark.asyncio
async def test_create_file_in_a_parent_named_like_an_id_that_names_nothing_names_the_parent(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_callback(_not_found_lookups, is_reusable=True)
    parent = f"/Alpha/{FID_OTHER}"

    text = await _error_text(
        server, "create_file", {"path": f"{parent}/a.dat", "content": "x", "create_parents": False}
    )

    assert text.startswith(
        f'Path "{parent}" not found, so this provider cannot create a file in it.'
    )
    assert f"Its last part, '{FID_OTHER}', is a file id, not a name" in text
    assert "give the real path" in text
    assert "Pass the id" not in text and "by itself" not in text
    assert _sent(httpx_mock) == [_lookup_of(parent)]


@pytest.mark.asyncio
async def test_a_path_only_listing_of_a_path_ending_in_an_id_never_says_pass_the_id(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_callback(_not_found_lookups, is_reusable=True)

    with pytest.raises(FileNotFoundError) as caught:
        await files_api.list_files_recursively(UNDER_DIR, limit=10, accepts_id=False)

    text = str(caught.value)
    assert f"Its last part, '{FID_OTHER}', is a file id, not a name" in text
    assert "Pass the id" not in text and "by itself" not in text


@pytest.mark.asyncio
async def test_query_by_metadata_under_a_subtree_ending_in_an_id_never_says_pass_the_id(
    server: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_callback(_not_found_lookups, is_reusable=True)

    text = await _error_text(
        server,
        "query_by_metadata",
        {"space": "Alpha", "predicate": "k=v", "path": f"logs-abc/{FID_OTHER}"},
    )

    assert "is a file id, not a name" in text
    assert "Pass the id" not in text and "by itself" not in text
