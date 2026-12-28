"""Live test of `get_file_attributes`, `list_children`, `create_directory` and `copy_file` against
the LOCAL Compose federation (design/13, design/14, design/15, design/39).

Skipped unless ONEDATA_MCP_LIVE_FILES=1. With it set, the test REFUSES to run (it fails) unless
the Oneprovider host, and the Onezone host when one is set, is `127.0.0.1`, `localhost` or ends
in `.datahub.test` AND resolves only to loopback addresses (a `*.datahub.test` name mapped to any
other address is refused): it creates and deletes files and directories, and must never touch
production. Once the check passes, name resolution for those hosts is pinned to the addresses
that were checked and proxy variables are ignored, so the connection cannot go anywhere else
(the guard is shared with the other live tests: test/live/local_federation.py).

    make test-files-live      the usual ONEDATA_* variables, set by hand
    make valfed-files-live    against the project's own federation, in its space omcp-live

Environment (the usual four, plus the space to work in):

    ONEDATA_ONEPROVIDER_HOST, ONEDATA_ONEPROVIDER_TOKEN
    ONEDATA_ONEZONE_HOST, ONEDATA_ONEZONE_TOKEN
    ONEDATA_MCP_LIVE_FILES_SPACE   name of a space the local provider supports

Everything is made under one probe directory, `/<space>/files-live-<time>-<hex>`, which the test
creates exclusively (a taken name is retried, never adopted) and deletes by its id at the end; a
failed deletion is reported. The tools are called through an in-process MCP client, so what is
checked is what a model gets: the answer on success and the error text on failure. Each test
PRINTS what the unit tests cannot pin (they use fakes; the swagger gives only statuses): the real
error bodies, the form of `posixPermissions`, the unit of the times, the order of a listing. The
failure contracts expected of 25.0 are asserted and marked `TODO(first live run)`: pin them, or
correct them, from what the first run prints.
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import time
from urllib.parse import quote

import pytest
import pytest_asyncio
from fastmcp import Client, FastMCP

from onedata_mcp.api import files as files_api
from onedata_mcp.api.files import create_file, delete_file, get_file_id, list_children
from onedata_mcp.config import get_oneprovider_config
from onedata_mcp.modules import files as files_module
from onedata_mcp.small_model_gates import GATES_ENV
from onedata_mcp.utils import OnedataApiError, request
from test.live.local_federation import enforce_local_federation
from test.unit.k2val.fakefed import ATTRIBUTES
from test.unit.k2val.test_fakefed_as_25_0 import ANSWERED

ENABLE = "ONEDATA_MCP_LIVE_FILES"
SPACE_ENV = "ONEDATA_MCP_LIVE_FILES_SPACE"
PROBE_TRIES = 5
WHAT = "the live file-tools test writes files and directories"
# What a made-up pagination token must answer. The swagger lists 400 ("Invalid request") for the
# listing and gives no error id. TODO(first live run): confirm the status, and set the id from
# what the first run prints; an unrelated server error then cannot pass as "a bad token".
BAD_TOKEN_STATUS = 500  # seen live, 25.0, 2026-11-21
BAD_TOKEN_ERROR_ID: str | None = "internalServerError"  # seen live, 2026-11-21

pytestmark = pytest.mark.skipif(
    os.environ.get(ENABLE) != "1", reason=f"live test: set {ENABLE}=1 (local Compose only)"
)


def federation_urls() -> dict[str, str]:
    urls = {"ONEDATA_ONEPROVIDER_HOST": os.environ.get("ONEDATA_ONEPROVIDER_HOST", "")}
    if os.environ.get("ONEDATA_ONEZONE_HOST"):
        urls["ONEDATA_ONEZONE_HOST"] = os.environ["ONEDATA_ONEZONE_HOST"]
    return urls


def enforce_local(monkeypatch: pytest.MonkeyPatch, resolve=socket.getaddrinfo) -> None:  # noqa: ANN001
    """The shared guard over every host this test uses (`resolve` is for the unit tests)."""
    enforce_local_federation(monkeypatch, federation_urls(), resolve, what=WHAT)


@pytest.fixture(autouse=True)
def _local_federation_only(monkeypatch: pytest.MonkeyPatch) -> None:
    enforce_local(monkeypatch)


@pytest.fixture
def space() -> str:
    name = os.environ.get(SPACE_ENV, "").strip()
    if not name:
        pytest.fail(f"{SPACE_ENV} must name a space the local provider supports", pytrace=False)
    return name


@pytest.fixture
def files_mcp() -> FastMCP:
    mcp = FastMCP(name="onedata-mcp-live-files")
    files_module.register_module(mcp)
    return mcp


async def _new_probe_directory(space: str) -> tuple[str, str]:
    """A directory made EXCLUSIVELY under the space root, and its id. `POST /data/{root}/children`
    with `type=DIR` fails when the name is taken, so a directory that was already there is never
    adopted (and later deleted): a taken name is retried with a fresh one."""
    config = get_oneprovider_config()
    root_id = await get_file_id(f"/{space}")
    for _ in range(PROBE_TRIES):
        name = f"files-live-{int(time.time())}-{secrets.token_hex(4)}"
        try:
            made = await request(
                config,
                "POST",
                f"/data/{quote(root_id, safe='')}/children",
                params={"name": name, "type": "DIR"},
            )
        except OnedataApiError as e:
            status = (e.response or {}).get("status_code")
            if e.errno == "eexist" or status == 409:
                continue  # taken: never adopt it
            raise
        return f"/{space}/{name}", made["body"]["fileId"]
    pytest.fail(f"no free probe directory name in {space} after {PROBE_TRIES} tries")


@pytest_asyncio.fixture
async def probe(space: str):
    """A probe directory this test made exclusively, with `seed.txt` in it. It is deleted
    afterwards by the id it was made with, never by path, and a failed deletion fails the test's
    teardown: it is reported, not hidden."""
    path, probe_id = await _new_probe_directory(space)
    try:
        await create_file(f"{path}/seed.txt", "seed\n")
        yield path
    finally:
        await delete_file(probe_id)


async def _call(mcp: FastMCP, tool: str, arguments: dict):
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return result, text


def _payload(result, text: str):
    if isinstance(result.structured_content, dict):
        return result.structured_content
    return json.loads(text)


async def set_mode(path: str, mode: str) -> None:
    """`PUT /data/{id}` with `posixPermissions` (swagger `set_attr`): the panel's FA fixtures
    set modes this way, at the owner provider."""
    file_id = await get_file_id(path)
    await request(
        get_oneprovider_config(), "PUT", f"/data/{file_id}", json_body={"posixPermissions": mode}
    )


# =============================================================================================
# get_file_attributes (design/13)
# =============================================================================================


@pytest.mark.asyncio
async def test_attributes_by_path_and_by_id_after_a_mode_is_set(
    files_mcp: FastMCP, probe: str
) -> None:
    """The FA scenarios set modes 644 and 600 on small files and ask which file differs: the mode
    must read back, by path and by id, at the provider the agent uses."""
    path = f"{probe}/mode-probe.dat"
    file_id = await create_file(path, "0123456789")
    await set_mode(path, "600")

    result, text = await _call(files_mcp, "get_file_attributes", {"file_id_or_path": path})

    assert result.is_error is False, text
    by_path = _payload(result, text)
    print(f"default attributes of a file: {by_path}")
    assert by_path["type"] == "REG" and by_path["size"] == 10
    print(f"posixPermissions after setting '600': {by_path['posixPermissions']!r}")
    assert by_path["posixPermissions"] in {"600", "0600"}, by_path

    result, text = await _call(
        files_mcp,
        "get_file_attributes",
        {"file_id_or_path": file_id, "attributes": ["name", "posixPermissions", "creationTime"]},
    )
    assert result.is_error is False, text
    by_id = _payload(result, text)
    assert by_id["name"] == "mode-probe.dat"
    assert by_id["posixPermissions"] == by_path["posixPermissions"]
    print(f"creationTime {by_id['creationTime']} (seconds if ~1.7e9, milliseconds if ~1.7e12)")


@pytest.mark.asyncio
async def test_attributes_of_a_directory(files_mcp: FastMCP, probe: str) -> None:
    result, text = await _call(files_mcp, "get_file_attributes", {"file_id_or_path": probe})

    assert result.is_error is False, text
    attrs = _payload(result, text)
    print(f"default attributes of a directory: {attrs}")
    assert attrs["type"] == "DIR"


@pytest.mark.asyncio
async def test_attributes_given_as_json_text_reach_onedata_as_a_list(
    files_mcp: FastMCP, probe: str
) -> None:
    result, text = await _call(
        files_mcp,
        "get_file_attributes",
        {"file_id_or_path": f"{probe}/seed.txt", "attributes": '["size", "mtime"]'},
    )

    assert result.is_error is False, text
    # The JSON-text list reached Onedata as a list: exactly its names came back, plus `name`,
    # which the tool asks for beside any list (M-33).
    assert set(_payload(result, text)) == {"size", "mtime", "name"}


@pytest.mark.asyncio
async def test_attribute_errors_as_the_model_reads_them(files_mcp: FastMCP, probe: str) -> None:
    """Prints each error text; asserts the hint where this server adds one."""
    missing = f"{probe}/no-such-file.dat"
    result, text = await _call(files_mcp, "get_file_attributes", {"file_id_or_path": missing})
    print(f"missing path answered: {text}")
    # TODO(first live run): pin 25.0's status and error id, printed above. Expected: a
    # structured not-found ('Path "..." not found'); a bare 404 gives the possible causes.
    assert result.is_error is True and ("not found" in text or "answered 404" in text)

    # A copy of a real id that lost its last two characters: read as the one id it can be, by the
    # checksum in its header (M-143), and the answer says so.
    real_id = await get_file_id(f"{probe}/seed.txt")
    result, text = await _call(files_mcp, "get_file_attributes", {"file_id_or_path": real_id[:-2]})
    print(f"id without its last two characters answered: {text}")
    assert result.is_error is False, text
    assert "was not a valid file id" in text and '"name":"seed.txt"' in text

    # One that lost more than that (a model drops characters from the 180 it copies): refused
    # here, before any request, as one that cannot be whole.
    truncated = real_id[:-20]
    result, text = await _call(files_mcp, "get_file_attributes", {"file_id_or_path": truncated})
    print(f"truncated id answered: {text}")
    assert result.is_error is True
    # M-69: the copy's header kept its place, so the refusal states the length it gives.
    assert (
        f"is {len(truncated)} characters, while its header gives {len(real_id)}: characters were "
        "lost or added in copying, or the header itself was changed. This check never refuses a "
        "file id exactly as Onedata 25.0 writes it, so this value is not an exact copy of a "
        "valid Onedata file id." in text
    )

    # M-51: the real id put under its directory as a path, as Qwen3-Coder did in FAi. Looked up
    # (read-only); 25.0 finds nothing there, and the not-found answer says the last part is a
    # file id where a name belongs.
    under_dir = f"{probe}/{real_id}"
    result, text = await _call(files_mcp, "get_file_attributes", {"file_id_or_path": under_dir})
    print(f"an id under its directory answered: {text}")
    assert result.is_error is True
    assert "is a file id, not a name" in text, text

    # One digit of its uuid changed: the checksum leaves one id it can be (M-143), and the answer
    # says that the value was read as that one.
    index = 27  # 16 header digits, 10 for "guid#": the first uuid byte is digits 26-27
    changed = real_id[:index] + ("5" if real_id[index] != "5" else "6") + real_id[index + 1 :]
    result, text = await _call(files_mcp, "get_file_attributes", {"file_id_or_path": changed})
    print(f"id with one digit changed answered: {text}")
    assert result.is_error is False, text
    assert "was not a valid file id" in text and '"name":"seed.txt"' in text

    result, text = await _call(
        files_mcp,
        "get_file_attributes",
        {"file_id_or_path": f"{probe}/seed.txt", "attributes": ["owner"]},
    )
    print(f"unknown attribute name answered: {text}")
    # TODO(first live run): pin 25.0's status and error id, printed above.
    assert result.is_error is True and "ownerUserId" in text  # Onedata's list of allowed names

    result, text = await _call(
        files_mcp,
        "get_file_attributes",
        {"file_id_or_path": f"{probe}/seed.txt", "attributes": ["mode"]},
    )
    assert result.is_error is True and "mode->posixPermissions" in text


# =============================================================================================
# list_children (design/14)
# =============================================================================================


async def _all_pages(mcp: FastMCP, path: str, **arguments) -> tuple[list[dict], int]:
    """Every entry, page by page with the token; and how many pages it took."""
    entries: list[dict] = []
    token = None
    pages = 0
    while True:
        args = {"parent_id_or_path": path, **arguments}
        if token:
            args["token"] = token
        result, text = await _call(mcp, "list_children", args)
        assert result.is_error is False, text
        page = _payload(result, text)
        pages += 1
        entries += page["children"]
        if page["isLast"]:
            return entries, pages
        assert page["nextPageToken"] and page["nextPageToken"] != token, page
        token = page["nextPageToken"]
        assert pages < 10, "no end to the listing"


@pytest.mark.asyncio
async def test_a_directory_longer_than_one_page_is_listed_with_the_token(
    files_mcp: FastMCP, probe: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LCp's shape: 11 files and 3 subdirectories (two empty), 14 entries for a page of 10. It
    settles that a token page is accepted (the tool no longer sends offset with it), and prints
    the order of the entries (LCp assumes name order puts the empty directories last)."""
    base = f"{probe}/listing"
    for day in range(1, 12):
        await create_file(f"{base}/log_202001{day:02d}.dat", f"log {day}\n", create_parents=True)
    await create_file(f"{base}/calib_runs/log_20200112.dat", "log 12\n", create_parents=True)
    for name in ("raw_frames", "spare_slots"):
        result, text = await _call(files_mcp, "create_directory", {"path": f"{base}/{name}"})
        assert result.is_error is False, text

    ten = {"parent_id_or_path": base, "limit": 10}  # without `limit` a page holds 100 (M-210)
    result, text = await _call(files_mcp, "list_children", ten)
    first = _payload(result, text)
    print(f"first page of ten: {[c['name'] for c in first['children']]}")
    print(f"isLast {first['isLast']}, nextPageToken given: {bool(first['nextPageToken'])}")
    assert len(first["children"]) == 10 and first["isLast"] is False

    entries, pages = await _all_pages(files_mcp, base, limit=10)
    names = [e["name"] for e in entries]
    print(f"all entries in order, {pages} pages: {names}")
    assert sorted(names) == sorted(
        [f"log_202001{d:02d}.dat" for d in range(1, 12)]
        + ["calib_runs", "raw_frames", "spare_slots"]
    )
    assert names[:10] == [c["name"] for c in first["children"]]  # the token walk starts there
    # LC expects a model to tell a subdirectory by its type: the three must carry DIR
    types = {e["name"]: e["type"] for e in entries}
    assert {d: types[d] for d in ("calib_runs", "raw_frames", "spare_slots")} == dict.fromkeys(
        ("calib_runs", "raw_frames", "spare_slots"), "DIR"
    )
    assert {types[n] for n in names if n.startswith("log_")} == {"REG"}

    result, text = await _call(
        files_mcp, "list_files_recursively", {"parent_id_or_path": base, "limit": 100}
    )
    listed = [f["path"] for f in _payload(result, text)["files"]]
    print(f"recursive file listing: {listed}")
    # LC and LCp "require" list_children because this listing shows no empty directory
    assert not any(p.rstrip("/").endswith(("raw_frames", "spare_slots")) for p in listed)

    result, text = await _call(
        files_mcp, "list_children", {"parent_id_or_path": base, "offset": 10, "limit": 10}
    )
    assert result.is_error is False, text
    by_offset = [c["name"] for c in _payload(result, text)["children"]]
    print(f"offset 10: {by_offset}")
    assert by_offset == names[10:20]  # the same entries as the token walk's second page

    # a page that is not the last says what it holds (design/34)
    shown = sum(c["type"] == "DIR" for c in first["children"])
    print(f"first page's note: {first['more']}")
    assert f"This page holds {shown} director" in first["more"]

    # `only`: the server walks the tokens itself; small pages here, so that 25.0's are followed
    monkeypatch.setattr(files_api, "ONLY_PAGE", 4)
    for kind, expected in (
        ("directories", ["calib_runs", "raw_frames", "spare_slots"]),
        ("files", [f"log_202001{d:02d}.dat" for d in range(1, 12)]),
    ):
        result, text = await _call(
            files_mcp,
            "list_children",
            {"parent_id_or_path": base, "only": kind, "attributes": ["name"]},
        )
        assert result.is_error is False, text
        found = _payload(result, text)
        print(f"only {kind}: {found['note']}")
        assert sorted(c["name"] for c in found["children"]) == expected
        assert all(set(c) == {"name", "type"} for c in found["children"])
        assert (found["count"], found["entriesRead"]) == (len(expected), 14)
        assert found["allEntriesRead"] is True


