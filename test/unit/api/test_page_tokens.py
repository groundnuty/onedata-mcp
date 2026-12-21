"""M-110 (batch 8, design/28): a directory listing's page token read as incomplete from the token
alone, and said so when the provider fails on it.

25.0 writes the token as base64url, without padding, of `term_to_binary` of its
`#pagination_token{}` record (op-worker 25.0, `file_listing:encode_pagination_token/1`). A term in
that format is self-delimiting, so the first characters of a whole token decode to a term that
ends early. Nothing is remembered between calls. The tokens are recorded ones
(`hpc4-backfill-files-granite` LCp #0; `smoke-last-1` and `gemma-backfill-files` LCp).
"""

from __future__ import annotations

import base64
import json
from urllib.parse import quote

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import files
from onedata_mcp.api.page_tokens import listing_token_is_incomplete
from onedata_mcp.modules import files as files_module
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from onedata_mcp.utils import OnedataApiError
from test.unit.object_ids import object_id

# The first page's token of LCp #0, as the provider gave it (155 characters), and the first 72
# characters of it, which Granite sent back (16 of 16 of its tokens were cut so)
WHOLE = (
    "g2gEZAAQcGFnaW5hdGlvbl90b2tlbmgDZAAKbGlzdF9pbmRleG0AAAAMYWNxXzAwMTAuZGF0bQAAACZiZmU2YTgxOD"
    "lhNDk4NzU4MmZhNDgwOTEwYzUwOWM3ZmNoYWE3NmQACXVuZGVmaW5lZGQABG1vcmU"
)
GRANITE = WHOLE[:72]
# Gemma's copy with one character changed (`G0AAAAM` to `G1AAAAM`): the name's length then reads
# 1 GiB, no size a token holds (`smoke-last-1` LCp #0)
GEMMA_CHANGED = WHOLE[:50] + "1" + WHOLE[51:]
# Gemma's copy with 12 characters lost from the middle (`gemma-backfill-files` LCp #4)
GEMMA_MIDDLE_LOST = (
    "g2gEZAAQcGFnaW5hdGlvbl90b2tlbmgDZAAKbGlzdF9pbmRexzAwMzAuZGF0bQAAACZiZmU2YTgxODlhNDk4NzU4Mm"
    "ZhNDgwOTEwYzUwOWM3ZmNoYWE3NmQACXVuZGVmaW5lZGQABG1vcmU"
)

API = "https://provider.example/api/v3/oneprovider"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
DIR = object_id(f"guid#0cb444f249735948f20eaf93a2dfe54bch3e33#{SPACE_ID}".encode())
DIR_PATH = "/omcp-granite/logs-kkmfcdehbmae"
# Onedata 25.0's answer to a token it cannot decode, as recorded (LCp #0)
SERVER_ERROR = {
    "error": {
        "id": "internalServerError",
        "details": {"reference": None},
        "description": "The server has encountered an error while processing this request.",
    }
}
OLD_HINT = (
    "The provider failed on this page token. A token is valid only as returned in the previous "
    "page's nextPageToken; to start over, list again without a token."
)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _binary(value: bytes) -> bytes:
    return b"m" + len(value).to_bytes(4, "big") + value


def _atom(name: str) -> bytes:
    return b"d" + len(name).to_bytes(2, "big") + name.encode()


def test_the_recorded_token_decodes_to_the_record_25_0_writes() -> None:
    """The token's own form, against op-worker 25.0's encoder: the record, the last index's file
    name and tree id, no datastore token, more to come."""
    data = base64.urlsafe_b64decode(WHOLE + "=" * (-len(WHOLE) % 4))
    expected = (
        b"\x83h\x04"
        + _atom("pagination_token")
        + b"h\x03"
        + _atom("list_index")
        + _binary(b"acq_0010.dat")
        + _binary(b"bfe6a8189a4987582fa480910c509c7fchaa76")
        + _atom("undefined")
        + _atom("more")
    )
    assert data == expected


def test_a_whole_token_is_not_incomplete() -> None:
    assert listing_token_is_incomplete(WHOLE) is False


def test_granites_72_characters_are_incomplete() -> None:
    assert listing_token_is_incomplete(GRANITE) is True


@pytest.mark.parametrize("length", range(2, len(WHOLE)))
def test_every_strict_prefix_of_a_whole_token_is_incomplete(length: int) -> None:
    """The format is self-delimiting: the first characters of a token end inside its term,
    whatever the length, a length of 4n+1 included (its last character holds no whole byte)."""
    assert listing_token_is_incomplete(WHOLE[:length]) is True


