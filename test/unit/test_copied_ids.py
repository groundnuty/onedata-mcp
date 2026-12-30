"""Ids that a model miscopied: a file's, put right by its own checksum (M-143), and a QoS
requirement's without its ending (M-145), design/45. A tool that reads uses the id and says so; a
tool that writes does nothing and gives the call."""

from __future__ import annotations

import json
import random
import time
from typing import Any
from urllib.parse import unquote

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api.files import _file_id_parts
from onedata_mcp.api.id_slips import ids_one_slip_away, is_one_slip, is_plain_key
from onedata_mcp.copied_ids import MAX_ENDINGS, whole_file_ids_near
from onedata_mcp.inputs import InputNames
from onedata_mcp.modules import files, metadata, qos, readiness, spaces, transfers
from onedata_mcp.token_policy import WRITE_TOOL_NAMES
from test.unit.object_ids import file_id, object_id, share_file_id, term_file_id

KEY = "4f0c9e2a7d81b3657701e9c4a2d8f3b0ch4e21"
SPACE = "c3a9f1e07b2d4c86e5a1f09d3b7e2c41ch5a10"
ID = file_id(KEY, SPACE)
PATH = "/omcp-x/logs-abcdef/log_20200104.dat"
HEX = "0123456789ABCDEF"


def _other(digit: str) -> str:
    return HEX[(HEX.index(digit) + 7) % 16]


def _slips(whole: str, at: int) -> dict[str, str]:
    """One slip of each kind at `at`."""
    return {
        "a digit lost": whole[:at] + whole[at + 1 :],
        "two lost": whole[:at] + whole[at + 2 :],
        "a digit added": whole[:at] + _other(whole[at]) + whole[at:],
        "two added": whole[:at] + "3A" + whole[at:],
        "a digit changed": whole[:at] + _other(whole[at]) + whole[at + 1 :],
        "two swapped": whole[:at] + whole[at + 1] + whole[at] + whole[at + 2 :],
        "two lost, one between": whole[:at] + whole[at + 1] + whole[at + 3 :],
        "two lost, two between": whole[:at] + whole[at + 1 : at + 3] + whole[at + 4 :],
    }


# --- the search ----------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", list(_slips(ID, 100)))
def test_the_right_id_is_among_those_one_slip_away(kind: str) -> None:
    """For a slip of each kind at every place of the payload; the last kind reaches over three
    bytes from an odd place, more than the checksum can give back."""
    unread = [
        at
        for at in range(16, len(ID) - 4, 2 if kind == "two lost, two between" else 1)
        if (slip := _slips(ID, at)[kind]) != ID and ID not in ids_one_slip_away(slip)
    ]
    assert unread == []


@pytest.mark.parametrize(
    "whole",
    [
        ID,
        file_id("space_" + SPACE, SPACE),
        file_id("archives_root_" + SPACE, SPACE),
        file_id("4f0c9e2a7d81b3657701e9c4a2d8f3b0", "c3a9f1e07b2d4c86e5a1f09d3b7e2c41"),
        share_file_id(KEY, SPACE, "e" * 32 + "ch0a1b"),
    ],
)
def test_the_id_is_one_of_the_encoders_and_of_plain_keys(whole: str) -> None:
    near = whole_file_ids_near(whole[:90] + _other(whole[90]) + whole[91:])
    assert whole in near
    assert all(_file_id_parts(one) for one in near)


def test_a_slip_in_the_header_is_found_too() -> None:
    for slip in (ID[1:], ID[2:], ID[:3] + "0" + ID[3:], ID[:12] + _other(ID[12]) + ID[13:]):
        assert ID in whole_file_ids_near(slip)


def test_most_slips_leave_one_id_and_a_wrong_one_is_rare() -> None:
    """Of random slips: one candidate, the right one, in nine of ten; where a second id fits the
    checksum too, both are there, so nothing is taken."""
    rng = random.Random(45)
    alone = wrong = 0
    for _ in range(400):
        whole = file_id(f"{rng.getrandbits(128):032x}ch{rng.getrandbits(16):04x}", SPACE)
        kind = rng.choice(list(_slips(whole, 16)))
        near = whole_file_ids_near(_slips(whole, rng.randrange(16, 176))[kind])
        alone += near == [whole]
        wrong += near != [] and whole not in near
    assert wrong == 0
    assert alone >= 350


def test_two_slips_leave_none_or_another() -> None:
    assert ID not in ids_one_slip_away(ID[:40] + ID[42:100] + _other(ID[100]) + ID[101:])