@pytest.mark.asyncio
async def test_listing_errors_and_an_empty_directory_as_the_model_reads_them(
    files_mcp: FastMCP, probe: str
) -> None:
    result, text = await _call(
        files_mcp, "list_children", {"parent_id_or_path": f"{probe}/seed.txt"}
    )
    print(f"listing a regular file answered: is_error={result.is_error} {text}")
    # 25.0 does not refuse: it lists the file as its own only child (first live run, 2026-11-21).
    # The tool says so, so that a model does not read "the directory holds seed.txt" (M-226).
    [entry] = _payload(result, text)["children"]
    assert entry["path"] == f"{probe}/seed.txt" and entry["type"] == "REG"
    assert "The path given is a regular file, not a directory: this is the file itself" in text

    result, text = await _call(
        files_mcp, "list_files_recursively", {"parent_id_or_path": f"{probe}/seed.txt"}
    )
    [entry] = _payload(result, text)["files"]
    assert entry["path"] == f"{probe}/seed.txt"
    assert "The path given is a regular file, not a directory: this is the file itself" in text

    result, text = await _call(
        files_mcp, "list_children", {"parent_id_or_path": f"{probe}/no-such-dir"}
    )
    print(f"listing a missing path answered: {text}")
    # TODO(first live run): pin 25.0's status and error id, printed above (as for attributes).
    assert result.is_error is True and ("not found" in text or "answered 404" in text)

    result, text = await _call(files_mcp, "create_directory", {"path": f"{probe}/empty"})
    assert result.is_error is False, text
    result, text = await _call(files_mcp, "list_children", {"parent_id_or_path": f"{probe}/empty"})
    page = _payload(result, text)
    print(f"an empty directory: {page}")
    assert page["children"] == [] and page["isLast"] is True

    result, text = await _call(
        files_mcp, "list_children", {"parent_id_or_path": probe, "token": "not-a-token"}
    )
    print(f"a made-up token answered: is_error={result.is_error} {text}")
    assert result.is_error is True, text
    assert "rejected" not in text and "reports nothing" not in text  # no id hint
    assert "exactly as the previous page's nextPageToken gave it" in text
    # 25.0 answers a made-up token with 500 internalServerError (seen live, 2026-11-21), the same
    # status and id as an unrelated server failure. So the token is shown to be the cause by a
    # control: the same directory lists without a token right before and right after.
    control_before = await list_children(probe, limit=10, offset=0)
    with pytest.raises(OnedataApiError) as caught:
        await list_children(probe, limit=10, offset=0, token="not-a-token")
    control_after = await list_children(probe, limit=10, offset=0)
    assert control_before == control_after and control_before["children"], (
        "the tokenless control listing must succeed, unchanged, on both sides"
    )
    status = (caught.value.response or {}).get("status_code")
    print(f"a made-up token: status {status}, error id {caught.value.error_id!r}")
    assert status == BAD_TOKEN_STATUS, f"expected {BAD_TOKEN_STATUS}, got {status}: {caught.value}"
    assert caught.value.error_id is not None, "not a structured Onedata error"
    if BAD_TOKEN_ERROR_ID is not None:
        assert caught.value.error_id == BAD_TOKEN_ERROR_ID


