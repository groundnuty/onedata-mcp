"""download_file's `first_characters`: the server cuts the text, so that no model counts (M-159).

PPAM's D3 asks for the first 50 characters of a file of 57, in 3 lines. Bielik stopped at the first
line break, Granite counted until its tokens were gone, Gemma 4 31B gave 50 in 7 of 12 replays.
The answer holds the size of the whole file, exactly the characters asked for, and a note that says
what they are. The session remembers a read only when the whole file was given: from a cut, a later
copy would look complete, or changed (M-86). Without the input nothing is different.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable

import httpx
import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from pytest_httpx import HTTPXMock

from benchmark import scenarios
from onedata_mcp.inputs import InputNames
from onedata_mcp.modules import files as files_module

ROOT = "/api/v3/oneprovider"
PATH = "/space/data.txt"
D3 = scenarios.D3.fixture.files[0].content  # 57 characters in 3 lines
A4 = "id,value\n1,42\n2,13\n"  # 19 characters
DESCRIPTION = (
    "(Optional) Return only this many characters from the start of the text. The server counts "
    "them, line breaks included."
)
NOT_TEXT = (
    "The file is not text, or not in UTF-8, so its first {n} cannot be told. content shows its "
    "bytes from the start as if they were UTF-8 text: do not give it as the file's text."
)


class Provider:
    """One file, read whole or by `Range`, and whatever is created."""

    def __init__(self) -> None:
        self.data = b""
        self.stated_size: int | None = None  # what the attributes say, where that is out of date
        self.reads: list[str | None] = []  # the Range header of each read of the content
        self.requests = 0
        self.on_range: Callable[[int], httpx.Response] | None = None

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        raw = request.url.raw_path.decode().split("?")[0][len(ROOT) :]
        if raw.startswith("/lookup-file-id/"):
            return httpx.Response(200, json={"fileId": "fid"})
        if request.method in ("PUT", "POST"):
            return httpx.Response(201, json={"fileId": "new"})
        if raw == "/data/fid":
            size = len(self.data) if self.stated_size is None else self.stated_size
            return httpx.Response(200, json={"type": "REG", "size": size})
        assert raw == "/data/fid/content", raw
        asked = request.headers.get("range")
        self.reads.append(asked)
        if asked is None:
            return httpx.Response(200, content=self.data, headers={"Content-Type": "x/y"})
        end = int(re.fullmatch(r"bytes=0-(\d+)", asked)[1]) + 1
        if self.on_range:
            return self.on_range(end)
        part = self.data[:end]
        said = f"bytes 0-{len(part) - 1}/{len(self.data)}"
        return httpx.Response(206, content=part, headers={"Content-Range": said})


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def provider(httpx_mock: HTTPXMock) -> Provider:
    p = Provider()
    httpx_mock.add_callback(p, is_reusable=True, is_optional=True)
    return p


@pytest.fixture
def mcp() -> FastMCP:
    app = FastMCP(name="onedata-mcp-test")
    app.add_middleware(InputNames())
    files_module.register_module(app)
    return app


async def _read(client: Client, first: object = None, **extra: object) -> dict:
    given = {} if first is None else {"first_characters": first}
    result = await client.call_tool("download_file", {"file_id_or_path": PATH, **given, **extra})
    assert list(json.loads(result.content[0].text)) == list(result.data)  # the order a model reads
    return result.data


async def _create(client: Client, content: str, path: str = "/space/copy.txt") -> dict:
    answer = dict((await client.call_tool("create_file", {"path": path, "content": content})).data)
    assert answer.pop("file") == path  # M-243
    return answer


# --- what the tool publishes ---------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_input_is_published_as_it_was_probed(mcp: FastMCP) -> None:
    """An optional integer: no null, no default and no bound, as the models were shown it."""
    async with Client(mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == "download_file")

    assert tool.inputSchema["properties"]["first_characters"] == {
        "type": "integer",
        "description": DESCRIPTION,
    }
    assert tool.inputSchema["required"] == ["file_id_or_path"]
    assert list(tool.inputSchema["properties"]) == ["file_id_or_path", "first_characters"]


# --- without it ----------------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", [D3.encode(), b"", b"\xff\x00", b"x" * 100_000])
async def test_without_the_input_nothing_changes(
    provider: Provider, mcp: FastMCP, raw: bytes
) -> None:
    provider.data = raw
    async with Client(mcp) as client:
        result = await client.call_tool("download_file", {"file_id_or_path": PATH})

    expected = {
        "file": PATH,
        "size_bytes": len(raw),
        "ends_with_newline": raw.endswith(b"\n"),
        "content": raw.decode("utf-8", errors="replace"),
        "content_type": "x/y",
    }
    assert json.loads(result.content[0].text) == expected
    assert list(json.loads(result.content[0].text)) == list(expected)
    assert provider.reads == [None]


@pytest.mark.asyncio
@pytest.mark.parametrize("left_out", [None, "null", "None", ""])
async def test_null_is_no_input(provider: Provider, mcp: FastMCP, left_out: object) -> None:
    """As a page token given as null (M-134): clients fill in what they leave out."""
    provider.data = D3.encode()
    async with Client(mcp) as client:
        plain = await _read(client)
        filled = await client.call_tool(
            "download_file", {"file_id_or_path": PATH, "first_characters": left_out}
        )
    assert filled.data == plain and "note" not in plain


# --- with it: the size, the characters, and what they are ----------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("text", "first", "note"),
    [
        # D3's own file and question
        (
            D3,
            50,
            "content is exactly the first 50 characters of the text, in 3 lines. Give all of it.",
        ),
        (D3, 5, "content is exactly the first 5 characters of the text. Give all of it."),
        # a cut just behind a line break: that is no further line
        (
            D3,
            12,
            "content is exactly the first 12 characters of the text, the line break at the end "
            "included. Give all of it.",
        ),
        (
            D3,
            31,
            "content is exactly the first 31 characters of the text, in 2 lines, the line break "
            "at the end included. Give all of it.",
        ),
        # a cut just before it: the text goes on
        (
            D3,
            56,
            "content is exactly the first 56 characters of the text, in 3 lines. Give all of it.",
        ),
        (D3, 1, "content is exactly the first character of the text."),
        ("\nx", 1, "content is exactly the first character of the text, a line break."),
        ("a\r\nb", 3, None),  # a CRLF is two characters and one line break
        # the whole text: as long as asked, and shorter
        (
            D3,
            57,
            "The text has exactly 57 characters; content is all of it, in 3 lines, the line break "
            "at the end included. Give all of it.",
        ),
        (
            D3,
            100,
            "The text has only 57 characters; content is all of it, in 3 lines, the line break at "
            "the end included. Give all of it.",
        ),
        ("one line", 80, "The text has only 8 characters; content is all of it."),
        (
            "one\n",
            80,
            "The text has only 4 characters; content is all of it, the line break at the end "
            "included.",
        ),
        ("x", 1, "The text has exactly 1 character; content is all of it."),
        ("x", 2, "The text has only 1 character; content is all of it."),
        ("\n", 5, "The text has only 1 character, a line break; content is all of it."),
        ("", 50, "The file is empty: it has no characters."),
        # characters, not bytes
        ("żółć i ość", 4, "content is exactly the first 4 characters of the text. Give all of it."),
        ("żółć", 4, "The text has exactly 4 characters; content is all of it."),
        ("🙂🙃🙂", 2, "content is exactly the first 2 characters of the text. Give all of it."),
        # U+2028 and a lone CR are characters, and not what is counted as a line
        (
            "a\u2028b\rc",
            4,
            "content is exactly the first 4 characters of the text. Give all of it.",
        ),
    ],
)
async def test_the_answer(
    provider: Provider, mcp: FastMCP, text: str, first: int, note: str | None
) -> None:
    provider.data = text.encode()
    async with Client(mcp) as client:
        answer = await _read(client, first)

    assert list(answer) == ["file", "size_bytes", "content", "note"]
    assert answer["size_bytes"] == len(text.encode())  # the whole file's
    assert answer["content"] == text[:first]
    if note is not None:
        assert answer["note"] == note
    assert provider.reads == [None]  # a small file is read as it always was


@pytest.mark.asyncio
async def test_an_id_read_another_way_is_said_behind_it(
    provider: Provider, mcp: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`read_as` (M-143) goes with this answer as with the other, and the input with the call that
    is made with the id that was meant."""
    from onedata_mcp import copied_ids
    from onedata_mcp.api.files import MiscopiedFileId

    provider.data, plain = D3.encode(), files_module.read_start_of_file

    async def refusing(file: str, *args: object, **kwargs: object) -> object:
        if file == "slip":
            raise MiscopiedFileId("not whole")
        return await plain("/space/data.txt", *args, **kwargs)

    async def meant(copied: str) -> dict[str, str]:
        return {"id": "fid", "path": PATH}

    async def as_given(value: str, ctx: object) -> str:
        return value

    monkeypatch.setattr(files_module, "read_start_of_file", refusing)
    monkeypatch.setattr(files_module, "_resolve_with_mcp_root", as_given)
    monkeypatch.setattr(copied_ids, "_file_meant", meant)
    async with Client(mcp) as client:
        answer = await _read(client, 5, file_id_or_path="slip")
    assert list(answer) == ["file", "size_bytes", "content", "note", "read_as"]
    assert answer["content"] == "MANIF"


