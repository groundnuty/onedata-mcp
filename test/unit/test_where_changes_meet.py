"""Where two changes act on one call or one answer (batches 14 to 17: design/42 to design/45).

Each has its own tests; these hold what neither can say alone, on the server with all of its tools
and middlewares: what comes first in an answer, which refusal is told, and that a write is made at
most once.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from benchmark.k2val.app import build_app
from onedata_mcp.api import qos, readiness
from onedata_mcp.modules.transfers import SPACE_NEEDED
from onedata_mcp.small_model_gates import GATES_ENV
from onedata_mcp.tool_call import NOTHING as NOTHING_CHANGED
from test.unit.api import test_readiness as readiness_tests
from test.unit.modules import test_complete_own_file as own_file
from test.unit.named import unnamed
from test.unit.test_copied_ids import ID, MEANT, PATH, READ, SLIP, Fed

clock = readiness_tests.clock
fed = readiness_tests.fed


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    hosts = {"ONEPROVIDER": "https://provider.example", "ONEZONE": "https://onezone.example"}
    for service, host in hosts.items():
        monkeypatch.setenv(f"ONEDATA_{service}_HOST", host)
        monkeypatch.setenv(f"ONEDATA_{service}_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.setenv(qos.STATUS_WAIT_ENV, "0")
    monkeypatch.delenv(readiness.MAX_WAIT_ENV, raising=False)
    readiness.reset_state()


@pytest.fixture
def app() -> FastMCP:
    return build_app()


async def _call(client: Client, tool: str, **arguments: Any) -> tuple[bool, Any]:
    result = await client.call_tool(tool, arguments, raise_on_error=False)
    text = "".join(c.text for c in result.content)
    if result.is_error:
        return True, unnamed(text.removeprefix(f"Error calling tool '{tool}': "), arguments)
    return False, json.loads(text)


# --- ensure_readiness: the default deadline (M-140) and what is left of a limit (M-72) ------------


@pytest.mark.asyncio
async def test_what_is_left_of_a_limit_is_right_when_no_deadline_was_given(
    fed: readiness_tests.Fed, clock: readiness_tests.Clock, app: FastMCP
) -> None:
    fed.add("a.nc", 100, owner="half")
    data = [{"dataset": readiness_tests.SPACE}]
    async with Client(app) as client:
        _, first = await _call(client, "ensure_readiness", extent=data)
        _, second = await _call(client, "ensure_readiness", extent=data)

    assert (first["waited_s"], second["waited_s"]) == (150, 150)
    left = first["left_of_limit"]
    assert (left["2 minutes"], left["5 minutes"]) == ("nothing", "deadline_s 130")
    assert left["10 minutes"] == "deadline_s 150"
    assert "with no time limit in your task, with the same inputs" in first["next_step"]
    # 300 s in two calls that named no deadline: five minutes are used up
    assert second["left_of_limit"]["5 minutes"] == "nothing"
    assert second["next_step"].startswith("If your task allows 5 minutes of waiting or less, that")
    assert second["waited_in_all"] == "5 minutes"


@pytest.mark.asyncio
async def test_the_default_deadline_never_passes_a_lower_cap(
    fed: readiness_tests.Fed,
    clock: readiness_tests.Clock,
    app: FastMCP,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An operator's cap below the default: the call ends by the cap, and no more is offered."""
    monkeypatch.setenv(readiness.MAX_WAIT_ENV, "60")
    fed.add("a.nc", 100, owner="half")
    data = [{"dataset": readiness_tests.SPACE}]
    async with Client(app) as client:
        _, got = await _call(client, "ensure_readiness", extent=data)

    assert got["waited_s"] == 60
    assert got["left_of_limit"]["2 minutes"] == "deadline_s 40"  # 120 less 60 and 20
    assert got["left_of_limit"]["10 minutes"] == "deadline_s 60"


@pytest.mark.asyncio
async def test_without_a_session_a_call_with_no_deadline_gets_the_whole_advice(
    fed: readiness_tests.Fed, clock: readiness_tests.Clock, app: FastMCP
) -> None:
    """Nothing earlier is known there, so no deadline is given for a limit: the model adds up."""
    fed.add("a.nc", 100, owner="half")
    data = {"extent": [{"dataset": readiness_tests.SPACE}]}
    got = (await app.call_tool("ensure_readiness", data)).structured_content

    assert got["waited_s"] == 150
    assert "next_step" not in got and "left_of_limit" not in got
    assert got["advice"].endswith(readiness_tests.CALL_AGAIN)


# --- answers with several additions ---------------------------------------------------------------


