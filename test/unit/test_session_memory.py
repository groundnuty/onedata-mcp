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


# --- the settings (design/70) ---------------------------------------------------------------------

TOLD, GUARD, PERMIT = "told", sm.Guard("a refusal rests on it"), sm.Permit("lets a call through")
STEP = sm.Step("was asked for and done")


@pytest.mark.parametrize(
    ("given", "seconds"),
    [
        (None, None),
        ("", None),
        ("1m", 60.0),
        (" 4H ", 14400.0),
        ("session", float("inf")),
        ("off", 0.0),
    ],
)
def test_how_long_is_read(given: str | None, seconds: float | None) -> None:
    env = {} if given is None else {sm.MEMORY_ENV: given}
    assert sm.settings(env) == sm.Settings(seconds, None)


@pytest.mark.parametrize("given", ["10", "0m", "1d", "1.5h", "-1m", "forever", "1000000m"])
def test_a_time_that_cannot_be_read_stops_the_server(given: str) -> None:
    with pytest.raises(ValueError, match="ONEDATA_MCP_MEMORY must be minutes or hours"):
        sm.settings({sm.MEMORY_ENV: given})


@pytest.mark.parametrize("given", ["0", "100001", "many", "-5", "1e3"])
def test_a_number_of_things_that_cannot_be_read_stops_the_server(given: str) -> None:
    with pytest.raises(ValueError, match="ONEDATA_MCP_MEMORY_ITEMS must be a number"):
        sm.settings({sm.ITEMS_ENV: given})


def test_the_settings_are_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(sm.MEMORY_ENV, "2h")
    monkeypatch.setenv(sm.ITEMS_ENV, "5000")
    assert SessionMemory().settings == sm.Settings(7200.0, 5000)


@pytest.mark.parametrize("seconds", [None, 0.0, 60.0, 7200.0, float("inf")])
def test_no_setting_shortens_a_guard_or_lengthens_a_permit(seconds: float | None) -> None:
    memory = SessionMemory(sm.Settings(seconds, None))
    for kind in (GUARD, PERMIT, STEP):
        memory.put(kind, "a", 1, 0.0)
    assert memory.get(GUARD, "a", KEPT_S) == 1
    longer = seconds is not None and seconds > KEPT_S
    assert (memory.get(GUARD, "a", KEPT_S + 1) == 1) == longer
    for kind, at_most in ((PERMIT, sm.PERMIT_S), (STEP, KEPT_S)):
        kept_s = min(seconds or at_most, at_most)  # `off` answers the server's questions too
        assert memory.get(kind, "a", kept_s) == 1
        assert memory.get(kind, "a", kept_s + 1) is None
        assert memory.live(kind, kept_s + 1) == []


@pytest.mark.parametrize("seconds", [0.0, 60.0, 7200.0, float("inf")])
def test_what_is_only_told_is_kept_as_set(seconds: float) -> None:
    memory = SessionMemory(sm.Settings(seconds, None))
    memory.put(TOLD, "a", 1, 100.0)
    for after in (0.0, 61.0, 7201.0, 1_000_000.0):
        assert (memory.get(TOLD, "a", 100.0 + after) == 1) == (seconds > 0 and after <= seconds)


def test_a_use_may_ask_for_less_than_is_kept() -> None:
    memory = SessionMemory(sm.Settings(float("inf"), None))
    memory.put(TOLD, "a", 1, 0.0)
    assert memory.get(TOLD, "a", KEPT_S, within=KEPT_S) == 1
    assert memory.get(TOLD, "a", KEPT_S + 1, within=KEPT_S) is None