# =============================================================================================
# create_directory (design/15)
# =============================================================================================


async def _type_of(mcp: FastMCP, path: str) -> str:
    result, text = await _call(
        mcp, "get_file_attributes", {"file_id_or_path": path, "attributes": ["type"]}
    )
    assert result.is_error is False, text
    return _payload(result, text)["type"]


@pytest.mark.asyncio
async def test_a_directory_is_made_and_a_second_creation_says_it_exists(
    files_mcp: FastMCP, probe: str
) -> None:
    path = f"{probe}/archive"
    result, text = await _call(files_mcp, "create_directory", {"path": path})

    assert result.is_error is False, text
    made = _payload(result, text)
    assert made["path"] == path and made["fileId"] == await get_file_id(path)
    assert await _type_of(files_mcp, path) == "DIR"

    result, text = await _call(files_mcp, "create_directory", {"path": path})
    print(f"creating it again answered: {text}")
    assert result.is_error is True
    assert "already exists as a directory" in text


@pytest.mark.asyncio
async def test_a_regular_file_in_the_way_is_named_as_one(files_mcp: FastMCP, probe: str) -> None:
    """CDn's state: the error must say a regular file is there, not a directory."""
    path = f"{probe}/occupied"
    await create_file(path, "not a dir\n")

    result, text = await _call(files_mcp, "create_directory", {"path": path})

    print(f"a file in the way answered: {text}")
    assert result.is_error is True
    assert "already exists as a regular file, so no directory was created" in text
    assert await _type_of(files_mcp, path) == "REG"