@pytest.mark.parametrize(
    "token",
    [
        GEMMA_CHANGED,  # a size no token holds: a changed character, not lost ones
        GEMMA_MIDDLE_LOST,  # decodes to bytes no term starts with there: not judged
        WHOLE + "A",  # a whole term and more
        WHOLE + "==",  # padding is not mochiweb's form
        "tok-2",
        "",
        "g",
        "not a token at all!",
        # the recursive listing's form: base64url of a JSON object, not a term
        _b64(json.dumps({"nodeId": "abc", "startAfter": "acq_0010.dat"}).encode()),
        _b64(json.dumps({"nodeId": "abc", "startAfter": "acq_0010.dat"}).encode())[:40],
        # 25.0's other forms of the record: no last index, a datastore token, a done listing
        _b64(b"\x83h\x04" + _atom("pagination_token") + _atom("undefined") * 2 + _atom("more")),
        _b64(
            b"\x83h\x04"
            + _atom("pagination_token")
            + _atom("undefined")
            + _binary(b"ds-token")
            + _atom("done")
        ),
        "A" * 5000,  # longer than any token judged
    ],
)
def test_anything_else_is_not_called_incomplete(token: str) -> None:
    assert listing_token_is_incomplete(token) is False


def test_the_other_forms_of_the_record_are_incomplete_when_cut() -> None:
    record = _atom("pagination_token") + _atom("undefined") + _binary(b"ds") + _atom("done")
    token = _b64(b"\x83h\x04" + record)
    assert listing_token_is_incomplete(token) is False
    assert listing_token_is_incomplete(token[:-3]) is True


def test_deeply_nested_input_is_not_judged() -> None:
    assert listing_token_is_incomplete(_b64(b"\x83" + b"h\x01" * 200)) is False


# --- list_children: the hint when the provider fails on the token ------------------------------


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def mcp() -> FastMCP:
    server = FastMCP(name="onedata-mcp-test")
    files_module.register_module(server)
    return server


def _lookup(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{API}/lookup-file-id/{quote(DIR_PATH, safe='')}",
        json={"fileId": DIR},
    )


async def _call(mcp: FastMCP, arguments: dict) -> str:
    async with Client(mcp) as client:
        result = await client.call_tool("list_children", arguments, raise_on_error=False)
    assert result.is_error is True
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return text.removeprefix("Error calling tool 'list_children': ")


@pytest.mark.asyncio
async def test_granites_token_is_said_to_be_incomplete(mcp: FastMCP, httpx_mock: HTTPXMock) -> None:
    """LCp #0's second call: the first 72 characters of the token, a 500 from the provider. One
    request to the provider, as before; the fact first, then Onedata's own message."""
    _lookup(httpx_mock)
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", status_code=500, json=SERVER_ERROR
    )

    text = await _call(mcp, {"parent_id_or_path": DIR_PATH, "token": GRANITE})

    assert text.startswith(
        "The provider failed on this page token, and the token is incomplete: it is 72 "
        "characters, and decoded, its data stop part way through. Send back the previous page's "
        "nextPageToken exactly as it was given, every character; to start over, list again "
        "without a token. ["
    )
    assert "(status=500)" in text and "provider.example" not in text
    (listing,) = [r for r in httpx_mock.get_requests() if r.url.path.endswith("/children")]
    assert json.loads(listing.content)["token"] == GRANITE
    hint = text.split(" [", 1)[0]
    assert [name for name in ALL_KNOWN | FLAG_GATED if name in hint] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("token", [WHOLE, GEMMA_CHANGED, GEMMA_MIDDLE_LOST, "tok-2"])
async def test_a_token_not_read_as_incomplete_keeps_the_old_words(
    mcp: FastMCP, httpx_mock: HTTPXMock, token: str
) -> None:
    _lookup(httpx_mock)
    httpx_mock.add_response(
        method="GET", url=f"{API}/data/{DIR}/children", status_code=500, json=SERVER_ERROR
    )

    text = await _call(mcp, {"parent_id_or_path": DIR_PATH, "token": token})

    assert text.startswith(OLD_HINT + " [")


@pytest.mark.asyncio
async def test_an_incomplete_token_is_still_sent_to_the_provider_and_a_good_answer_returned(
    httpx_mock: HTTPXMock,
) -> None:
    """Nothing is refused for its form: the check runs only on the provider's failure, so a
    token another version writes differently is never stopped."""
    page = {"children": [], "isLast": True, "nextPageToken": None}
    httpx_mock.add_response(method="GET", url=f"{API}/data/{DIR}/children", json=page)

    body = await files.list_children(DIR, attributes=["name"], limit=10, offset=0, token=GRANITE)

    assert body["children"] == []


@pytest.mark.asyncio
async def test_another_failure_with_an_incomplete_token_is_not_put_on_the_token(
    httpx_mock: HTTPXMock,
) -> None:
    """A 403 is about access, not the token: it passes on as before."""
    httpx_mock.add_response(
        method="GET",
        url=f"{API}/data/{DIR}/children",
        status_code=403,
        json={"error": {"id": "forbidden", "description": "Not allowed."}},
    )
    httpx_mock.add_response(method="GET", url=f"{API}/spaces", json=[], is_optional=True)

    with pytest.raises(OnedataApiError) as excinfo:
        await files.list_children(DIR, attributes=["name"], limit=10, offset=0, token=GRANITE)

    assert "incomplete" not in str(excinfo.value)