def test_fewer_things_than_by_default_takes_nothing_from_a_guard() -> None:
    memory = SessionMemory(sm.Settings(None, 2))
    memory.begin(0.0)
    for i in range(MAX_KEPT):
        memory.put(TOLD, i, i, 1.0)
        memory.put(GUARD, i, i, 1.0)
        memory.put(PERMIT, i, i, 1.0)
    assert memory.get(TOLD, MAX_KEPT - 3, 1.0) is None
    assert memory.get(TOLD, MAX_KEPT - 2, 1.0) == MAX_KEPT - 2
    assert memory.get(GUARD, 0, 1.0) == 0
    # nor from a permit: with two agents on one connection a small number would let neither through
    assert memory.get(PERMIT, 0, 1.0) == 0
    assert memory.whole(2.0)  # what was dropped, no guard is made of


def test_more_things_than_by_default_are_kept_of_all_but_a_permit() -> None:
    memory = SessionMemory(sm.Settings(None, MAX_KEPT + 2))
    memory.begin(0.0)
    for i in range(MAX_KEPT + 2):
        for kind in (TOLD, GUARD, PERMIT):
            memory.put(kind, i, i, 1.0)
    assert memory.get(TOLD, 0, 1.0) == 0 and memory.get(GUARD, 0, 1.0) == 0
    assert memory.get(PERMIT, 1, 1.0) is None and memory.get(PERMIT, 2, 1.0) == 2
    assert memory.whole(2.0)  # a permit that went leaves nothing unsaid
    memory.put(GUARD, "one more", 1, 1.0)
    assert not memory.whole(2.0)


@pytest.mark.parametrize(
    ("seconds", "guards_until", "told_until"),
    [
        (None, KEPT_S, KEPT_S),
        (0.0, KEPT_S, None),
        (60.0, KEPT_S, 60.0),
        (7200.0, 7200.0, 7200.0),
    ],
)
def test_how_long_a_session_is_whole(
    seconds: float | None, guards_until: float, told_until: float | None
) -> None:
    memory = SessionMemory(sm.Settings(seconds, None))
    memory.begin(100.0)
    assert memory.whole(100.0 + guards_until) and not memory.whole(100.5 + guards_until)
    if told_until is None:
        assert not memory.whole(100.0, told=True)
    else:
        assert memory.whole(100.0 + told_until, told=True)
        assert not memory.whole(100.5 + told_until, told=True)


def test_a_session_kept_for_as_long_as_it_lasts_stays_whole() -> None:
    memory = SessionMemory(sm.Settings(float("inf"), None))
    memory.begin(100.0)
    assert memory.whole(1e9) and memory.whole(1e9, told=True)


@pytest.mark.parametrize("set_to", ["off", "1m", "session"])
def test_the_kinds_of_the_server_are_marked(set_to: str) -> None:
    """What a refusal rests on is a Guard, what lets a refused call through is a Permit: so no
    setting makes the server give up a refusal sooner, or let a call through later, than by
    default."""
    from onedata_mcp.api import files, named_sites, qos, readiness, trash

    for kind in (files._AIMED, files.IN_THE_WAY, trash.SAID_NOTHING, readiness._CALLS):
        assert isinstance(kind, sm.Guard), kind
    for kind in (named_sites._ASKED, files.DELETE_ASKED):
        assert isinstance(kind, sm.Permit) and kind.at_most == sm.PERMIT_S == 60, kind
    assert isinstance(qos._ADDED, sm.Step) and qos._ADDED.at_most == KEPT_S
    memory = SessionMemory(sm.settings({sm.MEMORY_ENV: set_to}))
    memory.put(files.IN_THE_WAY, "f", ("copy", 0.0), 0.0)
    memory.put(named_sites._ASKED, "f", True, 0.0)
    assert memory.get(files.IN_THE_WAY, "f", KEPT_S) == ("copy", 0.0)
    assert memory.get(named_sites._ASKED, "f", KEPT_S + 1) is None


def test_the_server_refuses_to_start_on_a_setting_it_cannot_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from onedata_mcp import main

    monkeypatch.setenv(sm.MEMORY_ENV, "a while")
    with pytest.raises(ValueError, match="ONEDATA_MCP_MEMORY"):
        main._create_onedata_mcp_server()