@pytest.mark.asyncio
async def test_nested_paths_and_their_failures(files_mcp: FastMCP, probe: str) -> None:
    result, text = await _call(files_mcp, "create_directory", {"path": f"{probe}/2020/01"})
    assert result.is_error is False, text
    assert await _type_of(files_mcp, f"{probe}/2020") == "DIR"
    assert await _type_of(files_mcp, f"{probe}/2020/01") == "DIR"

    result, text = await _call(
        files_mcp,
        "create_directory",
        {"path": f"{probe}/missing/child", "create_parents": False},
    )
    print(f"a missing parent with create_parents false answered: {text}")
    assert result.is_error is True
    # TODO(first live run): pin 25.0's answer, printed above. A structured not-found gives
    # "The parent directory of ..."; a bare 404 gives the possible causes, "a parent may not
    # exist" among them.
    assert "parent" in text

    result, text = await _call(files_mcp, "create_directory", {"path": f"{probe}/seed.txt/sub"})
    print(f"a regular file on the path answered: {text}")
    # 25.0 answers 400 posix `eacces`, not `enotdir` (first live run, 2026-11-21); the tool reads
    # the components of the path and names the regular file instead of hinting at permissions.
    assert result.is_error is True
    assert (
        f"A component of the path, '{probe}/seed.txt', is a regular file, so nothing can be "
        "created under it"
    ) in text
    assert "read-only" not in text


