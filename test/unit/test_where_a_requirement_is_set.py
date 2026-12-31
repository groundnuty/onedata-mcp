"""A requirement that covers a file and is set on a directory above it (M-198, design/62).

`get_file_qos_summary` called such a one "the one requirement on it", and `remove_qos_requirement`
answered nothing, so small models removed a directory's and took it for the file's own. Now the
summary says where it is set and what removing it does, and a removal says what it was.
"""

from __future__ import annotations

import logging
from typing import Any

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val.app import build_app
from onedata_mcp.api import lost_writes
from test.unit.k2val.fakefed import LOCAL_HOST, LOCAL_ID, ZONE_HOST, FakeFed, Node, error
from test.unit.k2val.whole_ids import whole_id_of

FILE, FOLDER = "/sp/top/run/a.dat", "/sp/top/run"
BOTH = "providerId=pOwner|providerId=pLocal"
ALONE = "it cannot be taken off one file alone."
ONLY_IF = f"only if the user wants it gone for all of that: {ALONE}"


class Fed(FakeFed):
    def __init__(self) -> None:
        super().__init__()
        self.top = self.add("DIR", "top", self.add_space("sp"))
        self.folder = self.add("DIR", "run", self.top)
        self.file = self.add("REG", "a.dat", self.folder)
        self.unread: set[str] = set()  # ids whose attributes cannot be read
        self.unreadable: set[str] = set()  # requirements that cannot be read

    def new_id(self, prefix: str) -> str:
        made = super().new_id(prefix)
        return whole_id_of(made) if prefix in ("root", "dir", "file") else made

    def add(self, kind: str, name: str, parent: str) -> str:
        fid = self.new_id("dir" if kind == "DIR" else "file")
        self.nodes[fid] = Node(fid, name, parent, kind)
        return fid

    def rule(self, on: str, copies: int = 2, expression: str = BOTH) -> str:
        qid = f"{len(self.rules) + 1:032x}ch0001"
        self.rules[qid] = {
            "fileId": on.lower(),  # a file id is hex: the case may differ
            "expression": expression,
            "replicasNum": copies,
            "status": "fulfilled",
            "ticks": 0,
        }
        return qid

    def _qos_summary(self, fid: str) -> Any:
        lower = {f.lower() for f in self.lineage(fid)}
        found = {q: r["status"] for q, r in self.rules.items() if r["fileId"] in lower}
        answer = super()._qos_summary(fid)
        return type(answer)(200, json={"requirements": found, "status": "fulfilled"})

    def _attrs(self, fid: str, body: dict) -> Any:
        by_id = {f.lower(): f for f in self.nodes}
        if fid.lower() in self.unread:
            return error(403, "eacces")
        return super()._attrs(by_id.get(fid.lower(), fid), body)

    def _qos_one(self, method: str, qid: str) -> Any:
        if method == "GET" and qid in self.unreadable:
            return error(403, "eacces")
        return super()._qos_one(method, qid)

    def asked(self) -> list[str]:
        return [f"{m} {p.rsplit('/oneprovider', 1)[-1].split('/')[1]}" for m, _, p in self.requests]


@pytest.fixture
def fed(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> Fed:
    caplog.set_level(logging.CRITICAL, logger="fastmcp")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", ZONE_HOST)
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.setattr(lost_writes, "SETTLE_S", 0)
    fake = Fed()
    httpx_mock.add_callback(fake, is_reusable=True, is_optional=True)
    return fake


@pytest.fixture(scope="module")
def app() -> FastMCP:
    return build_app()


async def _call(app: FastMCP, tool: str, **arguments: Any) -> Any:
    async with Client(app) as client:
        return await client.call_tool(tool, arguments, raise_on_error=False)


async def _summary(app: FastMCP, path: str = FILE) -> dict[str, Any]:
    result = await _call(app, "get_file_qos_summary", file_id_or_path=path)
    assert not result.is_error, result.content
    return result.structured_content


# --- the summary ----------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_an_inherited_requirement_is_said_to_be_the_directory_s(
    app: FastMCP, fed: Fed
) -> None:
    """The condition, not a guess at the user's meaning (a4 in design/62)."""
    qid = fed.rule(fed.folder)

    answer = await _summary(app)

    assert answer["summary"] == (
        "The one requirement on it asks for 2 copies. It is set on the directory "
        f"{FOLDER}, not here, and covers everything in that directory. Remove it {ONLY_IF}"
    )
    assert list(answer)[:2] == ["file", "summary"]  # before the rest, where models read it
    assert answer["requirements"][qid]["set_on"] == FOLDER


@pytest.mark.asyncio
async def test_a_file_s_own_requirement_is_answered_as_before(app: FastMCP, fed: Fed) -> None:
    qid = fed.rule(fed.file)
    answer = await _summary(app)
    assert answer["summary"] == "The one requirement on it asks for 2 copies."
    assert "set_on" not in answer["requirements"][qid]
    assert "GET data" in fed.asked()
    assert len(fed.requests) == 3  # the look-up, the summary, the requirement: none more


@pytest.mark.asyncio
async def test_the_directory_s_own_summary_is_as_before(app: FastMCP, fed: Fed) -> None:
    fed.rule(fed.folder)
    answer = await _summary(app, FOLDER)
    assert answer["summary"] == "The one requirement on it asks for 2 copies."


