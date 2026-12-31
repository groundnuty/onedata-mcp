"""A write whose answer is lost (M-173 to M-175, design/60): the tool looks whether it was made,
says one of three things, and makes a write that does no harm twice once more where it was not.
Through the MCP layer, on the fake federation, with the writing requests hit by a fault: the change
made or not, and the answer lost on the way.

Before, 9 of the 11 writing tools said "… - timeout (service: oneprovider)" and nothing else, and a
second call made a second rule and a second transfer.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val.app import build_app
from benchmark.k2val.recording import CallRecord
from benchmark.k2val.scoring import unconfirmed
from onedata_mcp import tool_call
from onedata_mcp.api import files, lost_writes, qos, readiness, transfers, trash
from onedata_mcp.tool_call import FAILED_BEFORE, NOTHING, ONCE_MORE
from onedata_mcp.tool_maturity import OFFERED_TOOLS
from test.unit.k2val.fakefed import (
    LOCAL_HOST,
    LOCAL_ID,
    OWNER_ID,
    ZONE_HOST,
    FakeFed,
    Node,
    error,
)
from test.unit.k2val.whole_ids import SPACE, whole_id_of
from test.unit.named import unnamed

FILE, NEW, MOVED = "/sp/d/a.txt", "/sp/d/new.txt", "/sp/d/b.txt"
NOW = 1_766_766_000
MADE, NOT = True, False  # whether the change is made before the answer is lost


class Fed(FakeFed):
    """The fake federation with 25.0's file ids and form of a stored expression, the CDMI move, and
    faults for the next writes: each a pair, whether the change is made and what comes back."""

    def __init__(self) -> None:
        super().__init__()
        self.space_ids = {"sp": SPACE}
        self.faults: list[tuple[bool, Any]] = []
        self.blind = False  # once an answer was lost, every read fails
        self.lost = False
        self.sent: list[str] = []  # the writes that reached it
        self.now = NOW
        self.other: dict[str, Any] = {}  # RDF and xattrs, by path of the request
        self.late: Callable[[], Any] | None = None  # arrives just before the next write
        root = self.add_space("sp")
        self.dir = self.put(Node(self.new_id("dir"), "d", root, "DIR"))
        blocks = {OWNER_ID: [[0, 5]]}
        self.file = self.put(
            Node(self.new_id("file"), "a.txt", self.dir, "REG", 5, blocks, data=b"hello")
        )

    def put(self, node: Node) -> str:
        self.nodes[node.fid] = node
        return node.fid

    def add_file(self, name: str, data: bytes, held_by: str = LOCAL_ID) -> str:
        blocks = {held_by: [[0, len(data)]]} if data else {}
        return self.put(
            Node(self.new_id("file"), name, self.dir, "REG", len(data), blocks, data=data)
        )

    def new_id(self, prefix: str) -> str:
        made = super().new_id(prefix)
        return whole_id_of(made) if prefix in ("root", "dir", "file") else made

    def rule(self, expression: str = "geo=EU", copies: int = 2, on: str | None = None) -> str:
        body = {"fileId": on or self.file, "expression": expression, "replicasNum": copies}
        return self._qos_post(body).json()["qosRequirementId"]

    def transfer(self, target: str = LOCAL_ID, *, status: str = "completed", ago: int = 0) -> str:
        body = {"type": "replication", "fileId": self.file, "replicatingProviderId": target}
        made = super()._transfer_post(body).json()["transferId"]
        self.transfers[made] |= {"status": status, "scheduleTime": self.now - ago}
        return made

    def _transfer_post(self, body: dict) -> httpx.Response:
        answer = super()._transfer_post(body)
        if answer.status_code == 201:
            self.transfers[answer.json()["transferId"]]["scheduleTime"] = self.now
        return answer

    def _qos_one(self, method: str, qid: str) -> httpx.Response:
        answer = super()._qos_one(method, qid)
        if method == "GET" and answer.status_code == 200:
            record = answer.json()
            sent = re.sub(r"\s+", "", record["expression"])
            record["expression"] = f"({sent})" if re.search(r"[&|\\]", sent) else sent
            record["fileId"] = record["fileId"].lower()  # a file id is hex: the case may differ
            return httpx.Response(200, json=record)
        return answer

    def _cdmi_copy(self, target: str, body: dict) -> httpx.Response:
        if "move" not in body:
            return super()._cdmi_copy(target, body)
        source, parent = self.find("/" + body["move"]), self.find(target.rsplit("/", 1)[0])
        if source is None or parent is None:
            return error(400)
        there = self.find(target)
        if there is not None and there is not source:  # as 25.0 does, without a word
            del self.nodes[there.fid]
        source.parent, source.name = parent.fid, target.rsplit("/", 1)[1]
        return httpx.Response(201, text="{}")

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/v3/oneprovider")
        raw = request.url.raw_path.decode().split("?")[0].removeprefix("/api/v3/oneprovider")
        if tool_call.only_reads(request.method, raw):
            if self.blind and self.lost:
                raise httpx.ReadTimeout("slow")
            if path == f"/spaces/{SPACE}/transfers":
                return self._space_transfers("sp", dict(request.url.params))
            if path.endswith(("/metadata/xattrs", "/metadata/rdf")):
                return self._other_metadata(path, None)
            return await super().__call__(request)
        makes, fault = self.faults.pop(0) if self.faults else (True, None)
        if isinstance(fault, httpx.ConnectError | httpx.ConnectTimeout):
            raise fault
        if self.sent and self.late is not None:
            self.late = self.late()
        self.sent.append(f"{request.method} {path}")
        self.lost = self.lost or fault is not None
        answer = None
        if makes:
            if path.endswith(("/metadata/xattrs", "/metadata/rdf")):
                answer = self._other_metadata(path, request.content)
            else:
                answer = await super().__call__(request)
        if isinstance(fault, Exception):
            raise fault
        return fault if fault is not None else answer

    def _other_metadata(self, path: str, sent: bytes | None) -> httpx.Response:
        if sent is None and path not in self.other:
            return error(400, "enodata")
        if path.endswith("xattrs"):
            if sent is None:
                return httpx.Response(200, json=self.other[path])
            self.other[path] = {**self.other.get(path, {}), **json.loads(sent)}
        elif sent is None:
            return httpx.Response(200, text=self.other[path])
        else:
            self.other[path] = sent.decode()
        return httpx.Response(204)


@pytest.fixture
def fed(
    httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> Fed:
    caplog.set_level(logging.CRITICAL, logger="fastmcp")  # it draws each refusal's stack: 1 s
    for name in ("ONEDATA_ONEZONE_TOKEN", "ONEDATA_MCP_SMALL_MODEL_GATES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", ZONE_HOST)
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.setenv(qos.STATUS_WAIT_ENV, "0")
    monkeypatch.setenv(transfers.REPORT_WAIT_ENV, "0")
    monkeypatch.setattr(lost_writes, "SETTLE_S", 0)
    monkeypatch.setattr(files, "COPY_SETTLE_S", 0)
    # delete_file is one removal here. With its trash it makes three writes, tried below
    monkeypatch.setenv(trash.LEVEL_ENV, trash.OFF)
    fake = Fed()
    fake.labels = {LOCAL_ID: {"geo": "EU"}, OWNER_ID: {"geo": "EU"}}
    monkeypatch.setattr(transfers, "_wall", lambda: float(fake.now))
    httpx_mock.add_callback(fake, is_reusable=True, is_optional=True)
    readiness.reset_state()
    return fake


@pytest.fixture(scope="module")
def app() -> FastMCP:
    return build_app()


@dataclass(frozen=True)
class Tool:
    """One writing tool: its call, whether the change is there, and its texts."""

    name: str
    arguments: Callable[[Fed], dict[str, Any]]
    is_made: Callable[[Fed], bool]
    noted: str  # in the note of the normal answer
    not_made: str  # begins the error
    not_known: str  # is in the error
    harmless: bool = True  # to make twice, so the server does


def _since(fed: Fed) -> int:
    return sum(t["scheduleTime"] >= fed.now for t in fed.transfers.values())


SUMMARY = f'Call get_file_qos_summary(file_id_or_path="{FILE}"): if it lists geo=EU for 2 copies'
TOOLS = [
    Tool(
        "add_file_qos_requirement",
        lambda fed: {"file_id_or_path": FILE, "expression": "geo=EU", "replicas_num": 2},
        lambda fed: len(fed.rules) == 1,
        "the requirement is on the file, so do not add it again.",
        "No QoS requirement was added: ",
        SUMMARY,
        harmless=False,
    ),
    Tool(
        "schedule_file_replication",
        lambda fed: {"file_id_or_path": FILE, "target_provider_id": "vistula-dc"},
        lambda fed: _since(fed) == 1,
        "a transfer of the file to vistula-dc (pLocal) is there, so do not schedule it again.",
        "No replication was scheduled: ",
        f'Call list_space_transfers(file="{FILE}"): if it lists a transfer to vistula-dc (pLocal) '
        f"with a scheduleTime of {NOW - 60} or later",
        harmless=False,
    ),
    Tool(
        "create_file",
        lambda fed: {"path": NEW, "content": "x\n"},
        lambda fed: fed.find(NEW) is not None and fed.by_path(NEW).data == b"x\n",
        "the file is there, with exactly this content.",
        "No file was created: ",
        "If it then says that the file already exists, this call most likely made it.",
    ),
    Tool(
        "create_file",
        lambda fed: {"path": NEW, "content": "x\n", "create_parents": False},
        lambda fed: fed.find(NEW) is not None,
        "the file is there, with exactly this content.",
        "No file was created: ",
        "this tool never overwrites",
    ),
    Tool(
        "create_directory",
        lambda fed: {"path": "/sp/d/new"},
        lambda fed: fed.find("/sp/d/new") is not None,
        "the directory is there.",
        "No directory was created: ",
        '"Already exists as a directory" then means that it is there.',
    ),
    Tool(
        "move_file",
        lambda fed: {"src_path": FILE, "dst_path": MOVED},
        lambda fed: fed.find(MOVED) is not None and fed.find(FILE) is None,
        f"it is at '{MOVED}' now, and nothing is at '{FILE}'. It was moved.",
        "Nothing was moved: ",
        "If it then says that nothing is at src_path, this call moved it.",
    ),
    Tool(
        "delete_file",
        lambda fed: {"file_id_or_path": FILE},
        lambda fed: fed.find(FILE) is None,
        f"nothing is at '{FILE}' now: it is deleted.",
        "Nothing was deleted: ",
        '"not found" then means that it is gone.',
    ),
    Tool(
        "delete_file",
        lambda fed: {"file_id_or_path": fed.file},
        lambda fed: fed.find(FILE) is None,
        "it is deleted.",
        "Nothing was deleted: ",
        '"not found" then means that it is gone.',
    ),
    Tool(
        "remove_qos_requirement",
        lambda fed: {"qos_id": next(iter(fed.rules), "q000001")},
        lambda fed: not fed.rules,
        "does not exist now: it is removed.",
        "Nothing was removed: ",
        '"No QoS requirement with id … exists now" then means that it is gone.',
    ),
    Tool(
        "set_file_metadata",
        lambda fed: {"file_id_or_path": FILE, "metadata_type": "json", "metadata": '{"k": [1]}'},
        lambda fed: fed.by_path(FILE).meta == {"k": [1]},
        "the metadata is set.",
        "No metadata was set: ",
        "it sets the same values.",
    ),
    Tool(
        "set_file_metadata",
        lambda fed: {"file_id_or_path": FILE, "metadata_type": "rdf", "metadata": "<rdf/>\n"},
        lambda fed: bool(fed.other),
        "the metadata is set.",
        "No metadata was set: ",
        "it sets the same values.",
    ),
    Tool(
        "set_file_xattrs",
        lambda fed: {"file_id_or_path": FILE, "xattrs": {"k": "1"}},
        lambda fed: bool(fed.other),
        "the metadata is set.",
        "No metadata was set: ",
        "it sets the same values.",
    ),
]


def _tools(tools: list[Tool]) -> Any:
    return pytest.mark.parametrize("tool", tools, ids=[f"{TOOLS.index(t)}-{t.name}" for t in tools])


EACH, HARMFUL = _tools(TOOLS), _tools([t for t in TOOLS if not t.harmless])
HARMLESS = _tools([t for t in TOOLS if t.harmless])
LOST = {
    "timeout": lambda: httpx.ReadTimeout("slow"),
    "broken": lambda: httpx.RemoteProtocolError("Server disconnected"),
    "502": lambda: httpx.Response(502, text="<html>", headers={"Content-Type": "text/html"}),
    "503": lambda: httpx.Response(503, json={"error": {"id": "temporaryFailure"}}),
}
FAULTS = pytest.mark.parametrize("fault", LOST)
STOP = "Stop, and tell the user that the provider does not answer."


def _reason(fault: str) -> str:
    return f"failed (status {fault})" if fault.isdigit() else "did not answer"


async def _call(client: Client, name: str, arguments: dict[str, Any]) -> tuple[bool, str]:
    result = await client.call_tool(name, arguments, raise_on_error=False)
    text = "\n".join(c.text for c in result.content)
    return bool(result.is_error), unnamed(
        text.removeprefix(f"Error calling tool '{name}': "), arguments
    )


def _may_have_written(text: str) -> bool:
    """As the harness reads the error of a failed write."""
    return unconfirmed(CallRecord(index=0, tool="t", arguments={}, started_at=0.0, error=text))


def _ready(fed: Fed, tool: Tool, *faults: tuple[bool, str]) -> dict[str, Any]:
    if tool.name == "remove_qos_requirement":
        fed.rule()
    fed.faults = [(makes, LOST[fault]()) for makes, fault in faults]
    return tool.arguments(fed)


# --- the three answers ----------------------------------------------------------------------------


@pytest.mark.asyncio
@EACH
@FAULTS
async def test_made_the_normal_answer_with_a_note(
    fed: Fed, app: FastMCP, tool: Tool, fault: str
) -> None:
    arguments = _ready(fed, tool, (MADE, fault))
    async with Client(app) as client:
        result = await client.call_tool(tool.name, arguments, raise_on_error=False)
    text = "\n".join(c.text for c in result.content)

    assert result.is_error is False, text
    assert tool.is_made(fed) and len(fed.sent) == 1  # never sent twice
    assert tool.noted in text
    assert f"The provider {_reason(fault)}, so the server looked: " in text
    keys = {
        "add_file_qos_requirement": "qosRequirementId",
        "schedule_file_replication": "transferId",
        "create_file": "fileId",
        "create_directory": "fileId",
    }
    if key := keys.get(tool.name):
        assert json.loads(text)[key] and tool.noted in json.loads(text)["note"]
    if tool.name == "move_file":
        assert result.data == fed.file  # the id alone, as ever; the note is beside it


@pytest.mark.asyncio
@HARMFUL
@FAULTS
async def test_not_made_a_rule_or_a_copy_is_left_to_the_same_call_again(
    fed: Fed, app: FastMCP, tool: Tool, fault: str
) -> None:
    arguments = _ready(fed, tool, (NOT, fault))
    async with Client(app) as client:
        is_error, text = await _call(client, tool.name, arguments)
        assert is_error and len(fed.sent) == 1 and not tool.is_made(fed)
        assert text.startswith(tool.not_made)
        assert f": the provider {_reason(fault)}, and when the server looked, " in text
        assert ONCE_MORE in text and text.endswith("]")  # the message it had is last
        assert not _may_have_written(text)

        is_error, text = await _call(client, tool.name, arguments)
    assert not is_error, text
    assert tool.is_made(fed) and len(fed.sent) == 2


@pytest.mark.asyncio
@HARMLESS
@FAULTS
async def test_not_made_the_server_makes_any_other_write_once_more(
    fed: Fed, app: FastMCP, tool: Tool, fault: str
) -> None:
    arguments = _ready(fed, tool, (NOT, fault))
    async with Client(app) as client:
        is_error, text = await _call(client, tool.name, arguments)
    assert not is_error, text
    assert tool.is_made(fed) and len(fed.sent) == 2 and fed.sent[0] == fed.sent[1]
    assert f"The provider {_reason(fault)}, and when the server looked, " in text
    assert "So the server sent the same request once more, and it was made." in text


@pytest.mark.asyncio
@HARMLESS
async def test_the_second_without_an_answer_is_looked_for_too(
    fed: Fed, app: FastMCP, tool: Tool
) -> None:
    arguments = _ready(fed, tool, (NOT, "timeout"), (MADE, "timeout"))
    async with Client(app) as client:
        is_error, text = await _call(client, tool.name, arguments)
    assert not is_error, text
    assert tool.is_made(fed) and len(fed.sent) == 2 and tool.noted in text


@pytest.mark.asyncio
@HARMLESS
async def test_two_that_were_not_made_end_with_stop(fed: Fed, app: FastMCP, tool: Tool) -> None:
    arguments = _ready(fed, tool, (NOT, "timeout"), (NOT, "timeout"))
    async with Client(app) as client:
        is_error, text = await _call(client, tool.name, arguments)
    assert is_error and len(fed.sent) == 2 and not tool.is_made(fed)  # never a third
    assert text.startswith(
        f"{tool.not_made}the provider did not answer, twice, and when the server"
    )
    assert STOP in text and ONCE_MORE not in text and not _may_have_written(text)


@pytest.mark.asyncio
@_tools([t for t in TOOLS if t.name in ("create_file", "create_directory", "move_file")])
async def test_the_first_arrives_after_all_and_the_second_is_refused_for_it(
    fed: Fed, app: FastMCP, tool: Tool
) -> None:
    arguments = _ready(fed, tool, (NOT, "timeout"))

    def arrives() -> None:
        if tool.name == "create_file":
            fed.add_file("new.txt", b"x\n")
        elif tool.name == "create_directory":
            fed.put(Node(fed.new_id("dir"), "new", fed.dir, "DIR"))
        else:
            fed.by_path(FILE).name = "b.txt"

    fed.late = arrives
    async with Client(app) as client:
        is_error, text = await _call(client, tool.name, arguments)
    assert not is_error, text
    assert tool.noted in text and "The provider did not answer, so the server looked: " in text


@pytest.mark.asyncio
async def test_a_second_that_is_refused_is_told_in_onedatas_words(fed: Fed, app: FastMCP) -> None:
    fed.faults = [(NOT, LOST["timeout"]()), (NOT, error(403, "eacces"))]
    async with Client(app) as client:
        is_error, text = await _call(client, "create_file", {"path": NEW, "content": "x"})
    assert is_error and "(status=403)" in text and "eacces" in text


@pytest.mark.asyncio
@EACH
@FAULTS
@pytest.mark.parametrize("makes", [MADE, NOT])
async def test_not_known_what_finds_out_when_the_look_fails_too(
    fed: Fed, app: FastMCP, tool: Tool, fault: str, makes: bool
) -> None:
    arguments = _ready(fed, tool, (makes, fault))
    fed.blind = True
    async with Client(app) as client:
        is_error, text = await _call(client, tool.name, arguments)

    assert is_error and len(fed.sent) == 1  # nothing was found, so nothing is sent again
    assert text.startswith("It is not known whether ")
    assert f": the provider {_reason(fault)}, and the server could not look. " in text
    assert tool.not_known in text
    assert _may_have_written(text) and NOTHING not in text


# --- a write that never left ----------------------------------------------------------------------

UNSENT = pytest.mark.parametrize("fault", [httpx.ConnectError("no"), httpx.ConnectTimeout("slow")])


@pytest.mark.asyncio
@EACH
@UNSENT
async def test_a_write_that_never_left_is_sent_once_more(
    fed: Fed, app: FastMCP, tool: Tool, fault: Exception
) -> None:
    arguments = _ready(fed, tool)
    fed.faults = [(NOT, fault)]
    async with Client(app) as client:
        is_error, text = await _call(client, tool.name, arguments)
    assert not is_error, text
    assert tool.is_made(fed) and len(fed.sent) == 1 and "The provider" not in text


@pytest.mark.asyncio
@EACH
@UNSENT
async def test_if_it_does_not_leave_then_either_nothing_was_changed(
    fed: Fed, app: FastMCP, tool: Tool, fault: Exception
) -> None:
    arguments = _ready(fed, tool)
    fed.faults = [(NOT, fault), (NOT, fault)]
    async with Client(app) as client:
        is_error, text = await _call(client, tool.name, arguments)
    assert is_error and fed.sent == [] and fed.faults == [] and not tool.is_made(fed)
    assert text.endswith(f"(service: oneprovider). {NOTHING}{ONCE_MORE}")
    assert not _may_have_written(text)


@pytest.mark.asyncio
@EACH
async def test_one_that_leaves_the_second_time_and_is_lost_is_looked_for(
    fed: Fed, app: FastMCP, tool: Tool
) -> None:
    arguments = _ready(fed, tool)
    fed.faults = [(NOT, httpx.ConnectError("no")), (MADE, LOST["timeout"]())]
    async with Client(app) as client:
        is_error, text = await _call(client, tool.name, arguments)
    assert not is_error, text
    assert tool.is_made(fed) and len(fed.sent) == 1 and tool.noted in text


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", [httpx.ProxyError("no"), httpx.WriteError("no")])
async def test_an_error_that_leaves_a_doubt_counts_as_sent(
    fed: Fed, app: FastMCP, fault: Exception
) -> None:
    fed.faults = [(NOT, fault)]
    async with Client(app) as client:
        is_error, text = await _call(client, TOOLS[0].name, TOOLS[0].arguments(fed))
    assert is_error and len(fed.sent) == 1 and text.startswith(TOOLS[0].not_made)


@pytest.mark.asyncio
@HARMFUL
async def test_the_same_call_lost_again_is_told_to_stop(fed: Fed, app: FastMCP, tool: Tool) -> None:
    arguments = _ready(fed, tool, (NOT, "timeout"), (NOT, "timeout"))
    async with Client(app) as client:
        _, first = await _call(client, tool.name, arguments)
        _, second = await _call(client, tool.name, arguments)
        is_error, third = await _call(client, tool.name, arguments)

    assert ONCE_MORE in first and FAILED_BEFORE not in first
    assert FAILED_BEFORE in second and ONCE_MORE not in second
    assert not _may_have_written(second)
    assert not is_error, third


# --- a rule or a transfer from before -------------------------------------------------------------


async def _add(client: Client, **changed: Any) -> tuple[bool, str]:
    arguments = {"file_id_or_path": FILE, "expression": "geo=EU", "replicas_num": 2, **changed}
    return await _call(client, "add_file_qos_requirement", arguments)


@pytest.mark.asyncio
async def test_an_identical_rule_from_before_is_said_to_be_perhaps_that_one(
    fed: Fed, app: FastMCP
) -> None:
    older = fed.rule()
    fed.faults = [(NOT, LOST["timeout"]())]
    async with Client(app) as client:
        is_error, text = await _add(client)

    assert not is_error and len(fed.rules) == 1
    answer = json.loads(text)
    assert answer["qosRequirementId"] == older
    assert answer["note"].startswith(
        "The provider did not answer, so the server looked: the requirement is on the file, so do "
        "not add it again. If the file already had an identical one, it may be that one. Its status"
    )


@pytest.mark.asyncio
async def test_both_of_two_identical_rules_are_named(fed: Fed, app: FastMCP) -> None:
    older = fed.rule()
    fed.faults = [(MADE, LOST["timeout"]())]
    async with Client(app) as client:
        _, text = await _add(client)

    newer = next(q for q in fed.rules if q != older)
    assert (
        f"There are 2 identical ones: {older}, {newer}. One of them may be this call's."
        in json.loads(text)["note"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "older",
    [
        {"copies": 1},
        {"expression": "geo=EU & anyStorage"},
        {"expression": "providerId=pLocal"},
        {"on": "dir"},  # inherited from the directory: not this file's own
    ],
)
async def test_another_rule_is_not_taken_for_this_one(
    fed: Fed, app: FastMCP, older: dict[str, Any]
) -> None:
    fed.rule(**({"on": fed.dir} if "on" in older else older))
    fed.faults = [(NOT, LOST["timeout"]())]
    async with Client(app) as client:
        is_error, text = await _add(client)
    assert is_error and text.startswith("No QoS requirement was added: ")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "expression",
    [
        "geo = EU & anyStorage",
        "(geo=EU & anyStorage) | geo=EU",
        "geo=EU & (anyStorage | geo=EU)",
        "providerId=vistula-dc | geo=EU",  # sent with the provider's id
    ],
)
async def test_a_rule_is_known_in_the_form_onedata_gives_it_back(
    fed: Fed, app: FastMCP, expression: str
) -> None:
    fed.faults = [(MADE, LOST["timeout"]())]
    async with Client(app) as client:
        is_error, text = await _add(client, expression=expression, replicas_num=1)
    assert not is_error, text
    assert json.loads(text)["qosRequirementId"] in fed.rules


@pytest.mark.asyncio
async def test_a_rule_that_cannot_be_met_is_never_sent(fed: Fed, app: FastMCP) -> None:
    async with Client(app) as client:
        is_error, text = await _add(client, replicas_num=3)
    assert is_error and "No QoS requirement was added: its expression matches 2 storages" in text
    assert not fed.rules


async def _replicate(client: Client, file: str = FILE) -> tuple[bool, str]:
    arguments = {"file_id_or_path": file, "target_provider_id": "vistula-dc"}
    return await _call(client, "schedule_file_replication", arguments)


@pytest.mark.asyncio
async def test_a_transfer_that_ended_before_the_call_is_not_taken_for_it(
    fed: Fed, app: FastMCP
) -> None:
    fed.transfer(ago=3600)
    fed.transfer(target=OWNER_ID)
    fed.faults = [(NOT, LOST["timeout"]())]
    async with Client(app) as client:
        is_error, text = await _replicate(client)
    assert is_error and text.startswith("No replication was scheduled: ")
    assert "there was no new transfer of the file to vistula-dc (pLocal)." in text


@pytest.mark.asyncio
@pytest.mark.parametrize("before", [{"status": "pending", "ago": 3600}, {"ago": 30}])
async def test_one_still_at_work_or_just_scheduled_is_enough(
    fed: Fed, app: FastMCP, before: dict[str, Any]
) -> None:
    """A second one would copy the same bytes. The clocks of the two machines may differ, so one
    from half a minute ago cannot be told from this call's."""
    older = fed.transfer(**before)
    fed.faults = [(NOT, LOST["timeout"]())]
    async with Client(app) as client:
        is_error, text = await _replicate(client)
    assert not is_error and json.loads(text)["transferId"] == older
    assert "If there was one shortly before this call, it may be that one." in text