@pytest.mark.parametrize(
    "value",
    ["", "0", "0" * 16, "0" * 21, "f" * 180, "0" * 179, "not hex", ID[:50], "G" + ID, ID * 3],
)
def test_other_values_have_no_id_near(value: str) -> None:
    assert whole_file_ids_near(value) == []


def test_a_whole_id_is_not_its_own_slip() -> None:
    assert ID not in ids_one_slip_away(ID)


def test_lower_case_is_read_as_onedata_writes_it() -> None:
    assert ids_one_slip_away((ID[:60] + ID[61:]).lower()) == [ID]


def test_the_search_is_quick() -> None:
    """On the request path: about a millisecond, not the seconds of trying every pair."""
    start = time.perf_counter()
    for at in range(20, 170, 5):
        ids_one_slip_away(ID[:at] + ID[at + 2 :])
    assert (time.perf_counter() - start) / 30 < 0.1


@pytest.mark.parametrize(
    ("copied", "whole", "one"),
    [
        ("abcd", "abcd", False),
        ("abd", "abcd", True),
        ("ad", "abcd", True),
        ("abccd", "abcd", True),
        ("acbd", "abcd", True),
        ("aBd", "abd", True),
        ("aXYd", "abcd", False),  # two side by side changed: no stored copy, and it lets others in
        ("acf", "abcdf", True),
        ("acdf", "abcdef", True),
        ("acdeg", "abcdefg", False),  # three kept between
        ("aXbYc", "abc", False),
    ],
)
def test_one_slip(copied: str, whole: str, one: bool) -> None:
    assert is_one_slip(copied, whole) is one


@pytest.mark.parametrize(
    ("key", "plain"),
    [
        (KEY, True),
        (KEY[:32], True),
        ("space_" + SPACE, True),
        ("archives_root_" + SPACE, True),
        ("fe\tb857", False),
        (KEY[:20] + "ch" + KEY[20:], False),
        (KEY.replace("ch", "Nh"), False),
        ("", False),
    ],
)
def test_a_plain_key(key: str, plain: bool) -> None:
    assert is_plain_key(key) is plain


# --- the tools -----------------------------------------------------------------------------------

SLIP = ID[:140] + ID[142:]  # as Ministral lost two digits near the end, LCi
READ = (
    "{field} was not a valid file id: a character was lost, added or changed in copying it. It was "
    f"read as the only valid file id that close to it, '{ID}', which is \"{PATH}\"."
)
MEANT = (
    "Nothing was changed: {field} is not a valid file id: a character was lost, added or changed "
    f'in copying it. Only one valid file id is that close to it, the id of "{PATH}". If that is '
    f'what you mean, the call is: {{field}}="{ID}".'
)
QOS = "77be68849074d249356c5132c45c40c8"
PROVIDERS = {"b" * 32: {"success": True}}