# --- what is not text ----------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("raw", "first", "content", "n"),
    [
        (b"\x89PNG\r\n\x1a\n\x00\x00", 4, "\ufffdPNG", "4 characters"),
        (b"\x89PNG\r\n\x1a\n\x00\x00", 1, "\ufffd", "character"),
        ("caf\u00e9 au lait".encode("latin-1"), 6, "caf\ufffd a", "6 characters"),
        ("text\n".encode("utf-16"), 3, "\ufffd\ufffdt", "3 characters"),
        (b"\x00" * 40, 3, "\x00\x00\x00", "3 characters"),  # valid UTF-8, and no text
        (b"plain at first\xff", 5, "plain", "5 characters"),  # what was read is not text
        (b"\xff", 5, "\ufffd", "5 characters"),
        (
            b"cut short: \xc5",
            50,
            "cut short: \ufffd",
            "50 characters",
        ),  # half a character
    ],
)
async def test_what_is_not_text_is_said_to_be_none(
    provider: Provider, mcp: FastMCP, raw: bytes, first: int, content: str, n: str
) -> None:
    provider.data = raw
    async with Client(mcp) as client:
        answer = await _read(client, first)
    assert answer == {
        "file": PATH,
        "size_bytes": len(raw),
        "content": content,
        "note": NOT_TEXT.format(n=n),
    }