@pytest.mark.asyncio
async def test_the_newest_of_two_is_this_calls(fed: Fed, app: FastMCP) -> None:
    fed.transfer(ago=3600, status="pending")
    fed.faults = [(MADE, LOST["timeout"]())]
    async with Client(app) as client:
        _, text = await _replicate(client)
    assert json.loads(text)["transferId"] == list(fed.transfers)[-1]


@pytest.mark.asyncio
async def test_a_page_full_of_new_transfers_does_not_show_that_none_was_made(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(transfers, "LOOK_TRANSFERS", 2)
    for _ in range(3):
        fed.transfer(target=OWNER_ID)
    fed.faults = [(NOT, LOST["timeout"]())]
    async with Client(app) as client:
        _, text = await _replicate(client)
    assert text.startswith("It is not known whether the replication was scheduled: ")


@pytest.mark.asyncio
async def test_a_file_given_by_id_is_looked_for_in_its_space(fed: Fed, app: FastMCP) -> None:
    fed.faults, fed.blind = [(MADE, LOST["timeout"]())], True
    async with Client(app) as client:
        _, text = await _replicate(client, fed.file)
    assert f'Call list_space_transfers(space_id="{SPACE}", file="{fed.file}")' in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "looks", "said"),
    [
        (TOOLS[0], "get_file_qos_summary", "a second call could add a second one."),
        (TOOLS[1], "list_space_transfers", "a second call could start a second one."),
    ],
    ids=["rule", "copy"],
)
async def test_a_tool_that_is_not_offered_is_not_named(
    fed: Fed, app: FastMCP, tool: Tool, looks: str, said: str
) -> None:
    fed.faults, fed.blind = [(MADE, LOST["timeout"]())], True
    token = OFFERED_TOOLS.set(frozenset({tool.name}))
    try:
        with pytest.raises(Exception, match="It is not known whether") as refused:
            await app.call_tool(tool.name, tool.arguments(fed))
    finally:
        OFFERED_TOOLS.reset(token)
    text = str(refused.value)
    assert looks not in text and "once more" not in text
    assert said in text and "Tell the user that it may have been " in text