class Fed:
    """One file at one provider, which counts what it is asked."""

    def __init__(self, httpx_mock: HTTPXMock, shown: httpx.Response | None = None) -> None:
        self.shown = shown  # the answer to the check, in place of the file's path
        self.asked: list[str] = []
        self.space_ids = [SPACE]
        self.rules: dict[str, httpx.Response] = {}
        httpx_mock.add_callback(self, is_reusable=True, is_optional=True)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        rel = unquote(request.url.raw_path.decode()).split("/api/v3/", 1)[1]
        rel = rel.removeprefix("oneprovider/").replace(ID, "ID")
        self.asked.append(f"{request.method} {rel}")
        if request.method == "DELETE" and rel.startswith("qos_requirements/"):
            return httpx.Response(404, json={"error": {"id": "notFound"}})
        if rel.startswith("qos_requirements/"):
            unknown = httpx.Response(404, json={"error": {"id": "notFound"}})
            return self.rules.get(rel.split("/")[1], unknown)
        if rel == "spaces":
            return httpx.Response(
                200, json=[{"name": f"s{n}", "spaceId": s} for n, s in enumerate(self.space_ids)]
            )
        if rel == "data/ID" and request.method == "GET":
            wanted = json.loads(request.content or b"{}").get("attributes")
            if wanted == ["path"] and self.shown is not None:
                return self.shown
            body = {"fileId": ID, "path": PATH, "name": "log", "type": "REG", "size": 3}
            return httpx.Response(200, json=body)
        if rel == "data/ID/children":
            return httpx.Response(200, json={"children": [{"name": "a", "type": "DIR"}]})
        if rel == "data/ID/files":
            return httpx.Response(200, json={"files": [{"path": "a.dat"}], "isLast": True})
        if rel == "data/ID/content":
            return httpx.Response(200, content=b"abc")
        if rel == "data/ID/distribution":
            return httpx.Response(200, json={"type": "REG", "distributionPerProvider": PROVIDERS})
        if rel == "data/ID/qos/summary":
            return httpx.Response(200, json={"status": "fulfilled", "requirements": {}})
        if rel.startswith("data/ID/metadata/") and request.method == "GET":
            return httpx.Response(200, json={"a": 1})
        if rel.startswith(f"spaces/{SPACE}/transfers"):
            return httpx.Response(200, json={"transfers": []})
        return httpx.Response(500, json={"unexpected": rel})


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    for service in ("ONEPROVIDER", "ONEZONE"):
        monkeypatch.setenv(f"ONEDATA_{service}_HOST", "https://provider.example")
        monkeypatch.setenv(f"ONEDATA_{service}_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def server() -> FastMCP:
    server = FastMCP(name="onedata-mcp-test")
    server.add_middleware(InputNames())
    files.register_module(server, experimental=True)
    for module in (metadata, qos, readiness, transfers):
        module.register_module(server)
    spaces.register_module(server)
    return server


async def _call(server: FastMCP, tool: str, args: dict[str, Any]) -> tuple[bool, str, Any]:
    async with Client(server) as client:
        result = await client.call_tool(tool, args, raise_on_error=False)
    text = "".join(c.text for c in result.content if hasattr(c, "text"))
    return result.is_error, text.removeprefix(f"Error calling tool '{tool}': "), result


GIVEN: dict[str, Any] = {
    "said_to_stay": "",
    "said_of_existing": "",
    "file_id_or_path": SLIP,
    "parent_id_or_path": SLIP,
    "file": SLIP,
    "expression": "geo=EU",
    "metadata": "{}",
    "metadata_type": "json",
    "pattern": "x",
    "site": "vistula-dc",
    "target_provider_id": "b" * 32,
    "xattrs": {"a": "b"},
}
TAKES_A_FILE_ID = {"file_id_or_path", "parent_id_or_path", "file"}
# with the preview flag only: it answers with a bare string, which cannot say what was read; and it
# sends the id unchecked, as Onedata's own answer to it shows
AS_BEFORE = {"grep_file_content", "set_file_xattrs"}


@pytest.mark.asyncio
async def test_every_tool_that_takes_a_file_id_reads_it_or_names_it_as_it_is_declared(
    httpx_mock: HTTPXMock, server: FastMCP
) -> None:
    """The declarations decide (`readOnlyHint`, and the token policy's write tools), so a new tool
    is held to its own."""
    fed = Fed(httpx_mock)
    read, named = set(), set()
    async with Client(server) as client:
        tools = await client.list_tools()
    for tool in tools:
        inputs = tool.inputSchema["properties"].keys() & TAKES_A_FILE_ID
        if not inputs or tool.name in AS_BEFORE:
            continue
        (field,) = inputs
        args = {name: GIVEN[name] for name in {*tool.inputSchema.get("required", ()), field}}
        if tool.name == "list_space_transfers":
            args["space_id"] = SPACE
        fed.asked.clear()
        failed, text, result = await _call(server, tool.name, args)
        if tool.annotations and tool.annotations.readOnlyHint:
            assert not failed, (tool.name, text)
            assert result.structured_content["read_as"] == READ.format(field=field)
            assert list(result.structured_content)[-1] == "read_as"
            read.add(tool.name)
            once = list(fed.asked)
            fed.asked.clear()
            failed, _, plain = await _call(server, tool.name, {**args, field: ID})
            assert once[1:] == fed.asked and once[0] == "GET data/ID", tool.name  # one more
            assert "read_as" not in plain.structured_content
        else:
            assert tool.name in WRITE_TOOL_NAMES
            assert failed and text == MEANT.format(field=field), (tool.name, text)
            assert fed.asked == ["GET data/ID"], tool.name
            named.add(tool.name)
    assert read == {
        "get_file_attributes",
        "list_children",
        "list_files_recursively",
        "download_file",
        "get_file_metadata",
        "get_file_distribution",
        "get_file_qos_summary",
        "list_space_transfers",
    }
    assert named == {
        "set_file_metadata",
        "delete_file",
        "add_file_qos_requirement",
        "schedule_file_replication",
        "free_storage_at_site",
    }


def _error(status: int, error_id: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"id": error_id, "description": "x"}})