# --- no more is read than is needed --------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("text", "first", "asked"),
    [
        ("line\n" * 4000, 50, "bytes=0-8191"),
        ("ż" * 10_000, 50, "bytes=0-8191"),  # the range ends between characters
        ("x" + "ż" * 10_000, 50, "bytes=0-8191"),  # and inside one
        ("🙂" * 5000, 3000, "bytes=0-11999"),  # four bytes each: just enough
        ("a" + "🙂" * 5000, 3000, "bytes=0-11999"),
        ("x" * 8192, 50, None),  # small enough to be read whole
        ("x" * 9000, 3000, None),
        ("x" * 9000, 9000, None),
    ],
)
async def test_a_larger_file_is_read_in_part_and_its_size_is_the_true_one(
    provider: Provider, mcp: FastMCP, text: str, first: int, asked: str | None
) -> None:
    provider.data = text.encode()
    async with Client(mcp) as client:
        answer = await _read(client, first)
    assert provider.reads == [asked]
    assert answer["content"] == text[:first] and len(answer["content"]) == first
    assert answer["size_bytes"] == len(text.encode())
    assert answer["note"].startswith(
        "The text has exactly" if first == len(text) else "content is exactly the first"
    )


@pytest.mark.asyncio
async def test_the_size_is_the_one_told_with_the_part(provider: Provider, mcp: FastMCP) -> None:
    """The attributes may be older than what is read."""
    provider.data, provider.stated_size = b"x" * 20_000, 15_000
    async with Client(mcp) as client:
        assert (await _read(client, 50))["size_bytes"] == 20_000


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer",
    [
        lambda data, end: httpx.Response(200, content=data),  # Range not heeded
        lambda data, end: httpx.Response(206, content=data[:end]),  # no size told
        lambda data, end: httpx.Response(
            206, content=data[:end], headers={"Content-Range": f"bytes 0-{end - 1}/*"}
        ),
        lambda data, end: httpx.Response(  # not the part asked for
            206, content=data[5:end], headers={"Content-Range": f"bytes 5-{end - 1}/{len(data)}"}
        ),
        lambda data, end: httpx.Response(416),
    ],
    ids=["whole", "no-size", "size-unknown", "another-part", "refused"],
)
async def test_an_answer_that_is_no_such_part_is_never_taken_for_one(
    provider: Provider, mcp: FastMCP, answer: Callable
) -> None:
    provider.data = ("line\n" * 4000).encode()
    provider.on_range = lambda end: answer(provider.data, end)
    async with Client(mcp) as client:
        got = await _read(client, 7)
    assert (got["size_bytes"], got["content"]) == (20_000, "line\nli")
    assert provider.reads[0] == "bytes=0-8191" and provider.reads[1:] in ([], [None])


@pytest.mark.asyncio
async def test_a_file_that_shrank_is_whole(provider: Provider, mcp: FastMCP) -> None:
    provider.data, provider.stated_size = D3.encode(), 50_000
    async with Client(mcp) as client:
        answer = await _read(client, 100)
    assert answer["size_bytes"] == 57 and answer["note"].startswith("The text has only 57 ")


@pytest.mark.asyncio
async def test_the_limit_of_5_mb_stays(provider: Provider, mcp: FastMCP) -> None:
    provider.stated_size = 6 * 1024 * 1024
    async with Client(mcp) as client:
        with pytest.raises(ToolError, match="6291456 bytes, over this tool's limit of 5242880"):
            await _read(client, 50)
    assert provider.reads == []


# --- values that are no such number --------------------------------------------------------------