class Ruled(Fed):
    """`Fed` with two rules on the file, one met and one that cannot be."""

    MET, NOT = "a" * 32 + "ch5a10", "b" * 32 + "ch5a10"

    def __init__(self, httpx_mock: HTTPXMock) -> None:
        super().__init__(httpx_mock)
        for rule, expression, copies in ((self.MET, "geo=EU", 2), (self.NOT, "geo=XX", 1)):
            body = {"expression": expression, "replicasNum": copies}
            self.rules[rule] = httpx.Response(200, json=body)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/qos/summary"):
            status = {self.MET: "fulfilled", self.NOT: "impossible"}
            return httpx.Response(200, json={"status": "impossible", "requirements": status})
        return super().__call__(request)


@pytest.mark.asyncio
async def test_a_summary_of_a_miscopied_id_says_what_is_met_first_and_the_id_last(
    httpx_mock: HTTPXMock, app: FastMCP
) -> None:
    """M-128's note, M-136's sentence, Onedata's fields, then M-143's `read_as`."""
    Ruled(httpx_mock)
    async with Client(app) as client:
        failed, got = await _call(client, "get_file_qos_summary", file_id_or_path=SLIP)

    assert not failed
    order = [
        *("note", "file", "summary", "expressions"),
        *("status", "requirements", "requirements_flat", "read_as"),
    ]
    assert list(got) == order
    assert got["note"].startswith(f"Fulfilled: {Ruled.MET} (geo=EU, 2 copies).")
    assert got["summary"] == "The 2 requirements on it ask for 1 to 2 copies each."
    assert got["read_as"] == READ.format(field="file_id_or_path")
    assert got["file"] == ID  # the id it was read as, not the one that was miscopied (M-243)


@pytest.mark.asyncio
async def test_a_distribution_of_a_miscopied_id_says_what_is_held_first_and_the_id_last(
    httpx_mock: HTTPXMock, app: FastMCP
) -> None:
    Fed(httpx_mock)
    async with Client(app) as client:
        failed, got = await _call(client, "get_file_distribution", file_id_or_path=SLIP)

    assert not failed
    assert list(got)[0] == "held_now" and list(got)[-1] == "read_as"


# --- refusals: which one is told ------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "others"),
    [
        # a site that the space does not have (M-31), a site by its name (M-114)
        ("schedule_file_replication", {"target_provider_id": "oder-dc"}),
        ("schedule_file_replication", {"target_provider_id": "vistula-dc"}),
        # a provider's name (M-132), two joined by & (M-138), a value that is none (M-137)
        ("add_file_qos_requirement", {"expression": "providerId=vistula-dc"}),
        ("add_file_qos_requirement", {"expression": "providerId=a & providerId=b"}),
        ("add_file_qos_requirement", {"expression": "providerId=EU", "replicas_num": 2}),
    ],
)
async def test_a_miscopied_file_is_told_before_what_is_wrong_with_the_rest(
    httpx_mock: HTTPXMock, app: FastMCP, tool: str, others: dict
) -> None:
    """The space, by which the rest is judged, is the file's. One request, and nothing written."""
    asked = Fed(httpx_mock).asked
    async with Client(app) as client:
        failed, text = await _call(client, tool, file_id_or_path=SLIP, **others)

    assert failed and text == MEANT.format(field="file_id_or_path")
    assert asked == ["GET data/ID"]


@pytest.mark.asyncio
async def test_a_number_of_copies_in_the_expression_is_told_before_a_miscopied_file(
    httpx_mock: HTTPXMock, app: FastMCP
) -> None:
    """As M-124 has it for any fault of the path: this input is wrong whatever the file is."""
    asked = Fed(httpx_mock).asked
    rule = {"file_id_or_path": SLIP, "expression": "geo=EU & replicas_num=2"}
    async with Client(app) as client:
        failed, text = await _call(client, "add_file_qos_requirement", **rule)

    assert failed and text == qos._LEAVE_IT_OUT
    assert asked == []


# --- list_space_transfers -------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_transfers_with_a_null_token_a_path_for_the_space_and_a_miscopied_file(
    httpx_mock: HTTPXMock, app: FastMCP
) -> None:
    """M-134, M-76 and M-143 in one call: no token was given, and both readings are said."""
    Fed(httpx_mock)  # it calls the file's space s0
    given = {"space_id": "/s0/logs", "page_token": "null", "file": SLIP}
    async with Client(app) as client:
        failed, got = await _call(client, "list_space_transfers", **given)

    assert not failed and got["count"] == 0
    said = READ.format(field="file")
    assert got["read_as"].startswith(said) and "/s0/logs" in got["read_as"].removeprefix(said)


