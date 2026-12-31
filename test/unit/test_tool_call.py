"""M-141 (batch 16, design/44): within a tool call, a read that gets no answer is made once more.

In 23 stored trials with a timed-out read, the models that made the call again passed 10 of 10, the
others 6 of 13: they told the user of the time-out, or answered without the read. Only a request
that changes nothing is repeated, once, and only when no answer came. When the second try fails too
and the call had sent nothing that may write, the error ends by saying so, and what to do: the same
call once more, and after that no more (M-172, design/60). What becomes of a write whose answer is
lost is in `test_lost_writes.py`.
"""

from __future__ import annotations

import asyncio
import re
import ssl
from pathlib import Path

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val.app import build_app
from benchmark.k2val.recording import CallRecord
from benchmark.k2val.scoring import unconfirmed
from onedata_mcp import tool_call
from onedata_mcp.api import files, lost_writes
from onedata_mcp.api.transfers import transfers_of_file
from onedata_mcp.inputs import InputNames
from onedata_mcp.modules import files as files_module
from onedata_mcp.modules import spaces as spaces_module
from onedata_mcp.tool_call import ToolCalls
from test.unit.object_ids import object_id

API = "https://provider.example/api/v3/oneprovider"
CDMI = "https://provider.example/cdmi"
ZONE = "https://onezone.example/api/v3/onezone"
SPACE = "0cb444f249735948f20eaf93a2dfe54bch3e33"
FILE = object_id(f"guid#f1#{SPACE}".encode())
LOOKUP = f"{API}/lookup-file-id/%2Fs%2Ff.txt"
SAID = (
    "Nothing was changed. Make the same call once more. If it fails again, stop and tell the user "
    "that the provider does not answer."
)
STOP = (
    "Nothing was changed. This call has failed before: do not make it again. Tell the user that "
    "the provider does not answer."
)
READ = "get_file_metadata"
TIMED_OUT = (
    f"Error calling tool '{READ}': Onedata API request failed: "
    "POST /lookup-file-id/%2Fs%2Ff.txt - timeout (service: oneprovider)"
)


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ONEPROVIDER", "ONEZONE"):
        host = "provider" if name == "ONEPROVIDER" else "onezone"
        monkeypatch.setenv(f"ONEDATA_{name}_HOST", f"https://{host}.example")
        monkeypatch.setenv(f"ONEDATA_{name}_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def mcp() -> FastMCP:
    server = FastMCP(name="t")
    server.add_middleware(tool_call.ToolCalls())
    files_module.register_module(server)
    spaces_module.register_module(server, experimental=True)
    return server


async def call(mcp: FastMCP, tool: str, **arguments: object) -> tuple[bool, str]:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    return bool(result.is_error), "\n".join(c.text for c in result.content)


def sent(httpx_mock: HTTPXMock) -> list[str]:
    return [f"{r.method} {r.url.raw_path.decode()}" for r in httpx_mock.get_requests()]


def found(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="POST", url=LOOKUP, json={"fileId": FILE})


def metadata(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="GET", url=f"{API}/data/{FILE}/metadata/json", json={"a": 1})


# --- repeated once --------------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        httpx.ReadTimeout("slow"),
        httpx.ConnectTimeout("slow"),
        httpx.ConnectError("refused"),
        httpx.ReadError("reset"),
        httpx.RemoteProtocolError("Server disconnected without sending a response."),
    ],
)
async def test_a_lookup_that_got_no_answer_is_made_once_more(
    mcp: FastMCP, httpx_mock: HTTPXMock, failure: Exception
) -> None:
    httpx_mock.add_exception(failure, method="POST", url=LOOKUP)
    found(httpx_mock)
    metadata(httpx_mock)

    is_error, text = await call(mcp, READ, file_id_or_path="/s/f.txt", metadata_types=["json"])

    assert is_error is False, text
    assert text == '{"file":"/s/f.txt","json":{"a":1}}'  # nothing in the answer tells of it
    assert [s.split()[0] for s in sent(httpx_mock)] == ["POST", "POST", "GET"]


@pytest.mark.asyncio
async def test_each_read_of_a_call_may_be_repeated(mcp: FastMCP, httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="POST", url=LOOKUP)
    found(httpx_mock)
    httpx_mock.add_exception(
        httpx.ReadTimeout("slow"), method="GET", url=f"{API}/data/{FILE}/metadata/json"
    )
    metadata(httpx_mock)

    is_error, text = await call(mcp, READ, file_id_or_path="/s/f.txt", metadata_types=["json"])

    assert is_error is False, text
    assert len(httpx_mock.get_requests()) == 4