REFUSED = "first_characters must be a whole number, 1 or more (got {}). "
WHOLE = f'For the whole text leave it out: file_id_or_path="{PATH}".'
FIRST_50 = (
    f'For the first 50 characters, the call is: file_id_or_path="{PATH}", first_characters=50.'
)


@pytest.mark.asyncio
@pytest.mark.parametrize("given", [50, "50", " 50 ", 50.0, "50.0"])
async def test_a_number_given_as_text_is_read_as_one(
    provider: Provider, mcp: FastMCP, given: object
) -> None:
    provider.data = D3.encode()
    async with Client(mcp) as client:
        assert (await _read(client, given))["content"] == D3[:50]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("given", "answer"),
    [
        (0, REFUSED.format("0") + WHOLE),
        ("0", REFUSED.format("'0'") + WHOLE),
        (-50, REFUSED.format("-50") + FIRST_50),
        ("-50", REFUSED.format("'-50'") + FIRST_50),
        ("50 characters", REFUSED.format("'50 characters'") + FIRST_50),
        ("50chars", REFUSED.format("'50chars'") + FIRST_50),
        # no number that is certain: none is made up
        (2.5, REFUSED.format("2.5") + WHOLE),
        ("fifty", REFUSED.format("'fifty'") + WHOLE),
        ("1,000", REFUSED.format("'1,000'") + WHOLE),
        (True, REFUSED.format("True") + WHOLE),
        ([50], REFUSED.format("[50]") + WHOLE),
        ({"n": 50}, REFUSED.format("{'n': 50}") + WHOLE),
    ],
)
async def test_a_value_that_makes_no_sense_is_refused_with_the_call(
    provider: Provider, mcp: FastMCP, given: object, answer: str
) -> None:
    async with Client(mcp) as client:
        with pytest.raises(ToolError) as refused:
            await _read(client, given)
    assert str(refused.value).endswith(answer) and "pydantic" not in str(refused.value)
    assert provider.requests == 0


@pytest.mark.asyncio
async def test_a_long_value_and_a_long_path_are_not_repeated(
    provider: Provider, mcp: FastMCP
) -> None:
    async with Client(mcp) as client:
        with pytest.raises(ToolError) as refused:
            await _read(client, "x" * 5000, file_id_or_path="/space/" + "y" * 5000)
    assert len(str(refused.value)) < 500


@pytest.mark.asyncio
async def test_a_name_slightly_wrong_is_answered_with_the_call(mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        with pytest.raises(ToolError) as refused:
            await client.call_tool("download_file", {"file_id_or_path": PATH, "characters": "50"})
    assert str(refused.value).endswith(
        "Its inputs are: file_id_or_path, first_characters. The closest is first_characters. "
        f'Corrected, the call is: file_id_or_path="{PATH}", first_characters=50.'
    )


# --- what the session remembers (M-86) -----------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("first", "written"),
    [
        (18, A4[:18]),  # all but the last newline: asked for, and not lost
        (18, A4[:17]),
        (14, A4[:14]),  # a cut that ends with a line break
        (14, A4[:13]),  # the same without it: nothing the server gave whole
    ],
)
async def test_what_was_cut_makes_no_later_copy_look_different(
    provider: Provider, mcp: FastMCP, first: int, written: str
) -> None:
    provider.data = A4.encode()
    async with Client(mcp) as client:
        assert (await _read(client, first))["content"] == A4[:first]
        made = await _create(client, written)
    assert list(made) == ["fileId", "size_bytes", "ends_with_newline"]


@pytest.mark.asyncio
async def test_what_was_cut_makes_no_later_copy_look_complete(
    provider: Provider, mcp: FastMCP
) -> None:
    """The file was read whole, and then cut just before its last newline. A copy without that
    newline is still not the file, although it is what the second read gave."""
    provider.data = A4.encode()
    async with Client(mcp) as client:
        await _read(client)
        await _read(client, 18)
        made = await _create(client, A4[:18])
    assert made["differs"].startswith(f"These 18 bytes are the content of {PATH} without its last")


@pytest.mark.asyncio
async def test_a_part_of_a_larger_file_is_never_remembered(
    provider: Provider, mcp: FastMCP
) -> None:
    provider.data = ("x" * 8191 + "\n" + "y" * 5000).encode()  # the part read ends with a newline
    async with Client(mcp) as client:
        await _read(client, 50)
        made = await _create(client, "x" * 8191)
    assert provider.reads == ["bytes=0-8191"] and "differs" not in made


@pytest.mark.asyncio
@pytest.mark.parametrize("first", [19, 100])
async def test_the_whole_text_is_remembered_as_ever(
    provider: Provider, mcp: FastMCP, first: int
) -> None:
    provider.data = A4.encode()
    async with Client(mcp) as client:
        await _read(client, first)
        made = await _create(client, A4[:18])
    assert made["differs"].startswith(f"These 18 bytes are the content of {PATH} without its last")
