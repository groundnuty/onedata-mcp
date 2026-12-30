"""A path not found because a directory on its way was miscopied by a letter or two (M-125,
design/40): the answer names the entry that is one slip away. Three more requests at most, only
after the failure, and any failure of them leaves the answer as it was."""

from __future__ import annotations

import asyncio
import json
import posixpath
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import unquote

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import files, metadata, qos, site_storage, transfers
from onedata_mcp.api.names import miscopied_name, nearest_name
from onedata_mcp.modules import files as file_tools
from onedata_mcp.modules import metadata as metadata_tools
from onedata_mcp.modules import qos as qos_tools
from onedata_mcp.modules import readiness as readiness_tools
from onedata_mcp.modules import transfers as transfer_tools
from onedata_mcp.token_policy import WRITE_TOOL_NAMES
from test.unit.object_ids import object_id

SPACE = "omcp-x"
RIGHT = "logs-jijjnofjenie"
WRONG = "logs-jijjofjenie"  # GLM-4.7, asked six times
FILE = f"/{SPACE}/{RIGHT}/p6/single-copy/lone1.bin"
SLIP = FILE.replace(RIGHT, WRONG)
HINT = f' "/{SPACE}" exists and has no "{WRONG}"; the closest name in it is "{RIGHT}".'


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


# --- how close is close enough ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("missing", "exists"),
    [
        # the slips of the stored runs, by seven model families
        ("logs-gdanfohnjmi", "logs-gndanfohnjmi"),
        ("logs-nnhhcpmbbbjcm", "logs-nnhcpmbbbjcm"),
        (WRONG, RIGHT),
        ("logs-pkeaibmhojk", "logs-pkeaibmhmojk"),
        ("logs-mmnaibfgdfdd", "logs-mmnaibfgfddf"),
        ("logs-iimffmcfcpcf", "logs-iimffcfmcpcf"),
        ("logs-djjecjbcjpnb", "logs-djjecjbjcpnb"),
        ("logs-hkmbmfejcjfm", "logs-hmbkmfejcjfm"),
        ("logs-eenipmkknkle", "logs-eenipmkkncle"),
        ("logs-bkjmccehon", "logs-bkjmccecehon"),
        ("logs-pahhjjpdklehd", "logs-pahhjpdklehd"),
        ("logs-aapboabidodmc", "logs-aapboabidomc"),
        ("logs-ankjlmheohm", "logs-ankjlmhehohm"),
        ("logs-ofgnoognskipd", "logs-ofgnoognkipd"),
        ("logs-gcojpiklopc", "logs-gcojpijklopc"),
        ("logs-cgbokdanef", "logs-cgbokdkdanef"),
        ("logs-nddpooemacle", "logs-nddpoeemacle"),
        ("logs-mbpmffdeda", "logs-mbpmffphdeda"),
        ("logs-jipolmobjb", "logs-jipolmobjbpb"),
        ("experimnt_run_10", "experiment_run_10"),
    ],
)
def test_a_slip_in_a_long_name_is_close(missing: str, exists: str) -> None:
    assert miscopied_name(missing, ["a5", "logs-zzzzzzzzzzzz", exists]) == exists


@pytest.mark.parametrize(
    ("missing", "exists"),
    [
        # numbered or dated: another one, not a slip
        ("report1.csv", "report2.csv"),
        ("day-01", "day-02"),
        ("measurements_2020", "measurements_2021"),
        # told apart by a short part: M-67's rule alone would name the other one
        ("sample-set-a", "sample-set-b"),
        ("station_north_data", "station_south_data"),
        ("temperature_min.d", "temperature_max.d"),
        ("observations-train", "observations-trial"),
        ("results_of_model", "result_of_model"),
        # words two edits apart, under twelve letters
        ("stations-northern", "stations-southern"),
        ("sector-northeast", "sector-southeast"),
        # short names, and names that share only their form
        ("raw", "row"),
        ("logs-a", "logs-b"),
        ("logs-abcdefabcdef", RIGHT),
        # a separator lost or changed, and more than two edits: not drawn, or once, not named
        ("calibrationset", "calibration_set"),
        ("logs-kmcmcnbmelde", "logs-kmcncmbnelde"),
    ],
)
def test_names_that_only_look_alike_are_not_close(missing: str, exists: str) -> None:
    assert miscopied_name(missing, [exists]) is None
    assert miscopied_name(exists, [missing]) is None