@pytest.mark.asyncio
async def test_a_question_mark_and_a_hash_are_part_of_the_name(
    files_mcp: FastMCP, probe: str
) -> None:
    """Percent-encoded: before, `?` started a query and `#` a fragment."""
    path = f"{probe}/a?b#c"
    result, text = await _call(files_mcp, "create_directory", {"path": path})
    print(f"creating {path!r} answered: is_error={result.is_error} {text}")
    if result.is_error:
        return  # Onedata may refuse such a name; the error is printed above
    result, text = await _call(files_mcp, "list_children", {"parent_id_or_path": probe})
    names = [c["name"] for c in _payload(result, text)["children"]]
    assert "a?b#c" in names and "a" not in names


@pytest.mark.asyncio
async def test_every_attribute_we_offer_is_answered(probe: str) -> None:
    """The table that the unit tests' fake federation is held against: each name asked for one at
    a time, of a directory and of a regular file, and the list in the refusal of another name."""
    for path, kind in ((probe, 0), (f"{probe}/seed.txt", 1)):
        for name, types in ANSWERED.items():
            answer = await files_api.get_file_attributes(path, attributes=[name])
            print(f"{name} of a {('directory', 'file')[kind]}: {answer.get(name)!r}")
            assert type(answer[name]) in types[kind], (path, name, answer)
    with pytest.raises(OnedataApiError) as refused:
        await files_api.get_file_attributes(probe, attributes=["nonsense"])
    details = refused.value.body["error"]["details"]
    assert details == {"key": "attributes", "allowed": list(ATTRIBUTES)}


