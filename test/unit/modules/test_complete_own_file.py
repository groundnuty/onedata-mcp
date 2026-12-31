"""create_file again, for a file that the same session has just made (M-130, design/42).

Qwen3.6, Qwen4 and Bielik saw from the answer that their copy had lost its last newline, sent the
whole content again and got "already exists". The second write now adds what is missing, and only
that: the file must be one that this session made at this path, and all that it holds now must be
the beginning of the content sent. Nothing is ever written over, whoever makes the call: one
connection can serve several callers, and a first form of this, which replaced the content, let one
of them overwrite another's file and could leave a file empty for good (the external review).

All of it is behind the gate CompleteOwnFile (design/49), which is on in this file but for its last
section. With the gate off, the default, a second write is refused, whoever wrote the file.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from urllib.parse import unquote

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val.recording import RecordingApp
from onedata_mcp.api import files as api
from onedata_mcp.modules import files as files_module
from onedata_mcp.session_memory import KEPT_S
from onedata_mcp.small_model_gates import GATES_ENV

ROOT = "/api/v3/oneprovider"
PATH = "/space/archive/data.csv"
SHORT, WHOLE = "id,value\n1,42\n2,13", "id,value\n1,42\n2,13\n"  # 18 and 19 bytes, PPAM's A4
REFUSED = f"File {PATH} already exists"
GATE = ("CompleteOwnFile",)  # for the panel's in-process host, which gives each model its own


COMPLETED = (
    "The file held the first 18 bytes of this content, which you wrote earlier; the last 1 byte "
    "was added."
)


def error(status: int, errno: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"id": "posix", "details": {"errno": errno}}})


class Provider:
    """Files by path, each with its id, bytes and metadata; `PUT content` writes at its offset."""

    def __init__(self) -> None:
        self.files: dict[str, dict] = {}
        self.made = 0
        self.here: set[str] = set()
        self.log: list[str] = []
        # what a `PUT content` does instead of succeeding: given the file and the bytes sent
        self.on_put: Callable[[dict, bytes], httpx.Response] | None = None
        self.hold: asyncio.Event | None = None  # a `PUT content` waits for it before it writes
        self.on_read: Callable[[dict], httpx.Response | None] = lambda f: None

    def make(self, path: str, data: bytes, here: bool = False) -> dict:
        self.made += 1
        self.files[path] = {"id": f"f{self.made}", "data": data, "meta": {}}
        if here:  # written through this provider, which then holds it whole
            self.here.add(f"f{self.made}")
        return self.files[path]

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        raw = request.url.raw_path.decode().split("?")[0][len(ROOT) :]
        self.log.append(f"{request.method} {raw}")
        await asyncio.sleep(0)
        if m := re.fullmatch(r"/lookup-file-id/(.+)", raw):
            path = unquote(m[1])
            if path in self.files:
                return httpx.Response(200, json={"fileId": self.files[path]["id"]})
            if path == "/space" or any(p.startswith(path + "/") for p in (*self.files, PATH)):
                return httpx.Response(200, json={"fileId": f"dir:{path}".replace("/", "|")})
            return error(400, "enoent")
        if m := re.fullmatch(r"/data/([^/]+)/path/(.+)", raw):
            return self._create(f"/space/{unquote(m[2])}", request.content)
        if m := re.fullmatch(r"/data/([^/]+)/children", raw):
            parent = unquote(m[1]).removeprefix("dir:").replace("|", "/")
            return self._create(f"{parent}/{request.url.params['name']}", request.content)
        m = re.fullmatch(r"/data/([^/]+)(/content|/metadata/json)?", raw)
        assert m, raw
        f = next((f for f in self.files.values() if f["id"] == unquote(m[1])), None)
        if f is None:
            return error(400, "enoent")
        if m[2] == "/metadata/json":
            if request.method == "PUT":
                f["meta"] = json.loads(request.content)
                return httpx.Response(204)
            return httpx.Response(200, json=f["meta"])
        if m[2] is None:
            attributes = {"type": "REG", "size": len(f["data"])}
            attributes["isFullyReplicatedLocally"] = f["id"] in self.here
            return httpx.Response(200, json=attributes)
        if request.method == "GET":
            return self.on_read(f) or httpx.Response(200, content=f["data"])
        offset = int(request.url.params["offset"])  # without one Onedata empties the file first
        if self.hold is not None:
            await self.hold.wait()
        if self.on_put:
            return self.on_put(f, request.content)
        end = offset + len(request.content)
        f["data"] = f["data"][:offset] + request.content + f["data"][end:]
        return httpx.Response(204)

    def _create(self, path: str, data: bytes) -> httpx.Response:
        if path in self.files:
            return error(400, "eexist")
        return httpx.Response(201, json={"fileId": self.make(path, data, here=True)["id"]})

    @property
    def writes(self) -> int:
        return sum(1 for line in self.log if re.fullmatch(r"PUT /data/f\d+/content", line))


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(api, "_monotonic", clock)
    return clock


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.setattr(api, "COPY_SETTLE_S", 0)
    monkeypatch.setenv(GATES_ENV, "CompleteOwnFile=true")


@pytest.fixture
def provider(httpx_mock: HTTPXMock) -> Provider:
    fake = Provider()
    httpx_mock.add_callback(fake, is_reusable=True, is_optional=True)
    return fake


@pytest.fixture
def mcp() -> FastMCP:
    mcp = FastMCP(name="onedata-mcp-test")
    files_module.register_module(mcp)
    return mcp


async def create(client: Client, content: str, path: str = PATH, **extra: object):
    """The tool's answer, or its error's text. Of a refusal because the path exists only that is
    kept: whose file it is said to be is `test_file_in_the_way.py`'s."""
    result = await client.call_tool(
        "create_file", {"path": path, "content": content, **extra}, raise_on_error=False
    )
    if result.is_error:
        text = result.content[0].text.removeprefix("Error calling tool 'create_file': ")
        exists = f"File {path} already exists"
        return exists if text.startswith(f"{exists},") else text
    answer = dict(result.structured_content)
    assert answer.pop("file") == path  # M-243; what else is answered is this file's subject
    return answer