@pytest.mark.parametrize("tool", ["get_file_attributes", "delete_file"])
@pytest.mark.asyncio
async def test_a_file_that_is_not_shown_is_not_told_from_one_that_is_not_there(
    httpx_mock: HTTPXMock, server: FastMCP, tool: str
) -> None:
    """The refusal says the same, to the letter, whatever the provider answered to the check."""
    said = set()
    fed = Fed(httpx_mock)
    for fed.shown in (
        _error(403, "forbidden"),
        _error(404, "notFound"),
        _error(400, "spaceNotSupportedBy"),
        _error(500, "internal"),
        httpx.Response(200, json={}),
    ):
        failed, text, _ = await _call(server, tool, {"file_id_or_path": SLIP})
        assert failed
        said.add(text)
    (text,) = said
    assert text.startswith(f"'{SLIP}' is 178 characters, while its header gives 180: ")
    assert ID not in text and PATH not in text
    assert set(fed.asked) == {"GET data/ID"}


@pytest.mark.asyncio
async def test_with_two_ids_left_nothing_is_asked(
    httpx_mock: HTTPXMock, server: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("onedata_mcp.copied_ids.whole_file_ids_near", lambda _: [ID, ID[::-1]])
    failed, text, _ = await _call(server, "get_file_attributes", {"file_id_or_path": SLIP})
    assert failed and "characters, while its header gives 180" in text
    assert httpx_mock.get_requests() == []


@pytest.mark.parametrize(
    "value",
    [
        "logs/a.dat",  # a relative path
        ID[:11] + " " + ID[11:],  # told to remove the spaces (M-50)
        f"`{ID}`",
        ID[:60],
        term_file_id("a", "b")[:-3],
        object_id(b"guid#\t\x01#s"),
    ],
)
@pytest.mark.asyncio
async def test_any_other_refusal_asks_nothing(
    httpx_mock: HTTPXMock, server: FastMCP, value: str
) -> None:
    fed = Fed(httpx_mock)
    failed, text, _ = await _call(server, "list_space_transfers", {"space_id": "s0", "file": value})
    assert failed and "read_as" not in text and "the call is" not in text
    assert "GET data/ID" not in fed.asked


@pytest.mark.asyncio
async def test_what_the_file_answers_is_the_files_own_error(
    httpx_mock: HTTPXMock, server: FastMCP
) -> None:
    """The id was read; what then fails is told of the file, with its whole id."""
    fed = Fed(httpx_mock)

    def route(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/children"):
            return httpx.Response(
                400, json={"error": {"id": "posix", "details": {"errno": "enotdir"}}}
            )
        return fed(request)

    httpx_mock.reset()
    httpx_mock.add_callback(route, is_reusable=True)
    failed, text, _ = await _call(server, "list_children", {"parent_id_or_path": SLIP})
    assert failed and "is not a directory" in text and "is not a valid" not in text


@pytest.mark.asyncio
async def test_two_inputs_read_another_way_are_both_said(
    httpx_mock: HTTPXMock, server: FastMCP
) -> None:
    Fed(httpx_mock)
    args = {"space_id": "/s0/logs", "file": SLIP}
    failed, text, result = await _call(server, "list_space_transfers", args)
    assert not failed, text
    said = result.structured_content["read_as"]
    assert said.startswith(READ.format(field="file"))
    assert said.endswith(" was read as the space 's0', its path's first part.")


# --- a QoS requirement's id without its ending ---------------------------------------------------

RULE = {"qosRequirementId": f"{QOS}ch5a10", "expression": "geo=EU", "replicasNum": 1}


@pytest.mark.parametrize("cut", [QOS, QOS + "c", QOS + "ch", QOS + "ch5a1"])
@pytest.mark.asyncio
async def test_a_requirement_is_read_with_its_spaces_ending(
    httpx_mock: HTTPXMock, server: FastMCP, cut: str
) -> None:
    """Ministral, ST2: the id without its last six characters."""
    fed = Fed(httpx_mock)
    fed.space_ids = [SPACE, "a" * 32 + "ch0001", "b" * 32]
    fed.rules[f"{QOS}ch5a10"] = httpx.Response(200, json=RULE)
    failed, text, result = await _call(server, "get_qos_requirement", {"qos_id": cut})
    assert not failed, text
    assert result.structured_content == {
        **RULE,
        "read_as": (
            "qos_id was cut short: its last characters were missing. It was read as "
            f"'{QOS}ch5a10', the only requirement in your spaces whose id begins with it."
        ),
    }
    endings = ["ch0001", "ch5a10"] if cut in (QOS, QOS + "c", QOS + "ch") else ["ch5a10"]
    assert fed.asked[:2] == [f"GET qos_requirements/{cut}", "GET spaces"]
    assert sorted(fed.asked[2:]) == [f"GET qos_requirements/{QOS}{end}" for end in endings]


@pytest.mark.asyncio
async def test_a_removal_names_the_requirement_and_removes_nothing(
    httpx_mock: HTTPXMock, server: FastMCP
) -> None:
    fed = Fed(httpx_mock)
    fed.rules[f"{QOS}ch5a10"] = httpx.Response(200, json=RULE)
    failed, text, _ = await _call(server, "remove_qos_requirement", {"qos_id": QOS})
    assert failed
    assert text == (
        "Nothing was removed: qos_id is cut short: its last characters are missing. Only one "
        'requirement in your spaces has an id that begins with it: "geo=EU", 1 copy. If that is '
        f'the one you mean, the call is: qos_id="{QOS}ch5a10".'
    )
    assert [a for a in fed.asked if a.startswith("DELETE")] == [f"DELETE qos_requirements/{QOS}"]


@pytest.mark.parametrize(
    "case", ["none there", "not shown", "two there", "one unread", "too many", "no list"]
)
@pytest.mark.asyncio
async def test_unless_exactly_one_is_there_the_answer_is_as_before(
    httpx_mock: HTTPXMock, server: FastMCP, case: str
) -> None:
    fed = Fed(httpx_mock)
    fed.space_ids = [SPACE, "a" * 32 + "ch0001"]
    there = httpx.Response(200, json=RULE)
    if case == "not shown":
        fed.rules[f"{QOS}ch5a10"] = _error(403, "forbidden")
    if case in ("two there", "one unread", "too many"):
        fed.rules[f"{QOS}ch5a10"] = there
    if case == "two there":
        fed.rules[f"{QOS}ch0001"] = there
    if case == "one unread":
        fed.rules[f"{QOS}ch0001"] = _error(500, "internal")
    if case == "too many":
        fed.space_ids = [SPACE] + [f"{'a' * 32}ch{n:04x}" for n in range(MAX_ENDINGS)]
    if case == "no list":
        fed.space_ids = [None]  # type: ignore[list-item]
    failed, text, _ = await _call(server, "get_qos_requirement", {"qos_id": QOS})
    assert failed and text.startswith(f"No QoS requirement has the id '{QOS}'. This value is 32")
    failed, text, _ = await _call(server, "remove_qos_requirement", {"qos_id": QOS})
    assert failed and text.startswith(f"No QoS requirement with id '{QOS}' exists now.")


# --- the space of a file's transfers (M-144) ------------------------------------------------------


@pytest.mark.asyncio
async def test_a_files_path_gives_the_space(httpx_mock: HTTPXMock, server: FastMCP) -> None:
    fed = Fed(httpx_mock)
    fed.space_ids = [SPACE]
    route = fed.__call__

    def named(request: httpx.Request) -> httpx.Response:
        raw = unquote(request.url.raw_path.decode())
        return (
            httpx.Response(200, json={"fileId": ID})
            if "/lookup-file-id/" in raw
            else route(request)
        )

    httpx_mock.reset()
    httpx_mock.add_callback(named, is_reusable=True)
    with_space = await _call(
        server, "list_space_transfers", {"space_id": "s0", "file": "/s0/logs-abcdef/log.dat"}
    )
    without = await _call(server, "list_space_transfers", {"file": "/s0/logs-abcdef/log.dat"})
    assert not without[0], without[1]
    assert without[2].structured_content == with_space[2].structured_content
    assert "read_as" not in without[2].structured_content


@pytest.mark.parametrize("args", [{}, {"file": ID}, {"space_id": ""}, {"state": "ended"}])
@pytest.mark.asyncio
async def test_without_a_path_the_space_is_needed(
    httpx_mock: HTTPXMock, server: FastMCP, args: dict[str, Any]
) -> None:
    failed, text, _ = await _call(server, "list_space_transfers", args)
    assert failed and text == (
        "space_id is needed here: the space's name (the first part of a path /<space_name>/…), its "
        "id, or a path in it. It may be left out only when file is a path, /<space_name>/<path>."
    )
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_the_space_inputs_say_that_a_path_is_taken(server: FastMCP) -> None:
    async with Client(server) as client:
        tools = {t.name: t for t in await client.list_tools()}
    doc = "The space: its name (the first part of a path /<space_name>/…), its id, or a path in it"
    providers = tools["list_space_providers"].inputSchema
    listing = tools["list_space_transfers"].inputSchema
    assert providers["properties"]["space_id"]["description"] == doc
    assert providers["required"] == ["space_id"]
    assert listing["properties"]["space_id"]["description"] == (
        f"{doc}. Not needed when `file` is a path"
    )
    assert "required" not in listing
    for name in ("list_space_providers", "list_space_transfers"):
        assert "hex spaceId" not in tools[name].description