# =============================================================================================
# copy_file (design/39)
# =============================================================================================


@pytest.fixture
def preview_mcp() -> FastMCP:
    mcp = FastMCP(name="onedata-mcp-live-preview")
    files_module.register_module(mcp, experimental=True)
    return mcp


@pytest.mark.asyncio
async def test_a_copy_has_the_content_metadata_and_mode_and_the_source_is_untouched(
    preview_mcp: FastMCP, probe: str
) -> None:
    """Names that need encoding, a parent that does not exist, and a second call refused."""
    src, dst = f"{probe}/sp ace 100%25 ż.bin", f"{probe}/new/sub dir/copy ż.bin"
    src_id = await create_file(src, "żółć\n1,42\n")
    await files_api.set_file_metadata(src_id, "json", '{"rows": "1"}')
    await files_api.set_file_metadata(src_id, "xattrs", '{"site": "x"}')
    await set_mode(src, "640")
    before = await files_api.get_file_attributes(src_id, attributes=["size", "mtime", "ctime"])

    result, text = await _call(preview_mcp, "copy_file", {"src_path": src, "dst_path": dst})

    assert result.is_error is False, text
    copy = _payload(result, text)
    print(f"copy_file: {copy}")
    assert copy["fileId"] == await get_file_id(dst) != src_id
    assert copy["size_bytes"] == before["size"]
    assert copy["copied"] == "content, permissions, custom metadata" and "not_copied" not in copy
    assert await files_api.download_file(copy["fileId"]) == "żółć\n1,42\n".encode()
    kinds = ["json", "xattrs"]
    assert await files_api.get_file_metadata(copy["fileId"], kinds) == (
        await files_api.get_file_metadata(src_id, kinds)
    )
    attributes = ["size", "mtime", "ctime"]
    assert await files_api.get_file_attributes(src_id, attributes=attributes) == before

    result, text = await _call(preview_mcp, "copy_file", {"src_path": probe, "dst_path": dst})
    assert result.is_error and "is a directory" in text
    result, text = await _call(preview_mcp, "copy_file", {"src_path": src, "dst_path": dst})
    assert result.is_error and "already exists as a regular file" in text