# --- the second write ----------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", [{}, {"create_parents": False}])
async def test_the_missing_end_is_added_to_what_the_session_wrote(
    provider: Provider, mcp: FastMCP, extra: dict
) -> None:
    async with Client(mcp) as client:
        first = await create(client, SHORT, **extra)
        second = await create(client, WHOLE, **extra)
        third = await create(client, WHOLE + "3,14\n", **extra)

    assert first == {"fileId": "f1", "size_bytes": 18, "ends_with_newline": False}
    assert second == {
        "fileId": "f1",
        "size_bytes": 19,
        "ends_with_newline": True,
        "completed": COMPLETED,
    }
    assert list(second)[-1] == "completed"
    assert third["completed"] == (
        "The file held the first 19 bytes of this content, which you wrote earlier; the last 5 "
        "bytes were added."
    )
    assert provider.files[PATH]["data"] == (WHOLE + "3,14\n").encode() and provider.made == 1


@pytest.mark.asyncio
async def test_only_the_missing_bytes_are_sent_with_their_offset(
    provider: Provider, mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    async with Client(mcp) as client:
        await create(client, "zażółć")
        await create(client, "zażółć gęślą")
    (write,) = [
        r
        for r in httpx_mock.get_requests()
        if r.url.path.endswith("f1/content") and r.method == "PUT"
    ]
    assert write.content == " gęślą".encode()
    assert dict(write.url.params) == {"offset": str(len("zażółć".encode()))}  # bytes
    assert write.extensions["timeout"]["read"] == api.COMPLETE_TIMEOUT_S


@pytest.mark.asyncio
async def test_a_file_made_empty_is_filled(provider: Provider, mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        await create(client, "")
        filled = await create(client, WHOLE)
    assert filled["completed"] == (
        "The file, which you made earlier, was empty; this content's 19 bytes were added."
    )
    assert provider.files[PATH]["data"] == WHOLE.encode()


@pytest.mark.asyncio
async def test_the_same_call_again_is_answered_and_nothing_is_written(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        first = await create(client, WHOLE)
        assert await create(client, WHOLE) == first
    assert provider.writes == 0


@pytest.mark.asyncio
async def test_the_file_keeps_its_id_and_the_metadata_set_on_it_in_between(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
        await client.call_tool(
            "set_file_metadata",
            {"file_id_or_path": PATH, "metadata_type": "json", "metadata": '{"status": "raw"}'},
        )
        assert (await create(client, WHOLE))["fileId"] == "f1"
    assert provider.files[PATH] == {"id": "f1", "data": WHOLE.encode(), "meta": {"status": "raw"}}


@pytest.mark.asyncio
async def test_a_first_write_asks_as_before(provider: Provider, mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
    assert provider.log[0] == "POST /lookup-file-id/%2Fspace" and len(provider.log) == 2
    assert provider.log[1].endswith("/path/archive/data.csv")


# --- nothing that is there is written over -------------------------------------------------------


@pytest.mark.asyncio
async def test_two_callers_of_one_connection_cannot_overwrite_each_other(
    provider: Provider, mcp: FastMCP
) -> None:
    """Agents side by side, or a proxy that shares its upstream session: one session to the
    server. The second is refused, and the first one's bytes are intact."""
    async with Client(mcp) as client:
        await create(client, "agent one's results\n")
        for other in ("agent two's results\n", "agent", "", "Agent one's results\nand more\n"):
            assert await create(client, other, PATH) == REFUSED
    assert provider.files[PATH]["data"] == b"agent one's results\n" and provider.writes == 0


def _changed(p: Provider) -> None:
    p.files[PATH]["data"] = b"somebody else's"


def _changed_same_size(p: Provider) -> None:
    p.files[PATH]["data"] = SHORT.replace("42", "43").encode()


def _grown(p: Provider) -> None:
    p.files[PATH]["data"] = (SHORT + "\n9,9\n").encode()


def _remade(p: Provider) -> None:
    del p.files[PATH]
    p.make(PATH, SHORT.encode())  # the same bytes, another file


def _moved_and_another_put_there(p: Provider) -> None:
    p.files["/space/elsewhere.csv"] = p.files.pop(PATH)
    p.make(PATH, SHORT.encode())


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "between", [_changed, _changed_same_size, _grown, _remade, _moved_and_another_put_there]
)
async def test_a_file_that_somebody_changed_or_made_is_left_alone(
    provider: Provider, mcp: FastMCP, between: Callable[[Provider], None]
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
        between(provider)
        there = provider.files[PATH]["data"]
        assert await create(client, WHOLE) == REFUSED
        assert await create(client, WHOLE) == REFUSED
    assert provider.writes == 0 and provider.files[PATH]["data"] == there


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["deleted", "moved, and another put there"])
async def test_a_file_gone_between_the_read_and_the_write_takes_nothing_with_it(
    provider: Provider, mcp: FastMCP, how: str
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)

        def gone(f: dict) -> httpx.Response:
            data, provider.on_read = f["data"], lambda f: None
            taken = provider.files.pop(PATH)
            if how != "deleted":
                provider.files["/space/elsewhere.csv"] = taken
                provider.make(PATH, b"another's")
            return httpx.Response(200, content=data)

        provider.on_read = gone
        answer = await create(client, WHOLE)
    if how == "deleted":
        assert answer.startswith(FAILED + "What it holds now could not be read.")
        assert provider.files == {}
    else:  # it was the session's own file that was completed, where it is now
        assert provider.files["/space/elsewhere.csv"]["data"] == WHOLE.encode()
        assert provider.files[PATH]["data"] == b"another's"


@pytest.mark.asyncio
async def test_a_file_that_was_there_before_is_left_alone(provider: Provider, mcp: FastMCP) -> None:
    provider.make(PATH, SHORT.encode())
    async with Client(mcp) as client:
        assert await create(client, SHORT) == REFUSED
        assert await create(client, WHOLE) == REFUSED
    assert not any("/content" in line for line in provider.log)  # nor is it read


@pytest.mark.asyncio
async def test_another_session_s_file_is_left_alone(provider: Provider, mcp: FastMCP) -> None:
    async with Client(mcp) as one, Client(mcp) as two:
        await create(one, SHORT)
        assert await create(two, WHOLE) == REFUSED
        assert "completed" in await create(one, WHOLE)
    async with Client(mcp) as later:
        assert await create(later, WHOLE) == REFUSED


@pytest.mark.asyncio
async def test_outside_a_session_nothing_is_ever_added(provider: Provider, mcp: FastMCP) -> None:
    await mcp.call_tool("create_file", {"path": PATH, "content": SHORT})
    with pytest.raises(Exception, match="already exists"):
        await mcp.call_tool("create_file", {"path": PATH, "content": WHOLE})
    assert provider.writes == 0


@pytest.mark.asyncio
async def test_the_file_is_the_session_s_for_ten_minutes_whatever_is_repeated(
    provider: Provider, mcp: FastMCP, clock: Clock
) -> None:
    """Counted from when it was made: repeats and completions do not renew it."""
    async with Client(mcp) as client:
        first = await create(client, SHORT)
        clock.now += KEPT_S / 2
        assert await create(client, SHORT) == {"unchanged": UNCHANGED, **first}
        clock.now += KEPT_S / 2
        assert "completed" in await create(client, WHOLE)
        clock.now += 1
        assert await create(client, WHOLE + "3,14\n") == REFUSED


@pytest.mark.asyncio
async def test_a_large_content_is_neither_compared_nor_completed(
    provider: Provider, mcp: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api, "OWN_FILE_MAX_BYTES", 18)
    async with Client(mcp) as client:
        await create(client, SHORT)
        assert await create(client, WHOLE) == REFUSED


# --- two calls at once ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("order", [(WHOLE, SHORT + ";other"), (SHORT + ";other", WHOLE)])
async def test_two_calls_at_once_never_both_write(
    provider: Provider, mcp: FastMCP, order: tuple[str, str]
) -> None:
    """Each would go behind the 18 bytes. The one at work first writes; the other is refused, not
    written over it, though both could have read before either wrote."""
    async with Client(mcp) as client:
        await create(client, SHORT)
        provider.hold = asyncio.Event()
        one = asyncio.create_task(create(client, order[0]))
        while provider.writes == 0:
            await asyncio.sleep(0.01)
        assert await create(client, order[1]) == REFUSED
        provider.hold.set()
        assert "completed" in await one
        provider.hold = None
        assert provider.files[PATH]["data"] == order[0].encode() and provider.writes == 1
        assert await create(client, order[1]) == REFUSED  # and afterwards by what is there
        assert "completed" in await create(client, order[0] + "more")


# --- a write that fails, or is cut short ---------------------------------------------------------

FAILED = (
    f"File {PATH} already exists: you made it earlier, and adding the rest of this content to it "
    "failed. "
)
AGAIN = "Make the same call again: it adds only what is missing."
LONG = WHOLE + "3,14\n"  # 24 bytes: 6 are missing behind SHORT


def _puts(adds: int, answer: httpx.Response | Exception):
    """A `PUT content` of which only the first `adds` bytes land."""

    def on_put(f: dict, sent: bytes) -> httpx.Response:
        f["data"] += sent[:adds]
        if isinstance(answer, Exception):
            raise answer
        return answer

    return on_put


NO = error(403, "eacces")
CUT = httpx.ReadTimeout("cut")


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", [NO, CUT, httpx.Response(204)])
@pytest.mark.parametrize("adds", [0, 3])
async def test_a_failed_write_says_how_much_is_there_and_the_same_call_completes_it(
    provider: Provider, mcp: FastMCP, answer, adds: int
) -> None:
    """Also where Onedata reported success and the content is not whole."""
    async with Client(mcp) as client:
        await create(client, SHORT)
        provider.on_put = _puts(adds, answer)
        text = await create(client, LONG)
        assert text.startswith(
            f"{FAILED}It holds the first {18 + adds} of this content's 24 bytes. {AGAIN}"
        )
        reported_success = isinstance(answer, httpx.Response) and answer.status_code == 204
        assert text.endswith("]") is not reported_success  # Onedata's own message, if any, after it
        provider.on_put = None
        done = await create(client, LONG)
        assert done["completed"].startswith(f"The file held the first {18 + adds} bytes")
    assert provider.files[PATH]["data"] == LONG.encode()


@pytest.mark.asyncio
@pytest.mark.parametrize("adds", [0, 3, 6])
@pytest.mark.parametrize("answer", [CUT, httpx.Response(204)])
async def test_a_write_whose_result_cannot_be_read_is_no_success_and_can_be_repeated(
    provider: Provider, mcp: FastMCP, answer, adds: int
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)

        def on_put(f: dict, sent: bytes) -> httpx.Response:
            provider.on_read = lambda f: error(500, "eagain")
            return _puts(adds, answer)(f, sent)

        provider.on_put = on_put
        text = await create(client, LONG)
        assert text.startswith(f"{FAILED}What it holds now could not be read. {AGAIN}")
        assert await create(client, LONG) == REFUSED  # still unreadable: nothing is known
        provider.on_put, provider.on_read = None, lambda f: None
        assert isinstance(await create(client, LONG), dict)
    assert provider.files[PATH]["data"] == LONG.encode()


@pytest.mark.asyncio
async def test_a_write_that_goes_on_after_its_time_out_ends_whole(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
        provider.on_put = _puts(2, CUT)
        assert "It holds the first 20 of this content's 24 bytes." in await create(client, LONG)
        provider.on_put = None
        provider.files[PATH]["data"] = LONG.encode()[:22]  # more of it has landed since
        assert "the last 2 bytes were added" in (await create(client, LONG))["completed"]
    assert provider.files[PATH]["data"] == LONG.encode()


@pytest.mark.asyncio
async def test_a_write_that_took_effect_is_a_success_though_the_answer_was_lost(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
        provider.on_put = _puts(1, CUT)
        assert (await create(client, WHOLE))["completed"] == COMPLETED


@pytest.mark.asyncio
async def test_a_write_that_shows_only_after_a_moment_is_read_again(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)

        def on_put(f: dict, sent: bytes) -> httpx.Response:
            def late(f: dict) -> httpx.Response:
                provider.on_read = lambda f: None
                return httpx.Response(200, content=SHORT.encode())

            f["data"] += sent
            provider.on_read = late
            return httpx.Response(204)

        provider.on_put = on_put
        assert (await create(client, WHOLE))["completed"] == COMPLETED


@pytest.mark.asyncio
async def test_bytes_that_are_not_this_content_are_said_and_left(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)

        def on_put(f: dict, sent: bytes) -> httpx.Response:
            f["data"] = b"another writer's"
            raise CUT

        provider.on_put = on_put
        text = await create(client, WHOLE)
        assert text.startswith(f"{FAILED}It now holds 16 bytes that are not this content. [")
        provider.on_put = None
        assert await create(client, WHOLE) == REFUSED
    assert provider.files[PATH]["data"] == b"another writer's"


@pytest.mark.asyncio
@pytest.mark.parametrize("landed", [0, 3])
async def test_a_call_cancelled_during_the_write_can_be_made_again(
    provider: Provider, mcp: FastMCP, landed: int
) -> None:
    """A client's own time-out, or the harness's cap on a call. No record is lost with it."""
    app = RecordingApp(mcp, allowed=frozenset({"create_file"}), call_cap_s=60, gates=GATE)

    await app.call_tool("create_file", {"path": PATH, "content": SHORT})
    provider.hold = asyncio.Event()
    task = asyncio.create_task(app.call_tool("create_file", {"path": PATH, "content": LONG}))
    while provider.writes == 0:
        await asyncio.sleep(0.01)
    provider.files[PATH]["data"] += LONG.encode()[18 : 18 + landed]
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    provider.hold = None
    again = await app.call_tool("create_file", {"path": PATH, "content": LONG})
    assert again.structured_content["completed"].startswith(
        f"The file held the first {18 + landed} bytes"
    )
    assert provider.files[PATH]["data"] == LONG.encode() and api._being_completed == set()


@pytest.mark.asyncio
async def test_a_file_that_cannot_be_read_back_is_refused_and_may_be_completed_later(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
        provider.on_read = lambda f: error(500, "eagain")
        assert await create(client, WHOLE) == REFUSED
        assert provider.writes == 0
        provider.on_read = lambda f: None
        assert "completed" in await create(client, WHOLE)


# --- a copy that lost its last newline (M-86, M-148) ---------------------------------------------

SOURCE = "/space/source/data.csv"
NOT_EXACT = (
    f"These 18 bytes are the content of {SOURCE} without its last newline (19 bytes): the copy is "
    "not exact. "
)
DIFFERS = (
    f"{NOT_EXACT}The last newline was lost, as it easily is in the tool-call format. To make the "
    "copy exact, call create_file again with the same path and content and "
    "ends_with_newline=true: the server adds it."
)
DIFFERS_AGAIN = (
    f"{NOT_EXACT}The last newline does not get through in the content, so do not send it again. Go "
    "on with the rest of the task; in your final answer, tell the user that the copy lacks the "
    "last newline of the original."
)
UNCHANGED = (
    "The file already holds exactly these 18 bytes, so nothing was written. They have no newline "
    "at the end. If you copy a file: download_file says of the original whether ends_with_newline "
    "is true or false. If false, this copy is right as it is. If true, the last newline was lost, "
    "as it easily is in the tool-call format: make the same call with ends_with_newline=true, and "
    "the server adds it."
)


async def download(client: Client, path: str = SOURCE) -> None:
    await client.call_tool("download_file", {"file_id_or_path": path})


@pytest.mark.asyncio
async def test_a_copy_short_of_its_last_newline_is_told_first_and_mended(
    provider: Provider, mcp: FastMCP
) -> None:
    provider.make(SOURCE, WHOLE.encode())
    async with Client(mcp) as client:
        await download(client)
        first = await create(client, SHORT)
        again = await create(client, SHORT)
        mended = await create(client, WHOLE)
    assert first == {
        "differs": DIFFERS,
        "fileId": "f2",
        "size_bytes": 18,
        "ends_with_newline": False,
    }
    assert list(first)[0] == "differs"
    # sent short again: not asked for once more (M-160), and not `unchanged`
    assert again == {**first, "differs": DIFFERS_AGAIN} and list(again)[0] == "differs"
    # the content with the newline still completes it
    assert "differs" not in mended and mended["completed"] == COMPLETED


@pytest.mark.asyncio
async def test_a_longer_memory_says_whose_the_file_is_but_adds_to_it_no_later(
    provider: Provider, mcp: FastMCP, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Adding to a file is a write made from memory: no setting lengthens it (design/70)."""
    monkeypatch.setenv("ONEDATA_MCP_MEMORY", "session")
    async with Client(mcp) as client:
        await create(client, SHORT)
        clock.now += 100 * KEPT_S
        for content, said in ((SHORT, "exactly this content"), (WHOLE, "with other content")):
            result = await client.call_tool(
                "create_file", {"path": PATH, "content": content}, raise_on_error=False
            )
            text = result.content[0].text
            assert result.is_error and "You made it earlier with this tool" in text and said in text
        assert provider.writes == 0


@pytest.mark.asyncio
async def test_the_note_is_for_a_copy_of_this_session_s_download_only(
    provider: Provider, mcp: FastMCP, clock: Clock
) -> None:
    provider.make(SOURCE, WHOLE.encode())
    async with Client(mcp) as one, Client(mcp) as two:
        await download(one)
        assert "differs" not in await create(two, SHORT, "/space/archive/two.csv")
        assert "differs" not in await create(one, SHORT + " ", "/space/archive/other.csv")
        assert "differs" not in await create(one, WHOLE, "/space/archive/whole.csv")
        clock.now += KEPT_S + 1
        assert "differs" not in await create(one, SHORT, "/space/archive/late.csv")


@pytest.mark.asyncio
async def test_no_note_where_another_file_read_holds_exactly_that(
    provider: Provider, mcp: FastMCP
) -> None:
    """Which of the two was meant is not known, and one of them has been copied exactly."""
    provider.make(SOURCE, WHOLE.encode())
    provider.make("/space/source/no-newline.csv", SHORT.encode())
    async with Client(mcp) as client:
        await download(client)
        await download(client, "/space/source/no-newline.csv")
        assert "differs" not in await create(client, SHORT)


@pytest.mark.asyncio
async def test_a_source_downloaded_by_its_id_is_not_named_by_it() -> None:
    from onedata_mcp.session_memory import SessionMemory

    memory = SessionMemory()
    api.remember_read(memory, "0000abcd", b"x\n")
    assert api.lost_newline_note(memory, b"x").startswith(
        "This 1 byte is the content of the file that you downloaded by its id without its last "
        "newline (2 bytes): the copy is not exact."
    )
    assert api.lost_newline_note(memory, b"") is None and api.lost_newline_note(None, b"x") is None


@pytest.mark.asyncio
async def test_the_same_short_content_again_is_answered_with_both_cases(
    provider: Provider, mcp: FastMCP
) -> None:
    """Where the original is not known to the server: only the model can tell which case it is. A
    note without the condition made Granite add a newline to copies that were right."""
    async with Client(mcp) as client:
        first = await create(client, SHORT)
        again = await create(client, SHORT)
    assert again == {"unchanged": UNCHANGED, **first} and list(again)[0] == "unchanged"


@pytest.mark.asyncio
async def test_download_file_is_named_only_where_it_is_offered(
    provider: Provider, mcp: FastMCP
) -> None:
    app = RecordingApp(mcp, allowed=frozenset({"create_file"}), gates=GATE)
    for _ in range(2):
        answer = await app.call_tool("create_file", {"path": PATH, "content": SHORT})
    assert answer.structured_content["unchanged"] == UNCHANGED.split(" If you copy")[0]


# --- the tool's surface ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_input_and_no_word_invites_overwriting(mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == "create_file")
    assert list(tool.inputSchema["properties"]) == [
        "path",
        "content",
        "create_parents",
        "ends_with_newline",
    ]
    assert not re.search(r"replac|overwrit|append", tool.description, re.I)


# --- the gate off, the default (design/49) --------------------------------------------------------

DIFFERS_OFF = (
    f"These 18 bytes are the content of {SOURCE} without its last newline (19 bytes): the copy is "
    "not exact. The last newline was lost, as it easily is in the tool-call format. It cannot be "
    "added to this file. Go on with the rest of the task; in your final answer, tell the user that "
    "the copy lacks the last newline of the original."
)


@pytest.fixture
def off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(GATES_ENV)


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", [{}, {"create_parents": False}])
@pytest.mark.parametrize("first", ["", SHORT, WHOLE])
async def test_off_a_second_write_is_refused_whoever_wrote_the_file(
    provider: Provider, mcp: FastMCP, off: None, first: str, extra: dict
) -> None:
    """In the words from before M-130, whatever is sent; nothing is read back or written."""
    async with Client(mcp) as client:
        made = await create(client, first, **extra)
        data = first.encode()
        assert made == {
            "fileId": "f1",
            "size_bytes": len(data),
            "ends_with_newline": data.endswith(b"\n"),
        }
        for content in (first, WHOLE, WHOLE + "3,14\n", "another"):
            assert await create(client, content, **extra) == REFUSED
    assert provider.files[PATH]["data"] == data and provider.made == 1
    assert not any("/content" in line for line in provider.log)


@pytest.mark.asyncio
async def test_off_a_short_copy_is_told_and_the_model_asked_to_tell_the_user(
    provider: Provider, mcp: FastMCP, off: None
) -> None:
    """Told of the fact alone, no model passed it on. It asks for no call that would be refused."""
    provider.make(SOURCE, WHOLE.encode())
    async with Client(mcp) as client:
        await download(client)
        first = await create(client, SHORT)
        assert first == {
            "differs": DIFFERS_OFF,
            "fileId": "f2",
            "size_bytes": 18,
            "ends_with_newline": False,
        }
        assert list(first)[0] == "differs"
        # the newline cannot be added to the file, as the note says, and the refusal stays plain
        assert await create(client, WHOLE) == REFUSED
        assert await create(client, SHORT) == REFUSED
        assert "differs" not in await create(client, WHOLE, "/space/archive/whole.csv")
    assert not re.search(r"again|same path|create_file|delete", DIFFERS_OFF)
    assert provider.files[PATH]["data"] == SHORT.encode() and provider.writes == 0


@pytest.mark.asyncio
async def test_the_panel_s_host_gives_each_trial_its_own_gates(
    provider: Provider, mcp: FastMCP
) -> None:
    """Two models' trials side by side in one process, whatever the environment says."""
    allowed = frozenset({"create_file"})
    on, none = RecordingApp(mcp, allowed=allowed, gates=GATE), RecordingApp(mcp, allowed=allowed)

    async def second(app: RecordingApp, path: str) -> str:
        await app.call_tool("create_file", {"path": path, "content": SHORT})
        try:
            await app.call_tool("create_file", {"path": path, "content": WHOLE})
        except Exception as error:  # noqa: BLE001 - the refusal is what is asked for
            return str(error)
        return "completed"

    said = await asyncio.gather(second(on, "/space/a/on.csv"), second(none, "/space/a/off.csv"))
    assert said[0] == "completed" and "File /space/a/off.csv already exists, " in said[1]


# --- the caller says that the file ends with a newline, and the server adds it (M-160) ------------
#
# Qwen4's tool-call format never lets a last newline through: with the gate on it was asked for one
# up to ten times in a trial, and each time it arrived without. What the caller says is done with
# the gate off as well: it is what the call literally asks for.

ADDED = "The content came without its last newline; it was added, as ends_with_newline asked."


@pytest.fixture(params=["on", "off"])
def either(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    if request.param == "off":
        monkeypatch.delenv(GATES_ENV)


def test_the_note_of_the_gate_off_is_the_one_for_a_newline_that_cannot_be_added() -> None:
    assert DIFFERS_OFF.startswith(NOT_EXACT) and "ends_with_newline" not in DIFFERS_OFF
    assert "ends_with_newline" not in DIFFERS_AGAIN and "create_file" not in DIFFERS_AGAIN


@pytest.mark.asyncio
async def test_the_newline_input_is_published_for_copies_only(mcp: FastMCP) -> None:
    """M-194: three models said true for a new file, which got a byte nobody had asked for."""
    async with Client(mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == "create_file")
    assert tool.inputSchema["properties"]["ends_with_newline"] == {
        "type": "boolean",
        "description": (
            "(Optional) true: the file must end with a newline. The server adds it if the content "
            "came without it, as the last newline is easily lost in a tool call. Only for a copy: "
            "as download_file gives it. Leave it out for a new file."
        ),
    }
    assert tool.inputSchema["required"] == ["path", "content"]


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", [{}, {"create_parents": False}])
@pytest.mark.parametrize(
    ("content", "written"),
    [
        (SHORT, WHOLE),
        ("one line", "one line\n"),
        ("zażółć\ngęślą", "zażółć\ngęślą\n"),
        ("日本語\n🙂", "日本語\n🙂\n"),
        ("שלום", "שלום\n"),
        ("e\u0301", "e\u0301\n"),
        ("ends in a space ", "ends in a space \n"),
        ("a\u2028", "a\u2028\n"),  # a line separator, and no newline
        # every line break is a CRLF: so is the one that is added
        ("a\r\nb", "a\r\nb\r\n"),
        # a CRLF whose second half was lost is made whole
        ("a\r\nb\r", "a\r\nb\r\n"),
        ("a\r", "a\r\n"),
        # both kinds in it: a plain one
        ("a\r\nb\nc", "a\r\nb\nc\n"),
        ("a\rb", "a\rb\n"),
    ],
)
async def test_the_newline_that_is_asked_for_is_added(
    provider: Provider, mcp: FastMCP, either: None, content: str, written: str, extra: dict
) -> None:
    async with Client(mcp) as client:
        answer = await create(client, content, ends_with_newline=True, **extra)
    assert provider.files[PATH]["data"] == written.encode()
    assert answer == {
        "fileId": "f1",
        "size_bytes": len(written.encode()),  # of what was written
        "ends_with_newline": True,
        "note": ADDED,
    }
    assert list(answer) == ["fileId", "size_bytes", "ends_with_newline", "note"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("content", "said"),
    [
        *((content, True) for content in (WHOLE, "\n", "a\n\n", "a\r\n", "żółć\n")),
        *(
            (content, said)
            for content in (SHORT, WHOLE, "a\r\nb", "a\n\n", "\n", "")
            for said in (False, "false", None, "null", "left out")
        ),
    ],
)
async def test_else_the_content_is_written_as_it_came(
    provider: Provider, mcp: FastMCP, either: None, content: str, said: object
) -> None:
    """With a newline there already, and with false or nothing said: none is added, none is ever
    removed, and there is no note."""
    given = {} if said == "left out" else {"ends_with_newline": said}
    async with Client(mcp) as client:
        answer = await create(client, content, **given)
    data = content.encode()
    assert provider.files[PATH]["data"] == data
    assert answer == {
        "fileId": "f1",
        "size_bytes": len(data),
        "ends_with_newline": data.endswith(b"\n"),
    }


@pytest.mark.asyncio
async def test_a_value_given_as_text_is_read(provider: Provider, mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        assert (await create(client, SHORT, ends_with_newline="true"))["note"] == ADDED
        refused = await create(client, SHORT, "/space/x.csv", ends_with_newline=7)
    assert "ends_with_newline" in refused and "valid boolean" in refused
    assert list(provider.files) == [PATH]


@pytest.mark.asyncio
async def test_an_empty_content_stays_empty_and_that_is_said(
    provider: Provider, mcp: FastMCP, either: None
) -> None:
    """A file made empty to be filled later must stay a beginning of what is sent then."""
    async with Client(mcp) as client:
        answer = await create(client, "", ends_with_newline=True)
    assert provider.files[PATH]["data"] == b""
    assert answer == {
        "fileId": "f1",
        "size_bytes": 0,
        "ends_with_newline": False,
        "note": "The content is empty, so no newline was added.",
    }


@pytest.mark.asyncio
async def test_what_looks_like_a_directory_is_refused_as_ever(
    provider: Provider, mcp: FastMCP, either: None
) -> None:
    async with Client(mcp) as client:
        refused = await create(client, "", "/space/archive", ends_with_newline=True)
    assert refused.startswith("Nothing was created") and provider.made == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("source", [WHOLE, "a\r\nb\r\n"])
async def test_a_copy_with_the_newline_added_is_exact_and_no_difference_is_said(
    provider: Provider, mcp: FastMCP, either: None, source: str
) -> None:
    """`differs` compares what was written, not what came."""
    provider.make(SOURCE, source.encode())
    async with Client(mcp) as client:
        await download(client)
        answer = await create(client, source.removesuffix("\n"), ends_with_newline=True)
        # and the memory is as it was: a short copy elsewhere is still told
        short = await create(client, source[:-1], "/space/archive/short.csv")
    assert "differs" not in answer and answer["note"] == ADDED
    assert provider.files[PATH]["data"] == source.encode()
    assert "differs" in short


@pytest.mark.asyncio
async def test_what_is_written_is_compared_with_every_file_read(
    provider: Provider, mcp: FastMCP, either: None
) -> None:
    """The newline added makes it the content of a file that ends with two, but for the last."""
    provider.make(SOURCE, b"a\n\n")
    async with Client(mcp) as client:
        await download(client)
        answer = await create(client, "a", ends_with_newline=True)
    assert answer["differs"].startswith(f"These 2 bytes are the content of {SOURCE} without its")
    # the input would add nothing to a content that ends with a newline: it is not named
    assert "ends_with_newline" not in answer["differs"] and answer["note"] == ADDED


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", [{}, {"create_parents": False}])
async def test_the_call_that_the_note_asks_for_completes_the_copy(
    provider: Provider, mcp: FastMCP, extra: dict
) -> None:
    provider.make(SOURCE, WHOLE.encode())
    async with Client(mcp) as client:
        await download(client)
        first = await create(client, SHORT, **extra)
        second = await create(client, SHORT, ends_with_newline=True, **extra)
        third = await create(client, SHORT, ends_with_newline=True, **extra)
    assert first["differs"] == DIFFERS
    assert second == {
        "fileId": first["fileId"],
        "size_bytes": 19,
        "ends_with_newline": True,
        "note": ADDED,
    }
    assert provider.files[PATH]["data"] == WHOLE.encode() and provider.writes == 1
    assert third == second  # nothing more is written


@pytest.mark.asyncio
async def test_short_again_and_again_is_asked_for_once_and_can_still_be_mended(
    provider: Provider, mcp: FastMCP
) -> None:
    """Qwen4 sent the same short content up to eleven times in a trial."""
    provider.make(SOURCE, WHOLE.encode())
    async with Client(mcp) as client:
        await download(client)
        said = [(await create(client, SHORT))["differs"] for _ in range(4)]
        assert said == [DIFFERS, *[DIFFERS_AGAIN] * 3]
        # each file has its own first time
        assert (await create(client, SHORT, "/space/archive/b.csv"))["differs"] == DIFFERS
        assert (await create(client, SHORT, ends_with_newline=True))["note"] == ADDED
    assert provider.files[PATH]["data"] == WHOLE.encode()


@pytest.mark.asyncio
async def test_a_file_made_empty_and_then_short_is_asked_for(
    provider: Provider, mcp: FastMCP
) -> None:
    """The content has come once, although it is the second call."""
    provider.make(SOURCE, WHOLE.encode())
    async with Client(mcp) as client:
        await download(client)
        await create(client, "")
        filled = await create(client, SHORT)
    assert filled["differs"] == DIFFERS and "18 bytes were added" in filled["completed"]


@pytest.mark.asyncio
async def test_more_than_the_newline_was_missing(provider: Provider, mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        await create(client, "")
        filled = await create(client, SHORT, ends_with_newline=True)
    assert filled["completed"] == (
        "The file, which you made earlier, was empty; this content's 19 bytes were added."
    )
    assert list(filled)[-2:] == ["completed", "note"] and filled["note"] == ADDED
    assert provider.files[PATH]["data"] == WHOLE.encode()


@pytest.mark.asyncio
async def test_a_file_that_exists_is_refused_with_the_input_too(
    provider: Provider, mcp: FastMCP, either: None
) -> None:
    provider.make(PATH, SHORT.encode())  # not this session's
    async with Client(mcp) as client:
        assert await create(client, SHORT, ends_with_newline=True) == REFUSED
    assert provider.files[PATH]["data"] == SHORT.encode() and provider.writes == 0


@pytest.mark.asyncio
async def test_off_a_short_file_of_one_s_own_is_not_completed_by_the_input(
    provider: Provider, mcp: FastMCP, off: None
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
        assert await create(client, SHORT, ends_with_newline=True) == REFUSED
    assert provider.files[PATH]["data"] == SHORT.encode() and provider.writes == 0