# --- what else can be there -----------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("held", [b"", b"x", b"yy", b"other"])
async def test_a_file_there_with_another_content_is_told_as_it_is(
    fed: Fed, app: FastMCP, held: bytes
) -> None:
    fed.faults = [(NOT, LOST["timeout"]())]
    fed.add_file("new.txt", held)
    async with Client(app) as client:
        is_error, text = await _call(client, "create_file", {"path": NEW, "content": "x\n"})
    size = files.byte_count(len(held))
    assert is_error and text.startswith("The file was not created as asked: ")
    assert f"a file of {size} at '{NEW}' that does not hold this content (2 bytes)" in text
    assert _may_have_written(text) and len(fed.sent) == 1


@pytest.mark.asyncio
async def test_a_file_held_elsewhere_is_neither_read_nor_claimed(fed: Fed, app: FastMCP) -> None:
    """A read would bring its data here, and by its size alone it may be anyone's (M-245)."""
    fed.faults = [(NOT, LOST["timeout"]())]
    fed.add_file("new.txt", b"x\n", held_by=OWNER_ID)
    async with Client(app) as client:
        is_error, text = await _call(client, "create_file", {"path": NEW, "content": "x\n"})
    assert is_error and text.startswith("It is not known whether this call created the file: ")
    assert "does not hold it whole, so its content was not compared." in text
    assert _may_have_written(text) and len(fed.sent) == 1
    assert not any(method == "GET" and p.endswith("/content") for method, _, p in fed.requests)