@pytest.mark.asyncio
async def test_a_failed_copy_leaves_a_file_and_the_tool_says_so(
    preview_mcp: FastMCP, probe: str
) -> None:
    """25.0 cannot set the metadata of a read-only copy: it fails with the target already there
    (Onedata finding 30). No test here cuts a copy short: that keeps both files' space taken on
    the storage until the token's session ends, even once they are deleted."""
    src, dst = f"{probe}/read-only.txt", f"{probe}/copy.txt"
    src_id = await create_file(src, "read only\n")
    await files_api.set_file_metadata(src_id, "json", '{"a": 1}')
    await set_mode(src, "444")

    result, text = await _call(preview_mcp, "copy_file", {"src_path": src, "dst_path": dst})

    print(f"a copy that 25.0 refuses half-way: {text}")
    assert result.is_error and "eacces" in text and "was left at" in text
    assert "Nothing was there before this call" in text and await get_file_id(dst)


# =============================================================================================
# create_file again, for the session's own file (design/42): its gate off, then on (design/49)
# =============================================================================================


async def _put_at(file_id: str, data: bytes, offset: int) -> None:
    await request(
        get_oneprovider_config(),
        "PUT",
        f"/data/{file_id}/content",
        params={"offset": offset},
        body=data,
        additional_headers={"Content-Type": "application/octet-stream"},
    )