@pytest.mark.asyncio
async def test_a_files_content_is_read_once_more_too(mcp: FastMCP, httpx_mock: HTTPXMock) -> None:
    """download_file reads it with a client of its own."""
    attributes = {"type": "REG", "size": 3, "name": "f.txt", "path": "/s/f.txt"}
    httpx_mock.add_response(method="GET", url=f"{API}/data/{FILE}", json=attributes)
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), url=f"{API}/data/{FILE}/content")
    httpx_mock.add_response(method="GET", url=f"{API}/data/{FILE}/content", text="abc")

    is_error, text = await call(mcp, "download_file", file_id_or_path=FILE)

    assert is_error is False, text
    assert '"content":"abc"' in text


# --- the second try fails too ---------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_second_failure_is_told_as_before_and_that_nothing_changed(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    for _ in range(2):
        httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="POST", url=LOOKUP)

    is_error, text = await call(mcp, READ, file_id_or_path="/s/f.txt")

    assert is_error is True
    assert text == f"{TIMED_OUT}. {SAID}"
    assert len(httpx_mock.get_requests()) == 2  # never a third


@pytest.mark.asyncio
async def test_the_same_call_failing_again_is_told_to_stop(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """Bielik made one call 38 times running: each time it was told that it could."""
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="POST", url=LOOKUP, is_reusable=True)
    other = f"{API}/lookup-file-id/%2Fs%2Fg.txt"
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="POST", url=other, is_reusable=True)
    asked = {"file_id_or_path": "/s/f.txt", "metadata_types": ["json"]}
    ends = []
    async with Client(mcp) as client:
        for arguments in (asked, asked, asked, {**asked, "file_id_or_path": "/s/g.txt"}):
            result = await client.call_tool(READ, arguments, raise_on_error=False)
            ends.append(result.content[0].text.partition("(service: oneprovider). ")[2])
        assert ends == [SAID, STOP, STOP, SAID]  # another call has not failed yet

        httpx_mock.reset()
        found(httpx_mock)
        metadata(httpx_mock)
        await client.call_tool(READ, asked)
        httpx_mock.add_exception(
            httpx.ReadTimeout("slow"), method="POST", url=LOOKUP, is_reusable=True
        )
        result = await client.call_tool(READ, asked, raise_on_error=False)
    assert result.content[0].text.endswith(SAID)  # it has worked since


@pytest.mark.asyncio
async def test_another_session_has_not_failed_yet(mcp: FastMCP, httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="POST", url=LOOKUP, is_reusable=True)
    for _ in range(2):
        _, text = await call(mcp, READ, file_id_or_path="/s/f.txt")
        assert text.endswith(SAID)


def test_what_says_that_nothing_was_changed() -> None:
    before = "Nothing was changed; the same call can be made again."  # in stored records
    for end in (SAID, STOP, before):
        assert tool_call.changed_nothing(f"{TIMED_OUT}. {end}")
    assert not tool_call.changed_nothing(TIMED_OUT)
    assert not tool_call.changed_nothing(f"{SAID} [{TIMED_OUT}]")