@pytest.mark.asyncio
async def test_a_large_file_is_told_by_its_size(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(files, "OWN_FILE_MAX_BYTES", 3)
    fed.faults = [(MADE, LOST["timeout"]())]
    async with Client(app) as client:
        _, text = await _call(client, "create_file", {"path": NEW, "content": "four"})
    assert "the file is there, with as many bytes as this content." in json.loads(text)["note"]


@pytest.mark.asyncio
async def test_a_file_in_the_way_of_a_directory(fed: Fed, app: FastMCP) -> None:
    fed.faults = [(NOT, LOST["timeout"]())]
    async with Client(app) as client:
        is_error, text = await _call(client, "create_directory", {"path": FILE})
    assert is_error and "already exists as a regular file, so no directory was created." in text


@pytest.mark.asyncio
async def test_a_move_with_nothing_at_either_path(fed: Fed, app: FastMCP) -> None:
    """Something at both: test_move_onto_something.py."""
    fed.faults = [(NOT, LOST["timeout"]())]
    del fed.nodes[fed.file]
    async with Client(app) as client:
        is_error, text = await _call(client, "move_file", {"src_path": FILE, "dst_path": MOVED})
    assert is_error and "did not answer, and nothing is at either path, " in text
    assert f"'{FILE}' and '{MOVED}'." in text
    assert _may_have_written(text) and len(fed.sent) == 1


# --- the second call, where the first look failed too ---------------------------------------------


@pytest.mark.asyncio
async def test_a_second_move_says_in_words_that_the_first_made_it(fed: Fed, app: FastMCP) -> None:
    arguments = {"src_path": FILE, "dst_path": MOVED}
    fed.faults, fed.blind = [(MADE, LOST["timeout"]())], True
    async with Client(app) as client:
        await _call(client, "move_file", arguments)
        fed.blind = False
        is_error, text = await _call(client, "move_file", arguments)
    assert is_error and text == (  # and nothing was sent: something is at dst_path (M-185)
        f"Nothing was moved: nothing is at '{FILE}'. Something is at '{MOVED}': if an earlier "
        "call of yours to move it there got no answer, that call moved it."
    )


@pytest.mark.asyncio
async def test_a_move_that_finds_no_source_or_no_directory_says_which(
    fed: Fed, app: FastMCP
) -> None:
    async with Client(app) as client:
        _, no_source = await _call(
            client, "move_file", {"src_path": "/sp/d/none", "dst_path": MOVED}
        )
        _, no_directory = await _call(
            client, "move_file", {"src_path": FILE, "dst_path": "/sp/x/b.txt"}
        )
    assert no_source.startswith("Nothing was moved: nothing is at '/sp/d/none'. [CDMI move failed")
    assert no_directory.startswith(
        "Nothing was moved: the directory '/sp/x' does not exist. [CDMI move failed"
    )


COPY = {"src_path": FILE, "dst_path": "/sp/d/c.txt"}


@pytest.mark.asyncio
async def test_a_second_copy_no_longer_says_that_none_was_made(fed: Fed, app: FastMCP) -> None:
    """Its first answer already told what is at the target, and is as it was."""
    fed.faults = [(MADE, LOST["502"]())]
    async with Client(app) as client:
        _, first = await _call(client, "copy_file", COPY)
        _, second = await _call(client, "copy_file", COPY)
    assert first.startswith("The copy failed. A file with all 5 bytes was left at '/sp/d/c.txt'")
    assert second == (
        "'/sp/d/c.txt' already exists as a regular file of 5 bytes, as many as '/sp/d/a.txt' has, "
        "so nothing was copied now. This tool never overwrites. If an earlier copy_file call of "
        "yours for these paths failed or got no answer, it made this file: tell the user that the "
        "copy is there. If not, tell the user that a file was there already."
    )


@pytest.mark.asyncio
async def test_a_copy_whose_new_directory_got_no_answer_goes_on(fed: Fed, app: FastMCP) -> None:
    fed.faults = [(MADE, LOST["timeout"]())]
    async with Client(app) as client:
        is_error, text = await _call(client, "copy_file", {**COPY, "dst_path": "/sp/new/c.txt"})
    assert not is_error, text
    assert fed.by_path("/sp/new/c.txt").data == b"hello"


@pytest.mark.asyncio
async def test_a_copy_never_sent_after_a_directory_was_made_did_change_something(
    fed: Fed, app: FastMCP
) -> None:
    fed.faults = [(MADE, None), (NOT, httpx.ConnectError("no")), (NOT, httpx.ConnectError("no"))]
    async with Client(app) as client:
        _, text = await _call(client, "copy_file", {**COPY, "dst_path": "/sp/new/c.txt"})
    assert "'/sp/new' was created by this call" in text and NOTHING not in text


# --- time, and who gets none of this --------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_look_that_hangs_is_cut(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lost_writes, "LOOK_S", 0.05)
    monkeypatch.setattr(lost_writes, "SETTLE_S", 30)
    fed.faults = [(MADE, LOST["timeout"]())]
    async with Client(app) as client:
        _, text = await _call(client, "delete_file", {"file_id_or_path": FILE})
    assert text.startswith(f"It is not known whether '{FILE}' was deleted: ")


# --- delete_file with its trash: a folder there, its name, its record, the move -------------------


@pytest.fixture
def trashed(fed: Fed, monkeypatch: pytest.MonkeyPatch) -> Fed:
    monkeypatch.setenv(trash.LEVEL_ENV, trash.TRASH_ONLY)
    return fed


@pytest.fixture
def trash_app(trashed: Fed) -> FastMCP:
    """The server with a trash: the level is bound as the tools are registered."""
    return build_app()


def _in_the_trash(fed: Fed) -> bool:
    node = fed.nodes.get(fed.file)
    return node is not None and trash.in_trash(fed.path_of(node))


def _removed_for_good(fed: Fed) -> bool:
    return any(sent.startswith("DELETE ") for sent in fed.sent)


async def _delete(app: FastMCP) -> tuple[bool, str]:
    async with Client(app) as client:
        return await _call(client, "delete_file", {"file_id_or_path": FILE})


@pytest.mark.asyncio
@FAULTS
@pytest.mark.parametrize(
    "before", [0, 1, 2, 3], ids=["the folder", "its name", "the record", "the move"]
)
async def test_a_write_of_the_trash_that_was_made_is_not_made_twice(
    trashed: Fed, trash_app: FastMCP, fault: str, before: int
) -> None:
    trashed.faults = [(MADE, None)] * before + [(MADE, LOST[fault]())]
    is_error, text = await _delete(trash_app)
    assert not is_error, text
    assert _in_the_trash(trashed) and len(trashed.sent) == 4 and not _removed_for_good(trashed)


@pytest.mark.asyncio
@pytest.mark.parametrize("before", [0, 1], ids=["the folder", "its name"])
async def test_a_write_of_the_trash_that_was_not_made_is_made_once_more(
    trashed: Fed, trash_app: FastMCP, before: int
) -> None:
    trashed.faults = [(MADE, None)] * before + [(NOT, LOST["timeout"]())]
    is_error, text = await _delete(trash_app)
    assert not is_error, text
    assert _in_the_trash(trashed) and len(trashed.sent) == 5 and not _removed_for_good(trashed)


@pytest.mark.asyncio
async def test_the_move_of_a_deletion_is_not_sent_a_second_time(
    trashed: Fed, trash_app: FastMCP
) -> None:
    """Without an answer the provider may still be at work on it, as on a large directory
    (design/70): one deletion, one move."""
    trashed.faults = [(MADE, None)] * 3 + [(NOT, LOST["timeout"]())]
    is_error, text = await _delete(trash_app)
    assert is_error and text.startswith("It is not known whether"), text
    assert len(trashed.sent) == 4 and not _removed_for_good(trashed)
    assert trashed.find(FILE) is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "faults",
    [
        lambda: [(NOT, LOST["timeout"]()), (NOT, LOST["timeout"]())],
        lambda: [(NOT, error(403, "eacces"))],
    ],
    ids=["no answer, twice", "refused"],
)
@pytest.mark.parametrize("before", [1, 3], ids=["its name", "the move"])
async def test_a_move_to_the_trash_that_fails_removes_nothing(
    trashed: Fed, trash_app: FastMCP, faults: Callable[[], list], before: int
) -> None:
    trashed.faults = [(MADE, None)] * before + faults()
    is_error, text = await _delete(trash_app)
    assert is_error, text
    assert trashed.find(FILE) is not None and not _removed_for_good(trashed)