def test_of_two_equally_close_names_none_is_given() -> None:
    assert miscopied_name(WRONG, [RIGHT, "logs-jijjgofjenie"]) is None


def test_the_rule_only_narrows_the_readiness_tools_rule() -> None:
    assert nearest_name("station_north_data", ["station_south_data"]) == "station_south_data"


# --- the answer ---------------------------------------------------------------------------------


def _enoent() -> httpx.Response:
    return httpx.Response(
        400,
        json={"error": {"id": "posix", "description": "x", "details": {"errno": "enoent"}}},
    )


class Fed:
    """The given files, and every directory on their paths, at one provider."""

    def __init__(self, *paths: str, page: Callable[[dict[str, Any]], Any] | None = None) -> None:
        self.kinds = dict.fromkeys(paths, "REG")
        for path in paths:
            while (path := posixpath.dirname(path)) != "/":
                self.kinds[path] = "DIR"
        self.ids = {
            p: object_id(f"guid#{i:032x}#{'5' * 32}".encode()) for i, p in enumerate(self.kinds)
        }
        self.page = page or (lambda body: httpx.Response(200, json=body))
        self.requests: list[str] = []

    def __call__(self, request: httpx.Request) -> Any:
        rel = unquote(request.url.raw_path.decode().removeprefix("/api/v3/oneprovider"))
        if rel.startswith("/lookup-file-id/"):
            path = rel.removeprefix("/lookup-file-id/").rstrip("/")
            self.requests.append(f"lookup {path}")
            return (
                httpx.Response(200, json={"fileId": self.ids[path]})
                if path in self.ids
                else _enoent()
            )
        if rel.endswith("/children"):
            path = next(p for p, i in self.ids.items() if i == rel.split("/")[2])
            body = json.loads(request.content)
            self.requests.append(f"list {path}")
            entries = [
                {"name": posixpath.basename(p), "type": k}
                for p, k in sorted(self.kinds.items())
                if posixpath.dirname(p) == path
            ]
            limit = body["limit"]
            return self.page({"children": entries[:limit], "isLast": len(entries) <= limit})
        raise AssertionError(f"unexpected request {request.method} {rel}")


async def _message(call: Awaitable[Any]) -> str:
    with pytest.raises(FileNotFoundError) as caught:
        await call
    return str(caught.value)


def _serve(httpx_mock: HTTPXMock, fed: Fed) -> Fed:
    httpx_mock.add_callback(fed, is_reusable=True)
    return fed


@pytest.mark.asyncio
async def test_a_slip_under_the_space_is_named(httpx_mock: HTTPXMock) -> None:
    fed = _serve(httpx_mock, Fed(FILE))
    message = await _message(qos.get_file_qos_summary(SLIP, copied_id=True))
    assert message == f'Path "{SLIP}" not found.{HINT}'
    assert fed.requests == [
        f"lookup {SLIP}",
        f"lookup /{SPACE}/{WRONG}",
        f"lookup /{SPACE}",
        f"list /{SPACE}",
    ]


@pytest.mark.asyncio
async def test_a_slip_one_level_down_is_named(httpx_mock: HTTPXMock) -> None:
    fed = _serve(httpx_mock, Fed("/s/project/calibration/d5/x.txt"))
    path = "/s/project/calibraton/d5/x.txt"
    message = await _message(files.get_file_attributes(path, copied_id=True))
    assert message == (
        f'Path "{path}" not found. "/s/project" exists and has no "calibraton"; the closest name '
        'in it is "calibration".'
    )
    assert fed.requests[1:] == ["lookup /s/project", "list /s/project"]


@pytest.mark.asyncio
async def test_a_short_path_costs_two_requests(httpx_mock: HTTPXMock) -> None:
    fed = _serve(httpx_mock, Fed(f"/{SPACE}/{RIGHT}/log.dat"))
    path = f"/{SPACE}/{WRONG}/log.dat"
    assert (await _message(files.get_file_attributes(path, copied_id=True))).endswith(HINT)
    assert fed.requests[1:] == [f"lookup /{SPACE}", f"list /{SPACE}"]