@pytest.mark.asyncio
async def test_a_write_not_yet_sent_when_its_lookup_fails_changed_nothing(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    for _ in range(2):
        httpx_mock.add_exception(
            httpx.ReadTimeout("slow"), method="POST", url=f"{API}/lookup-file-id/%2Fs"
        )

    is_error, text = await call(mcp, "create_file", path="/s/f.txt", content="x")

    assert is_error is True and text.endswith(f"timeout (service: oneprovider). {SAID}")
    # the harness counts a write that timed out as one that may have been made, but not this
    failed = CallRecord(index=0, tool="create_file", arguments={}, started_at=0.0, error=text)
    assert not unconfirmed(failed)
    failed.error = text.removesuffix(f". {SAID}")
    assert unconfirmed(failed)


@pytest.mark.asyncio
async def test_what_the_service_answers_the_second_time_is_what_is_told(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="POST", url=LOOKUP)
    httpx_mock.add_response(method="POST", url=LOOKUP, status_code=500, json={"error": {}})

    is_error, text = await call(mcp, READ, file_id_or_path="/s/f.txt")

    assert is_error is True and "status=500" in text and SAID not in text


# --- never repeated -------------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [400, 404, 429, 500, 503, 504])
async def test_an_answer_is_never_asked_for_again(
    mcp: FastMCP, httpx_mock: HTTPXMock, status: int
) -> None:
    httpx_mock.add_response(method="POST", url=LOOKUP, status_code=status, json={"error": {}})

    is_error, text = await call(mcp, READ, file_id_or_path="/s/f.txt")

    assert is_error is True and SAID not in text
    assert sent(httpx_mock).count("POST /api/v3/oneprovider/lookup-file-id/%2Fs%2Ff.txt") == 1


@pytest.mark.asyncio
async def test_a_certificate_that_is_refused_is_refused_again(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    refused = httpx.ConnectError("bad certificate")
    refused.__cause__ = ssl.SSLCertVerificationError("bad certificate")
    httpx_mock.add_exception(refused, method="POST", url=LOOKUP)

    is_error, text = await call(mcp, READ, file_id_or_path="/s/f.txt")

    assert is_error is True and "tls_error" in text and SAID not in text
    assert len(httpx_mock.get_requests()) == 1


@pytest.mark.asyncio
async def test_a_write_is_never_made_twice_nor_said_to_have_changed_nothing(
    mcp: FastMCP, httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Where its answer was lost, and what is there cannot be read."""
    httpx_mock.add_response(method="GET", json={"a": 1})  # what the file had, for the merge
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="PUT")
    monkeypatch.setattr(lost_writes, "LOOK_S", 0)

    is_error, text = await call(
        mcp, "set_file_metadata", file_id_or_path=FILE, metadata_type="json", metadata="{}"
    )

    assert is_error is True and text.endswith("- timeout (service: oneprovider)]")
    assert "Nothing was changed" not in text
    assert [r.method for r in httpx_mock.get_requests()] == ["GET", "PUT"]


@pytest.mark.asyncio
async def test_a_read_that_fails_after_a_write_is_not_said_to_have_changed_nothing(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """The move was made; the lookup of the moved file then fails twice."""
    absent = {"error": {"id": "posix", "details": {"errno": "enoent"}}}
    lookup = f"{API}/lookup-file-id/%2Fs%2Fg.txt"
    httpx_mock.add_response(method="POST", url=lookup, status_code=400, json=absent)  # M-185
    httpx_mock.add_response(method="PUT", url=f"{CDMI}/s/g.txt", status_code=201)
    for _ in range(2):
        httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="POST", url=lookup)

    is_error, text = await call(mcp, "move_file", src_path="/s/f.txt", dst_path="/s/g.txt")

    assert is_error is True and "accepted the move" in text and SAID not in text


@pytest.mark.asyncio
async def test_a_read_late_in_a_call_is_not_repeated(
    mcp: FastMCP, httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The client may stop waiting. Nothing was changed all the same, and that is said."""
    clock = iter([0.0, tool_call.REPEAT_WITHIN_S + 0.1])
    monkeypatch.setattr(tool_call, "_monotonic", lambda: next(clock))
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="POST", url=LOOKUP)

    is_error, text = await call(mcp, READ, file_id_or_path="/s/f.txt")

    assert is_error is True and text == f"{TIMED_OUT}. {SAID}"
    assert len(httpx_mock.get_requests()) == 1


@pytest.mark.asyncio
async def test_outside_a_tool_call_a_request_is_made_once_and_its_error_is_as_it_was(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="POST", url=LOOKUP)

    with pytest.raises(files.OnedataApiError) as failed:
        await files.get_file_id("/s/f.txt")

    assert str(failed.value).endswith("- timeout (service: oneprovider)")
    assert len(httpx_mock.get_requests()) == 1


@pytest.mark.asyncio
async def test_a_caller_with_a_repeat_of_its_own_gets_no_second_one(httpx_mock: HTTPXMock) -> None:
    """list_space_transfers makes a transfer's failed read once more itself (M-121)."""
    path = "/s/f.txt"
    httpx_mock.add_response(url=f"{API}/data/{FILE}", json={"fileId": FILE, "path": path})
    listing = re.compile(rf"{re.escape(API)}/spaces/{SPACE}/transfers\?.*")
    for ids in ([], ["t1"], []):
        httpx_mock.add_response(url=listing, json={"transfers": ids, "nextPageToken": None})
    for _ in range(2):
        httpx_mock.add_exception(httpx.ReadTimeout("slow"), url=f"{API}/transfers/t1")
    token = tool_call._CURRENT.set(tool_call.ToolCall(started=tool_call._monotonic()))
    try:
        await transfers_of_file(SPACE, FILE)
    finally:
        tool_call._CURRENT.reset(token)

    assert sum(s.endswith("/transfers/t1") for s in sent(httpx_mock)) == 2


@pytest.mark.asyncio
async def test_a_tools_own_time_limit_cuts_the_second_try_as_it_cut_the_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The readiness tools, a filtered listing and a reported copy give a read what is left."""
    tries: list[str] = []

    async def slow(*_: object) -> httpx.Response:
        tries.append("try")
        if len(tries) == 1:
            raise httpx.ReadTimeout("slow")
        await asyncio.sleep(30)
        raise AssertionError("not cut")

    monkeypatch.setattr("onedata_mcp.utils._send", slow)
    token = tool_call._CURRENT.set(tool_call.ToolCall(started=tool_call._monotonic()))
    try:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(files.get_file_id("/s/f.txt"), 0.2)
    finally:
        tool_call._CURRENT.reset(token)
    assert len(tries) == 2


# --- which requests only read ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "reads"),
    [
        ("GET", "/data/x/distribution", True),
        ("POST", "/lookup-file-id/%2Fs%2Ff", True),
        ("POST", "/spaces/marketplace/list", True),
        ("POST", "/spaces/s1/evaluate_qos_expression", True),
        ("POST", "/spaces/s1/x/evaluate_qos_expression", False),
        ("POST", "/lookup-file-id/%2Fs/children", False),
        ("POST", "/harvesters/h/indices/i/query", False),  # its method and path are the caller's
        ("POST", "/transfers", False),
        ("POST", "/qos_requirements", False),
        ("POST", "/data/x/children", False),
        ("PUT", "/data/x/metadata/json", False),
        ("DELETE", "/data/x", False),
    ],
)
def test_only_a_get_and_three_lookups_are_known_to_change_nothing(
    method: str, path: str, reads: bool
) -> None:
    assert tool_call.only_reads(method, path) is reads


def test_no_other_code_sends_a_request_unnoticed() -> None:
    """A client of its own must say what it sends (`note_request`): request()'s, download_file's
    and move_file's do."""
    root = Path(tool_call.__file__).parent
    places = {
        str(p.relative_to(root)): n
        for p in root.rglob("*.py")
        if (n := p.read_text(encoding="utf-8").count("httpx.AsyncClient("))
    }
    assert places == {"utils.py": 1, "api/files.py": 2}


# --- beside the middleware that answers a wrong input name (M-133) --------------------------------


def test_the_server_and_the_panels_in_process_server_have_the_same_two_in_one_order() -> None:
    from onedata_mcp.main import mcp as main

    for server in (main, build_app()):
        ours = [type(m) for m in server.middleware if isinstance(m, InputNames | ToolCalls)]
        assert ours == [InputNames, ToolCalls]


@pytest.mark.asyncio
@pytest.mark.parametrize("order", [(InputNames, ToolCalls), (ToolCalls, InputNames)])
async def test_a_wrong_input_name_causes_no_request_and_gets_its_own_answer_only(
    httpx_mock: HTTPXMock, order: tuple[type, type]
) -> None:
    """In either order: the arguments are checked before the tool runs, so nothing was sent, and
    the sentence is for a request that got no answer."""
    server = FastMCP(name="t", middleware=[make() for make in order])
    files_module.register_module(server)

    is_error, text = await call(server, READ, path="/s/f.txt")

    assert is_error is True and text.startswith(f"{READ} has no input path.")
    assert SAID not in text
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("order", [(InputNames, ToolCalls), (ToolCalls, InputNames)])
async def test_a_read_that_fails_twice_gets_the_sentence_once_and_no_word_on_inputs(
    httpx_mock: HTTPXMock, order: tuple[type, type]
) -> None:
    server = FastMCP(name="t", middleware=[make() for make in order])
    files_module.register_module(server)
    for _ in range(2):
        httpx_mock.add_exception(httpx.ReadTimeout("slow"), method="POST", url=LOOKUP)

    is_error, text = await call(server, READ, file_id_or_path="/s/f.txt")

    assert is_error is True and text == f"{TIMED_OUT}. {SAID}"
    assert len(httpx_mock.get_requests()) == 2
