"""What the server remembers of a client session, and of which one (design/42).

The session is the MCP session object that a call came in on: one per connection. Two clients of
one server never share a memory, a server without sessions remembers nothing, whatever id a client
sends, and a call made outside an MCP request has no memory unless its host gives it one.
"""

from __future__ import annotations

import asyncio
import gc
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

import pytest
from fastmcp import Client, Context, FastMCP
from fastmcp.client.transports import StreamableHttpTransport

from onedata_mcp import session_memory as sm
from onedata_mcp.session_memory import KEPT_S, MAX_KEPT, SessionMemory, session_memory


@pytest.fixture
def app() -> FastMCP:
    mcp = FastMCP(name="counts-calls")

    @mcp.tool
    async def count(ctx: Context) -> int:
        """The calls this session has made, 0 when there is no session to tell."""
        memory = session_memory(ctx)
        if memory is None:
            return 0
        calls = (memory.get("n", "calls", 0.0) or 0) + 1
        memory.put("n", "calls", calls, 0.0)
        return calls

    return mcp


async def _counts(client: Client, n: int = 2) -> list[int]:
    return [(await client.call_tool("count")).data for _ in range(n)]


@asynccontextmanager
async def _served(app: FastMCP, *, stateless: bool) -> AsyncIterator[str]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = asyncio.create_task(
        app.run_http_async(
            host="127.0.0.1",
            port=port,
            stateless_http=stateless,
            show_banner=False,
            log_level="critical",
        )
    )
    try:
        for _ in range(100):
            with suppress(OSError):
                _, writer = await asyncio.open_connection("127.0.0.1", port)
                writer.close()
                break
            await asyncio.sleep(0.05)
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        server.cancel()
        with suppress(BaseException):
            await server


@pytest.mark.asyncio
async def test_two_clients_of_one_server_never_share_a_memory(app: FastMCP) -> None:
    async with Client(app) as one, Client(app) as two:
        assert await _counts(one) == [1, 2]
        assert await _counts(two) == [1, 2]
        assert await _counts(one, 1) == [3]


@pytest.mark.asyncio
async def test_over_http_each_connection_is_a_session_of_its_own(app: FastMCP) -> None:
    async with _served(app, stateless=False) as url, Client(url) as one, Client(url) as two:
        assert await _counts(one) == [1, 2]
        assert await _counts(two) == [1, 2]


@pytest.mark.asyncio
async def test_a_server_without_sessions_remembers_nothing_whatever_id_a_client_sends(
    app: FastMCP,
) -> None:
    """FastMCP's own `ctx.session_id` would be the header a client sends, the same for any two that
    choose it. The object is new for every request and no client opened it, so there is no memory at
    all, and an answer never takes one call's time for all that was waited."""
    async with _served(app, stateless=True) as url:
        chosen = StreamableHttpTransport(url, headers={"mcp-session-id": "mine"})
        async with Client(url) as plain, Client(chosen) as choosing:
            assert await _counts(plain) == [0, 0]
            assert await _counts(choosing) == [0, 0]


@pytest.mark.asyncio
async def test_outside_an_mcp_request_there_is_no_memory_but_the_host_s(app: FastMCP) -> None:
    async def bare() -> int:
        return (await app.call_tool("count", {})).structured_content["result"]

    assert [await bare(), await bare()] == [0, 0]
    assert session_memory(None) is None
    token = sm.SESSION_MEMORY.set(SessionMemory())
    try:
        assert [await bare(), await bare()] == [1, 2]
    finally:
        sm.SESSION_MEMORY.reset(token)
    assert await bare() == 0


@pytest.mark.asyncio
async def test_what_is_remembered_goes_with_the_session(app: FastMCP) -> None:
    before = len(sm._of_session)
    async with Client(app) as client:
        await _counts(client)
        assert len(sm._of_session) == before + 1
    gc.collect()
    assert len(sm._of_session) <= before


def test_a_value_is_kept_for_a_while_after_it_was_put() -> None:
    memory = SessionMemory()
    memory.put("k", "a", 1, 100.0)
    assert memory.get("k", "a", 100.0 + KEPT_S) == 1
    assert memory.get("k", "a", 100.1 + KEPT_S) is None
    memory.put("k", "a", 2, 100.0 + KEPT_S)  # put again: kept from then
    assert memory.get("k", "a", 100.0 + 2 * KEPT_S) == 2
    assert memory.get("another kind", "a", 100.0) is None


def test_each_kind_is_bounded_apart_and_its_oldest_goes_first() -> None:
    memory = SessionMemory()
    memory.put("made", "file", 1, 0.0)
    for i in range(MAX_KEPT):
        memory.put("read", i, i, 0.0)
    memory.put("read", 0, "again", 1.0)
    memory.put("read", "one more", 1, 1.0)
    assert memory.get("read", 1, 1.0) is None and memory.get("read", 0, 1.0) == "again"
    assert len(memory._kept["read"]) == MAX_KEPT
    assert memory.get("made", "file", 1.0) == 1  # however much was read
    memory.put("read", "later", 1, 2.0 + KEPT_S)  # what is past its time goes at the next put
    assert list(memory._kept["read"]) == ["later"]