@pytest.mark.asyncio
async def test_a_trash_that_is_refused_removes_nothing(trashed: Fed, trash_app: FastMCP) -> None:
    trashed.faults = [(NOT, error(403, "eacces"))]
    is_error, text = await _delete(trash_app)
    assert is_error and text.startswith(
        "Nothing was deleted: it could not be put in the trash (not allowed), "
        "and this call removes nothing for good."
    )
    assert trashed.find(FILE) is not None and not _removed_for_good(trashed)


@pytest.mark.asyncio
async def test_a_trash_that_gets_no_answer_removes_nothing_for_good(
    trashed: Fed, trash_app: FastMCP
) -> None:
    trashed.faults = [(NOT, LOST["timeout"]()), (NOT, LOST["timeout"]())]
    is_error, text = await _delete(trash_app)
    assert is_error and text.startswith("Nothing was deleted: it could not be put in the trash")
    assert trashed.find(FILE) is not None and not _removed_for_good(trashed)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("spent", "sent", "said"),
    [
        (lost_writes.REPEAT_WITHIN_S + 1, 1, "No file was created: "),
        (lost_writes.CALL_S + 1, 1, "It is not known whether the file was created: "),
    ],
)
async def test_late_in_a_call_nothing_is_sent_again_and_later_nothing_is_looked_for(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch, spent: float, sent: int, said: str
) -> None:
    monkeypatch.setattr(tool_call, "spent", lambda: spent)
    fed.faults = [(NOT, LOST["timeout"]())]
    async with Client(app) as client:
        is_error, text = await _call(client, "create_file", {"path": NEW, "content": "x"})
    assert is_error and text.startswith(said) and len(fed.sent) == sent