@pytest.mark.asyncio
async def test_beside_the_file_s_own_it_is_said_which_is_which(app: FastMCP, fed: Fed) -> None:
    """And no order is given: a model told what to do about the other one explained both and
    removed neither."""
    above, own = fed.rule(fed.folder), fed.rule(fed.file, 1, f"providerId={LOCAL_ID}")
    answer = await _summary(app)
    assert answer["summary"] == (
        "The 2 requirements on it ask for 1 to 2 copies each. "
        f"{own} is its own and can be removed by itself. {above} is set on the directory {FOLDER} "
        f"and covers everything in it: {ALONE}"
    )
    assert answer["requirements"][above]["set_on"] == FOLDER
    assert answer["requirements"][own]["set_on"] == "this one itself"

    also = fed.rule(fed.file)
    said = (await _summary(app))["summary"]
    assert f"{own}, {also} are its own, and each can be removed by itself." in said


@pytest.mark.asyncio
async def test_two_directories_above(app: FastMCP, fed: Fed) -> None:
    near, far = fed.rule(fed.folder), fed.rule(fed.top, 1)
    again = fed.rule(fed.top, 1)
    answer = await _summary(app)
    assert answer["summary"].endswith(
        f" They are set above, not here: {near} on the directory {FOLDER}, {far} on the directory "
        f"/sp/top, {again} on the directory /sp/top. Each covers everything in its directory. "
        f"Remove one {ONLY_IF}"
    )
    placed = {q: r["set_on"] for q, r in answer["requirements"].items()}
    assert placed == {near: FOLDER, far: "/sp/top", again: "/sp/top"}
    # one request for each directory that holds a requirement, not for each requirement
    assert len(fed.requests) == 1 + 1 + 3 + 2


@pytest.mark.asyncio
async def test_a_directory_whose_path_cannot_be_read_is_still_said_to_be_above(
    app: FastMCP, fed: Fed
) -> None:
    qid = fed.rule(fed.folder)
    fed.unread.add(fed.folder.lower())
    answer = await _summary(app)
    assert "It is set on a directory above, not here, and covers everything" in answer["summary"]
    assert answer["requirements"][qid]["set_on"] == "a directory above"


@pytest.mark.asyncio
@pytest.mark.parametrize("beside", ["folder", "own"])
async def test_a_requirement_that_could_not_be_read_is_not_called_the_file_s_own(
    app: FastMCP, fed: Fed, beside: str
) -> None:
    """Where it is set is not known then, and "can be removed by itself" would be a guess."""
    read = fed.rule(fed.folder if beside == "folder" else fed.file)
    unread = fed.rule(fed.folder)  # it is the folder's, and nobody can say so
    fed.unreadable.add(unread)

    answer = await _summary(app)

    assert "its own" not in answer.get("summary", "")
    assert "set_on" not in answer["requirements"][unread]
    if beside == "folder":
        assert answer["summary"] == (
            f"{read} is set on the directory {FOLDER} and covers everything in it: {ALONE} "
            f"Where {unread} is set could not be read, so it may cover other files too."
        )
        assert answer["requirements"][read]["set_on"] == FOLDER


@pytest.mark.asyncio
async def test_a_file_given_by_its_id(app: FastMCP, fed: Fed) -> None:
    fed.rule(fed.folder)
    assert f"set on the directory {FOLDER}, not here" in (await _summary(app, fed.file))["summary"]


# --- the removal ----------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_removal_of_a_directory_s_requirement_says_whom_it_was_for(
    app: FastMCP, fed: Fed
) -> None:
    qid = fed.rule(fed.folder)
    result = await _call(app, "remove_qos_requirement", qos_id=qid)
    assert result.structured_content == {
        "note": (
            f"The requirement (2 copies, {BOTH}) was set on the directory {FOLDER}. It is removed "
            "for everything in that directory, not for one file alone."
        ),
        "removed": qid,
        "was_set_on": FOLDER,
    }
    assert fed.rules == {}


@pytest.mark.asyncio
async def test_the_removal_of_a_file_s_own_requirement(app: FastMCP, fed: Fed) -> None:
    qid = fed.rule(fed.file, 1)
    result = await _call(app, "remove_qos_requirement", qos_id=f" {qid} ")
    assert result.structured_content == {
        "note": f"The requirement (1 copy, {BOTH}) is removed from the file {FILE}.",
        "removed": qid,
        "was_set_on": FILE,
    }


@pytest.mark.asyncio
async def test_what_cannot_be_read_does_not_stop_the_removal(app: FastMCP, fed: Fed) -> None:
    qid = fed.rule(fed.folder)
    fed.unread.add(fed.folder.lower())
    result = await _call(app, "remove_qos_requirement", qos_id=qid)
    assert result.structured_content == {"removed": qid}
    assert fed.rules == {}


@pytest.mark.asyncio
async def test_an_unknown_requirement_is_refused_as_before(app: FastMCP, fed: Fed) -> None:
    result = await _call(app, "remove_qos_requirement", qos_id=f"{9:032x}ch0001")
    assert result.is_error
    assert "No QoS requirement" in result.content[0].text


@pytest.mark.asyncio
async def test_the_definition_says_that_something_is_returned(app: FastMCP) -> None:
    tool = next(t for t in await app.list_tools() if t.name == "remove_qos_requirement")
    assert tool.description.startswith(
        "Remove a QoS requirement by id. Returns what was removed and where it was set."
    )
    assert "removing it removes it for every\nfile under that directory." in tool.description