@pytest.mark.asyncio
async def test_a_miscopied_file_and_no_space_still_needs_the_space(
    httpx_mock: HTTPXMock, app: FastMCP
) -> None:
    """As with the whole id: only a path gives the space (M-144)."""
    Fed(httpx_mock)
    async with Client(app) as client:
        for file in (ID, SLIP):
            assert await _call(client, "list_space_transfers", file=file) == (True, SPACE_NEEDED)


@pytest.mark.asyncio
async def test_a_wrong_name_for_the_file_is_answered_with_a_call_that_needs_no_space(
    httpx_mock: HTTPXMock, app: FastMCP
) -> None:
    """M-133 beside M-144: `space_id` is not required, so the corrected call is whole."""
    asked = Fed(httpx_mock).asked
    async with Client(app) as client:
        failed, text = await _call(client, "list_space_transfers", file_id_or_path=PATH)

    assert failed and text.endswith(f'Corrected, the call is: file="{PATH}".')
    assert asked == []


# --- the read made once more (M-141) --------------------------------------------------------------


class Slow(Fed):
    """`Fed` whose first `slow` answers for the file itself do not come."""

    def __init__(self, httpx_mock: HTTPXMock, slow: int) -> None:
        super().__init__(httpx_mock)
        self.slow = slow

    def __call__(self, request: httpx.Request) -> httpx.Response:
        answer = super().__call__(request)
        if self.asked[-1] == "GET data/ID" and self.slow:
            self.slow -= 1
            raise httpx.ReadTimeout("slow", request=request)
        return answer


@pytest.mark.asyncio
async def test_the_check_of_a_repaired_id_is_made_once_more(
    httpx_mock: HTTPXMock, app: FastMCP
) -> None:
    slow = Slow(httpx_mock, 1)
    async with Client(app) as client:
        failed, text = await _call(client, "delete_file", file_id_or_path=SLIP)

    assert failed and text == MEANT.format(field="file_id_or_path")
    assert slow.asked == ["GET data/ID"] * 2


@pytest.mark.asyncio
async def test_when_the_check_gets_no_answer_the_refusal_is_the_plain_one(
    httpx_mock: HTTPXMock, app: FastMCP
) -> None:
    """Not a time-out: the id is refused for what it is, and says how to mend it."""
    slow = Slow(httpx_mock, 2)
    async with Client(app) as client:
        failed, text = await _call(client, "get_file_attributes", file_id_or_path=SLIP)

    assert failed and slow.asked == ["GET data/ID"] * 2
    assert "timeout" not in text and NOTHING_CHANGED not in text and "read as" not in text


@pytest.mark.asyncio
async def test_the_rest_of_a_file_is_sent_once_whatever_becomes_of_it(
    httpx_mock: HTTPXMock, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    """M-130's write at an offset gets no answer: it is never repeated, what the file holds is read
    (a read, which may be), and nobody says that nothing was changed. (Its gate: design/49.)"""
    monkeypatch.setenv(GATES_ENV, "CompleteOwnFile=true")
    provider = own_file.Provider()
    httpx_mock.add_callback(provider, is_reusable=True, is_optional=True)

    def lost(_: dict, __: bytes) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    provider.on_put = lost
    async with Client(app) as client:
        made, _ = await _call(
            client, "create_file", path=own_file.PATH, content=own_file.SHORT, create_parents=True
        )
        failed, text = await _call(
            client, "create_file", path=own_file.PATH, content=own_file.WHOLE, create_parents=True
        )

    assert (made, failed) == (False, True)
    assert provider.writes == 1
    assert "adding the rest of this content to it failed" in text and "timeout" in text
    assert NOTHING_CHANGED not in text


@pytest.mark.asyncio
async def test_a_removal_by_a_cut_id_sends_one_delete(httpx_mock: HTTPXMock, app: FastMCP) -> None:
    rule = "77be68849074d249356c5132c45c40c8"
    fed = Fed(httpx_mock)
    detail = {"expression": "geo=EU", "replicasNum": 1}
    fed.rules[f"{rule}ch5a10"] = httpx.Response(200, json=detail)
    async with Client(app) as client:
        failed, text = await _call(client, "remove_qos_requirement", qos_id=rule)

    assert failed and text.startswith("Nothing was removed: qos_id is cut short")
    assert [a for a in fed.asked if a.startswith("DELETE")] == [f"DELETE qos_requirements/{rule}"]
    assert NOTHING_CHANGED not in text