@pytest.mark.parametrize(
    "call",
    [
        lambda: files.list_children(SLIP, limit=10, offset=0),
        lambda: files.list_files_recursively(SLIP, limit=10, copied_id=True),
        lambda: files.listing_parent_id(SLIP, copied_id=True),
        lambda: files.download_file_with_meta(SLIP, copied_id=True),
        lambda: files.get_file_metadata(SLIP, ["json"], copied_id=True),
        lambda: files.get_file_distribution(SLIP, copied_id=True),
        lambda: transfers.transfers_of_file("5" * 32, SLIP),
        lambda: metadata.query_by_metadata(SPACE, "a=b", path=f"/{WRONG}/p6/"),
        lambda: metadata.query_by_metadata(SPACE, "a=b", path=f"/{SPACE}/{WRONG}/p6/"),
    ],
)
@pytest.mark.asyncio
async def test_every_read_of_a_path_says_it(
    httpx_mock: HTTPXMock, call: Callable[[], Awaitable[Any]]
) -> None:
    _serve(httpx_mock, Fed(FILE))
    assert (await _message(call())).endswith(HINT)


@pytest.mark.parametrize(
    "call",
    [
        # each kind of write: a hint must not move it into another directory
        lambda: files.create_file(SLIP, "x"),
        lambda: files.set_file_metadata_and_kind(SLIP, "json", "{}", copied_id=True),
        lambda: qos.add_qos_requirement(SLIP, "geo=EU", 2, copied_id=True),
        lambda: transfers.schedule_file_replication(SLIP, "b" * 32),
        lambda: files.copy_file(SLIP, f"/{SPACE}/{RIGHT}/copy.bin"),
        lambda: files.delete_file(SLIP, copied_id=True),
        # the fixtures and the readiness tools, which have a hint of their own (M-67)
        lambda: files.get_file_id(SLIP),
        lambda: files.get_file_attributes(SLIP),
        lambda: qos.get_file_qos_summary(SLIP),
    ],
)
@pytest.mark.asyncio
async def test_writes_and_the_fixtures_answer_as_before_and_ask_nothing_more(
    httpx_mock: HTTPXMock, call: Callable[[], Awaitable[Any]]
) -> None:
    fed = _serve(httpx_mock, Fed(FILE))
    assert (await _message(call())).endswith('" not found')
    assert len(fed.requests) == 1


# what each input is given below; a tool with an input not named here fails the test
GIVEN: dict[str, Any] = {
    "said_to_stay": "",
    "said_of_existing": "",
    **dict.fromkeys(("file_id_or_path", "parent_id_or_path", "src_path", "file"), SLIP),
    "path": SLIP,
    "dst_path": f"/{SPACE}/{RIGHT}/other.bin",
    "space": SPACE,
    "space_id": SPACE,
    "extent": [{"dataset": posixpath.dirname(SLIP)}],
    "deadline_s": 1,
    "content": "x",
    "expression": "geo=EU",
    "metadata": "{}",
    "metadata_type": "json",
    "pattern": "x",
    "predicate": "a=b",
    "target_provider_id": "b" * 32,
    "site": "b" * 32,
    "xattrs": {"a": "b"},
}
TAKES_A_PATH = {"file_id_or_path", "parent_id_or_path", "src_path", "file", "path", "extent"}


