"""create_file again, for a file that the same session has just made (M-86, design/42).

Qwen3.6, Qwen4 and Bielik saw from the answer that their copy had lost its last newline, sent the
whole content again and got "already exists": 24 files in the stored trials that the second write
would have made exact, and none that it would have spoiled. The second write now replaces the
first, and only the first: what is at the path must be the file this session made, holding exactly
the bytes it wrote. Everything else is refused in the words it was refused in before.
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

from onedata_mcp.api import files as api
from onedata_mcp.modules import files as files_module
from onedata_mcp.session_memory import KEPT_S

ROOT = "/api/v3/oneprovider"
PATH = "/space/archive/data.csv"
SHORT, WHOLE = "id,value\n1,42\n2,13", "id,value\n1,42\n2,13\n"  # 18 and 19 bytes, PPAM's A4
REFUSED = f"File {PATH} already exists"


def error(status: int, errno: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"id": "posix", "details": {"errno": errno}}})


class Provider:
    """Files by path, each with its id, bytes and metadata; `PUT content` empties, then writes."""

    def __init__(self) -> None:
        self.files: dict[str, dict] = {}
        self.made = 0
        self.log: list[str] = []
        # what a `PUT content` does instead of succeeding: given the file and the bytes sent
        self.on_put: Callable[[dict, bytes], httpx.Response] | None = None
        self.on_read: Callable[[dict], httpx.Response | None] = lambda f: None

    def make(self, path: str, data: bytes) -> dict:
        self.made += 1
        self.files[path] = {"id": f"f{self.made}", "data": data, "meta": {}}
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
            return httpx.Response(200, json={"type": "REG", "size": len(f["data"])})
        if request.method == "GET":
            return self.on_read(f) or httpx.Response(200, content=f["data"])
        assert not request.url.params  # an offset would keep the rest of the earlier content
        if self.on_put:
            return self.on_put(f, request.content)
        f["data"] = request.content
        return httpx.Response(204)

    def _create(self, path: str, data: bytes) -> httpx.Response:
        if path in self.files:
            return error(400, "eexist")
        return httpx.Response(201, json={"fileId": self.make(path, data)["id"]})

    @property
    def replaced(self) -> int:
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
    """The tool's answer, or its error's text."""
    result = await client.call_tool(
        "create_file", {"path": path, "content": content, **extra}, raise_on_error=False
    )
    if result.is_error:
        return result.content[0].text.removeprefix("Error calling tool 'create_file': ")
    return result.structured_content


# --- the second write ----------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", [{}, {"create_parents": False}])
async def test_the_mended_content_replaces_what_the_session_wrote(
    provider: Provider, mcp: FastMCP, extra: dict
) -> None:
    async with Client(mcp) as client:
        first = await create(client, SHORT, **extra)
        second = await create(client, WHOLE, **extra)
        third = await create(client, "x", **extra)
        fourth = await create(client, WHOLE, **extra)

    assert first == {"fileId": "f1", "size_bytes": 18, "ends_with_newline": False}
    assert second == {
        "fileId": "f1",
        "size_bytes": 19,
        "ends_with_newline": True,
        "replaced": (
            "The 18 bytes that you wrote to this file earlier were replaced with this content."
        ),
    }
    assert list(second)[-1] == "replaced"
    assert third["replaced"].startswith("The 19 bytes that you wrote")  # and so on
    assert fourth["replaced"] == (
        "The 1 byte that you wrote to this file earlier was replaced with this content."
    )
    assert provider.files[PATH]["data"] == WHOLE.encode() and provider.made == 1


@pytest.mark.asyncio
async def test_the_same_call_again_is_answered_and_nothing_is_written(
    provider: Provider, mcp: FastMCP
) -> None:
    """18 of the 75 second writes stored repeat the first. Onedata empties a file before it writes,
    so a content that is there already is not put at risk; and nothing is said to be replaced."""
    async with Client(mcp) as client:
        first = await create(client, WHOLE)
        assert await create(client, WHOLE) == first
        assert provider.replaced == 0
        assert "replaced" in await create(client, SHORT)
        provider.files[PATH]["data"] = WHOLE.encode()  # somebody else wrote it: not the session's
        assert await create(client, WHOLE) == REFUSED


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
        assert provider.files[PATH]["meta"] == {"status": "raw"}
        assert (await create(client, WHOLE))["fileId"] == "f1"
    assert provider.files[PATH] == {"id": "f1", "data": WHOLE.encode(), "meta": {"status": "raw"}}


@pytest.mark.asyncio
async def test_a_first_write_is_answered_and_asks_as_before(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
    assert provider.log == ["POST /lookup-file-id/%2Fspace", provider.log[1]]
    assert provider.log[1].endswith("/path/archive/data.csv")


# --- whatever is not the session's own bytes is refused as before --------------------------------


def _changed(p: Provider) -> None:
    p.files[PATH]["data"] = b"somebody else's"


def _changed_same_size(p: Provider) -> None:
    p.files[PATH]["data"] = SHORT.replace("42", "43").encode()


def _remade(p: Provider) -> None:
    del p.files[PATH]
    p.make(PATH, SHORT.encode())  # the same bytes, another file


def _moved_and_another_put_there(p: Provider) -> None:
    p.files["/space/elsewhere.csv"] = p.files.pop(PATH)
    p.make(PATH, b"another")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "between", [_changed, _changed_same_size, _remade, _moved_and_another_put_there]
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
    assert provider.replaced == 0 and provider.files[PATH]["data"] == there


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
        assert "replaced" in await create(one, WHOLE)
        assert await create(two, SHORT) == REFUSED
    async with Client(mcp) as later:
        assert await create(later, SHORT) == REFUSED
    assert provider.files[PATH]["data"] == WHOLE.encode()


@pytest.mark.asyncio
async def test_outside_a_session_nothing_is_ever_replaced(provider: Provider, mcp: FastMCP) -> None:
    await mcp.call_tool("create_file", {"path": PATH, "content": SHORT})
    with pytest.raises(Exception, match="already exists"):
        await mcp.call_tool("create_file", {"path": PATH, "content": WHOLE})
    assert provider.replaced == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(("pause", "replaced"), [(KEPT_S, True), (KEPT_S + 1, False)])
async def test_after_a_long_pause_the_file_is_no_longer_known_as_the_session_s(
    provider: Provider, mcp: FastMCP, clock: Clock, pause: float, replaced: bool
) -> None:
    """One session may serve one conversation after another; the second is not to overwrite, by a
    name chosen anew, what the first one left."""
    async with Client(mcp) as client:
        await create(client, SHORT)
        clock.now += pause
        answer = await create(client, WHOLE)
    assert (isinstance(answer, dict) and "replaced" in answer) is replaced
    assert replaced or answer == REFUSED


@pytest.mark.asyncio
async def test_a_large_content_is_neither_compared_nor_replaced(
    provider: Provider, mcp: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api, "REPLACE_MAX_BYTES", 18)
    async with Client(mcp) as client:
        await create(client, SHORT)
        assert await create(client, WHOLE) == REFUSED  # the new content is over it
        assert "replaced" in await create(client, "x")
        await create(client, WHOLE, "/space/archive/big.csv")
        assert await create(client, "x", "/space/archive/big.csv") == (
            "File /space/archive/big.csv already exists"  # what is there was
        )


@pytest.mark.asyncio
async def test_a_file_that_cannot_be_read_back_is_refused_and_may_be_mended_later(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
        provider.on_read = lambda f: error(500, "eagain")
        assert await create(client, WHOLE) == REFUSED
        assert provider.replaced == 0
        provider.on_read = lambda f: None
        assert "replaced" in await create(client, WHOLE)


@pytest.mark.asyncio
async def test_two_calls_at_once_do_not_both_replace(provider: Provider, mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
        answers = await asyncio.gather(create(client, WHOLE), create(client, "other"))
        assert provider.replaced == 1
        won = next(a for a in answers if isinstance(a, dict))
        assert [a for a in answers if a is not won] == [REFUSED]
        # the file holds the content of the call that was answered so, and is still the session's
        assert len(provider.files[PATH]["data"]) == won["size_bytes"]
        assert "replaced" in await create(client, SHORT)


# --- a replace that fails is said, with what is there now -----------------------------------------

FAILED = (
    f"File {PATH} already exists: you wrote it earlier, and replacing its content with this one "
    "failed. "
)


def _puts(leaves: Callable[[dict, bytes], bytes], answer: httpx.Response | Exception):
    def on_put(f: dict, sent: bytes) -> httpx.Response:
        f["data"] = leaves(f, sent)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return on_put


NO = error(403, "eacces")
CUT = httpx.ReadTimeout("cut")


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", [NO, CUT, httpx.Response(204)])
@pytest.mark.parametrize(
    ("leaves", "found"),
    [
        (lambda f, sent: f["data"], "It still holds what you wrote earlier (18 bytes)."),
        (
            lambda f, sent: b"",
            "It is now empty, and what you wrote earlier is gone. Make the same call again to "
            "write the whole content.",
        ),
        (
            lambda f, sent: sent[:5],
            "It now holds only the first 5 of this content's 19 bytes, and what you wrote earlier "
            "is gone. Make the same call again to write the whole content.",
        ),
    ],
)
async def test_a_failed_replace_says_what_the_file_holds_and_the_same_call_mends_it(
    provider: Provider, mcp: FastMCP, answer, leaves, found: str
) -> None:
    """Also where Onedata reported success and the content is not there."""
    async with Client(mcp) as client:
        await create(client, SHORT)
        provider.on_put = _puts(leaves, answer)
        text = await create(client, WHOLE)
        assert text.startswith(FAILED + found)
        reported_success = isinstance(answer, httpx.Response) and answer.status_code == 204
        assert text.endswith("]") is not reported_success  # Onedata's own message, if any, after it
        provider.on_put = None
        assert "replaced" in await create(client, WHOLE)
    assert provider.files[PATH]["data"] == WHOLE.encode()


@pytest.mark.asyncio
async def test_what_is_neither_content_is_said_and_never_replaced(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)
        provider.on_put = _puts(lambda f, sent: b"another writer's", CUT)
        text = await create(client, WHOLE)
        assert text.startswith(
            FAILED + "It now holds 16 bytes that are neither what you wrote earlier nor this "
            "content. ["
        )
        provider.on_put = None
        assert await create(client, WHOLE) == REFUSED
    assert provider.files[PATH]["data"] == b"another writer's"


@pytest.mark.asyncio
async def test_a_failed_replace_whose_result_cannot_be_read_claims_nothing(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        await create(client, SHORT)

        def on_put(f: dict, sent: bytes) -> httpx.Response:
            provider.on_read = lambda f: error(500, "eagain")
            raise CUT

        provider.on_put = on_put
        text = await create(client, WHOLE)
    assert text.startswith(
        FAILED + "What it holds now could not be read: the earlier content, this one or part of "
        "it. ["
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", [CUT, httpx.Response(204)])
async def test_a_replace_that_took_effect_is_a_success_whatever_was_answered(
    provider: Provider, mcp: FastMCP, answer
) -> None:
    """The answer lost on the way, or the reading back failing after Onedata's 204."""

    def on_put(f: dict, sent: bytes) -> httpx.Response:
        f["data"] = sent
        if isinstance(answer, Exception):
            raise answer
        provider.on_read = lambda f: error(500, "eagain")
        return answer

    async with Client(mcp) as client:
        await create(client, SHORT)
        provider.on_put = on_put
        assert "replaced" in await create(client, WHOLE)


# --- the tool's surface is the same ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_input_was_added_and_the_description_invites_no_overwriting(mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == "create_file")
    assert set(tool.inputSchema["properties"]) == {"path", "content", "create_parents"}
    assert not re.search(r"replac|overwrit", tool.description, re.I)