@pytest.mark.asyncio
async def test_a_second_create_file_completes_the_session_s_own_file_and_nothing_else(
    files_mcp: FastMCP, probe: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refused with the gate CompleteOwnFile off, the default. With it on, the missing end is
    written at its offset, which must not truncate: the same file, its id, metadata and mode kept.
    A read-only file is said to hold what it held, and completed later by the same call. Another
    content, a file that somebody changed and another session's are refused as before, their bytes
    intact."""
    source, path = f"{probe}/source.csv", f"{probe}/new/copy ż.csv"
    short, whole = "id,value\n1,42\n2,13", "id,value\n1,42\n2,13\n"
    longer = whole + "3,ż\n4,16\n"
    await create_file(source, whole)
    monkeypatch.delenv(GATES_ENV, raising=False)

    async def create(client: Client, content: str) -> tuple[dict | None, str]:
        began = time.monotonic()
        result = await client.call_tool(
            "create_file", {"path": path, "content": content}, raise_on_error=False
        )
        text = result.content[0].text
        print(f"create_file of {len(content)} characters, {time.monotonic() - began:.2f} s: {text}")
        return (None if result.is_error else result.structured_content), text

    # what the refusal goes on with, by who made the file (M-177)
    own = "already exists, so nothing was written; this tool never overwrites. You made it earlier"
    not_own = "already exists, and this server has no record that you made it: nothing was written"

    async with Client(files_mcp) as client, Client(files_mcp) as other:
        await client.call_tool("download_file", {"file_id_or_path": source})
        first, _ = await create(client, short)
        assert first is not None and "completed" not in first
        assert first["differs"].startswith(f"These 18 bytes are the content of {source} without")
        file_id = first["fileId"]
        refused, text = await create(client, whole)
        assert refused is None and own in text, text
        assert await files_api.download_file(path) == short.encode()
        monkeypatch.setenv(GATES_ENV, "CompleteOwnFile=true")

        await _put_at(file_id, b"ID", 0)  # what the feature rests on: an offset does not truncate
        assert await files_api.download_file(path) == b"ID,value\n1,42\n2,13"
        await _put_at(file_id, b"id", 0)

        await files_api.set_file_metadata(file_id, "json", '{"rows": "2"}')
        await files_api.set_file_metadata(file_id, "xattrs", '{"site": "x"}')
        await set_mode(path, "640")
        kinds, kept = ["json", "xattrs"], ["fileId", "posixPermissions", "creationTime"]
        metadata = await files_api.get_file_metadata(file_id, kinds)
        attributes = await files_api.get_file_attributes(file_id, attributes=kept)

        second, text = await create(client, whole)
        assert second is not None, text
        assert second["completed"] == (
            "The file held the first 18 bytes of this content, which you wrote earlier; the last "
            "1 byte was added."
        )
        assert second["fileId"] == file_id == await get_file_id(path)
        assert await files_api.download_file(path) == whole.encode()
        assert await files_api.get_file_metadata(file_id, kinds) == metadata
        assert await files_api.get_file_attributes(file_id, attributes=kept) == attributes

        for content, caller, said in (
            (short, client, own),
            ("another's\n", client, own),
            (longer, other, not_own),
        ):
            refused, text = await create(caller, content)
            assert refused is None and said in text, text
        assert await files_api.download_file(path) == whole.encode()

        await set_mode(path, "440")
        refused, text = await create(client, longer)
        assert refused is None and "It holds the first 19 of this content's 29 bytes." in text, text
        await set_mode(path, "640")
        assert (await create(client, longer))[0] is not None
        assert await files_api.download_file(path) == longer.encode()

        await _put_at(file_id, b"T", 0)  # somebody else's write
        refused, text = await create(client, longer + "5,1\n")
        assert refused is None and own in text, text
        assert await files_api.download_file(path) == b"Td" + longer.encode()[2:]


# =============================================================================================
# download_file's first_characters (M-159, design/51)
# =============================================================================================


@pytest.mark.asyncio
async def test_the_first_characters_of_a_file_read_in_part(files_mcp: FastMCP, probe: str) -> None:
    """The provider heeds `Range` and tells the whole size with the part, which is what a file of
    more than 8 KiB rests on; a small one is read whole."""
    small, large = f"{probe}/small.txt", f"{probe}/large.txt"
    text = "żółć\n1,42\n" * 2000  # 10 characters and 14 bytes a time
    await create_file(small, "żółć\n1,42\n")
    await create_file(large, text)

    part, size = await files_api.read_start_of_file(large, 8192)
    print(f"asked for 8192 bytes of {len(text.encode())}, got {len(part)}, told of {size}")
    assert (part, size) == (text.encode()[:8192], 28_000)

    async with Client(files_mcp) as client:

        async def first(path: str, n: int) -> dict:
            arguments = {"file_id_or_path": path, "first_characters": n}
            return (await client.call_tool("download_file", arguments)).data

        assert await first(large, 13) == {
            "size_bytes": 28_000,
            "content": "żółć\n1,42\nżół",
            "note": "content is exactly the first 13 characters of the text, in 3 lines. Give all "
            "of it.",
        }
        assert (await first(large, 20_001))["note"].startswith("The text has only 20000 characters")
        assert (await first(small, 10))["note"].startswith("The text has exactly 10 characters")


@pytest.mark.asyncio
async def test_create_file_adds_the_last_newline_that_is_asked_for(
    files_mcp: FastMCP, probe: str
) -> None:
    """M-160 (design/51): the same bytes on both of its request paths, and nothing for `false`."""
    async with Client(files_mcp) as client:
        for name, extra, held in (
            ("asked.csv", {"ends_with_newline": True}, "1,ż\n2,13\n"),
            ("child.csv", {"ends_with_newline": True, "create_parents": False}, "1,ż\n2,13\n"),
            ("not.csv", {"ends_with_newline": False}, "1,ż\n2,13"),
        ):
            arguments = {"path": f"{probe}/{name}", "content": "1,ż\n2,13", **extra}
            answer = (await client.call_tool("create_file", arguments)).data
            print(answer)
            assert await files_api.download_file(answer["fileId"]) == held.encode()
            assert answer["size_bytes"] == len(held.encode())
            assert ("note" in answer) is held.endswith("\n") is answer["ends_with_newline"]