@pytest.mark.asyncio
async def test_a_tool_gives_the_name_exactly_when_it_is_declared_to_only_read(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every registered tool that takes a path, with the same slip: the declarations decide
    (`readOnlyHint`, and the token policy's write tools), so a new tool is held to its own. The
    readiness tools have M-67's hint instead, in its own words."""

    async def space(value: str) -> tuple[str, None]:
        return "5" * 32, None

    monkeypatch.setattr(transfer_tools, "resolve_space_argument", space)
    _serve(httpx_mock, Fed(FILE))
    server = FastMCP(name="onedata-mcp-test")
    file_tools.register_module(server, experimental=True)
    for module in (metadata_tools, qos_tools, readiness_tools):
        module.register_module(server)
    transfer_tools.register_module(server)
    said, reads, writes = set(), set(), set()
    async with Client(server) as client:
        for tool in await client.list_tools():
            inputs = tool.inputSchema["properties"].keys() & TAKES_A_PATH
            if not inputs:
                continue
            only_reads = bool(tool.annotations and tool.annotations.readOnlyHint)
            assert not (only_reads and tool.name in WRITE_TOOL_NAMES), tool.name
            (reads if only_reads else writes).add(tool.name)
            wanted = {*tool.inputSchema.get("required", ()), *inputs}
            args = {name: GIVEN[name] for name in wanted}
            result = await client.call_tool(tool.name, args, raise_on_error=False)
            if HINT in "".join(c.text for c in result.content if hasattr(c, "text")):
                said.add(tool.name)
    assert said == reads - {"check_readiness"}
    assert {"get_file_qos_summary", "list_space_transfers", "query_by_metadata"} <= said
    assert WRITE_TOOL_NAMES - {"remove_qos_requirement"} <= writes  # it takes an id, no path


@pytest.mark.parametrize(
    ("exists", "asked", "more"),
    [
        # the file itself is not there, whatever is beside it: a model takes the one it is shown
        ((FILE,), f"/{SPACE}/{RIGHT}/p6/single-copy/lone2.bin", 2),
        (("/s/data/measurements.txt",), "/s/data/measurement.txt", 2),
        # the last directory of four, below the two looked at
        (("/s/a/b/calibration/x.txt",), "/s/a/b/calibraton/x.txt", 2),
        # a file of a close name is not a directory on the way
        (("/s/calibration",), "/s/calibraton/x.txt", 2),
        # nothing close, two close, an unknown space
        (("/s/other/x.txt",), "/s/calibraton/x.txt", 2),
        (("/s/calibration/x", "/s/calibratton/x"), "/s/calibraton/x", 2),
        ((FILE,), "/nospace/dir/p6/x.txt", 2),
        # PPAM's own copy target, asked for before it exists (CPb), and P2's guessed file
        ((f"/s/{RIGHT}/a4/source/data.csv",), f"/s/{RIGHT}/a4/archive/data.csv", 2),
        ((f"/s/{RIGHT}/p2/critical/violator.bin",), f"/s/{RIGHT}/p2/critical/critical.log", 2),
    ],
)
@pytest.mark.asyncio
async def test_without_one_close_directory_the_answer_is_as_before(
    httpx_mock: HTTPXMock, exists: tuple[str, ...], asked: str, more: int
) -> None:
    fed = _serve(httpx_mock, Fed(*exists))
    message = await _message(files.get_file_attributes(asked, copied_id=True))
    assert message == f'Path "{asked}" not found'
    assert len(fed.requests) == 1 + more


# --- directly under a space: the directory left out (M-109) ---------------------------------------


def _directly(space: str, name: str) -> str:
    return (
        f'Path "/{space}/{name}" not found. Only what is directly in "/{space}" was looked at. If '
        f'your task names a directory, give the path in it: "/{space}/<directory>/{name}".'
    )


@pytest.mark.parametrize(
    "call",
    [
        lambda path: files.get_file_attributes(path, copied_id=True),
        lambda path: qos.get_file_qos_summary(path, copied_id=True),
        lambda path: files.list_children(path, limit=10, offset=0),
        # it names no file, so the tools that write say it too
        lambda path: files.set_file_metadata_and_kind(path, "json", "{}", copied_id=True),
        lambda path: qos.add_qos_requirement(path, "geo=EU", 2, copied_id=True),
        lambda path: files.delete_file(path, copied_id=True),
        lambda path: transfers.schedule_file_replication(path, "b" * 32),
        lambda path: files.copy_file(path, f"/{SPACE}/{RIGHT}/copy.bin"),
    ],
)
@pytest.mark.asyncio
async def test_a_file_asked_for_directly_under_the_space(
    httpx_mock: HTTPXMock, call: Callable[[str], Awaitable[Any]]
) -> None:
    """Ministral, ST3: `/omcp-x/log_20200113.dat` for a file in the directory the task named."""
    fed = _serve(httpx_mock, Fed(FILE))
    assert await _message(call(f"/{SPACE}/lone1.bin")) == _directly(SPACE, "lone1.bin")
    assert fed.requests == [f"lookup /{SPACE}/lone1.bin", f"lookup /{SPACE}"]


@pytest.mark.parametrize(
    ("asked", "answer"),
    [
        # a name that is close is still not given, only the form of the path (design/40, rule 3)
        ("/s/measurement.txt", _directly("s", "measurement.txt")),
        ("/s/measurement/", _directly("s", "measurement").replace('ment" not', 'ment/" not')),
        # the space is not there, or the space itself was asked for: as before
        ("/nospace/x.txt", 'Path "/nospace/x.txt" not found'),
        ("/nospace", 'Path "/nospace" not found'),
    ],
)
@pytest.mark.asyncio
async def test_only_two_parts_in_a_space_that_exists(
    httpx_mock: HTTPXMock, asked: str, answer: str
) -> None:
    _serve(httpx_mock, Fed("/s/measurements.txt", "/s/measurements/x.txt"))
    assert await _message(files.get_file_attributes(asked, copied_id=True)) == answer


@pytest.mark.parametrize(
    ("call", "missing"),
    [
        # what a call is about to make, and where it is to be made
        (lambda: files.create_file("/s/new/a.txt", "x"), "/s/new"),
        (lambda: files.copy_file("/s/new/a.txt", "/s/b.txt"), "/s/new/a.txt"),
        # the fixtures, the oracles and the readiness tools
        (lambda: files.get_file_id("/s/new"), "/s/new"),
        (lambda: files.get_file_attributes("/s/new"), "/s/new"),
    ],
)
@pytest.mark.asyncio
async def test_no_hint_for_a_target_or_the_servers_own_lookups(
    httpx_mock: HTTPXMock, call: Callable[[], Awaitable[Any]], missing: str
) -> None:
    fed = _serve(httpx_mock, Fed("/s/there/a.txt"))
    assert await _message(call()) == f'Path "{missing}" not found'
    assert fed.requests == [f"lookup {missing}"]


# --- a path that ends in a star (M-211) -----------------------------------------------------------

STAR = (
    'Path "/s/runs/*" not found. A path names one file or one directory, and "*" is no pattern '
    "here."
)


@pytest.mark.parametrize(
    ("call", "then"),
    [
        (
            lambda path: site_storage.free_storage_at_site(path, "a-site"),
            'For every file in the directory, call again with file_id_or_path="/s/runs".',
        ),
        (  # it may mean what is in the directory, and not the directory
            lambda path: files.delete_file(path, copied_id=True),
            'Deleting "/s/runs" would take the directory away too; to keep it, delete what is in '
            "it one by one.",
        ),
        (
            lambda path: files.get_file_attributes(path, copied_id=True),
            'The directory itself is "/s/runs".',
        ),
        (
            lambda path: files.set_file_metadata_and_kind(path, "json", "{}", copied_id=True),
            'The directory itself is "/s/runs".',
        ),
    ],
)
@pytest.mark.asyncio
async def test_a_star_is_no_pattern(
    httpx_mock: HTTPXMock, call: Callable[[str], Awaitable[Any]], then: str
) -> None:
    fed = _serve(httpx_mock, Fed("/s/runs/a.dat"))
    assert await _message(call("/s/runs/*")) == f"{STAR} {then}"
    assert fed.requests == ["lookup /s/runs/*", "lookup /s/runs"]  # and nothing was changed


@pytest.mark.parametrize("asked", ["/s/gone/*", "/s/gone/a*.dat", "/*", "/a*", "/s/*/a.dat"])
@pytest.mark.asyncio
async def test_no_word_on_a_star_where_the_directory_is_not_known(
    httpx_mock: HTTPXMock, asked: str
) -> None:
    _serve(httpx_mock, Fed("/s/runs/a.dat"))
    assert await _message(files.get_file_attributes(asked, copied_id=True)) == (
        f'Path "{asked}" not found'
    )


@pytest.mark.parametrize("offered", [True, False])
@pytest.mark.parametrize("name", ["img_*.raw", "img_*"])
@pytest.mark.asyncio
async def test_a_pattern_gets_the_call_that_lists_what_begins_so(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, name: str, offered: bool
) -> None:
    """M-217: at the bare "not found" Bielik searched the metadata until its tokens were used up."""

    async def offers(tool: str) -> bool:
        return offered and tool == "list_files_recursively"

    monkeypatch.setattr(files.tool_call, "offers", offers)
    fed = _serve(httpx_mock, Fed("/s/runs/img_1.raw"))
    path = f"/s/runs/{name}"
    then = (
        ' The files whose names begin with "img_" are listed by '
        'list_files_recursively(parent_id_or_path="/s/runs", prefix="img_").'
        if offered
        else ' The directory is "/s/runs".'
    )
    for call in (
        files.set_file_metadata_and_kind(path, "json", "{}", copied_id=True),
        files.delete_file(path, copied_id=True),
    ):
        assert await _message(call) == STAR.replace("*", name, 1) + then
    assert set(fed.requests) == {f"lookup {path}", "lookup /s/runs"}  # nothing was changed


@pytest.mark.asyncio
async def test_a_pattern_that_begins_with_its_star_gets_the_directory(
    httpx_mock: HTTPXMock,
) -> None:
    _serve(httpx_mock, Fed("/s/runs/img_1.raw"))
    message = await _message(files.get_file_attributes("/s/runs/*.raw", copied_id=True))
    assert message == STAR.replace("*", "*.raw", 1) + ' The directory is "/s/runs".'


@pytest.mark.asyncio
async def test_a_file_that_is_called_a_star_is_that_file(httpx_mock: HTTPXMock) -> None:
    fed = _serve(httpx_mock, Fed("/s/runs/*"))
    assert await files.get_file_id("/s/runs/*", existing=True)
    assert fed.requests == ["lookup /s/runs/*"]


@pytest.mark.asyncio
async def test_a_failed_look_at_the_space_leaves_the_answer_as_it_was(
    httpx_mock: HTTPXMock,
) -> None:
    fed = Fed("/s/there/a.txt")

    def broken(request: httpx.Request) -> Any:
        if unquote(request.url.raw_path.decode()).endswith("/lookup-file-id//s"):
            raise httpx.ReadTimeout("slow")
        return fed(request)

    httpx_mock.add_callback(broken, is_reusable=True)
    message = await _message(files.get_file_attributes("/s/new.txt", copied_id=True))
    assert message == 'Path "/s/new.txt" not found'


@pytest.mark.asyncio
async def test_the_directory_deepseek_made_itself_is_not_near(httpx_mock: HTTPXMock) -> None:
    """DeepSeek V4, PP-A4: it created a file under the miscopied name, and then looked for the
    source there. The miscopied directory exists by then; what is missing is further down."""
    _serve(httpx_mock, Fed("/s/logs-mmnaibfgfddf/a4/source/d", "/s/logs-mmnaibfgdfdd/a4/archive/d"))
    asked = "/s/logs-mmnaibfgdfdd/a4/source/d"
    message = await _message(files.get_file_attributes(asked, copied_id=True))
    assert message == f'Path "{asked}" not found'


@pytest.mark.parametrize(
    "page",
    [
        lambda body: httpx.Response(500, json={"error": {"id": "internalServerError"}}),
        lambda body: httpx.Response(403, json={"error": {"id": "forbidden"}}),
        lambda body: httpx.Response(200, json={**body, "isLast": False}),  # a long directory
        lambda body: httpx.Response(200, json={"children": body["children"]}),  # does not say
        lambda body: httpx.Response(200, json={"isLast": True}),
        lambda body: httpx.Response(200, json={"children": [{"type": "DIR"}], "isLast": True}),
        lambda body: httpx.Response(200, text="<html>"),
        lambda body: _raise(httpx.ReadTimeout("slow")),
    ],
)
@pytest.mark.asyncio
async def test_a_listing_that_fails_or_is_not_whole_changes_nothing(
    httpx_mock: HTTPXMock, page: Callable[[dict[str, Any]], Any]
) -> None:
    _serve(httpx_mock, Fed(FILE, page=page))
    message = await _message(files.get_file_attributes(SLIP, copied_id=True))
    assert message == f'Path "{SLIP}" not found'


def _raise(error: Exception) -> Any:
    raise error


@pytest.mark.asyncio
async def test_the_look_is_cut_off_after_a_few_seconds(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock
) -> None:
    fed = Fed(FILE)

    async def slow(request: httpx.Request) -> Any:
        if len(fed.requests) == 1:
            await asyncio.sleep(30)
        return fed(request)

    httpx_mock.add_callback(slow, is_reusable=True)
    monkeypatch.setattr(files, "MISCOPY_TIMEOUT_S", 0.05)
    message = await _message(files.get_file_attributes(SLIP, copied_id=True))
    assert message == f'Path "{SLIP}" not found'
    assert files.MISCOPY_TIMEOUT_S == 0.05


@pytest.mark.asyncio
async def test_the_file_id_hint_keeps_its_place(httpx_mock: HTTPXMock) -> None:
    """M-51: an id put under a directory. Its hint is the answer, and nothing more is asked."""
    fed = _serve(httpx_mock, Fed(FILE))
    path = f"/{SPACE}/{WRONG}/{object_id(b'guid#' + b'a' * 32 + b'#' + b'5' * 32)}"
    message = await _message(files.get_file_attributes(path, copied_id=True))
    assert "is a file id, not a name" in message and "closest" not in message
    assert len(fed.requests) == 1


@pytest.mark.asyncio
async def test_another_failure_of_the_lookup_asks_nothing_more(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(status_code=403, json={"error": {"id": "forbidden"}})
    with pytest.raises(Exception, match="Not allowed"):
        await files.get_file_attributes(SLIP, copied_id=True)
    assert len(httpx_mock.get_requests()) == 1