def test_every_call_ends_by_about_fifty_seconds() -> None:
    """The waits for a rule's status and a copy's blocks count from when the write was sent."""
    write = 5 + lost_writes.WRITE_TIMEOUT.read  # to connect, and to answer
    assert lost_writes.SETTLE_S < lost_writes.LOOK_S
    assert write + lost_writes.LOOK_S <= qos.STATUS_WAIT_CAP_S == transfers.REPORT_WAIT_CAP_S
    assert lost_writes.REPEAT_WITHIN_S + write <= lost_writes.CALL_S == 50


@pytest.mark.asyncio
@HARMFUL
async def test_the_wait_after_a_look_counts_from_when_the_write_was_sent(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch, tool: Tool
) -> None:
    api = qos if tool is TOOLS[0] else transfers
    clock = [100.0]
    monkeypatch.setattr(api, "_monotonic", lambda: clock[0])
    real = lost_writes.settle

    async def slow(*args: Any) -> Any:
        clock[0] += 23.0
        return await real(*args)

    monkeypatch.setattr(lost_writes, "settle", slow)
    fed.faults = [(MADE, LOST["timeout"]())]
    async with Client(app) as client:
        _, text = await _call(client, tool.name, tool.arguments(fed))
    assert json.loads(text)["checked_after_s"] == 23.0


@pytest.mark.asyncio
async def test_the_apis_other_callers_get_the_error_as_it_was(fed: Fed) -> None:
    """The fixtures and the readiness tools, which look for a hold themselves."""
    calls = [
        lambda: files.create_file(NEW, "x", create_parents=True),
        lambda: files.create_directory("/sp/d/new"),
        lambda: files.delete_file(FILE),
        lambda: files.set_file_metadata(FILE, "json", "{}"),
        lambda: files.move_file(FILE, MOVED),
        lambda: qos.add_qos_requirement(FILE, "geo=EU", 2),
        lambda: qos.remove_qos_requirement("q000001"),
        lambda: transfers.create_transfer(fed.file, "replication", replicating_provider_id="p"),
    ]
    for call in calls:
        fed.faults, fed.sent = [(NOT, LOST["timeout"]())], []
        with pytest.raises(files.OnedataApiError) as failed:
            await call()
        assert str(failed.value).endswith(" - timeout (service: oneprovider)")
        assert len(fed.sent) == 1
