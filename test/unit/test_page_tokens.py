"""A page token that a model miscopied (M-199, design/62).

48 stored calls sent back a token that was not one given: 1 to 16 characters off, or cut to its
first half. Onedata took 14 of them as they were, answered `list_children`'s others with a 500, and
`list_files_recursively`'s with `400 einval`, passed on with no next step. The server knows what it
gave in the session.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx
import pytest
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pytest_httpx import HTTPXMock

from benchmark.k2val.app import build_app
from benchmark.k2val.recording import RecordingApp
from onedata_mcp import page_tokens
from onedata_mcp.api.files import failed_on_token
from onedata_mcp.page_tokens import MOST_KEPT, Listing
from onedata_mcp.session_memory import KEPT_S, SessionMemory
from onedata_mcp.tool_maturity import ALL_KNOWN
from test.unit.k2val.fakefed import LOCAL_HOST, ZONE_HOST
from test.unit.k2val.whole_ids import SPACE, whole_id_of
from test.unit.named import unnamed

HERE = Listing("list_children", "token", "sp/d", None)
# as 25.0 writes them: long, and nearly the same from page to page
ONE = "g2gEZAAQcGFnaW5hdGlvbl90b2tlbmgDZAAKbGlzdF9pbmRleG0AAAAMYWNxXzAwMTAuZGF0bQAAACY5ZTFh" * 2
TWO = ONE.replace("AwMTAuZG", "AwMjAuZG")


def _given(*tokens: str, listing: Listing = HERE) -> SessionMemory:
    memory = SessionMemory()
    for token in tokens:
        listing.answered(memory, {"nextPageToken": token})
    return memory


def _changed(token: str, *at: int) -> str:
    return "".join("#" if i in at else c for i, c in enumerate(token))


# --- which token is sent --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("copied", "how"),
    [
        (_changed(ONE, 100), "1 character differs"),
        (_changed(ONE, 100, 120, 121), "3 characters differ"),
        (ONE[:90] + ONE[98:], "8 characters differ"),  # Ministral's
        (ONE[:72], "only its first 72 characters came"),  # Granite's, 27 times
        (_changed(ONE, 30)[:72], "only its first 72 characters came"),
    ],
)
def test_a_miscopied_token_is_the_one_given(copied: str, how: str) -> None:
    token, said = HERE.token(_given(ONE), copied)
    assert token == ONE
    assert said == (
        f"token was not copied exactly as nextPageToken gave it: {how}. The token that the last "
        "page of this listing gave was used."
    )


@pytest.mark.parametrize("copied", [ONE, TWO, None])
def test_a_token_that_was_given_is_sent_as_it_is(copied: str | None) -> None:
    assert HERE.token(_given(ONE, TWO), copied) == (copied, None)


def test_the_last_one_given_is_meant_where_no_earlier_one_is_closer() -> None:
    memory = _given(ONE, TWO)
    assert HERE.token(memory, _changed(TWO, 5))[0] == TWO
    earlier = _changed(ONE, 5)  # a slip in a copy of the first page's: not guessed
    assert HERE.token(memory, earlier) == (earlier, None)


@pytest.mark.parametrize("copied", ["tok-2", "null", ONE[:39], "x" * len(ONE), ONE[::-1]])
def test_anything_else_is_sent_as_it_is(copied: str) -> None:
    assert HERE.token(_given(ONE), copied) == (copied, None)


@pytest.mark.parametrize(
    "other",
    [
        Listing("list_children", "token", "sp/e", None),  # another directory
        Listing("list_children", "token", "sp/d", "files"),  # other entries of it
        Listing("list_files_recursively", "token", "sp/d", None),
    ],
)
def test_a_call_that_lists_something_else_gets_its_token_as_it_came(other: Listing) -> None:
    copied = _changed(ONE, 5)
    assert other.token(_given(ONE), copied) == (copied, None)
    assert HERE.token(None, copied) == (copied, None)


def test_with_two_listings_open_no_token_is_replaced() -> None:
    """Of two directories read side by side, or by two agents on one connection."""
    there, memory = Listing("list_children", "token", "sp/e", None), _given(ONE)
    there.answered(memory, {"nextPageToken": TWO})
    for listing, token in ((HERE, ONE), (there, TWO)):
        copied = _changed(token, 5)
        assert listing.token(memory, copied) == (copied, None)
        assert listing.token(memory, token) == (token, None)
    there.answered(memory, {"isLast": True})  # its last page: one is open again
    assert HERE.token(memory, _changed(ONE, 5))[0] == ONE


def test_a_listing_of_another_tool_does_not_stand_in_the_way() -> None:
    memory = _given(ONE)
    Listing("list_space_transfers", "page_token", "s").answered(memory, {"nextPageToken": TWO})
    assert HERE.token(memory, _changed(ONE, 5))[0] == ONE


def test_a_page_read_again_on_purpose_is_that_page() -> None:
    """An earlier token, exactly as it was given, also after the listing has ended."""
    memory = _given(ONE, TWO)
    assert HERE.token(memory, ONE) == (ONE, None)
    HERE.answered(memory, {"isLast": True})
    assert HERE.token(memory, ONE) == (ONE, None)
    assert HERE.token(memory, _changed(TWO, 5)) == (_changed(TWO, 5), None)  # nothing is open


def test_tokens_are_kept_for_ten_minutes_and_not_without_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = [1000.0]
    monkeypatch.setattr(page_tokens, "_monotonic", lambda: now[0])
    memory = _given(*[f"{ONE}{n:04}" for n in range(MOST_KEPT + 5)])
    kept = memory.get("page tokens", "list_children", now[0])
    assert len(kept[HERE.key][0]) == MOST_KEPT
    for n in range(MOST_KEPT + 5):
        Listing("list_children", "token", f"sp/{n}").answered(memory, {"nextPageToken": ONE})
    assert len(memory.get("page tokens", "list_children", now[0])) == MOST_KEPT

    memory = _given(ONE)
    now[0] += KEPT_S + 1
    assert HERE.token(memory, _changed(ONE, 5))[1] is None


# --- through the tools ----------------------------------------------------------------------------


class Provider:
    """Two pages of each listing. A token that is not the one it gave draws `refusal`."""

    def __init__(self, refusal: httpx.Response) -> None:
        self.refusal = refusal
        self.tokens: list[str | None] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/v3/oneprovider")
        if path.startswith("/lookup-file-id/"):
            return httpx.Response(200, json={"fileId": whole_id_of("dir1")})
        if path == "/spaces":
            return httpx.Response(200, json=[{"spaceId": SPACE, "name": "sp"}])
        body = json.loads(request.content or b"{}")
        token = body.get("token") or request.url.params.get("page_token")
        self.tokens.append(token)
        if token not in (None, ONE):
            return self.refusal
        following = None if token else ONE
        key, entry = "files", {"path": "a.txt", "name": "a.txt", "type": "REG"}
        if path.endswith("/children"):
            key = "children"
        elif path.endswith("/transfers"):
            return httpx.Response(200, json={"transfers": ["t"], "nextPageToken": following})
        listed = {key: [entry], "isLast": token is not None, "nextPageToken": following}
        return httpx.Response(200, json=listed)


LISTINGS = [
    ("list_children", {"parent_id_or_path": "/sp/d"}, "token"),
    ("list_files_recursively", {"parent_id_or_path": "/sp/d"}, "token"),
    ("list_space_transfers", {"space_id": SPACE, "state": "ended"}, "page_token"),
]
EINVAL = {"error": {"id": "posix", "details": {"errno": "einval"}, "description": "einval"}}


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.CRITICAL, logger="fastmcp")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", ZONE_HOST)
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture(scope="module")
def app() -> FastMCP:
    return build_app()


def _client(app: FastMCP) -> RecordingApp:
    return RecordingApp(app, allowed=frozenset(ALL_KNOWN))


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "arguments", "field"), LISTINGS)
async def test_the_next_page_comes_though_its_token_was_miscopied(
    app: FastMCP, httpx_mock: HTTPXMock, tool: str, arguments: dict[str, Any], field: str
) -> None:
    provider = Provider(httpx.Response(400, json=EINVAL))
    httpx_mock.add_callback(provider, is_reusable=True)
    client = _client(app)

    first = (await client.call_tool(tool, arguments)).structured_content
    assert first["nextPageToken"] == ONE and "read_as" not in first
    copied = {**arguments, field: _changed(ONE, 60)}
    second = (await client.call_tool(tool, copied)).structured_content

    assert provider.tokens == [None, ONE]
    assert second["read_as"].startswith(
        f"{field} was not copied exactly as nextPageToken gave it: 1 character differs."
    )
    exact = (await client.call_tool(tool, {**arguments, field: ONE})).structured_content
    assert "read_as" not in exact


SHOWN_OTHERWISE = [  # the first page, and the next one
    ("list_children", {"attributes": ["name"]}, {}),
    ("list_children", {}, {"attributes": ["name", "size"], "limit": 50}),
    ("list_files_recursively", {"attributes": ["name"]}, {}),  # both trials' own (M-206)
    ("list_files_recursively", {"limit": 5}, {"limit": 100}),
    ("list_space_transfers", {"limit": 5}, {}),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "first", "then"), SHOWN_OTHERWISE)
async def test_a_page_that_shows_more_or_less_is_of_the_same_listing(
    app: FastMCP, httpx_mock: HTTPXMock, tool: str, first: dict[str, Any], then: dict[str, Any]
) -> None:
    """What is shown of the entries, and how many of them, may change from page to page: a token
    miscopied then is still put right, and the first page asked for once more, in the second's way,
    opens no second listing."""
    provider = Provider(httpx.Response(400, json=EINVAL))
    httpx_mock.add_callback(provider, is_reusable=True)
    arguments, field = next((a, f) for name, a, f in LISTINGS if name == tool)
    client = _client(app)

    await client.call_tool(tool, {**arguments, **first})
    copied = {**arguments, **then, field: _changed(ONE, *range(60, 68))}
    second = (await client.call_tool(tool, copied)).structured_content
    assert second["read_as"].startswith(f"{field} was not copied exactly")
    assert "8 characters differ" in second["read_as"]

    await client.call_tool(tool, {**arguments, **then})
    for shown in (first, then):
        again = await client.call_tool(tool, {**arguments, **shown, field: ONE})
        assert "read_as" not in again.structured_content  # a given token, asked for on purpose
    assert provider.tokens == [None, ONE, None, ONE, ONE]


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "arguments", "field"), LISTINGS)
@pytest.mark.parametrize("status", [400, 500])
async def test_without_the_token_in_memory_the_refusal_says_what_to_do(
    app: FastMCP,
    httpx_mock: HTTPXMock,
    tool: str,
    arguments: dict[str, Any],
    field: str,
    status: int,
) -> None:
    if (tool, status) == ("list_children", 400):
        pytest.skip("25.0 answers that listing's with a 500 (M-110)")
    httpx_mock.add_callback(Provider(httpx.Response(status, json=EINVAL)), is_reusable=True)
    client = _client(app)
    with pytest.raises(ToolError) as refused:
        await client.call_tool(tool, {**arguments, "limit": 10, field: _changed(ONE, 60)})
    most = 1000 if tool == "list_space_transfers" else 100  # what its `limit` allows
    hint = failed_on_token(10, most)
    own = str(refused.value).removeprefix(f"Error calling tool '{tool}': ")
    assert unnamed(own, arguments).startswith(f"{hint} [")
    # the way on that it names, which needs no token, is one that every one of these tools takes
    assert f"make the same call without it and with limit={most}:" in hint
    largest = {**arguments, "limit": most}
    assert (await client.call_tool(tool, largest)).structured_content
    # no page is larger than that one
    with pytest.raises(ToolError, match="or left out to start again") as refused:
        await _client(app).call_tool(tool, {**largest, field: _changed(ONE, 60)})
    assert "limit=" not in str(refused.value)


@pytest.mark.asyncio
async def test_a_refusal_without_a_token_is_no_token_s(app: FastMCP, httpx_mock: HTTPXMock) -> None:
    def provider(request: httpx.Request) -> httpx.Response:
        if "lookup" in request.url.path:
            return httpx.Response(200, json={"fileId": whole_id_of("dir1")})
        return httpx.Response(400, json=EINVAL)

    httpx_mock.add_callback(provider, is_reusable=True)
    with pytest.raises(ToolError) as refused:
        await _client(app).call_tool("list_files_recursively", {"parent_id_or_path": "/sp/d"})
    assert "page token" not in str(refused.value)


@pytest.mark.asyncio
async def test_the_listings_publish_what_they_did(app: FastMCP) -> None:
    tools = {t.name: t for t in await app.list_tools()}
    assert sorted(tools["list_space_transfers"].parameters["properties"]) == [
        "file",
        "limit",
        "page_token",
        "space_id",
        "state",
    ]
